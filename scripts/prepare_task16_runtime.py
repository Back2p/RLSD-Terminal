#!/usr/bin/env python3
"""Materialize non-scientific Task-16 runtime adapters under the YWJ root.

The frozen Task-16 schedule is the source of truth.  This helper only creates:

* a loader-compatible schedule view for the existing dataset builder;
* a staging directory of symlinks to the already-frozen training task roots;
* a JSONL sidecar for the already-frozen teacher guideline mapping.

It never edits the frozen manifests, task artifacts, blind tasks, or configs.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any


REQUIRED_TASK_FILES = (
    "task.json",
    "test_final_state.py",
    "solution/solve.sh",
    "container.sif",
)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--schedule-output", type=Path, required=True)
    parser.add_argument("--guideline-jsonl", type=Path, required=True)
    args = parser.parse_args()

    root = args.root.resolve()
    freeze = root / "freeze"
    schedule_path = freeze / "task16_training_schedule.json"
    manifest_path = freeze / "task16_training_pool_manifest.json"
    guidelines_path = freeze / "task16_teacher_guidelines.json"
    schedule = json.loads(schedule_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    guidelines = json.loads(guidelines_path.read_text(encoding="utf-8"))

    selected = list(schedule["selected_task_order"])
    eval_tasks = set(schedule["evaluation_tasks"])
    if eval_tasks.intersection(selected):
        raise ValueError("training/evaluation task identity overlap")
    if len(selected) != 4 or schedule["updates"] is None:
        raise ValueError("unexpected frozen Task-16 schedule")

    manifest_by_id = {record["task_id"]: record for record in manifest["selected_training_tasks"]}
    guideline_by_id = {record["task_id"]: record["guideline"] for record in guidelines["records"]}
    if set(manifest_by_id) != set(selected) or set(guideline_by_id) != set(selected):
        raise ValueError("frozen manifest/guideline/task schedule mismatch")

    # This is a schema adapter only; update order, task order, and rollout count
    # are copied from the frozen source without re-sampling or reordering.
    adapter = {
        "task_ids": selected,
        "schedules": {
            str(seed): [
                {"update": int(item["update"]), "task_ids": list(item["task_ids"])}
                for item in schedule["updates"][str(seed)]
            ]
            for seed in schedule["training_seeds"]
        },
        "rollouts_per_task": int(schedule["rollouts_per_task"]),
        "source_frozen_schedule": str(schedule_path),
    }
    _write_json(args.schedule_output, adapter)

    task_root = args.task_root.resolve()
    task_root.mkdir(parents=True, exist_ok=True)
    for task_id in selected:
        source = Path(manifest_by_id[task_id]["task_root"]).resolve()
        if not source.is_dir():
            raise FileNotFoundError(source)
        for relative in REQUIRED_TASK_FILES:
            if not (source / relative).is_file():
                raise FileNotFoundError(source / relative)
        destination = task_root / task_id
        if destination.exists() or destination.is_symlink():
            if destination.is_symlink() and destination.resolve() == source:
                continue
            raise FileExistsError(f"staging path already exists with a different target: {destination}")
        os.symlink(source, destination, target_is_directory=True)

    args.guideline_jsonl.parent.mkdir(parents=True, exist_ok=True)
    with args.guideline_jsonl.open("w", encoding="utf-8") as handle:
        for task_id in selected:
            handle.write(json.dumps({"task_id": task_id, "oracle_guideline": guideline_by_id[task_id]}, sort_keys=True) + "\n")

    print(json.dumps({
        "status": "PASS",
        "selected_training_tasks": selected,
        "blind_tasks_touched": sorted(eval_tasks.intersection(selected)),
        "schedule_output": str(args.schedule_output.resolve()),
        "task_root": str(task_root),
        "guideline_jsonl": str(args.guideline_jsonl.resolve()),
    }, sort_keys=True))


if __name__ == "__main__":
    main()
