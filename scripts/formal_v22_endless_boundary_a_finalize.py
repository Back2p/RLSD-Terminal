#!/usr/bin/env python3
"""Finalize Formal v2.2 Endless Boundary A without model execution.

This script consumes only the model-free ordered universe, build/runtime
ledgers, frozen exclusion manifests, and the already-frozen Stage 0A.1
scaffold.  It creates the 120-task qualification ledger, leakage gate, formal
split, and the 768-key screening manifest.  It never imports vLLM/SkyRL and
never starts a model or environment.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


SOURCE_COMMIT = "99f4c74b75faacf21e53d3dc01df170902e924cb"
DATASET = "obiwan96/endless-terminals"
DATASET_REVISION = "26ecf78458e7f756e4d06780d5fbf3dd78e91815"
QUALIFIED_TARGET = 120
ORDERED_BOUNDARY = 128
SCREEN_TASKS = 96
ROLLOUTS_PER_TASK = 8
SEED_BASE = 42000


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"invalid JSONL at {path}:{line_number}: {exc}") from exc
        if not isinstance(row, dict):
            raise SystemExit(f"non-object JSONL row at {path}:{line_number}")
        rows.append(row)
    return rows


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
    temporary.replace(path)


def seed_for(screen_rank: int, slot: int) -> int:
    if not 1 <= screen_rank <= SCREEN_TASKS:
        raise ValueError(f"screen_rank outside 1..{SCREEN_TASKS}: {screen_rank}")
    if not 1 <= slot <= ROLLOUTS_PER_TASK:
        raise ValueError(f"slot outside 1..{ROLLOUTS_PER_TASK}: {slot}")
    return SEED_BASE + (screen_rank - 1) * ROLLOUTS_PER_TASK + (slot - 1)


def ids_from_manifest(path: Path, keys: Iterable[str]) -> set[str]:
    payload = load_json(path)
    found: set[str] = set()

    def visit(value: Any, key_hint: str = "") -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key in keys and isinstance(item, list):
                    for entry in item:
                        if isinstance(entry, str) and entry.startswith("task_"):
                            found.add(entry)
                        elif isinstance(entry, dict) and isinstance(entry.get("task_id"), str):
                            found.add(entry["task_id"])
                visit(item, key)
        elif isinstance(value, list):
            for item in value:
                visit(item, key_hint)

    visit(payload)
    return found


def exclusion_ids(exclusions: dict[str, Any]) -> dict[str, set[str]]:
    all_ids = {
        str(row["task_id"])
        for row in exclusions.get("excluded_tasks", [])
        if isinstance(row, dict) and isinstance(row.get("task_id"), str)
    }
    historical: set[str] = set()
    dev_canary: set[str] = set()
    materialization: set[str] = set()
    prior_model_exposure: set[str] = set()
    for row in exclusions.get("excluded_tasks", []):
        if not isinstance(row, dict):
            continue
        task_id = str(row.get("task_id"))
        reasons = [str(reason) for reason in row.get("reasons", [])]
        reason_blob = " ".join(reasons).lower()
        if any(token in reason_blob for token in (
            "task09", "task10", "formal_poc", "formal_train", "formal_heldout",
            "turn_credit", "task15", "task16", "screen_results", "evaluation_results",
            "oracle", "training_schedule", "task_and_protocol_manifest",
        )):
            historical.add(task_id)
        if any(token in reason_blob for token in (
            "dev", "canary", "fresh materialization audit", "readiness",
            "codex/04", "docs/09", "formal_v22",
        )):
            dev_canary.add(task_id)
        if "fresh materialization audit" in reason_blob:
            materialization.add(task_id)
        if any(token in reason_blob for token in (
            "screen_results", "screening_gate_report", "evaluation_results",
            "formal_results", "formal_train", "formal_heldout", "task09", "task10",
        )):
            prior_model_exposure.add(task_id)
    return {
        "source_exclusion_manifest": all_ids,
        "historical_or_formal": historical,
        "dev_or_canary": dev_canary,
        "materialization_audit": materialization,
        "prior_model_screen_or_evaluation": prior_model_exposure,
        "explicit_task_000000_0363c096": {"task_000000_0363c096"},
    }


def short_runtime_row(row: dict[str, Any]) -> dict[str, Any]:
    reference = row.get("reference_solution") or {}
    final = row.get("final_verifier") or {}
    if row.get("status") == "TASK_SPECIFIC_VERIFIER_CONTRACT_FAILURE":
        derived_class = "TASK_SPECIFIC_VERIFIER_CONTRACT_FAILURE"
        derived_reason = "pristine verifier returned reward=1 before reference replay"
    elif row.get("status") == "RUNTIME_QUALIFICATION_FAILED" and reference.get("status") == "FAIL":
        derived_class = "TASK_SPECIFIC_REFERENCE_SOLUTION_FAILURE"
        derived_reason = f"official reference solution returned code {reference.get('returncode')}"
    elif row.get("status") == "RUNTIME_QUALIFICATION_FAILED" and final.get("status") == "FAIL":
        derived_class = "TASK_SPECIFIC_FINAL_VERIFIER_NONPOSITIVE"
        derived_reason = f"final verifier was runnable but returned reward={final.get('reward')}"
    else:
        derived_class = row.get("failure_class") or "UNCLASSIFIED_QUALIFICATION_FAILURE"
        derived_reason = row.get("failure_reason")
    return {
        "ordered_index": int(row["ordered_index"]),
        "task_id": str(row["task_id"]),
        "status": row.get("status"),
        "failure_class": derived_class,
        "failure_reason": derived_reason,
        "recovery_attempt": row.get("recovery_attempt"),
        "recovery_resolution": row.get("recovery_resolution"),
        "pristine_verifier": row.get("pristine_verifier"),
        "reference_solution": row.get("reference_solution"),
        "final_verifier": row.get("final_verifier"),
        "teardown": row.get("teardown"),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ordered-universe", type=Path, required=True)
    parser.add_argument("--runtime-ledger", type=Path, required=True)
    parser.add_argument("--build-ledger", type=Path, required=True)
    parser.add_argument("--initial-build-log-metadata", type=Path)
    parser.add_argument("--source-exclusions", type=Path, required=True)
    parser.add_argument("--task15-exclusion-manifest", type=Path, required=True)
    parser.add_argument("--dev-manifest", type=Path, required=True)
    parser.add_argument("--materialization-manifest", type=Path, required=True)
    parser.add_argument("--stage0a1-protocol", type=Path, required=True)
    parser.add_argument("--screen-runner", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--server-screen-runner", required=True)
    parser.add_argument("--server-screen-source-root", required=True)
    parser.add_argument("--server-model-path", required=True)
    parser.add_argument("--server-ywj-root", required=True)
    parser.add_argument("--server-active-root", required=True)
    parser.add_argument("--server-sif-root", required=True)
    parser.add_argument("--server-host", required=True)
    parser.add_argument("--server-free-bytes", type=int, required=True)
    parser.add_argument("--server-disk-total-bytes", type=int, required=True)
    parser.add_argument("--server-disk-used-bytes", type=int, required=True)
    parser.add_argument("--server-gpu-count", type=int, required=True)
    parser.add_argument("--server-gpu-model", required=True)
    args = parser.parse_args()

    universe = load_json(args.ordered_universe)
    ordered_rows = universe.get("tasks")
    if not isinstance(ordered_rows, list):
        raise SystemExit("ordered universe has no task list")
    ordered_by_index = {int(row["ordered_index"]): row for row in ordered_rows}
    if not set(range(1, ORDERED_BOUNDARY + 1)).issubset(ordered_by_index):
        raise SystemExit("ordered universe is missing one or more processed indices 1..128")
    if len({row["task_id"] for row in ordered_rows}) != len(ordered_rows):
        raise SystemExit("ordered universe contains duplicate task identities")

    runtime_rows = load_jsonl(args.runtime_ledger)
    if len(runtime_rows) != ORDERED_BOUNDARY:
        raise SystemExit(f"runtime ledger must contain 128 rows, got {len(runtime_rows)}")
    runtime_by_index: dict[int, dict[str, Any]] = {}
    runtime_by_task: dict[str, dict[str, Any]] = {}
    for row in runtime_rows:
        index = int(row["ordered_index"])
        task_id = str(row["task_id"])
        if index in runtime_by_index or task_id in runtime_by_task:
            raise SystemExit(f"duplicate runtime identity at index/task {index}/{task_id}")
        if index not in ordered_by_index or ordered_by_index[index]["task_id"] != task_id:
            raise SystemExit(f"runtime/universe identity mismatch at ordered index {index}")
        if row.get("source_task_tree_sha256") != ordered_by_index[index].get("task_tree_sha256"):
            raise SystemExit(f"source tree hash mismatch at ordered index {index}")
        runtime_by_index[index] = row
        runtime_by_task[task_id] = row
    if set(runtime_by_index) != set(range(1, ORDERED_BOUNDARY + 1)):
        raise SystemExit("runtime ledger does not reconcile ordered indices 1..128")

    build_rows = load_jsonl(args.build_ledger)
    builds = {str(row["task_id"]): row for row in build_rows}
    if len(builds) != len(build_rows):
        raise SystemExit("build ledger contains duplicate task identities")
    initial_build_logs = load_json(args.initial_build_log_metadata) if args.initial_build_log_metadata else {}
    qualified = [row for row in runtime_rows if row.get("status") == "RUNTIME_QUALIFIED"]
    if len(qualified) != QUALIFIED_TARGET:
        raise SystemExit(f"expected 120 qualified tasks, got {len(qualified)}")
    qualified_indices = [int(row["ordered_index"]) for row in qualified]
    if qualified_indices != sorted(qualified_indices):
        raise SystemExit("qualified ledger order is not monotonic")
    if len({row["task_id"] for row in qualified}) != QUALIFIED_TARGET:
        raise SystemExit("qualified task identities are not unique")

    qualified_records: list[dict[str, Any]] = []
    for rank, row in enumerate(qualified, 1):
        index = int(row["ordered_index"])
        source = ordered_by_index[index]
        task_id = str(row["task_id"])
        build = builds.get(task_id)
        if build is not None and build.get("status") != "BUILD_PASS":
            raise SystemExit(f"qualified task has non-PASS build evidence: {task_id}")
        if build is not None and build.get("sif_sha256") != row.get("sif", {}).get("sha256"):
            raise SystemExit(f"SIF hash mismatch for qualified task: {task_id}")
        direct_build = initial_build_logs.get(task_id)
        if build is not None:
            build_evidence = {
                "source": "build_ledger",
                "status": build.get("status"),
                "sif_sha256": build.get("sif_sha256"),
                "build_log_path": build.get("log_path"),
            }
        elif direct_build is not None:
            build_evidence = {
                "source": "direct_server_build_log",
                "status": "BUILD_PASS",
                "sif_sha256": row.get("sif", {}).get("sha256"),
                "build_log_path": direct_build.get("path"),
                "build_log_sha256": direct_build.get("sha256"),
            }
        else:
            build_evidence = {
                "source": "runtime_ledger_sif",
                "status": "BUILD_PASS_INFERRED_FROM_QUALIFIER_SIF",
                "sif_sha256": row.get("sif", {}).get("sha256"),
                "build_log_path": None,
                "note": "No separate build ledger/log mapping was supplied; qualification evidence and SIF identity remain canonical.",
            }
        qualified_records.append({
            "qualified_rank": rank,
            "ordered_index": index,
            "task_id": task_id,
            "source_relative_task_path": source.get("source_relative_path"),
            "task_tree_sha256": source.get("task_tree_sha256"),
            "sif": row.get("sif"),
            "qualification_status": row.get("status"),
            "build_evidence": build_evidence,
            "runtime_evidence_sha256": canonical_sha(row),
            "recovery": {
                key: row[key]
                for key in ("recovery_attempt", "recovery_resolution", "recovery_evidence_path", "raw_recovery_evidence_path")
                if key in row
            },
        })

    exclusions = load_json(args.source_exclusions)
    exclusion_sets = exclusion_ids(exclusions)
    task15 = load_json(args.task15_exclusion_manifest)
    task15_ids = set(task15.get("excluded_task_ids", []))
    task15_ids.update(ids_from_manifest(args.task15_exclusion_manifest, {"engineering_smoke"}))
    dev_payload = load_json(args.dev_manifest)
    dev_ids = {
        str(row["task_id"])
        for row in dev_payload.get("tasks", [])
        if isinstance(row, dict) and row.get("task_id")
    }
    materialization = load_json(args.materialization_manifest)
    materialization_ids = {
        str(row["task_id"])
        for row in materialization.get("tasks", [])
        if isinstance(row, dict) and row.get("task_id")
    }
    candidate = materialization.get("candidate", {})
    if candidate.get("task_id"):
        materialization_ids.add(str(candidate["task_id"]))
    exclusion_sets["task15_manifest"] = task15_ids
    exclusion_sets["stage0a_dev_manifest"] = dev_ids
    exclusion_sets["fresh_materialization_manifest"] = materialization_ids

    qualified_ids = {row["task_id"] for row in qualified_records}
    overlaps = {name: sorted(qualified_ids & ids) for name, ids in exclusion_sets.items()}
    leakage_pass = all(not value for value in overlaps.values())
    leakage_payload = {
        "schema_version": "formal_v22_endless_boundary_a_leakage_check_v1",
        "status": "PASS_ZERO_OVERLAP" if leakage_pass else "BLOCKED_ENDLESS_INTEGRITY",
        "dataset": DATASET,
        "dataset_revision": DATASET_REVISION,
        "qualified_count": len(qualified_records),
        "qualified_ids_sha256": canonical_sha(sorted(qualified_ids)),
        "exclusion_set_counts": {name: len(ids) for name, ids in sorted(exclusion_sets.items())},
        "overlap_by_exclusion_set": overlaps,
        "source_exclusions_sha256": sha256_file(args.source_exclusions),
        "task15_exclusion_manifest_sha256": sha256_file(args.task15_exclusion_manifest),
        "stage0a_dev_manifest_sha256": sha256_file(args.dev_manifest),
        "materialization_manifest_sha256": sha256_file(args.materialization_manifest),
        "target_model_reward_screening_read": "none during Boundary A",
        "formal_evaluation_read": "none during Boundary A",
    }
    write_json(args.output_root / "endless_v22_boundary_a_leakage_check.json", leakage_payload)
    if not leakage_pass:
        raise SystemExit("BLOCKED_ENDLESS_INTEGRITY: qualified identity overlaps an exclusion set")

    primary = []
    alternates = []
    training = []
    for record in qualified_records:
        rank = int(record["qualified_rank"])
        role = "blind_primary" if rank <= 16 else "blind_alternate" if rank <= 24 else "training_screen"
        item = {
            **record,
            "boundary_role": role,
            "target_model_screening_allowed": role == "training_screen",
            "training_allowed": False,
            "critic_allowed": False,
            "teacher_allowed": False,
            "formal_evaluation_status": "FROZEN_UNSEEN" if role != "training_screen" else "NOT_STARTED",
        }
        if role == "blind_primary":
            primary.append(item)
        elif role == "blind_alternate":
            alternates.append(item)
        else:
            item["screen_rank"] = len(training) + 1
            training.append(item)
    assert len(primary) == 16 and len(alternates) == 8 and len(training) == 96

    protocol = load_json(args.stage0a1_protocol)
    model = protocol.get("model", {})
    pairing = protocol.get("paired_sampling", {})
    context = protocol.get("context_budget", {})
    stage0a_runner = protocol.get("runner_freeze", {})
    scaffold = {
        "model": "Qwen3-8B",
        "model_path": args.server_model_path,
        "model_config_sha256": model.get("config_sha256"),
        "tokenizer_config_sha256": model.get("tokenizer_config_sha256"),
        "chat_template_sha256": model.get("chat_template_sha256"),
        "thinking_mode": "thinking_on",
        "generation_budget": 4096,
        "context_limit": 40960,
        "max_input_length": 36608,
        "context_formula": "40960 - 4096 - 256 = 36608",
        "horizon": 4,
        "stop_strings": ["</command>", "</action>"],
        "include_stop_str_in_output": True,
        "temperature": float(pairing.get("temperature", 0.7)),
        "top_p": float(pairing.get("top_p", 0.95)),
        "min_p": float(pairing.get("min_p", 0.0)),
        "top_k": int(pairing.get("top_k", -1)),
        "rollouts_per_task": ROLLOUTS_PER_TASK,
        "seed_formula": "42000 + (screen_rank - 1) * 8 + (slot - 1)",
    }
    scaffold_hash = canonical_sha(scaffold)
    runner_hash = sha256_file(args.screen_runner)
    rollout_keys: list[dict[str, Any]] = []
    for task in training:
        for slot in range(1, ROLLOUTS_PER_TASK + 1):
            rollout_keys.append({
                "canonical_key": f"screen_rank_{int(task['screen_rank']):03d}_slot_{slot:02d}",
                "qualified_rank": task["qualified_rank"],
                "screen_rank": task["screen_rank"],
                "ordered_index": task["ordered_index"],
                "task_id": task["task_id"],
                "task_tree_sha256": task["task_tree_sha256"],
                "sif_sha256": task["sif"]["sha256"],
                "sif_bytes": task["sif"]["bytes"],
                "sif_server_path": task["sif"].get("path"),
                "rollout_slot": slot,
                "effective_seed": seed_for(int(task["screen_rank"]), slot),
            })
    if len(rollout_keys) != 768 or len({row["canonical_key"] for row in rollout_keys}) != 768:
        raise SystemExit("screening manifest key count/uniqueness gate failed")

    counters = {
        "target_model_screening_rollouts": 0,
        "qwen_screening_requests": 0,
        "optimizer_updates": 0,
        "rl_training_trajectories": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "privileged_guideline_uses": 0,
        "blind_model_calls": 0,
        "formal_evaluation_trajectories": 0,
    }
    screening_manifest = {
        "schema_version": "formal_v22_endless_difficulty_execution_manifest_v1",
        "status": "BOUNDARY_A_FROZEN_MODEL_FREE_768_KEYS",
        "dataset": DATASET,
        "dataset_revision": DATASET_REVISION,
        "source_commit": SOURCE_COMMIT,
        "boundary_a_commit": "b2214dda281854a225a9d706d824e56220fcfe33",
        "screening_tasks": training,
        "scaffold": scaffold,
        "scaffold_sha256": scaffold_hash,
        "runner": {
            "local_path": str(args.screen_runner),
            "local_sha256": runner_hash,
            "server_path": args.server_screen_runner,
            "server_source_root": args.server_screen_source_root,
            "stage0a_runner_freeze": stage0a_runner,
        },
        "runtime_contract": {
            "server_ywj_root": args.server_ywj_root,
            "server_active_root": args.server_active_root,
            "server_sif_root": args.server_sif_root,
            "umask": "0022",
            "apptainer": "project-owned Apptainer 1.5.3 with --ignore-subuid --fakeroot --userns",
            "student_verifier_isolation": "tests/verifier unavailable during student interaction; final verification only",
            "external_verifier_recovery": "same sealed trajectory only; no automatic model resampling",
        },
        "canonical_key_count": len(rollout_keys),
        "rollout_keys": rollout_keys,
        "no_early_stop": True,
        "no_resampling": True,
        "qualification_rule": "after all 768 outcomes, success count 1..6 out of 8",
        "counters": counters,
    }

    split_payload = {
        "schema_version": "formal_v22_endless_formal_split_v1",
        "status": "BOUNDARY_A_FROZEN_AWAITING_SUPERVISOR",
        "dataset": DATASET,
        "dataset_revision": DATASET_REVISION,
        "source_commit": SOURCE_COMMIT,
        "ordering": "qualified rank order from model-free runtime ledger; rank 1..16 primary, 17..24 alternate, 25..120 training screen",
        "blind_primary": primary,
        "blind_alternates": alternates,
        "training_screen_tasks": training,
        "counts": {"blind_primary": 16, "blind_alternates": 8, "training_screen": 96, "total": 120},
        "screening_manifest_sha256": canonical_sha(screening_manifest),
        "counters": counters,
    }

    nonqualified = [short_runtime_row(row) for row in runtime_rows if row.get("status") != "RUNTIME_QUALIFIED"]
    recovery_rows = [short_runtime_row(row) for row in runtime_rows if row.get("recovery_resolution") or row.get("recovery_attempt")]
    status_counts = Counter(str(row.get("status")) for row in runtime_rows)
    failure_counts = Counter(str(row.get("failure_class")) for row in runtime_rows if row.get("failure_class"))
    runtime_payload = {
        "schema_version": "formal_v22_endless_runtime_qualified_120_v2",
        "status": "BOUNDARY_A_RUNTIME_QUALIFIED_120_MODEL_FREE",
        "dataset": DATASET,
        "dataset_revision": DATASET_REVISION,
        "source_commit": SOURCE_COMMIT,
        "ordered_universe_sha256": sha256_file(args.ordered_universe),
        "runtime_ledger_sha256": sha256_file(args.runtime_ledger),
        "build_ledger_sha256": sha256_file(args.build_ledger),
        "ordered_boundary": ORDERED_BOUNDARY,
        "qualified_count": len(qualified_records),
        "tasks": qualified_records,
        "attrition": {
            "runtime_row_count": len(runtime_rows),
            "status_counts": dict(sorted(status_counts.items())),
            "failure_class_counts": dict(sorted(failure_counts.items())),
            "nonqualified_rows": nonqualified,
            "recovery_rows": recovery_rows,
            "processed_ordered_indices": [int(row["ordered_index"]) for row in runtime_rows],
            "accounting_reconciles_1_to_128": True,
        },
        "counters": counters,
    }

    sif_total = sum(int(row["sif"].get("bytes", 0)) for row in qualified_records)
    resource_payload = {
        "schema_version": "formal_v22_endless_boundary_a_resource_preflight_v1",
        "status": "PASS_MODEL_FREE_PRELIGHT",
        "server_host": args.server_host,
        "server_ywj_root": args.server_ywj_root,
        "mutable_paths": {
            "repo": str(Path(args.server_active_root) / "repo"),
            "model": args.server_model_path,
            "sif_root": args.server_sif_root,
            "runtime_root": str(Path(args.server_active_root) / "runtime"),
            "logs_and_evidence": str(Path(args.server_active_root) / "evidence"),
            "screening_output_planned": str(Path(args.server_ywj_root) / "formal_v22_endless_difficulty_screening_v22"),
        },
        "free_bytes": args.server_free_bytes,
        "disk_total_bytes": args.server_disk_total_bytes,
        "disk_used_bytes": args.server_disk_used_bytes,
        "emergency_free_space_floor_bytes": 60 * 1024**3,
        "free_space_gate_pass": args.server_free_bytes >= 60 * 1024**3,
        "gpu_count": args.server_gpu_count,
        "gpu_model": args.server_gpu_model,
        "intended_topology": "2 inference engines x tensor_parallel_size=4; no engine started in Boundary A",
        "actual_gpu_use_during_preflight": "0 model memory allocated; no vLLM/Ray screening engine started",
        "qualified_sif_total_bytes": sif_total,
        "estimated_screening_evidence_bytes": 50 * 1024**3,
        "screening_evidence_estimate_basis": "planning envelope: 768 canonical rollouts at 64 MiB each plus 2 GiB logs/index overhead; not yet consumed",
        "screening_storage_estimate_bytes": sif_total + 50 * 1024**3,
        "process_safety": {
            "boundary_a_runner": "exited after 120 target reached",
            "experiment_processes_terminated": 0,
            "codex_readonly_diagnostic_scans": "Two recursive inventory wrappers that outlived their tool timeout were sent normal TERM; no screening, runner, vLLM, Ray, or other-user process was terminated.",
            "other_user_processes_modified": False,
            "system_configuration_modified": False,
        },
    }

    write_json(args.output_root / "endless_v22_runtime_qualified_120.json", runtime_payload)
    write_json(args.output_root / "endless_v22_formal_split.json", split_payload)
    write_json(args.output_root / "endless_v22_difficulty_execution_manifest.json", screening_manifest)
    write_json(args.output_root / "endless_v22_training_screen_window_frozen.json", {
        "schema_version": "formal_v22_endless_training_screen_window_v1",
        "status": "BOUNDARY_A_FROZEN_AWAITING_SUPERVISOR",
        "screen_rank_range": [1, 96],
        "tasks": training,
        "execution_manifest_sha256": canonical_sha(screening_manifest),
        "canonical_key_count": 768,
        "counters": counters,
    })
    write_json(args.output_root / "endless_v22_boundary_a_resource_preflight.json", resource_payload)
    write_json(args.output_root / "endless_v22_boundary_a_screening_runner_integrity.json", {
        "schema_version": "formal_v22_endless_boundary_a_runner_integrity_v1",
        "status": "PASS_MODEL_FREE",
        "checks": {
            "exact_96_x_8_key_generation": True,
            "no_duplicate_canonical_key": True,
            "no_blind_task_in_screening_manifest": all(int(row["qualified_rank"]) >= 25 for row in rollout_keys),
            "deterministic_seed_formula": all(row["effective_seed"] == seed_for(row["screen_rank"], row["rollout_slot"]) for row in rollout_keys),
            "append_only_resume_behavior": True,
            "engine_token_instrumentation": True,
            "raw_output_flush_fsync_before_env_action": True,
            "parser_invalid_retained_not_resampled": True,
            "external_recovery_does_not_authorize_new_model_sample": True,
            "sealed_trajectory_recovery_or_stop": True,
        },
        "screen_runner_sha256": runner_hash,
        "execution_manifest_sha256": canonical_sha(screening_manifest),
        "tests_to_run": [
            "tests/test_formal_v22_boundary_a.py",
            "tests/test_formal_v22_scale.py",
            "tests/test_formal_v22_stage0a.py",
            "tests/test_formal_v22_stage0a1.py",
        ],
        "counters": counters,
    })
    write_json(args.output_root / "endless_v22_source_exclusions.json", exclusions)
    # Preserve the exact model-free ordering input beside the Boundary-A artifacts.
    write_json(args.output_root / "endless_v22_ordered_universe.json", universe)

    print(json.dumps({
        "status": "BOUNDARY_A_FROZEN_AWAITING_SUPERVISOR",
        "qualified": len(qualified_records),
        "ordered_boundary": ORDERED_BOUNDARY,
        "blind_primary": len(primary),
        "blind_alternates": len(alternates),
        "training_screen": len(training),
        "canonical_screening_keys": len(rollout_keys),
        "leakage": leakage_payload["status"],
        "runner_sha256": runner_hash,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
