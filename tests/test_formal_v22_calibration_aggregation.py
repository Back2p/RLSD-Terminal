import json
import tempfile
import unittest
from pathlib import Path

from scripts.aggregate_formal_v22_calibration import aggregate


class FormalV22CalibrationAggregationTest(unittest.TestCase):
    def test_candidate_requires_four_rollout_extension(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate = {
                "candidate_selection_rank": 1,
                "task_id": "task_a",
                "official_source_path": "task_a/",
                "official_source_revision": "rev",
                "task_artifact_digest": "task",
                "verifier_artifact_digest": "verifier",
                "reference_solution_sha256": "reference",
            }
            result = {
                "task_id": "task_a",
                "build": "PASS",
                "verifier": "PASS",
                "discovery_successes": 1,
                "discovery_rollouts": 4,
                "confirmation_successes": None,
                "confirmation_rollouts": None,
                "total_successes": 1,
                "total_rollouts": 4,
            }
            (root / "candidate.jsonl").write_text(json.dumps(candidate) + "\n", encoding="utf-8")
            (root / "results.jsonl").write_text(json.dumps(result) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "lacks Stage B"):
                aggregate(
                    root / "candidate.jsonl",
                    root / "results.jsonl",
                    evidence_kind="TEST",
                )

    def test_historical_rows_are_classified_and_preferred_region_is_counted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidates = []
            results = []
            for rank, (task_id, coarse_successes, extension_successes) in enumerate(
                (("task_a", 1, 1), ("task_b", 0, None), ("task_c", 4, None)), 1
            ):
                candidates.append(
                    {
                        "candidate_selection_rank": rank,
                        "task_id": task_id,
                        "official_source_path": f"{task_id}/",
                        "official_source_revision": "rev",
                        "task_artifact_digest": f"{task_id}-task",
                        "verifier_artifact_digest": f"{task_id}-verifier",
                        "reference_solution_sha256": f"{task_id}-reference",
                    }
                )
                row = {
                    "task_id": task_id,
                    "build": "PASS",
                    "verifier": "PASS",
                    "discovery_successes": coarse_successes,
                    "discovery_rollouts": 4,
                    "confirmation_successes": extension_successes,
                    "confirmation_rollouts": 4 if extension_successes is not None else None,
                    "total_successes": coarse_successes + (extension_successes or 0),
                    "total_rollouts": 8 if extension_successes is not None else 4,
                }
                results.append(row)
            (root / "candidate.jsonl").write_text(
                "\n".join(json.dumps(row) for row in candidates) + "\n", encoding="utf-8"
            )
            (root / "results.jsonl").write_text(
                "\n".join(json.dumps(row) for row in results) + "\n", encoding="utf-8"
            )
            value = aggregate(
                root / "candidate.jsonl",
                root / "results.jsonl",
                evidence_kind="TEST",
            )
            self.assertEqual(value["coarse_class_counts"], {"CANDIDATE": 1, "EASY": 1, "HARD": 1})
            self.assertEqual(value["preferred_task_count"], 1)
            self.assertFalse(value["future_formal_reuse"]["eligible"])


if __name__ == "__main__":
    unittest.main()
