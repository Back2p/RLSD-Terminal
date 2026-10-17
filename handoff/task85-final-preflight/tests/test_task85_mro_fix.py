import hashlib
import json
import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from omegaconf import OmegaConf


HANDOFF = Path(__file__).resolve().parents[1]
COMPOSED_ROOT = HANDOFF / "source/task85_composed"
COMPOSED_SKYRL = COMPOSED_ROOT / "skyrl_train"
TASK83_RUNNER = HANDOFF / "source/task83_v2/n20_exec/turn_credit_pilot_train.py"
MANIFEST = HANDOFF / "TASK85_B0_B1_MANIFEST.json"
MANIFEST_SHA256 = hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
MANIFEST_DATA = json.loads(MANIFEST.read_text(encoding="utf-8"))
TASK_IDS = tuple(task["task_id"] for task in MANIFEST_DATA["batches"][0]["tasks"])

for path in (str(COMPOSED_ROOT), str(TASK83_RUNNER.parent)):
    if path not in sys.path:
        sys.path.insert(0, path)

import turn_credit_pilot_train as task83_pilot
from task85_runtime import install_task85_experiment_builder
import task85_runtime_entrypoint
import task85_runtime
import skyrl_train.task85_diagnostic_sampler as task85_sampler_module
import skyrl_train.trainer as composed_trainer_module
from skyrl_train.dataset import PromptDataset
from skyrl_train.task85_diagnostic_sampler import Task85FixedTwoBatchSampler
from skyrl_train.trainer import RayPPOTrainer


class TinyTokenizer:
    eos_token_id = 999
    eos_token = "<eos>"

    def apply_chat_template(self, messages, add_generation_prompt=False, tokenize=True, **kwargs):
        if tokenize:
            return [101, 102] if add_generation_prompt else [101]
        return "|".join(message.get("content", "") for message in messages)


install_task85_experiment_builder(task83_pilot)


class Task85ActualTrainerMROTests(unittest.TestCase):
    def setUp(self):
        action_format_dir = os.environ.get("TASK85_TEST_ACTION_FORMAT_DIR")
        if action_format_dir and action_format_dir not in sys.path:
            sys.path.insert(0, action_format_dir)
        self.temp = tempfile.TemporaryDirectory(prefix="task85-mro-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.data_path = self.root / "train.json"
        records = []
        for index, task_id in enumerate(TASK_IDS):
            records.append(
                {
                    "prompt": [{"role": "user", "content": f"frozen question {task_id}"}],
                    "env_class": "termigen_formal_v23_h8_screen",
                    "extra_info": {
                        "task_id": task_id,
                        "task_instruction": f"frozen task {index}",
                        "schedule_update": 1,
                    },
                    "env_config": {"source_index": index},
                }
            )
        self.data_path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
        self.dataset = PromptDataset(
            data_files=[str(self.data_path)],
            tokenizer=TinyTokenizer(),
            max_prompt_length=1024,
            num_workers=1,
        )

    def make_cfg(self):
        return OmegaConf.create(
            {
                "trainer": {
                    "seed": 17,
                    "train_batch_size": 4,
                    "eval_batch_size": 4,
                    "export_path": str(self.root / "ordinary-task83-export-placeholder"),
                    "epochs": 1,
                    "resume_mode": "none",
                    "ckpt_interval": 0,
                    "hf_save_interval": -1,
                    "eval_before_train": False,
                    "eval_interval": 0,
                    "dump_data_batch": False,
                    "update_ref_every_epoch": False,
                    "placement": {"colocate_all": False},
                    "algorithm": {
                        "use_kl_in_reward": False,
                        "advantage_batch_normalize": False,
                    },
                    "turn_credit": {
                        "condition": "grpo",
                        "save_final_export": True,
                        "accounting_path": str(self.root / "accounting.jsonl"),
                    },
                },
                "generator": {"n_samples_per_prompt": 4},
                "environment": {"env_class": "termigen_formal_v23_h8_screen"},
            }
        )

    def make_trainer(self, diagnostic, train_dataset=None):
        cfg = self.make_cfg()
        env = {}
        if diagnostic:
            env = {
                "TASK84_DIAGNOSTICS_DIR": str(self.root / "diagnostics"),
                "TASK84_B0_U1_B1_GUARD": "1",
                "TASK84_B0_TASK_IDS_JSON": json.dumps(TASK_IDS),
                "TASK84_B1_TASK_IDS_JSON": json.dumps(TASK_IDS),
                "TASK85_FIXED_B0_B1_SAMPLER": "1",
                "TASK85_B0_B1_MANIFEST_PATH": str(MANIFEST),
                "TASK85_B0_B1_MANIFEST_SHA256": MANIFEST_SHA256,
            }
        with patch.dict("os.environ", env, clear=True):
            experiment_cls = task83_pilot.build_experiment_classes()
            experiment = experiment_cls.__new__(experiment_cls)
            trainer = experiment.get_trainer(
                cfg=cfg,
                tracker=None,
                tokenizer=TinyTokenizer(),
                train_dataset=self.dataset if train_dataset is None else train_dataset,
                eval_dataset=None,
                inference_engine_client=None,
                generator=None,
                colocate_pg=None,
            )
        return trainer, cfg

    def test_actual_task83_class_builder_mro_uses_samplerfix_for_two_batches(self):
        trainer, _ = self.make_trainer(diagnostic=True)
        self.assertEqual(Path(task83_pilot.__file__).resolve(), TASK83_RUNNER.resolve())
        self.assertEqual(Path(composed_trainer_module.__file__).resolve(), (COMPOSED_SKYRL / "trainer.py").resolve())
        self.assertEqual(Path(task85_runtime.__file__).resolve(), (COMPOSED_ROOT / "task85_runtime.py").resolve())
        self.assertEqual(
            Path(task85_runtime_entrypoint.__file__).resolve(),
            (COMPOSED_ROOT / "task85_runtime_entrypoint.py").resolve(),
        )

        self.assertEqual(
            Path(task85_sampler_module.__file__).resolve(),
            (COMPOSED_SKYRL / "task85_diagnostic_sampler.py").resolve(),
        )
        mro_names = [cls.__name__ for cls in trainer.__class__.__mro__]
        self.assertIn("Task85DiagnosticTrainerMixin", mro_names)
        self.assertIn("TurnCreditTrainerMixin", mro_names)
        self.assertIn("RayPPOTrainer", mro_names)
        self.assertEqual(
            mro_names[:5],
            [
                "TurnCreditTrainer",
                "Task85DiagnosticTrainerMixin",
                "TurnCreditTrainerMixin",
                "RayPPOTrainer",
                "object",
            ],
        )
        self.assertLess(mro_names.index("Task85DiagnosticTrainerMixin"), mro_names.index("TurnCreditTrainerMixin"))
        self.assertLess(mro_names.index("TurnCreditTrainerMixin"), mro_names.index("RayPPOTrainer"))
        self.assertIsInstance(trainer.train_dataloader.sampler, Task85FixedTwoBatchSampler)

        batches = list(trainer.train_dataloader)
        self.assertEqual(len(batches), 2)
        sampler = trainer._task85_fixed_sampler
        all_bindings = []
        all_runtime_ids = []
        for policy_version, batch in enumerate(batches):
            input_attestation = sampler.attest_batch(batch, policy_version)
            self.assertEqual(input_attestation["task_ids"], list(TASK_IDS))
            generator_input, _trainer_group_uids = trainer._prepare_generator_input(4, batch)
            root_attestation = sampler.prepare_generator_runtime_roots(
                generator_input,
                policy_version,
                self.root / "diagnostics",
            )
            self.assertFalse(root_attestation["sampling_seed_inputs_changed"])
            self.assertFalse(root_attestation["prompt_or_task_inputs_changed"])
            self.assertEqual(len(root_attestation["roots_by_manifest_slot_uid"]), 16)

            # Synthetic UUID rows exercise only the production identity binder;
            # no generator, environment, model, or rollout is invoked here.
            fake_metadata = []
            for task_id in TASK_IDS:
                for sample_index in range(4):
                    fake_metadata.append(
                        {
                            "task_id": task_id,
                            "rollout_id": uuid.uuid4().hex,
                            "sample_index": sample_index,
                            "seed": 17,
                        }
                    )
            mapping = sampler.attest_runtime_rollouts(fake_metadata, policy_version)
            self.assertEqual(mapping["mapping_count"], 16)
            self.assertFalse(mapping["manifest_slot_uids_are_runtime_uuids"])
            self.assertTrue(mapping["runtime_uuid_batch_disjoint_from_prior_batches"])
            self.assertEqual(
                [row["task_id"] for row in mapping["rollout_uid_mapping"]],
                [task_id for task_id in TASK_IDS for _ in range(4)],
            )
            self.assertEqual(
                [row["sample_index"] for row in mapping["rollout_uid_mapping"]],
                [sample for _task_id in TASK_IDS for sample in range(4)],
            )
            self.assertEqual(
                len({row["manifest_slot_uid"] for row in mapping["rollout_uid_mapping"]}),
                16,
            )
            runtime_ids = [row["runtime_rollout_uuid"] for row in mapping["rollout_uid_mapping"]]
            self.assertEqual(len(set(runtime_ids)), 16)
            self.assertTrue(all(len(value) == 32 for value in runtime_ids))
            all_runtime_ids.extend(runtime_ids)
            all_bindings.append(mapping)

        self.assertEqual(len(batches), 2, "fixed sampler must not produce a third batch")
        self.assertEqual(len(all_runtime_ids), 32)
        self.assertEqual(len(set(all_runtime_ids)), 32)
        self.assertTrue(set(all_runtime_ids[:16]).isdisjoint(all_runtime_ids[16:]))
        self.assertEqual(
            [row["manifest_slot_uid"] for batch in all_bindings for row in batch["rollout_uid_mapping"]],
            [slot["rollout_uid"] for version in (0, 1) for slot in sampler._manifest_slots[version]],
        )
        for task_id in TASK_IDS:
            first = next(row for row in batches[0] if row["env_extras"]["extra_info"]["task_id"] == task_id)
            second = next(row for row in batches[1] if row["env_extras"]["extra_info"]["task_id"] == task_id)
            self.assertEqual(
                hashlib.sha256(
                    json.dumps(
                        {"prompt": first["prompt"], "env_class": first["env_class"], "env_extras": first["env_extras"]},
                        sort_keys=True,
                        separators=(",", ":"),
                        ensure_ascii=False,
                        allow_nan=False,
                    ).encode("utf-8")
                ).hexdigest(),
                hashlib.sha256(
                    json.dumps(
                        {"prompt": second["prompt"], "env_class": second["env_class"], "env_extras": second["env_extras"]},
                        sort_keys=True,
                        separators=(",", ":"),
                        ensure_ascii=False,
                        allow_nan=False,
                    ).encode("utf-8")
                ).hexdigest(),
            )

    def test_actual_task85_entrypoint_resolves_frozen_runner_without_calling_training_main(self):
        original_builder = task83_pilot.build_experiment_classes
        self.addCleanup(setattr, task83_pilot, "build_experiment_classes", original_builder)
        with patch.object(task83_pilot, "main", Mock(return_value=None)) as frozen_main:
            task85_runtime_entrypoint.main()
        frozen_main.assert_called_once_with()
        self.assertEqual(Path(task83_pilot.__file__).resolve(), TASK83_RUNNER.resolve())
        self.assertEqual(
            Path(task85_runtime_entrypoint.__file__).resolve(),
            (COMPOSED_ROOT / "task85_runtime_entrypoint.py").resolve(),
        )

    def test_non_diagnostic_mode_preserves_task83_mixin_loader(self):
        trainer, cfg = self.make_trainer(diagnostic=False)
        self.assertIsNone(trainer._task85_fixed_sampler)
        self.assertTrue(cfg.trainer.turn_credit.save_final_export)
        self.assertEqual(trainer.train_dataloader.num_workers, 0)
        self.assertNotIsInstance(trainer.train_dataloader.sampler, Task85FixedTwoBatchSampler)
        self.assertEqual(len(list(trainer.train_dataloader)), 1)

    def test_task85_override_disables_post_train_hf_export(self):
        trainer, cfg = self.make_trainer(diagnostic=True)
        self.assertFalse(cfg.trainer.turn_credit.save_final_export)
        self.assertEqual(cfg.trainer.ckpt_interval, 0)
        self.assertEqual(cfg.trainer.hf_save_interval, -1)
        trainer._task84_b1_complete = True
        trainer.save_models = Mock()
        with patch.object(RayPPOTrainer, "train", autospec=True, return_value="B1-complete") as base_train:
            result = trainer.train()
        self.assertEqual(result, "B1-complete")
        base_train.assert_called_once_with(trainer)
        trainer.save_models.assert_not_called()

    def test_non_diagnostic_task83_post_train_export_behavior_is_preserved(self):
        trainer, cfg = self.make_trainer(diagnostic=False)
        self.assertTrue(cfg.trainer.turn_credit.save_final_export)
        trainer.global_step = 1
        trainer.save_models = Mock()
        with patch.object(
            RayPPOTrainer,
            "train",
            autospec=True,
            return_value="ordinary-task83-complete",
        ) as base_train:
            result = trainer.train()
        self.assertEqual(result, "ordinary-task83-complete")
        base_train.assert_called_once_with(trainer)
        trainer.save_models.assert_called_once_with()

    @unittest.skipUnless(
        os.environ.get("TASK85_TEST_FROZEN_PARQUET")
        and os.environ.get("TASK85_TEST_TOKENIZER_PATH")
        and os.environ.get("TASK85_TEST_ACTION_FORMAT_DIR"),
        "requires frozen Task83 parquet and local tokenizer paths (tokenizer only; no model weights)",
    )
    def test_actual_frozen_parquet_batches_through_task83_trainer_mro(self):
        # This is a CPU-only tokenizer/dataset test. AutoTokenizer reads tokenizer
        # assets only; it does not instantiate Qwen model weights or touch CUDA.
        from transformers import AutoTokenizer

        action_format_dir = os.environ["TASK85_TEST_ACTION_FORMAT_DIR"]
        if action_format_dir not in sys.path:
            sys.path.insert(0, action_format_dir)
        from formal_v22_stage0a_action_format import ModeAwareTokenizer

        parquet_path = Path(os.environ["TASK85_TEST_FROZEN_PARQUET"])
        parquet_sha256 = hashlib.sha256(parquet_path.read_bytes()).hexdigest()
        self.assertEqual(
            parquet_sha256,
            MANIFEST_DATA["source_bindings"]["task83_train20_parquet_sha256"],
        )
        raw_tokenizer = AutoTokenizer.from_pretrained(
            os.environ["TASK85_TEST_TOKENIZER_PATH"],
            trust_remote_code=True,
            use_fast=True,
            local_files_only=True,
        )
        raw_tokenizer.padding_side = "left"
        if raw_tokenizer.pad_token is None:
            raw_tokenizer.pad_token = raw_tokenizer.eos_token
            raw_tokenizer.pad_token_id = raw_tokenizer.eos_token_id
        real_dataset = PromptDataset(
            data_files=[str(parquet_path)],
            tokenizer=ModeAwareTokenizer(raw_tokenizer, "current_thinking"),
            max_prompt_length=36608,
            num_workers=1,
        )
        trainer, _ = self.make_trainer(diagnostic=True, train_dataset=real_dataset)
        batches = list(trainer.train_dataloader)
        self.assertEqual(len(batches), 2)
        first = trainer._task85_fixed_sampler.attest_batch(batches[0], 0)
        second = trainer._task85_fixed_sampler.attest_batch(batches[1], 1)
        self.assertEqual(first["task_ids"], list(TASK_IDS))
        self.assertEqual(second["task_ids"], list(TASK_IDS))
        self.assertEqual(first["task_input_sha256"], second["task_input_sha256"])
        self.assertTrue(second["b0_b1_inputs_identical"])
        evidence = {
            "schema": "task85-real-parquet-mrofix-test-evidence-v1",
            "dataset_sha256": parquet_sha256,
            "manifest_sha256": MANIFEST_SHA256,
            "trainer_mro": [cls.__name__ for cls in trainer.__class__.__mro__],
            "batch_count": len(batches),
            "task_ids_by_batch": [first["task_ids"], second["task_ids"]],
            "task_input_sha256_by_batch": [first["task_input_sha256"], second["task_input_sha256"]],
            "tokenizer_only": True,
            "model_weights_loaded": False,
            "gpu_or_cuda_used": False,
        }
        print("TASK85_REAL_PARQUET_MROFIX_EVIDENCE=" + json.dumps(evidence, sort_keys=True))

    def test_b1_completes_without_scoring_second_update_checkpoint_or_export(self):
        shared = {"next_policy_version": 0, "synced_versions": []}
        trainer, _ = self.make_trainer(diagnostic=True)
        trainer.policy_model = SimpleNamespace(
            actor_infos=[SimpleNamespace(rank=SimpleNamespace(dp_size=1))],
            async_run_ray_method=Mock(return_value=["worker-result"]),
        )
        trainer.setup_policy_and_generator = Mock()
        trainer.tokenizer.decode = lambda _value: "<cpu-fixture>"

        class StubWeightsManager:
            def __init__(self, *_args, no_sync=False, **_kwargs):
                self.no_sync = no_sync

            def __enter__(self):
                if not self.no_sync:
                    self.last_synced_policy_version = shared["next_policy_version"]
                    shared["synced_versions"].append(self.last_synced_policy_version)
                return self

            def __exit__(self, *_exc):
                return False

            @property
            def _task84_next_policy_version(self):
                return shared["next_policy_version"]

            @property
            def last_synced_policy_version(self):
                return shared.get("last_synced_policy_version")

            @last_synced_policy_version.setter
            def last_synced_policy_version(self, value):
                shared["last_synced_policy_version"] = value

        class RolloutOnlyGenerator:
            def __init__(self):
                self.batch_versions = []
                self.uuids = []

            async def generate(self, generator_input):
                version = shared["last_synced_policy_version"]
                self.batch_versions.append(version)
                sample_counts = {}
                turn_metadata = []
                traces = []
                for env_extra in generator_input["env_extras"]:
                    extra = env_extra["extra_info"]
                    task_id = extra["task_id"]
                    sample_index = sample_counts.get(task_id, 0)
                    sample_counts[task_id] = sample_index + 1
                    rollout_uuid = uuid.uuid4().hex
                    self.uuids.append(rollout_uuid)
                    turn_metadata.append(
                        {"task_id": task_id, "rollout_id": rollout_uuid, "sample_index": sample_index, "seed": 17}
                    )
                    traces.append({"rollout_uid": f"fixture-v{version}-{len(traces)}", "turns": [{"sampled_token_ids": [101]}]})
                if version == 1:
                    trainer._task84_b1_complete = True
                return {
                    "turn_metadata": turn_metadata,
                    "task84_rollouts": traces,
                    "response_ids": [[101] for _ in turn_metadata],
                    "rollout_metrics": {},
                }

        generator = RolloutOnlyGenerator()
        trainer.generator = generator
        trainer.tracker = SimpleNamespace(log=Mock())
        trainer.postprocess_generator_output = Mock(side_effect=lambda output, _uids: output)

        class TrainingInput(dict):
            def __init__(self):
                super().__init__(sequences=[], custom_rewards=[], rm_rewards=[])
                self.metadata = {"uids": ["u"] * 16}

        training_input = TrainingInput()
        trainer.convert_to_training_input = Mock(return_value=training_input)
        trainer.fwd_logprobs_values_reward = Mock(side_effect=lambda batch: batch)
        trainer.compute_advantages_and_returns = Mock(side_effect=lambda batch: batch)
        optimizer_calls = []

        def one_update(_batch):
            optimizer_calls.append("U1")
            shared["next_policy_version"] = 1
            return {"status": "one CPU-fixture update"}

        trainer.train_critic_and_policy = Mock(side_effect=one_update)
        trainer.save_models = Mock()
        trainer.save_checkpoints = Mock()
        trainer.eval = Mock(side_effect=AssertionError("Task85 must not evaluate"))

        # Keep the complete bounded loop on CPU and replace only resource/Ray
        # boundaries. The actual Task83 class builder, MRO, dataloader, base
        # trainer loop, B1 branch, and mixin post-train hook all execute.
        diag_env = {
            "TASK84_DIAGNOSTICS_DIR": str(self.root / "diagnostics"),
            "TASK84_B0_U1_B1_GUARD": "1",
            "TASK84_B0_TASK_IDS_JSON": json.dumps(TASK_IDS),
            "TASK84_B1_TASK_IDS_JSON": json.dumps(TASK_IDS),
            "TASK85_FIXED_B0_B1_SAMPLER": "1",
            "TASK85_B0_B1_MANIFEST_PATH": str(MANIFEST),
            "TASK85_B0_B1_MANIFEST_SHA256": MANIFEST_SHA256,
        }
        with patch.dict("os.environ", diag_env, clear=True):
            with patch.object(composed_trainer_module, "InferenceWeightsManager", StubWeightsManager), patch.object(
                composed_trainer_module, "validate_task84_worker_guard_status", return_value=[{"guard": "ok"}]
            ), patch.object(
                composed_trainer_module, "validate_task84_worker_update_status", return_value=[{"update": "ok"}]
            ), patch.object(composed_trainer_module.ray, "get", side_effect=lambda value: value):
                trainer.train()

        self.assertEqual(generator.batch_versions, [0, 1])
        self.assertEqual(len(generator.uuids), 32)
        self.assertEqual(len(set(generator.uuids)), 32)
        self.assertEqual(optimizer_calls, ["U1"])
        trainer.postprocess_generator_output.assert_called_once()
        trainer.convert_to_training_input.assert_called_once()
        trainer.fwd_logprobs_values_reward.assert_called_once()
        trainer.compute_advantages_and_returns.assert_called_once()
        trainer.train_critic_and_policy.assert_called_once()
        trainer.eval.assert_not_called()
        trainer.save_checkpoints.assert_not_called()
        trainer.save_models.assert_not_called()
        self.assertEqual(trainer._task84_rollout_budget.batches.keys(), {0, 1})
        self.assertEqual(trainer._task84_rollout_budget.optimizer_attempted, True)
        self.assertEqual(trainer._task84_rollout_budget.optimizer_applied, True)


if __name__ == "__main__":
    unittest.main()
