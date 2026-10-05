from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def load_executor():
    path = ROOT / "scripts/r3_protocol190_executor.py"
    spec = importlib.util.spec_from_file_location("r3_protocol190_executor_under_test", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load Protocol190 executor: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Protocol190ExecutorTests(unittest.TestCase):
    def test_executor_import_does_not_import_model_runtime(self):
        blocked = {"torch", "ray", "transformers", "vllm"}
        before = blocked.intersection(sys.modules)
        load_executor()
        self.assertEqual(blocked.intersection(sys.modules), before)

    def test_protocol190_roots_are_distinct_from_closed_attempts(self):
        executor = load_executor()
        self.assertIn("protocol190", executor.RUN_ROOT.name)
        self.assertIn("protocol190", executor.ENDPOINT_ROOT.name)
        self.assertIn("protocol190", executor.STATUS_ROOT.name)
        self.assertNotEqual(executor.RUN_ROOT, executor.R3_ROOT / "runs/sft_attempt05_selective_logits_seed17_3epoch")
        self.assertNotEqual(executor.RUN_ROOT, executor.R3_ROOT / "runs/sft_protocol189_selective_logits_seed17_3epoch")

    def test_exact_class_descriptor_restored_for_classmethod(self):
        executor = load_executor()

        class ModelLoader:
            @classmethod
            def from_pretrained(cls, path):
                return (cls.__name__, path)

        original = ModelLoader.__dict__["from_pretrained"]
        self.assertEqual(ModelLoader.from_pretrained("old"), ("ModelLoader", "old"))
        with executor.override_class_callable(ModelLoader, "from_pretrained", lambda path: ("wrapped", path)):
            self.assertEqual(ModelLoader.from_pretrained("new"), ("wrapped", "new"))
        self.assertIs(ModelLoader.__dict__["from_pretrained"], original)
        self.assertEqual(ModelLoader.from_pretrained("after"), ("ModelLoader", "after"))

    def test_exact_inherited_descriptor_restored_after_exception(self):
        executor = load_executor()

        class Base:
            @classmethod
            def from_pretrained(cls, path):
                return (cls.__name__, path)

        class Child(Base):
            pass

        self.assertNotIn("from_pretrained", Child.__dict__)
        with self.assertRaisesRegex(ValueError, "sentinel"):
            with executor.override_class_callable(Child, "from_pretrained", lambda path: "wrapped"):
                self.assertEqual(Child.from_pretrained("x"), "wrapped")
                raise ValueError("sentinel")
        self.assertNotIn("from_pretrained", Child.__dict__)
        self.assertEqual(Child.from_pretrained("restored"), ("Child", "restored"))

    def test_binding_and_authorization_are_exact_and_sidecar_is_byte_identical(self):
        executor = load_executor()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / "data"
            evidence = root / "evidence"
            data.mkdir()
            evidence.mkdir()
            binding_path = evidence / "execution_manifest_protocol190.json"
            auth_path = evidence / "R3_PROTOCOL190_MODEL_CALL_AUTHORIZED.json"
            sidecar_path = data / "execution_manifest_protocol190.json"
            training_config = {"seed": 17, "epochs": 3, "final_checkpoint_update": 15}
            sources = {"trainer": "a" * 64, "executor": "b" * 64}
            base_evidence = {"summary": "c" * 64, "seal": "d" * 64}
            runtime = {"python_executable": "/frozen/python", "packages": {"torch": "frozen"}}
            trainer = types.SimpleNamespace(
                TRAINING_CONFIG=training_config,
                MODEL_DIR=Path("/frozen/qwen3-8b"),
                EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256=base_evidence,
                runtime_identity=lambda: runtime,
            )
            auth = {
                "status": "R3_PROTOCOL190_MODEL_CALL_AUTHORIZED",
                "protocol": "Protocol190",
                "scope": "one_fresh_selected19_sft_and_one_frozen_40_key_endpoint",
                "base_commit": executor.BASE_COMMIT,
                "training_config": training_config,
                "training_manifest_sha256": executor.EXPECTED_TRAIN_MANIFEST,
                "training_jsonl_sha256": executor.EXPECTED_TRAIN_JSONL,
                "model_inventory_sha256": executor.EXPECTED_MODEL_INVENTORY,
                "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
                "endpoint_manifest_sha256": executor.EXPECTED_ENDPOINT_MANIFEST,
                "legacy_protocol187_execution_manifest_sha256": executor.EXPECTED_PROTOCOL187_BINDING,
                "base_endpoint_evidence_sha256": base_evidence,
                "runtime_identity": runtime,
                "source_bindings": sources,
                "training_run_root": str(executor.RUN_ROOT),
                "endpoint_run_root": str(executor.ENDPOINT_ROOT),
                "status_root": str(executor.STATUS_ROOT),
                "one_shot": {"training_dispatches": 1, "endpoint_dispatches": 1, "resume": False, "retry": False},
                "forbidden": ["TASK04", "R4", "extra_seed", "blind", "Terminal-Bench", "credit_experiments", "cleanup"],
            }
            auth_bytes = (json.dumps(auth, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
            auth_path.write_bytes(auth_bytes)
            binding = {
                "status": "R3_PROTOCOL190_EXECUTION_BINDING_FROZEN",
                "protocol": "Protocol190",
                "base_commit": executor.BASE_COMMIT,
                "r3_execution_commit": executor.BASE_COMMIT,
                "legacy_protocol187_execution_manifest_sha256": executor.EXPECTED_PROTOCOL187_BINDING,
                "original_training_manifest_sha256": executor.EXPECTED_TRAIN_MANIFEST,
                "training_jsonl_sha256": executor.EXPECTED_TRAIN_JSONL,
                "model_inventory_sha256": executor.EXPECTED_MODEL_INVENTORY,
                "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
                "endpoint_manifest_sha256": executor.EXPECTED_ENDPOINT_MANIFEST,
                "base_endpoint_evidence_sha256": base_evidence,
                "training_run_root": str(executor.RUN_ROOT),
                "endpoint_run_root": str(executor.ENDPOINT_ROOT),
                "status_root": str(executor.STATUS_ROOT),
                "model_path": str(trainer.MODEL_DIR),
                "training_config": training_config,
                "runtime_identity": runtime,
                "execution_source_sha256": sources,
                "authorization_sha256": executor.sha_file(auth_path),
            }
            binding_bytes = (json.dumps(binding, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
            binding_path.write_bytes(binding_bytes)
            sidecar_path.write_bytes(binding_bytes)
            manifest_path = data / "training_manifest.json"
            manifest_path.write_text(json.dumps({"r3_execution_commit": executor.BASE_COMMIT}), encoding="utf-8")
            with (
                patch.object(executor, "EXECUTION_BINDING", binding_path),
                patch.object(executor, "AUTHORIZATION", auth_path),
                patch.object(executor, "DATA_DIR", data),
                patch.object(executor, "source_bindings", return_value=sources),
            ):
                observed, observed_auth = executor.validate_binding_and_authorization(trainer)
                self.assertEqual(observed, binding)
                self.assertEqual(observed_auth, auth)
                sidecar_path.write_text(json.dumps(binding), encoding="utf-8")
                with self.assertRaisesRegex(RuntimeError, "byte-identical"):
                    executor.validate_binding_and_authorization(trainer)

    def test_endpoint_dispatch_requires_its_dedicated_attestation(self):
        source = (ROOT / "scripts/r3_protocol190_executor.py").read_text(encoding="utf-8")
        self.assertIn('"protocol190_endpoint_preflight_attestation.json"', source)
        self.assertIn('"R3_PROTOCOL190_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS"', source)
        self.assertIn('"R3_PROTOCOL190_SFT_15_UPDATES_VALIDATED"', source)

    def test_training_dispatch_runs_launch_audit_once_before_claim(self):
        executor = load_executor()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            status_root = root / "status"
            status_root.mkdir()
            (status_root / "protocol190_training_preflight_attestation.json").write_text(
                "{}\n", encoding="utf-8"
            )
            auth_path = root / "auth.json"
            auth_path.write_text("{}\n", encoding="utf-8")
            binding_path = root / "binding.json"
            binding_path.write_text("{}\n", encoding="utf-8")
            supervisor_path = root / "supervisor.py"
            supervisor_path.write_text("# test supervisor\n", encoding="utf-8")
            audit = {
                "host": executor.EXPECTED_HOST,
                "gpu_idle": True,
                "disk_projected_free_bytes": executor.DISK_GUARD + 100,
                "related_processes": [],
                "gpus": [
                    {"index": index, "memory_used_mib": 0, "utilization_percent": 0}
                    for index in range(8)
                ],
            }
            trainer = types.SimpleNamespace(live_host_audit=lambda: audit)
            supervisor = types.SimpleNamespace(
                submit_tmux_supervisor=lambda claim, path: {"status": "R3_JOB_TMUX_SUBMITTED"}
            )
            launch_audit_calls = []

            def write_launch_audit_once():
                launch_audit_calls.append(True)
                executor.write_new_json(status_root / "protocol190_training_launch_audit.json", {"status": "PASS"})
                return {"status": "PASS"}

            with (
                patch.object(executor, "STATUS_ROOT", status_root),
                patch.object(executor, "RUN_ROOT", root / "run"),
                patch.object(executor, "ENDPOINT_ROOT", root / "endpoint"),
                patch.object(executor, "REPO_ROOT", root),
                patch.object(executor, "AUTHORIZATION", auth_path),
                patch.object(executor, "EXECUTION_BINDING", binding_path),
                patch.object(executor, "SUPERVISOR_PATH", supervisor_path),
                patch.object(executor, "import_runtime_modules", return_value=(trainer, object(), supervisor)),
                patch.object(executor, "validate_binding_and_authorization", return_value=({}, {})),
                patch.object(executor, "safe_job_environment", return_value={}),
                patch.object(executor, "launch_audit", side_effect=write_launch_audit_once),
            ):
                result = executor.dispatch("training")

            self.assertEqual(result["status"], "R3_PROTOCOL190_JOB_SUBMITTED")
            self.assertEqual(launch_audit_calls, [True])
            self.assertTrue((status_root / "r3_sft_protocol190_training_seed17.claim.json").is_file())

    def test_child_entry_requires_exact_one_shot_claim_and_submission(self):
        executor = load_executor()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            status_root = root / "status"
            status_root.mkdir()
            auth_path = root / "auth.json"
            binding_path = root / "binding.json"
            auth_path.write_text("{}\n", encoding="utf-8")
            binding_path.write_text("{}\n", encoding="utf-8")
            job_id = executor.JOB_ENDPOINT
            claim_path = status_root / f"{job_id}.claim.json"
            environment = {
                "R3_PROTOCOL190_STAGE": "endpoint",
                "R3_PROTOCOL190_JOB_ID": job_id,
                "R3_PROTOCOL190_CLAIM_PATH": str(claim_path),
                "R3_PROTOCOL190_AUTHORIZATION_SHA256": executor.sha_file(auth_path),
                "R3_PROTOCOL190_EXECUTION_BINDING_SHA256": executor.sha_file(binding_path),
                "CUDA_VISIBLE_DEVICES": "0,1,2,3",
                "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
                "PYTHONPATH": os.pathsep.join((str(root / "scripts"), str(executor.R3_ROOT / "source"), str(root / "src"))),
            }
            claim = {
                "status": "R3_JOB_DISPATCH_CLAIMED",
                "protocol": "Protocol190",
                "stage": "endpoint",
                "job_id": job_id,
                "session_name": "r3_sft_protocol190_endpoint_seed17",
                "cwd": str(root),
                "argv": [executor.PYTHON, str(Path(executor.__file__).resolve()), "endpoint-child"],
                "environment": environment,
                "environment_sha256": executor.canonical_sha(environment),
                "authorization_sha256": executor.sha_file(auth_path),
                "execution_binding_sha256": executor.sha_file(binding_path),
                "fresh_host_audit": {
                    "host": executor.EXPECTED_HOST,
                    "gpu_idle": True,
                    "disk_projected_free_bytes": executor.DISK_GUARD + 100,
                    "related_processes": [],
                    "gpus": [
                        {"index": index, "memory_used_mib": 0, "utilization_percent": 0}
                        for index in range(8)
                    ],
                },
                "retry_permitted": False,
                "resume_permitted": False,
            }
            claim_path.write_text(json.dumps(claim), encoding="utf-8")
            executor.write_new_json(
                status_root / f"{job_id}.claim_attestation.json",
                {
                    "status": "R3_PROTOCOL190_ENDPOINT_DISPATCH_CLAIMED",
                    "claim_sha256": executor.sha_file(claim_path),
                    "fresh_host_audit": claim["fresh_host_audit"],
                    "retry_permitted": False,
                    "resume_permitted": False,
                },
            )
            executor.write_new_json(
                status_root / f"{job_id}.tmux_submission_attempted.json",
                {
                    "status": "R3_JOB_TMUX_SUBMISSION_ATTEMPTED",
                    "job_id": job_id,
                    "claim_sha256": executor.sha_file(claim_path),
                    "retry_permitted": False,
                },
            )
            with (
                patch.object(executor, "REPO_ROOT", root),
                patch.object(executor, "STATUS_ROOT", status_root),
                patch.object(executor, "AUTHORIZATION", auth_path),
                patch.object(executor, "EXECUTION_BINDING", binding_path),
                patch.dict(
                    os.environ,
                    {
                        **environment,
                        "R3_PROTOCOL190_AUTHORIZATION_SHA256": executor.sha_file(auth_path),
                        "R3_PROTOCOL190_EXECUTION_BINDING_SHA256": executor.sha_file(binding_path),
                    },
                ),
            ):
                evidence = executor.require_claimed_child("endpoint")
            self.assertEqual(evidence["claim_sha256"], executor.sha_file(claim_path))

    def test_supervisor_allows_only_closed_attempt05_and_protocol190_namespaces(self):
        path = ROOT / "scripts/r3_sft_job_supervisor.py"
        spec = importlib.util.spec_from_file_location("r3_protocol190_supervisor_under_test", path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"cannot load supervisor: {path}")
        supervisor = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(supervisor)
        self.assertTrue(supervisor.approved_session_name("r3_sft_protocol190_training_seed17"))
        self.assertFalse(supervisor.approved_session_name("r3_sft_attempt05_training_seed17"))
        self.assertFalse(supervisor.approved_session_name("r3_sft_protocol191_training_seed17"))
        self.assertFalse(supervisor.approved_session_name("task04_lr_low"))


if __name__ == "__main__":
    unittest.main()
