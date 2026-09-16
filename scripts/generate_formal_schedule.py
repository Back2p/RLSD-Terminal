#!/usr/bin/env python3
"""Generate the frozen, balanced baseline/RLSD task schedule."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path


def build_schedule(
    task_ids: list[str], seeds: list[int], updates: int = 20, tasks_per_update: int = 4
) -> dict:
    if len(task_ids) < 4:
        raise ValueError("formal schedule requires at least 4 training tasks")
    if tasks_per_update <= 0 or tasks_per_update > len(task_ids):
        raise ValueError("tasks_per_update must be in the task-set range")
    if updates <= 0:
        raise ValueError("updates must be positive")

    schedules = {}
    for seed in seeds:
        order = list(task_ids)
        random.Random(seed).shuffle(order)
        rows = []
        step = max(1, tasks_per_update // 2)
        for update in range(updates):
            start = (update * step) % len(order)
            selected = [order[(start + offset) % len(order)] for offset in range(tasks_per_update)]
            rows.append({"update": update + 1, "task_ids": selected})
        counts = {task_id: 0 for task_id in task_ids}
        for row in rows:
            if len(set(row["task_ids"])) != tasks_per_update:
                raise AssertionError("schedule row contains duplicate tasks")
            for task_id in row["task_ids"]:
                counts[task_id] += 1
        if max(counts.values()) - min(counts.values()) > 1:
            raise AssertionError(f"unbalanced schedule for seed {seed}: {counts}")
        schedules[str(seed)] = rows

    return {
        "seeds": seeds,
        "updates": updates,
        "tasks_per_update": tasks_per_update,
        "rollouts_per_task": 4,
        "duplicate_task_rows": False,
        "task_exposure_min_per_seed": updates * tasks_per_update // len(task_ids),
        "task_ids": task_ids,
        "schedules": schedules,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tasks", nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seeds", nargs="+", type=int, default=[11, 23, 37, 53, 71])
    parser.add_argument("--updates", type=int, default=20)
    args = parser.parse_args()
    payload = build_schedule(args.tasks, args.seeds, updates=args.updates)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "output": str(args.output.resolve())}, sort_keys=True))


if __name__ == "__main__":
    main()
