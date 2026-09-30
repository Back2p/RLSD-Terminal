from __future__ import annotations

import hashlib
import inspect
import json
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01"
RUNTIME = EVIDENCE / "runtime"
SCRIPTS = ROOT / "scripts/formal_v23"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(SCRIPTS))

import build_task04_lr_low_recovery167_config as config_builder  # noqa: E402
import task04_lr_low_optimizer_contract as low_contract  # noqa: E402
import task04_optimizer_contract as base_contract  # noqa: E402
import task04_lr_low_recovery167_preflight as preflight  # noqa: E402
import task04_lr_low_recovery167_contract as auth_contract  # noqa: E402


class Recovery167ProjectionTests(unittest.TestCase):
    def test_low_wrapper_has_exact_two_positional_parameter_signature(self):
        signature = inspect.signature(low_contract.projected_free_bytes)
        positional = [
            item for item in signature.parameters.values()
            if item.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ]
        self.assertEqual([item.name for item in positional], ["free_disk_bytes", "completed"])
        self.assertEqual(low_contract.MILESTONE_STEPS, (10,))
        self.assertEqual(low_contract.FUTURE_ARM_PAIRS, 1)

    def test_real_two_argument_call_matches_base_three_argument_contract(self):
        free = 1_544_191_410_176
        low_value = low_contract.projected_free_bytes(free, ())
        base_value = base_contract.projected_free_bytes(free, (), low_contract.FUTURE_ARM_PAIRS)
        self.assertEqual(low_value, base_value)
        self.assertEqual(low_value, 1_134_566_410_176)

    def test_shared_resource_path_executes_projection_and_full_guard_at_boundary(self):
        free = base_contract.DISK_GUARD_BYTES + base_contract.projected_remaining_bytes((), 1)
        projection = preflight.project_resource_guard(free)
        self.assertEqual(projection["disk_free_bytes"], free)
        self.assertEqual(projection["disk_reservation_bytes"], 409_625_000_000)
        self.assertEqual(projection["projected_free_bytes"], base_contract.DISK_GUARD_BYTES)
        self.assertEqual(projection["disk_guard_bytes"], base_contract.DISK_GUARD_BYTES)
        self.assertEqual(projection["future_arm_pairs"], 1)

    def test_shared_resource_path_rejects_one_byte_below_guard(self):
        free = base_contract.DISK_GUARD_BYTES + base_contract.projected_remaining_bytes((), 1) - 1
        with self.assertRaisesRegex(RuntimeError, "below guard"):
            preflight.project_resource_guard(free)

    def test_recovery_launcher_delegates_projection_to_shared_helper(self):
        launcher = EVIDENCE / "runner/launch_task04_lr_low_recovery167.sh"
        result = subprocess.run(["bash", "-n", str(launcher)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        source = launcher.read_text(encoding="utf-8")
        self.assertIn("task04_lr_low_recovery167_preflight.py", source)
        self.assertIn("TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V4.json", source)
        self.assertNotIn("projected_free_bytes(free, (), FUTURE_ARM_PAIRS)", source)
        self.assertNotIn("projected_free_bytes(free, (), 1)", source)

    def test_gate_c_gate_d_and_future_launcher_share_same_helper(self):
        gate_c = (SCRIPTS / "verify_task04_lr_low_recovery167_prelaunch.py").read_text(encoding="utf-8")
        gate_d = (SCRIPTS / "run_task04_lr_low_recovery167_gate_d.py").read_text(encoding="utf-8")
        launcher = (EVIDENCE / "runner/launch_task04_lr_low_recovery167.sh").read_text(encoding="utf-8")
        for source in (gate_c, gate_d):
            self.assertIn("task04_lr_low_recovery167_preflight", source)
            self.assertIn("run_preflight(", source)
        self.assertIn("--purpose launcher", launcher)

    def test_preflight_import_is_model_runtime_free(self):
        command = (
            f"import sys; sys.path.insert(0, {str(RUNTIME)!r}); "
            "import task04_lr_low_recovery167_preflight; "
            "assert not any(x == 'torch' or x == 'ray' or x.startswith('vllm') for x in sys.modules)"
        )
        result = subprocess.run([sys.executable, "-B", "-c", command], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


class Recovery167ConfigAndAuthorizationTests(unittest.TestCase):
    def test_config_contains_only_operational_path_or_label_differences(self):
        base_path = EVIDENCE / "configs/lr_low_resolved.json"
        base = json.loads(base_path.read_text(encoding="utf-8"))
        recovery, report = config_builder.build_recovery_config(base)
        self.assertEqual(
            tuple(sorted(config_builder.json_pointer_diff(base, recovery))),
            tuple(sorted(config_builder.ALLOWED_JSON_POINTERS)),
        )
        self.assertEqual(recovery["trainer"]["policy"]["optimizer_config"]["lr"], 5e-7)
        self.assertEqual(recovery["trainer"]["seed"], 17)
        self.assertEqual(recovery["trainer"]["turn_credit"]["checkpoint_steps"], [10])
        self.assertEqual(recovery["generator"]["max_turns"], 8)
        self.assertEqual(recovery["generator"]["n_samples_per_prompt"], 4)
        self.assertEqual(report["exact_allowlist_match"], True)

    def test_v4_contract_accepts_only_future_low_only_scope_and_rejects_v1_v2_v3(self):
        bindings = {key: hashlib.sha256(key.encode()).hexdigest() for key in auth_contract.REQUIRED_BINDING_KEYS}
        auth = {
            "status": auth_contract.AUTH_STATUS,
            "execution_order": list(auth_contract.EXPECTED_EXECUTION_ORDER),
            "arms": list(auth_contract.EXPECTED_ARMS),
            "scope": dict(auth_contract.EXPECTED_SCOPE),
            "one_shot": dict(auth_contract.REQUIRED_ONE_SHOT),
            "binding_hashes": bindings,
            "output_roots": dict(auth_contract.EXPECTED_OUTPUT_ROOTS),
        }
        encoded = (json.dumps(auth, sort_keys=True, separators=(",", ":")) + "\n").encode()
        auth_contract.validate_v4_authorization(
            auth, expected_sha256=hashlib.sha256(encoded).hexdigest(),
            actual_bindings=bindings, actual_output_roots=dict(auth_contract.EXPECTED_OUTPUT_ROOTS),
        )
        for retired in (
            "TASK04_MODEL_CALL_AUTHORIZED",
            "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2",
            "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V3",
        ):
            rejected = dict(auth)
            rejected["status"] = retired
            with self.assertRaises(ValueError):
                auth_contract.validate_v4_authorization(
                    rejected, expected_sha256=hashlib.sha256(encoded).hexdigest(),
                    actual_bindings=bindings, actual_output_roots=dict(auth_contract.EXPECTED_OUTPUT_ROOTS),
                )

    def test_gate_d_does_not_reference_or_create_a_model_call_authorization(self):
        source = (SCRIPTS / "run_task04_lr_low_recovery167_gate_d.py").read_text(encoding="utf-8")
        self.assertIn("V4_AUTH.exists()", source)
        self.assertIn("run_preflight(", source)
        self.assertNotIn("write_bytes", source)
        self.assertNotIn("TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V4.json\".write", source)


if __name__ == "__main__":
    unittest.main()
