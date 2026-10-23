from __future__ import annotations

import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
TASK121_RUNTIME = REPO_ROOT / "handoff/task121/runtime"
TASK122_RUNTIME = REPO_ROOT / "handoff/task122/runtime"
for entry in (str(TASK122_RUNTIME), str(TASK121_RUNTIME)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from task122_eval_key_contract import build_ordered_slot_keys  # noqa: E402
from task121_posthoc_validator import (  # noqa: E402
    Task121ValidationError,
    validate_key_contract as task121_validate_key_contract,
)
from handoff.task145.runtime.task145_eval_contract import (  # noqa: E402
    EXPECTED_CONDITIONS,
    EXPECTED_KEYS_PER_MODEL,
    EXPECTED_TASKS,
    SCHEMA,
    Task145ContractError,
    build_eval_run,
    canonical_sha256,
    load_frozen_contract,
    normalize_key,
    validate_eval_run,
)


def frozen_contract():
    return load_frozen_contract()


def synthetic_records(contract, *, non_scored=None):
    """Deterministic synthetic bits; no model output or task truth is read."""
    non_scored = non_scored or {}
    result = {}
    for condition_index, condition in enumerate(EXPECTED_CONDITIONS):
        rows = []
        for ordinal, key in enumerate(contract["ordered_keys"]):
            # Deliberately synthetic periodic outcomes, unrelated to any task label.
            reward = int((ordinal + 2 * condition_index) % 5 in (0, 1))
            stage = "VERIFIER"
            status = "TASK_SUCCESS" if reward else "TASK_FAILURE"
            final_reward = reward
            override = non_scored.get((condition, key))
            if override:
                stage, status, final_reward = override
            rows.append({
                "key": list(key) if ordinal % 2 else tuple(key),
                "stage": stage,
                "status": status,
                "reward": final_reward,
            })
        result[condition] = rows
    return result


def build_synthetic_run(contract=None, *, non_scored=None):
    contract = contract or frozen_contract()
    return build_eval_run(
        contract,
        synthetic_records(contract, non_scored=non_scored),
        run_id="TASK145-SYNTHETIC-CPU-PIPELINE",
        evidence_class="SYNTHETIC",
    )


def reseal(payload):
    changed = copy.deepcopy(payload)
    changed.pop("content_sha256", None)
    changed["content_sha256"] = canonical_sha256(changed)
    return changed


class Task145FrozenManifestTests(unittest.TestCase):
    def test_actual_task122_manifest_produces_exact_task122_helper_96_keys(self):
        contract = frozen_contract()
        manifest = json.loads(
            (REPO_ROOT / "handoff/task122/TASK122_FROZEN_EVAL_MANIFEST.json").read_text(encoding="utf-8")
        )
        helper_keys = build_ordered_slot_keys(
            [row["task_id"] for row in manifest["candidates"]],
            manifest["planned_evaluation"]["slot_order"],
        )
        self.assertEqual(len(contract["ordered_keys"]), EXPECTED_KEYS_PER_MODEL)
        self.assertEqual(len(set(contract["ordered_keys"])), EXPECTED_KEYS_PER_MODEL)
        self.assertEqual(contract["ordered_keys"], helper_keys)
        self.assertEqual(len(contract["task_ids"]), EXPECTED_TASKS)
        self.assertEqual(contract["key_order_sha256"], canonical_sha256([list(k) for k in helper_keys]))

    def test_task121_fixed_40_slot_validator_is_not_misused_for_96_keys(self):
        contract = frozen_contract()
        rows = [
            {"task_id": task, "seed": seed, "slot": slot}
            for task, seed, slot in contract["ordered_keys"]
        ]
        with self.assertRaises(Task121ValidationError):
            task121_validate_key_contract(rows, contract["ordered_keys"])

    def test_task121_normalizer_strict_list_tuple_and_exact_integer_semantics(self):
        key = ["task_000000_abcd1234", 311, 0]
        self.assertEqual(normalize_key(key), normalize_key(tuple(key)))
        for invalid in (
            "task,311,0", ["task", 311], ["", 311, 0],
            ["task", True, 0], ["task", 311, False], ["task", 311.0, 0],
        ):
            with self.subTest(key=invalid), self.assertRaises(Task145ContractError):
                normalize_key(invalid)

    def test_read_only_model_configuration_preserves_lineage_and_no_load_authority(self):
        contract = frozen_contract()
        self.assertEqual([row["name"] for row in contract["model_conditions"]], list(EXPECTED_CONDITIONS))
        boundaries = {row["name"]: row["lineage_boundary"] for row in contract["model_conditions"]}
        self.assertIn("not raw Qwen3-8B", boundaries["M0"])
        self.assertIn("PARTIAL", boundaries["M3"])
        self.assertIn("post-hoc", boundaries["M2_POSTHOC_CANDIDATE"])
        manifest = json.loads((REPO_ROOT / "handoff/task122/TASK122_FROZEN_EVAL_MANIFEST.json").read_text())
        self.assertTrue(all(row["model_load_authorized"] is False for row in manifest["model_conditions"]))
        self.assertEqual(contract["execution_authorized"], False)
        self.assertEqual(contract["claim_created"], False)
        self.assertEqual(contract["request_budget"]["planned_upper_bound_requests_per_model"], 768)
        self.assertEqual(contract["request_budget"]["planned_upper_bound_requests_all_models"], 2304)


class Task145BuilderValidatorPipelineTests(unittest.TestCase):
    def setUp(self):
        self.contract = frozen_contract()
        self.input_records = synthetic_records(self.contract)
        self.payload = build_eval_run(
            self.contract,
            self.input_records,
            run_id="TASK145-SYNTHETIC-CPU-PIPELINE",
            evidence_class="SYNTHETIC",
        )

    def test_builder_json_roundtrip_validator_and_synthetic_lineage(self):
        roundtrip = json.loads(json.dumps(self.payload, ensure_ascii=False))
        result = validate_eval_run(roundtrip, self.contract)
        self.assertEqual(roundtrip["schema"], SCHEMA)
        self.assertEqual(roundtrip["evidence_class"], "SYNTHETIC")
        self.assertTrue(all(row["evidence_class"] == "SYNTHETIC" for row in roundtrip["records"]))
        self.assertEqual(result["recorded_records"], 288)
        self.assertEqual(result["expected_keys_per_condition"], 96)
        self.assertTrue(result["all_manifest_keys_present_once_per_condition"])
        self.assertEqual(result["scientific_evidence_status"], "SYNTHETIC_PIPELINE_TEST_ONLY")
        self.assertFalse(result["claim_created"])
        self.assertFalse(result["model_loaded"])

    def test_three_model_task_macro_and_all_pairwise_four_cells(self):
        result = validate_eval_run(self.payload, self.contract)
        metrics = result["metrics_by_condition"]
        for name in EXPECTED_CONDITIONS:
            with self.subTest(condition=name):
                self.assertEqual(metrics[name]["scored_slots"], 96)
                self.assertEqual(len(metrics[name]["per_task"]), 24)
                self.assertIsNotNone(metrics[name]["task_macro_success_rate"])
                self.assertEqual(metrics[name]["task_macro_status"], "COMPLETE_24_TASKS_X_4_SLOTS")
                self.assertAlmostEqual(
                    metrics[name]["task_macro_success_rate"],
                    sum(row["success_rate"] for row in metrics[name]["per_task"]) / 24,
                )
        self.assertEqual(len(result["paired_comparisons"]), 3)
        for comparison in result["paired_comparisons"]:
            self.assertEqual(comparison["comparable_pairs"], 96)
            self.assertEqual(comparison["excluded_non_scored_pairs"], 0)
            self.assertEqual(sum(comparison["four_cell_counts"].values()), 96)
            self.assertIsNotNone(comparison["task_macro_success_difference_left_minus_right"])

    def test_builder_rejects_duplicate_missing_foreign_task_seed_and_slot(self):
        cases = {
            "duplicate": lambda rows: rows.__setitem__(1, dict(rows[0])),
            "missing": lambda rows: rows.pop(),
            "wrong_task": lambda rows: rows[0].__setitem__("key", ("task_000000_deadbeef", 311, 0)),
            "wrong_seed": lambda rows: rows[0].__setitem__("key", (rows[0]["key"][0], 999, rows[0]["key"][2])),
            "wrong_slot": lambda rows: rows[0].__setitem__("key", (rows[0]["key"][0], rows[0]["key"][1], 9)),
        }
        for label, mutate in cases.items():
            with self.subTest(case=label):
                rows = copy.deepcopy(self.input_records)
                mutate(rows["M0"])
                with self.assertRaises(Task145ContractError):
                    build_eval_run(self.contract, rows, run_id="synthetic-invalid", evidence_class="SYNTHETIC")

    def test_validator_rejects_missing_duplicate_and_foreign_record_keys(self):
        cases = {
            "duplicate_and_missing": lambda records: records.__setitem__(1, dict(records[0])),
            "foreign_task": lambda records: records[0].__setitem__("task_id", "task_000000_deadbeef"),
            "wrong_seed": lambda records: records[0].__setitem__("seed", 777),
            "wrong_slot": lambda records: records[0].__setitem__("slot", 7),
            "bool_seed": lambda records: records[0].__setitem__("seed", True),
        }
        for label, mutate in cases.items():
            with self.subTest(case=label):
                changed = copy.deepcopy(self.payload)
                mutate(changed["records"])
                changed = reseal(changed)
                with self.assertRaises(Task145ContractError):
                    validate_eval_run(changed, self.contract)
        removed = copy.deepcopy(self.payload)
        removed["records"].pop()
        removed = reseal(removed)
        with self.assertRaisesRegex(Task145ContractError, "exactly 288"):
            validate_eval_run(removed, self.contract)

    def test_illegal_stage_status_and_reward_combinations_fail_closed(self):
        invalids = [
            ("TASK_SUCCESS", "GENERATION", 1),
            ("TASK_FAILURE", "VERIFIER", 1),
            ("PARSER_FAILURE", "PARSER", 0),
            ("TIMEOUT", "NOT_STARTED", None),
            ("NOT_RUN", "PREFLIGHT", None),
            ("UNKNOWN_STATUS", "VERIFIER", 0),
            ("TASK_SUCCESS", "UNKNOWN_STAGE", 1),
        ]
        for status, stage, reward in invalids:
            with self.subTest(status=status, stage=stage):
                changed = copy.deepcopy(self.input_records)
                changed["M0"][0].update(status=status, stage=stage, reward=reward)
                with self.assertRaises(Task145ContractError):
                    build_eval_run(self.contract, changed, run_id="synthetic-invalid", evidence_class="SYNTHETIC")

    def test_execution_failures_and_not_run_remain_unscored_not_zero(self):
        overrides = {
            ("M0", self.contract["ordered_keys"][0]): ("GENERATION", "TIMEOUT", None),
            ("M0", self.contract["ordered_keys"][1]): ("PREFLIGHT", "INVALID_ENVIRONMENT", None),
            ("M3", self.contract["ordered_keys"][2]): ("PARSER", "PARSER_FAILURE", None),
            ("M3", self.contract["ordered_keys"][3]): ("NOT_STARTED", "NOT_RUN", None),
            ("M2_POSTHOC_CANDIDATE", self.contract["ordered_keys"][4]): ("GENERATION", "RUNTIME_FAILURE", None),
        }
        rows = synthetic_records(self.contract, non_scored=overrides)
        payload = build_eval_run(self.contract, rows, run_id="TASK145-SYNTHETIC-PARTIAL", evidence_class="SYNTHETIC")
        result = validate_eval_run(payload, self.contract)
        self.assertFalse(result["fully_scored_complete_run"])
        self.assertEqual(result["metrics_by_condition"]["M0"]["scored_slots"], 94)
        self.assertEqual(result["metrics_by_condition"]["M0"]["non_scored_status_counts"]["TIMEOUT"], 1)
        self.assertEqual(result["metrics_by_condition"]["M0"]["non_scored_status_counts"]["INVALID_ENVIRONMENT"], 1)
        self.assertIsNone(result["metrics_by_condition"]["M0"]["task_macro_success_rate"])
        self.assertIsNone(result["metrics_by_condition"]["M3"]["task_macro_success_rate"])
        self.assertEqual(result["metrics_by_condition"]["M3"]["non_scored_status_counts"]["PARSER_FAILURE"], 1)
        self.assertEqual(result["metrics_by_condition"]["M3"]["non_scored_status_counts"]["NOT_RUN"], 1)
        self.assertEqual(result["metrics_by_condition"]["M2_POSTHOC_CANDIDATE"]["non_scored_status_counts"]["RUNTIME_FAILURE"], 1)
        self.assertEqual(result["metrics_by_condition"]["M0"]["successes"], 37)
        self.assertEqual(sum(result["paired_comparisons"][0]["four_cell_counts"].values()), 92)
        self.assertEqual(result["paired_comparisons"][0]["excluded_non_scored_pairs"], 4)

    def test_identity_and_evidence_class_tampering_is_rejected(self):
        changed = copy.deepcopy(self.payload)
        changed["model_conditions"][0]["model_tree_sha256"] = "0" * 64
        changed = reseal(changed)
        with self.assertRaisesRegex(Task145ContractError, "model_conditions"):
            validate_eval_run(changed, self.contract)
        changed = copy.deepcopy(self.payload)
        changed["records"][0]["evidence_class"] = "OBSERVED"
        changed = reseal(changed)
        with self.assertRaisesRegex(Task145ContractError, "evidence_class"):
            validate_eval_run(changed, self.contract)
        changed = copy.deepcopy(self.payload)
        changed["manifest_sha256"] = "0" * 64
        changed = reseal(changed)
        with self.assertRaisesRegex(Task145ContractError, "manifest_sha256"):
            validate_eval_run(changed, self.contract)

    def test_content_digest_and_unexpected_fields_are_rejected(self):
        changed = copy.deepcopy(self.payload)
        changed["records"][0]["reward"] = 0 if changed["records"][0]["reward"] else 1
        with self.assertRaisesRegex(Task145ContractError, "content SHA256"):
            validate_eval_run(changed, self.contract)
        changed = copy.deepcopy(self.payload)
        changed["unbound_field"] = "not allowed"
        changed = reseal(changed)
        with self.assertRaises(Task145ContractError):
            validate_eval_run(changed, self.contract)

    def test_unverified_observed_provenance_is_rejected(self):
        with self.assertRaisesRegex(Task145ContractError, "not authenticated"):
            build_eval_run(
                self.contract,
                self.input_records,
                run_id="UNAUTHENTICATED-OBSERVED-RECORDS",
                evidence_class="OBSERVED",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
