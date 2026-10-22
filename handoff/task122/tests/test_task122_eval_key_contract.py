from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

HANDOFF = Path(__file__).resolve().parents[1].parent
sys.path.insert(0, str(HANDOFF / "task121" / "runtime"))
sys.path.insert(0, str(HANDOFF / "task122" / "runtime"))

from task121_posthoc_validator import (  # noqa: E402
    Task121ValidationError,
    normalize_key as task121_normalize_key,
    validate_key_contract as task121_validate_key_contract,
)
from task122_eval_key_contract import (  # noqa: E402
    Task122ContractError,
    build_ordered_slot_keys,
    validate_key_order,
    validate_trajectory_jsonl,
)


class Task122SlotContractTests(unittest.TestCase):
    def test_prospective_manifest_is_blocked_and_identity_complete(self):
        manifest_path = HANDOFF / "task122" / "TASK122_FROZEN_EVAL_MANIFEST.json"
        manifest = json.loads(manifest_path.read_text())
        candidates = manifest["candidates"]
        self.assertEqual(manifest["status"], "INDEPENDENT_POOL_NOT_READY")
        self.assertEqual(len(candidates), 24)
        self.assertEqual(len({row["task_id"] for row in candidates}), 24)
        self.assertEqual(sum(row["prior_preassigned_role"] == "PRIMARY" for row in candidates), 16)
        self.assertEqual(sum(row["prior_preassigned_role"] == "ALTERNATE" for row in candidates), 8)
        self.assertTrue(all(row["source_tree_sha256_expected"] == row["source_tree_sha256_observed_2026_10_22"]
                            for row in (item["environment_source"] for item in candidates)))
        self.assertTrue(all(not item["sif"]["present_at_frozen_path_on_2026_10_22"] for item in candidates))
        self.assertFalse(manifest["planned_evaluation"]["execution_authorized"])
        self.assertFalse(manifest["planned_evaluation"]["claim_created"])
        self.assertEqual(len(manifest["planned_evaluation"]["ordered_slot_keys"]), 96)

    def test_manifest_key_grid_matches_reward_independent_builder(self):
        manifest_path = HANDOFF / "task122" / "TASK122_FROZEN_EVAL_MANIFEST.json"
        manifest = json.loads(manifest_path.read_text())
        expected = build_ordered_slot_keys(
            [row["task_id"] for row in manifest["candidates"]],
            manifest["planned_evaluation"]["slot_order"],
        )
        self.assertEqual(
            [task121_normalize_key(key) for key in manifest["planned_evaluation"]["ordered_slot_keys"]],
            expected,
        )

    def test_task121_normalizer_accepts_list_and_tuple_equivalently(self):
        self.assertEqual(
            task121_normalize_key(["task_000000_abcd1234", 311, 0]),
            task121_normalize_key(("task_000000_abcd1234", 311, 0)),
        )

    def test_task121_captured_real_helper_projection_has_40_ordered_keys(self):
        projection_path = (
            HANDOFF / "task121" / "evidence" / "TASK121_FROZEN_BASELINE_HELPER_OUTPUT.json"
        )
        projection = json.loads(projection_path.read_text())
        keys = projection["helper_projection"]["ordered_slot_keys"]
        normalized = [task121_normalize_key(key) for key in keys]
        self.assertEqual(len(normalized), 40)
        self.assertEqual(len(set(normalized)), 40)
        self.assertTrue(projection["source"]["helper_completed_all_identity_checks"])

    def test_task121_legacy_40_slot_contract_rejects_96_grid(self):
        tasks = [f"task_{index:08x}" for index in range(24)]
        keys = build_ordered_slot_keys(
            tasks, [(311, 0), (311, 1), (313, 0), (313, 1)]
        )
        rows = [
            {"task_id": task, "seed": seed, "slot": slot} for task, seed, slot in keys
        ]
        with self.assertRaises(Task121ValidationError):
            task121_validate_key_contract(rows, keys)
        self.assertEqual(len(keys), 96)

    def test_task122_builder_makes_reward_independent_96_slot_grid(self):
        tasks = [f"task_{index:08x}" for index in range(24)]
        keys = build_ordered_slot_keys(
            tasks, [(311, 0), (311, 1), (313, 0), (313, 1)]
        )
        self.assertEqual(len(keys), 96)
        self.assertEqual(len(set(keys)), 96)
        self.assertEqual(keys[:4], [
            (tasks[0], 311, 0), (tasks[0], 311, 1),
            (tasks[0], 313, 0), (tasks[0], 313, 1),
        ])

    def test_builder_rejects_duplicate_task_or_seed_slot(self):
        with self.assertRaises(Task122ContractError):
            build_ordered_slot_keys(["t", "t"], [(311, 0)])
        with self.assertRaises(Task122ContractError):
            build_ordered_slot_keys(["t"], [(311, 0), (311, 0)])

    def test_list_and_tuple_trajectory_keys_compare_equal_in_order(self):
        expected = [["task_000000_abcd1234", 311, 0], ["task_000000_abcd1234", 313, 0]]
        observed = [("task_000000_abcd1234", 311, 0), ("task_000000_abcd1234", 313, 0)]
        self.assertEqual(validate_key_order(expected, observed), observed)

    def test_trajectory_metadata_is_filtered_and_not_counted(self):
        keys = [("task_000000_abcd1234", 311, 0), ("task_000000_abcd1234", 313, 0)]
        rows = [
            {"event": "file_created", "schema": "synthetic-only"},
            {"task_id": keys[0][0], "eval_seed": 311, "eval_slot": 0, "reward": 1},
            {"task_id": keys[1][0], "eval_seed": 313, "eval_slot": 0, "reward": 0},
        ]
        raw = ("\n".join(json.dumps(row) for row in rows) + "\n").encode()
        rewards, counts = validate_trajectory_jsonl(
            raw, expected_sha256=hashlib.sha256(raw).hexdigest(), expected_keys=keys
        )
        self.assertEqual(rewards, {keys[0]: 1, keys[1]: 0})
        self.assertEqual(counts, {
            "jsonl_nonblank_rows": 3, "metadata_rows": 1,
            "trajectory_rows": 2, "successes": 1,
        })

    def test_missing_or_reordered_slot_rejected(self):
        expected = [("task_000000_abcd1234", 311, 0), ("task_000000_abcd1234", 313, 0)]
        with self.assertRaises(Task122ContractError):
            validate_key_order(expected, expected[:1])
        with self.assertRaises(Task122ContractError):
            validate_key_order(expected, list(reversed(expected)))

    def test_duplicate_observed_slot_rejected(self):
        key = ("task_000000_abcd1234", 311, 0)
        with self.assertRaises(Task122ContractError):
            validate_key_order([key, ("task_000000_abcd1234", 313, 0)], [key, key])

    def test_bool_float_and_nonbinary_rewards_rejected(self):
        key = ("task_000000_abcd1234", 311, 0)
        for reward in (True, 1.0, 2, -1, "1"):
            raw = (json.dumps({
                "task_id": key[0], "eval_seed": key[1], "eval_slot": key[2], "reward": reward
            }) + "\n").encode()
            with self.subTest(reward=repr(reward)), self.assertRaises(Task122ContractError):
                validate_trajectory_jsonl(
                    raw, expected_sha256=hashlib.sha256(raw).hexdigest(), expected_keys=[key]
                )

    def test_metadata_must_be_unique_and_precede_trajectories(self):
        key = ("task_000000_abcd1234", 311, 0)
        trajectory = {"task_id": key[0], "eval_seed": 311, "eval_slot": 0, "reward": 1}
        cases = [
            [{"event": "file_created"}, {"event": "file_created"}, trajectory],
            [trajectory, {"event": "file_created"}],
        ]
        for rows in cases:
            raw = ("\n".join(json.dumps(row) for row in rows) + "\n").encode()
            with self.assertRaises(Task122ContractError):
                validate_trajectory_jsonl(
                    raw, expected_sha256=hashlib.sha256(raw).hexdigest(), expected_keys=[key]
                )

    def test_jsonl_hash_mismatch_rejected(self):
        raw = b'{"event":"file_created"}\n'
        with self.assertRaises(Task122ContractError):
            validate_trajectory_jsonl(raw, expected_sha256="0" * 64, expected_keys=[("t", 1, 0)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
