from __future__ import annotations

import sys
import tempfile
import unittest
import os
import json
import hashlib
import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

_SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(_SCRIPTS_DIR))
try:
    import r3_sft_attempt03_flashattn_executor as executor
finally:
    sys.path.remove(str(_SCRIPTS_DIR))


class R3SFTAttempt03FlashAttentionExecutorTests(unittest.TestCase):
    def test_attempt03_paths_are_isolated_from_prior_attempts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = executor.attempt_paths(root)
            self.assertEqual(paths.train_run, root / "runs/sft_attempt03_flashattn_seed17_3epoch")
            self.assertEqual(
                paths.endpoint_run,
                root / "runs/endpoint_sft_attempt03_flashattn_u15_seed17_eval40",
            )
            self.assertNotEqual(paths.train_run, root / "runs/sft_seed17_3epoch")
            self.assertNotEqual(paths.train_run, root / "runs/sft_attempt02_seed17_3epoch")
            self.assertNotEqual(paths.endpoint_run, root / "runs/endpoint_sft_attempt02_u15_seed17_eval40")
            self.assertEqual(paths.status_dir, root / "status_sft_attempt03_flashattn_recheck1")
            self.assertEqual(
                paths.flash_attention_smoke,
                root / "status_sft_attempt03_flashattn/flash_attention_smoke.json",
            )
            self.assertEqual(paths.model_load_dir.parent, paths.status_dir)

    def test_attempt03_keeps_attempt02_allocator_and_unsets_alias(self):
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

    def test_flash_attention_injection_preserves_all_other_load_arguments(self):
        observed = {}

        def original(path, **kwargs):
            observed["path"] = path
            observed.update(kwargs)
            return SimpleNamespace(config=SimpleNamespace(_attn_implementation="flash_attention_2"))

        model = executor.load_model_with_flash_attention2(
            original,
            "/frozen/Qwen3-8B",
            local_files_only=True,
            torch_dtype="bf16",
            low_cpu_mem_usage=True,
        )
        self.assertEqual(model.config._attn_implementation, "flash_attention_2")
        self.assertEqual(observed["path"], "/frozen/Qwen3-8B")
        self.assertTrue(observed["local_files_only"])
        self.assertEqual(observed["torch_dtype"], "bf16")
        self.assertTrue(observed["low_cpu_mem_usage"])
        self.assertEqual(observed["attn_implementation"], "flash_attention_2")

    def test_flash_attention_injection_does_not_override_a_conflicting_backend(self):
        called = False

        def original(*args, **kwargs):
            nonlocal called
            called = True
            return SimpleNamespace(config=SimpleNamespace(_attn_implementation="sdpa"))

        with self.assertRaisesRegex(RuntimeError, "conflicting attention backend"):
            executor.load_model_with_flash_attention2(
                original,
                "/frozen/Qwen3-8B",
                attn_implementation="sdpa",
            )
        self.assertFalse(called)

    def test_flash_attention_injection_fails_closed_if_loaded_config_does_not_match(self):
        def original(*args, **kwargs):
            return SimpleNamespace(config=SimpleNamespace(_attn_implementation="sdpa"))

        with self.assertRaisesRegex(RuntimeError, "loaded model attention backend mismatch"):
            executor.load_model_with_flash_attention2(original, "/frozen/Qwen3-8B")

    def test_temporary_loader_override_is_restored_exactly(self):
        class FakeModelClass:
            @classmethod
            def from_pretrained(cls, path, **kwargs):
                return ("original", cls, path, kwargs)

        original_descriptor = FakeModelClass.__dict__["from_pretrained"]
        replacement_calls = []

        def replacement(*args, **kwargs):
            replacement_calls.append((args, kwargs))
            return "replacement"

        with executor.override_from_pretrained(FakeModelClass, replacement):
            self.assertEqual(FakeModelClass.from_pretrained("/model"), "replacement")
        self.assertEqual(len(replacement_calls), 1)
        self.assertIs(FakeModelClass.__dict__["from_pretrained"], original_descriptor)
        self.assertEqual(
            FakeModelClass.from_pretrained("/model", local_files_only=True),
            ("original", FakeModelClass, "/model", {"local_files_only": True}),
        )

    def test_training_path_injects_backend_and_fsyncs_rank_attestation_before_return(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = executor.attempt_paths(root)
            model_dir = root / "model"
            model_dir.mkdir()
            (model_dir / "config.json").write_text('{"model_type":"qwen3"}\n', encoding="utf-8")

            class FakeModelClass:
                @classmethod
                def from_pretrained(cls, path, **kwargs):
                    return SimpleNamespace(
                        config=SimpleNamespace(
                            _attn_implementation=kwargs.get("attn_implementation"),
                            model_type="qwen3",
                        ),
                        path=path,
                    )

            original_descriptor = FakeModelClass.__dict__["from_pretrained"]

            class FakeTrainer:
                MODEL_DIR = model_dir

                def train(self):
                    from transformers import AutoModelForCausalLM

                    self.loaded = AutoModelForCausalLM.from_pretrained(
                        str(self.MODEL_DIR), local_files_only=True
                    )

            trainer = FakeTrainer()
            fake_transformers = types.ModuleType("transformers")
            fake_transformers.AutoModelForCausalLM = FakeModelClass
            with (
                patch.dict(os.environ, {"RANK": "2"}),
                patch.dict(sys.modules, {"transformers": fake_transformers}),
            ):
                executor.train_with_flash_attention2(trainer, paths)

            self.assertEqual(
                trainer.loaded.config._attn_implementation,
                "flash_attention_2",
            )
            self.assertIs(FakeModelClass.__dict__["from_pretrained"], original_descriptor)
            attestation_path = paths.model_load_dir / "rank2.json"
            self.assertTrue(attestation_path.is_file())
            attestation = json.loads(attestation_path.read_text(encoding="utf-8"))
            self.assertEqual(attestation["status"], "R3_SFT_ATTEMPT03_FLASH_ATTENTION2_MODEL_LOAD_PASS")
            self.assertEqual(attestation["attention_backend"], "flash_attention_2")
            self.assertEqual(attestation["optimizer_updates"], 0)

    def test_cli_train_run_routes_through_flash_attention_wrapper(self):
        paths = object()
        with (
            patch.object(executor.sys, "argv", ["executor", "train-run"]),
            patch.object(executor, "attempt_paths", return_value=paths),
            patch.object(executor, "train_run") as train_run,
        ):
            executor.main()
        train_run.assert_called_once_with(paths)

    def test_training_and_endpoint_paths_keep_separate_model_allocator_profiles(self):
        self.assertEqual(executor.ATTENTION_BACKEND, "flash_attention_2")
        self.assertEqual(executor.ALLOCATOR_ENV, "PYTORCH_CUDA_ALLOC_CONF")
        self.assertEqual(executor.ALLOCATOR_VALUE, "expandable_segments:True")

    def test_model_free_attempt_roots_must_be_absent(self):
        with tempfile.TemporaryDirectory() as temporary:
            paths = executor.attempt_paths(Path(temporary))
            executor.ensure_fresh_attempt(paths)
            paths.train_run.mkdir(parents=True)
            with self.assertRaises(FileExistsError):
                executor.ensure_fresh_attempt(paths)

    def test_initial_preflight_evidence_is_hash_pinned_and_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            status = root / "status_sft_attempt03_flashattn"
            status.mkdir()
            contents = {
                "training_preflight.json": b"preflight\n",
                "attempt_binding.json": b"binding\n",
                "training_launch_audit.json": b"audit\n",
            }
            expected = {
                name: hashlib.sha256(raw).hexdigest()
                for name, raw in contents.items()
            }
            for name, raw in contents.items():
                (status / name).write_bytes(raw)
            with patch.object(executor, "INITIAL_PREFLIGHT_SHAS", expected):
                self.assertEqual(executor.verify_initial_preflight_preserved(root), expected)
                (status / "training_preflight.json").write_bytes(b"changed\n")
                with self.assertRaisesRegex(RuntimeError, "evidence changed"):
                    executor.verify_initial_preflight_preserved(root)


if __name__ == "__main__":
    unittest.main()
