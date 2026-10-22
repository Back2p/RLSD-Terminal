from __future__ import annotations

import sys
from pathlib import Path
import tempfile
import unittest


RUNTIME = Path(__file__).resolve().parents[1] / "runtime"
sys.path.insert(0, str(RUNTIME))

import task126_runner as runner
import task126_verifier_contract as verifier_contract


class RunnerGuardTests(unittest.TestCase):
    def test_root_floor_blocks_at_40_gib(self):
        self.assertEqual(
            runner.disk_stop_reason(42 * 1024**3, 40 * 1024**3, 1),
            "minimum-free-space-threshold",
        )

    def test_growth_guard_blocks_at_2_25_gib(self):
        baseline = 50 * 1024**3
        current = baseline - runner.GROWTH_STOP_BYTES
        self.assertEqual(
            runner.disk_stop_reason(baseline, current, 1),
            "growth-stop-threshold",
        )

    def test_phase_timeout_blocks(self):
        self.assertEqual(
            runner.disk_stop_reason(50 * 1024**3, 49 * 1024**3, 600),
            "phase-timeout",
        )

    def test_safe_disk_margin_does_not_stop(self):
        self.assertIsNone(
            runner.disk_stop_reason(50 * 1024**3, 48 * 1024**3, 30)
        )

    def test_only_known_task126_phases_have_names(self):
        self.assertEqual(
            set(runner.CONTAINER_NAMES),
            {"pristine", "reference", "reset-01", "reset-02"},
        )
        self.assertTrue(all(name.startswith("task126-f592bd63-") for name in runner.CONTAINER_NAMES.values()))

    def test_runtime_bundle_manifest_matches_exact_files(self):
        observed = runner.verify_bundle(RUNTIME)
        self.assertEqual(set(observed), runner.BUNDLE_REQUIRED)

    def test_reference_control_invokes_private_script_through_bash(self):
        script = (RUNTIME / "run_reference.sh").read_text(encoding="utf-8")
        self.assertEqual(script.count("bash /task126/solve.sh >"), 1)
        self.assertIn("[ \"$solution_mode\" != '600' ]", script)
        self.assertNotIn("chmod", script)

    def test_all_container_scripts_use_the_assembled_snapshot_filename(self):
        for name in ("run_pristine.sh", "run_reference.sh", "run_reset.sh"):
            script = (RUNTIME / name).read_text(encoding="utf-8")
            with self.subTest(script=name):
                self.assertIn("python3 /task126/task126_snapshot_initial_state.py", script)
                self.assertNotIn("python3 /task126/snapshot_initial_state.py", script)

    def test_pristine_stage_validator_accepts_warning_summary_and_reward_zero(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            evidence = root / "evidence"
            logs = root / "logs"
            verifier_logs = logs / "verifier"
            evidence.mkdir()
            verifier_logs.mkdir(parents=True)
            (evidence / "initial_state.stdout.txt").write_text(
                "================ 3 passed in 0.01s ================\n"
            )
            (evidence / "initial_state.returncode.txt").write_text("0\n")
            (evidence / "verifier.stdout.txt").write_text(
                "================ 4 failed, 2 warnings in 0.09s ================\n"
            )
            (evidence / "verifier.stderr.txt").write_text("warnings captured\n")
            (evidence / "verifier_script.returncode.txt").write_text("0\n")
            (evidence / "initial_snapshot.json").write_text("{}\n")
            (verifier_logs / "reward.txt").write_text("0\n")
            result = runner.validate_container_stage(
                "pristine",
                {"returncode": 0, "stop_reason": None,
                 "evidence_dir": str(evidence), "logs_dir": str(logs)},
                verifier_contract,
            )
            self.assertEqual(result["status"], "PRISTINE_EXPECTED_NEGATIVE_PASS")
            self.assertEqual(result["reward"], "0")

    def test_reference_stage_validator_requires_four_passes_and_reward_one(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            evidence = root / "evidence"
            logs = root / "logs"
            verifier_logs = logs / "verifier"
            evidence.mkdir()
            verifier_logs.mkdir(parents=True)
            files = {
                "initial_state.stdout.txt": "================ 3 passed in 0.01s ================\n",
                "initial_state.returncode.txt": "0\n",
                "initial_snapshot.json": "{}\n",
                "action.returncode.txt": "0\n",
                "action.stdout.txt": "private action output\n",
                "action.stderr.txt": "",
                "action.sha256.txt": f"{runner.SOLUTION_SHA256}\n",
                "action.mode.txt": "600\n",
                "verifier.stdout.txt": "================ 4 passed, 2 warnings in 0.09s ================\n",
                "verifier.stderr.txt": "warnings captured\n",
                "verifier_script.returncode.txt": "0\n",
            }
            for name, value in files.items():
                (evidence / name).write_text(value)
            (verifier_logs / "reward.txt").write_text("1\n")
            result = runner.validate_container_stage(
                "reference",
                {"returncode": 0, "stop_reason": None,
                 "evidence_dir": str(evidence), "logs_dir": str(logs)},
                verifier_contract,
            )
            self.assertEqual(result["status"], "REFERENCE_EXPECTED_POSITIVE_PASS")
            self.assertEqual(result["action_returncode"], 0)
            self.assertEqual(result["reward"], "1")

    def test_container_contract_has_no_build_pull_gpu_or_privileged_flags(self):
        args = runner.container_argv(
            "pristine",
            Path("/tmp/runtime"),
            Path("/tmp/source/tests"),
            Path("/tmp/evidence"),
            Path("/tmp/logs"),
        )
        self.assertIn("--pull=never", args)
        self.assertIn("--rm", args)
        self.assertIn("--network", args)
        self.assertNotIn("--gpus", args)
        self.assertNotIn("--privileged", args)
        self.assertNotIn("/var/run/docker.sock", " ".join(args))
        self.assertEqual(args[-2:], [runner.IMAGE_ID, "/task126/run_pristine.sh"])

    def test_reset_is_network_isolated_and_uses_its_own_name(self):
        args = runner.container_argv(
            "reset-01",
            Path("/tmp/runtime"),
            Path("/tmp/source/tests"),
            Path("/tmp/evidence"),
            Path("/tmp/logs"),
        )
        self.assertEqual(args[args.index("--network") + 1], "none")
        self.assertEqual(args[args.index("--name") + 1], "task126-f592bd63-reset-01")


if __name__ == "__main__":
    unittest.main(verbosity=2)
