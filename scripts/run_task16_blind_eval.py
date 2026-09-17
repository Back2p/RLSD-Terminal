#!/usr/bin/env python3
"""Run one frozen Task-16 student-only blind evaluation checkpoint.

This wrapper reuses the already-frozen Task-14/Task-15 evaluator implementation
but enforces the Task-16 shape: six identity-reserved blind tasks, four frozen
evaluation seeds, and 24 trajectories per final checkpoint. It does not import
the training path, teacher, critic, or optimizer.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from run_turn_credit_pilot_eval import prepare_eval_view, run_checkpoint


EVAL_SEEDS = (211, 223, 227, 229)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--canonical-model", type=Path, required=True)
    parser.add_argument("--eval-view", type=Path, required=True)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--task", dest="tasks", action="append", required=True)
    parser.add_argument("--eval-seed", dest="eval_seeds", action="append", type=int)
    parser.add_argument("--label", required=True)
    parser.add_argument("--ray-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    eval_seeds = tuple(args.eval_seeds or EVAL_SEEDS)
    if len(args.tasks) != 6 or len(eval_seeds) != 4:
        raise ValueError("Task-16 evaluation requires six blind tasks and four fixed evaluation seeds")
    for task_id in args.tasks:
        task_dir = args.task_root / task_id
        if not (task_dir / "container.sif").is_file():
            raise FileNotFoundError(task_dir / "container.sif")

    view_manifest = prepare_eval_view(args.canonical_model, args.eval_view)
    started = time.time()
    rows = run_checkpoint(
        model_path=args.eval_view,
        task_root=args.task_root,
        task_ids=args.tasks,
        eval_seeds=list(eval_seeds),
        ray_root=args.ray_root,
    )
    if len(rows) != 24:
        raise RuntimeError(f"Task-16 evaluation requires 24 trajectories, got {len(rows)}")

    by_task = {
        task_id: {
            "n": sum(row["task_id"] == task_id for row in rows),
            "successes": sum(row["task_id"] == task_id and row["reward"] > 0 for row in rows),
        }
        for task_id in args.tasks
    }
    for value in by_task.values():
        value["success_rate"] = value["successes"] / value["n"]
    result = {
        "schema_version": 1,
        "status": "PASS",
        "label": args.label,
        "canonical_model": str(args.canonical_model.resolve()),
        "eval_view": str(args.eval_view.resolve()),
        "eval_seeds": list(eval_seeds),
        "tasks": args.tasks,
        "trajectories": len(rows),
        "optimizer_updates": 0,
        "critic_used": False,
        "oracle_used": False,
        "by_task": by_task,
        "task_averaged_success_rate": sum(value["success_rate"] for value in by_task.values()) / len(by_task),
        "rows": rows,
        "view_manifest": view_manifest,
        "wall_clock_seconds": time.time() - started,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "label": args.label, "trajectories": len(rows)}, sort_keys=True))


if __name__ == "__main__":
    main()
