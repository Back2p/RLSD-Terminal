from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01"
sys.path.insert(0, str(ROOT / "scripts/formal_v23"))
sys.path.insert(0, str(EVIDENCE / "runtime"))

import build_task04_lr_low_recovery166_config as recovery_builder  # noqa: E402
import build_task04_recovery166_bundle_inventory as inventory_builder  # noqa: E402
from task04_lr_low_recovery166_contract import (  # noqa: E402
    AUTH_STATUS,
    EXPECTED_ARMS,
    EXPECTED_OUTPUT_ROOTS,
    EXPECTED_SCOPE,
    REQUIRED_BINDING_KEYS,
    REQUIRED_ONE_SHOT,
    validate_v3_authorization,
)


class Recovery166ConfigTests(unittest.TestCase):
    def setUp(self):
        self.base = json.loads(
            (EVIDENCE / "configs/lr_low_resolved.json").read_text(encoding="utf-8")
        )

    def test_recovery_config_changes_only_exact_operational_allowlist(self):
        recovery, report = recovery_builder.build_recovery_config(self.base)
        self.assertEqual(
            tuple(sorted(recovery_builder.json_pointer_diff(self.base, recovery))),
            tuple(sorted(recovery_builder.ALLOWED_JSON_POINTERS)),
        )
        self.assertTrue(report["exact_allowlist_match"])
        self.assertEqual(recovery["trainer"]["policy"]["optimizer_config"]["lr"], 5e-7)
        self.assertEqual(recovery["trainer"]["seed"], 17)
        self.assertEqual(recovery["trainer"]["turn_credit"]["checkpoint_steps"], [10])
        self.assertEqual(recovery["data"]["train_data"], self.base["data"]["train_data"])
        self.assertEqual(recovery["generator"]["max_turns"], 8)
        self.assertEqual(recovery["generator"]["n_samples_per_prompt"], 4)
        self.assertNotIn("/runs/lr_low/", json.dumps(recovery))
        self.assertIn("/runs/lr_low_recovery166/", json.dumps(recovery))

    def test_config_diff_detects_scientific_field_changes(self):
        recovery, _ = recovery_builder.build_recovery_config(self.base)
        altered = copy.deepcopy(recovery)
        altered["trainer"]["policy"]["optimizer_config"]["lr"] = 2e-6
        diff = set(recovery_builder.json_pointer_diff(recovery, altered))
        self.assertEqual(diff, {"/trainer/policy/optimizer_config/lr"})
        self.assertNotIn("/trainer/policy/optimizer_config/lr", recovery_builder.ALLOWED_JSON_POINTERS)


class Recovery166BundleInventoryTests(unittest.TestCase):
    def test_inventory_is_git_bound_and_excludes_its_own_hash(self):
        with tempfile.TemporaryDirectory(prefix="task04-recovery166-inventory-test-") as temp:
            repo = Path(temp)
            fixture_files = {
                "codex/CURRENT_TASK.md": b"current task fixture\n",
                "docs/166_TASK04_LR_LOW_FINAL_ONLY_CONTRACT_RECOVERY.md": b"protocol fixture\n",
                "tests/test_task04_grpo_lr_model_free.py": b"baseline test fixture\n",
                "tests/test_task04_lr_low_recovery166.py": b"recovery test fixture\n",
                "scripts/formal_v23/build_task04_recovery166_bundle_inventory.py": b"builder fixture\n",
                "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/configs/lr_low_recovery166_resolved.json": b"config fixture\n",
                inventory_builder.INVENTORY_RELATIVE: b"self-reference placeholder\n",
            }
            for relative, data in fixture_files.items():
                path = repo / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
            subprocess.run(
                ["git", "-c", "user.name=Task04 Test", "-c", "user.email=task04-test@example.invalid", "commit", "-qm", "fixture"],
                cwd=repo,
                check=True,
            )
            source_commit = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=repo,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            record = inventory_builder.build_inventory(
                repo, source_commit, "/tmp/formal-v23-task04-recovery166-test-bundle"
            )
        paths = {item["path"] for item in record["files"]}
        self.assertEqual(record["status"], "TASK04_RECOVERY166_EXECUTION_BUNDLE_HASH_VERIFIED")
        self.assertEqual(record["source_git_commit"], source_commit)
        self.assertEqual(record["verified_file_count"], len(paths))
        self.assertIn("scripts/formal_v23/build_task04_recovery166_bundle_inventory.py", paths)
        self.assertIn(
            "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/configs/lr_low_recovery166_resolved.json",
            paths,
        )
        self.assertNotIn(inventory_builder.INVENTORY_RELATIVE, paths)
        for item in record["files"]:
            self.assertEqual(len(item["sha256"]), 64)
            self.assertEqual(len(item["git_blob_sha"]), 40)


class Recovery166AuthorizationTests(unittest.TestCase):
    def make_bindings(self):
        return {key: hashlib.sha256(key.encode()).hexdigest() for key in REQUIRED_BINDING_KEYS}

    def make_auth(self):
        return {
            "status": AUTH_STATUS,
            "execution_order": ["LR-LOW"],
            "arms": copy.deepcopy(EXPECTED_ARMS),
            "scope": copy.deepcopy(EXPECTED_SCOPE),
            "one_shot": copy.deepcopy(REQUIRED_ONE_SHOT),
            "binding_hashes": self.make_bindings(),
            "output_roots": copy.deepcopy(EXPECTED_OUTPUT_ROOTS),
        }

    def assert_valid(self, auth, actual_bindings=None):
        actual = copy.deepcopy(actual_bindings or self.make_bindings())
        encoded = (json.dumps(auth, sort_keys=True, separators=(",", ":")) + "\n").encode()
        validate_v3_authorization(
            auth,
            expected_sha256=hashlib.sha256(encoded).hexdigest(),
            actual_bindings=actual,
            actual_output_roots=copy.deepcopy(EXPECTED_OUTPUT_ROOTS),
        )

    def test_exact_v3_low_only_contract_passes(self):
        self.assert_valid(self.make_auth())

    def test_v1_and_v2_statuses_are_rejected(self):
        for status in ("TASK04_MODEL_CALL_AUTHORIZED", "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2"):
            auth = self.make_auth()
            auth["status"] = status
            with self.assertRaises(ValueError):
                self.assert_valid(auth)

    def test_high_or_wrong_output_root_is_rejected(self):
        auth = self.make_auth()
        auth["execution_order"] = ["LR-LOW", "LR-HIGH"]
        with self.assertRaises(ValueError):
            self.assert_valid(auth)
        auth = self.make_auth()
        auth["output_roots"]["run_root"] = EXPECTED_OUTPUT_ROOTS["run_root"].replace(
            "recovery166", "lr_low"
        )
        with self.assertRaises(ValueError):
            self.assert_valid(auth)

    def test_binding_tamper_is_rejected(self):
        auth = self.make_auth()
        auth["binding_hashes"]["recovery_resolved_config_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            self.assert_valid(auth)


class Recovery166LauncherTests(unittest.TestCase):
    def test_launcher_is_syntax_valid_and_v3_only(self):
        launcher = EVIDENCE / "runner/launch_task04_lr_low_recovery166.sh"
        result = subprocess.run(["bash", "-n", str(launcher)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        source = launcher.read_text(encoding="utf-8")
        self.assertIn("TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V3.json", source)
        self.assertIn("TASK04_AUTH_SHA256", source)
        self.assertIn("formal_v23_task04_execution_bundle_recovery166_c06f91a", source)
        self.assertIn("task04_execution_bundle_recovery166_final_sha256.json", source)
        self.assertIn("lr_low_recovery166", source)
        self.assertNotIn("launch_task04_lr_arm.sh LR-HIGH", source)
        self.assertIn("resume_mode\"] != \"none\"", source)
        self.assertIn("task04_lr_low_recovery166_contract", source)

    def test_prelaunch_verifier_reads_v2_record_from_sealed_bundle(self):
        verifier = ROOT / "scripts/formal_v23/verify_task04_lr_low_recovery166_prelaunch.py"
        source = verifier.read_text(encoding="utf-8")
        self.assertIn('evidence / "manifests" / V2_RECORD_NAME', source)
        self.assertNotIn("root / V2_RECORD", source)
        self.assertIn('V2_RECORD_NAME = "task04_lr_low_v2_one_shot_hard_stop_20260930.json"', source)
        self.assertIn('config_diff_path = evidence / "manifests/task04_lr_low_recovery166_config_diff.json"', source)
        self.assertNotIn('config_diff_path = root / "manifests/', source)

    def test_recovery_code_is_model_free_at_import(self):
        code = (
            f"import sys; sys.path[:0] = [{str(ROOT / 'scripts/formal_v23')!r}, {str(EVIDENCE / 'runtime')!r}]; "
            "import build_task04_lr_low_recovery166_config; "
            "import task04_lr_low_recovery166_contract; "
            "assert not any(x == 'torch' or x.startswith(('ray', 'vllm')) for x in sys.modules)"
        )
        result = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
