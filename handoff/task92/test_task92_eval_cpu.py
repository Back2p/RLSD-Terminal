from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest


HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("task92_eval_test_subject", HERE / "task92_eval.py")
assert SPEC and SPEC.loader
task92 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(task92)


class FrozenGridTests(unittest.TestCase):
    def setUp(self):
        self.tasks = [f"task_{i:02d}" for i in range(10)]
        self.entries = [
            {"order": i, "task_id": task, "eval_seed": seed, "eval_slot": slot}
            for i, (task, seed, slot) in enumerate(task92.expected_grid(self.tasks))
        ]

    def test_exact_frozen_grid_passes(self):
        task92.validate_grid(self.entries, self.tasks)

    def test_reordered_rows_fail(self):
        changed = list(self.entries)
        changed[0], changed[1] = changed[1], changed[0]
        with self.assertRaises(task92.GateError):
            task92.validate_grid(changed, self.tasks)

    def test_wrong_slot_or_seed_fails(self):
        changed = [dict(row) for row in self.entries]
        changed[0]["eval_seed"] = 313
        with self.assertRaises(task92.GateError):
            task92.validate_grid(changed, self.tasks)

    def test_duplicate_or_missing_task_id_fails(self):
        with self.assertRaises(task92.GateError):
            task92.expected_grid(self.tasks[:-1] + [self.tasks[0]])

    def test_partial_manifest_fails(self):
        with self.assertRaises(task92.GateError):
            task92.validate_grid(self.entries[:-1], self.tasks)

    def test_request_and_trajectory_caps_are_fixed(self):
        self.assertEqual(task92.MAX_TRAJECTORIES, 40)
        self.assertEqual(task92.MAX_CALLS, 320)
        self.assertEqual(task92.MAX_TRAJECTORIES * 8, task92.MAX_CALLS)


if __name__ == "__main__":
    unittest.main()
