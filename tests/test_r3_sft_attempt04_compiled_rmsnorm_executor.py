from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

_SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(_SCRIPTS_DIR))
try:
    import r3_sft_attempt04_compiled_rmsnorm_executor as executor
finally:
    sys.path.remove(str(_SCRIPTS_DIR))


class R3SFTAttempt04CompiledRMSNormExecutorTests(unittest.TestCase):
    def test_attempt04_roots_are_new_and_do_not_alias_attempt01_to_03(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = executor.attempt_paths(root)
            self.assertEqual(
                paths.train_run,
                root / "runs/sft_attempt04_compiled_rmsnorm_seed17_3epoch",
            )
            self.assertEqual(
                paths.endpoint_run,
                root / "runs/endpoint_sft_attempt04_compiled_rmsnorm_u15_seed17_eval40",
            )
            for old_root in (
                root / "runs/sft_seed17_3epoch",
                root / "runs/sft_attempt02_seed17_3epoch",
                root / "runs/sft_attempt03_flashattn_seed17_3epoch",
            ):
                self.assertNotEqual(paths.train_run, old_root)
            self.assertEqual(
                paths.status_dir,
                root / "status_sft_attempt04_compiled_rmsnorm",
            )

    def test_attempt04_uses_only_the_frozen_r3_training_budget(self):
        self.assertEqual(executor.EXPECTED_R3_EXECUTION_COMMIT, "35cd6df836a0ded088a5f9dc01c8762868f8e60a")
        self.assertEqual(executor.EXPECTED_TRAINING_JSONL_SHA256, "ad0f284b5ec5c6a72d49c492a589af3a594bc807701cee81e330f6cc6f707507")
        self.assertEqual(executor.EXPECTED_TRAINING_MANIFEST_SHA256, "e3bd0a7db32c46d2454a76b2db9ac5c632efc18edaae4e63e03f52934d3b4336")
        self.assertEqual(executor.EXPECTED_ENDPOINT_MANIFEST_SHA256, "4493012d807081dfb1bcce7d7a8a714634a22739487dcbf0cd37a45a630840d4")

    def test_training_manifest_hash_matches_frozen_bytes_and_prior_preflight(self):
        data_dir = (
            Path(__file__).resolve().parents[1]
            / "docs/evidence/r3_text_reconstructed_20261002/training_data/data"
        )
        manifest_bytes = (data_dir / "training_manifest.json").read_bytes()
        manifest_sha256 = hashlib.sha256(manifest_bytes).hexdigest()
        preflight = json.loads((data_dir / "sft_train_preflight.json").read_text())

        self.assertEqual(len(manifest_sha256), 64)
        self.assertEqual(manifest_sha256, executor.EXPECTED_TRAINING_MANIFEST_SHA256)
        self.assertEqual(preflight["training_manifest_sha256"], manifest_sha256)

    def test_allocator_contract_is_unchanged_and_strict(self):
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

    def test_fresh_attempt_refuses_existing_or_symlinked_training_and_endpoint_roots(self):
        with tempfile.TemporaryDirectory() as temporary:
            paths = executor.attempt_paths(Path(temporary))
            executor.ensure_fresh_attempt(paths, include_status=True)
            paths.train_run.mkdir(parents=True)
            with self.assertRaises(FileExistsError):
                executor.ensure_fresh_attempt(paths)

    def test_compiled_forward_installs_exact_compile_options_and_binds_source(self):
        executor._INSTALLED_CLASS = None
        executor._INSTALLED_FORWARD = None
        compile_calls = []

        class FakeTorch:
            @staticmethod
            def compile(function, *, fullgraph, dynamic):
                compile_calls.append((function, fullgraph, dynamic))

                def compiled(*args, **kwargs):
                    return function(*args, **kwargs)

                return compiled

        class FakeNorm:
            def forward(self, hidden_states):
                return hidden_states

        original = FakeNorm.forward
        with patch.object(
            executor, "sha_file", return_value=executor.EXPECTED_QWEN3_MODELING_SHA256
        ):
            binding = executor.install_compiled_rmsnorm_forward(FakeTorch, FakeNorm)

        self.assertIsNot(FakeNorm.forward, original)
        self.assertEqual(len(compile_calls), 1)
        self.assertIs(compile_calls[0][0], original)
        self.assertTrue(compile_calls[0][1])
        self.assertTrue(compile_calls[0][2])
        self.assertEqual(
            binding["source_sha256"], executor.EXPECTED_QWEN3_MODELING_SHA256
        )
        self.assertTrue(binding["compiled_forward_installed"])
        with self.assertRaisesRegex(RuntimeError, "must occur once"):
            with patch.object(
                executor, "sha_file", return_value=executor.EXPECTED_QWEN3_MODELING_SHA256
            ):
                executor.install_compiled_rmsnorm_forward(FakeTorch, FakeNorm)

    def test_compiled_forward_rejects_unpinned_qwen_source(self):
        executor._INSTALLED_CLASS = None
        executor._INSTALLED_FORWARD = None

        class FakeTorch:
            @staticmethod
            def compile(function, *, fullgraph, dynamic):
                return function

        class FakeNorm:
            def forward(self, hidden_states):
                return hidden_states

        with patch.object(executor, "sha_file", return_value="0" * 64):
            with self.assertRaisesRegex(RuntimeError, "source file hash mismatch"):
                executor.install_compiled_rmsnorm_forward(FakeTorch, FakeNorm)

    def test_temporary_loader_override_restores_original_descriptor(self):
        class FakeModelClass:
            @classmethod
            def from_pretrained(cls, path, **kwargs):
                return ("original", cls, path, kwargs)

        original_descriptor = FakeModelClass.__dict__["from_pretrained"]

        def replacement(*args, **kwargs):
            return ("replacement", args, kwargs)

        with executor.override_from_pretrained(FakeModelClass, replacement):
            self.assertEqual(FakeModelClass.from_pretrained("/model"), ("replacement", ("/model",), {}))
        self.assertIs(FakeModelClass.__dict__["from_pretrained"], original_descriptor)
        self.assertEqual(
            FakeModelClass.from_pretrained("/model", local_files_only=True),
            ("original", FakeModelClass, "/model", {"local_files_only": True}),
        )

    def test_model_load_wrapper_refuses_attention_backend_drift(self):
        observed = {}

        def loader(path, **kwargs):
            observed.update(kwargs)
            return type("Model", (), {"config": type("Config", (), {"_attn_implementation": "flash_attention_2"})()})()

        executor.load_model_with_flash_attention2(loader, "/frozen", local_files_only=True)
        self.assertEqual(observed["attn_implementation"], "flash_attention_2")
        with self.assertRaisesRegex(RuntimeError, "conflicting attention backend"):
            executor.load_model_with_flash_attention2(loader, "/frozen", attn_implementation="sdpa")


if __name__ == "__main__":
    unittest.main()
