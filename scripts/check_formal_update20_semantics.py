#!/usr/bin/env python3
"""Record the frozen update-20 and final-export semantics for completed runs."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


RUNS = (
    "baseline/seed_11",
    "rlsd/seed_11",
    "rlsd/seed_23",
    "baseline/seed_23",
    "baseline/seed_37",
    "rlsd/seed_37",
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--run",
        action="append",
        dest="runs",
        help="run path relative to --root; repeat for a subset (default: six completed runs)",
    )
    args = parser.parse_args()
    result = []
    for rel in tuple(args.runs or RUNS):
        run = args.root / rel
        metrics = json.loads((run / "metrics/training.json").read_text(encoding="utf-8"))
        updates = metrics.get("training_updates", [])
        total_policy_updates = sum(float(row.get("policy_update_steps", 0.0)) for row in updates)
        log = (run / "logs/training.log").read_text(encoding="utf-8", errors="replace")
        step20 = re.search(r"'trainer/global_step': 20", log)
        policy_train_before_step20 = bool(step20 and log.rfind("Finished: 'policy_train'", 0, step20.start()) >= 0)
        checkpoint20 = "checkpoints/global_step_20" in log
        export20 = f"exports/global_step_20/policy" in log
        result.append(
            {
                "run": rel,
                "training_complete": bool(metrics.get("training_complete")),
                "metric_update_count": len(updates),
                "last_metric_step": updates[-1].get("step") if updates else None,
                "total_policy_update_steps": total_policy_updates,
                "global_step_20_logged": bool(step20),
                "policy_train_precedes_global_step_20": policy_train_before_step20,
                "checkpoint_global_step_20_logged": checkpoint20,
                "export_global_step_20_logged": export20,
                "training_done_logged": "Training done!" in log,
                "final_export": str((run / "exports/global_step_20/policy").resolve()),
            }
        )
    if not all(
        row["training_complete"]
        and row["metric_update_count"] == 20
        and row["last_metric_step"] == 20
        and row["total_policy_update_steps"] == 20.0
        and row["global_step_20_logged"]
        and row["policy_train_precedes_global_step_20"]
        and row["checkpoint_global_step_20_logged"]
        and row["export_global_step_20_logged"]
        and row["training_done_logged"]
        for row in result
    ):
        raise RuntimeError("at least one completed run failed the update-20 semantic gate")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "runs": len(result)}))


if __name__ == "__main__":
    main()
