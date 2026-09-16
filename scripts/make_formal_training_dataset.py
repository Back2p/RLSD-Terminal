#!/usr/bin/env python3
"""Materialize one frozen Task 11 training schedule as an Endless parquet.

The schedule is a sequence of 20 four-task batches.  Each task row is kept
distinct and contains the teacher-only oracle in ``extra_info``; the public
chat prompt is built only from the original Endless task description.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError(f"expected object at {path}:{line_number}")
            rows.append(value)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--train-manifest", type=Path, required=True)
    parser.add_argument("--oracle-manifest", type=Path, required=True)
    parser.add_argument("--schedule", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--output-parquet", type=Path, required=True)
    parser.add_argument("--provenance-output", type=Path, required=True)
    args = parser.parse_args()

    import datasets
    from generator.sample_solutions import SYSTEM_MESSAGE, USER_TEMPLATE

    train_manifest = read_jsonl(args.train_manifest)
    manifest_ids = {row.get("task_id") for row in train_manifest}
    if len(manifest_ids) != 6 or None in manifest_ids:
        raise ValueError("formal training manifest must contain exactly six task IDs")

    oracle_rows = read_jsonl(args.oracle_manifest)
    oracle = {}
    for row in oracle_rows:
        task_id = row.get("task_id")
        guideline = row.get("oracle_guideline")
        if not isinstance(task_id, str) or not isinstance(guideline, str) or not guideline.strip():
            raise ValueError("invalid formal oracle row")
        if task_id in oracle:
            raise ValueError(f"duplicate oracle task: {task_id}")
        oracle[task_id] = guideline.strip()
    if set(oracle) != manifest_ids:
        raise ValueError("oracle and formal training task sets differ")

    schedule_payload = json.loads(args.schedule.read_text(encoding="utf-8"))
    schedule = schedule_payload["schedules"][str(args.seed)]
    if len(schedule) != 20:
        raise ValueError("formal schedule must contain exactly 20 updates")
    if schedule_payload.get("rollouts_per_task") != 4:
        raise ValueError("formal schedule must use four rollouts per task")

    rows: list[dict[str, Any]] = []
    provenance: list[dict[str, Any]] = []
    for expected_update, update in enumerate(schedule, 1):
        if update.get("update") != expected_update:
            raise ValueError(f"schedule update numbering is not contiguous at {expected_update}")
        task_ids = update.get("task_ids")
        if not isinstance(task_ids, list) or len(task_ids) != 4 or len(set(task_ids)) != 4:
            raise ValueError(f"update {expected_update} must contain four distinct task IDs")
        if not set(task_ids).issubset(manifest_ids):
            raise ValueError(f"update {expected_update} contains a task outside the frozen set")

        for task_id in task_ids:
            task_dir = (args.task_root / task_id).resolve()
            task_file = task_dir / "task.json"
            verifier_file = task_dir / "test_final_state.py"
            solution_file = task_dir / "solution" / "solve.sh"
            if not all(path.is_file() for path in (task_file, verifier_file, solution_file)):
                raise FileNotFoundError(f"incomplete staged task: {task_dir}")
            task = json.loads(task_file.read_text(encoding="utf-8"))
            prompt = [
                {"role": "system", "content": SYSTEM_MESSAGE},
                {"role": "user", "content": USER_TEMPLATE.format(task_description=task["description"])},
            ]
            row = {
                "data_source": "endless",
                "prompt": prompt,
                "env_class": "endless",
                "reward_spec": {"method": "rule", "ground_truth": str(task_dir)},
                "extra_info": {
                    "task_dir": str(task_dir),
                    "task_id": task_id,
                    "schedule_update": expected_update,
                    "max_time": 600,
                    "max_output_length": 20000,
                    "verbose": False,
                    "oracle_guideline": oracle[task_id],
                },
            }
            prompt_text = "\n".join(message["content"] for message in prompt)
            if oracle[task_id] in prompt_text:
                raise AssertionError(f"oracle leaked into prompt for {task_id}")
            rows.append(row)
            provenance.append(
                {
                    "row_index": len(rows) - 1,
                    "schedule_update": expected_update,
                    "task_id": task_id,
                    "teacher_only": True,
                    "oracle_guideline": oracle[task_id],
                    "solution_sha256": sha256(solution_file),
                    "verifier_sha256": sha256(verifier_file),
                }
            )

    if len(rows) != 80:
        raise AssertionError(f"expected 80 prompt rows, got {len(rows)}")

    args.output_parquet.parent.mkdir(parents=True, exist_ok=True)
    datasets.Dataset.from_list(rows).to_parquet(str(args.output_parquet))
    args.provenance_output.parent.mkdir(parents=True, exist_ok=True)
    args.provenance_output.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in provenance), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "seed": args.seed,
                "updates": 20,
                "rows": len(rows),
                "rollouts_per_task": 4,
                "output": str(args.output_parquet.resolve()),
                "provenance": str(args.provenance_output.resolve()),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
