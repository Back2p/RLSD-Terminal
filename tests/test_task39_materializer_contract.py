from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from task39_materialize_training import (
    EVAL_SIF_MANIFEST,
    PREREG,
    SCHEDULE_TASKS,
    _check_eval_environment,
    _make_schedule_manifest,
)


def test_locked_eval_manifest_and_preregistration_match_without_opening_sif_contents():
    prereg, file_sha, internal_sha = _check_eval_environment(PREREG, EVAL_SIF_MANIFEST)
    records = prereg["source_dataset"]["primary_tasks"]
    assert len(records) == 16
    assert len({row["task_id"] for row in records}) == 16
    assert len(file_sha) == 64
    assert len(internal_sha) == 64
    assert prereg["comparison_label"] == "NEW_REBUILT_ENV_OUTCOME_HELDOUT_NOT_STRICT_IDENTITY_BLIND"


def test_derived_schedule_keeps_only_first_three_frozen_updates_and_no_guideline_text():
    selected = []
    for update, task_ids in SCHEDULE_TASKS.items():
        for task_id in task_ids:
            selected.append(
                (
                    len(selected),
                    int(update),
                    task_id,
                    {"oracle_guideline": "must not be copied into schedule manifest"},
                    {
                        "sif_path": f"/frozen/{task_id}.sif",
                        "sif_sha256": "a" * 64,
                        "task_input_sha256": "b" * 64,
                    },
                )
            )
    schedule = {"canonical_sha256": "c" * 64}
    manifest = _make_schedule_manifest(selected, schedule, "d" * 64)
    assert manifest["total_rollouts"] == 48
    assert manifest["ordered_task_ids_by_update"] == SCHEDULE_TASKS
    assert len(manifest["entries"]) == 12
    assert all("oracle_guideline" not in entry for entry in manifest["entries"])
    assert manifest["eval_pool_used_for_schedule"] is False
