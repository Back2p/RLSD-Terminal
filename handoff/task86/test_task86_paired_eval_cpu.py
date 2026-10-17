from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name("task86_paired_eval.py")
SPEC = importlib.util.spec_from_file_location("task86_paired_eval_cpu_test", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
task86_eval = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = task86_eval
SPEC.loader.exec_module(task86_eval)


class Task86PairedEvalScheduleTests(unittest.TestCase):
    def setUp(self):
        self.tasks = [f"task-{i:02d}" for i in range(10)]
        self.entries = [
            {"order": order, "task_id": task, "seed": seed, "slot": slot}
            for task in self.tasks
            for seed, slot in ((311, 0), (311, 1), (313, 0), (313, 1))
            for order in [0]
        ]
        # Assign the deterministic global order used by the frozen manifest.
        for order, entry in enumerate(self.entries):
            entry["order"] = order

    def test_exact_frozen_task_seed_slot_grid_and_unique_runtime_paths(self):
        task86_eval.validate_task86_schedule(self.tasks, self.entries)
        adapted = [task86_eval.task86_runtime_order(entry) for entry in self.entries]
        self.assertEqual([row["n20_task_order"] for row in adapted], list(range(40)))
        self.assertEqual([row["eval_seed"] for row in adapted], [row["seed"] for row in self.entries])
        self.assertEqual([row["eval_slot"] for row in adapted], [row["slot"] for row in self.entries])
        runtime_keys = [(row["task_id"], row["n20_task_order"], row["eval_slot"]) for row in adapted]
        self.assertEqual(len(runtime_keys), len(set(runtime_keys)))
        canonical_pair_keys = [(row["task_id"], row["eval_seed"], row["eval_slot"]) for row in adapted]
        self.assertEqual(len(canonical_pair_keys), 40)

    def test_duplicate_or_missing_schedule_order_fails_closed(self):
        bad = [dict(row) for row in self.entries]
        bad[7]["order"] = bad[6]["order"]
        with self.assertRaisesRegex(task86_eval.EvalError, "orders 0..39"):
            task86_eval.validate_task86_schedule(self.tasks, bad)

    def test_wrong_seed_or_slot_grid_fails_closed(self):
        bad = [dict(row) for row in self.entries]
        bad[0]["seed"] = 999
        with self.assertRaisesRegex(task86_eval.EvalError, "complete unique"):
            task86_eval.validate_task86_schedule(self.tasks, bad)

    def test_task_order_reversal_fails_closed(self):
        bad = list(reversed([dict(row) for row in self.entries]))
        for order, entry in enumerate(bad):
            entry["order"] = order
        with self.assertRaisesRegex(task86_eval.EvalError, "ordering"):
            task86_eval.validate_task86_schedule(self.tasks, bad)

    def test_per_condition_run_roots_are_isolated(self):
        m0 = task86_eval._condition_paths("M0")
        m2 = task86_eval._condition_paths("M2")
        self.assertNotEqual(m0["claim"], m2["claim"])
        self.assertNotEqual(m0["run"], m2["run"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
