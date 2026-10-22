from __future__ import annotations

import sys
from pathlib import Path
import json
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "handoff/task128/runtime"
sys.path.insert(0, str(RUNTIME))

import task128_runner as runner


def prepare_deps(root: Path) -> Path:
    deps = root / "pytest_deps"
    deps.mkdir()
    (deps / runner.PYTEST_DEPS_FILENAME).write_text(json.dumps({
        "schema": runner.PYTEST_DEPS_MANIFEST,
        "distributions": runner.PINNED_VERIFIER_DISTRIBUTIONS,
    }))
    return deps


class Task128RunnerContracts(unittest.TestCase):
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

    def test_all_three_phase_scripts_use_the_mounted_snapshot_path(self):
        for name in ("run_pristine.sh", "run_reference.sh", "run_reset.sh"):
            content = (RUNTIME / name).read_text(encoding="utf-8")
            with self.subTest(script=name):
                self.assertEqual(content.count("python3 /task128/task128_snapshot_initial_state.py"), 1)
                self.assertNotIn("/task128/snapshot_initial_state.py", content)

    def test_reference_script_runs_private_mode_0600_solution_through_bash(self):
        content = (RUNTIME / "run_reference.sh").read_text(encoding="utf-8")
        self.assertIn("bash /task128/solve.sh", content)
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
            self.assertIn(f"type=bind,src={runtime.resolve()},dst=/task128,readonly", probe_destinations)
            self.assertIn(
                f"type=bind,src={(root / 'pytest_deps').resolve()},dst=/task128-deps,readonly",
                probe_destinations,
            )
            self.assertIn(f"type=bind,src={positive.resolve()},dst=/task128-pristine,readonly", probe_destinations)
            self.assertIn(f"type=bind,src={positive.resolve()},dst=/task128,readonly", reference_destinations)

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
            self.assertIn("PYTHONPATH=/task128-deps", reference)
            self.assertIn("PYTEST_DISABLE_PLUGIN_AUTOLOAD=1", reference)

    def test_adapter_preserves_frozen_test_and_rejects_harness_errors(self):
        adapter = (RUNTIME / "task128_verifier_adapter.py").read_text(encoding="utf-8")
        self.assertIn("EXPECTED_TEST_SHA256", adapter)
        self.assertIn("/tests/test_final_state.py", adapter)
        self.assertIn("parse_pytest_summary", adapter)
        self.assertIn("reward_written\": False", adapter)
        self.assertNotIn("bash /tests/test.sh", adapter)
        self.assertNotIn("curl", adapter)

    def test_network_mode_rejects_unknown_phase(self):
        with self.assertRaises(runner.GateError):
            runner.network_mode_for_phase("unexpected")

    def test_probe_and_formal_stages_have_distinct_names_and_labels(self):
        self.assertEqual(len(set(runner.CONTAINER_NAMES.values())), 5)
        self.assertTrue(all(name.startswith("task128-f592bd63-") for name in runner.CONTAINER_NAMES.values()))
        self.assertEqual(runner.TASK128_LABEL_KEY, "org.rlsd.task128")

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
        content = (RUNTIME / "task128_assembly_probe.py").read_text(encoding="utf-8")
        self.assertIn('"task_snapshot_executed": False', content)
        self.assertIn('"reference_solution_executed": False', content)
        self.assertIn('"verifier_executed": False', content)
        self.assertNotIn("subprocess.run([\"bash\", str(solution)", content)
        self.assertNotIn("run_pristine.sh\"]", content)

    def test_runtime_probe_is_only_gated_before_run_started(self):
        source = (RUNTIME / "task128_runner.py").read_text(encoding="utf-8")
        probe_region = source[source.index("def probe("):source.index("def validate_probe_receipt(")]
        self.assertNotIn('"RUN_STARTED.json"', probe_region)
        self.assertIn('"run_started_created": False', probe_region)
        launch_region = source[source.index("def launch("):source.index("def main(")]
        self.assertLess(launch_region.index("validate_probe_receipt"), launch_region.index('"RUN_STARTED.json"'))

    def test_preflight_and_probe_never_create_the_formal_run_root(self):
        source = (RUNTIME / "task128_runner.py").read_text(encoding="utf-8")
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
