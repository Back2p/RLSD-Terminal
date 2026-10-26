from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.task39_freeze_replacement_pool import (
    ReplacementPoolError,
    project_candidate_metadata,
    read_task_timeout_sec,
    select_replacement_pool,
    selection_digest,
)


SENTINEL = "DO_NOT_LEAK_ANSWER_9f6c1b"


def _candidate(index: int) -> dict:
    digest = f"{index:064x}"
    return {
        "task_id": f"task_{index:06d}_candidate",
        "task_tree_sha256": digest,
        "source_relative_path": f"tasks/task_{index:06d}_candidate",
        "sif": {"sha256": f"{index + 1000:064x}", "bytes": 100 + index},
        "role": "TRAINING_SCREEN",
        "status": "RUNTIME_QUALIFIED",
        "truth": SENTINEL,
        "description": SENTINEL,
        "hidden_test": {"expected": SENTINEL},
        "solution_path": SENTINEL,
    }


def _candidate_document(count: int) -> dict:
    return {
        "manifest_name": "formal_v23_forward_only_training_screen_96",
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "formal_evaluation_trajectories": 0,
        "optimizer_updates": 0,
        "teacher_forwards": 0,
        "critic_calls": 0,
        "records": [_candidate(i) for i in range(count)],
    }


def _ledger(candidates: list[dict]) -> dict:
    return {
        "tasks": [
            {
                "task_id": row["task_id"],
                "source": {"task_tree_sha256": row["task_tree_sha256"]},
                "exposure_flags": {"historical_result": False},
                "exposure_evidence": {"v22_actual_outcome_audit": None},
            }
            for row in candidates
        ]
    }


class ReplacementPoolTests(unittest.TestCase):
    def test_positive_allowlist_drops_answer_fields_and_error_text_is_generic(self) -> None:
        projected = project_candidate_metadata(_candidate(0))
        serialized = json.dumps(projected)
        self.assertNotIn(SENTINEL, serialized)
        self.assertEqual(
            set(projected),
            {
                "task_id", "task_tree_sha256", "source_relative_path",
                "prior_sif_sha256", "prior_sif_bytes", "role", "status",
            },
        )
        bad = _candidate(1)
        bad.pop("task_tree_sha256")
        bad["truth"] = SENTINEL
        with self.assertRaises(ReplacementPoolError) as exc:
            project_candidate_metadata(bad)
        self.assertNotIn(SENTINEL, str(exc.exception))

    def test_timeout_reads_only_task_toml_not_answer_bearing_task_json(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "task.toml").write_text("[verifier]\ntimeout_sec = 93\n", encoding="utf-8")
            (root / "task.json").write_text(json.dumps({"truth": SENTINEL}), encoding="utf-8")
            opened: list[str] = []
            original_open = Path.open

            def tracking_open(path: Path, *args, **kwargs):
                opened.append(path.name)
                return original_open(path, *args, **kwargs)

            with patch.object(Path, "open", tracking_open):
                self.assertEqual(read_task_timeout_sec(root), 93)
            self.assertEqual(opened, ["task.toml"])

    def test_timeout_rejects_invalid_contract_without_echoing_file_content(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "task.toml").write_text(
                "[verifier]\ntimeout_sec = '" + SENTINEL + "'\n", encoding="utf-8"
            )
            with self.assertRaises(ReplacementPoolError) as exc:
                read_task_timeout_sec(root)
            self.assertNotIn(SENTINEL, str(exc.exception))

    def test_hash_ranking_is_deterministic_and_bound_to_task_tree(self) -> None:
        row = _candidate(4)
        first = selection_digest(row["task_id"], row["task_tree_sha256"])
        self.assertEqual(first, selection_digest(row["task_id"], row["task_tree_sha256"]))
        self.assertNotEqual(first, selection_digest(row["task_id"], _candidate(5)["task_tree_sha256"]))

    def test_selection_excludes_id_tree_sif_and_any_positive_exposure_flag(self) -> None:
        document = _candidate_document(5)
        candidates = document["records"]
        ledger = _ledger(candidates)
        ledger["tasks"][4]["exposure_flags"]["historical_result"] = True
        blocked = [
            {
                "task_id": {candidates[0]["task_id"]},
                "task_tree_sha256": {candidates[1]["task_tree_sha256"]},
                "sif_sha256": {candidates[2]["sif"]["sha256"]},
            }
        ]
        selected = select_replacement_pool(
            candidate_document=document,
            exposure_document=ledger,
            blocked_identity_sets=blocked,
            expected_candidate_count=5,
            expected_clean_count=1,
            pool_size=1,
        )
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]["task_id"], candidates[3]["task_id"])
        self.assertNotIn(SENTINEL, json.dumps(selected))

    def test_selection_fails_closed_on_unexpected_clean_count(self) -> None:
        document = _candidate_document(2)
        with self.assertRaisesRegex(ReplacementPoolError, "no pool frozen"):
            select_replacement_pool(
                candidate_document=document,
                exposure_document=_ledger(document["records"]),
                blocked_identity_sets=[],
                expected_candidate_count=2,
                expected_clean_count=1,
                pool_size=1,
            )


if __name__ == "__main__":
    unittest.main()
