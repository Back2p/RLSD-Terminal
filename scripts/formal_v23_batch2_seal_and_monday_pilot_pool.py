#!/usr/bin/env python3
"""Reconcile completed H8 batches and write the Monday pilot input seal.

This is a model-free, deterministic evidence transform. It reads only frozen
manifests and completed canonical screening ledgers; it never calls a model.
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/evidence/formal_v23/screening"
OUT = EVIDENCE / "batch_002_expansion/batch_002_result_seal"
FAMILIES = [
    "FILE_OPERATIONS",
    "LOG_MANAGEMENT",
    "DATA_PROCESSING",
    "TEXT_PROCESSING",
    "SCRIPTING_AUTOMATION",
    "ARCHIVE_COMPRESSION",
    "DATABASE_OPERATIONS",
    "SYSTEM_TOOLING_OTHER",
]
NATIVE = [family for family in FAMILIES if family != "SYSTEM_TOOLING_OTHER"]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(payload).hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def read_batch(batch: int) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    if batch == 0:
        base = EVIDENCE / "batch_000_initial_96"
        execution = read_json(base / "formal_v23_h8_screen_execution_manifest.json")
        typed = read_json(base / "formal_v23_h8_candidate_type_manifest.json")
        rows = read_jsonl(base / "formal_v23_h8_screen_rollouts.jsonl")
        summary = read_json(base / "formal_v23_h8_screen_summary.json")
        source_manifest = read_json(base / "formal_v23_h8_source_resolution_manifest.json")
    elif batch == 1:
        base = EVIDENCE / "batch_001_expansion/batch_001_result_seal"
        pre = EVIDENCE / "batch_001_expansion/batch_001_pre_qwen/evidence/manifests"
        execution = read_json(pre / "formal_v23_h8_batch1_screen_execution_manifest.json")
        typed = read_json(pre / "formal_v23_h8_batch1_candidate_type_manifest.json")
        rows = read_jsonl(base / "batch1_canonical_keys.jsonl")
        summary = read_json(base / "batch1_summary.json")
        source_manifest = read_json(pre / "formal_v23_h8_batch1_source_resolution_manifest.json")
    else:
        base = EVIDENCE / "batch_002_expansion/batch_002_result_seal"
        pre = EVIDENCE / "batch_002_expansion/batch_002_pre_qwen_freeze/manifests"
        execution = read_json(pre / "formal_v23_h8_batch2_screen_execution_manifest.json")
        typed = read_json(pre / "formal_v23_h8_batch2_candidate_type_manifest.json")
        rows = read_jsonl(base / "source/formal_v23_h8_screen_rollouts.jsonl")
        summary = read_json(base / "source/formal_v23_h8_screen_summary.json")
        source_manifest = read_json(pre / "formal_v23_h8_batch2_source_resolution_manifest.json")
    return execution, typed, rows, summary, source_manifest


def normalize_reward(row: dict[str, Any]) -> int:
    value = row.get("verifier_reward", row.get("reward", row.get("success")))
    if isinstance(value, bool):
        return int(value)
    if value not in (0, 0.0, 1, 1.0):
        raise RuntimeError(f"non-binary or missing canonical reward: {value!r}")
    return int(value)


def summarize_batch(batch: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    execution, typed, raw_rows, source_summary, source_manifest = read_batch(batch)
    tasks = execution.get("screening_tasks")
    type_rows = typed.get("records")
    if not isinstance(tasks, list) or not isinstance(type_rows, list):
        raise RuntimeError(f"batch {batch}: malformed frozen task/type manifest")
    type_by_id = {row["task_id"]: row for row in type_rows}
    family_by_id = {row["task_id"]: row["primary_family"] for row in type_rows}
    source_by_id = {row["task_id"]: row for row in source_manifest.get("records", [])}
    if len(family_by_id) != len(type_rows):
        raise RuntimeError(f"batch {batch}: duplicate family-manifest task ID")
    task_by_rank = {int(task["screen_rank"]): task for task in tasks}
    if len(task_by_rank) != len(tasks):
        raise RuntimeError(f"batch {batch}: duplicate task rank")
    expected_ranks = {0: list(range(1, 97)), 1: list(range(97, 129)), 2: list(range(129, 161))}[batch]
    if sorted(task_by_rank) != expected_ranks:
        raise RuntimeError(f"batch {batch}: rank range mismatch")

    by_key: dict[tuple[int, int], dict[str, Any]] = {}
    for row in raw_rows:
        rank = int(row["screen_rank"])
        slot = int(row["rollout_slot"])
        key = (rank, slot)
        if key in by_key:
            raise RuntimeError(f"batch {batch}: duplicate canonical key {key}")
        if row.get("valid_outcome", True) is not True:
            raise RuntimeError(f"batch {batch}: invalid row present in canonical ledger {key}")
        task = task_by_rank.get(rank)
        if task is None or task["task_id"] != row["task_id"]:
            raise RuntimeError(f"batch {batch}: outcome/task identity mismatch at {key}")
        if int(row["effective_seed"]) != 70000 + (rank - 1) * 8 + slot - 1:
            raise RuntimeError(f"batch {batch}: seed formula mismatch at {key}")
        if row.get("task_tree_sha256") not in (None, task.get("task_tree_sha256")):
            raise RuntimeError(f"batch {batch}: canonical task-tree mismatch at {key}")
        if row.get("sif_sha256") not in (None, task.get("sif", {}).get("sha256")):
            raise RuntimeError(f"batch {batch}: canonical SIF mismatch at {key}")
        by_key[key] = row
    expected_keys = {(rank, slot) for rank in expected_ranks for slot in range(1, 9)}
    if set(by_key) != expected_keys:
        missing = sorted(expected_keys - set(by_key))[:5]
        extra = sorted(set(by_key) - expected_keys)[:5]
        raise RuntimeError(f"batch {batch}: canonical lattice mismatch missing={missing} extra={extra}")

    task_summaries: list[dict[str, Any]] = []
    rewards = Counter()
    bands = Counter()
    family_core = Counter()
    for rank in expected_ranks:
        task = task_by_rank[rank]
        task_id = task["task_id"]
        family = family_by_id.get(task_id)
        if not family:
            raise RuntimeError(f"batch {batch}: missing frozen family for {task_id}")
        source = source_by_id.get(task_id)
        if not source:
            raise RuntimeError(f"batch {batch}: missing frozen source resolution for {task_id}")
        type_record = type_by_id[task_id]
        if task.get("primary_family") != family:
            raise RuntimeError(f"batch {batch}: frozen execution/type family mismatch for {task_id}")
        if task.get("task_tree_sha256") != type_record.get("task_tree_sha256"):
            raise RuntimeError(f"batch {batch}: frozen task-tree/type hash mismatch for {task_id}")
        source_tree = source.get("recomputed_task_tree_sha256", source.get("task_tree_sha256"))
        if source_tree and source_tree != task.get("task_tree_sha256"):
            raise RuntimeError(f"batch {batch}: source-resolution/tree hash mismatch for {task_id}")
        frozen_sif_sha = source.get("sif", {}).get("sha256", source.get("sif", {}).get("frozen_sha256"))
        if frozen_sif_sha and frozen_sif_sha != task.get("sif", {}).get("sha256"):
            raise RuntimeError(f"batch {batch}: source-resolution/SIF hash mismatch for {task_id}")
        vector = [normalize_reward(by_key[(rank, slot)]) for slot in range(1, 9)]
        successes = sum(vector)
        band = "FLOOR" if successes == 0 else "HARD_RESERVE" if successes == 1 else "CORE_MIXED" if successes <= 6 else "NEAR_CEILING"
        rewards.update({"1": successes, "0": 8 - successes})
        bands[band] += 1
        if band == "CORE_MIXED":
            family_core[family] += 1
        if batch == 1:
            expected_task = task
            if int(expected_task["ordered_index"]) != int(task["ordered_index"]):
                raise RuntimeError("unreachable rank identity mismatch")
        task_summaries.append({
            "batch": batch,
            "screen_rank": rank,
            "ordered_index": int(task["ordered_index"]),
            "task_id": task_id,
            "primary_family": family,
            "successes": successes,
            "rollouts": 8,
            "reward_vector_slot1_to_8": "".join(map(str, vector)),
            "difficulty_band": band,
            "task_tree_sha256": task["task_tree_sha256"],
            "sif_sha256": task["sif"]["sha256"],
            "source_path": source.get("resolved_canonical_source_path", source.get("canonical_source_path")),
            "sif_path": task["sif"]["path"],
            "sif_bytes": int(task["sif"]["bytes"]),
        })

    expected_count = 768 if batch == 0 else 256
    if len(by_key) != expected_count:
        raise RuntimeError(f"batch {batch}: expected {expected_count} canonical rows, got {len(by_key)}")
    expected_attempts = [769, 257, 256][batch]
    if batch == 0:
        counters = source_summary
    elif batch == 1:
        counters = source_summary["cumulative_batch0_plus_batch1"]["counters"]["batch1"]
    else:
        counters = source_summary
    attempts = int(counters.get("target_model_call_attempts", counters.get("model_calls", -1)))
    canonical = int(counters.get("canonical_valid_outcomes", counters.get("completed_rollouts", -1)))
    if attempts != expected_attempts:
        raise RuntimeError(f"batch {batch}: authoritative attempt count mismatch")
    if canonical != expected_count:
        raise RuntimeError(f"batch {batch}: authoritative canonical count mismatch")
    infra_failed = int(counters.get("infrastructure_failed_attempts", -1))
    infra_retry = int(counters.get("infrastructure_retries", -1))
    if (infra_failed, infra_retry) != [(1, 1), (1, 1), (0, 0)][batch]:
        raise RuntimeError(f"batch {batch}: infrastructure counters mismatch: {infra_failed}/{infra_retry}")
    if any(int(counters.get(field, 0)) != 0 for field in (
        "optimizer_updates", "critic_calls", "teacher_forwards", "blind_evaluation_trajectories", "formal_evaluation_trajectories"
    )):
        raise RuntimeError(f"batch {batch}: non-screening scientific counter is nonzero")

    expected_rewards = [{"1": 153, "0": 615}, {"1": 78, "0": 178}, {"1": 65, "0": 191}][batch]
    if dict(rewards) != expected_rewards:
        raise RuntimeError(f"batch {batch}: reward totals mismatch {dict(rewards)}")
    expected_bands = [
        {"CORE_MIXED": 20, "FLOOR": 60, "HARD_RESERVE": 6, "NEAR_CEILING": 10},
        {"CORE_MIXED": 10, "FLOOR": 13, "HARD_RESERVE": 5, "NEAR_CEILING": 4},
        {"CORE_MIXED": 6, "FLOOR": 17, "HARD_RESERVE": 4, "NEAR_CEILING": 5},
    ][batch]
    if dict(bands) != expected_bands:
        raise RuntimeError(f"batch {batch}: difficulty distribution mismatch {dict(bands)}")
    return task_summaries, {
        "batch": batch,
        "canonical_valid_outcomes": expected_count,
        "target_model_call_attempts": expected_attempts,
        "infrastructure_failed_attempts": infra_failed,
        "infrastructure_retries": infra_retry,
        "reward_counts": dict(rewards),
        "difficulty_bands": dict(bands),
        "core_mixed_count": sum(1 for row in task_summaries if row["difficulty_band"] == "CORE_MIXED"),
        "core_mixed_by_frozen_primary_family": dict(family_core),
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
    }


def main() -> None:
    batch_tables = [summarize_batch(batch) for batch in range(3)]
    task_rows = [row for table, _ in batch_tables for row in table]
    summaries = [summary for _, summary in batch_tables]
    batch2_summary_path = OUT / "source/formal_v23_h8_screen_summary.json"
    batch2_rollouts_path = OUT / "source/formal_v23_h8_screen_rollouts.jsonl"
    if sha256_file(batch2_rollouts_path) != "cf1a4389de0e67dbd9fa7246ca6ff71cd3d3a25822fa44dfc0a38c09dc35a6b5":
        raise RuntimeError("Batch-2 canonical ledger differs from server-verified SHA256")
    if sha256_file(batch2_summary_path) != "1f8c1c950e4d78a28dafd6a298803fec67eff1d211981d8514137633f5c85a97":
        raise RuntimeError("Batch-2 summary differs from server-verified SHA256")

    all_core = [row for row in task_rows if row["difficulty_band"] == "CORE_MIXED"]
    if len(all_core) != 36:
        raise RuntimeError(f"cumulative CORE_MIXED count mismatch: {len(all_core)}")
    family_counts = Counter(row["primary_family"] for row in all_core)
    if dict(family_counts) != {
        "DATA_PROCESSING": 10,
        "ARCHIVE_COMPRESSION": 9,
        "SCRIPTING_AUTOMATION": 5,
        "DATABASE_OPERATIONS": 3,
        "SYSTEM_TOOLING_OTHER": 7,
        "TEXT_PROCESSING": 2,
    }:
        raise RuntimeError(f"cumulative frozen-family counts differ from protocol: {dict(family_counts)}")
    native_qualifying = [family for family in NATIVE if family_counts[family] >= 3]

    OUT.mkdir(parents=True, exist_ok=True)
    batch2_keys = []
    for row in read_jsonl(batch2_rollouts_path):
        batch2_keys.append({
            "screen_rank": int(row["screen_rank"]),
            "rollout_slot": int(row["rollout_slot"]),
            "effective_seed": int(row["effective_seed"]),
            "task_id": row["task_id"],
            "verifier_reward": normalize_reward(row),
            "valid_outcome": True,
            "trajectory_sha256": row.get("trajectory_sha256"),
        })
    keys_path = OUT / "batch2_canonical_keys.jsonl"
    keys_path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in batch2_keys), encoding="utf-8")

    def core_record(row: dict[str, Any]) -> dict[str, Any]:
        return {key: row[key] for key in (
            "batch", "screen_rank", "ordered_index", "task_id", "primary_family", "successes", "rollouts",
            "task_tree_sha256", "sif_sha256", "source_path", "sif_path", "sif_bytes"
        )}

    batch2_core = [row for row in task_rows if row["batch"] == 2 and row["difficulty_band"] == "CORE_MIXED"]
    batch2_core_path = OUT / "batch2_core_mixed_manifest.json"
    write_json(batch2_core_path, {
        "schema_version": "formal_v23_batch2_core_mixed_manifest_v1",
        "source": "authoritative_batch2_canonical_screen_ledger_joined_to_frozen_candidate_type_manifest",
        "records": [core_record(row) for row in batch2_core],
    })
    cumulative_path = OUT / "cumulative_core_mixed_manifest.json"
    write_json(cumulative_path, {
        "schema_version": "formal_v23_cumulative_core_mixed_manifest_v2",
        "source_batches": [0, 1, 2],
        "difficulty_rule": "2..6/8 canonical verifier successes",
        "task_count": len(all_core),
        "records": [core_record(row) for row in all_core],
    })
    family_path = OUT / "cumulative_family_counts.json"
    write_json(family_path, {
        "schema_version": "formal_v23_cumulative_core_mixed_family_counts_v2",
        "batches_included": [0, 1, 2],
        "core_mixed_total": len(all_core),
        "family_counts_all_frozen_primary_families": {family: family_counts[family] for family in FAMILIES},
        "native_family_gate_counts": {family: family_counts[family] for family in NATIVE},
        "native_families_with_at_least_3": native_qualifying,
        "native_family_count_at_least_3": len(native_qualifying),
        "required_native_family_count": 6,
        "required_each_at_least": 3,
        "system_tooling_other_descriptive_only": family_counts["SYSTEM_TOOLING_OTHER"],
        "protocol_109_diversity_gate": "FAIL",
    })

    ranks_path = OUT / "batch2_rank_difficulty.csv"
    with ranks_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=[
            "screen_rank", "ordered_index", "task_id", "primary_family", "rollouts", "successes",
            "failures", "reward_vector_slot1_to_8", "difficulty_band", "task_tree_sha256", "sif_sha256"
        ], lineterminator="\n")
        writer.writeheader()
        for row in task_rows:
            if row["batch"] != 2:
                continue
            writer.writerow({
                "screen_rank": row["screen_rank"], "ordered_index": row["ordered_index"], "task_id": row["task_id"],
                "primary_family": row["primary_family"], "rollouts": 8, "successes": row["successes"],
                "failures": 8 - row["successes"], "reward_vector_slot1_to_8": row["reward_vector_slot1_to_8"],
                "difficulty_band": row["difficulty_band"], "task_tree_sha256": row["task_tree_sha256"],
                "sif_sha256": row["sif_sha256"],
            })

    event_path = OUT / "source/formal_v23_h8_screen_events.jsonl"
    if event_path.exists():
        event_ledger = {"file_present": True, "raw_sha256": sha256_file(event_path), "event_count": len(read_jsonl(event_path))}
    else:
        # The pinned runner's load_events() returns [] for an absent file. It
        # only appends this ledger on retry/failure; Batch-2 summary is 0/0.
        event_ledger = {
            "file_present": False,
            "raw_sha256": None,
            "semantic_event_count": 0,
            "semantic_empty_jsonl_sha256": hashlib.sha256(b"").hexdigest(),
            "interpretation": "Runner-defined absent-ledger semantics are an empty event sequence; Batch-2 summary independently records 0 failures and 0 retries.",
        }
    artifact_paths = [batch2_rollouts_path, batch2_summary_path, OUT / "source/runner.stdout.log", keys_path,
                      batch2_core_path, cumulative_path, family_path, ranks_path]
    artifact_hashes = {str(path.relative_to(OUT)): {"bytes": path.stat().st_size, "sha256": sha256_file(path)} for path in artifact_paths}
    artifact_hashes["source/formal_v23_h8_screen_events.jsonl"] = event_ledger
    write_json(OUT / "batch2_artifact_hashes.json", {
        "schema_version": "formal_v23_batch2_result_artifact_hashes_v1",
        "source_server": "lh4090-node031",
        "server_verified": {
            "rollouts_sha256": "cf1a4389de0e67dbd9fa7246ca6ff71cd3d3a25822fa44dfc0a38c09dc35a6b5",
            "summary_sha256": "1f8c1c950e4d78a28dafd6a298803fec67eff1d211981d8514137633f5c85a97",
            "runner_stdout_sha256": "5438024e891d4e02a3a583cdecad97fe6960b300497b5814ec92301da7e06ac0",
        },
        "artifacts": artifact_hashes,
    })
    summary = {
        "schema_version": "formal_v23_batch2_result_seal_v1",
        "status": "FORMAL_V23_BATCH2_SEALED_BATCH3_DEFERRED_FOR_MONDAY_PILOT",
        "protocol": "docs/132_FORMAL_V23_BATCH2_SEAL_AND_BATCH3_EXPANSION.md; superseded next-step by docs/133_MONDAY_DEADLINE_N36_PILOT_PROTOCOL.md",
        "batch2": summaries[2],
        "cumulative_batches_0_1_2": {
            "canonical_valid_outcomes": sum(row["canonical_valid_outcomes"] for row in summaries),
            "target_model_call_attempts": sum(row["target_model_call_attempts"] for row in summaries),
            "infrastructure_failed_attempts": sum(row["infrastructure_failed_attempts"] for row in summaries),
            "infrastructure_retries": sum(row["infrastructure_retries"] for row in summaries),
            "core_mixed_count": len(all_core),
            "core_mixed_by_frozen_primary_family": {family: family_counts[family] for family in FAMILIES},
            "native_families_at_least_3": native_qualifying,
            "native_family_gate_count": len(native_qualifying),
            "protocol_109_quantity_gate": "PASS",
            "protocol_109_diversity_gate": "FAIL",
            "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
            "blind_evaluation_trajectories": 0, "formal_evaluation_trajectories": 0,
        },
        "event_ledger": event_ledger,
        "source_artifact_sha256": artifact_hashes,
        "next_gate": "Freeze N=36 Monday pilot and exposed DEV4/DEV6 split; do not run Batch-3 before pilot result pack.",
    }
    write_json(OUT / "batch2_summary.json", summary)

    # The remaining preflight artifacts are immutable drafts until a live
    # server-side source/SIF hash audit is attached and reverse-verified.
    buckets: dict[str, list[dict[str, Any]]] = {
        family: sorted(
            (row for row in all_core if row["primary_family"] == family),
            key=lambda row: row["screen_rank"],
        )
        for family in FAMILIES
    }
    ordered: list[dict[str, Any]] = []
    cursor = {family: 0 for family in FAMILIES}
    while len(ordered) < len(all_core):
        made_progress = False
        for family in FAMILIES:
            if cursor[family] < len(buckets[family]):
                ordered.append(buckets[family][cursor[family]])
                cursor[family] += 1
                made_progress = True
        if not made_progress:
            raise RuntimeError("round-robin ordering terminated before all tasks were emitted")

    blind_primary = read_json(EVIDENCE / "../phase_a/blind_primary_16.json")
    blind_alternate = read_json(EVIDENCE / "../phase_a/blind_alternate_8.json")
    dev_manifest_path = ROOT / "docs/evidence/formal_v23/dev_h8_h16/execution_manifest.json"
    dev_manifest = read_json(dev_manifest_path)
    dev_tasks = dev_manifest.get("tasks", [])
    if len(dev_tasks) != 10:
        raise RuntimeError("expected exactly 10 frozen exposed DEV tasks")
    dev_ids = {row["task_id"] for row in dev_tasks}
    blind_ids = {
        str(item.get("task_id"))
        for manifest in (blind_primary, blind_alternate)
        for item in manifest.get("records", [])
    }
    train_ids = {row["task_id"] for row in all_core}
    if train_ids & dev_ids or train_ids & blind_ids or dev_ids & blind_ids:
        raise RuntimeError("pilot train/DEV/blind task identity overlap detected")

    pilot_tasks = []
    for pilot_order, row in enumerate(ordered, start=1):
        pilot_tasks.append({"pilot_task_order": pilot_order, **core_record(row)})
    pilot_payload: dict[str, Any] = {
        "schema_version": "formal_v23_monday_n36_pilot_train_manifest_v1",
        "status": "DRAFT_PENDING_REMOTE_SOURCE_PREFLIGHT",
        "protocol": "docs/133_MONDAY_DEADLINE_N36_PILOT_PROTOCOL.md",
        "pilot_label": "PRELIMINARY SINGLE-SEED DEADLINE PILOT",
        "n_tasks": 36,
        "source_batches": [0, 1, 2],
        "task_order_rule": "Frozen classifier FAMILY_ORDER round-robin; within each family, ascending global screen_rank; no reward-based selection.",
        "family_round_robin_order": FAMILIES,
        "family_counts": {family: family_counts[family] for family in FAMILIES},
        "protocol_109_native_family_gate": {
            "status": "FAIL",
            "qualifying_count": len(native_qualifying),
            "required_count": 6,
            "qualifying_families": native_qualifying,
        },
        "model_init": {
            "model_family": "Qwen3-8B",
            "path": "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B",
            "context_limit": 40960,
        },
        "training_seed": 17,
        "tasks_per_update": 4,
        "rollouts_per_task": 4,
        "trajectories_per_update": 16,
        "updates_per_method": 9,
        "trajectories_per_method": 144,
        "total_trainable_trajectories": 576,
        "tasks": pilot_tasks,
        "schedule": [
            {
                "optimizer_update": update,
                "pilot_task_orders": list(range((update - 1) * 4 + 1, update * 4 + 1)),
                "rollouts_per_task": 4,
            }
            for update in range(1, 10)
        ],
        "exclusion_check": {"dev_overlap": 0, "blind_primary_overlap": 0, "blind_alternate_overlap": 0},
        "source_manifest_sha256": sha256_file(cumulative_path),
        "batch2_result_seal_sha256": sha256_file(OUT / "batch2_summary.json"),
        "dev10_manifest_sha256": sha256_file(dev_manifest_path),
        "blind_primary_manifest_sha256": sha256_file(EVIDENCE / "../phase_a/blind_primary_16.json"),
        "blind_alternate_manifest_sha256": sha256_file(EVIDENCE / "../phase_a/blind_alternate_8.json"),
        "preflight": {"source_tree_hashes_verified": False, "sif_hashes_verified": False},
        "model_calls": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
    }
    pilot_payload["canonical_manifest_sha256"] = canonical_sha(pilot_payload)
    write_json(OUT / "monday_n36_pilot_train_manifest.draft.json", pilot_payload)
    write_json(OUT / "monday_dev10_preflight_input.json", {
        "schema_version": "formal_v23_monday_dev10_preflight_input_v1",
        "source_dev_manifest": "docs/evidence/formal_v23/dev_h8_h16/execution_manifest.json",
        "source_dev_manifest_sha256": sha256_file(dev_manifest_path),
        "tasks": dev_tasks,
        "pilot_train_manifest_sha256": pilot_payload["canonical_manifest_sha256"],
        "model_calls": 0,
    })
    print(json.dumps({"status": summary["status"], "batch2": summaries[2], "cumulative": summary["cumulative_batches_0_1_2"], "output": str(OUT)}, sort_keys=True))


if __name__ == "__main__":
    main()
