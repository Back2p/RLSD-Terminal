#!/usr/bin/env python3
"""Validate and aggregate the frozen Task 11 run/evaluation artifacts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


RUNS = (
    ("baseline", 11),
    ("rlsd", 11),
    ("rlsd", 23),
    ("baseline", 23),
    ("baseline", 37),
    ("rlsd", 37),
    ("rlsd", 53),
    ("baseline", 53),
    ("baseline", 71),
    ("rlsd", 71),
)
EVAL_SEEDS = (101, 103, 107, 109, 113, 127, 131, 137)


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    runs: list[dict[str, Any]] = []
    for method, seed in RUNS:
        run_root = args.root / method / f"seed_{seed}"
        marker = run_root / "TRAINING_COMPLETE"
        metrics_path = run_root / "metrics" / "training.json"
        eval_path = args.root / "evaluation" / "raw" / f"{method}_seed_{seed}.json"
        if not marker.is_file() or not metrics_path.is_file() or not eval_path.is_file():
            raise RuntimeError(f"incomplete formal run artifacts: {method} seed {seed}")
        metrics = read_json(metrics_path)
        rows = json.loads(eval_path.read_text(encoding="utf-8"))
        if len(rows) != 64:
            raise RuntimeError(f"{eval_path} has {len(rows)} rows, expected 64")
        seen = {(row["task_id"], int(row["eval_seed"])) for row in rows}
        if len(seen) != 64 or {seed_id for _, seed_id in seen} != set(EVAL_SEEDS):
            raise RuntimeError(f"evaluation grid is not exactly 8 tasks x 8 fixed seeds: {eval_path}")
        task_ids = {task_id for task_id, _ in seen}
        if len(task_ids) != 8:
            raise RuntimeError(f"evaluation task count is not 8: {eval_path}")
        heldout_tasks: dict[str, dict[str, Any]] = {}
        for task_id in sorted(task_ids):
            task_rows = [row for row in rows if row["task_id"] == task_id]
            successes = sum(float(row["reward"]) > 0.0 for row in task_rows)
            heldout_tasks[task_id] = {
                "successes": successes,
                "trials": len(task_rows),
                "success_rate": successes / len(task_rows),
                "rewards": [float(row["reward"]) for row in task_rows],
            }
        run = {
            "method": method,
            "seed": seed,
            "heldout_tasks": heldout_tasks,
            "training_updates": metrics["training_updates"],
            "wall_clock_s": metrics.get("wall_clock_s"),
            "peak_gpu_memory_mib": metrics.get("peak_gpu_memory_mib"),
            "homogeneous_group_fraction": metrics.get("homogeneous_group_fraction"),
            "nonzero_gradient_update_fraction": metrics.get("nonzero_gradient_update_fraction"),
            "rlsd_diagnostics": metrics.get("rlsd_diagnostics", {}),
        }
        runs.append(run)

    payload = {
        "protocol_id": "formal-poc-v1",
        "training_runs": len(runs),
        "evaluation_trajectories": sum(
            sum(value["trials"] for value in run["heldout_tasks"].values()) for run in runs
        ),
        "runs": runs,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "training_runs": len(runs), "evaluation_trajectories": payload["evaluation_trajectories"]}))


if __name__ == "__main__":
    main()
