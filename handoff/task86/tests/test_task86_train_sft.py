import unittest
import importlib.util
import json
import tempfile
from types import SimpleNamespace
from pathlib import Path

from handoff.task86.task86_train_sft import (
    EXPECTED_CONFIG_SHA256,
    action_only_loss,
    expected_sft_updates,
    sha256_file,
    validate_batch_contract,
    validate_replacement02_authorization,
    validate_source_commit,
    worker_batch_contract,
    write_fsync,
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

    def test_replacement02_batch_contract_uses_global_formula_not_process_batch(self):
        args = SimpleNamespace(world_size=8, per_device_train_batch_size=1,
                               gradient_accumulation_steps=1, train_batch_size=1)
        observed = validate_batch_contract(args, runtime_world_size=8)
        self.assertEqual(observed["effective_global_batch_size"], 8)
        self.assertEqual(observed["trainer_train_batch_size_process_local"], 1)

    def test_replacement02_actual_worker_contract_passes_with_runtime_world(self):
        class Dist:
            @staticmethod
            def is_initialized():
                return True

            @staticmethod
            def get_world_size():
                return 8

            @staticmethod
            def get_rank():
                return 3

        args = SimpleNamespace(world_size=8, per_device_train_batch_size=1,
                               gradient_accumulation_steps=1, train_batch_size=1)
        result = worker_batch_contract(args, Dist, local_rank=3)
        self.assertEqual(result["effective_global_batch_size"], 8)
        self.assertEqual(result["runtime_rank"], 3)
        self.assertEqual(result["local_rank"], 3)

    def test_replacement02_batch_contract_fails_closed_on_mismatch(self):
        args = SimpleNamespace(world_size=8, per_device_train_batch_size=2,
                               gradient_accumulation_steps=1, train_batch_size=2)
        with self.assertRaisesRegex(RuntimeError, "batch contract mismatch"):
            validate_batch_contract(args, runtime_world_size=8)

    def test_attempt01_paths_are_not_replacement02_paths(self):
        from handoff.task86 import task86_train_sft as runner
        self.assertIn("REPLACEMENT02", runner.CLAIM_PATH.name)
        self.assertIn("replacement02", runner.PREFLIGHT_PATH.name)
        self.assertIn("replacement02", runner.RUN_ROOT.name)

    def test_exclusive_claim_publication_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "claim.json"
            write_fsync(path, {"attempt": 2}, exclusive=True)
            before = path.read_bytes()
            with self.assertRaises(FileExistsError):
                write_fsync(path, {"attempt": 3}, exclusive=True)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(list(Path(temporary).glob("*.tmp")), [])

    def test_replacement02_authorization_manifest_is_exactly_bound(self):
        from handoff.task86 import task86_train_sft as runner
        manifest = Path(__file__).resolve().parents[1] / "TASK86_SFT_REPLACEMENT02_AUTH.json"
        previous_path = runner.AUTHORIZATION_PATH
        try:
            runner.AUTHORIZATION_PATH = manifest
            self.assertEqual(runner.validate_replacement02_authorization()["attempt_id"],
                             "REPLACEMENT02")
        finally:
            runner.AUTHORIZATION_PATH = previous_path


@unittest.skipIf(importlib.util.find_spec("transformers") is None,
                 "pinned Transformers semantics test requires Task86 runtime")
class TransformersBatchSemanticsTests(unittest.TestCase):
    def test_train_batch_size_is_not_the_global_distributed_batch(self):
        from transformers import TrainingArguments
        args = TrainingArguments(output_dir="/tmp/task86-replacement02-test",
                                 use_cpu=True, per_device_train_batch_size=1,
                                 gradient_accumulation_steps=1, report_to=[])
        self.assertEqual(args.train_batch_size,
                         args.per_device_train_batch_size * max(1, args.n_gpu))
        self.assertNotEqual(args.train_batch_size, 8)
        simulated_eight_rank_args = SimpleNamespace(
            world_size=8,
            per_device_train_batch_size=args.per_device_train_batch_size,
            gradient_accumulation_steps=args.gradient_accumulation_steps,
            train_batch_size=args.train_batch_size)

        class Dist:
            @staticmethod
            def is_initialized():
                return True

            @staticmethod
            def get_world_size():
                return 8

            @staticmethod
            def get_rank():
                return 0

        contract = worker_batch_contract(simulated_eight_rank_args, Dist)
        self.assertEqual(contract["effective_global_batch_size"], 8)
        self.assertEqual(contract["trainer_train_batch_size_process_local"], 1)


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
