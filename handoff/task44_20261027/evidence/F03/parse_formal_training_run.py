#!/usr/bin/env python3
"""Parse bounded SkyRL console output and dumped batches for one formal run."""

from __future__ import annotations

import argparse
import ast
import json
import math
import re
from pathlib import Path
from typing import Any


ANSI = re.compile(r"\x1b\[[0-9;]*m")
REWARD = re.compile(r"reward/avg_pass_at_4:\s*([-+0-9.eE]+),\s*reward/avg_raw_reward:\s*([-+0-9.eE]+)")
AVG_REWARD = re.compile(r"avg_raw_rewards:\s*([-+0-9.eE]+)")
STEP = re.compile(r"'trainer/global_step':\s*(\d+)")
STEP_TIME = re.compile(r"Finished: 'step', time cost:\s*([-+0-9.eE]+)s")


def clean(line: str) -> str:
    return ANSI.sub("", line)


def parse_metric_dict(line: str) -> dict[str, Any] | None:
    start = line.find("{'policy_loss'")
    if start < 0:
        return None
    end = line.rfind("}")
    if end <= start:
        return None
    try:
        value = ast.literal_eval(line[start : end + 1])
    except (SyntaxError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def batch_signal(path: Path) -> dict[str, Any]:
    import pickle

    with path.open("rb") as handle:
        batch = pickle.load(handle)
    advantages = batch["advantages"]
    response_mask = batch["response_mask"].bool()
    if advantages.shape[0] != 16 or advantages.shape != response_mask.shape:
        raise ValueError(f"unexpected formal batch geometry in {path}")
    row_abs = []
    for row, mask in zip(advantages, response_mask):
        selected = row[mask]
        row_abs.append(float(selected.abs().sum().item()))
    groups = [row_abs[index : index + 4] for index in range(0, 16, 4)]
    homogeneous = sum(all(value <= 1e-7 for value in group) for group in groups) / len(groups)
    metadata_metrics = (batch.metadata or {}).get("metrics", {})
    return {
        "homogeneous_group_fraction": homogeneous,
        "raw_advantage_mean": metadata_metrics.get("avg_advantages"),
        "raw_advantage_abs_mean": metadata_metrics.get("avg_advantages_abs"),
        "batch_path": str(path),
    }


def finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(float(value))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--dump-dir", type=Path, required=True)
    parser.add_argument("--condition", choices=("baseline", "rlsd"), required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--gpu-log", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    rewards: list[tuple[float, float]] = []
    avg_rewards: list[float] = []
    policy_metrics: list[dict[str, Any]] = []
    steps: list[int] = []
    step_times: list[float] = []
    for raw_line in args.log.read_text(encoding="utf-8", errors="replace").splitlines():
        line = clean(raw_line)
        match = REWARD.search(line)
        if match:
            rewards.append((float(match.group(1)), float(match.group(2))))
        match = AVG_REWARD.search(line)
        if match:
            avg_rewards.append(float(match.group(1)))
        match = STEP.search(line)
        if match:
            steps.append(int(match.group(1)))
        match = STEP_TIME.search(line)
        if match:
            step_times.append(float(match.group(1)))
        metric = parse_metric_dict(line)
        if metric is not None:
            policy_metrics.append(metric)

    if "Training done!" not in args.log.read_text(encoding="utf-8", errors="replace"):
        raise RuntimeError(f"training did not finish: {args.log}")
    if len(rewards) != 20 or len(policy_metrics) != 20 or len(steps) != 20:
        raise RuntimeError(
            f"expected 20 updates, got reward={len(rewards)} metrics={len(policy_metrics)} steps={len(steps)}"
        )
    if steps != list(range(1, 21)):
        raise RuntimeError(f"unexpected global steps: {steps}")
    if len(avg_rewards) != 20:
        raise RuntimeError(f"expected 20 avg_raw_rewards records, got {len(avg_rewards)}")

    updates = []
    for index, (policy, (pass_at_4, reward)) in enumerate(zip(policy_metrics, rewards)):
        row: dict[str, Any] = {
            "step": index + 1,
            "reward": reward,
            "pass_at_4": pass_at_4,
            "raw_advantage_mean": None,
            "raw_advantage_abs_mean": None,
        }
        row.update({key: value for key, value in policy.items() if key != "policy_lr"})
        updates.append(row)

    signals = []
    for step in range(1, 21):
        path = args.dump_dir / f"global_step_{step}_training_input.pkl"
        if not path.is_file():
            raise FileNotFoundError(path)
        signals.append(batch_signal(path))
        updates[step - 1].update(
            {
                "homogeneous_group_fraction": signals[-1]["homogeneous_group_fraction"],
                "raw_advantage_mean": signals[-1]["raw_advantage_mean"],
                "raw_advantage_abs_mean": signals[-1]["raw_advantage_abs_mean"],
            }
        )

    all_numeric = [value for row in updates for value in row.values() if isinstance(value, (int, float))]
    if not all(finite_number(value) for value in all_numeric):
        raise RuntimeError("non-finite training metric detected")

    grad_norms = [row.get("raw_grad_norm") for row in updates]
    peak_gpu_memory_mib = None
    if args.gpu_log and args.gpu_log.is_file():
        values: list[float] = []
        for raw_line in args.gpu_log.read_text(encoding="utf-8", errors="replace").splitlines():
            fields = [field.strip() for field in raw_line.split(",")]
            if len(fields) >= 4:
                try:
                    values.append(float(fields[2]))
                except ValueError:
                    continue
        if values:
            peak_gpu_memory_mib = max(values)
    result = {
        "method": args.condition,
        "seed": args.seed,
        "training_complete": True,
        "training_updates": updates,
        "homogeneous_group_fraction": sum(row["homogeneous_group_fraction"] for row in updates) / 20,
        "nonzero_gradient_update_fraction": sum(
            finite_number(value) and abs(float(value)) > 0.0 for value in grad_norms
        )
        / 20,
        "wall_clock_s": sum(step_times) if len(step_times) == 20 else None,
        "step_time_records": len(step_times),
        "peak_gpu_memory_mib": peak_gpu_memory_mib,
        "rlsd_diagnostics": {
            key: [row.get(key) for row in updates]
            for key in (
                "terminal_rlsd/delta_mean",
                "terminal_rlsd/delta_abs_mean",
                "terminal_rlsd/weight_mean",
                "terminal_rlsd/clip_low_ratio",
                "terminal_rlsd/clip_high_ratio",
                "terminal_rlsd/reweighted_adv_mean",
                "terminal_rlsd/reweighted_adv_abs_mean",
                "terminal_rlsd/action_token_ratio",
                "terminal_rlsd/missing_oracle_ratio",
                "terminal_rlsd/teacher_forward_time",
            )
            if args.condition == "rlsd"
        },
        "checkpoint_export_expected": True,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "method": args.condition, "seed": args.seed, "updates": 20}, sort_keys=True))


if __name__ == "__main__":
    main()
