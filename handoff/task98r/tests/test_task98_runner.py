from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "handoff/task98r/runtime"
BASE_RUNTIME = ROOT / "handoff/task98/runtime"
for item in (RUNTIME, BASE_RUNTIME):
    if str(item) not in __import__("sys").path:
        __import__("sys").path.insert(0, str(item))

from task98_eval_adapter import validate_evaluation_slot_ledger
import task98_entrypoint
import task98_identity
from task98_runner import (
    PRODUCTION_DISPATCH_ENABLED, REQUIRED_TASK98_EXECUTORS,
    Task98ProductionRunner, audit_task98_executors,
)


class Task98RunnerControlTests(unittest.TestCase):
    def test_model_free_dry_run_reports_missing_workers_and_creates_nothing(self):
        with tempfile.TemporaryDirectory(prefix="task98-runner-dry-") as tmp:
            base = Path(tmp)
            runtime = base / "runtime"
            runtime.mkdir()
            claim = base / "claims" / "train.json"
            run_root = base / "runs" / "task98-expanded-sft-grpo"
            bindings = {
                "dataset_sha256": "a" * 64,
                "data_manifest_sha256": "b" * 64,
                "m0_tree_sha256": "c" * 64,
                "m0_receipt_sha256": "d" * 64,
                "m0_config_sha256": "e" * 64,
                "task98_sft_config_sha256": "f" * 64,
            }
            result = Task98ProductionRunner(
                runtime_root=runtime, claim_path=claim, output_root=run_root,
            ).dry_run(validated_bindings=bindings)

            self.assertEqual(result["status"], "TASK98R_CONTROL_DRY_RUN_PASS")
            self.assertEqual(
                result["production_status"],
                "BLOCKED_TASK98_STAGE_EXECUTORS_MISSING",
            )
            self.assertEqual(result["executor_audit"]["missing_roles"],
                             list(REQUIRED_TASK98_EXECUTORS))
            self.assertEqual(result["executor_audit"]["unpinned_roles"], [])
            self.assertEqual(
                result["executor_audit"]["not_ready_roles"],
                list(REQUIRED_TASK98_EXECUTORS),
            )
            self.assertEqual(set(result["counters"].values()), {0})
            self.assertFalse(result["claim_created"])
            self.assertFalse(result["output_root_created"])
            self.assertFalse(claim.exists())
            self.assertFalse(run_root.exists())

    def test_existing_worker_is_unpinned_not_implicitly_authorized(self):
        with tempfile.TemporaryDirectory(prefix="task98-runner-inventory-") as tmp:
            root = Path(tmp)
            for filename in REQUIRED_TASK98_EXECUTORS.values():
                (root / filename).write_text("# test-only placeholder\n", encoding="utf-8")
            result = audit_task98_executors(root)
            self.assertEqual(result["status"], "BLOCKED_UNPINNED_EXECUTORS")
            self.assertEqual(result["not_ready_roles"], list(REQUIRED_TASK98_EXECUTORS))
            self.assertEqual(result["missing_roles"], [])
            self.assertEqual(result["unpinned_roles"], list(REQUIRED_TASK98_EXECUTORS))
            self.assertTrue(all(
                value["status"] == "PRESENT_UNPINNED"
                for value in result["executors"].values()
            ))
            self.assertEqual(result["imports_performed"], 0)
            self.assertEqual(result["processes_started"], 0)

    def test_dispatch_is_hard_disabled_even_with_auth_shaped_input(self):
        self.assertFalse(PRODUCTION_DISPATCH_ENABLED)
        with self.assertRaises(PermissionError):
            Task98ProductionRunner.dispatch(
                authorization={
                    "status": "TASK98_TRAINING_MODEL_CALL_AUTHORIZED",
                    "training_enabled": True,
                },
                command=["python", "would-not-run.py"],
            )

    def test_dev40_ledger_requires_exact_unique_manifest_slot_set(self):
        expected = {(f"task-{task}", 5000 + task, slot)
                    for task in range(10) for slot in range(4)}
        rows = [
            {"task_id": task, "eval_seed": seed, "eval_slot": slot,
             "success": (slot == 0)}
            for task, seed, slot in sorted(expected)
        ]
        self.assertEqual(
            validate_evaluation_slot_ledger(rows, expected),
            {"completed_slots": 40, "success_count": 10},
        )

        duplicate = list(rows)
        duplicate[-1] = dict(duplicate[0])
        with self.assertRaises(ValueError):
            validate_evaluation_slot_ledger(duplicate, expected)
        with self.assertRaises(ValueError):
            validate_evaluation_slot_ledger(rows[:-1], expected)
        invalid_success = [dict(row) for row in rows]
        invalid_success[0]["success"] = 1
        with self.assertRaises(ValueError):
            validate_evaluation_slot_ledger(invalid_success, expected)
        invalid_key = [dict(row) for row in rows]
        invalid_key[0]["eval_seed"] = True
        with self.assertRaises(ValueError):
            validate_evaluation_slot_ledger(invalid_key, expected)

    def test_runner_receipt_chain_rejects_missing_stage_and_nonzero_preflight(self):
        preflight = {
            "status": "TASK98R_SFT_ENTRYPOINT_PREFLIGHT_PASS",
            "model_loads": 0,
            "training_forwards": 0,
            "generation": 0,
            "optimizer_updates": 0,
            "merge": 0,
            "evaluation": 0,
        }
        bindings = {"task98_sft_config_sha256": "a" * 64}
        with self.assertRaises(ValueError):
            Task98ProductionRunner.validate_receipt_chain(
                preflight_receipt=preflight,
                receipts={"SFT_COMPLETE": {}},
                expected_bindings=bindings,
            )
        incomplete_preflight = dict(preflight, model_loads=1)
        receipts = {stage: {} for stage in (
            "SFT_COMPLETE", "M2_PRIME_MERGED", "GRPO_COMPLETE", "EVAL_READY", "EVAL_COMPLETE",
        )}
        with self.assertRaises(ValueError):
            Task98ProductionRunner.validate_receipt_chain(
                preflight_receipt=incomplete_preflight,
                receipts=receipts,
                expected_bindings=bindings,
            )

    def test_real_entrypoint_preflight_includes_runner_blocker_without_side_effects(self):
        with tempfile.TemporaryDirectory(prefix="task98-entrypoint-dry-") as tmp:
            root = Path(tmp)
            paths = {
                "dataset": root / "dataset.jsonl",
                "manifest": root / "manifest.json",
                "m0": root / "m0",
                "m0_receipt": root / "m0-receipt.json",
                "m0_config": root / "m0" / "config.json",
                "sft_parent_config": root / "task86-parent-config.json",
                "sft_config": root / "task98-sft-config.json",
                "claim_path": root / "claims" / "train.json",
                "output_root": root / "runs" / "task98-run",
            }
            paths["m0"].mkdir()
            for key, path in paths.items():
                if key not in {"m0", "claim_path", "output_root", "m0_config"}:
                    path.write_text("test-only fixture\n", encoding="utf-8")
            paths["m0_config"].write_text("{}\n", encoding="utf-8")
            fake_record = {
                "data_identity": {"dataset_sha256": "a" * 64, "manifest_sha256": "b" * 64,
                                  "examples": 265, "action_tokens": 26654},
                "m0_identity": {"model_tree_sha256": "c" * 64,
                                "receipt_sha256": "d" * 64, "config_sha256": "e" * 64},
                "task86_parent_sft_config_sha256": "f" * 64,
                "task98_sft_config_sha256": "1" * 64,
                "stage_config_sha256": {"sft": "2" * 64, "merge": "3" * 64},
                "dataset_loader_identity": {"real_examples": 265, "padding_rows": 7,
                                             "dataset_rows": 272, "action_tokens": 26654},
                "bindings": {
                    "dataset_sha256": "a" * 64,
                    "data_manifest_sha256": "b" * 64,
                    "m0_tree_sha256": "c" * 64,
                    "m0_receipt_sha256": "d" * 64,
                    "m0_config_sha256": "e" * 64,
                    "task98_sft_config_sha256": "1" * 64,
                },
                "_dataset_object": object(),
            }
            with patch.object(task98_entrypoint, "validate_sft_inputs",
                              return_value=fake_record):
                result = task98_entrypoint.preflight(
                    dataset=paths["dataset"], manifest=paths["manifest"],
                    m0=paths["m0"], m0_receipt=paths["m0_receipt"],
                    m0_config=paths["m0_config"],
                    sft_parent_config=paths["sft_parent_config"],
                    sft_config=paths["sft_config"],
                    authorization_namespace="TASK98_RUNNER_TEST_ONLY",
                    claim_path=paths["claim_path"], output_root=paths["output_root"],
                )
            runner = result["production_runner_preview"]
            self.assertEqual(runner["status"], "TASK98R_CONTROL_DRY_RUN_PASS")
            self.assertEqual(
                runner["production_status"],
                "BLOCKED_TASK98_STAGE_EXECUTORS_MISSING",
            )
            self.assertEqual(runner["executor_audit"]["executors"]["sft"]["status"],
                             "PRESENT_UNPINNED")
            self.assertEqual(runner["executor_audit"]["executors"]["merge"]["status"],
                             "PRESENT_UNPINNED")
            self.assertEqual(set(runner["counters"].values()), {0})
            self.assertFalse(paths["claim_path"].exists())
            self.assertFalse(paths["output_root"].exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
