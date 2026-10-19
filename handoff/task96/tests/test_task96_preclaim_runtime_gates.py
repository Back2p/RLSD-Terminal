from __future__ import annotations

import json
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import task96_h_preflight as pf
import task96_h_runner as runner


class Task96PreclaimRuntimeGateTests(unittest.TestCase):
    def test_gpu_uuid_normalizer_accepts_torch_uuid_bytes_and_nvidia_string(self):
        import uuid
        from types import SimpleNamespace

        expected = "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924"
        namespace = {}
        exec(runner.GPU_UUID_NORMALIZER_SOURCE, namespace)
        normalize = namespace["normalize_gpu_uuid"]
        variants = (
            uuid.UUID("76a1c4d1-4f62-4d52-081d-0d3406025924"),
            b"GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
            "76a1c4d1-4f62-4d52-081d-0d3406025924",
            expected,
        )
        for variant in variants:
            with self.subTest(variant=variant):
                self.assertEqual(normalize(variant), expected)
        self.assertIn("normalize_gpu_uuid(value)", runner.GPU_VISIBILITY_PROBE_SOURCE)
        self.assertIn("isinstance(value, uuid.UUID)", runner.GPU_VISIBILITY_PROBE_SOURCE)
        self.assertIn("raw_bytes = value.bytes", runner.GPU_VISIBILITY_PROBE_SOURCE)

    def test_gpu_uuid_normalizer_accepts_torch_cuuuid_integer_list(self):
        import uuid
        from types import SimpleNamespace

        raw_uuid = uuid.UUID("76a1c4d1-4f62-4d52-081d-0d3406025924")
        namespace = {}
        exec(runner.GPU_UUID_NORMALIZER_SOURCE, namespace)
        normalized = namespace["normalize_gpu_uuid"](SimpleNamespace(bytes=list(raw_uuid.bytes)))
        self.assertEqual(normalized, "GPU-" + str(raw_uuid))

    def test_gpu_uuid_normalizer_rejects_malformed_physical_uuid(self):
        namespace = {}
        exec(runner.GPU_UUID_NORMALIZER_SOURCE, namespace)
        with self.assertRaisesRegex(RuntimeError, "malformed physical CUDA UUID"):
            namespace["normalize_gpu_uuid"]("GPU-not-a-uuid")

    def test_generated_gpu_visibility_probe_is_valid_python(self):
        compile(runner.GPU_VISIBILITY_PROBE_SOURCE, "task95_gpu_visibility_probe", "exec")

    def test_ray_probe_temp_path_guard_reuses_short_unique_root(self):
        namespace = {}
        exec(runner.RAY_PROBE_PATH_GUARD_SOURCE, namespace)
        validate = namespace["validate_ray_probe_temp_dir"]
        short_root = "/mnt/data/ywj/t80_xxxxxxxx"
        probe_root = os.path.join(short_root, "probe")
        self.assertEqual(validate(probe_root), probe_root)
        with self.assertRaisesRegex(RuntimeError, "exceeds 107 bytes"):
            validate("/" + "x" * 80)
        self.assertIn("_temp_dir=ray_temp_dir", runner.GPU_VISIBILITY_PROBE_SOURCE)
        self.assertIn(
            'validate_ray_probe_temp_dir(os.path.join(os.environ["RAY_TMPDIR"], "probe"))',
            runner.GPU_VISIBILITY_PROBE_SOURCE,
        )
        self.assertNotIn("task95_gpu_visibility_probe_", runner.GPU_VISIBILITY_PROBE_SOURCE)

    def test_ray_gpu_probe_temp_subdir_cannot_widen_private_ipc_parent(self):
        with tempfile.TemporaryDirectory() as temp_root:
            ipc_parent = Path(temp_root) / "t80_abcdefgh"
            ipc_parent.mkdir(mode=0o700)
            os.chmod(ipc_parent, 0o700)
            # This is the exact child component selected by the production
            # probe; its short-path budget is covered by the preceding test.
            probe_temp_dir = ipc_parent / "probe"
            probe_temp_dir.mkdir(mode=0o700)
            # Ray session setup may make its own _temp_dir broadly accessible.
            os.chmod(probe_temp_dir, 0o777)
            self.assertEqual(ipc_parent.stat().st_mode & 0o777, 0o700)
            self.assertEqual(probe_temp_dir.parent, ipc_parent)

    def test_task16_model_inventory_excludes_only_root_cache_and_binds_payload(self):
        with tempfile.TemporaryDirectory() as temp_root:
            root = Path(temp_root) / "critic"
            root.mkdir()
            config_bytes = b'{"model_type":"qwen3"}'
            (root / "config.json").write_bytes(config_bytes)
            payload_files = {"config.json": config_bytes}
            for index in range(1, 6):
                payload_files[f"model-{index:05d}-of-00005.safetensors"] = f"weights-{index}".encode()
            for relative_path, payload in payload_files.items():
                (root / relative_path).write_bytes(payload)
            metadata_root = root / ".cache" / "huggingface" / "download"
            metadata_root.mkdir(parents=True)
            (metadata_root / "unreadable-cache-marker").write_bytes(b"not model payload")
            for relative_path, payload in payload_files.items():
                etag = hashlib.sha256(payload).hexdigest() if relative_path.endswith(".safetensors") else "config-etag"
                metadata_path = metadata_root / f"{relative_path}.metadata"
                metadata_path.write_text(
                    f"{pf.TASK16_CRITIC_HF_REVISION}\n{etag}\n",
                    encoding="utf-8",
                )

            result = pf.task16_critic_payload_inventory(root)

            self.assertEqual(result["model_path"], str(root.resolve()))
            self.assertEqual(result["hub_repo_id"], pf.TASK16_CRITIC_HF_REPO_ID)
            self.assertEqual(result["hub_revision"], pf.TASK16_CRITIC_HF_REVISION)
            self.assertEqual(result["files"], 6)
            self.assertEqual(result["bytes"], sum(map(len, payload_files.values())))
            self.assertEqual(result["excluded_nonpayload_directories"], [".cache"])
            self.assertEqual(result["config_model_type"], "qwen3")
            self.assertEqual(result["verified_safetensors_hub_etags"], 5)
            self.assertEqual(len(result["tree_sha256"]), 64)

    def test_task16_model_inventory_rejects_non_qwen_config(self):
        with tempfile.TemporaryDirectory() as temp_root:
            root = Path(temp_root) / "critic"
            root.mkdir()
            (root / "config.json").write_text('{"model_type":"other"}', encoding="utf-8")
            with self.assertRaisesRegex(pf.PreflightError, "not Qwen3"):
                pf.task16_critic_payload_inventory(root)

    def test_task16_model_inventory_rejects_hub_revision_mismatch(self):
        with tempfile.TemporaryDirectory() as temp_root:
            root = Path(temp_root) / "critic"
            root.mkdir()
            (root / "config.json").write_text('{"model_type":"qwen3"}', encoding="utf-8")
            metadata_root = root / ".cache" / "huggingface" / "download"
            metadata_root.mkdir(parents=True)
            (metadata_root / "config.json.metadata").write_text(
                "0" * 40 + "\nconfig-etag\n", encoding="utf-8"
            )
            with self.assertRaisesRegex(pf.PreflightError, "Hub metadata revision mismatch"):
                pf.task16_critic_payload_inventory(root)

    def test_gpu_visibility_validator_accepts_exact_parent_and_child_uuids(self):
        expected = {f"GPU-{index}" for index in range(8)}
        report = {
            "status": "PASS",
            "parent_cuda_visible_devices": "0,1,2,3,4,5,6,7",
            "parent": {"count": 8, "uuids": sorted(expected), "forbidden_model_imports": False},
            "ray_child": {"count": 8, "uuids": sorted(expected), "forbidden_model_imports": False,
                          "worker_effective_condition": "hindsight",
                          "worker_training_metadata_condition": "hindsight",
                          "strict_gate_environment": "1"},
            "ray_shutdown": True,
            "model_calls": 0,
            "generation_requests": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
        }
        summary = runner.validate_gpu_visibility_report(report, expected)
        self.assertEqual(summary["parent_gpu_uuids"], sorted(expected))
        self.assertEqual(summary["ray_child_gpu_uuids"], sorted(expected))
        self.assertEqual(summary["model_calls"], 0)

    def test_gpu_visibility_validator_rejects_ray_child_uuid_mismatch(self):
        expected = {f"GPU-{index}" for index in range(8)}
        report = {
            "status": "PASS",
            "parent_cuda_visible_devices": "0,1,2,3,4,5,6,7",
            "parent": {"count": 8, "uuids": sorted(expected), "forbidden_model_imports": False},
            "ray_child": {"count": 8, "uuids": sorted(expected - {"GPU-7"}) + ["GPU-other"], "forbidden_model_imports": False,
                          "worker_effective_condition": "hindsight",
                          "worker_training_metadata_condition": "hindsight",
                          "strict_gate_environment": "1"},
            "ray_shutdown": True,
            "model_calls": 0,
            "generation_requests": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
        }
        with self.assertRaisesRegex(runner.RunnerError, "UUID set differs"):
            runner.validate_gpu_visibility_report(report, expected)

    def test_gpu_visibility_validator_rejects_ray_child_method_mismatch(self):
        expected = {f"GPU-{index}" for index in range(8)}
        report = {
            "status": "PASS",
            "parent_cuda_visible_devices": "0,1,2,3,4,5,6,7",
            "parent": {"count": 8, "uuids": sorted(expected), "forbidden_model_imports": False},
            "ray_child": {"count": 8, "uuids": sorted(expected), "forbidden_model_imports": False,
                          "worker_effective_condition": "grpo",
                          "worker_training_metadata_condition": "grpo",
                          "strict_gate_environment": "1"},
            "ray_shutdown": True,
            "model_calls": 0,
            "generation_requests": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
        }
        with self.assertRaisesRegex(runner.RunnerError, "did not resolve the sealed Task96 config"):
            runner.validate_gpu_visibility_report(report, expected)

    def test_gpu_probe_persists_failure_evidence_and_validates_only_once(self):
        expected = set(pf.EXPECTED_GPU_UUIDS)
        report = {
            "status": "PASS",
            "parent_cuda_visible_devices": "0,1,2,3,4,5,6,7",
            "parent": {"count": 8, "uuids": sorted(expected), "forbidden_model_imports": False},
            "ray_child": {"count": 8, "uuids": sorted(expected), "forbidden_model_imports": False,
                          "worker_effective_condition": "hindsight",
                          "worker_training_metadata_condition": "hindsight",
                          "strict_gate_environment": "1"},
            "ray_shutdown": True,
            "model_calls": 0,
            "generation_requests": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
        }
        with tempfile.TemporaryDirectory() as temp_root:
            bundle = Path(temp_root) / "bundle"
            bundle.mkdir()
            plan = {
                "parent_environment": {
                    "CUDA_VISIBLE_DEVICES": "0,1,2,3,4,5,6,7",
                    "PYTHONPATH": "",
                    "RAY_TMPDIR": temp_root,
                },
                "working_directory": temp_root,
                "resolved_config_path": str(Path(temp_root) / "resolved_grpo.json"),
                "source_bindings": {"python_executable_sha256": "a" * 64},
            }
            Path(plan["resolved_config_path"]).write_text("{}", encoding="utf-8")
            completed = runner.subprocess.CompletedProcess(
                args=[str(pf.PINNED_PYTHON), "-c", "probe"],
                returncode=0,
                stdout=json.dumps(report) + "\n",
                stderr="",
            )
            with (
                mock.patch.object(pf, "resource_snapshot", side_effect=[{"state": "before"}, {"state": "after"}]),
                mock.patch.object(pf, "TASK96_TRAINER", Path(runner.__file__).with_name("task96_h_runner.py")),
                mock.patch.object(runner.subprocess, "run", return_value=completed),
                mock.patch.object(
                    runner,
                    "validate_gpu_visibility_report",
                    side_effect=runner.RunnerError("fixture forced validation rejection"),
                ) as validate,
                self.assertRaisesRegex(runner.RunnerError, "same-environment parent/Ray-child GPU gate blocked"),
            ):
                runner._run_gpu_visibility_probe(bundle, plan)

            validate.assert_called_once()
            attestations = list(bundle.glob("gpu_visibility_probe_*.json"))
            self.assertEqual(len(attestations), 1)
            saved = json.loads(attestations[0].read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "BLOCKED")
            self.assertIsNone(saved["validated_summary"])
            self.assertEqual(saved["error"], "RunnerError: fixture forced validation rejection")
            self.assertFalse(saved["claim_created"])
            self.assertFalse(saved["run_root_created"])
            self.assertEqual(saved["model_calls"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
