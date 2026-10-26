from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import audit_task36_heldout_pool as audit  # noqa: E402


class Task36HeldoutPoolTests(unittest.TestCase):
    def test_metadata_audit_has_expected_roles_and_no_recorded_outcomes(self):
        result = audit.audit_pool()
        self.assertEqual(result["candidate_roles"]["blind_primary"]["count"], 16)
        self.assertEqual(result["candidate_roles"]["blind_alternate"]["count"], 8)
        self.assertEqual(result["candidate_roles"]["training_screen"]["count"], 96)
        self.assertTrue(result["checks"]["roles_disjoint_by_id_and_tree"])
        self.assertTrue(result["checks"]["no_recorded_historical_outcome_exposure"])
        self.assertEqual(
            result["historical_pool_context"]["blind_candidate_prior_identity_overlap_count"],
            24,
        )
        self.assertEqual(
            result["candidate_roles"]["blind_primary"]["overlap_with_task86_train_schedule"],
            0,
        )

    def test_summary_never_emits_raw_task_ids(self):
        result = audit.audit_pool()
        serialized = json.dumps(result, sort_keys=True)
        for role, filename in audit.POOL_FILES.items():
            manifest = json.loads((audit.PHASE_A / filename).read_text(encoding="utf-8"))
            for row in manifest["records"]:
                self.assertNotIn(str(row["task_id"]), serialized)

    def test_r4_overlap_is_detected_without_echoing_identity(self):
        primary = json.loads(
            (audit.PHASE_A / audit.POOL_FILES["blind_primary"]).read_text(encoding="utf-8")
        )["records"][0]
        r4 = {
            "entries": [
                {
                    "task_id": primary["task_id"],
                    "source_tree_sha256": primary["task_tree_sha256"],
                    "sif_sha256": primary["sif"]["sha256"],
                }
            ]
        }
        result = audit.audit_pool(r4_manifest=r4, r4_manifest_sha256="fixture")
        self.assertFalse(result["checks"]["blind_roles_disjoint_from_task86_step3_dev40"])
        self.assertEqual(
            result["candidate_roles"]["blind_primary"]["overlap_with_task86_step3_dev40_ids"],
            1,
        )
        self.assertNotIn(str(primary["task_id"]), json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    unittest.main()
