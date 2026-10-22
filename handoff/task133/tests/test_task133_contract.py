import hashlib
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "handoff/task130/runtime"))
sys.path.insert(0, str(REPO / "handoff/task132/runtime"))
sys.path.insert(0, str(REPO / "handoff/task133/runtime"))

import task130_runner as core
import task133_assembly_probe as assembly_probe
import task133_contract as contract
import task133_runner as runner


NORMALIZATION = "Excludes mtimes, container ID/hostname, and other ephemeral metadata."


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def six_case_config():
    names = [f"test_{index}" for index in range(6)]
    ids = [digest(f"test_frozen::test_{index}") for index in range(6)]
    paths = {ids[index]: digest(f"/home/user/expected-output-{index}.txt") for index in range(6)}
    return {
        "schema": "TASK133_TASK_ENV_CONFIG_V1",
        "task_id": "synthetic-task133-six-case-contract",
        "synthetic_only": True,
        "formal_claim_created": False,
        "source": {"tree_sha256": "a" * 64, "files": {"test.py": "b" * 64}},
        "verifier": {"expected_case_count": 6, "expected_case_id_sha256": ids,
                     "negative_semantics": {"expected_missing_output_path_sha256": paths}},
        "initial_state": {"expected_case_count": 1, "expected_case_id_sha256": [digest("initial::test_ok")]},
    }, names, paths


def junit_for(config, outcomes):
    root = ET.Element("testsuite", {
        "name": "pytest", "tests": str(len(outcomes)),
        "failures": str(sum(kind in {"assert", "missing"} for kind, _ in outcomes)),
        "errors": str(sum(kind == "error" for kind, _ in outcomes)),
        "skipped": "0",
    })
    for index, (kind, target_path) in enumerate(outcomes):
        case = ET.SubElement(root, "testcase", {"classname": "test_frozen", "name": f"test_{index}"})
        if kind == "assert":
            ET.SubElement(case, "failure", {"type": "AssertionError", "message": "not satisfied"})
        elif kind == "missing":
            ET.SubElement(case, "failure", {
                "type": "FileNotFoundError",
                "message": f"No such file or directory: '{target_path}'",
            })
        elif kind == "error":
            ET.SubElement(case, "error", {"type": "ImportError", "message": "cannot import dependency"})
    return ET.tostring(root, encoding="unicode")


def console_summary(text):
    return f"===== {text} =====\n"


class Task133DynamicContractTests(unittest.TestCase):
    def setUp(self):
        self.config, self.names, self.paths = six_case_config()
        contract.validate_config(self.config)

    def test_six_exact_output_absences_are_valid_negative(self):
        outcomes = [("missing", f"/home/user/expected-output-{index}.txt") for index in range(6)]
        result = contract.classify_result(
            config=self.config, junit_xml=junit_for(self.config, outcomes), returncode=1,
            stdout=console_summary("6 failed in 0.01s"), phase="pristine",
        )
        self.assertEqual((result["status"], result["reward"]), ("VALID_NEGATIVE", "0"))

    def test_mixed_assertion_and_exact_absence_are_valid_negative(self):
        outcomes = [("assert", None)] + [
            ("missing", f"/home/user/expected-output-{index}.txt") for index in range(1, 6)
        ]
        result = contract.classify_result(
            config=self.config, junit_xml=junit_for(self.config, outcomes), returncode=1,
            stdout=console_summary("6 failed in 0.02s"), phase="pristine",
        )
        self.assertEqual((result["status"], result["reward"]), ("VALID_NEGATIVE", "0"))

    def test_partial_passes_with_only_audited_task_negatives_are_valid_negative(self):
        outcomes = [
            ("pass", None), ("assert", None),
            ("missing", "/home/user/expected-output-2.txt"),
            ("pass", None), ("assert", None), ("pass", None),
        ]
        result = contract.classify_result(
            config=self.config, junit_xml=junit_for(self.config, outcomes), returncode=1,
            stdout=console_summary("3 passed, 3 failed in 0.02s"), phase="pristine",
        )
        self.assertEqual((result["status"], result["reward"]), ("VALID_NEGATIVE", "0"))

    def test_partial_passes_do_not_allow_unregistered_missing_paths(self):
        outcomes = [
            ("pass", None), ("missing", "/home/user/unregistered.txt"),
            ("assert", None), ("pass", None), ("pass", None), ("pass", None),
        ]
        result = contract.classify_result(
            config=self.config, junit_xml=junit_for(self.config, outcomes), returncode=1,
            stdout=console_summary("4 passed, 2 failed in 0.02s"), phase="pristine",
        )
        self.assertIsNone(result["reward"])

    def test_unlisted_missing_output_is_invalid(self):
        outcomes = [("missing", "/home/user/unregistered.txt")] + [
            ("assert", None) for _ in range(5)
        ]
        result = contract.classify_result(
            config=self.config, junit_xml=junit_for(self.config, outcomes), returncode=1,
            stdout=console_summary("6 failed in 0.02s"), phase="pristine",
        )
        self.assertEqual(result["reward"], None)

    def test_execution_error_is_invalid(self):
        outcomes = [("error", None)] + [("assert", None) for _ in range(5)]
        result = contract.classify_result(
            config=self.config, junit_xml=junit_for(self.config, outcomes), returncode=1,
            stdout=console_summary("5 failed, 1 error in 0.02s"), phase="pristine",
        )
        self.assertEqual(result["status"], "INVALID_EXECUTION_ERROR")
        self.assertIsNone(result["reward"])

    def test_all_pass_is_valid_positive(self):
        outcomes = [("pass", None) for _ in range(6)]
        result = contract.classify_result(
            config=self.config, junit_xml=junit_for(self.config, outcomes), returncode=0,
            stdout=console_summary("6 passed in 0.01s"), phase="reference",
        )
        self.assertEqual((result["status"], result["reward"]), ("VALID_POSITIVE", "1"))

    def test_missing_test_identity_is_rejected(self):
        config = dict(self.config)
        config["verifier"] = dict(self.config["verifier"])
        config["verifier"]["expected_case_id_sha256"] = self.config["verifier"]["expected_case_id_sha256"][:-1]
        with self.assertRaises(contract.Task133ContractError):
            contract.validate_config(config)

    def test_synthetic_config_cannot_claim_production_status(self):
        config = dict(self.config)
        config["formal_claim_created"] = True
        with self.assertRaises(contract.Task133ContractError):
            contract.validate_config(config)

    def test_python_source_case_identity_derivation(self):
        fixture = REPO / "handoff/task133/tests/fixtures/synthetic_verifier.py"
        observed = runner.derive_pytest_case_ids(fixture)
        self.assertEqual(len(observed), 4)
        self.assertEqual(len(set(observed)), 4)

    def test_frozen_task_configs_are_distinct_and_have_dynamic_case_counts(self):
        configs = [
            runner.load_config(REPO / "handoff/task133/config/task133_task149.json"),
            runner.load_config(REPO / "handoff/task133/config/task133_task135.json"),
        ]
        self.assertEqual(
            [(item["ordered_index"], item["task_id"], item["task133_role"]) for item in configs],
            [(149, "task_000000_d1b8653e", "ENGINEERING_CANARY"),
             (135, "task_000000_77c55706", "PRIMARY_ENV_CANDIDATE")],
        )
        self.assertEqual([item["verifier"]["expected_case_count"] for item in configs], [14, 5])
        self.assertEqual([item["initial_state"]["expected_case_count"] for item in configs], [3, 5])
        self.assertNotEqual(configs[0]["source"]["tree_sha256"], configs[1]["source"]["tree_sha256"])


class Task133BuildRecipeTests(unittest.TestCase):
    def test_recipe_pins_base_and_uses_mounted_pytest(self):
        config = {"task_id": "task_000000_77c55706", "source": {
            "tree_sha256": "a" * 64,
            "files": {"environment/Dockerfile": "b" * 64},
        }}
        dockerfile = """FROM ubuntu:22.04
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked --mount=type=cache,target=/var/lib/apt,sharing=locked set -e && \\
    apt-get update && apt-get install -y python3-pip procps ca-certificates
RUN --mount=type=cache,target=/root/.cache/pip pip3 install --no-cache-dir pytest
"""
        with __import__("tempfile").TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "environment").mkdir()
            (root / "environment/Dockerfile").write_text(dockerfile)
            derived, identity = runner.derive_build_recipe(config, root)
        self.assertIn(runner.BASE_REFERENCE, derived)
        self.assertNotIn("--mount=type=cache", derived)
        self.assertIn("RUN true", derived)
        self.assertEqual(identity["schema"], "TASK133_DERIVED_DOCKER_RECIPE_V1")

    def test_recipe_rejects_unrecognized_base_or_pip_step(self):
        config = {"task_id": "task_000000_77c55706", "source": {
            "tree_sha256": "a" * 64, "files": {"environment/Dockerfile": "b" * 64},
        }}
        with __import__("tempfile").TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "environment").mkdir()
            (root / "environment/Dockerfile").write_text("FROM ubuntu:24.04\nRUN true\n")
            with self.assertRaises(runner.GateError):
                runner.derive_build_recipe(config, root)

    def test_recipe_rejects_copy_context_and_unbound_pip_dependency(self):
        config = {"task_id": "task_000000_77c55706", "source": {
            "tree_sha256": "a" * 64,
            "files": {"environment/Dockerfile": "b" * 64},
        }}
        with __import__("tempfile").TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "environment").mkdir()
            dockerfile = root / "environment/Dockerfile"
            dockerfile.write_text("FROM ubuntu:22.04\nCOPY . /app\nRUN pip3 install pytest\n")
            with self.assertRaises(runner.GateError):
                runner.derive_build_recipe(config, root)
            dockerfile.write_text("FROM ubuntu:22.04\nRUN pip3 install pytest another-package\n")
            with self.assertRaises(runner.GateError):
                runner.derive_build_recipe(config, root)

    def test_recipe_preserves_cleanup_after_removed_pytest_step(self):
        config = {"task_id": "task_000000_d1b8653e", "source": {
            "tree_sha256": "a" * 64,
            "files": {"environment/Dockerfile": "b" * 64},
        }}
        dockerfile = (
            "FROM ubuntu:22.04\n"
            "RUN apt-get update && pip3 install --no-cache-dir pytest "
            "&& rm -rf /var/lib/apt/lists/*\n"
        )
        with __import__("tempfile").TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "environment").mkdir()
            (root / "environment/Dockerfile").write_text(dockerfile)
            derived, _ = runner.derive_build_recipe(config, root)
        self.assertIn("RUN apt-get update && true && rm -rf /var/lib/apt/lists/*", derived)


class Task133PytestCompatibilityTests(unittest.TestCase):
    def test_compatibility_wheels_match_official_lock_and_metadata(self):
        lock = runner.read_pytest_compat_lock()
        self.assertEqual(lock["schema"], "TASK133_PYTEST_COMPAT_WHEELS_V1")
        self.assertEqual(
            {item["distribution"]: item["version"] for item in lock["wheels"]},
            runner.PYTEST_COMPAT_DISTRIBUTIONS,
        )
        self.assertTrue(all(item["url"].startswith("https://files.pythonhosted.org/") for item in lock["wheels"]))

    def test_compatibility_overlay_is_extracted_with_verified_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            identity = runner.extract_pytest_compat_bundle(Path(temporary))
            root = Path(identity["path"])
            self.assertEqual(runner.tree_manifest(root), identity["files"])
            self.assertEqual(runner.core.source_tree_sha256(root), identity["tree_sha256"])
            manifest = root / "TASK133_PYTEST_COMPAT_SHA256SUMS.txt"
            self.assertEqual(runner.sha256_file(manifest), identity["manifest_sha256"])
            self.assertEqual(identity["distributions"], runner.PYTEST_COMPAT_DISTRIBUTIONS)
            self.assertEqual(root.stat().st_mode & 0o777, 0o555)
            environment = {
                "PYTHONPATH": str(root), "PYTHONNOUSERSITE": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
            }
            imported = subprocess.run(
                [sys.executable, "-S", "-c",
                 "import exceptiongroup, typing_extensions, importlib.metadata as m; "
                 "print(m.version('exceptiongroup')); print(m.version('typing-extensions'))"],
                env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, timeout=10, check=False,
            )
            self.assertEqual(imported.returncode, 0, imported.stderr)
            self.assertEqual(imported.stdout.splitlines(), ["1.3.1", "4.15.0"])


class Task133ReferenceScopeTests(unittest.TestCase):
    def test_container_shebang_and_relative_workspace_script_are_allowed(self):
        references = (
            "#!/usr/bin/env bash\nset -eu\nmkdir -p /home/user/work\n"
            "cd /home/user/work\n./watchdog.sh\nprintf done > result.txt\n",
            "#!/bin/bash\nset -eu\nprintf done > /home/user/result.txt\n",
        )
        for reference in references:
            with self.subTest(reference_hash=digest(reference)):
                with __import__("tempfile").TemporaryDirectory() as temporary:
                    path = Path(temporary) / "solve.sh"
                    path.write_text(reference)
                    config = {"reference": {"sha256": digest(reference), "mode_octal": "600"}}
                    result = runner.verify_reference_scope(path, config)
                self.assertEqual(result["status"], "PASS")

    def test_reference_scope_rejects_external_paths_and_parent_traversal(self):
        samples = (
            "#!/usr/bin/env bash\nprintf x > /etc/hosts\n",
            "#!/usr/bin/env bash\ncd /home/user/../root\n",
        )
        for reference in samples:
            with self.subTest(reference_hash=digest(reference)):
                with __import__("tempfile").TemporaryDirectory() as temporary:
                    path = Path(temporary) / "solve.sh"
                    path.write_text(reference)
                    config = {"reference": {"sha256": digest(reference), "mode_octal": "600"}}
                    with self.assertRaises(runner.GateError):
                        runner.verify_reference_scope(path, config)


class Task133PrepareAttemptTests(unittest.TestCase):
    def test_prepare_attempt_runs_without_unbound_scope_alias(self):
        config_path = REPO / "handoff/task133/config/task133_task149.json"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state_root = root / "state"
            run_root = state_root / "formal-run"
            with (
                patch.object(runner.core, "verify_git_identity"),
                patch.object(runner, "verify_source", return_value={"status": "PASS"}),
                patch.object(runner, "verify_reference_scope", return_value={"status": "PASS"}) as scope_check,
                patch.object(runner, "validate_docker_environment", return_value={"resources": {}}),
                patch.object(runner, "task_state_root", return_value=state_root),
                patch.object(runner, "task_run_root", return_value=run_root),
                patch.object(runner, "attempt_id", return_value="synthetic-attempt"),
                patch.object(runner, "run_fixed_server_regressions", return_value={"status": "PASS"}),
                patch.object(runner, "build_image", return_value={"status": "PASS"}),
                patch.object(runner, "verify_image", return_value={"image_id": "sha256:synthetic"}),
                patch.object(runner, "stage_task_bundle", return_value={"paths": {}}),
                patch.object(runner, "host_runtime_identity", return_value={"identity_sha256": "a" * 64}),
            ):
                result = runner.prepare_attempt(config_path, "b" * 40)
            receipt_exists = Path(result["receipt_path"]).is_file()

        self.assertEqual(result["status"], "TASK133_PREFLIGHT_PASS")
        self.assertEqual(scope_check.call_count, 1)
        self.assertTrue(receipt_exists)
        self.assertFalse(result["scope"]["claim_created"])
        self.assertFalse(result["scope"]["run_started_created"])


class Task133ContainerIsolationTests(unittest.TestCase):
    def test_container_command_grants_only_dac_override(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = {name: root / name for name in (
                "runtime", "tests", "deps", "compat", "evidence", "logs", "reference",
            )}
            for path in paths.values():
                path.mkdir()
            with patch.object(runner, "TASK132_PYTEST_DEPS", paths["deps"]):
                command = runner.container_command(
                    config={"task_id": "task_000000_d1b8653e"},
                    image_id="sha256:" + "a" * 64,
                    runtime=paths["runtime"], tests=paths["tests"],
                    compat=paths["compat"],
                    evidence=paths["evidence"], logs=paths["logs"], phase="probe",
                    name="task133-test-probe", owner_label="task133-test", reference=paths["reference"],
                    probe=True,
                )

        self.assertIn("--cap-drop=ALL", command)
        self.assertIn("--cap-add=DAC_OVERRIDE", command)
        self.assertIn("--security-opt=no-new-privileges", command)
        self.assertIn("--network=none", command)
        self.assertIn("PYTHONPATH=/task133-pytest-compat:/task133-deps:/task133", command)
        self.assertTrue(any("dst=/task133-pytest-compat,readonly" in item for item in command))
        self.assertNotIn("--privileged", command)
        self.assertFalse(any("docker.sock" in item for item in command))

    def test_probe_frozen_input_paths_match_production_mounts(self):
        config = {
            "verifier": {"sha256": "a" * 64},
            "initial_state": {"sha256": "b" * 64},
            "reference": {"sha256": "c" * 64},
        }
        self.assertEqual(assembly_probe.expected_frozen_input_paths(config), {
            "/tests/test_final_state.py": "a" * 64,
            "/task133/test_initial_state.py": "b" * 64,
            "/task133-reference/solve.sh": "c" * 64,
        })


class Task133SharedStateMachineTests(unittest.TestCase):
    def _run_pipeline(self, *, fail_phase=None, mismatch_reset=False):
        events, persisted, invoked = [], [], []

        def prepare(phase):
            return {"event_fields": {"test_mode": True}}

        def execute(phase, _context):
            invoked.append(phase)
            if phase == fail_phase:
                return {"phase": phase, "returncode": 9, "stop_reason": None,
                        "evidence_dir": "/synthetic/evidence", "logs_dir": "/synthetic/logs"}
            return {"phase": phase, "returncode": 0, "stop_reason": None,
                    "evidence_dir": "/synthetic/evidence", "logs_dir": "/synthetic/logs"}

        def validate(phase, result, _context):
            if result["returncode"]:
                raise runner.GateError(f"failed at {phase}")
            status = core.PHASE_VALIDATION_STATUS[phase]
            snapshot = {"normalization": NORMALIZATION, "empty": True}
            if mismatch_reset and phase == "reset-02":
                snapshot["empty"] = False
            output = {"status": status, "snapshot": snapshot}
            if phase == "pristine":
                output["verifier"] = {"status": "VALID_NEGATIVE", "reward": "0"}
            if phase == "reference":
                output["verifier"] = {"status": "VALID_POSITIVE", "reward": "1"}
            return output

        try:
            pipeline = core.orchestrate_four_phases(
                prepare_phase=prepare, execute_phase=execute, validate_phase=validate,
                emit_event=events.append, persist_phase_result=lambda phase, item: persisted.append(phase),
            )
        except runner.core.GateError:
            pipeline = None
        return pipeline, invoked, events, persisted

    def test_success_uses_shared_order_and_persists_all_phases(self):
        pipeline, invoked, events, persisted = self._run_pipeline()
        self.assertEqual(tuple(invoked), core.PHASE_SEQUENCE)
        self.assertEqual(pipeline["pipeline_status"], "ALL_FOUR_PHASES_VALIDATED")
        self.assertEqual(len(persisted), 4)
        self.assertEqual(sum(event["event"] == "phase_validated" for event in events), 4)

    def test_failure_short_circuits_later_phases(self):
        cases = (
            ("pristine", ["pristine"], []),
            ("reference", ["pristine", "reference"], ["pristine"]),
        )
        for failed_phase, expected_invoked, expected_persisted in cases:
            with self.subTest(failed_phase=failed_phase):
                pipeline, invoked, _, persisted = self._run_pipeline(fail_phase=failed_phase)
                self.assertIsNone(pipeline)
                self.assertEqual(invoked, expected_invoked)
                self.assertEqual(persisted, expected_persisted)

    def test_reset_mismatch_rejects_pipeline(self):
        pipeline, invoked, events, persisted = self._run_pipeline(mismatch_reset=True)
        self.assertIsNone(pipeline)
        self.assertEqual(tuple(invoked), core.PHASE_SEQUENCE)
        self.assertEqual(persisted, list(core.PHASE_SEQUENCE))
        self.assertEqual(sum(event["event"] == "phase_validated" for event in events), 4)

    def test_canary_gate_requires_claim_run_and_event_identity(self):
        with self.assertRaises(runner.GateError):
            runner.verify_canary_for_primary("0" * 40)


if __name__ == "__main__":
    unittest.main()
