#!/usr/bin/env python3
"""Materialize the frozen Task-14 four-task/five-update schedule."""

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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--schedule", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--output-parquet", type=Path, required=True)
    parser.add_argument("--provenance-output", type=Path, required=True)
    args = parser.parse_args()

    import datasets
    from generator.sample_solutions import SYSTEM_MESSAGE, USER_TEMPLATE

    schedule_payload = json.loads(args.schedule.read_text(encoding="utf-8"))
    task_ids = set(schedule_payload["task_ids"])
    schedule = schedule_payload["schedules"][str(args.seed)]
    if len(task_ids) != 4 or len(schedule) != 5:
        raise ValueError("Task-14 schedule must contain four tasks and five updates")
    if schedule_payload.get("rollouts_per_task") != 4:
        raise ValueError("Task-14 schedule must use four rollouts per task")

    rows: list[dict[str, Any]] = []
    provenance: list[dict[str, Any]] = []
    for expected_update, update in enumerate(schedule, 1):
        if update.get("update") != expected_update:
            raise ValueError(f"schedule update numbering is not contiguous at {expected_update}")
        update_task_ids = update.get("task_ids")
        if not isinstance(update_task_ids, list) or len(update_task_ids) != 4:
            raise ValueError(f"update {expected_update} must contain four tasks")
        if len(set(update_task_ids)) != 4 or not set(update_task_ids).issubset(task_ids):
            raise ValueError(f"update {expected_update} contains invalid or duplicate tasks")

        for task_id in update_task_ids:
            task_dir = (args.task_root / task_id).resolve()
            task_file = task_dir / "task.json"
            verifier_file = task_dir / "test_final_state.py"
            solution_file = task_dir / "solution" / "solve.sh"
            sif_file = task_dir / "container.sif"
            if not all(path.is_file() for path in (task_file, verifier_file, solution_file, sif_file)):
                raise FileNotFoundError(f"incomplete staged task: {task_dir}")
            task = json.loads(task_file.read_text(encoding="utf-8"))
            prompt = [
                {"role": "system", "content": SYSTEM_MESSAGE},
                {"role": "user", "content": USER_TEMPLATE.format(task_description=task["description"])},
            ]
            rows.append(
                {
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
                    },
                }
            )
            provenance.append(
                {
                    "row_index": len(rows) - 1,
                    "schedule_update": expected_update,
                    "task_id": task_id,
                    "solution_sha256": sha256(solution_file),
                    "verifier_sha256": sha256(verifier_file),
                    "container_sha256": sha256(sif_file),
                    "oracle_in_prompt": False,
                }
            )

    if len(rows) != 20:
        raise AssertionError(f"expected 20 prompt rows, got {len(rows)}")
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
                "updates": 5,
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
