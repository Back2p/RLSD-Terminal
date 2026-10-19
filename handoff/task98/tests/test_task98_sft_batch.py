from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import unittest

from task98_sft_batch import replay_accelerate_shards, validate_frozen_dataset, validate_shard_replay, with_zero_weight_padding


HERE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("TASK98_DATASET", HERE / "fixtures/task97_sft_examples.jsonl"))
MANIFEST = Path(os.environ.get("TASK98_DATA_MANIFEST", HERE / "fixtures/task97_sft_data_manifest.json"))
TASK86_SFT_RUNNER = Path(os.environ.get(
    "TASK86_SFT_RUNNER",
    "/mnt/data/ywj/task86_sft_grpo_20261018/scripts/handoff/task86/recovery03/task86_train_sft_recovery03.py",
))


class Task98BatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.real_rows, cls.identity = validate_frozen_dataset(DATA, MANIFEST)

    def test_frozen_data_identity_and_coverage(self):
        self.assertEqual(self.identity["examples"], 265)
        self.assertEqual(self.identity["unique_rollouts"], 48)
        self.assertEqual(len(self.identity["task_ids"]), 10)
        self.assertEqual(self.identity["action_tokens"], 26654)
        self.assertEqual(self.identity["heldout_overlap"], 0)

    def test_padding_is_seven_unique_zero_weight_sentinels(self):
        rows = with_zero_weight_padding(self.real_rows)
        padding = [row for row in rows if row["task98_padding"]]
        self.assertEqual(len(rows), 272)
        self.assertEqual(len(padding), 7)
        self.assertEqual(len({row["example_id"] for row in rows}), 272)
        self.assertTrue(all(row["task98_sample_weight"] == 0 for row in padding))
        self.assertTrue(all(sum(row["action_loss_mask"]) > 0 for row in padding))
        self.assertEqual(sum(row["task98_sample_weight"] > 0 for row in rows), 265)

    def test_accelerate_actual_eight_rank_sharding_is_exact(self):
        rows = with_zero_weight_padding(self.real_rows)
        shards = replay_accelerate_shards(rows, world_size=8, seed=17)
        result = validate_shard_replay(rows, shards, world_size=8)
        self.assertEqual(result["rows_per_rank"], 34)
        self.assertEqual(result["global_optimizer_updates"], 34)
        self.assertEqual(result["positive_examples_once"], 265)
        self.assertEqual(result["zero_weight_padding_rows"], 7)
        self.assertTrue(result["all_steps_active"])

    def test_real_frozen_action_only_loss_is_finite_with_zero_weight_row(self):
        import torch
        spec = importlib.util.spec_from_file_location("task86_sft_runner_for_task98_test", TASK86_SFT_RUNNER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        logits = torch.zeros((2, 3, 5), dtype=torch.float32)
        labels = torch.tensor([[-100, 1, 2], [-100, 3, 4]])
        loss = module.action_only_loss(logits, labels, torch.tensor([1.0, 0.0]),
                                      global_active_examples=1, world_size=8)
        self.assertTrue(torch.isfinite(loss).item())
        self.assertGreater(loss.item(), 0.0)
        self.assertFalse(torch.cuda.is_initialized())


if __name__ == "__main__":
    unittest.main(verbosity=2)
