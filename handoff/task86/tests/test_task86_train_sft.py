import unittest
import importlib.util
import json
from pathlib import Path

from handoff.task86.task86_train_sft import (
    EXPECTED_CONFIG_SHA256,
    action_only_loss,
    expected_sft_updates,
    sha256_file,
    validate_source_commit,
)


class SFTBatchPlanTests(unittest.TestCase):
    def test_135_real_rows_plus_one_zero_weight_row_make_17_updates(self):
        self.assertEqual(expected_sft_updates(), 17)

    def test_uneven_distributed_plan_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "divisible"):
            expected_sft_updates(real_examples=135, padding_rows=0, world_size=8)

    def test_invalid_world_size_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid"):
            expected_sft_updates(world_size=0)

    def test_one_shot_requires_and_records_full_source_commit_identity(self):
        commit = "a" * 40
        self.assertEqual(validate_source_commit(commit), commit)
        for invalid in ("", "a" * 39, "g" * 40, "A" * 40):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "commit SHA"):
                validate_source_commit(invalid)

    def test_config_hash_is_bound_to_runner(self):
        config = Path(__file__).resolve().parents[1] / "TASK86_SFT_CONFIG.json"
        self.assertEqual(sha256_file(config), EXPECTED_CONFIG_SHA256)
        parsed = json.loads(config.read_text(encoding="utf-8"))
        self.assertEqual(parsed["intermediate_checkpoint_policy"], "none; final adapter only")
        self.assertTrue(parsed["source_commit_required_for_one_shot_claim"])


@unittest.skipIf(importlib.util.find_spec("torch") is None,
                 "CPU tensor tests require the Task83 Python environment")
class ActionOnlyLossTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import torch
        cls.torch = torch

    def test_prompt_and_observation_labels_are_ignored(self):
        torch = self.torch
        # Three next-token positions: only the final one is supervised.
        logits = torch.tensor([[[0.0, 0.0, 0.0],
                                [0.0, 5.0, 0.0],
                                [0.0, 0.0, 5.0],
                                [5.0, 0.0, 0.0]]], requires_grad=True)
        labels = torch.tensor([[-100, -100, -100, 0]])
        loss = action_only_loss(logits, labels, torch.tensor([1.0]), 1, 1)
        expected = torch.nn.functional.cross_entropy(logits[:, 2, :].float(),
                                                     torch.tensor([0]))
        self.assertTrue(torch.allclose(loss, expected))

    def test_zero_weight_padding_row_contributes_zero(self):
        torch = self.torch
        logits = torch.randn(1, 3, 5, requires_grad=True)
        labels = torch.tensor([[-100, 2, 3]])
        loss = action_only_loss(logits, labels, torch.tensor([0.0]), 7, 8)
        self.assertEqual(float(loss.detach()), 0.0)
        loss.backward()
        self.assertTrue(torch.equal(logits.grad, torch.zeros_like(logits.grad)))

    def test_logits_and_labels_must_align(self):
        torch = self.torch
        with self.assertRaisesRegex(ValueError, "shapes differ"):
            action_only_loss(torch.randn(1, 4, 5), torch.full((1, 3), -100),
                             torch.tensor([1.0]), 1, 1)

    def test_every_rank_update_must_have_a_target_position(self):
        torch = self.torch
        with self.assertRaisesRegex(ValueError, "no action target"):
            action_only_loss(torch.randn(1, 3, 5), torch.full((1, 3), -100),
                             torch.tensor([1.0]), 1, 1)


if __name__ == "__main__":
    unittest.main()
