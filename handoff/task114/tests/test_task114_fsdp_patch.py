from __future__ import annotations

import difflib
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest

HERE = Path(__file__).resolve()
REPO_ROOT = HERE.parents[3]
TASK114_RUNTIME = REPO_ROOT / "handoff/task114/runtime"
TASK98_RUNTIME = REPO_ROOT / "handoff/task98/runtime"
TASK98R_RUNTIME = REPO_ROOT / "handoff/task98r/runtime"
for path in (TASK114_RUNTIME, TASK98R_RUNTIME, TASK98_RUNTIME):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from task114_fsdp_v1 import (  # noqa: E402
    BASE_SHA, NEW_LINE, OLD_LINE, OVERLAY_SHA, PATCHED_SHA,
    build_or_verify_overlay, make_pre_forward_probe, prepare_parent_runtime,
    sha256_file, verify_active_runtime,
)
from task98_sft_only_claim import SFT_RUNTIME_FILES, runtime_file_identity  # noqa: E402
from task98_sft_only_launcher import dispatch_sft_only_once  # noqa: E402


class Task114FsdpPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="task114-cpu-")
        cls.parent = Path(cls.temp.name)
        cls.run_root = cls.parent / "run"
        cls.binding = prepare_parent_runtime(run_root=cls.run_root, repo_root=REPO_ROOT)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_overlay_exact_hash_and_single_source_line(self):
        binding = self.binding
        self.assertEqual(binding["base_trainer_sha256"], BASE_SHA)
        self.assertEqual(binding["patched_trainer_sha256"], PATCHED_SHA)
        self.assertEqual(binding["overlay_inventory_sha256"], OVERLAY_SHA)
        source = Path(importlib.metadata.distribution("transformers").locate_file("transformers")) / "trainer.py"
        patched = Path(binding["overlay_root"]) / "transformers/trainer.py"
        diff = list(difflib.unified_diff(
            source.read_text(encoding="utf-8").splitlines(),
            patched.read_text(encoding="utf-8").splitlines(),
            fromfile="installed/trainer.py", tofile="overlay/trainer.py", lineterm="",
        ))
        changed = [line for line in diff if line.startswith(("+", "-"))
                   and not line.startswith(("+++", "---"))]
        self.assertEqual(changed, ["-" + OLD_LINE.decode(),
                                   "+" + NEW_LINE.decode()])

    def test_parent_import_and_runtime_binding_are_patched(self):
        result = verify_active_runtime()
        self.assertEqual(result["trainer_sha256"], PATCHED_SHA)
        self.assertEqual(Path(result["trainer_module_path"]),
                         Path(self.binding["overlay_root"]) / "transformers/trainer.py")
        self.assertFalse(result["cuda_initialized"])

    def test_runtime_bundle_contains_task114_patch_and_binding_contract(self):
        identity = runtime_file_identity(REPO_ROOT)
        for relative in (
            "handoff/task114/runtime/task114_fsdp_v1.py",
            "handoff/task114/runtime/task114_sft_launcher.py",
            "handoff/task114/runtime/sitecustomize.py",
            "handoff/task114/config/task114_fsdp_v1_runtime.json",
            "handoff/task114/patches/transformers-4.53.0-fsdp-v1.patch",
        ):
            self.assertIn(relative, SFT_RUNTIME_FILES)
            self.assertEqual(len(identity["files"][relative]), 64)

    def test_production_dispatch_without_task114_binding_fails_before_claim(self):
        prior = os.environ.pop("TASK114_RUNTIME_ENFORCE", None)
        try:
            with self.assertRaises(PermissionError):
                dispatch_sft_only_once(None)
        finally:
            if prior is not None:
                os.environ["TASK114_RUNTIME_ENFORCE"] = prior

    def test_unpatched_import_is_rejected(self):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(TASK114_RUNTIME)
        env["TASK114_RUNTIME_ENFORCE"] = "1"
        env["TASK114_RUNTIME_BINDING_JSON"] = json.dumps(self.binding, sort_keys=True)
        env["FSDP_VERSION"] = "1"
        code = "from task114_fsdp_v1 import verify_active_runtime; verify_active_runtime()"
        result = subprocess.run([sys.executable, "-c", code], env=env,
                                capture_output=True, text=True, timeout=45)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unpatched/shared Trainer", result.stderr)

    def test_wrong_fsdp_version_is_rejected(self):
        prior = os.environ.get("FSDP_VERSION")
        try:
            os.environ["FSDP_VERSION"] = "2"
            with self.assertRaises(PermissionError):
                verify_active_runtime()
        finally:
            if prior is None:
                os.environ.pop("FSDP_VERSION", None)
            else:
                os.environ["FSDP_VERSION"] = prior

    def test_existing_run_root_is_refused(self):
        existing = self.parent / "occupied"
        existing.mkdir()
        with self.assertRaises(FileExistsError):
            build_or_verify_overlay(run_root=existing, repo_root=REPO_ROOT)

    def test_pre_forward_probe_records_and_rejects_wrong_model_reference(self):
        self.run_root.mkdir(mode=0o700)
        class Plugin:
            fsdp_version = 1
        class Accelerator:
            state = types.SimpleNamespace(fsdp_plugin=Plugin())
        class Trainer:
            accelerator = Accelerator()
        trainer = Trainer()
        trainer.model = trainer
        trainer.model_wrapped = trainer
        make_pre_forward_probe(run_root=self.run_root, rank=0, world_size=8)(trainer, trainer)
        record = json.loads((self.run_root / "TASK114_PRE_FORWARD_IMPORT_RANK_0.json").read_text())
        self.assertEqual(record["status"], "READY")
        self.assertTrue(record["object_identity_checks"]["forward_model_is_model_wrapped"])
        with self.assertRaises(RuntimeError):
            make_pre_forward_probe(run_root=self.run_root, rank=1, world_size=8)(trainer, object())
        rejected = json.loads((self.run_root / "TASK114_PRE_FORWARD_IMPORT_RANK_1.json").read_text())
        self.assertEqual(rejected["status"], "REJECTED_BEFORE_FIRST_FORWARD")

    def test_actual_task98_compute_loss_calls_probe_before_forward(self):
        import torch
        from task98_sft_runtime import make_task98_trainer
        observed = []
        class BaseTrainer:
            pass
        def probe(trainer, model):
            observed.append("probe")
        trainer_cls = make_task98_trainer(BaseTrainer, pre_forward_probe=probe)
        trainer = trainer_cls()
        class Model:
            def __call__(self, **kwargs):
                observed.append("forward")
                return types.SimpleNamespace(logits=torch.zeros((1, 2, 5), requires_grad=True))
        inputs = {
            "task98_sample_weight": torch.tensor([1.0]),
            "task98_is_padding": torch.tensor([False]),
            "task98_example_ids": ["example-1"],
            "labels": torch.tensor([[-100, 2]]),
            "input_ids": torch.tensor([[1, 2]]),
            "attention_mask": torch.tensor([[1, 1]]),
        }
        loss = trainer.compute_loss(Model(), inputs)
        self.assertTrue(torch.isfinite(loss))
        self.assertEqual(observed, ["probe", "forward"])

    def test_two_real_torchrun_gloo_ranks_import_overlay_and_collective(self):
        script = HERE.parent / "torchrun_import_probe.py"
        env = dict(os.environ)
        env["CUDA_VISIBLE_DEVICES"] = ""
        env["FSDP_VERSION"] = "1"
        env["TASK114_RUNTIME_ENFORCE"] = "1"
        env["TASK114_RUNTIME_BINDING_JSON"] = json.dumps(self.binding, sort_keys=True,
                                                          separators=(",", ":"))
        env["TASK114_RUN_ROOT"] = str(self.run_root)
        env["PYTHONPATH"] = os.pathsep.join([
            self.binding["overlay_root"], str(TASK114_RUNTIME),
            env.get("PYTHONPATH", ""),
        ]).rstrip(os.pathsep)
        command = [sys.executable, "-m", "torch.distributed.run",
                   "--standalone", "--nnodes=1", "--nproc-per-node=2",
                   str(script)]
        result = subprocess.run(command, env=env, capture_output=True, text=True,
                                timeout=90)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        rows = []
        for line in (result.stdout + "\n" + result.stderr).splitlines():
            if "TASK114_RANK_RESULT " in line:
                rows.append(json.loads(line.split("TASK114_RANK_RESULT ", 1)[1]))
        self.assertEqual({row["rank"] for row in rows}, {0, 1})
        self.assertTrue(all(row["world_size"] == 2 and row["collective_sum"] == 3
                            and row["trainer_sha256"] == PATCHED_SHA
                            and row["fsdp_version"] == 1
                            and not row["cuda_initialized"] for row in rows))


if __name__ == "__main__":
    unittest.main(verbosity=2)
