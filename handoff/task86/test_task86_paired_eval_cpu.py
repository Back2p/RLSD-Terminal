from __future__ import annotations

import importlib.util
import hashlib
import json
import sys
import tempfile
import unittest
from unittest import mock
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

    def test_m0_and_m2_use_their_own_frozen_tree_digest_contracts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config.json").write_text('{"model_type":"qwen3"}\n', encoding="utf-8")
            receipt_identity = task86_eval.task86_pf.receipt_tree_inventory(root)
            merged_identity = task86_eval.task86_pf.task86_merged_tree_inventory(root)
            self.assertNotEqual(receipt_identity[2], merged_identity[2])
            self.assertEqual(task86_eval._tree_identity("M0", root), receipt_identity)
            self.assertEqual(task86_eval._tree_identity("M2", root), merged_identity)

    def test_m2_merge_receipt_config_field_is_not_model_config_hash(self):
        rows = [{"path": "config.json", "size_bytes": 9, "sha256": "a" * 64}]
        receipt = {
            "status": "TASK86_M2_RECOVERY03_MERGE_COMPLETE",
            "merged_model_root": str(task86_eval.EXPECTED_MODELS["M2"]["path"]),
            "merged_tree_inventory_sha256": "b" * 64,
            "merged_files": rows,
            "base_model_tree_sha256": task86_eval.EXPECTED_MODELS["M0"]["tree_sha256"],
            "m2_tree_differs_from_m0_bytes": True,
            # This receipt field is the SFT training config, not model config.json.
            "config_sha256": "c" * 64,
        }
        task86_eval.verify_m2_merge_receipt(
            receipt,
            model_root=task86_eval.EXPECTED_MODELS["M2"]["path"],
            model_rows=rows,
            model_tree_sha256="b" * 64,
        )

    def test_m2_merge_receipt_rejects_a_file_inventory_mismatch(self):
        rows = [{"path": "config.json", "size_bytes": 9, "sha256": "a" * 64}]
        receipt = {
            "status": "TASK86_M2_RECOVERY03_MERGE_COMPLETE",
            "merged_model_root": str(task86_eval.EXPECTED_MODELS["M2"]["path"]),
            "merged_tree_inventory_sha256": "b" * 64,
            "merged_files": [],
            "base_model_tree_sha256": task86_eval.EXPECTED_MODELS["M0"]["tree_sha256"],
            "m2_tree_differs_from_m0_bytes": True,
        }
        with self.assertRaisesRegex(task86_eval.EvalError, "file inventory"):
            task86_eval.verify_m2_merge_receipt(
                receipt,
                model_root=task86_eval.EXPECTED_MODELS["M2"]["path"],
                model_rows=rows,
                model_tree_sha256="b" * 64,
            )

    def test_n20_binding_uses_separate_common_manifest_and_excludes_self_digest(self):
        common = {"schema_version": "n20-test", "task_ids": ["a", "b"]}
        canonical = task86_eval.canonical_sha(common)
        common["canonical_manifest_sha256"] = canonical
        common_bytes = json.dumps(common, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        common_file_sha = hashlib.sha256(common_bytes).hexdigest()
        execution = {
            "frozen_n20_manifest_path": str(task86_eval.EXPECTED_COMMON_N20_MANIFEST_PATH),
            "frozen_n20_manifest_sha256": common_file_sha,
            "frozen_n20_manifest_canonical_sha256": canonical,
        }
        with mock.patch.object(task86_eval, "EXPECTED_COMMON_N20_MANIFEST_SHA256", common_file_sha), mock.patch.object(
            task86_eval, "EXPECTED_COMMON_N20_MANIFEST_CANONICAL_SHA256", canonical
        ):
            self.assertEqual(
                task86_eval.verify_n20_manifest_binding(
                    execution,
                    common,
                    common_manifest_path=str(task86_eval.EXPECTED_COMMON_N20_MANIFEST_PATH),
                    common_manifest_file_sha256=common_file_sha,
                    split_canonical_sha256=canonical,
                ),
                canonical,
            )

    def test_n20_binding_rejects_split_canonical_mismatch(self):
        common = {"schema_version": "n20-test", "task_ids": ["a", "b"]}
        canonical = task86_eval.canonical_sha(common)
        common["canonical_manifest_sha256"] = canonical
        common_file_sha = hashlib.sha256(
            json.dumps(common, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest()
        execution = {
            "frozen_n20_manifest_path": str(task86_eval.EXPECTED_COMMON_N20_MANIFEST_PATH),
            "frozen_n20_manifest_sha256": common_file_sha,
            "frozen_n20_manifest_canonical_sha256": canonical,
        }
        with mock.patch.object(task86_eval, "EXPECTED_COMMON_N20_MANIFEST_SHA256", common_file_sha), mock.patch.object(
            task86_eval, "EXPECTED_COMMON_N20_MANIFEST_CANONICAL_SHA256", canonical
        ):
            with self.assertRaisesRegex(task86_eval.EvalError, "split canonical"):
                task86_eval.verify_n20_manifest_binding(
                    execution,
                    common,
                    common_manifest_path=str(task86_eval.EXPECTED_COMMON_N20_MANIFEST_PATH),
                    common_manifest_file_sha256=common_file_sha,
                    split_canonical_sha256="0" * 64,
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
