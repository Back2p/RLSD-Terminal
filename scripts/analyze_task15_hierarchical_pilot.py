#!/usr/bin/env python3
"""Precommitted Task-16 analysis contract.

The preflight mode must be run before any Task-16 evaluation trajectory.  The
analyze mode accepts only the fixed three-arm/two-seed result shape and cannot
change the endpoint or comparison set after results are visible.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean


ARMS = ("baseline", "hindsight", "hierarchical")
SEEDS = (17, 41)
PAIRWISE_COMPARISONS = (
    ("hindsight", "baseline", "hindsight_minus_grpo"),
    ("hierarchical", "hindsight", "hierarchical_minus_hindsight"),
    ("hierarchical", "baseline", "hierarchical_minus_grpo"),
)
DECISION_LABELS = (
    "PROMOTE_HIERARCHICAL",
    "PROMOTE_HINDSIGHT_ONLY",
    "NEED_MORE_DIAGNOSIS",
    "STOP_HIERARCHICAL_PIVOT",
)


def _load_results(results_dir: Path) -> dict[str, dict]:
    results: dict[str, dict] = {}
    for arm in ARMS:
        for seed in SEEDS:
            path = results_dir / f"{arm}_seed{seed}.json"
            if not path.is_file():
                raise FileNotFoundError(path)
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("status") != "PASS" or int(data.get("trajectories", 0)) <= 0:
                raise ValueError("Task-16 result must be a non-empty PASS evaluation artifact")
            if data.get("optimizer_updates") != 0 or data.get("critic_used") is not False:
                raise ValueError("Task-16 evaluation must be student-only with zero optimizer updates")
            results[f"{arm}_seed{seed}"] = data
    return results


def _analyze(results_dir: Path) -> dict:
    results = _load_results(results_dir)
    scores = {
        arm: {
            seed: float(results[f"{arm}_seed{seed}"]["task_averaged_success_rate"])
            for seed in SEEDS
        }
        for arm in ARMS
    }
    paired = {
        label: {seed: scores[left][seed] - scores[right][seed] for seed in SEEDS}
        for left, right, label in PAIRWISE_COMPARISONS
    }
    return {
        "primary_endpoint": "final_checkpoint_task_averaged_success_rate",
        "scores": scores,
        "means": {arm: mean(scores[arm].values()) for arm in ARMS},
        "paired_deltas": paired,
        "task_level_results": {
            arm: {
                task: mean(
                    results[f"{arm}_seed{seed}"]["by_task"][task]["success_rate"]
                    for seed in SEEDS
                )
                for task in results[f"{arm}_seed{SEEDS[0]}"]["tasks"]
            }
            for arm in ARMS
        },
        "training_diagnostics": {
            f"{arm}_seed{seed}": results[f"{arm}_seed{seed}"].get("training_diagnostics", {})
            for arm in ARMS
            for seed in SEEDS
        },
        "decision_labels": list(DECISION_LABELS),
        "significance_claim": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("preflight", "analyze"), required=True)
    parser.add_argument("--results-dir", type=Path, required=True)
    args = parser.parse_args()

    if args.mode == "preflight":
        existing = sorted(path.name for path in args.results_dir.glob("*.json")) if args.results_dir.exists() else []
        if existing:
            raise SystemExit(f"evaluation artifacts already exist before analyzer commit: {existing}")
        print(json.dumps({
            "status": "PASS",
            "mode": "preflight",
            "evaluation_artifacts": 0,
            "arms": list(ARMS),
            "seeds": list(SEEDS),
            "paired_comparisons": [label for _, _, label in PAIRWISE_COMPARISONS],
            "decision_labels": list(DECISION_LABELS),
        }, sort_keys=True))
        return

    print(json.dumps(_analyze(args.results_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
