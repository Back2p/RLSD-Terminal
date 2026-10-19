#!/usr/bin/env python3
"""Read-only, CPU-only summary of the frozen Task86/88/89 TRAIN provenance.

The script deliberately reads only observation/action fields and emits aggregate
counts. It never loads a model, contacts an evaluator, writes to the input
paths, or uses terminal_reward to define a routing rule. Reward is included
only as a post-hoc descriptive outcome check for the already-frozen trigger.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable


DEFAULT_PATHS = {
    "Task86_M3_U5": "/mnt/data/ywj/task86_sft_grpo_20261018/runs/grpo_sft_m2_seed17_raychildfix_20261018/metrics/provenance.jsonl",
    "Task88_M0init_Bv3_U20": "/mnt/data/ywj/task88_grpo_20261018/runs/task88_m0_direct_grpo_u20_v3/metrics/provenance.jsonl",
    "Task89_M3_LR3e7_U5": "/mnt/data/ywj/task89_m3_lr3e7_20261019/runs/grpo_m3_lr3e7_seed17_u5/metrics/provenance.jsonl",
}

SIGNALS = {
    "parser_rejection": re.compile(
        r"Could not parse a single <command>\.\.\.</command> or <action>done</action>",
        re.IGNORECASE,
    ),
    "shell_command_not_found": re.compile(
        r"/bin/(?:ba)?sh: line \d+: .*?: command not found", re.IGNORECASE
    ),
    "permission_denied": re.compile(r"\bpermission denied\b", re.IGNORECASE),
    "invalid_action": re.compile(r"\binvalid[_ -]action\b", re.IGNORECASE),
}

RESET_OR_ENV_KEYS = {
    "environment_id",
    "env_id",
    "reset_receipt",
    "environment_reset_receipt",
}
EXIT_KEYS = {"exit_code", "return_code"}


def load_jsonl(path: str | Path) -> tuple[list[dict[str, Any]], str, int]:
    raw = Path(path).read_bytes()
    records = [json.loads(line) for line in raw.splitlines() if line.strip()]
    return records, hashlib.sha256(raw).hexdigest(), len(raw)


def _trajectories(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [trajectory for record in records for trajectory in record.get("trajectories", [])]


def _schedule_key(trajectory: dict[str, Any]) -> tuple[Any, Any, Any]:
    metadata = trajectory.get("metadata") or {}
    return (
        trajectory.get("task_id"),
        metadata.get("schedule_update"),
        metadata.get("sample_index"),
    )


def _transcript_hash(turns: list[dict[str, Any]]) -> str:
    payload = [
        (
            turn.get("action_text"),
            turn.get("environment_action_text"),
            turn.get("observation_text"),
        )
        for turn in turns
    ]
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()


def analyze_run(label: str, path: str | Path, records: list[dict[str, Any]], sha256: str, byte_count: int) -> dict[str, Any]:
    trajectories = _trajectories(records)
    reward_counts = {
        str(value): sum(trajectory.get("terminal_reward") == value for trajectory in trajectories)
        for value in (0, 1)
    }
    signals: dict[str, Any] = {}
    for signal_name, pattern in SIGNALS.items():
        matched_turns: list[tuple[dict[str, Any], int, dict[str, Any]]] = []
        for trajectory in trajectories:
            turns = trajectory.get("turns", [])
            for turn_index, turn in enumerate(turns):
                observation = str(turn.get("observation_text") or "")
                if pattern.search(observation):
                    matched_turns.append((trajectory, turn_index, turn))
        matched_ids = {trajectory.get("rollout_id") for trajectory, _, _ in matched_turns}
        matched_trajectories = [trajectory for trajectory in trajectories if trajectory.get("rollout_id") in matched_ids]
        later_action_turns = 0
        blank_execution_turns = 0
        for trajectory, turn_index, turn in matched_turns:
            if not str(turn.get("environment_action_text") or "").strip():
                blank_execution_turns += 1
            if any(
                str(later.get("environment_action_text") or "").strip()
                for later in trajectory.get("turns", [])[turn_index + 1 :]
            ):
                later_action_turns += 1
        signals[signal_name] = {
            "matched_turns": len(matched_turns),
            "matched_rollouts": len(matched_ids),
            "matched_rollout_terminal_reward_counts": {
                str(value): sum(trajectory.get("terminal_reward") == value for trajectory in matched_trajectories)
                for value in (0, 1)
            },
            "matched_turns_with_empty_environment_action": blank_execution_turns,
            "matched_turns_followed_by_later_nonempty_environment_action": later_action_turns,
        }

    turns = [turn for trajectory in trajectories for turn in trajectory.get("turns", [])]
    explicit_exit_fields = sum(any(key in turn for key in EXIT_KEYS) for turn in turns)
    explicit_environment_fields = sum(
        any(key in trajectory or key in (trajectory.get("metadata") or {}) for key in RESET_OR_ENV_KEYS)
        for trajectory in trajectories
    )
    by_key: dict[tuple[Any, Any, Any], dict[str, Any]] = {}
    for trajectory in trajectories:
        metadata = trajectory.get("metadata") or {}
        by_key[_schedule_key(trajectory)] = {
            "seed_sequence": metadata.get("rollout_sampling_seeds"),
            "reward": trajectory.get("terminal_reward"),
            "transcript_hash": _transcript_hash(trajectory.get("turns", [])),
        }

    return {
        "label": label,
        "path": str(path),
        "sha256": sha256,
        "bytes": byte_count,
        "updates": len(records),
        "global_steps": [record.get("global_step") for record in records],
        "rollouts": len(trajectories),
        "unique_rollout_ids": len({trajectory.get("rollout_id") for trajectory in trajectories}),
        "task_ids": sorted({str(trajectory.get("task_id")) for trajectory in trajectories}),
        "terminal_reward_counts_descriptive_only": reward_counts,
        "turns": len(turns),
        "signals": signals,
        "turns_with_explicit_exit_or_return_code": explicit_exit_fields,
        "trajectories_with_explicit_environment_or_reset_identity": explicit_environment_fields,
        "_by_schedule_key": by_key,
    }


def compare_runs(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    left_keys = left["_by_schedule_key"]
    right_keys = right["_by_schedule_key"]
    common = set(left_keys) & set(right_keys)
    return {
        "pair": [left["label"], right["label"]],
        "common_task_update_sample_keys": len(common),
        "identical_rollout_sampling_seed_sequences": sum(
            left_keys[key]["seed_sequence"] == right_keys[key]["seed_sequence"] for key in common
        ),
        "identical_full_action_observation_transcript_hashes": sum(
            left_keys[key]["transcript_hash"] == right_keys[key]["transcript_hash"] for key in common
        ),
        "same_terminal_reward_descriptive_only": sum(
            left_keys[key]["reward"] == right_keys[key]["reward"] for key in common
        ),
    }


def summarize(paths: dict[str, str | Path] = DEFAULT_PATHS) -> dict[str, Any]:
    runs = []
    for label, path in paths.items():
        records, digest, byte_count = load_jsonl(path)
        runs.append(analyze_run(label, path, records, digest, byte_count))
    comparisons = [compare_runs(runs[0], runs[1]), compare_runs(runs[0], runs[2]), compare_runs(runs[1], runs[2])]
    public_runs = [{key: value for key, value in run.items() if key != "_by_schedule_key"} for run in runs]
    return {
        "scope": "TRAIN provenance only; no model/GPU/evaluation; terminal reward is post-hoc descriptive only",
        "runs": public_runs,
        "schedule_aligned_comparisons": comparisons,
    }


if __name__ == "__main__":
    print(json.dumps(summarize(), ensure_ascii=False, indent=2, sort_keys=True))
