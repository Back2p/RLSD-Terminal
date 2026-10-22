from __future__ import annotations

import sys
from pathlib import Path
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr
from io import StringIO
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "handoff/task130/runtime"
TASK130 = ROOT / "handoff/task130"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(TASK130))

import task130_runner as runner
import task130_engineering_e2e as engineering_e2e


def prepare_deps(root: Path) -> Path:
    deps = root / "pytest_deps"
    deps.mkdir()
    (deps / runner.PYTEST_DEPS_FILENAME).write_text(json.dumps({
        "schema": runner.PYTEST_DEPS_MANIFEST,
        "distributions": runner.PINNED_VERIFIER_DISTRIBUTIONS,
    }))
    return deps


class Task130RunnerContracts(unittest.TestCase):
    def _stage_evidence(self, root: Path, *, summary: str = "3 passed", phase: str = "pristine"):
        evidence = root / "evidence"
        logs = root / "logs"
        (evidence / "verifier").mkdir(parents=True)
        (logs / "verifier").mkdir(parents=True)
        (evidence / "initial_state.stdout.txt").write_text(
            "============================= test session starts ==============================\n"
            "collected 3 items\n"
            "============================== " + summary + " in 0.01s ==============================\n",
            encoding="utf-8",
        )
        (evidence / "initial_state.stderr.txt").write_text("", encoding="utf-8")
        (evidence / "initial_state.returncode.txt").write_text("0\n", encoding="ascii")
        (evidence / "initial_snapshot.json").write_text(json.dumps({
            "normalization": "Excludes mtimes, container ID/hostname, and other ephemeral metadata.",
            "synthetic_fixture": True,
        }), encoding="utf-8")
        (evidence / "initial_snapshot.stderr.txt").write_text("", encoding="utf-8")
        result = {
            "phase": phase,
            "returncode": 0,
            "stop_reason": None,
            "evidence_dir": str(evidence),
            "logs_dir": str(logs),
        }
        return result, evidence, logs

    def test_pristine_stage_uses_task130_console_parser_and_accepts_valid_negative(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            result, evidence, logs = self._stage_evidence(root)
            (evidence / "verifier_script.returncode.txt").write_text("0\n", encoding="ascii")
            contract = runner.load_contract(RUNTIME)
            verifier_result = {
                "phase": "pristine", "status": "VALID_NEGATIVE", "reward": "0",
            }
            with patch.object(runner, "validate_structured_verifier", return_value=verifier_result) as validate:
                validated = runner.validate_stage("pristine", result, contract)
            self.assertEqual(validated["status"], "PRISTINE_EXPECTED_NEGATIVE_PASS")
            self.assertEqual(validated["initial_state_tests"]["passed"], 3)
            self.assertEqual(validated["verifier"], verifier_result)
            validate.assert_called_once_with(
                evidence, logs, contract, phase="pristine",
                expected="VALID_NEGATIVE", reward="0",
            )

    def test_stage_rejects_wrong_initial_state_test_count_before_verifier(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            result, _, _ = self._stage_evidence(root, summary="4 passed")
            contract = runner.load_contract(RUNTIME)
            with patch.object(runner, "validate_structured_verifier") as validate:
                with self.assertRaises(runner.GateError):
                    runner.validate_stage("pristine", result, contract)
            validate.assert_not_called()

    def test_reference_stage_checks_frozen_solution_before_positive_verifier(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            result, evidence, logs = self._stage_evidence(root, phase="reference")
            (evidence / "action.returncode.txt").write_text("0\n", encoding="ascii")
            (evidence / "action.sha256.txt").write_text(runner.SOLUTION_SHA256 + "\n", encoding="ascii")
            (evidence / "action.mode.txt").write_text("600\n", encoding="ascii")
            (evidence / "action.stdout.txt").write_text("", encoding="utf-8")
            (evidence / "action.stderr.txt").write_text("", encoding="utf-8")
            (evidence / "verifier_script.returncode.txt").write_text("0\n", encoding="ascii")
            contract = runner.load_contract(RUNTIME)
            verifier_result = {"phase": "reference", "status": "VALID_POSITIVE", "reward": "1"}
            with patch.object(runner, "validate_structured_verifier", return_value=verifier_result) as validate:
                validated = runner.validate_stage("reference", result, contract)
            self.assertEqual(validated["status"], "REFERENCE_EXPECTED_POSITIVE_PASS")
            self.assertEqual(validated["action_sha256"], runner.SOLUTION_SHA256)
            validate.assert_called_once_with(
                evidence, logs, contract, phase="reference",
                expected="VALID_POSITIVE", reward="1",
            )

    def test_engineering_e2e_cli_accepts_four_arguments_after_script(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            argv = [
                "task130_engineering_e2e.py", str(RUNTIME), str(root / "attempt"),
                str(ROOT), "a" * 40,
            ]
            stderr = StringIO()
            with patch.object(engineering_e2e.sys, "argv", argv), \
                    patch.object(engineering_e2e, "run_e2e", side_effect=runner.GateError("test sentinel")) as run_e2e, \
                    redirect_stderr(stderr):
                self.assertEqual(engineering_e2e.main(), 2)
            run_e2e.assert_called_once_with(
                RUNTIME, root / "attempt", repo_root=ROOT, code_commit="a" * 40,
            )
            self.assertIn("test sentinel", stderr.getvalue())

    def test_engineering_runtime_stager_owns_dependency_directory_creation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            attempt = root / "attempt"
            source.mkdir()
            attempt.mkdir()
            (source / runner.RUNTIME_MANIFEST_NAME).write_text("synthetic manifest\n")
            (source / "probe.py").write_text("pass\n")

            def stage(destination):
                self.assertFalse(destination.exists())
                destination.mkdir(mode=0o700)
                return {"tree_sha256": "a" * 64}

            with patch.object(runner, "parse_runtime_manifest", return_value={"probe.py": "b" * 64}), \
                    patch.object(runner, "stage_pytest_dependencies", side_effect=stage) as stager:
                _, deps, identity = engineering_e2e.prepare_runtime(source, attempt)

            stager.assert_called_once_with(attempt / "pytest_deps")
            self.assertEqual(deps, attempt / "pytest_deps")
            self.assertEqual(identity["pytest_dependencies"]["tree_sha256"], "a" * 64)

    def test_synthetic_contract_preserves_phase_and_negative_path_policy(self):
        pristine = engineering_e2e.expected_scenario(
            "mixed-assertion-and-expected-missing-output",
            engineering_e2e.SCENARIOS["mixed-assertion-and-expected-missing-output"]
            | {"test_sha256": "a" * 64},
        )
        self.assertEqual(pristine["phase"], "pristine")
        self.assertEqual(len(pristine["negative_absence_allowlist"]), 2)
        reference = engineering_e2e.expected_scenario(
            "all-pass", engineering_e2e.SCENARIOS["all-pass"] | {"test_sha256": "b" * 64},
        )
        self.assertEqual(reference["phase"], "reference")
        self.assertEqual(reference["negative_absence_allowlist"], {})

    def test_runtime_manifest_matches_exact_container_files(self):
        self.assertEqual(set(runner.parse_runtime_manifest(RUNTIME)), runner.RUNTIME_REQUIRED)

    def test_exact_source_and_verifier_hashes_are_frozen(self):
        self.assertEqual(
            runner.SOURCE_FILE_SHA256["environment/test_initial_state.py"],
            "6ddb98087f33b87b51e55b58ad4c578877ca1e2dec9c85272386da076b0e823d",
        )
        self.assertEqual(
            runner.SOURCE_FILE_SHA256["tests/test.sh"],
            "52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3298",
        )

    def test_task126_host_helper_is_bound_to_approved_base(self):
        identity = runner.host_runtime_identity(ROOT)
        self.assertEqual(identity["task126_runner.py"], runner.PINNED_TASK126_HELPER_SHA256)
        self.assertEqual(identity["task126_verifier_contract.py"], runner.PINNED_TASK126_CONTRACT_SHA256)

    def test_formal_source_commit_requires_exact_clean_git_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            subprocess.run(["git", "init", "--quiet", str(repo)], check=True)
            subprocess.run([
                "git", "-C", str(repo), "-c", "user.name=Task130 Test",
                "-c", "user.email=task130@example.invalid", "commit", "--allow-empty",
                "--quiet", "-m", "test baseline",
            ], check=True)
            commit = subprocess.run(
                ["git", "-C", str(repo), "rev-parse", "HEAD"], check=True,
                capture_output=True, text=True,
            ).stdout.strip()
            self.assertEqual(
                runner.verify_git_identity(repo, commit),
                {"head": commit, "working_tree": "clean"},
            )
            with self.assertRaises(runner.GateError):
                runner.verify_git_identity(repo, "0" * 40)
            (repo / "untracked.txt").write_text("untracked", encoding="utf-8")
            with self.assertRaises(runner.GateError):
                runner.verify_git_identity(repo, commit)

    def test_all_three_phase_scripts_use_the_mounted_snapshot_path(self):
        for name in ("run_pristine.sh", "run_reference.sh", "run_reset.sh"):
            content = (RUNTIME / name).read_text(encoding="utf-8")
            with self.subTest(script=name):
                self.assertEqual(content.count("python3 /task130/task130_snapshot_initial_state.py"), 1)
                self.assertNotIn("/task130/snapshot_initial_state.py", content)

    def test_reference_script_runs_private_mode_0600_solution_through_bash(self):
        content = (RUNTIME / "run_reference.sh").read_text(encoding="utf-8")
        self.assertIn("bash /task130/solve.sh", content)
        self.assertIn("[ \"$solution_mode\" != '600' ]", content)
        self.assertNotIn("chmod", content)

    def test_container_mount_builder_is_shared_by_probe_and_reference(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            runtime = root / "runtime"
            positive = root / "runtime_positive"
            tests = root / "tests"
            evidence = root / "evidence"
            logs = root / "logs"
            for path in (runtime, positive, tests, evidence, logs):
                path.mkdir()
            prepare_deps(root)
            probe = runner.container_argv(
                "probe", runtime, tests, evidence, logs,
                pristine_runtime_dir=positive,
            )
            reference = runner.container_argv("reference", positive, tests, evidence, logs)
            probe_destinations = [arg for arg in probe if arg.startswith("type=bind,")]
            reference_destinations = [arg for arg in reference if arg.startswith("type=bind,")]
            self.assertIn(f"type=bind,src={runtime.resolve()},dst=/task130,readonly", probe_destinations)
            self.assertIn(
                f"type=bind,src={(root / 'pytest_deps').resolve()},dst=/task130-deps,readonly",
                probe_destinations,
            )
            self.assertIn(f"type=bind,src={positive.resolve()},dst=/task130-pristine,readonly", probe_destinations)
            self.assertIn(f"type=bind,src={positive.resolve()},dst=/task130,readonly", reference_destinations)

    def test_probe_is_cpu_only_network_isolated_and_not_privileged(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("runtime", "positive", "tests", "evidence", "logs"):
                (root / name).mkdir()
            prepare_deps(root)
            argv = runner.container_argv(
                "probe", root / "runtime", root / "tests", root / "evidence", root / "logs",
                pristine_runtime_dir=root / "positive",
            )
            self.assertEqual(argv[argv.index("--network") + 1], "none")
            self.assertIn("--cpus=1", argv)
            self.assertIn("--memory=2g", argv)
            self.assertIn("--pids-limit=256", argv)
            self.assertNotIn("--privileged", argv)
            self.assertNotIn("--gpus", argv)
            self.assertNotIn("/var/run/docker.sock", " ".join(argv))
            self.assertIn("CUDA_VISIBLE_DEVICES=", argv)
            self.assertEqual(runner.network_mode_for_phase("probe"), "none")

    def test_all_phases_are_offline_and_use_fixed_isolated_dependencies(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("runtime", "tests", "evidence", "logs"):
                (root / name).mkdir()
            prepare_deps(root)
            reference = runner.container_argv(
                "reference", root / "runtime", root / "tests", root / "evidence", root / "logs"
            )
            reset = runner.container_argv(
                "reset-01", root / "runtime", root / "tests", root / "evidence", root / "logs"
            )
            self.assertEqual(reference[reference.index("--network") + 1], "none")
            self.assertEqual(reset[reset.index("--network") + 1], "none")
            self.assertEqual(runner.network_mode_for_phase("pristine"), "none")
            self.assertEqual(runner.network_mode_for_phase("reference"), "none")
            self.assertEqual(runner.network_mode_for_phase("reset-01"), "none")
            self.assertIn("PYTHONPATH=/task130-deps", reference)
            self.assertIn("PYTEST_DISABLE_PLUGIN_AUTOLOAD=1", reference)

    def test_adapter_preserves_frozen_test_and_requires_structured_junit(self):
        adapter = (RUNTIME / "task130_verifier_adapter.py").read_text(encoding="utf-8")
        self.assertIn("EXPECTED_TEST_SHA256", adapter)
        self.assertIn("/tests/test_final_state.py", adapter)
        self.assertIn("--junitxml=", adapter)
        self.assertIn("classify_result", adapter)
        self.assertIn("reward_written", adapter)
        self.assertIn("synthetic-e2e", adapter)
        self.assertNotIn("bash /tests/test.sh", adapter)
        self.assertNotIn("curl", adapter)

    def test_synthetic_e2e_uses_production_mount_builder_and_is_cpu_offline(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            runtime, tests, evidence, logs = (root / name for name in ("runtime", "tests", "evidence", "logs"))
            for path in (runtime, tests, evidence, logs):
                path.mkdir()
            prepare_deps(root)
            argv = runner.synthetic_container_argv(
                "task130-e2e-contract-test", runtime, tests, evidence, logs,
                phase="reference",
            )
            self.assertEqual(argv[argv.index("--network") + 1], "none")
            self.assertIn("--cpus=1", argv)
            self.assertIn("--memory=2g", argv)
            self.assertIn("--pids-limit=256", argv)
            self.assertIn(f"type=bind,src={runtime.resolve()},dst=/task130,readonly", argv)
            self.assertIn("--mode synthetic-e2e --phase reference", argv[-1])
            self.assertNotIn("--privileged", argv)
            self.assertNotIn("--gpus", argv)
            self.assertNotIn("/var/run/docker.sock", " ".join(argv))

    def test_synthetic_phase_is_explicit_and_allowlisted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("runtime", "tests", "evidence", "logs"):
                (root / name).mkdir()
            prepare_deps(root)
            argv = runner.synthetic_container_argv(
                "task130-e2e-pristine-contract", root / "runtime", root / "tests",
                root / "evidence", root / "logs", phase="pristine",
            )
            self.assertIn("--mode synthetic-e2e --phase pristine", argv[-1])
            with self.assertRaises(runner.GateError):
                runner.synthetic_container_argv(
                    "task130-e2e-invalid-contract", root / "runtime", root / "tests",
                    root / "evidence", root / "logs", phase="engineering",
                )

    def test_synthetic_container_name_accepts_longest_registered_scenario(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("runtime", "tests", "evidence", "logs"):
                (root / name).mkdir()
            prepare_deps(root)
            argv = runner.synthetic_container_argv(
                "task130-e2e-mixed-assertion-and-expected-missing-output",
                root / "runtime", root / "tests", root / "evidence", root / "logs",
                phase="pristine",
            )
            self.assertIn("--name", argv)

    def test_structured_result_is_rechecked_before_reward_acceptance(self):
        source = (RUNTIME / "task130_runner.py").read_text(encoding="utf-8")
        validator = source[source.index("def validate_structured_verifier("):source.index("def run_cpu_tests(")]
        for required in ("verifier.junit.xml", "pytest.returncode.txt", "reward.txt", "classify_result", "junit_sha256"):
            with self.subTest(required=required):
                self.assertIn(required, validator)

    def test_formal_launch_requires_a_passing_engineering_e2e_receipt(self):
        source = (RUNTIME / "task130_runner.py").read_text(encoding="utf-8")
        launch_region = source[source.index("def launch("):source.index("def main(")]
        self.assertIn("e2e_record_path: Path", launch_region)
        self.assertIn("validate_engineering_e2e_receipt", launch_region)
        self.assertIn("engineering_e2e_receipt_sha256", launch_region)
        self.assertIn("verify_git_identity(repo_root, code_commit)", launch_region)

    def test_fixed_server_regressions_include_all_prior_verifier_contracts_and_task131(self):
        source = (RUNTIME / "task130_runner.py").read_text(encoding="utf-8")
        cpu_region = source[source.index("def run_cpu_tests("):source.index("def load_contract(")]
        for suite in ("task126", "task127", "task128", "task129", "task130", "task131"):
            with self.subTest(suite=suite):
                self.assertIn(f'handoff/{suite}/tests', cpu_region)

    def test_network_mode_rejects_unknown_phase(self):
        with self.assertRaises(runner.GateError):
            runner.network_mode_for_phase("unexpected")

    def test_probe_and_formal_stages_have_distinct_names_and_labels(self):
        self.assertEqual(len(set(runner.CONTAINER_NAMES.values())), 5)
        self.assertTrue(all(name.startswith("task130-f592bd63-") for name in runner.CONTAINER_NAMES.values()))
        self.assertEqual(runner.TASK130_LABEL_KEY, "org.rlsd.task130")

    def test_disk_growth_guard_stops_at_task_budget(self):
        baseline = 50 * 1024**3
        self.assertEqual(
            runner.disk_stop_reason(baseline, baseline - runner.GROWTH_STOP_BYTES, 1, 600),
            "growth-stop-threshold",
        )

    def test_disk_floor_guard_stops_at_40_gib(self):
        self.assertEqual(
            runner.disk_stop_reason(42 * 1024**3, 40 * 1024**3, 1, 600),
            "minimum-free-space-threshold",
        )

    def test_phase_timeout_guard_stops_at_deadline(self):
        self.assertEqual(
            runner.disk_stop_reason(50 * 1024**3, 49 * 1024**3, 600, 600),
            "phase-timeout",
        )

    def test_safe_disk_state_does_not_stop(self):
        self.assertIsNone(runner.disk_stop_reason(50 * 1024**3, 48 * 1024**3, 30, 600))

    def test_assembly_probe_does_not_execute_snapshot_solution_or_verifier(self):
        content = (RUNTIME / "task130_assembly_probe.py").read_text(encoding="utf-8")
        self.assertIn('"task_snapshot_executed": False', content)
        self.assertIn('"reference_solution_executed": False', content)
        self.assertIn('"verifier_executed": False', content)
        self.assertNotIn("subprocess.run([\"bash\", str(solution)", content)
        self.assertNotIn("run_pristine.sh\"]", content)

    def test_runtime_probe_is_only_gated_before_run_started(self):
        source = (RUNTIME / "task130_runner.py").read_text(encoding="utf-8")
        probe_region = source[source.index("def probe("):source.index("def validate_probe_receipt(")]
        self.assertNotIn('"RUN_STARTED.json"', probe_region)
        self.assertIn('"run_started_created": False', probe_region)
        launch_region = source[source.index("def launch("):source.index("def main(")]
        self.assertLess(launch_region.index("validate_probe_receipt"), launch_region.index('"RUN_STARTED.json"'))

    def test_preflight_and_probe_never_create_the_formal_run_root(self):
        source = (RUNTIME / "task130_runner.py").read_text(encoding="utf-8")
        probe_region = source[source.index("def probe("):source.index("def validate_probe_receipt(")]
        self.assertNotIn("RUN_ROOT.mkdir", probe_region)

    def test_failed_preflight_attempts_are_preserved_with_distinct_ids(self):
        commit = "a" * 40
        bundle = "b" * 64
        first = runner.preflight_attempt_id(commit, bundle, 1001)
        second = runner.preflight_attempt_id(commit, bundle, 1002)
        self.assertNotEqual(first, second)
        self.assertTrue(first.startswith("a" * 12 + "-" + "b" * 12 + "-"))
        with self.assertRaises(runner.GateError):
            runner.preflight_attempt_id("bad", bundle, 1003)

    def test_only_known_console_scripts_are_excluded_from_package_overlay(self):
        self.assertEqual(
            runner.NON_RUNTIME_CONSOLE_SCRIPTS,
            {
                "pytest": {"../../../bin/py.test", "../../../bin/pytest"},
                "pygments": {"../../../bin/pygmentize"},
            },
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
