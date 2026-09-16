#!/usr/bin/env python3
"""Deterministic Task-14 evaluation and training-metric analysis.

The script intentionally consumes only small JSON result files and text logs;
model weights, SIFs, raw conversations, and caches are never read.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from statistics import mean


ARMS = ("baseline", "nll_turn", "hindsight")
SEEDS = (13, 29)
EVAL_SEEDS = (101, 103, 107, 109)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_log(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    rewards = [
        float(value)
        for value in re.findall(
            r"postprocess_generator_output:\d+ - reward/avg_pass_at_4: [^,]+, "
            r"reward/avg_raw_reward: ([0-9.]+)",
            text,
        )
    ]
    updates = [
        float(value)
        for value in re.findall(r"'policy/policy_update_steps': '([0-9.]+)'", text)
    ]
    gradients = [
        float(value)
        for value in re.findall(r"'policy/raw_grad_norm': '([0-9.]+)'", text)
    ]
    changed = [
        float(value)
        for value in re.findall(
            r"'turn_credit/changed_action_token_fraction': '([0-9.]+)'", text
        )
    ]
    fallback = [
        int(value)
        for value in re.findall(r"'turn_credit/critic_fallback_count': (\d+)", text)
    ]
    invalid = [
        float(value)
        for value in re.findall(
            r"'turn_credit/critic_invalid_ratio': '([0-9.]+)'", text
        )
    ]
    ownership = re.findall(
        r"'turn_credit/action_span_ownership_pass': (True|False)", text
    )
    step_seconds = [
        float(value) for value in re.findall(r"'timing/step': '([0-9.]+)'", text)
    ]
    generation_seconds = [
        float(value) for value in re.findall(r"'timing/generate': '([0-9.]+)'", text)
    ]
    return {
        "rewards": rewards,
        "reward_auc": sum(rewards),
        "final_two_update_reward": mean(rewards[-2:]) if len(rewards) >= 2 else None,
        "optimizer_updates": len(updates),
        "nonzero_gradient_updates": sum(value > 0 for value in gradients),
        "changed_action_token_fraction": changed,
        "critic_fallback_count": fallback,
        "critic_invalid_ratio": invalid,
        "action_span_ownership_all_pass": all(value == "True" for value in ownership),
        "step_seconds": step_seconds,
        "total_step_seconds": sum(step_seconds),
        "generation_seconds": generation_seconds,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval-dir", type=Path, required=True)
    parser.add_argument("--runs-dir", type=Path, required=True)
    args = parser.parse_args()

    evaluations: dict[str, dict] = {}
    for arm in ARMS:
        for seed in SEEDS:
            label = f"{arm}_seed{seed}"
            data = read_json(args.eval_dir / f"{label}.json")
            assert data["status"] == "PASS"
            assert data["trajectories"] == 16
            assert data["eval_seeds"] == list(EVAL_SEEDS)
            assert len(data["rows"]) == 16
            assert all(item["n"] == 4 for item in data["by_task"].values())
            assert data["optimizer_updates"] == 0
            assert data["critic_used"] is False
            assert data["oracle_used"] is False
            evaluations[label] = data

    scores = {
        arm: {seed: evaluations[f"{arm}_seed{seed}"]["task_averaged_success_rate"]
              for seed in SEEDS}
        for arm in ARMS
    }
    means = {arm: mean(scores[arm].values()) for arm in ARMS}
    paired_delta = {
        arm: {seed: scores[arm][seed] - scores["baseline"][seed] for seed in SEEDS}
        for arm in ("nll_turn", "hindsight")
    }

    training = {}
    for arm in ARMS:
        for seed in SEEDS:
            log_name = "training_retry2.log" if (arm, seed) == ("baseline", 13) else "training.log"
            metrics = parse_log(args.runs_dir / arm / f"seed_{seed}" / "logs" / log_name)
            assert metrics["optimizer_updates"] == 5
            assert len(metrics["rewards"]) == 5
            training[f"{arm}_seed{seed}"] = metrics

    print(json.dumps({
        "eval_seeds": list(EVAL_SEEDS),
        "scores": scores,
        "means": means,
        "paired_delta_vs_baseline": paired_delta,
        "task_scores": {
            arm: {
                task: mean(
                    evaluations[f"{arm}_seed{seed}"]["by_task"][task]["success_rate"]
                    for seed in SEEDS
                )
                for task in evaluations[f"{arm}_seed13"]["tasks"]
            }
            for arm in ARMS
        },
        "training": training,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
