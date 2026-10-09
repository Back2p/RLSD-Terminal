from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import task43_grpo_gradient_diagnostic as diag


class DiagnosticBindingTests(unittest.TestCase):
    def test_preflight_plan_binds_task43_and_frozen_task36_inputs(self):
        plan = diag.make_preflight_plan()
        self.assertEqual(plan.expected_host, "lh4090-node031")
        self.assertEqual(str(plan.task_root), "/mnt/data/ywj/formal_v23_task43_grpo_contract_20261009T145329Z")
        self.assertEqual(plan.output_root, diag.DIAG_ROOT)
        self.assertEqual(plan.claim_paths, (diag.CLAIM_PATH, diag.TRAIN_CLAIM_PATH))
        self.assertEqual(plan.expected_config_sha256, "4d4e2abffc76f124450dbd742ee2df584d9a4699c7db056d2f17c7062edb7e3a")
        self.assertEqual(plan.expected_file_sha256, ((diag.INPUT_PATH, diag.EXPECTED_INPUT_SHA),))
        self.assertEqual(plan.reservation_bytes, 2 * 1024**3)
        self.assertEqual(plan.disk_guard_bytes, 1_000_000_000_000)
        self.assertEqual(plan.absolute_deadline_epoch, 1791602960)

    def test_launch_durably_attests_preflight_then_claims_immediately_before_spawn(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "task43"
            stage = root / "stageC"
            diag_root = stage / "diagnostic"
            inputs = stage / "inputs"
            inputs.mkdir(parents=True)
            input_path = inputs / "input.json"
            input_path.write_text(json.dumps({"execution_environment": {"pythonpath": "/frozen/runtime"}}))
            ready_path = stage / "READY_TO_RUN.json"
            preclaim_path = stage / "PRECLAIM_ATTESTATION.json"
            claim_path = root / "DIAGNOSTIC_CLAIM.json"
            train_claim = root / "TRAIN_CLAIM.json"
            uuids = [f"GPU-{i}" for i in range(4)]
            frozen = {"manifest_sha256": diag.EXPECTED_INPUT_SHA, "model_tree": {"sha256": "model"}}
            resources = {"selected_gpu_uuids": uuids, "free_bytes": 1_110_000_000_000,
                         "reservation_bytes": 2_000_000_000, "projected_free_bytes": 1_108_000_000_000,
                         "guard_bytes": 1_000_000_000_000}
            ready = {
                "status": "TASK43_STAGE_C_GRPO_KL_DIAG_READY_TO_RUN",
                "script_sha256": diag.sha256_file(Path(diag.__file__).resolve()),
                "preflight_helper_sha256": diag.sha256_file(Path(diag.__file__).resolve().parent / "task43_harness.py"),
                "frozen_inputs": frozen,
                "resource_snapshot": resources,
            }
            ready_path.write_text(json.dumps(ready))
            order: list[str] = []
            actual_write = diag.write_new_fsync

            def durable_write(path, payload):
                actual_write(path, payload)
                order.append(Path(path).name)

            class Completed:
                pid = 56789
                returncode = 0

                def wait(self, timeout=None):
                    return 0

            def fake_popen(command, **kwargs):
                self.assertTrue(preclaim_path.is_file())
                self.assertTrue(claim_path.is_file())
                self.assertFalse(train_claim.exists())
                self.assertEqual(order[-1], "DIAGNOSTIC_CLAIM.json")
                order.append("Popen")
                return Completed()

            preflight = {
                "status": "PASS_MODEL_FREE_PREFLIGHT",
                "config_sha256": "4d4e2abffc76f124450dbd742ee2df584d9a4699c7db056d2f17c7062edb7e3a",
                "free_bytes": 1_110_000_000_000,
                "reservation_bytes": 2_000_000_000,
                "projected_free_bytes": 1_108_000_000_000,
                "disk_guard_bytes": 1_000_000_000_000,
                "gpus": [], "compute_pids": [], "ray_process_scan": {"state": "EMPTY"},
                "model_calls": 0, "generation": 0, "optimizer_updates": 0,
                "critic_calls": 0, "teacher_forwards": 0, "evaluation_trajectories": 0,
            }
            with (
                patch.object(diag, "TASK43_ROOT", root),
                patch.object(diag, "DIAG_ROOT", diag_root),
                patch.object(diag, "READY_PATH", ready_path),
                patch.object(diag, "PRECLAIM_PATH", preclaim_path),
                patch.object(diag, "CLAIM_PATH", claim_path),
                patch.object(diag, "TRAIN_CLAIM_PATH", train_claim),
                patch.object(diag, "INPUT_PATH", input_path),
                patch.object(diag, "PYTHON", sys.executable),
                patch.object(diag, "verify_frozen_inputs", return_value=frozen),
                patch.object(diag, "resource_snapshot", return_value=resources),
                patch.object(diag, "run_live_preflight", return_value=preflight),
                patch.object(diag, "write_new_fsync", side_effect=durable_write),
                patch.object(diag.subprocess, "Popen", side_effect=fake_popen),
            ):
                diag.launch()

            self.assertLess(order.index("PRECLAIM_ATTESTATION.json"), order.index("DIAGNOSTIC_CLAIM.json"))
            self.assertEqual(order.index("Popen"), order.index("DIAGNOSTIC_CLAIM.json") + 1)
            claim = json.loads(claim_path.read_text())
            self.assertEqual(claim["status"], "TASK43_STAGE_C_GRPO_KL_DIAG_CLAIMED")
            self.assertEqual(claim["manifest_sha256"], diag.EXPECTED_INPUT_SHA)
            attestation = json.loads(preclaim_path.read_text())
            self.assertEqual(attestation["counters"]["model_calls"], 0)
            self.assertEqual(attestation["preflight"]["status"], "PASS_MODEL_FREE_PREFLIGHT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
