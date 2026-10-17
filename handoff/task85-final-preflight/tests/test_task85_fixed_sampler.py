import asyncio
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import torch
from torchdata.stateful_dataloader import StatefulDataLoader
from torchdata.stateful_dataloader.sampler import RandomSampler as StatefulRandomSampler

from skyrl_train.dataset import PromptDataset
from skyrl_train.generators import skyrl_gym_generator as generator_module
from skyrl_train.task84_diagnostics import B0U1B1RolloutBudget
from skyrl_train.trainer import RayPPOTrainer
from skyrl_train.task85_diagnostic_sampler import (
    Task85FixedTwoBatchSampler,
    task85_fixed_sampler_enabled,
)


HANDOFF = Path(__file__).resolve().parents[1]
COMPOSED = HANDOFF / "source/task85_composed/skyrl_train"
MANIFEST = HANDOFF / "TASK85_B0_B1_MANIFEST.json"
MANIFEST_SHA256 = hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
MANIFEST_DATA = json.loads(MANIFEST.read_text(encoding="utf-8"))
TASK_IDS = tuple(task["task_id"] for task in MANIFEST_DATA["batches"][0]["tasks"])


class TinyTokenizer:
    eos_token_id = 999
    eos_token = "<eos>"

    def apply_chat_template(self, messages, add_generation_prompt=False, tokenize=True, **kwargs):
        if tokenize:
            return [101, 102] if add_generation_prompt else [101]
        return "|".join(message.get("content", "") for message in messages)

    def encode(self, text, add_special_tokens=False):
        return [202 + len(text)]


class FixedSamplerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="task85-sampler-test-")
        self.addCleanup(self.temp.cleanup)
        self.data_path = Path(self.temp.name) / "train.json"
        self.rows = [self.make_row(task_id, i) for i, task_id in enumerate(TASK_IDS)]
        self.write_rows(self.rows)
        self.dataset = self.make_dataset()

    @staticmethod
    def make_row(task_id, index, prompt_suffix=None):
        return {
            "prompt": [{"role": "user", "content": prompt_suffix or f"question-{task_id}"}],
            "env_class": "termigen_formal_v23_h8_screen",
            "extra_info": {"task_id": task_id, "source_index": index},
            "env_config": {"timeout": 300, "case": index},
        }

    def write_rows(self, rows):
        self.data_path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")

    def make_dataset(self):
        return PromptDataset(
            data_files=[str(self.data_path)],
            tokenizer=TinyTokenizer(),
            max_prompt_length=1000,
            num_workers=1,
        )

    def make_sampler(self, dataset=None, b0=TASK_IDS, b1=TASK_IDS):
        return Task85FixedTwoBatchSampler(
            dataset or self.dataset,
            b0,
            b1,
            MANIFEST,
            MANIFEST_SHA256,
        )

    def make_loader(self, sampler, num_workers=0):
        return StatefulDataLoader(
            self.dataset,
            batch_size=4,
            sampler=sampler,
            shuffle=False,
            collate_fn=self.dataset.collate_fn,
            num_workers=num_workers,
            drop_last=True,
            generator=torch.Generator().manual_seed(17),
        )

    def make_production_loader(self, sampler, enabled):
        trainer = RayPPOTrainer.__new__(RayPPOTrainer)
        trainer.cfg = SimpleNamespace(
            trainer=SimpleNamespace(
                train_batch_size=4,
                eval_batch_size=4,
                seed=17,
                epochs=1,
            )
        )
        trainer._task85_fixed_sampler_enabled = enabled
        trainer._task85_fixed_sampler = sampler
        return trainer.build_dataloader(self.dataset, is_train=True)

    @staticmethod
    def batch_ids(batch):
        return [row["env_extras"]["extra_info"]["task_id"] for row in batch]

    def test_actual_prompt_dataset_and_stateful_loader_yield_same_frozen_order_twice(self):
        sampler = self.make_sampler()
        batches = list(self.make_production_loader(sampler, enabled=True))
        self.assertEqual(len(batches), 2)
        self.assertEqual(self.batch_ids(batches[0]), list(TASK_IDS))
        self.assertEqual(self.batch_ids(batches[1]), list(TASK_IDS))
        first = sampler.attest_batch(batches[0], policy_version=0)
        second = sampler.attest_batch(batches[1], policy_version=1)
        self.assertEqual(first["task_input_sha256"], second["task_input_sha256"])
        self.assertEqual(first["manifest_sha256"], MANIFEST_SHA256)
        self.assertTrue(second["b0_b1_inputs_identical"])

    def test_stateful_loader_has_no_third_diagnostic_batch(self):
        loader = self.make_loader(self.make_sampler())
        iterator = iter(loader)
        next(iterator)
        next(iterator)
        with self.assertRaises(StopIteration):
            next(iterator)

    def test_stateful_loader_with_production_worker_count_keeps_order(self):
        batches = list(self.make_loader(self.make_sampler(), num_workers=8))
        self.assertEqual(len(batches), 2)
        self.assertEqual(self.batch_ids(batches[0]), list(TASK_IDS))
        self.assertEqual(self.batch_ids(batches[1]), list(TASK_IDS))

    def test_manifest_order_mismatch_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "differ from the frozen manifest"):
            self.make_sampler(b0=tuple(reversed(TASK_IDS)), b1=tuple(reversed(TASK_IDS)))

    def test_b0_b1_order_mismatch_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "must be identical"):
            self.make_sampler(b1=tuple(reversed(TASK_IDS)))

    def test_missing_task_id_in_source_dataset_fails_closed(self):
        rows = list(self.rows)
        rows[0] = dict(rows[0])
        rows[0].pop("extra_info")
        self.write_rows(rows)
        dataset = self.make_dataset()
        with self.assertRaisesRegex(RuntimeError, "cannot establish task/input identity"):
            self.make_sampler(dataset=dataset)

    def test_frozen_task_missing_from_source_dataset_fails_closed(self):
        self.write_rows(self.rows[1:])
        dataset = self.make_dataset()
        with self.assertRaisesRegex(RuntimeError, "missing from training dataset"):
            self.make_sampler(dataset=dataset)

    def test_duplicate_frozen_task_source_row_fails_closed(self):
        duplicate = self.make_row(TASK_IDS[0], 99)
        self.write_rows(self.rows + [duplicate])
        dataset = self.make_dataset()
        with self.assertRaisesRegex(RuntimeError, "not unique in training dataset"):
            self.make_sampler(dataset=dataset)

    def test_actual_batch_input_mutation_fails_closed(self):
        sampler = self.make_sampler()
        batch = next(iter(self.make_loader(sampler)))
        sampler.attest_batch(batch, 0)
        batch[0]["prompt"][0]["content"] = "mutated after B0"
        with self.assertRaisesRegex(RuntimeError, "input changed"):
            sampler.attest_batch(batch, 1)

    def test_manifest_sha_mismatch_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "manifest SHA256 mismatch"):
            Task85FixedTwoBatchSampler(
                self.dataset, TASK_IDS, TASK_IDS, MANIFEST, "0" * 64
            )

    def test_manifest_environment_activation_requires_existing_guard(self):
        env = {
            "TASK85_FIXED_B0_B1_SAMPLER": "1",
            "TASK85_B0_B1_MANIFEST_PATH": str(MANIFEST),
            "TASK85_B0_B1_MANIFEST_SHA256": MANIFEST_SHA256,
        }
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaisesRegex(RuntimeError, "requires the existing Task84"):
                task85_fixed_sampler_enabled()

    def test_manifest_environment_activation_requires_a_verified_manifest_binding(self):
        env = {
            "TASK85_FIXED_B0_B1_SAMPLER": "1",
            "TASK84_DIAGNOSTICS_DIR": self.temp.name,
            "TASK84_B0_U1_B1_GUARD": "1",
        }
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaisesRegex(RuntimeError, "requires TASK85_B0_B1_MANIFEST"):
                task85_fixed_sampler_enabled()

    def test_manifest_environment_activation_passes_only_with_all_frozen_bindings(self):
        env = {
            "TASK85_FIXED_B0_B1_SAMPLER": "1",
            "TASK85_B0_B1_MANIFEST_PATH": str(MANIFEST),
            "TASK85_B0_B1_MANIFEST_SHA256": MANIFEST_SHA256,
            "TASK84_DIAGNOSTICS_DIR": self.temp.name,
            "TASK84_B0_U1_B1_GUARD": "1",
        }
        with patch.dict(os.environ, env, clear=True):
            self.assertTrue(task85_fixed_sampler_enabled())

    def test_actual_generator_calls_create_fresh_envs_and_disjoint_trajectory_uids(self):
        created_envs = []

        class FakeEnv:
            def __init__(self):
                self.init_calls = 0
                created_envs.append(self)

            def init(self, prompt):
                self.init_calls += 1
                return prompt, {}

            def step(self, _response):
                return {"observations": [], "reward": 0.0, "done": True}

            def close(self):
                pass

        class FakeEngine:
            def __init__(self):
                self.uid_batches = []

            async def generate(self, input_batch):
                self.uid_batches.append(list(input_batch["trajectory_ids"]))
                return {"responses": ["ls"] * 4, "stop_reasons": ["stop"] * 4}

        engine = FakeEngine()
        gen = generator_module.SkyRLGymGenerator.__new__(generator_module.SkyRLGymGenerator)
        gen.generator_cfg = SimpleNamespace(
            sampling_params=SimpleNamespace(max_generate_length=64),
            max_input_length=1024,
            zero_reward_on_non_stop=False,
        )
        gen.skyrl_gym_cfg = {"max_env_workers": 0}
        gen.inference_engine_client = engine
        gen.tokenizer = TinyTokenizer()
        gen.max_turns = 8
        gen.batched = False
        gen.use_conversation_multi_turn = False
        gen.custom_chat_template = None
        gen.env_executor = None

        inputs = {
            "prompts": [[{"role": "user", "content": f"q-{task_id}"}] for task_id in TASK_IDS],
            "env_classes": ["fake"] * 4,
            "env_extras": [{"extra_info": {"task_id": task_id}} for task_id in TASK_IDS],
            "sampling_params": {"temperature": 0.7, "top_p": 0.95},
        }

        with patch.dict(os.environ, {}, clear=True), patch.object(
            generator_module.skyrl_gym, "make", side_effect=lambda *a, **k: FakeEnv()
        ):
            asyncio.run(gen.generate(inputs))
            asyncio.run(gen.generate(inputs))

        self.assertEqual(len(created_envs), 8)
        self.assertTrue(all(env.init_calls == 1 for env in created_envs))
        self.assertEqual(len(engine.uid_batches), 8)
        self.assertTrue(all(len(batch) == 1 for batch in engine.uid_batches))
        b0_uids = {batch[0] for batch in engine.uid_batches[:4]}
        b1_uids = {batch[0] for batch in engine.uid_batches[4:]}
        self.assertEqual(len(b0_uids), 4)
        self.assertEqual(len(b1_uids), 4)
        self.assertTrue(b0_uids.isdisjoint(b1_uids))

    def test_budget_rejects_b1_uid_reuse_and_accepts_fresh_ids(self):
        budget = B0U1B1RolloutBudget({0: TASK_IDS, 1: TASK_IDS})

        def rows(prefix):
            return [
                {
                    "rollout_uid": f"{prefix}-{index}",
                    "task_id": TASK_IDS[index // 4],
                    "turn_count": 1,
                    "new_token_count": 10,
                    "generation_request_count": 1,
                    "max_turn_new_tokens": 10,
                }
                for index in range(16)
            ]

        b0 = rows("b0")
        budget.record_rollout_batch(0, b0)
        budget.record_optimizer_result(attempts=1, applied=1)
        budget.record_rollout_batch(1, rows("b1"))

        reused_budget = B0U1B1RolloutBudget({0: TASK_IDS, 1: TASK_IDS})
        reused_budget.record_rollout_batch(0, b0)
        reused_budget.record_optimizer_result(attempts=1, applied=1)
        b1_reused = rows("b1")
        b1_reused[0]["rollout_uid"] = b0[0]["rollout_uid"]
        with self.assertRaisesRegex(RuntimeError, "fresh rollout UIDs"):
            reused_budget.record_rollout_batch(1, b1_reused)

    def test_non_diagnostic_production_loader_remains_random_shuffle(self):
        loader = self.make_production_loader(sampler=None, enabled=False)
        self.assertIsInstance(loader.sampler, StatefulRandomSampler)

    def test_b1_stops_before_reward_postprocess_and_training_boundaries_are_unchanged(self):
        source = (COMPOSED / "trainer.py").read_text(encoding="utf-8")
        b1 = source.index("if self._task84_b1_complete:\n                        # B1 observes")
        break_at = source.index("break", b1)
        postprocess = source.index("self.postprocess_generator_output", b1)
        self.assertLess(break_at, postprocess)
        self.assertIn("self.fwd_logprobs_values_reward(training_input)", source[b1:])
        self.assertIn("self.save_models()", source)

    def test_sampler_disabled_by_default(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(task85_fixed_sampler_enabled())


if __name__ == "__main__":
    unittest.main()
