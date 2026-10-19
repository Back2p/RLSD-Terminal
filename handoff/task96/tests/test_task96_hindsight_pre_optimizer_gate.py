from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import task96_h_turn_credit_pilot_train as task96_trainer
from task96_h_turn_credit_pilot_train import (
    HINDSIGHT_CRITIC_MAX_GENERATE_TOKENS,
    TurnCreditTrainerMixin,
    _configure_task95_hindsight_critic_model,
    _hindsight_critic_schema,
    _hindsight_critic_schema_sha256,
    _task95_hindsight_batch_gate_errors,
)


def valid_records():
    schema_hash = _hindsight_critic_schema_sha256(_hindsight_critic_schema(2))
    rows = []
    for index in range(16):
        rows.append(
            SimpleNamespace(
                rollout_id=f"rollout-{index:02d}",
                trajectory_advantage=0.5,
                turns=[SimpleNamespace(turn_index=0), SimpleNamespace(turn_index=1)],
                metadata={
                    "critic_valid": True,
                    "critic_parse_valid": True,
                    "critic_fallback_reason": None,
                    "critic_expected_record_count": 2,
                    "critic_actual_record_count": 2,
                    "critic_model_call_attempts": 1,
                    "critic_model_batch_id": "turn_count:2",
                    "critic_raw_response_sha256": f"{index + 1:064x}",
                    "critic_raw_response_byte_length": 96,
                    "critic_generated_token_count": 48,
                    "critic_request_max_tokens": HINDSIGHT_CRITIC_MAX_GENERATE_TOKENS,
                    "critic_finish_reason": "stop",
                    "critic_guided_decoding_schema_sha256": schema_hash,
                    "critic_scores": [0.8, -0.3],
                    "critic_uncertainties": [0.1, 0.2],
                },
            )
        )
    return rows


def valid_diagnostics():
    return {
        "critic_model_call_attempts": 16,
        "critic_fallback_count": 0,
        "critic_invalid_ratio": 0.0,
        "nontrivial_turn_variation": True,
        "all_advantages_zero": False,
    }


class FakeSkyRLTrainer:
    def convert_to_training_input(self, generator_output, uids, teacher_prompts=None, oracle_guidelines=None):
        return SimpleNamespace(metadata={})

    def compute_advantages_and_returns(self, data):
        data.order.append("skyrl_advantages")
        return data

    def train_critic_and_policy(self, data):
        data.order.append("optimizer")
        return {"policy_update_steps": 1}


class ConfigDict(dict):
    """Small OmegaConf-like fixture for the trainer paths exercised here."""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


class Harness(TurnCreditTrainerMixin, FakeSkyRLTrainer):
    def __init__(self, records, diagnostics):
        self.records = records
        self.diagnostics = diagnostics
        self.events = []
        self.cfg = ConfigDict(
            turn_credit=ConfigDict(condition="hindsight"),
            trainer=ConfigDict(
                turn_credit=ConfigDict(condition="hindsight", provenance_path=None),
                terminal_rlsd=ConfigDict(enabled=False),
            )
        )
        self.global_step = 1

    def _apply_turn_credit(self, data):
        data.metadata["turn_credit_diagnostics"] = dict(self.diagnostics)
        data.metadata["turn_metadata"] = [{} for _ in self.records]
        return data, self.records, self.diagnostics

    def _write_provenance(self, path, records, diagnostics, step):
        self.events.append(("provenance_fsync", len(records), step))

    def _append_pilot_accounting_event(self, event):
        self.events.append((event["event"], event))


class ConvertHarness(TurnCreditTrainerMixin, FakeSkyRLTrainer):
    def __init__(self):
        self.cfg = ConfigDict(
            turn_credit=ConfigDict(condition="hindsight"),
            trainer=ConfigDict(seed=17, turn_credit=ConfigDict(condition="hindsight")),
        )

def make_data():
    return SimpleNamespace(
        metadata={"turn_credit_condition": "hindsight"},
        order=[],
    )


class Task95HindsightPreOptimizerGateTests(unittest.TestCase):
    def setUp(self):
        self.old_gate = os.environ.get("TASK95_HINDSIGHT_STRICT_GATE")
        os.environ["TASK95_HINDSIGHT_STRICT_GATE"] = "1"

    def tearDown(self):
        if self.old_gate is None:
            os.environ.pop("TASK95_HINDSIGHT_STRICT_GATE", None)
        else:
            os.environ["TASK95_HINDSIGHT_STRICT_GATE"] = self.old_gate

    def test_valid_full_batch_passes_before_optimizer(self):
        trainer = Harness(valid_records(), valid_diagnostics())
        data = make_data()
        prepared = trainer.compute_advantages_and_returns(data)
        trainer.train_critic_and_policy(prepared)
        self.assertEqual(data.order, ["skyrl_advantages", "optimizer"])
        self.assertEqual(trainer.events[0][0], "provenance_fsync")
        self.assertEqual(trainer.events[1][0], "task95_hindsight_pre_optimizer_gate_passed")

    def test_top_level_grpo_nested_hindsight_is_rejected_before_any_scoring_or_optimizer(self):
        trainer = Harness(valid_records(), valid_diagnostics())
        trainer.cfg["turn_credit"]["condition"] = "grpo"
        data = make_data()
        with self.assertRaisesRegex(RuntimeError, "method identity mismatch"):
            trainer.compute_advantages_and_returns(data)
        self.assertEqual(data.order, [])
        self.assertNotIn("optimizer", data.order)
        self.assertEqual(trainer.events, [])

    def test_training_metadata_must_match_both_effective_config_paths(self):
        trainer = Harness(valid_records(), valid_diagnostics())
        data = make_data()
        data.metadata["turn_credit_condition"] = "grpo"
        with self.assertRaisesRegex(RuntimeError, "training_metadata"):
            trainer.compute_advantages_and_returns(data)
        self.assertEqual(data.order, [])
        self.assertNotIn("optimizer", data.order)

    def test_production_conversion_writes_hindsight_metadata(self):
        trainer = ConvertHarness()
        training_input = trainer.convert_to_training_input(
            {"turn_metadata": [{"turn_index": 0}]}, ["uid-1"]
        )
        self.assertEqual(training_input.metadata["turn_credit_condition"], "hindsight")
        self.assertEqual(training_input.metadata["turn_metadata"], [{"turn_index": 0}])
        self.assertEqual(training_input.metadata["turn_credit_seed"], 17)

    def test_strict_gate_must_be_enabled_before_optimizer_path(self):
        trainer = Harness(valid_records(), valid_diagnostics())
        data = make_data()
        os.environ.pop("TASK95_HINDSIGHT_STRICT_GATE", None)
        with self.assertRaisesRegex(RuntimeError, "strict pre-optimizer"):
            trainer.compute_advantages_and_returns(data)
        self.assertEqual(data.order, [])

    def test_one_invalid_critic_row_blocks_optimizer_after_fsync(self):
        records = valid_records()
        records[5].metadata["critic_parse_valid"] = False
        records[5].metadata["critic_fallback_reason"] = "JSONDecodeError"
        trainer = Harness(records, valid_diagnostics())
        data = make_data()
        with self.assertRaisesRegex(RuntimeError, "pre-optimizer method gate failed"):
            prepared = trainer.compute_advantages_and_returns(data)
            trainer.train_critic_and_policy(prepared)
        self.assertEqual(data.order, ["skyrl_advantages"])
        self.assertEqual(trainer.events[0][0], "provenance_fsync")
        self.assertEqual(trainer.events[1][0], "task95_hindsight_pre_optimizer_gate_failed")

    def test_missing_or_truncated_raw_response_evidence_blocks(self):
        records = valid_records()
        records[0].metadata["critic_raw_response_sha256"] = "bad"
        records[0].metadata["critic_generated_token_count"] = 1025
        errors = _task95_hindsight_batch_gate_errors(records, valid_diagnostics())
        self.assertTrue(any("SHA256" in error for error in errors))
        self.assertTrue(any("budget/count" in error for error in errors))

    def test_schema_and_turn_alignment_must_match(self):
        records = valid_records()
        records[0].metadata["critic_guided_decoding_schema_sha256"] = "0" * 64
        records[1].turns[1].turn_index = 0
        errors = _task95_hindsight_batch_gate_errors(records, valid_diagnostics())
        self.assertTrue(any("schema hash" in error for error in errors))
        self.assertTrue(any("turn indices" in error for error in errors))

    def test_duplicate_rollout_ids_block(self):
        records = valid_records()
        records[1].rollout_id = records[0].rollout_id
        self.assertTrue(any("duplicated" in error for error in _task95_hindsight_batch_gate_errors(records, valid_diagnostics())))

    def test_zero_advantage_batch_does_not_claim_hindsight_signal(self):
        diagnostics = valid_diagnostics()
        diagnostics["all_advantages_zero"] = True
        errors = _task95_hindsight_batch_gate_errors(valid_records(), diagnostics)
        self.assertTrue(any("all episode advantages are zero" in error for error in errors))

    def test_wrong_batch_size_or_fallback_count_blocks(self):
        diagnostics = valid_diagnostics()
        diagnostics["critic_fallback_count"] = 1
        errors = _task95_hindsight_batch_gate_errors(valid_records()[:-1], diagnostics)
        self.assertTrue(any("expected 16 rollout rows" in error for error in errors))
        self.assertTrue(any("fallback count" in error for error in errors))

    def test_critic_uses_task16_model_while_policy_stays_m2(self):
        with tempfile.TemporaryDirectory() as root:
            m2 = Path(root) / "m2"
            critic = Path(root) / "task16-qwen3"
            m2.mkdir()
            critic.mkdir()
            old_m2, old_critic = task96_trainer.TASK95_M2_POLICY_MODEL_ROOT, task96_trainer.TASK95_TASK16_CRITIC_MODEL_ROOT
            old_tree = os.environ.get("TASK95_HINDSIGHT_CRITIC_TREE_SHA256")
            old_config = os.environ.get("TASK95_HINDSIGHT_CRITIC_CONFIG_SHA256")
            task96_trainer.TASK95_M2_POLICY_MODEL_ROOT = m2
            task96_trainer.TASK95_TASK16_CRITIC_MODEL_ROOT = critic
            os.environ["TASK95_HINDSIGHT_CRITIC_TREE_SHA256"] = "a" * 64
            os.environ["TASK95_HINDSIGHT_CRITIC_CONFIG_SHA256"] = "b" * 64
            cfg = ConfigDict(trainer=ConfigDict(policy=ConfigDict(model=ConfigDict(path=str(m2)))))
            try:
                result = _configure_task95_hindsight_critic_model(cfg)
                self.assertEqual(result, critic.resolve())
                self.assertEqual(Path(cfg.trainer.policy.model.path), critic.resolve())
                self.assertEqual(m2, task96_trainer.TASK95_M2_POLICY_MODEL_ROOT)
            finally:
                task96_trainer.TASK95_M2_POLICY_MODEL_ROOT = old_m2
                task96_trainer.TASK95_TASK16_CRITIC_MODEL_ROOT = old_critic
                for key, value in (("TASK95_HINDSIGHT_CRITIC_TREE_SHA256", old_tree), ("TASK95_HINDSIGHT_CRITIC_CONFIG_SHA256", old_config)):
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value

    def test_critic_hub_identity_is_exactly_frozen_task16_revision(self):
        task96_trainer._validate_task95_critic_hub_identity(
            task96_trainer.TASK95_TASK16_CRITIC_HF_REPO_ID,
            task96_trainer.TASK95_TASK16_CRITIC_HF_REVISION,
        )
        with self.assertRaisesRegex(RuntimeError, "Hub identity differs"):
            task96_trainer._validate_task95_critic_hub_identity("Qwen/Qwen3-8B", "0" * 40)

    def test_critic_model_configuration_rejects_non_m2_policy(self):
        with tempfile.TemporaryDirectory() as root:
            m2 = Path(root) / "m2"
            critic = Path(root) / "task16-qwen3"
            other = Path(root) / "other"
            for path in (m2, critic, other):
                path.mkdir()
            old_m2, old_critic = task96_trainer.TASK95_M2_POLICY_MODEL_ROOT, task96_trainer.TASK95_TASK16_CRITIC_MODEL_ROOT
            task96_trainer.TASK95_M2_POLICY_MODEL_ROOT = m2
            task96_trainer.TASK95_TASK16_CRITIC_MODEL_ROOT = critic
            cfg = ConfigDict(trainer=ConfigDict(policy=ConfigDict(model=ConfigDict(path=str(other)))))
            try:
                with self.assertRaisesRegex(RuntimeError, "not the frozen M2"):
                    _configure_task95_hindsight_critic_model(cfg)
            finally:
                task96_trainer.TASK95_M2_POLICY_MODEL_ROOT = old_m2
                task96_trainer.TASK95_TASK16_CRITIC_MODEL_ROOT = old_critic


if __name__ == "__main__":
    unittest.main(verbosity=2)
