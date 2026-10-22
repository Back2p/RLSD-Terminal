from __future__ import annotations

import inspect
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "handoff/task132/runtime"))
import task132_runner as runner


class Task132QualificationTests(unittest.TestCase):
    def test_task132_uses_the_already_accepted_shared_state_machine(self):
        source = Path(runner.__file__).read_text(encoding="utf-8")
        self.assertIn("core.orchestrate_four_phases(", source)
        self.assertNotIn("def orchestrate_four_phases(", source)
        self.assertEqual(runner.PHASE_SEQUENCE,
                         ("pristine", "reference", "reset-01", "reset-02"))
        self.assertNotEqual(runner.RUN_ROOT, runner.TASK130_ROOT / "run")
        self.assertNotIn(runner.RUN_ROOT, runner.TASK130_ROOT.parents)
        self.assertNotIn(runner.TASK130_ROOT, runner.RUN_ROOT.parents)

    def test_task132_runtime_bundle_is_complete_and_rebased_to_its_mount_namespace(self):
        bundle = ROOT / "handoff/task132/runtime"
        manifest = runner.parse_runtime_manifest(bundle)
        self.assertEqual(set(manifest), runner.RUNTIME_REQUIRED)
        self.assertIn("/task132/", (bundle / "run_pristine.sh").read_text())
        self.assertNotIn("/task130/", (bundle / "run_pristine.sh").read_text())
        self.assertIn("TASK132_VERIFIER_ADAPTER_RESULT_V1",
                      (bundle / "task132_verifier_adapter.py").read_text())
        self.assertIn("TASK132_RUNTIME_BUNDLE_SHA256SUMS.txt",
                      (bundle / "task132_assembly_probe.py").read_text())
        self.assertTrue((bundle / runner.SYNTHETIC_PHASE_NAME).is_file())
        self.assertNotEqual(
            runner.sha256_file(bundle / runner.RUNTIME_MANIFEST_NAME),
            runner.sha256_file(ROOT / "handoff/task130/runtime/TASK130_RUNTIME_BUNDLE_SHA256SUMS.txt"),
        )

    def test_production_container_command_uses_task132_only_resources_and_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, tests, evidence, logs = (root / name for name in ("runtime", "tests", "evidence", "logs"))
            for path in (runtime, tests, evidence, logs):
                path.mkdir()
            with patch.object(runner, "verify_task132_pytest_dependencies", return_value={"tree_sha256": "a" * 64}):
                argv = runner.task132_container_argv("pristine", runtime, tests, evidence, logs)
            joined = " ".join(argv)
            self.assertIn("task132-f592bd63-pristine", joined)
            self.assertIn("org.rlsd.task132=task132-f592bd63-20261022", joined)
            self.assertIn("dst=/task132,readonly", joined)
            self.assertIn("--network none", joined)
            self.assertIn("--cpus=1", joined)
            self.assertIn("--memory=2g", joined)
            self.assertIn("--pids-limit=256", joined)
            self.assertIn("CUDA_VISIBLE_DEVICES=", joined)
            self.assertNotIn("org.rlsd.task130", joined)
            self.assertNotIn("--privileged", joined)
            self.assertNotIn("--gpus", joined)
            self.assertNotIn("docker.sock", joined)

    def test_reference_scope_allows_container_root_and_rejects_path_escape(self):
        for path in ("/bin/bash", "/home/user", "/home/user/logs/app.log"):
            with self.subTest(path=path):
                self.assertTrue(runner.reference_path_is_confined(path))
        for path in ("/etc/passwd", "/home/user/../etc/passwd", "/home/username/file"):
            with self.subTest(path=path):
                self.assertFalse(runner.reference_path_is_confined(path))

    def test_claim_schema_is_task132_one_shot_and_binds_all_evidence(self):
        runtime = {"runtime_manifest_sha256": "a" * 64, "runtime_tree_sha256": "b" * 64}
        pytest = {"tree_sha256": "c" * 64}
        claim = runner.build_claim_record(
            claim_id="task132-20261022T120000Z-0123456789ab",
            source_commit="d" * 40, runtime_identity=runtime, pytest_identity=pytest,
            preflight_sha256="e" * 64, e2e_sha256="f" * 64, probe_sha256="1" * 64,
        )
        self.assertEqual(claim["schema"], "TASK132_ENV_QUALIFICATION_CLAIM_V1")
        self.assertEqual(claim["authorized_stages"], ["PRISTINE", "REFERENCE_POSITIVE", "RESET_01", "RESET_02"])
        self.assertTrue(claim["one_shot"])
        self.assertFalse(claim["retry"])
        self.assertFalse(claim["resume"])
        self.assertEqual(claim["source_commit"], "d" * 40)
        self.assertEqual(claim["task_source_tree_sha256"], runner.FROZEN_TREE_SHA256)

    def test_claim_builder_rejects_bad_identity_and_missing_evidence(self):
        common = {
            "claim_id": "task132-20261022T120000Z-0123456789ab",
            "source_commit": "d" * 40,
            "runtime_identity": {"runtime_manifest_sha256": "a" * 64, "runtime_tree_sha256": "b" * 64},
            "pytest_identity": {"tree_sha256": "c" * 64},
            "preflight_sha256": "e" * 64, "e2e_sha256": "f" * 64,
            "probe_sha256": "1" * 64,
        }
        with self.assertRaises(runner.GateError):
            runner.build_claim_record(**(common | {"claim_id": "task130-reused"}))
        with self.assertRaises(runner.GateError):
            runner.build_claim_record(**(common | {"probe_sha256": "missing"}))

    def test_final_preclaim_gate_failure_does_not_create_formal_run_root(self):
        with tempfile.TemporaryDirectory() as directory:
            formal_root = Path(directory) / "formal-run"
            with patch.object(runner, "RUN_ROOT", formal_root), \
                    patch.object(runner.core, "verify_git_identity"), \
                    patch.object(runner.core, "verify_task_source",
                                 side_effect=runner.GateError("synthetic source drift")):
                with self.assertRaisesRegex(runner.GateError, "synthetic source drift"):
                    runner.final_preclaim_snapshot(
                        repo_root=Path(directory), code_commit="a" * 40,
                        helper=object(), source={"tree_sha256": "b" * 64}, current={},
                    )
            self.assertFalse(formal_root.exists())

    def test_launch_gate_failure_precedes_formal_run_root_creation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            formal_root = root / "formal-run"
            runtime_identity = {
                "runtime_manifest_sha256": "a" * 64,
                "runtime_tree_sha256": "b" * 64,
            }
            pytest_identity = {"tree_sha256": "c" * 64}
            immutable_130 = {"file_count": 1, "tree_sha256": "d" * 64}
            immutable_125 = {"sha256": "e" * 64}
            preflight = {
                "base": {
                    "task130_immutable_tree": immutable_130,
                    "task125_immutable_evidence": immutable_125,
                },
                "runtime_identity": runtime_identity,
                "pytest_dependency_identity": pytest_identity,
                "staged_runtime_paths": {
                    "pristine": str(root / "pristine"),
                    "reference": str(root / "reference"),
                },
            }
            receipt = {
                "runtime_identity": runtime_identity,
                "pytest_dependency_identity": pytest_identity,
                "receipt_sha256": "f" * 64,
            }
            current = {
                "task130_immutable_tree": immutable_130,
                "task125_immutable_evidence": immutable_125,
                "reusable_image": {"image_id": runner.IMAGE_ID},
                "task_source": {"tree_sha256": "1" * 64},
                "resource_limits": {}, "reference_operation_scope": {},
            }
            with patch.object(runner, "RUN_ROOT", formal_root), \
                    patch.object(runner.core, "verify_git_identity"), \
                    patch.object(runner, "validate_preflight_record", return_value=preflight), \
                    patch.object(runner, "validate_engineering_e2e_receipt", return_value=receipt), \
                    patch.object(runner, "validate_probe_receipt", return_value=receipt), \
                    patch.object(runner.core, "import_task126_helper", return_value=object()), \
                    patch.object(runner, "base_preflight", return_value=current), \
                    patch.object(runner, "load_contract", return_value=object()), \
                    patch.object(runner.core, "validate_runtime_interfaces", return_value={}), \
                    patch.object(runner, "final_preclaim_snapshot",
                                 side_effect=runner.GateError("synthetic final gate block")):
                with self.assertRaisesRegex(runner.GateError, "synthetic final gate block"):
                    runner.launch(
                        preflight_path=root / "preflight.json", e2e_path=root / "e2e.json",
                        probe_path=root / "probe.json", repo_root=root, code_commit="2" * 40,
                    )
            self.assertFalse(formal_root.exists())

    def test_task132_summary_namespace_is_distinct_and_validated(self):
        def prepare(_phase):
            return {"event_fields": {"task_namespace": "TASK132", "engineering_only": True}}

        def execute(phase, _context):
            return {
                "phase": phase, "returncode": 0, "stop_reason": None,
                "evidence_dir": "synthetic/evidence", "logs_dir": "synthetic/logs",
            }

        def validate(phase, _result, _context):
            result = {
                "status": runner.PHASE_VALIDATION_STATUS[phase],
                "snapshot": {"normalization": runner.NORMALIZATION, "state": "same"},
            }
            if phase == "pristine":
                result["verifier"] = {"status": "VALID_NEGATIVE", "reward": "0"}
            elif phase == "reference":
                result["verifier"] = {"status": "VALID_POSITIVE", "reward": "1"}
            return result

        pipeline = runner.core.orchestrate_four_phases(
            prepare_phase=prepare, execute_phase=execute, validate_phase=validate,
            emit_event=lambda _event: None, persist_phase_result=lambda _phase, _record: None,
        )
        summary = runner.core.build_pipeline_summary(
            pipeline, {"task_namespace": "TASK132"},
            synthetic_only=True, synthetic_namespace="TASK132",
        )
        runner.validate_summary_namespace(summary, synthetic=True)
        self.assertEqual(summary["schema"], "TASK132_SYNTHETIC_SUMMARY_V1")
        self.assertEqual(summary["status"], "TASK132_SYNTHETIC_ENGINEERING_PASS")
        summary["status"] = "TASK130_SINGLE_ENV_QUALIFIED"
        with self.assertRaises(runner.GateError):
            runner.validate_summary_namespace(summary, synthetic=True)

    def test_task132_identity_is_optional_on_the_reused_stage_validator(self):
        signature = inspect.signature(runner.core.validate_stage)
        self.assertEqual(signature.parameters["identity_namespace"].default, "TASK130")
        self.assertIn("identity_namespace", inspect.signature(runner.core.validate_structured_verifier).parameters)
        with self.assertRaises(runner.core.GateError):
            runner.core.validate_stage("pristine", {}, object(), identity_namespace="TASK999")


if __name__ == "__main__":
    unittest.main()
