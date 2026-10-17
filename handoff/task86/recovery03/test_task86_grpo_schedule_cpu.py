from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import task86_grpo_preflight as pf
import task86_grpo_runner as runner


def _load_schedule_builder():
    spec = importlib.util.spec_from_file_location("task86_schedule_builder", HERE / "build_task86_grpo_schedule.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = _load_schedule_builder()


def _fixture_schedule():
    train_ids = [f"task-{i:02d}" for i in range(10)]
    groups = builder.schedule_ids(train_ids)
    entries = []
    rows = []
    for update, group in enumerate(groups, start=1):
        for task_id in group:
            index = len(rows)
            row = {
                "prompt": [{"role": "user", "content": f"prompt-{task_id}"}],
                "env_class": runner.TERMIGEN_ENV_ID,
                "reward_spec": {"type": "frozen"},
                "extra_info": {
                    "task_id": task_id,
                    "sif_path": f"/fixture/{task_id}.sif",
                    "sif_sha256": hashlib.sha256(task_id.encode()).hexdigest(),
                    "source_binding": "unchanged",
                    "schedule_update": update,
                    "pilot_schedule_row": index,
                },
            }
            entries.append({
                "row_index": index,
                "update": update,
                "task_id": task_id,
                "task_input_sha256": pf._task86_input_sha256(row),
                "sif_path": row["extra_info"]["sif_path"],
                "sif_sha256": row["extra_info"]["sif_sha256"],
                "rollouts": 4,
                "fresh_environment_and_generation_required": True,
            })
            rows.append(row)
    manifest = {
        "schema": "task86_grpo_schedule_v1",
        "task86_train_task_ids_in_frozen_order": train_ids,
        "entries": entries,
    }
    manifest["canonical_sha256"] = runner.sha256_bytes(runner.canonical_json_bytes(manifest))
    return train_ids, groups, rows, manifest


class Task86ScheduleCpuTests(unittest.TestCase):
    def test_preflight_and_runner_bind_the_same_termigen_environment(self):
        self.assertEqual(pf.TERMIGEN_ENV_ID, runner.TERMIGEN_ENV_ID)

    def test_recovery03_sft_claim_accepts_actual_consumed_no_retry_schema(self):
        pf.validate_recovery03_sft_claim({
            "schema": "TASK86_SFT_RECOVERY03_ONE_SHOT_CLAIM_V1",
            "attempt_id": "RECOVERY03",
            "status": "CLAIM_CONSUMED",
            "retry": False,
            "resume": False,
        })

    def test_recovery03_sft_claim_rejects_retry_resume_or_missing_fields(self):
        valid = {
            "schema": "TASK86_SFT_RECOVERY03_ONE_SHOT_CLAIM_V1",
            "attempt_id": "RECOVERY03",
            "status": "CLAIM_CONSUMED",
            "retry": False,
            "resume": False,
        }
        for key, value in (("retry", True), ("resume", True), ("retry", None), ("resume", None)):
            with self.subTest(key=key, value=value):
                with self.assertRaises(pf.PreflightError):
                    pf.validate_recovery03_sft_claim({**valid, key: value})

    def test_frozen_rule_builds_five_four_task_updates_and_each_train_id_twice(self):
        ids = [f"task-{i:02d}" for i in range(10)]
        groups = builder.schedule_ids(ids)
        self.assertEqual(groups, [[ids[(2 * u + j) % 10] for j in range(4)] for u in range(5)])
        self.assertTrue(all(len(set(group)) == 4 for group in groups))
        flattened = [task_id for group in groups for task_id in group]
        self.assertEqual({task_id: flattened.count(task_id) for task_id in ids}, {task_id: 2 for task_id in ids})

    def test_real_runner_row_validator_accepts_exact_frozen_schedule(self):
        ids, _groups, rows, manifest = _fixture_schedule()
        with tempfile.TemporaryDirectory() as temp:
            manifest_path = Path(temp) / "schedule.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with patch.object(pf, "TASK86_SCHEDULE_MANIFEST", manifest_path):
                result = runner._validate_frozen_train_rows(rows, [row["task_id"] for row in manifest["entries"]])
        self.assertEqual(result["row_count"], 20)
        self.assertEqual(result["task_id_count"], 10)
        self.assertEqual(result["schedule_task_counts"], {task_id: 2 for task_id in ids})

    def test_real_runner_row_validator_rejects_wrong_order(self):
        _ids, _groups, rows, manifest = _fixture_schedule()
        rows[0], rows[1] = rows[1], rows[0]
        with tempfile.TemporaryDirectory() as temp:
            manifest_path = Path(temp) / "schedule.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with patch.object(pf, "TASK86_SCHEDULE_MANIFEST", manifest_path):
                with self.assertRaises(runner.RunnerError):
                    runner._validate_frozen_train_rows(rows, [row["task_id"] for row in manifest["entries"]])

    def test_real_runner_row_validator_rejects_duplicate_task_within_update(self):
        _ids, _groups, rows, manifest = _fixture_schedule()
        rows[1] = dict(rows[0])
        with tempfile.TemporaryDirectory() as temp:
            manifest_path = Path(temp) / "schedule.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with patch.object(pf, "TASK86_SCHEDULE_MANIFEST", manifest_path):
                with self.assertRaises(runner.RunnerError):
                    runner._validate_frozen_train_rows(rows, [row["task_id"] for row in manifest["entries"]])

    def test_operational_overlay_points_only_to_m2_and_frozen_task86_train_data(self):
        base_path = pf.TRAIN_ROOT / "configs/grpo.json"
        if not base_path.is_file():
            base_path = HERE.parents[2] / "handoff/task85-final-preflight/source/task83_v2/reference/resolved_grpo.json"
        base = json.loads(base_path.read_text(encoding="utf-8"))
        if base_path.parent != pf.TRAIN_ROOT / "configs":
            # The read-only reference is Task83's already operationalized snapshot;
            # restore the frozen base's periodic checkpoint setting for this local fixture.
            base["trainer"]["ckpt_interval"] = 1
        config, _changes = pf.operational_overlay(base)
        self.assertEqual(config["data"]["train_data"], [str(pf.TASK86_TRAIN_PARQUET)])
        self.assertEqual(config["trainer"]["policy"]["model"]["path"], str(pf.MODEL_ROOT))
        self.assertEqual(
            set(pf.config_diff_paths(base, config)),
            pf.ALLOWED_CONFIG_DIFFS,
        )

    def test_m2_tree_digest_matches_merge_receipt_canonical_format(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "a.bin").write_bytes(b"a")
            (root / "b.bin").write_bytes(b"bc")
            rows, total, digest = pf.task86_merged_tree_inventory(root)
        canonical = "\n".join(
            f"{row['path']}\t{row['size_bytes']}\t{row['sha256']}" for row in rows
        ) + "\n"
        self.assertEqual(total, 3)
        self.assertEqual(digest, hashlib.sha256(canonical.encode("utf-8")).hexdigest())


if __name__ == "__main__":
    unittest.main(verbosity=2)
