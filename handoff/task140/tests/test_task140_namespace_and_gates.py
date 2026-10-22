from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[3]
TASK137_RUNTIME = REPO_ROOT / "handoff/task137/runtime"
TASK140_RUNTIME = REPO_ROOT / "handoff/task140/runtime"
for path in (TASK137_RUNTIME, TASK140_RUNTIME):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import task137_runner as runner
import task139_readonly_replay
import task140_readonly_replay


class Task140NamespaceTests(unittest.TestCase):
    def test_fixed_server_regression_path_includes_task139_and_task140_modules(self):
        self.assertIn(runner.TASK139_RUNTIME, runner.FIXED_REGRESSION_RUNTIME_PATHS)
        self.assertIn(runner.TASK140_RUNTIME, runner.FIXED_REGRESSION_RUNTIME_PATHS)

    def test_entrypoint_exposes_shared_preflight_e2e_and_launch_contract(self):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": tempfile.gettempdir()}
        script = TASK140_RUNTIME / "task140_runner.py"
        result = subprocess.run(
            [sys.executable, str(script), "--help"],
            env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            check=False, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("preflight", result.stdout)
        self.assertIn("e2e", result.stdout)
        self.assertIn("launch", result.stdout)
        self.assertIn("replay", result.stdout)
        replay_help = subprocess.run(
            [sys.executable, str(script), "replay", "--help"],
            env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            check=False, timeout=30,
        )
        self.assertEqual(replay_help.returncode, 0, replay_help.stderr)
        self.assertIn("--commit", replay_help.stdout)

    def test_entrypoint_refuses_a_conflicting_task_namespace(self):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
               "HOME": tempfile.gettempdir(),
               "RLSD_TASK_QUALIFICATION_NAMESPACE": "TASK139"}
        result = subprocess.run(
            [sys.executable, str(TASK140_RUNTIME / "task140_runner.py"), "--help"],
            env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            check=False, timeout=30,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("conflicting qualification namespace", result.stderr)

    def test_state_claim_and_result_paths_are_task140_specific(self):
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(runner, "RUN_NAMESPACE", "TASK140"), \
                patch.object(runner, "STATE_ROOT", Path(temp)):
            state = runner.task_state_dir(135)
            self.assertEqual(state, Path(temp) / "tasks/index135-77c55706")
            self.assertEqual(runner.claim_path(135).name,
                             "TASK140_QUALIFICATION_CLAIM.json")
            self.assertEqual(runner.task_run_dir(135), state / "run")
            self.assertFalse(state.exists())

    def test_existing_task138_image_verification_is_namespaced_and_read_only(self):
        config = {
            "task_id": "task_000000_77c55706",
            "source": {"tree_sha256": "4db9fb21c31d850314d14ecc26ecc7e690cca17ae3707998d08b4f245179fb7a"},
        }
        build = {
            "schema": "TASK140_REUSED_TASK138_IMAGE_V1",
            "status": "REUSED_EXISTING_IMAGE_NO_BUILD_NO_PULL",
            "image_id": "sha256:a16268c822dc52d33d3a2cab71b7b703f8276264c7bdeec5eebfa27695fc9645",
            "source_preflight_sha256": "c89d0ca5937b45687a1ad9b776413701d216f1b6caf3bf73d5a38d14277db350",
            "source_tree_sha256": config["source"]["tree_sha256"],
            "no_build": True,
            "no_pull": True,
            "recipe": {"derived_recipe_sha256": "d07718a34e883d047a47a1cc4279f178f63a5d8a5b9ca316c407924dbff7eebd"},
        }
        inspected = "|".join((
            build["image_id"], "linux", "amd64", "46331912", config["task_id"],
            build["recipe"]["derived_recipe_sha256"], config["source"]["tree_sha256"],
            "42ec5c85ef8c46b133f03d5939e4a5e38dc5c595",
        ))
        with patch.object(runner, "RUN_NAMESPACE", "TASK140"):
            with patch.object(runner.core, "docker_output", return_value=inspected) as call:
                result = runner.verify_task139_reused_image(config, build)
        self.assertEqual(result["image_id"], build["image_id"])
        self.assertTrue(result["reuse_only"])
        argv = call.call_args.args[0]
        self.assertEqual(argv[:3], ["docker", "image", "inspect"])
        self.assertNotIn("build", argv)
        self.assertNotIn("pull", argv)

    def test_docker_warning_band_blocks_task140_probe_and_formal_work(self):
        with patch.object(runner, "RUN_NAMESPACE", "TASK140"):
            with self.assertRaises(runner.GateError):
                runner.require_task140_docker_headroom({
                    "docker_root_free_bytes": 43 * 1024**3,
                    "docker_44_gib_warning": True,
                }, "preflight probes")
            with self.assertRaises(runner.GateError):
                runner.require_task140_docker_headroom({
                    "docker_root_free_bytes": 47 * 1024**3,
                }, "formal claim creation")
            runner.require_task140_docker_headroom({
                "docker_root_free_bytes": 47 * 1024**3,
                "docker_44_gib_warning": False,
            }, "preflight probes")


class Task140ReplayAndClaimGateTests(unittest.TestCase):
    def test_task138_replay_is_wrapped_as_task140_without_claim_or_mutation(self):
        sealed = {
            "schema": "TASK139_TASK138_READONLY_REPLAY_V1",
            "status": "TASK139_HISTORICAL_PRISTINE_REPLAY_PASS",
            "task138_modified": False,
            "task138_reward_written": False,
            "task138_summary_present": False,
            "task138_original_status": "FAILED / ONE_SHOT_CONSUMED",
        }
        with patch.object(task139_readonly_replay, "replay", return_value=sealed):
            result = task140_readonly_replay.replay_task138()
        self.assertEqual(result["schema"], "TASK140_TASK138_READONLY_REPLAY_V1")
        self.assertEqual(result["status"], "TASK140_HISTORICAL_PRISTINE_REPLAY_PASS")
        self.assertFalse(result["task140_formal_claim_created"])
        self.assertEqual(result["task138_original_status"], "FAILED / ONE_SHOT_CONSUMED")

    def test_task138_replay_wrapper_rejects_a_nonpassing_or_mutating_result(self):
        invalid = {
            "status": "REPLAY_BLOCKED",
            "task138_modified": False,
            "task138_reward_written": False,
            "task138_summary_present": False,
            "task138_original_status": "FAILED / ONE_SHOT_CONSUMED",
        }
        with patch.object(task139_readonly_replay, "replay", return_value=invalid):
            with self.assertRaises(task140_readonly_replay.ReplayBlocked):
                task140_readonly_replay.replay_task138()
        invalid["status"] = "TASK139_HISTORICAL_PRISTINE_REPLAY_PASS"
        invalid["task138_modified"] = True
        with patch.object(task139_readonly_replay, "replay", return_value=invalid):
            with self.assertRaises(task140_readonly_replay.ReplayBlocked):
                task140_readonly_replay.replay_task138()

    def test_replay_output_is_exclusive_and_confined_to_task140_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "task140"
            destination = root / "preflight/replay.json"
            destination.parent.mkdir(parents=True)
            data = json.dumps({"status": "synthetic"}).encode()
            with patch.object(task140_readonly_replay, "TASK140_STATE_ROOT", root):
                task140_readonly_replay._write_task140_only(destination, data)
                self.assertEqual(destination.read_bytes(), data)
                with self.assertRaises(FileExistsError):
                    task140_readonly_replay._write_task140_only(destination, b"overwrite")
                with self.assertRaises(task140_readonly_replay.ReplayBlocked):
                    task140_readonly_replay._write_task140_only(Path(temp) / "outside.json", data)

    def test_launch_replay_receipt_must_bind_the_frozen_v2_policy_and_all_32_hashes(self):
        policy_sha = "a9a83ecbbd2c77a8ea8726be22dfc90519bf70d13c9d887ae8ca7e760246d54f"
        evidence_sha = "c8c586fc58e2b778a3800e86836277c5d1173ecd8f1277a7f7c01a28974460d4"
        hashes = dict(task139_readonly_replay.EXPECTED_SHA256)
        self.assertEqual(len(hashes), 32)
        self.assertEqual(hashes["preflight/runtime_bundle/TASK137_INDEX135_SEMANTIC_POLICY_V2.json"],
                         policy_sha)
        self.assertEqual(hashes["preflight/runtime_bundle/TASK137_STATIC_COVERAGE_EVIDENCE_V2.json"],
                         evidence_sha)
        evidence_integrity = {
            "status": "PASS", "file_sha256": hashes,
            "event_count": 3, "event_chain_sha256": "e" * 64,
        }
        result = {
            "schema": "TASK140_TASK138_READONLY_REPLAY_V1",
            "status": "TASK140_HISTORICAL_PRISTINE_REPLAY_PASS",
            "task138_original_status": "FAILED / ONE_SHOT_CONSUMED",
            "task138_modified": False,
            "task138_reward_written": False,
            "task138_summary_present": False,
            "task140_formal_claim_created": False,
            "evidence_integrity": evidence_integrity,
            "production_classifier": {
                "function": "task137_contract.classify_result",
                "status": "VALID_NEGATIVE", "reward_interpretation": "0",
                "case_identity_count": 5,
            },
            "initial_state": {"status": "INITIAL_STATE_PASS", "tests": 5, "passed": 5},
        }
        preflight = {"config": {"semantic_audit": {
            "policy_sha256": policy_sha,
            "policy_evidence_sha256": evidence_sha,
        }}, "code_commit": "a" * 40,
                    "host_runtime_identity": {"identity_sha256": "b" * 64}}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            receipt = root / "preflight/index135/replay.json"
            receipt.parent.mkdir(parents=True)
            receipt.write_text(json.dumps(result), encoding="utf-8")
            fresh = {
                "status": "TASK139_HISTORICAL_PRISTINE_REPLAY_PASS",
                "task138_original_status": "FAILED / ONE_SHOT_CONSUMED",
                "task138_modified": False,
                "task138_reward_written": False,
                "task138_summary_present": False,
                "production_classifier": result["production_classifier"],
                "initial_state": result["initial_state"],
                "evidence_integrity": evidence_integrity,
            }
            result["code_commit"] = preflight["code_commit"]
            result["runtime_identity_sha256"] = preflight["host_runtime_identity"]["identity_sha256"]
            receipt.write_text(json.dumps(result), encoding="utf-8")
            with patch.object(runner, "RUN_NAMESPACE", "TASK140"), \
                    patch.object(runner, "STATE_ROOT", root):
                with patch.object(task139_readonly_replay, "replay", return_value=fresh):
                    accepted = runner.validate_task140_historical_replay(receipt, preflight)
                self.assertEqual(accepted["evidence_file_count"], 32)
                self.assertEqual(accepted["task138_status"], "FAILED / ONE_SHOT_CONSUMED")

                result["evidence_integrity"]["file_sha256"][
                    "preflight/runtime_bundle/TASK137_INDEX135_SEMANTIC_POLICY_V2.json"] = "0" * 64
                receipt.write_text(json.dumps(result), encoding="utf-8")
                with patch.object(task139_readonly_replay, "replay", return_value=fresh):
                    with self.assertRaises(runner.GateError):
                        runner.validate_task140_historical_replay(receipt, preflight)

    def test_failed_preflight_or_e2e_validation_creates_no_formal_claim(self):
        commit = "a" * 40
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(runner, "RUN_NAMESPACE", "TASK140"), \
                    patch.object(runner, "STATE_ROOT", root):
                with self.assertRaises(runner.GateError):
                    runner.run_formal(135, commit, root / "missing-preflight.json",
                                      root / "missing-e2e.json")
                self.assertFalse(runner.task_state_dir(135).exists())

                valid_preflight = {
                    "ordered_index": 135,
                    "config": {},
                }
                with patch.object(runner, "validate_preflight", return_value=valid_preflight), \
                        patch.object(runner, "validate_e2e", side_effect=runner.GateError("missing E2E")):
                    with self.assertRaises(runner.GateError):
                        runner.run_formal(135, commit, root / "preflight.json", root / "e2e.json")
                self.assertFalse(runner.task_state_dir(135).exists())
                self.assertFalse(runner.claim_path(135).exists())


if __name__ == "__main__":
    unittest.main()
