#!/usr/bin/env python3
"""Pre-registered paired analysis for the formal Terminal-RLSD experiment.

The input schema is deliberately small and can be exercised with mock data
before any formal result exists.  The bootstrap resamples training seeds and,
within each sampled seed, held-out tasks.  Baseline/RLSD cells are always
resampled together.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
from pathlib import Path
from typing import Any, Mapping, Sequence


def _score(value: Any) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, Mapping):
        raise TypeError(f"task result must be numeric or a mapping, got {type(value)!r}")
    if "success_rate" in value:
        return float(value["success_rate"])
    successes = value.get("successes")
    trials = value.get("trials")
    if successes is None or trials in (None, 0):
        raise ValueError("task result needs success_rate or successes/trials")
    return float(successes) / float(trials)


def task_averaged_success(task_results: Mapping[str, Any]) -> float:
    """Average per-task success rates with equal task weight."""
    if not task_results:
        raise ValueError("held-out task result is empty")
    return statistics.fmean(_score(value) for value in task_results.values())


def primary_scores(runs: Sequence[Mapping[str, Any]], method: str) -> dict[int, float]:
    selected = [run for run in runs if run.get("method") == method]
    scores: dict[int, float] = {}
    for run in selected:
        seed = int(run["seed"])
        if seed in scores:
            raise ValueError(f"duplicate {method} run for seed {seed}")
        scores[seed] = task_averaged_success(run["heldout_tasks"])
    return dict(sorted(scores.items()))


def paired_seed_task_differences(
    runs: Sequence[Mapping[str, Any]],
    baseline_method: str = "baseline",
    rlsd_method: str = "rlsd",
) -> dict[int, dict[str, float]]:
    baseline = {int(run["seed"]): run for run in runs if run.get("method") == baseline_method}
    rlsd = {int(run["seed"]): run for run in runs if run.get("method") == rlsd_method}
    if set(baseline) != set(rlsd):
        raise ValueError("baseline/RLSD seed sets are not identical")
    differences: dict[int, dict[str, float]] = {}
    for seed in sorted(baseline):
        base_tasks = baseline[seed]["heldout_tasks"]
        rlsd_tasks = rlsd[seed]["heldout_tasks"]
        if set(base_tasks) != set(rlsd_tasks):
            raise ValueError(f"held-out task sets differ for seed {seed}")
        differences[seed] = {
            task_id: _score(rlsd_tasks[task_id]) - _score(base_tasks[task_id])
            for task_id in sorted(base_tasks)
        }
    return differences


def paired_hierarchical_bootstrap(
    differences: Mapping[int, Mapping[str, float]],
    iterations: int = 10_000,
    seed: int = 20260915,
) -> tuple[float, float]:
    """Return a percentile 95% interval, resampling seed then task within seed."""
    if not differences or iterations < 1:
        raise ValueError("bootstrap needs non-empty differences and positive iterations")
    rng = random.Random(seed)
    seeds = sorted(differences)
    estimates = []
    for _ in range(iterations):
        sampled_seed_means = []
        for seed_id in (rng.choice(seeds) for _ in seeds):
            task_diffs = list(differences[seed_id].values())
            sampled = [rng.choice(task_diffs) for _ in task_diffs]
            sampled_seed_means.append(statistics.fmean(sampled))
        estimates.append(statistics.fmean(sampled_seed_means))
    estimates.sort()
    low = estimates[int(0.025 * (len(estimates) - 1))]
    high = estimates[int(0.975 * (len(estimates) - 1))]
    return low, high


def reward_auc(updates: Sequence[Mapping[str, Any]]) -> float:
    """Trapezoidal AUC over update index, using the recorded binary reward."""
    points = sorted((int(row["step"]), float(row["reward"])) for row in updates)
    if len(points) < 2:
        return 0.0 if not points else points[0][1]
    return sum((right_step - left_step) * (left_reward + right_reward) / 2 for (left_step, left_reward), (right_step, right_reward) in zip(points, points[1:]))


def analyze(payload: Mapping[str, Any], iterations: int = 10_000, bootstrap_seed: int = 20260915) -> dict[str, Any]:
    runs = payload["runs"]
    baseline = primary_scores(runs, "baseline")
    rlsd = primary_scores(runs, "rlsd")
    differences = paired_seed_task_differences(runs)
    paired = {seed: rlsd[seed] - baseline[seed] for seed in sorted(baseline)}
    interval = paired_hierarchical_bootstrap(differences, iterations, bootstrap_seed)

    training = {}
    wall_clock = {}
    for run in runs:
        method = str(run["method"])
        seed = int(run["seed"])
        updates = run.get("training_updates", [])
        training[f"{method}:{seed}"] = {
            "reward_auc": reward_auc(updates),
            "final_five_mean_reward": statistics.fmean(float(row["reward"]) for row in updates[-5:]) if updates else None,
        }
        if "wall_clock_s" in run:
            wall_clock[f"{method}:{seed}"] = float(run["wall_clock_s"])

    task_table = []
    for seed in sorted(differences):
        for task_id, difference in differences[seed].items():
            task_table.append({"seed": seed, "task_id": task_id, "rlsd_minus_baseline": difference})
    result = {
        "baseline_primary_scores": baseline,
        "rlsd_primary_scores": rlsd,
        "paired_differences": paired,
        "mean_paired_difference": statistics.fmean(paired.values()),
        "median_paired_difference": statistics.median(paired.values()),
        "paired_hierarchical_bootstrap_95ci": interval,
        "heldout_task_level_differences": task_table,
        "training_reward_auc": training,
        "wall_clock_seconds": wall_clock,
    }
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bootstrap-iterations", type=int, default=10_000)
    parser.add_argument("--bootstrap-seed", type=int, default=20260915)
    args = parser.parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    result = analyze(payload, args.bootstrap_iterations, args.bootstrap_seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
