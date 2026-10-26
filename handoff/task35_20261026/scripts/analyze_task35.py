#!/usr/bin/env python3
"""Read-only, deterministic analysis of the Task117-v12 evidence snapshot.

The script never accesses the server, loads a model, executes an environment,
or changes source evidence. It only reads the supplied JSON/JSONL snapshots
and optionally a copied trainer log, then writes derived tables to an explicit
output directory.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from typing import Any


RUN_ID = "task117-rebuild-c-v12-seed17-five-updates"
EXPECTED_COMMIT = "bfd37407f2a6e9772f55cb83cb52cbdb6796e357"
EXPECTED_STEPS = 3
EXPECTED_BATCHES = 4
TOL = 1e-8


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path.name}")
    return value


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line_no, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"{path.name}:{line_no}: expected object")
        value["_source_line"] = line_no
        rows.append(value)
    return rows


def _episode_advantage(turns: list[dict[str, Any]], context: str) -> float:
    if not turns:
        raise ValueError(f"{context}: no turns")
    values = [float(turn["episode_advantage"]) for turn in turns]
    if any(not math.isfinite(value) for value in values):
        raise ValueError(f"{context}: non-finite Episode advantage")
    if max(values) - min(values) > TOL:
        raise ValueError(f"{context}: Episode advantage changes within an Episode")
    return values[0]


def _percentile_summary(values: list[int]) -> tuple[int, float, int]:
    return min(values), float(median(values)), max(values)


def analyze(evidence_dir: Path) -> dict[str, Any]:
    provenance_path = evidence_dir / "v12_provenance.jsonl"
    turn_path = evidence_dir / "v12_turn_credit_diagnostics.jsonl"
    response_path = evidence_dir / "v12_critic_response_diagnostics.jsonl"
    events_path = evidence_dir / "v12_critic_events.jsonl"
    config_path = evidence_dir / "TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V12.json"
    manifest_path = evidence_dir / "TASK117_REBUILD_C_V12_CONFIG_MANIFEST.json"

    provenance = read_jsonl(provenance_path)
    turn_batches = read_jsonl(turn_path)
    responses = read_jsonl(response_path)
    events = read_jsonl(events_path)
    config = read_json(config_path)
    manifest = read_json(manifest_path)
    critic_beta = float(config.get("turn_credit", {}).get("critic_beta", 0.5))
    critic_z_clip = float(config.get("turn_credit", {}).get("critic_criticality_clip", 1.0))

    if len(provenance) != EXPECTED_STEPS or len(turn_batches) != EXPECTED_BATCHES:
        raise ValueError(
            f"expected {EXPECTED_STEPS} committed provenance steps and "
            f"{EXPECTED_BATCHES} credit batches; got {len(provenance)} and {len(turn_batches)}"
        )
    if manifest.get("run_id") != RUN_ID or manifest.get("execution_commit") != EXPECTED_COMMIT:
        raise ValueError("manifest is not bound to the frozen v12 run/commit")
    if config.get("task86", {}).get("execution_commit") != EXPECTED_COMMIT:
        raise ValueError("resolved config execution commit mismatch")
    if config.get("task86", {}).get("training_budget", {}).get("run_id") != RUN_ID:
        raise ValueError("resolved config run_id mismatch")

    response_by_id: dict[str, dict[str, Any]] = {}
    for row in responses:
        rid = str(row.get("rollout_id"))
        if rid in response_by_id:
            raise ValueError(f"duplicate Critic response rollout_id {rid}")
        response_by_id[rid] = row
        raw = row.get("raw_response")
        if not isinstance(raw, str):
            raise ValueError(f"Critic raw response missing for {rid}")
        if hashlib.sha256(raw.encode()).hexdigest() != row.get("response_sha256"):
            raise ValueError(f"Critic raw response hash mismatch for {rid}")

    metrics_rows: list[dict[str, Any]] = []
    turn_evidence: list[dict[str, Any]] = []
    examples: list[dict[str, Any]] = []
    update_details: list[dict[str, Any]] = []

    for batch_index, batch in enumerate(turn_batches, 1):
        if batch.get("run_id") != RUN_ID or batch.get("execution_commit") != EXPECTED_COMMIT:
            raise ValueError(f"credit batch {batch_index}: run/commit mismatch")
        batch_episodes = batch.get("episodes", [])
        if len(batch_episodes) != 16:
            raise ValueError(f"credit batch {batch_index}: expected 16 episodes")
        batch_by_id = {str(e.get("rollout_id")): e for e in batch_episodes}
        if len(batch_by_id) != len(batch_episodes):
            raise ValueError(f"credit batch {batch_index}: duplicate rollout IDs")
        if any(e.get("parse_status") != "VALID" or e.get("fallback_applied") for e in batch_episodes):
            raise ValueError(f"credit batch {batch_index}: invalid/fallback Critic row")

        committed = batch_index <= EXPECTED_STEPS
        prov_row = provenance[batch_index - 1] if committed else None
        if committed:
            if int(prov_row.get("global_step", -1)) != batch_index:
                raise ValueError(f"provenance row {batch_index}: global_step mismatch")
            prov_eps = prov_row.get("episodes", [])
            prov_by_id = {str(e.get("rollout_id")): e for e in prov_eps}
            if len(prov_by_id) != len(prov_eps) or set(prov_by_id) != set(batch_by_id):
                raise ValueError(f"step {batch_index}: provenance/Critic rollout IDs differ")
        else:
            prov_by_id = {}

        reward_values: list[float] = []
        group_rewards: dict[str, list[float]] = defaultdict(list)
        group_advantages: dict[str, list[float]] = defaultdict(list)
        episode_action_tokens: list[int] = []
        action_span_lengths: list[int] = []
        task_action_tokens: dict[str, int] = defaultdict(int)
        total_turns = total_action_tokens = 0
        nonzero_turns = nonzero_adv_action_tokens = changed_turn_tokens = 0
        score_hist: Counter[str] = Counter()
        uncertainty_values: list[float] = []
        fallback_count = 0
        failed_positive_z = failed_neutral_z = failed_negative_z = 0
        failed_positive_z_tokens = failed_neutral_z_tokens = failed_negative_z_tokens = 0
        successful_negative_z = 0

        for rollout_id, credit_ep in batch_by_id.items():
            credit_turns = credit_ep.get("turns", [])
            if len(credit_turns) != int(credit_ep.get("turn_count", -1)):
                raise ValueError(f"batch {batch_index}/{rollout_id}: turn_count mismatch")
            if not credit_turns:
                raise ValueError(f"batch {batch_index}/{rollout_id}: no turn records")
            response = response_by_id.get(rollout_id)
            if response is None or response.get("parse_status") != "VALID":
                raise ValueError(f"batch {batch_index}/{rollout_id}: raw Critic response absent/invalid")
            if len(response.get("turn_credits", [])) != len(credit_turns):
                raise ValueError(f"batch {batch_index}/{rollout_id}: response credit count mismatch")

            if committed:
                episode = prov_by_id[rollout_id]
                task_id = str(episode.get("task_id"))
                reward = float(episode["terminal_reward"])
                if reward not in (0.0, 1.0):
                    raise ValueError(f"unexpected non-binary reward {reward}")
                reward_values.append(reward)
                group_rewards[task_id].append(reward)
                pturns = episode.get("turns", [])
                if len(pturns) != len(credit_turns):
                    raise ValueError(f"step {batch_index}/{rollout_id}: provenance turn count mismatch")
                advantage = _episode_advantage(credit_turns, f"step {batch_index}/{rollout_id}")
                group_advantages[task_id].append(advantage)
            else:
                episode = None
                task_id = "NOT_STORED_IN_CREDIT_DIAGNOSTIC"
                reward = None
                advantage = _episode_advantage(credit_turns, f"batch {batch_index}/{rollout_id}")

            episode_tokens = 0
            for turn_index, credit_turn in enumerate(credit_turns):
                if int(credit_turn.get("turn_index", -1)) != turn_index:
                    raise ValueError(f"batch {batch_index}/{rollout_id}: non-contiguous turn index")
                response_turn = response["turn_credits"][turn_index]
                if int(float(response_turn["turn_index"])) != turn_index:
                    raise ValueError(f"batch {batch_index}/{rollout_id}: response turn index mismatch")
                score = float(credit_turn["credit_score"])
                uncertainty = float(credit_turn["uncertainty"])
                z_score = float(credit_turn["critic_z"])
                turn_advantage = float(credit_turn["turn_advantage"])
                action_tokens = int(credit_turn["action_token_count"])
                action_span_lengths.append(action_tokens)
                if not -1.0 <= score <= 1.0 or not 0.0 <= uncertainty <= 1.0:
                    raise ValueError(f"batch {batch_index}/{rollout_id}: score/uncertainty out of range")
                if not math.isfinite(z_score) or not math.isfinite(turn_advantage):
                    raise ValueError(f"batch {batch_index}/{rollout_id}: non-finite credit")
                if abs(z_score) > critic_z_clip + TOL:
                    raise ValueError(f"batch {batch_index}/{rollout_id}: Critic z exceeds configured clip")
                expected_turn_advantage = advantage * (1.0 + critic_beta * z_score)
                if abs(turn_advantage - expected_turn_advantage) > 1e-6:
                    raise ValueError(
                        f"batch {batch_index}/{rollout_id}/{turn_index}: Turn advantage does not match "
                        "the frozen Episode × (1 + beta × Critic-z) formula"
                    )
                if committed:
                    pturn = pturns[turn_index]
                    if pturn.get("sampled_action_token_ids_sha256") != credit_turn.get("sampled_action_token_ids_sha256"):
                        raise ValueError(f"step {batch_index}/{rollout_id}/{turn_index}: action-token SHA mismatch")
                    if int(pturn.get("sampled_action_token_count", -1)) != action_tokens:
                        raise ValueError(f"step {batch_index}/{rollout_id}/{turn_index}: action-token count mismatch")
                    if abs(float(pturn.get("critic_score")) - score) > TOL:
                        raise ValueError(f"step {batch_index}/{rollout_id}/{turn_index}: Critic score mismatch")
                    task_action_tokens[task_id] += action_tokens
                episode_tokens += action_tokens
                total_turns += 1
                total_action_tokens += action_tokens
                score_hist[f"{score:g}"] += 1
                uncertainty_values.append(uncertainty)
                fallback_count += int(bool(credit_turn.get("fallback_applied")))
                if abs(turn_advantage) > TOL:
                    nonzero_turns += 1
                    nonzero_adv_action_tokens += action_tokens
                if abs(turn_advantage - advantage) > TOL:
                    changed_turn_tokens += action_tokens
                if committed and reward == 0.0 and advantage < -TOL and z_score > TOL:
                    if score > TOL:
                        failed_positive_z += 1
                        failed_positive_z_tokens += action_tokens
                    elif abs(score) <= TOL:
                        failed_neutral_z += 1
                        failed_neutral_z_tokens += action_tokens
                    else:
                        failed_negative_z += 1
                        failed_negative_z_tokens += action_tokens
                if committed and reward == 1.0 and advantage > TOL and z_score < -TOL:
                    successful_negative_z += 1

                turn_evidence.append({
                    "schema": "task35_turn_span_credit_evidence_v1",
                    "update_or_attempt": batch_index,
                    "optimizer_update_committed": committed,
                    "rollout_id": rollout_id,
                    "task_id": task_id,
                    "episode_reward": reward,
                    "episode_reward_row_status": "OBSERVED" if committed else "NOT_STORED_ROW_LEVEL",
                    "turn_index": turn_index,
                    "action_token_count": action_tokens,
                    "sampled_action_token_ids_sha256": credit_turn.get("sampled_action_token_ids_sha256"),
                    "critic_score": score,
                    "critic_uncertainty": uncertainty,
                    "critic_group_z": z_score,
                    "episode_advantage": advantage,
                    "turn_advantage": turn_advantage,
                    "critic_fallback": bool(credit_turn.get("fallback_applied")),
                    "per_token_logprob_and_weight_values": "NOT_SAVED",
                    "decoded_action_text_and_token_classes": "NOT_SAVED",
                    "prompt_and_observation_text": "NOT_SAVED",
                    "critic_response_sha256": response.get("response_sha256"),
                    "critic_parse_status": response.get("parse_status"),
                    "critic_stop_reason": response.get("stop_reason"),
                })

            episode_action_tokens.append(episode_tokens)
            if committed:
                for pturn, cturn in zip(pturns, credit_turns):
                    if int(pturn["turn_index"]) != int(cturn["turn_index"]):
                        raise ValueError(f"step {batch_index}/{rollout_id}: turn join mismatch")

        for rid, response in response_by_id.items():
            if batch_index == 1 and response.get("run_id") == RUN_ID:
                pass
        if committed:
            group_sizes = [len(v) for v in group_rewards.values()]
            if len(group_rewards) != 4 or any(size != 4 for size in group_sizes):
                raise ValueError(f"step {batch_index}: expected four groups of four Episodes")
            mixed = sum(len(set(values)) > 1 for values in group_rewards.values())
            uniform = len(group_rewards) - mixed
            nonzero_episodes = sum(abs(a) > TOL for values in group_advantages.values() for a in values)
            if len(reward_values) != 16:
                raise ValueError(f"step {batch_index}: expected 16 saved Episode rewards")
            reward_mean = sum(reward_values) / len(reward_values)
            reward_variance = sum((v - reward_mean) ** 2 for v in reward_values) / len(reward_values)
            group_pattern = ";".join(
                f"{task}:{''.join(str(int(v)) for v in values)}"
                for task, values in group_rewards.items()
            )
            top_quartile_n = max(1, math.ceil(len(episode_action_tokens) / 4))
            top_quartile_share = sum(sorted(episode_action_tokens, reverse=True)[:top_quartile_n]) / total_action_tokens
            token_share_by_task = {k: v / total_action_tokens for k, v in task_action_tokens.items()}
            longest_turn = max(
                int(t["sampled_action_token_count"])
                for ep in prov_row["episodes"] for t in ep["turns"]
            )
            reward_source = "v12_provenance.jsonl terminal_reward fields"
            group_source = "v12_provenance.jsonl task_id/group_id and terminal_reward fields"
            optimizer_update = True
        else:
            # The fourth attempted batch has no provenance rows because it was
            # rejected before the training data conversion/write boundary.
            # The accepted Phase-A closeout and trainer log record avg_raw_rewards=0.0
            # over 16 sequences; individual reward rows are intentionally not fabricated.
            if any(abs(_episode_advantage(e["turns"], f"batch4/{e.get('rollout_id')}")) > TOL for e in batch_episodes):
                raise ValueError("fourth attempted batch unexpectedly contains nonzero Episode advantage")
            reward_mean = 0.0
            reward_variance = 0.0
            mixed = 0
            uniform = 4
            nonzero_episodes = 0
            group_pattern = "all_zero_reward_groups=4 (aggregate evidence; per-Episode reward rows unavailable)"
            top_quartile_n = max(1, math.ceil(len(episode_action_tokens) / 4))
            top_quartile_share = sum(sorted(episode_action_tokens, reverse=True)[:top_quartile_n]) / total_action_tokens
            token_share_by_task = {}
            longest_turn = max(int(t["action_token_count"]) for ep in batch_episodes for t in ep["turns"])
            reward_source = "trainer log avg_raw_rewards=0.0 over 16 sequences; Issue #26 Phase-A closeout"
            group_source = "frozen update-4 task schedule + aggregate all-zero reward closeout"
            optimizer_update = False

        min_ep, median_ep, max_ep = _percentile_summary(episode_action_tokens)
        metric_row = {
            "update_or_attempt": batch_index,
            "episodes": len(batch_episodes),
            "optimizer_update_committed": optimizer_update,
            "reward_successes": int(sum(reward_values)) if committed else "NA_ROW_LEVEL",
            "reward_failures": int(len(reward_values) - sum(reward_values)) if committed else "NA_ROW_LEVEL",
            "reward_mean": round(reward_mean, 8),
            "reward_variance_population": round(reward_variance, 8),
            "reward_rows_saved": len(reward_values),
            "reward_evidence_source": reward_source,
            "four_episode_groups": 4,
            "mixed_reward_groups": mixed,
            "uniform_reward_groups": uniform,
            "group_reward_pattern": group_pattern,
            "nonzero_episode_advantages": nonzero_episodes,
            "turn_records": total_turns,
            "nonzero_turn_advantages": nonzero_turns,
            "changed_vs_episode_advantage_action_tokens": changed_turn_tokens,
            "changed_vs_episode_advantage_action_token_fraction": round(changed_turn_tokens / max(1, total_action_tokens), 8),
            "nonzero_advantage_action_tokens": nonzero_adv_action_tokens,
            "nonzero_advantage_action_token_fraction": round(nonzero_adv_action_tokens / max(1, total_action_tokens), 8),
            "total_action_tokens": total_action_tokens,
            "critic_valid_episodes": len(batch_episodes),
            "critic_fallback_episodes": sum(bool(e.get("fallback_applied")) for e in batch_episodes),
            "critic_score_histogram_by_turn": json.dumps(dict(score_hist), sort_keys=True),
            "uncertainty_mean": round(sum(uncertainty_values) / len(uncertainty_values), 8),
            "uncertainty_used_in_advantage_formula": False,
            "episode_action_tokens_min": min_ep,
            "episode_action_tokens_median": median_ep,
            "episode_action_tokens_max": max_ep,
            "top_quartile_episode_action_token_share": round(top_quartile_share, 8) if top_quartile_share is not None else "NA_NO_PROVENANCE_JOIN",
            "longest_action_span_tokens": longest_turn,
            "action_span_tokens_min": min(action_span_lengths),
            "action_span_tokens_median": float(median(action_span_lengths)),
            "action_span_tokens_max": max(action_span_lengths),
            "top_quartile_turn_action_token_share": round(
                sum(sorted(action_span_lengths, reverse=True)[: max(1, math.ceil(len(action_span_lengths) / 4))])
                / total_action_tokens,
                8,
            ),
            "task_action_token_share": json.dumps(token_share_by_task, sort_keys=True),
            "failed_negative_advantage_positive_score_positive_z_turns": failed_positive_z,
            "failed_negative_advantage_positive_score_positive_z_action_tokens": failed_positive_z_tokens,
            "failed_negative_advantage_neutral_score_positive_z_turns": failed_neutral_z,
            "failed_negative_advantage_neutral_score_positive_z_action_tokens": failed_neutral_z_tokens,
            "failed_negative_advantage_negative_score_positive_z_turns": failed_negative_z,
            "failed_negative_advantage_negative_score_positive_z_action_tokens": failed_negative_z_tokens,
            "successful_positive_advantage_negative_z_turns": successful_negative_z,
            "source_provenance_jsonl_line": prov_row["_source_line"] if committed else "NO_ROW",
            "source_turn_credit_jsonl_line": batch["_source_line"],
            "critic_prompt_truncation_rate": "NOT_OBSERVABLE_PROMPT_NOT_SAVED",
            "token_level_rlsd_distribution": "NOT_SAVED",
            "group_metadata_source": group_source,
        }
        metrics_rows.append(metric_row)
        update_details.append({
            "update_or_attempt": batch_index,
            "rollout_count": len(batch_episodes),
            "rewards": reward_values if committed else None,
            "reward_source": reward_source,
            "group_rewards": dict(group_rewards) if committed else None,
            "episode_advantages": {
                rid: _episode_advantage(e["turns"], f"batch{batch_index}/{rid}")
                for rid, e in batch_by_id.items()
            },
            "score_histogram": dict(score_hist),
            "action_token_count": total_action_tokens,
            "nonzero_advantage_action_token_count": nonzero_adv_action_tokens,
            "turn_credit_changed_action_token_count": changed_turn_tokens,
            "failed_positive_score_positive_z_turns": failed_positive_z,
            "failed_neutral_score_positive_z_turns": failed_neutral_z,
            "success_positive_advantage_negative_z_turns": successful_negative_z,
        })

        # Examples are selected only from stored numerical evidence; no action
        # text or causal/semantic label is inferred.
        if committed:
            for ep in prov_row["episodes"]:
                d_ep = batch_by_id[str(ep["rollout_id"])]
                adv = _episode_advantage(d_ep["turns"], f"example/{ep['rollout_id']}")
                for t in d_ep["turns"]:
                    if ep["terminal_reward"] == 0.0 and adv < -TOL and float(t["credit_score"]) == 0.0 and float(t["critic_z"]) > TOL:
                        examples.append({
                            "update": batch_index,
                            "rollout_id": ep["rollout_id"],
                            "task_id": ep["task_id"],
                            "episode_reward": ep["terminal_reward"],
                            "episode_advantage": adv,
                            "turn_index": int(t["turn_index"]),
                            "critic_score": float(t["credit_score"]),
                            "critic_uncertainty": float(t["uncertainty"]),
                            "critic_group_z": float(t["critic_z"]),
                            "turn_advantage": float(t["turn_advantage"]),
                            "action_token_count": int(t["action_token_count"]),
                            "sampled_action_token_ids_sha256": t["sampled_action_token_ids_sha256"],
                            "critic_response_sha256": response_by_id[ep["rollout_id"]]["response_sha256"],
                        })
                        if len(examples) >= 6:
                            break
                if len(examples) >= 6:
                    break

    total_u123 = {
        "episodes": sum(int(row["episodes"]) for row in metrics_rows[:3]),
        "successes": sum(int(row["reward_successes"]) for row in metrics_rows[:3]),
        "turns": sum(int(row["turn_records"]) for row in metrics_rows[:3]),
        "action_tokens": sum(int(row["total_action_tokens"]) for row in metrics_rows[:3]),
        "nonzero_turn_advantage_tokens": sum(int(row["nonzero_advantage_action_tokens"]) for row in metrics_rows[:3]),
        "changed_turn_advantage_tokens": sum(int(row["changed_vs_episode_advantage_action_tokens"]) for row in metrics_rows[:3]),
        "nonzero_turn_advantages": sum(int(row["nonzero_turn_advantages"]) for row in metrics_rows[:3]),
        "nonzero_episode_advantages": sum(int(row["nonzero_episode_advantages"]) for row in metrics_rows[:3]),
        "critic_valid_episodes": sum(int(row["critic_valid_episodes"]) for row in metrics_rows[:3]),
        "critic_fallback_episodes": sum(int(row["critic_fallback_episodes"]) for row in metrics_rows[:3]),
    }
    total_u123["nonzero_advantage_action_token_fraction"] = total_u123["nonzero_turn_advantage_tokens"] / total_u123["action_tokens"]
    total_u123["changed_turn_advantage_action_token_fraction"] = total_u123["changed_turn_advantage_tokens"] / total_u123["action_tokens"]
    event_counts = Counter((str(e.get("status")), str(e.get("schema"))) for e in events)
    sources = {
        path.name: {"sha256": sha256_file(path), "bytes": path.stat().st_size}
        for path in sorted(evidence_dir.iterdir()) if path.is_file()
    }
    return {
        "schema": "task35_c3_analysis_v1",
        "run_id": RUN_ID,
        "execution_commit": EXPECTED_COMMIT,
        "metrics_rows": metrics_rows,
        "turn_evidence": turn_evidence,
        "critic_semantic_numeric_examples": examples,
        "update_details": update_details,
        "u1_to_u3_total": total_u123,
        "critic_event_status_counts": {f"{a}|{b}": n for (a, b), n in sorted(event_counts.items())},
        "critic_response_count": len(responses),
        "critic_response_all_stop_and_valid": all(r.get("stop_reason") == "stop" and r.get("parse_status") == "VALID" for r in responses),
        "critic_prompt": {
            "task_chars_cap": 4000,
            "action_chars_cap_per_turn": 2400,
            "observations_chars_cap_per_turn_after_join": 2400,
            "verifier_feedback_in_prompt": "only terminal numeric reward; no verifier text field",
            "per_record_prompt_or_truncation_count_saved": False,
        },
        "rlsd_config": {
            "critic_beta": critic_beta,
            "critic_criticality_clip": critic_z_clip,
            "lambda": float(config["trainer"].get("terminal_rlsd", {}).get("lambda", 0.5)),
            "reweight_clip_range": float(config["trainer"].get("terminal_rlsd", {}).get("reweight_clip_range", 0.2)),
            "loss_reduction": config["trainer"]["algorithm"]["loss_reduction"],
            "kl_loss_coef": config["trainer"]["algorithm"]["kl_loss_coef"],
            "use_kl_estimator_k3": config["trainer"]["algorithm"]["use_kl_estimator_k3"],
            "sampling_max_generate_length": config["generator"]["sampling_params"]["max_generate_length"],
            "critic_max_output_tokens": config["turn_credit"]["critic_max_output_tokens"],
            "critic_invalid_ratio_limit": config["turn_credit"]["max_critic_invalid_ratio"],
        },
        "source_snapshot_hashes": sources,
    }


def extract_trainer_log(log_path: Path) -> dict[str, Any]:
    """Extract logged update metrics without copying the full trainer log."""
    lines = log_path.read_text(errors="replace").split("\n")
    markers: list[tuple[int, int]] = []
    for line_no, line in enumerate(lines, 1):
        match = re.search(r"utils\.tracking:log:\d+ - Step ([1-5]):", line)
        if match:
            markers.append((int(match.group(1)), line_no))
    steps = {}
    wanted = (
        "policy/policy_update_steps",
        "policy/raw_grad_norm",
        "policy/terminal_rlsd/effective_weight_changed_ratio",
        "policy/terminal_rlsd/effective_advantage_changed_ratio",
        "policy/terminal_rlsd/action_token_ratio",
        "policy/terminal_rlsd/delta_mean",
        "policy/terminal_rlsd/delta_abs_mean",
        "policy/terminal_rlsd/delta_nonzero_ratio",
        "policy/terminal_rlsd/clip_low_ratio",
        "policy/terminal_rlsd/clip_high_ratio",
        "policy/terminal_rlsd/weight_mean",
        "policy/terminal_rlsd/reweighted_adv_mean",
        "policy/terminal_rlsd/reweighted_adv_abs_mean",
        "policy/terminal_rlsd/teacher_forward_time",
        "turn_credit/action_token_count",
        "turn_credit/changed_action_token_fraction",
        "turn_credit/nonzero_turn_variation",
        "turn_credit/critic_fallback_count",
    )
    candidates: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for marker_index, (step, start) in enumerate(markers):
        end = markers[marker_index + 1][1] if marker_index + 1 < len(markers) else len(lines) + 1
        values: dict[str, Any] = {}
        for line_no in range(start, end):
            line = lines[line_no - 1]
            for key in wanted:
                if key in line:
                    match = re.search(r"['\"]" + re.escape(key) + r"['\"]\s*:\s*['\"]?([-+0-9.eE]+)", line)
                    if match:
                        raw = match.group(1)
                        values[key] = float(raw) if "." in raw or "e" in raw.lower() else int(raw)
        candidates[step].append({"source_physical_line": start, "metrics": values})

    for step, blocks in candidates.items():
        # SkyRL emits more than one tracking block with the same global Step
        # number (for example, policy metrics and checkpoint timing). Select
        # the block carrying the actual policy update metrics, not the later
        # timing-only block.
        steps[str(step)] = max(
            blocks,
            key=lambda block: (
                int("policy/policy_update_steps" in block["metrics"]),
                len(block["metrics"]),
                block["source_physical_line"],
            ),
        )

    zero_batch = []
    for line_no, line in enumerate(lines, 1):
        if "avg_raw_rewards: 0.0" in line:
            zero_batch.append({"source_physical_line": line_no, "excerpt": line.strip()})
    update_metrics_missing = [step for step in (1, 2, 3) if str(step) not in steps]
    if update_metrics_missing:
        raise ValueError(f"trainer log missing update metrics for steps {update_metrics_missing}")
    return {
        "schema": "task35_trainer_log_metric_extract_v1",
        "source_path": str(log_path),
        "source_sha256": sha256_file(log_path),
        "physical_line_numbering": "split on LF; 1-based",
        "committed_updates": steps,
        "zero_reward_batch_log_entries": zero_batch,
        "note": "weight_mean is the raw pre-clamp exp(sign(A)*delta) diagnostic; it is not the clipped/interpolated effective weight.",
    }


def write_outputs(result: dict[str, Any], output_dir: Path, log_extract: dict[str, Any] | None = None) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "C3_UPDATE_GROUP_METRICS.csv"
    rows = result["metrics_rows"]
    metric_map = {
        "logged_optimizer_steps": "policy/policy_update_steps",
        "logged_raw_grad_norm": "policy/raw_grad_norm",
        "rlsd_effective_weight_changed_ratio_log": "policy/terminal_rlsd/effective_weight_changed_ratio",
        "rlsd_effective_advantage_changed_ratio_log": "policy/terminal_rlsd/effective_advantage_changed_ratio",
        "rlsd_action_token_ratio_log": "policy/terminal_rlsd/action_token_ratio",
        "rlsd_delta_mean_log": "policy/terminal_rlsd/delta_mean",
        "rlsd_delta_abs_mean_log": "policy/terminal_rlsd/delta_abs_mean",
        "rlsd_delta_nonzero_ratio_log": "policy/terminal_rlsd/delta_nonzero_ratio",
        "rlsd_raw_weight_clip_low_ratio_log": "policy/terminal_rlsd/clip_low_ratio",
        "rlsd_raw_weight_clip_high_ratio_log": "policy/terminal_rlsd/clip_high_ratio",
        "rlsd_raw_preclip_weight_mean_log": "policy/terminal_rlsd/weight_mean",
        "rlsd_reweighted_advantage_mean_log": "policy/terminal_rlsd/reweighted_adv_mean",
        "rlsd_reweighted_advantage_abs_mean_log": "policy/terminal_rlsd/reweighted_adv_abs_mean",
        "teacher_forward_seconds_log": "policy/terminal_rlsd/teacher_forward_time",
        "trainer_log_action_tokens": "turn_credit/action_token_count",
        "trainer_log_changed_turn_token_fraction": "turn_credit/changed_action_token_fraction",
        "trainer_log_critic_fallback_count": "turn_credit/critic_fallback_count",
    }
    for row in rows:
        update = str(row["update_or_attempt"])
        extracted = (log_extract or {}).get("committed_updates", {}).get(update, {}).get("metrics", {})
        for output_key, source_key in metric_map.items():
            row[output_key] = extracted.get(source_key, "NOT_RUN" if not row["optimizer_update_committed"] else "NOT_LOGGED")
        row["trainer_log_metric_block_line"] = (log_extract or {}).get("committed_updates", {}).get(update, {}).get("source_physical_line", "NO_UPDATE_BLOCK")
        row["trainer_log_source_sha256"] = (log_extract or {}).get("source_sha256", "NOT_SUPPLIED")
    with csv_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    jsonl_path = output_dir / "C3_TOKEN_CREDIT_EVIDENCE.jsonl"
    with jsonl_path.open("w") as handle:
        for row in result["turn_evidence"]:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
    (output_dir / "C3_ANALYSIS_SUMMARY.json").write_text(json.dumps({k: v for k, v in result.items() if k not in {"metrics_rows", "turn_evidence"}}, indent=2, sort_keys=True) + "\n")
    if log_extract is not None:
        (output_dir / "trainer_metrics_extract.json").write_text(json.dumps(log_extract, indent=2, sort_keys=True) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--trainer-log", type=Path)
    args = parser.parse_args()
    result = analyze(args.evidence_dir)
    log_extract = extract_trainer_log(args.trainer_log) if args.trainer_log else None
    write_outputs(result, args.output_dir, log_extract)
    print(json.dumps({"status": "PASS", "u1_to_u3_total": result["u1_to_u3_total"], "outputs": str(args.output_dir)}, sort_keys=True))


if __name__ == "__main__":
    main()
