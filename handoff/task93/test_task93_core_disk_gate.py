from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("task93_probe_subject", HERE / "task93_eval.py")
assert SPEC and SPEC.loader
task93 = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = task93
SPEC.loader.exec_module(task93)


class RealN20CoreDiskGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (helper, harness, core, runtime, manifest, entries, split,
         rows, heldout) = task93.load_frozen_runtime()
        cls.helper, cls.core = helper, core
        cls.resource = harness._resource_snapshot()
        task93.verify_resource_snapshot(cls.resource)
        cls.result = task93.exercise_real_core_predicate(
            helper, core, harness, manifest, entries, rows, heldout,
            int(cls.resource["disk_free_bytes"]),
        )

    def test_actual_run_base_globals_are_the_imported_core(self):
        self.assertIs(self.core.run_base.__globals__, self.core.__dict__)
        self.assertEqual(self.result["core_sha256"], task93.N20_CORE_SHA256)

    def test_task92_persisted_preflight_reproduces_actual_failure(self):
        self.assertTrue(self.result["task92_historical_preflight_missing_free_bytes"])
        self.assertIn("below the frozen 1.1 TB guard", self.result["task92_actual_core_rejection"])
        self.assertGreater(self.result["actual_free_bytes"], task93.DISK_FLOOR_BYTES)

    def test_successful_task90_preflight_passes_same_real_core_predicate(self):
        positive = self.result["task90_actual_core_positive_control"]
        self.assertTrue(positive["reached_first_safe_boundary"])
        self.assertEqual(positive["disk_guard_bytes"], task93.DISK_FLOOR_BYTES)
        self.assertEqual(positive["line"], positive["safe_boundary_line"])

    def test_task93_durable_schema_passes_same_real_core_predicate(self):
        positive = self.result["task93_actual_core_positive_control"]
        self.assertTrue(positive["reached_first_safe_boundary"])
        self.assertEqual(positive["persisted_free_bytes"], self.result["actual_free_bytes"])

    def test_low_disk_negative_control_is_rejected_by_real_predicate(self):
        negative = self.result["low_disk_negative_control"]
        self.assertTrue(negative["rejected"])
        self.assertEqual(negative["synthetic_free_bytes"], task93.DISK_FLOOR_BYTES - 1)
        self.assertIn("below the frozen 1.1 TB guard", negative["error"])

    def test_static_identity_mismatch_is_rejected_before_safe_boundary(self):
        negative = self.result["identity_negative_control"]
        self.assertTrue(negative["rejected"])
        self.assertIn("does not match current frozen", negative["error"])

    def test_probe_has_no_model_or_evaluation_side_effects(self):
        self.assertFalse(self.result["cuda_initialized"])
        self.assertEqual(self.result["model_calls"], 0)
        self.assertEqual(self.result["generation_requests"], 0)
        self.assertEqual(self.result["optimizer_updates"], 0)
        self.assertEqual(self.result["eval_trajectories"], 0)
        self.assertFalse(self.result["claim_created"])
        self.assertFalse(self.result["task92_run_root_exists"])
        self.assertFalse(self.result["task93_run_root_exists"])
        self.assertFalse(self.result["task93_claim_exists"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
