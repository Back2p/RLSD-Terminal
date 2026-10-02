from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

_SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(_SCRIPTS_DIR))
try:
    import r3_sft_attempt02_executor as executor
finally:
    sys.path.remove(str(_SCRIPTS_DIR))


class R3SFTAttempt02ExecutorTests(unittest.TestCase):
    def test_attempt02_paths_are_unique_and_preserve_attempt01(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = executor.attempt_paths(root)
            self.assertEqual(paths.train_run, root / "runs/sft_attempt02_seed17_3epoch")
            self.assertEqual(
                paths.endpoint_run,
                root / "runs/endpoint_sft_attempt02_u15_seed17_eval40",
            )
            self.assertNotEqual(paths.train_run, root / "runs/sft_seed17_3epoch")
            self.assertNotEqual(
                paths.endpoint_run,
                root / "runs/endpoint_sft_u15_seed17_eval40",
            )
            self.assertEqual(paths.status_dir.parent, root)

    def test_training_path_binding_changes_only_attempt_output_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            paths = executor.attempt_paths(Path(temporary))
            trainer = SimpleNamespace(
                RUN_DIR=Path("/frozen/train"),
                PREFLIGHT=Path("/frozen/preflight"),
                SFT_ENDPOINT_RUN=Path("/frozen/endpoint"),
                DATA_DIR=Path("/frozen/data"),
                MANIFEST=Path("/frozen/manifest"),
                JSONL=Path("/frozen/jsonl"),
            )
            frozen_data = (trainer.DATA_DIR, trainer.MANIFEST, trainer.JSONL)
            executor.configure_training_paths(trainer, paths)
            self.assertEqual(trainer.RUN_DIR, paths.train_run)
            self.assertEqual(trainer.PREFLIGHT, paths.train_preflight)
            self.assertEqual(trainer.SFT_ENDPOINT_RUN, paths.endpoint_run)
            self.assertEqual(
                (trainer.DATA_DIR, trainer.MANIFEST, trainer.JSONL),
                frozen_data,
            )

    def test_endpoint_path_binding_uses_attempt02_export_and_status(self):
        with tempfile.TemporaryDirectory() as temporary:
            paths = executor.attempt_paths(Path(temporary))
            evaluator = SimpleNamespace(
                SFT_TRAIN_RUN=Path("/frozen/train"),
                SFT_RUN=Path("/frozen/endpoint"),
                STATUS_DIR=Path("/frozen/status"),
                BASE_RUN=Path("/frozen/base"),
            )
            frozen_base = evaluator.BASE_RUN
            executor.configure_endpoint_paths(evaluator, paths)
            self.assertEqual(evaluator.SFT_TRAIN_RUN, paths.train_run)
            self.assertEqual(evaluator.SFT_RUN, paths.endpoint_run)
            self.assertEqual(evaluator.STATUS_DIR, paths.status_dir)
            self.assertEqual(evaluator.BASE_RUN, frozen_base)

    def test_attempt02_allocator_environment_is_exact_and_alias_is_rejected(self):
        executor.require_allocator_environment(
            {"PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"}
        )
        for environment in (
            {},
            {"PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:False"},
            {
                "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
                "PYTORCH_ALLOC_CONF": "backend:native",
            },
        ):
            with self.subTest(environment=environment), self.assertRaises(RuntimeError):
                executor.require_allocator_environment(environment)

    def test_endpoint_allocator_environment_must_match_base_default(self):
        executor.require_default_allocator_environment({})
        for environment in (
            {"PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"},
            {"PYTORCH_ALLOC_CONF": "expandable_segments:True"},
        ):
            with self.subTest(environment=environment), self.assertRaises(RuntimeError):
                executor.require_default_allocator_environment(environment)


if __name__ == "__main__":
    unittest.main()
