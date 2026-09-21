#!/usr/bin/env python3
"""Deterministic, model-free audit of the paused Formal v2.2 screen.

The analyzer reads only sealed ledger/manifest/journal/evidence files.  It
does not start a model, execute a task, or mutate the screening artifacts.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
from pathlib import Path
from typing import Any


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"{path}:{line_no} is not a JSON object")
        rows.append(value)
    return rows


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_fingerprint(path: Path) -> dict[str, Any]:
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": sha256_file(path)}


def pct(n: int | float, d: int | float) -> float:
    return 0.0 if not d else round(float(n) / float(d), 6)


def inc(counter: collections.Counter[str], key: Any) -> None:
    counter[str(key)] += 1


def raw_journal_summary(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"exists": False, "sha256": None, "records": 0, "sealed_action_records": 0,
                "tests_exposed_values": [], "raw_hash_mismatches": []}
    records = load_jsonl(path)
    action_records = [r for r in records if "tests_exposed_to_student" in r]
    values = sorted({bool(r.get("tests_exposed_to_student")) for r in action_records})
    mismatches: list[int] = []
    for idx, record in enumerate(records):
        text = record.get("raw_assistant_text")
        supplied = record.get("raw_assistant_sha256")
        if isinstance(text, str) and isinstance(supplied, str):
            if sha256_bytes(text.encode("utf-8")) != supplied:
                mismatches.append(idx)
    return {
        "exists": True,
        "sha256": sha256_file(path),
        "records": len(records),
        "sealed_action_records": len(action_records),
        "tests_exposed_values": values,
        "raw_hash_mismatches": mismatches,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--positive-control", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    manifest = load_json(args.manifest)
    summary = load_json(args.summary)
    rows = load_jsonl(args.ledger)
    events = load_jsonl(args.events) if args.events.is_file() else []
    positive = load_json(args.positive_control)

    scaffold = manifest["scaffold"]
    expected_keys = {
        (int(item["screen_rank"]), int(item["rollout_slot"])): item
        for item in manifest["rollout_keys"]
    }
    expected_task_by_rank = {
        int(item["screen_rank"]): item for item in manifest["screening_tasks"]
    }

    key_counts = collections.Counter(
        (int(row["screen_rank"]), int(row["rollout_slot"])) for row in rows
    )
    duplicate_keys = [list(key) for key, count in sorted(key_counts.items()) if count != 1]
    completed_keys = set(key_counts)
    expected_completed_keys = {
        key for key in expected_keys
        if key[0] <= max((key[0] for key in completed_keys), default=0)
    }
    identity_mismatches: list[dict[str, Any]] = []
    config_mismatches: list[dict[str, Any]] = []
    raw_missing = 0
    raw_hash_mismatches: list[dict[str, Any]] = []
    raw_action_records = 0
    raw_exposed_values: collections.Counter[str] = collections.Counter()
    all_raw_hash_mismatch_rows: list[dict[str, Any]] = []

    action_counts: collections.Counter[str] = collections.Counter()
    finish_reasons: collections.Counter[str] = collections.Counter()
    stop_causes: collections.Counter[str] = collections.Counter()
    turn_counts: collections.Counter[str] = collections.Counter()
    reward_counts: collections.Counter[str] = collections.Counter()
    reward_by_length: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    horizon_final_actions: collections.Counter[str] = collections.Counter()
    command_returncodes: collections.Counter[str] = collections.Counter()
    verifier_states: collections.Counter[str] = collections.Counter()
    token_counts: list[int] = []
    parser_invalid_turns = 0
    valid_commands = 0
    valid_done = 0
    near_cap = 0
    command_timeouts = 0
    think_open = 0
    think_closed = 0
    lifecycle_failures = 0
    horizon_hits = 0
    done_before_horizon = 0
    command_counts: collections.Counter[str] = collections.Counter()
    representative: list[dict[str, Any]] = []
    per_task: dict[str, dict[str, Any]] = {}

    for row in rows:
        rank = int(row["screen_rank"])
        slot = int(row["rollout_slot"])
        key = (rank, slot)
        expected = expected_keys.get(key)
        if expected is None:
            identity_mismatches.append({"key": list(key), "reason": "key_not_in_manifest"})
        else:
            fields = {
                "task_id": (row.get("task_id"), expected.get("task_id")),
                "screen_rank": (rank, int(expected["screen_rank"])),
                "rollout_slot": (slot, int(expected["rollout_slot"])),
                "effective_seed": (row.get("effective_seed"), expected.get("effective_seed")),
                "ordered_index": (row.get("ordered_index"), expected.get("ordered_index")),
                "sif_sha256": (row.get("sif_sha256"), expected.get("sif_sha256")),
                "task_tree_sha256": (row.get("task_tree_sha256"), expected.get("task_tree_sha256")),
            }
            for field, (actual, wanted) in fields.items():
                if actual != wanted:
                    identity_mismatches.append({"key": list(key), "field": field,
                                                "actual": actual, "expected": wanted})

        expected_source = manifest.get("source_commit")
        if row.get("source_commit") != expected_source:
            identity_mismatches.append({"key": list(key), "field": "source_commit",
                                        "actual": row.get("source_commit"), "expected": expected_source})
        expected_config = {
            "model_path": scaffold.get("model_path"),
            "generation_budget": scaffold.get("generation_budget"),
            "max_input_length": scaffold.get("max_input_length"),
            "horizon": scaffold.get("horizon"),
        }
        actual_config = {field: row.get(field) for field in expected_config}
        if actual_config != expected_config:
            config_mismatches.append({"key": list(key), "actual": actual_config,
                                      "expected": expected_config})
        expected_sampling = {
            "max_tokens": scaffold.get("generation_budget"),
            "temperature": scaffold.get("temperature"),
            "top_p": scaffold.get("top_p"),
            "top_k": scaffold.get("top_k"),
            "min_p": scaffold.get("min_p"),
            "stop": scaffold.get("stop_strings"),
            "include_stop_str_in_output": scaffold.get("include_stop_str_in_output"),
            "seed": row.get("effective_seed"),
        }
        sampling = row.get("sampling_params", {})
        for field, wanted in expected_sampling.items():
            if sampling.get(field) != wanted:
                config_mismatches.append({"key": list(key), "field": f"sampling.{field}",
                                          "actual": sampling.get(field), "expected": wanted})

        raw_path = Path(row.get("raw_journal_path", ""))
        raw = raw_journal_summary(raw_path)
        if not raw["exists"]:
            raw_missing += 1
        elif raw["sha256"] != row.get("raw_journal_sha256"):
            raw_hash_mismatches.append({"key": list(key), "actual": raw["sha256"],
                                        "expected": row.get("raw_journal_sha256")})
        raw_action_records += int(raw.get("sealed_action_records", 0))
        for value in raw.get("tests_exposed_values", []):
            raw_exposed_values[str(value)] += 1
        if raw.get("raw_hash_mismatches"):
            all_raw_hash_mismatch_rows.append({"key": list(key), "records": raw["raw_hash_mismatches"]})

        turns = row.get("turns", [])
        length = int(row.get("turn_count", len(turns)))
        turn_counts[str(length)] += 1
        reward = float(row.get("verifier_reward", 0.0))
        reward_counts[str(reward)] += 1
        reward_by_length[str(length)][str(reward)] += 1
        if length == int(scaffold.get("horizon", 4)):
            horizon_hits += 1
            final_class = turns[-1].get("parser_class", "MISSING") if turns else "MISSING"
            horizon_final_actions[final_class] += 1
        if any(turn.get("parser_class") == "valid_done" for turn in turns) and length < int(scaffold.get("horizon", 4)):
            done_before_horizon += 1
        command_counts[str(sum(turn.get("parser_class") == "valid_command" for turn in turns))] += 1
        if row.get("episode_termination_cause") not in {"environment_done", "horizon"}:
            lifecycle_failures += 1

        task_id = str(row.get("task_id"))
        task_stat = per_task.setdefault(task_id, {"screen_rank": rank, "ordered_index": row.get("ordered_index"),
                                                   "successes": 0, "rollouts": 0, "turns": 0})
        task_stat["rollouts"] += 1
        task_stat["successes"] += int(reward == 1.0)
        task_stat["turns"] += length

        for turn in turns:
            parser_class = str(turn.get("parser_class"))
            action_counts[parser_class] += 1
            if parser_class == "parser_invalid":
                parser_invalid_turns += 1
            elif parser_class == "valid_command":
                valid_commands += 1
            elif parser_class == "valid_done":
                valid_done += 1
            if bool(turn.get("near_cap")):
                near_cap += 1
            if bool(turn.get("command_timeout")):
                command_timeouts += 1
            if bool(turn.get("think_open")):
                think_open += 1
            if bool(turn.get("think_closed")):
                think_closed += 1
            token_value = turn.get("actual_generated_tokens")
            if isinstance(token_value, int):
                token_counts.append(token_value)
            engine = turn.get("engine_stop_details") or {}
            inc(finish_reasons, engine.get("finish_reason", turn.get("raw_engine_finish_reason", "MISSING")))
            inc(stop_causes, engine.get("stop_reason", turn.get("structured_generation_stop_cause", "MISSING")))
            metadata = turn.get("environment_metadata") or {}
            inc(command_returncodes, metadata.get("returncode", "MISSING"))
            inc(verifier_states, metadata.get("terminal_verifier", "MISSING"))

        if slot == 1 and rank <= 16:
            representative.append({
                "screen_rank": rank,
                "task_id": task_id,
                "ordered_index": row.get("ordered_index"),
                "turn_count": length,
                "parser_classes": [turn.get("parser_class") for turn in turns],
                "command_returncodes": [(turn.get("environment_metadata") or {}).get("returncode") for turn in turns],
                "horizon_hit": length == int(scaffold.get("horizon", 4)),
                "final_action": turns[-1].get("parser_class") if turns else None,
                "reward": reward,
                "verifier_runnable": bool((row.get("verifier_reward") is not None)),
                "termination": row.get("episode_termination_cause"),
            })

    all_expected_completed = len(rows) == 144 and sorted({int(r["screen_rank"]) for r in rows}) == list(range(1, 19))
    full_valid = sum(bool(row.get("fully_parser_valid")) for row in rows)
    all_zero = all(float(row.get("verifier_reward", 0.0)) == 0.0 for row in rows)
    positive_tasks = []
    for item in positive.get("tasks", []):
        positive_tasks.append({
            "task_id": item.get("task_id"),
            "screen_rank": item.get("screen_rank"),
            "ordered_index": item.get("ordered_index"),
            "reference_solution": item.get("reference_solution"),
            "final_verifier": item.get("final_verifier"),
            "pristine_verifier": item.get("pristine_verifier"),
            "persistent_episode": {"status": (item.get("persistent_episode") or {}).get("status")},
            "reset_isolation": {"status": (item.get("reset_isolation") or {}).get("status")},
            "post_verify_step_blocked": item.get("post_verify_step_blocked"),
            "teardown": {"status": (item.get("teardown") or {}).get("status")},
        })
    positive_pass = sum(item.get("final_verifier", {}).get("status") == "PASS" and
                        item.get("final_verifier", {}).get("reward") == 1.0 for item in positive_tasks)

    output = {
        "schema_version": "formal_v22_zero_reward_health_audit_v1",
        "inputs": {
            "manifest": file_fingerprint(args.manifest),
            "ledger": file_fingerprint(args.ledger),
            "summary": file_fingerprint(args.summary),
            "events": file_fingerprint(args.events) if args.events.is_file() else None,
            "positive_control": file_fingerprint(args.positive_control),
            "runtime_root": str(args.runtime_root),
        },
        "safe_pause": {
            "completed_canonical_outcomes": len(rows),
            "expected_total": int(manifest.get("canonical_key_count", 0)),
            "completed_screen_ranks": sorted({int(row["screen_rank"]) for row in rows}),
            "completed_slots_per_rank": {str(rank): sum(int(row["screen_rank"]) == rank for row in rows)
                                          for rank in sorted({int(row["screen_rank"]) for row in rows})},
            "all_rank_1_to_18_complete": all_expected_completed,
            "summary_status": summary.get("status"),
        },
        "audit_a_integrity": {
            "unique_key_count": len(completed_keys),
            "duplicate_or_noncanonical_keys": duplicate_keys,
            "identity_mismatch_count": len(identity_mismatches),
            "identity_mismatches": identity_mismatches[:40],
            "config_mismatch_count": len(config_mismatches),
            "config_mismatches": config_mismatches[:40],
            "raw_journal_missing_count": raw_missing,
            "raw_journal_hash_mismatch_count": len(raw_hash_mismatches),
            "raw_journal_hash_mismatches": raw_hash_mismatches[:40],
            "raw_record_hash_mismatch_rows": all_raw_hash_mismatch_rows[:40],
            "raw_sealed_action_records": raw_action_records,
            "raw_tests_exposed_values": dict(raw_exposed_values),
            "event_count": len(events),
            "events": events,
            "screening_only_training_window": all(
                row.get("ordered_index", 0) > 24 for row in rows
            ),
        },
        "audit_b_action_format": {
            "rollouts": len(rows),
            "fully_parser_valid": full_valid,
            "fully_parser_valid_fraction": pct(full_valid, len(rows)),
            "total_turns": sum(len(row.get("turns", [])) for row in rows),
            "parser_class_counts": dict(action_counts),
            "parser_invalid_turns": parser_invalid_turns,
            "parser_invalid_turn_fraction": pct(parser_invalid_turns, sum(len(row.get("turns", [])) for row in rows)),
            "valid_command_turns": valid_commands,
            "valid_command_fraction": pct(valid_commands, sum(len(row.get("turns", [])) for row in rows)),
            "valid_done_turns": valid_done,
            "valid_done_fraction": pct(valid_done, sum(len(row.get("turns", [])) for row in rows)),
            "near_cap_turns": near_cap,
            "near_cap_turn_fraction": pct(near_cap, sum(len(row.get("turns", [])) for row in rows)),
            "finish_reason_counts": dict(finish_reasons),
            "structured_stop_cause_counts": dict(stop_causes),
            "think_open_turns": think_open,
            "think_closed_turns": think_closed,
            "generated_token_count": {
                "count": len(token_counts),
                "min": min(token_counts) if token_counts else None,
                "max": max(token_counts) if token_counts else None,
                "mean": round(sum(token_counts) / len(token_counts), 3) if token_counts else None,
            },
            "command_timeout_turns": command_timeouts,
            "command_timeout_fraction": pct(command_timeouts, sum(len(row.get("turns", [])) for row in rows)),
            "unexplained_lifecycle_failures": lifecycle_failures,
            "stage0a1_gate_thresholds": {
                "fully_parser_valid_rollout_fraction_min": 0.80,
                "parser_invalid_turn_fraction_max": 0.20,
                "near_cap_turn_fraction_max": 0.20,
                "command_timeout_turn_fraction_max": 0.05,
                "unexplained_lifecycle_failures_max": 0,
            },
        },
        "audit_c_horizon": {
            "horizon": int(scaffold.get("horizon", 4)),
            "turn_count_distribution": dict(turn_counts),
            "horizon_hit_count": horizon_hits,
            "horizon_hit_fraction": pct(horizon_hits, len(rows)),
            "horizon_final_parser_class": dict(horizon_final_actions),
            "done_before_horizon_count": done_before_horizon,
            "reward_by_turn_count": {length: dict(counts) for length, counts in reward_by_length.items()},
            "command_count_distribution": dict(command_counts),
            "representative_slot1_ranks_1_to_16": sorted(representative, key=lambda x: x["screen_rank"]),
        },
        "audit_d_reward_path": {
            "reward_counts": dict(reward_counts),
            "all_zero_reward": all_zero,
            "nonzero_reward_rows": sum(value for key, value in reward_counts.items() if float(key) != 0.0),
            "command_returncode_counts": dict(command_returncodes),
            "terminal_verifier_flag_counts": dict(verifier_states),
            "all_rows_have_terminal_reward_field": all("verifier_reward" in row for row in rows),
            "all_rows_valid_outcome": all(bool(row.get("valid_outcome")) for row in rows),
        },
        "audit_e_positive_control": {
            "tasks": positive_tasks,
            "task_count": len(positive_tasks),
            "final_reward_one_count": positive_pass,
            "gate_pass": positive_pass == 4,
            "model_calls": positive.get("model_calls"),
            "optimizer_updates": positive.get("optimizer_updates"),
            "critic_calls": positive.get("critic_calls"),
            "teacher_forwards": positive.get("teacher_forwards"),
        },
        "audit_g_per_task": sorted(per_task.values(), key=lambda x: x["screen_rank"]),
        "scientific_counters": {
            "optimizer_updates": 0,
            "rl_training_trajectories": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "privileged_guideline_uses": 0,
            "blind_primary_model_calls": 0,
            "blind_alternate_model_calls": 0,
            "formal_evaluation_trajectories": 0,
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(args.output),
        "rollouts": len(rows),
        "all_zero_reward": all_zero,
        "fully_parser_valid_fraction": pct(full_valid, len(rows)),
        "positive_control_final_reward_one": positive_pass,
        "identity_mismatches": len(identity_mismatches),
        "config_mismatches": len(config_mismatches),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
