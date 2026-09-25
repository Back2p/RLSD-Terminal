#!/usr/bin/env python3
"""Deterministic model-free qualification for Formal v2.3 H8 expansion batches.

This runner consumes the frozen clean candidate stream in ordered-index order,
qualifies candidates with the already-frozen offline r2 runtime, and stops
after freezing one batch of 32 tasks and 256 H8 keys. It never imports Qwen,
vLLM, Ray, a critic, a teacher, or an optimizer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
for candidate in (SCRIPT_DIR, PROJECT_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import formal_v22_endless_fresh_runtime_qualify as legacy_qualifier
import formal_v23_clean_pool_qualification as clean_pool
import formal_v23_r2_forward_only_phase_a as r2
import stage_endless_task_pool as task_staging
import formal_v23_task_family_classifier as family_classifier
import terminal_rlsd.termigen_env as termigen_env_module


DATASET_REVISION = "26ecf78458e7f756e4d06780d5fbf3dd78e91815"
SOURCE_COMMIT = "99f4c74b75faacf21e53d3dc01df170902e924cb"
START_AFTER_INDEX = 256
QUALIFIED_COUNT = 32
FIRST_SCREEN_RANK = 97
ROLLOUTS_PER_TASK = 8
SEED_BASE = 70000
MAX_ATTEMPTS_PER_CANDIDATE = 3  # first attempt + two bounded infra retries
EXPECTED_RUNTIME_SHA256 = "59c2a245379ae86564837c7f64b750e7b7381702826b0efc7cb9c5db25287032"
EXPECTED_RELAY_SHA256 = "b472e6c911859fea4214706c1249da2881ef1ba45766b670e4354d02abb9dab1"
EXPECTED_BUNDLE_FILE_SHA256 = "d6bf0cbd4baf0e72c182f356c1629bc92463e11e7f92d98111f35a638933ba08"
EXPECTED_BASE_SIF_SHA256 = "05ee501ee7f4e17e3d9403ceb0a5ee48a571fc65a70030317f2d49d828d427b1"
INTEGRITY_MARKERS = ("HASH", "INTEGRITY", "IDENTITY_MISMATCH", "OFFLINE_NETWORK_VIOLATION")
BUILD_NETWORK_MARKERS = (
    "temporary failure resolving", "could not resolve", "connection timed out",
    "network is unreachable", "failed to fetch", "could not connect",
    "tls handshake timeout", "connection reset by peer", "no route to host",
)
BUILD_DEFINITION_MARKERS = (
    "invalid definition file", "error parsing definition file",
    "while parsing definition file", "unknown section", "duplicate section",
    "definition file syntax error",
)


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


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def append_jsonl(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def implementation_identity(batch_number: int = 1) -> dict[str, Any]:
    modules = {
        "batch_qualification_runner": Path(__file__).resolve(),
        "r2_forward_only_runner": Path(r2.__file__).resolve(),
        "clean_pool_qualification": Path(clean_pool.__file__).resolve(),
        "canonical_runtime_qualifier": Path(legacy_qualifier.__file__).resolve(),
        "task_staging_projection": Path(task_staging.__file__).resolve(),
        "family_classifier": Path(family_classifier.__file__).resolve(),
        "termigen_environment": Path(termigen_env_module.__file__).resolve(),
    }
    records = {
        key: {"path": str(path), "bytes": path.stat().st_size, "sha256": sha256_file(path)}
        for key, path in modules.items()
    }
    identity_body = {"batch_number": batch_number, "modules": records}
    return {"schema_version": "formal_v23_h8_batch_qualification_implementation_identity_v1",
            **identity_body, "canonical_sha256": canonical_sha(identity_body)}


def candidate_stream_payload(universe: dict[str, Any], contamination: dict[str, Any],
                             universe_sha256: str, contamination_sha256: str) -> dict[str, Any]:
    if universe.get("status") != "FROZEN_MODEL_FREE_ORDER":
        raise RuntimeError("ordered universe is not frozen model-free")
    if universe.get("dataset_revision") != DATASET_REVISION:
        raise RuntimeError("ordered-universe dataset revision mismatch")
    if contamination.get("schema_version") != "formal_v22_clean_pool_provenance_contamination_ledger_v1":
        raise RuntimeError("unsupported contamination ledger schema")
    if contamination.get("status") != "MODEL_FREE_PROVISIONAL_LEDGER_SUPERVISOR_REVIEW_REQUIRED":
        raise RuntimeError("unexpected contamination-ledger status")

    ordered_rows = universe.get("tasks")
    contamination_rows = contamination.get("tasks")
    if not isinstance(ordered_rows, list) or not isinstance(contamination_rows, list):
        raise RuntimeError("missing ordered-universe or contamination rows")
    if len(ordered_rows) != int(universe.get("remaining_task_count", -1)):
        raise RuntimeError("ordered-universe task count mismatch")
    by_index: dict[int, dict[str, Any]] = {}
    for row in contamination_rows:
        source = row.get("source") or {}
        idx = int(source.get("ordered_index", -1))
        if idx in by_index:
            raise RuntimeError(f"duplicate contamination-ledger ordered index {idx}")
        by_index[idx] = row

    seen_indices: set[int] = set()
    seen_ids: set[str] = set()
    tasks: list[dict[str, Any]] = []
    for expected_idx, item in enumerate(ordered_rows, start=1):
        idx = int(item["ordered_index"])
        task_id = str(item["task_id"])
        if idx != expected_idx or idx in seen_indices or task_id in seen_ids:
            raise RuntimeError("ordered universe is not contiguous and unique")
        seen_indices.add(idx)
        seen_ids.add(task_id)
        ledger = by_index.get(idx)
        if ledger is None:
            raise RuntimeError(f"ordered index {idx} missing from contamination ledger")
        source = ledger.get("source") or {}
        if (ledger.get("task_id") != task_id
                or source.get("task_tree_sha256") != item.get("task_tree_sha256")
                or source.get("source_relative_path") != item.get("source_relative_path", task_id)):
            raise RuntimeError(f"ordered-universe/contamination identity mismatch at index {idx}")
        if idx <= START_AFTER_INDEX:
            continue
        flags = ledger.get("exposure_flags") or {}
        true_flags = sorted(key for key, value in flags.items() if value is True)
        eligible = bool((ledger.get("eligibility") or {}).get("eligible_for_new_train")) and not true_flags
        reasons = sorted(set((ledger.get("eligibility") or {}).get("reasons", [])) | set(true_flags))
        tasks.append({
            "ordered_index": idx,
            "task_id": task_id,
            "source_relative_path": item.get("source_relative_path", task_id),
            "task_tree_sha256": item["task_tree_sha256"],
            "eligible_for_batch1_qualification": eligible,
            "exclusion_reasons": reasons,
        })
    if set(by_index) != seen_indices:
        raise RuntimeError("contamination ledger and frozen ordered universe have different identity sets")

    body: dict[str, Any] = {
        "schema_version": "formal_v23_h8_batch1_clean_candidate_stream_v1",
        "status": "FROZEN_MODEL_FREE_ASCENDING_STREAM",
        "dataset_revision": DATASET_REVISION,
        "ordered_universe_sha256": universe_sha256,
        "contamination_ledger_sha256": contamination_sha256,
        "start_after_ordered_index": START_AFTER_INDEX,
        "selection_rule": "ascending ordered_index; retain only contamination-ledger eligible_for_new_train with no true exposure flags",
        "stream_record_count": len(tasks),
        "eligible_candidate_count": sum(row["eligible_for_batch1_qualification"] for row in tasks),
        "tasks": tasks,
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
    }
    body["canonical_manifest_sha256"] = canonical_sha(body)
    return body


def validate_candidate_stream(payload: dict[str, Any]) -> None:
    declared = payload.get("canonical_manifest_sha256")
    body = dict(payload)
    body.pop("canonical_manifest_sha256", None)
    if not isinstance(declared, str) or canonical_sha(body) != declared:
        raise RuntimeError("candidate-stream canonical hash mismatch")
    if payload.get("status") != "FROZEN_MODEL_FREE_ASCENDING_STREAM":
        raise RuntimeError("candidate stream is not model-free/frozen")
    tasks = payload.get("tasks")
    if not isinstance(tasks, list):
        raise RuntimeError("candidate stream tasks missing")
    indices = [int(row["ordered_index"]) for row in tasks]
    if indices != sorted(indices) or any(idx <= START_AFTER_INDEX for idx in indices):
        raise RuntimeError("candidate stream is not strictly ascending after boundary 256")
    if len({row["task_id"] for row in tasks}) != len(tasks):
        raise RuntimeError("duplicate task identity in candidate stream")


def validate_batch_parameters(batch_number: int, start_after_index: int,
                              first_screen_rank: int) -> None:
    if batch_number < 1:
        raise RuntimeError("batch number must be positive")
    if batch_number == 1 and start_after_index != START_AFTER_INDEX:
        raise RuntimeError("Batch-1 boundary is frozen at ordered_index 256")
    if batch_number == 2 and start_after_index != 290:
        raise RuntimeError("Batch-2 boundary is frozen at ordered_index 290")
    if batch_number > 1 and start_after_index < 290:
        raise RuntimeError("later batches must start strictly after the Batch-1 qualification window")
    expected_first_rank = FIRST_SCREEN_RANK + (batch_number - 1) * QUALIFIED_COUNT
    if first_screen_rank != expected_first_rank:
        raise RuntimeError(
            f"Batch-{batch_number} global rank range must start at {expected_first_rank}"
        )


def eligible_candidates_after(stream_rows: list[dict[str, Any]],
                               start_after_index: int) -> list[dict[str, Any]]:
    """Apply the batch boundary to the frozen, outcome-independent stream."""
    return [
        row for row in stream_rows
        if row.get("eligible_for_batch1_qualification") is True
        and int(row["ordered_index"]) > start_after_index
    ]


def effective_seed(screen_rank: int, slot: int) -> int:
    return SEED_BASE + (screen_rank - 1) * ROLLOUTS_PER_TASK + (slot - 1)


def source_for(task_id: str, source_bases: list[Path]) -> Path:
    candidates = [base / task_id for base in source_bases if (base / task_id).is_dir()]
    if len(candidates) != 1:
        raise RuntimeError(f"expected exactly one canonical source for {task_id}, found {candidates}")
    return candidates[0].resolve()


def verify_staged_projection(
    item: dict[str, Any], source: Path, destination: Path, base_sif: Path,
    expected_base_sif_sha256: str,
) -> dict[str, Any]:
    """Verify raw identity plus the byte-preserving SkyRL staging projection.

    Canonical Endless assets put container metadata under ``environment/``;
    the established SkyRL build context uses root-level compatibility files.
    The frozen staging script performs this fixed copy map. Its output tree is
    therefore deliberately not byte-for-byte tree-identical to the raw source.
    """
    clean_pool.validate_source(item, source, source)
    if clean_pool.tree_sha256(source) != str(item["task_tree_sha256"]):
        raise RuntimeError(f"canonical source tree hash mismatch: {source}")
    if not destination.is_dir():
        raise RuntimeError(f"missing staged task directory: {destination}")
    provenance_path = destination / "staging_provenance.json"
    if not provenance_path.is_file():
        raise RuntimeError(f"missing staging provenance: {provenance_path}")
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    if provenance.get("task_id") != item["task_id"]:
        raise RuntimeError(f"staging task identity mismatch: {destination}")
    if Path(str(provenance.get("source_task", ""))).resolve() != source.resolve():
        raise RuntimeError(f"staging source path mismatch: {destination}")
    if Path(str(provenance.get("output_task", ""))).resolve() != destination.resolve():
        raise RuntimeError(f"staging output path mismatch: {destination}")
    if provenance.get("verifier_bytes_unchanged") is not True:
        raise RuntimeError(f"staging provenance lacks byte-preservation assertion: {destination}")
    if not base_sif.is_file() or sha256_file(base_sif) != expected_base_sif_sha256:
        raise RuntimeError(f"base SIF identity mismatch: {base_sif}")
    if Path(str(provenance.get("base_sif", ""))).resolve() != base_sif.resolve():
        raise RuntimeError(f"staging base SIF path mismatch: {destination}")
    if provenance.get("base_sif_sha256") != expected_base_sif_sha256:
        raise RuntimeError(f"staging base SIF hash mismatch: {destination}")

    expected_destinations = {relative_destination for _, relative_destination in task_staging.FILE_MAP}
    if set(provenance.get("files", {})) != expected_destinations:
        raise RuntimeError(f"staging file map is incomplete or unexpected: {destination}")
    for relative_source, relative_destination in task_staging.FILE_MAP:
        source_file = source / relative_source
        staged_file = destination / relative_destination
        record = provenance["files"][relative_destination]
        if Path(str(record.get("source", ""))).resolve() != source_file.resolve():
            raise RuntimeError(f"staging source-file mapping mismatch: {relative_source}")
        source_hash = task_staging.sha256(source_file)
        if record.get("sha256") != source_hash or task_staging.sha256(staged_file) != source_hash:
            raise RuntimeError(f"staged bytes differ from frozen source: {relative_source}")

    base_link = destination / "ubuntu_22.04.sif"
    if not base_link.is_symlink() or base_link.resolve() != base_sif.resolve():
        raise RuntimeError(f"staged base SIF link mismatch: {base_link}")
    return provenance


def stage_verified_source(
    item: dict[str, Any], source: Path, destination: Path, base_sif: Path,
    expected_base_sif_sha256: str = EXPECTED_BASE_SIF_SHA256,
) -> dict[str, Any]:
    """Create or validate one deterministic, hash-bound staging projection."""
    clean_pool.validate_source(item, source, source)
    if destination.exists():
        return verify_staged_projection(item, source, destination, base_sif, expected_base_sif_sha256)
    destination.parent.mkdir(parents=True, exist_ok=True)
    task_staging.stage_one(source.parent, destination.parent, str(item["task_id"]), base_sif)
    return verify_staged_projection(item, source, destination, base_sif, expected_base_sif_sha256)


def status_is_integrity(status: str) -> bool:
    upper = status.upper()
    return any(marker in upper for marker in INTEGRITY_MARKERS)


def classify_build_failure_text(output: str) -> str:
    """Fail closed unless build output proves a known candidate or infra class."""
    normalized = output.lower()
    if "unable to open file container.def" in normalized or (
        "container.def" in normalized and "no such file or directory" in normalized
    ):
        return "RUNNER_STAGING_CONTRACT_FAILURE"
    if any(marker in normalized for marker in BUILD_NETWORK_MARKERS):
        return "EXTERNAL_INFRASTRUCTURE_FAILURE"
    if any(marker in normalized for marker in BUILD_DEFINITION_MARKERS):
        return "TASK_SPECIFIC_CONTAINER_DEFINITION_FAILURE"
    return "UNCLASSIFIED_BUILD_FAILURE"


def qualification_manifest_rows(rows: list[dict[str, Any]], ordered_by_index: dict[int, dict[str, Any]],
                                staged_by_index: dict[int, Path], source_by_index: dict[int, Path],
                                base_sif: Path, candidate_stream_sha256: str = "",
                                expected_base_sif_sha256: str = EXPECTED_BASE_SIF_SHA256,
                                code_identity: dict[str, Any] | None = None,
                                batch_number: int = 1,
                                start_after_index: int = START_AFTER_INDEX,
                                first_screen_rank: int = FIRST_SCREEN_RANK) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    validate_batch_parameters(batch_number, start_after_index, first_screen_rank)
    if len(rows) != QUALIFIED_COUNT:
        raise RuntimeError(f"expected {QUALIFIED_COUNT} qualified rows, got {len(rows)}")
    if len({int(row["ordered_index"]) for row in rows}) != QUALIFIED_COUNT:
        raise RuntimeError("duplicate ordered index in qualified batch")
    if [int(row["ordered_index"]) for row in rows] != sorted(int(row["ordered_index"]) for row in rows):
        raise RuntimeError("qualified batch is not in deterministic order")

    source_records: list[dict[str, Any]] = []
    type_records: list[dict[str, Any]] = []
    screen_tasks: list[dict[str, Any]] = []
    qualification_records: list[dict[str, Any]] = []
    for offset, row in enumerate(rows):
        rank = first_screen_rank + offset
        idx = int(row["ordered_index"])
        item = ordered_by_index[idx]
        task_id = str(item["task_id"])
        task_dir = staged_by_index[idx]
        source_dir = source_by_index[idx]
        if row.get("status") != "RUNTIME_QUALIFIED" or not r2.gate_pass(
                row, EXPECTED_RUNTIME_SHA256, EXPECTED_RELAY_SHA256):
            raise RuntimeError(f"non-qualified task entered Batch-{batch_number} freeze: {idx}/{task_id}")
        if row.get("task_id") != task_id or row.get("source_task_tree_sha256") != item["task_tree_sha256"]:
            raise RuntimeError(f"qualified-row identity mismatch at {idx}/{task_id}")
        verify_staged_projection(item, source_dir, task_dir, base_sif, expected_base_sif_sha256)
        instruction, metadata_hashes = family_classifier.load_text(task_dir)
        family, matched = family_classifier.classify(instruction)
        type_record = {
            "screen_rank": rank,
            "ordered_index": idx,
            "task_id": task_id,
            "source_relative_path": item.get("source_relative_path", task_id),
            "task_tree_sha256": item["task_tree_sha256"],
            "primary_family": family,
            "matched_features": matched,
            "metadata_sha256": hashlib.sha256(instruction.encode("utf-8")).hexdigest(),
            "metadata_file_sha256": metadata_hashes,
            "outcome_independent": True,
        }
        type_hash = canonical_sha(type_record)
        sif = dict(row["sif"])
        sif_path = Path(str(sif["path"]))
        if not sif_path.is_file() or sif_path.stat().st_size != int(sif["bytes"]) or sha256_file(sif_path) != sif["sha256"]:
            raise RuntimeError(f"frozen SIF identity mismatch for {task_id}")
        source_record = {
            "screen_rank": rank,
            "qualified_rank": offset + 1,
            "ordered_index": idx,
            "task_id": task_id,
            "source_relative_path": item.get("source_relative_path", task_id),
            "canonical_source_path": row["canonical_source_path"],
            "staged_source_path": str(task_dir),
            "task_tree_sha256": item["task_tree_sha256"],
            "metadata_file_sha256": metadata_hashes,
            "sif": sif,
            "qualification_status": row["status"],
            "qualification_row_sha256": hashlib.sha256(
                json.dumps(row, sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest(),
            "runtime_version": row["runtime_version"],
            "runtime_manifest_sha256": row["runtime_manifest_sha256"],
            "relay_version": row["relay_version"],
            "relay_manifest_sha256": row["relay_manifest_sha256"],
            "timeout_contract": row["timeout_contract"],
        }
        screen_task = {
            "screen_rank": rank,
            "boundary_role": "training_screen",
            "target_model_screening_allowed": True,
            "ordered_index": idx,
            "qualified_rank": offset + 1,
            "task_id": task_id,
            "source_relative_task_path": item.get("source_relative_path", task_id),
            "task_tree_sha256": item["task_tree_sha256"],
            "primary_family": family,
            "type_record_sha256": type_hash,
            "sif": {"path": sif["path"], "bytes": int(sif["bytes"]), "sha256": sif["sha256"]},
        }
        source_records.append(source_record)
        type_records.append(type_record)
        screen_tasks.append(screen_task)
        qualification_records.append({
            "qualified_rank": offset + 1,
            "screen_rank": rank,
            "ordered_index": idx,
            "task_id": task_id,
            "task_tree_sha256": item["task_tree_sha256"],
            "qualification_row_sha256": source_record["qualification_row_sha256"],
            "qualification_status": row["status"],
            "attempt_count": int(row.get("attempt_count", 1)),
            "sif": sif,
        })

    counters = {
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
        "blind_evaluation_trajectories": 0,
    }
    runtime_identity = {
        "runtime_version": rows[0]["runtime_version"],
        "runtime_manifest_sha256": rows[0]["runtime_manifest_sha256"],
        "relay_version": rows[0]["relay_version"],
        "relay_manifest_sha256": rows[0]["relay_manifest_sha256"],
    }
    classifier_sha = sha256_file(Path(family_classifier.__file__))
    implementation_sha = str((code_identity or {}).get("canonical_sha256", ""))
    qualification = {
        "schema_version": f"formal_v23_h8_batch{batch_number}_runtime_qualification_manifest_v1",
        "status": f"BATCH{batch_number}_32_RUNTIME_QUALIFIED_MODEL_FREE",
        "dataset_revision": DATASET_REVISION,
        "source_commit": SOURCE_COMMIT,
        "ordered_index_start_exclusive": start_after_index,
        "candidate_stream_sha256": candidate_stream_sha256,
        "implementation_identity_sha256": implementation_sha,
        "selection": "first 32 RUNTIME_QUALIFIED candidates in frozen eligible ordered stream",
        "runtime_identity": runtime_identity,
        "classifier_version": family_classifier.RULE_VERSION,
        "classifier_script_sha256": classifier_sha,
        "records": qualification_records,
        "counters": counters,
    }
    typed = {
        "schema_version": f"formal_v23_h8_batch{batch_number}_candidate_type_manifest_v1",
        "status": f"FROZEN_MODEL_FREE_BEFORE_BATCH{batch_number}_QWEN",
        "classifier_version": family_classifier.RULE_VERSION,
        "classifier_script_sha256": classifier_sha,
        "candidate_stream_sha256": candidate_stream_sha256,
        "implementation_identity_sha256": implementation_sha,
        "family_order": family_classifier.FAMILY_ORDER,
        "rule_precedence": [family for family, _ in family_classifier.RULES],
        "records": type_records,
        "model_calls_before_freeze": 0,
        "reward_observations_before_freeze": 0,
    }
    typed["canonical_manifest_sha256"] = canonical_sha(typed)
    source_resolution = {
        "schema_version": f"formal_v23_h8_batch{batch_number}_source_resolution_manifest_v1",
        "status": f"BATCH{batch_number}_SOURCE_HASH_PREFLIGHT_PASS_MODEL_FREE",
        "dataset_revision": DATASET_REVISION,
        "candidate_stream_sha256": candidate_stream_sha256,
        "implementation_identity_sha256": implementation_sha,
        "runtime_identity": runtime_identity,
        "records": source_records,
        "counters": counters,
    }
    screen_manifest = {
        "schema_version": "formal_v23_h8_diversity_screen_execution_manifest_v1",
        "status": f"FORMAL_V23_H8_BATCH{batch_number}_SCREEN_FROZEN_MODEL_FREE_256_KEYS",
        "dataset_revision": DATASET_REVISION,
        "source_commit": SOURCE_COMMIT,
        "batch_number": batch_number,
        "candidate_stream_sha256": candidate_stream_sha256,
        "implementation_identity_sha256": implementation_sha,
        "runtime_identity": runtime_identity,
        "formal_horizon": "H8",
        "rollouts_per_task": ROLLOUTS_PER_TASK,
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
        "blind_evaluation_trajectories": 0,
        "screening_tasks": screen_tasks,
        "rollout_keys": [],
        "seed_formula": "70000 + (screen_rank - 1) * 8 + (rollout_slot - 1)",
        "difficulty_bands": {"FLOOR": "0/8", "HARD_RESERVE": "1/8", "CORE_MIXED": "2..6/8", "NEAR_CEILING": "7..8/8"},
        "type_manifest_sha256": None,
        "qualification_manifest_sha256": None,
        "source_resolution_manifest_sha256": None,
    }
    for task in screen_tasks:
        rank = int(task["screen_rank"])
        for slot in range(1, ROLLOUTS_PER_TASK + 1):
            screen_manifest["rollout_keys"].append({
                "canonical_key": f"screen_rank_{rank:03d}_slot_{slot:02d}",
                "screen_rank": rank,
                "rollout_slot": slot,
                "task_id": task["task_id"],
                "ordered_index": task["ordered_index"],
                "qualified_rank": task["qualified_rank"],
                "task_tree_sha256": task["task_tree_sha256"],
                "sif_sha256": task["sif"]["sha256"],
                "sif_bytes": task["sif"]["bytes"],
                "sif_server_path": task["sif"]["path"],
                "effective_seed": effective_seed(rank, slot),
            })
    return qualification, typed, source_resolution, screen_manifest


def seal_batch_manifests(root: Path, rows: list[dict[str, Any]], ordered_by_index: dict[int, dict[str, Any]],
                         staged_by_index: dict[int, Path], source_by_index: dict[int, Path],
                         base_sif: Path, candidate_stream_sha256: str,
                         code_identity: dict[str, Any],
                         expected_base_sif_sha256: str = EXPECTED_BASE_SIF_SHA256,
                         batch_number: int = 1,
                         start_after_index: int = START_AFTER_INDEX,
                         first_screen_rank: int = FIRST_SCREEN_RANK) -> dict[str, Any]:
    qualification, typed, source_resolution, screen_manifest = qualification_manifest_rows(
        rows, ordered_by_index, staged_by_index, source_by_index, base_sif,
        candidate_stream_sha256, expected_base_sif_sha256, code_identity,
        batch_number, start_after_index, first_screen_rank
    )
    manifests = root / "evidence" / "manifests"
    manifests.mkdir(parents=True, exist_ok=True)
    batch_prefix = f"formal_v23_h8_batch{batch_number}"
    paths = {
        "qualification": manifests / f"{batch_prefix}_qualification_manifest.json",
        "types": manifests / f"{batch_prefix}_candidate_type_manifest.json",
        "source_resolution": manifests / f"{batch_prefix}_source_resolution_manifest.json",
        "screening": manifests / f"{batch_prefix}_screen_execution_manifest.json",
    }
    atomic_json(paths["qualification"], qualification)
    atomic_json(paths["types"], typed)
    source_resolution["type_manifest_sha256"] = sha256_file(paths["types"])
    atomic_json(paths["source_resolution"], source_resolution)
    screen_manifest["type_manifest_sha256"] = sha256_file(paths["types"])
    screen_manifest["qualification_manifest_sha256"] = sha256_file(paths["qualification"])
    screen_manifest["source_resolution_manifest_sha256"] = sha256_file(paths["source_resolution"])
    screen_manifest["canonical_manifest_sha256"] = canonical_sha({k: v for k, v in screen_manifest.items() if k != "canonical_manifest_sha256"})
    atomic_json(paths["screening"], screen_manifest)

    # Re-open and mechanically cross-check the complete frozen key lattice.
    frozen = json.loads(paths["screening"].read_text(encoding="utf-8"))
    body = dict(frozen)
    declared = body.pop("canonical_manifest_sha256")
    if canonical_sha(body) != declared:
        raise RuntimeError("screening manifest canonical hash failed after write")
    tasks_by_rank = {int(task["screen_rank"]): task for task in frozen["screening_tasks"]}
    final_screen_rank = first_screen_rank + QUALIFIED_COUNT - 1
    expected_cells = {
        (rank, slot)
        for rank in range(first_screen_rank, final_screen_rank + 1)
        for slot in range(1, ROLLOUTS_PER_TASK + 1)
    }
    seen_cells: set[tuple[int, int]] = set()
    for key in frozen["rollout_keys"]:
        cell = int(key["screen_rank"]), int(key["rollout_slot"])
        if cell not in expected_cells or cell in seen_cells:
            raise RuntimeError(f"duplicate or invalid Batch-{batch_number} rollout cell: {cell}")
        seen_cells.add(cell)
        task = tasks_by_rank[cell[0]]
        expected = {
            "canonical_key": f"screen_rank_{cell[0]:03d}_slot_{cell[1]:02d}",
            "task_id": task["task_id"], "ordered_index": task["ordered_index"],
            "qualified_rank": task["qualified_rank"], "task_tree_sha256": task["task_tree_sha256"],
            "sif_sha256": task["sif"]["sha256"], "sif_bytes": task["sif"]["bytes"],
            "sif_server_path": task["sif"]["path"], "effective_seed": effective_seed(*cell),
        }
        if any(key.get(field) != value for field, value in expected.items()):
            raise RuntimeError(f"Batch-{batch_number} rollout-key cross-check failed at {cell}")
    if seen_cells != expected_cells or len(frozen["rollout_keys"]) != QUALIFIED_COUNT * ROLLOUTS_PER_TASK:
        raise RuntimeError(f"Batch-{batch_number} rollout key lattice is not exactly 32x8")
    summary = {
        "schema_version": f"formal_v23_h8_batch{batch_number}_pre_qwen_freeze_summary_v1",
        "status": f"BATCH{batch_number}_PRE_QWEN_FREEZE_READY_STOP",
        "batch_number": batch_number,
        "task_count": QUALIFIED_COUNT,
        "screen_rank_range": [first_screen_rank, final_screen_rank],
        "ordered_index_range": [int(rows[0]["ordered_index"]), int(rows[-1]["ordered_index"])],
        "rollout_key_count": 256,
        "seed_range": [effective_seed(first_screen_rank, 1),
                       effective_seed(final_screen_rank, ROLLOUTS_PER_TASK)],
        "manifest_hashes": {name: sha256_file(path) for name, path in paths.items()},
        "screening_manifest_canonical_sha256": declared,
        "implementation_identity_sha256": code_identity["canonical_sha256"],
        "family_counts": {family: sum(record["primary_family"] == family for record in typed["records"]) for family in family_classifier.FAMILY_ORDER},
        "counters": {
            "model_calls": 0, "target_model_reward_rollouts": 0, "optimizer_updates": 0,
            "critic_calls": 0, "teacher_forwards": 0, "formal_evaluation_trajectories": 0,
            "blind_evaluation_trajectories": 0,
        },
        "next_action": (
            f"commit and push Batch-{batch_number} manifests plus ledgers; "
            "do not call Qwen before that commit is on main"
        ),
    }
    atomic_json(root / "evidence" / f"batch{batch_number}_pre_qwen_freeze_summary.json", summary)
    return summary


def run(args: argparse.Namespace) -> int:
    os.umask(0o022)
    validate_batch_parameters(
        args.batch_number, args.start_after_ordered_index, args.first_screen_rank
    )
    batch_label = f"batch{args.batch_number}"
    batch_label_upper = f"BATCH{args.batch_number}"
    root = args.root.resolve()
    base_sif = args.base_sif.resolve()
    if not base_sif.is_file() or sha256_file(base_sif) != EXPECTED_BASE_SIF_SHA256:
        raise RuntimeError(f"{batch_label_upper} base SIF failed frozen identity gate: {base_sif}")
    resumable_ledger = root / "evidence" / "qualification_attempts.jsonl"
    operational_roots = ("attempts", "build_attempts", "sif", "staged", "evidence", "logs", "cache", "tmp")
    nonempty_operational_roots = [
        root / name for name in operational_roots
        if (root / name).is_dir() and any((root / name).iterdir())
    ]
    if nonempty_operational_roots and not resumable_ledger.is_file():
        raise RuntimeError(
            f"qualification output contains operational artifacts but has no resumable ledger: "
            f"{nonempty_operational_roots}"
        )
    for relative in operational_roots:
        (root / relative).mkdir(parents=True, exist_ok=True)

    stream = json.loads(args.candidate_stream.read_text(encoding="utf-8"))
    validate_candidate_stream(stream)
    universe_bytes = args.ordered_universe.read_bytes()
    contamination_bytes = args.contamination_ledger.read_bytes()
    if hashlib.sha256(universe_bytes).hexdigest() != stream["ordered_universe_sha256"]:
        raise RuntimeError("ordered universe differs from frozen candidate stream")
    if hashlib.sha256(contamination_bytes).hexdigest() != stream["contamination_ledger_sha256"]:
        raise RuntimeError("contamination ledger differs from frozen candidate stream")
    universe = json.loads(universe_bytes)
    ordered_by_index = {int(row["ordered_index"]): row for row in universe["tasks"]}
    candidate_rows = eligible_candidates_after(
        stream["tasks"], args.start_after_ordered_index
    )
    source_bases = [path.resolve() for path in args.source_base]
    bundle = args.bundle.resolve()
    bundle_manifest_path = root / "evidence" / "r2_offline_bundle_manifest.json"
    bundle_manifest = r2.make_bundle_manifest(bundle, bundle_manifest_path)
    runtime_sha = str(bundle_manifest["manifest_sha256"])
    relay_sha = r2.canonical_sha({
        "runtime_manifest_sha256": runtime_sha,
        "relay_version": r2.R2_RELAY_VERSION,
        "relay": bundle_manifest["relay_root_local_bin"],
        "uv_cache_seed": bundle_manifest["uv_cache_seed"],
    })
    bundle_file_sha = sha256_file(bundle_manifest_path)
    identity = {"runtime_manifest_sha256": runtime_sha, "relay_manifest_sha256": relay_sha,
                "bundle_manifest_file_sha256": bundle_file_sha}
    expected_identity = {"runtime_manifest_sha256": EXPECTED_RUNTIME_SHA256,
                         "relay_manifest_sha256": EXPECTED_RELAY_SHA256,
                         "bundle_manifest_file_sha256": EXPECTED_BUNDLE_FILE_SHA256}
    if identity != expected_identity:
        raise RuntimeError(f"r2 runtime identity mismatch: {identity}")
    atomic_json(root / "evidence" / "r2_runtime_identity.json", identity)
    code_identity = implementation_identity(args.batch_number)
    atomic_json(root / "evidence" / "implementation_identity.json", code_identity)

    attempts_path = root / "evidence" / "qualification_attempts.jsonl"
    builds_path = root / "evidence" / "build_attempts.jsonl"
    events_path = root / "evidence" / "events.jsonl"
    existing_attempts = read_jsonl(attempts_path)
    existing_builds = read_jsonl(builds_path)
    attempts_by_id: dict[str, list[dict[str, Any]]] = {}
    for row in existing_attempts:
        if row.get("status") == "RUNTIME_QUALIFIED" and row.get("gate_pass") is not True:
            raise RuntimeError(f"previous RUNTIME_QUALIFIED row failed the frozen gate: {row.get('task_id')}")
        attempts_by_id.setdefault(str(row["task_id"]), []).append(row)
    latest_build_by_id: dict[str, dict[str, Any]] = {}
    for row in existing_builds:
        latest_build_by_id[str(row["task_id"])] = row
        if row.get("status") not in {"BUILD_PASS", "REUSED_EXISTING_SIF"} and row.get("failure_classification") not in {
            "EXTERNAL_INFRASTRUCTURE_FAILURE", "TASK_SPECIFIC_CONTAINER_DEFINITION_FAILURE",
        }:
            raise RuntimeError(
                "previous build failure has no frozen retry/exclusion classification; "
                f"manual review required for {row.get('ordered_index')}/{row.get('task_id')}"
            )
    accepted: list[dict[str, Any]] = []
    staged_by_index: dict[int, Path] = {}
    source_by_index: dict[int, Path] = {}
    terminal_exclusions = [row for row in read_jsonl(root / "evidence" / "candidate_dispositions.jsonl")]
    dispositions_by_id = {str(row["task_id"]): row for row in terminal_exclusions}

    for stream_row in candidate_rows:
        if len(accepted) == QUALIFIED_COUNT:
            break
        idx = int(stream_row["ordered_index"])
        task_id = str(stream_row["task_id"])
        item = ordered_by_index[idx]
        if item["task_id"] != task_id or item["task_tree_sha256"] != stream_row["task_tree_sha256"]:
            raise RuntimeError(f"candidate stream/universe identity mismatch at {idx}")
        source_dir = source_for(task_id, source_bases)
        staged_dir = root / "staged" / task_id
        clean_pool.validate_source(item, source_dir, source_dir)
        stage_verified_source(item, source_dir, staged_dir, base_sif)
        staged_by_index[idx] = staged_dir
        source_by_index[idx] = source_dir

        prior = attempts_by_id.get(task_id, [])
        qualified = next((row for row in prior if row.get("status") == "RUNTIME_QUALIFIED" and row.get("gate_pass") is True), None)
        if qualified:
            sif_path = Path(qualified["sif"]["path"])
            if not sif_path.is_file() or sif_path.stat().st_size != int(qualified["sif"]["bytes"]) or sha256_file(sif_path) != qualified["sif"]["sha256"]:
                raise RuntimeError(f"previously qualified candidate SIF integrity mismatch: {task_id}")
            accepted.append({**qualified, "attempt_count": len(prior)})
            continue
        if task_id in dispositions_by_id and dispositions_by_id[task_id].get("terminal") is True:
            continue

        build_record = latest_build_by_id.get(task_id)
        sif_path: Path | None = None
        if build_record and build_record.get("status") == "BUILD_PASS":
            candidate_sif = Path(str(build_record["sif_path"]))
            if candidate_sif.is_file() and candidate_sif.stat().st_size == int(build_record["sif_bytes"]) and sha256_file(candidate_sif) == build_record["sif_sha256"]:
                sif_path = candidate_sif
            else:
                raise RuntimeError(f"previous successful build SIF integrity mismatch: {task_id}")
        if sif_path is None:
            prior_build_count = sum(1 for row in existing_builds if row.get("task_id") == task_id)
            task_specific_build_failure = False
            for build_no in range(prior_build_count + 1, MAX_ATTEMPTS_PER_CANDIDATE + 1):
                attempt_sif = root / "build_attempts" / f"{idx:04d}_{task_id}_attempt{build_no}.sif"
                build_log = root / "logs" / f"{idx:04d}_{task_id}_build_attempt{build_no}.log"
                if attempt_sif.exists():
                    raise RuntimeError(f"orphan SIF build artifact requires review: {attempt_sif}")
                build = clean_pool.build_sif(
                    root=root, task_id=task_id, task_dir=staged_dir, sif_path=attempt_sif,
                    apptainer=args.apptainer, log_path=build_log, timeout_s=args.build_timeout_s,
                )
                if build.get("status") == "BUILD_TIMEOUT_INFRA_REVIEW":
                    failure_class = "EXTERNAL_INFRASTRUCTURE_FAILURE"
                elif build.get("status") != "BUILD_PASS":
                    log_text = Path(str(build.get("log_path", build_log))).read_text(
                        encoding="utf-8", errors="replace"
                    ) if Path(str(build.get("log_path", build_log))).is_file() else ""
                    failure_class = classify_build_failure_text(log_text)
                else:
                    failure_class = "NONE"
                build_record = {
                    "ordered_index": idx, "task_id": task_id, "attempt": build_no,
                    "failure_classification": failure_class,
                    "canonical_source_path": str(source_dir),
                    "source_task_tree_sha256": item["task_tree_sha256"],
                    "staging_provenance_sha256": sha256_file(staged_dir / "staging_provenance.json"),
                    "base_sif_path": str(base_sif),
                    "base_sif_sha256": EXPECTED_BASE_SIF_SHA256,
                    **build,
                }
                append_jsonl(builds_path, build_record)
                existing_builds.append(build_record)
                latest_build_by_id[task_id] = build_record
                append_jsonl(events_path, {
                    "event": "sif_build_attempt", "ordered_index": idx,
                    "task_id": task_id, "attempt": build_no,
                    "status": build.get("status"),
                    "failure_classification": failure_class,
                    "timestamp_utc": time.time(),
                })
                if build.get("status") == "BUILD_PASS":
                    sif_path = attempt_sif
                    break
                if status_is_integrity(str(build.get("status", ""))):
                    raise RuntimeError(f"build integrity failure at {idx}/{task_id}: {build.get('status')}")
                if failure_class == "TASK_SPECIFIC_CONTAINER_DEFINITION_FAILURE":
                    append_jsonl(root / "evidence" / "candidate_dispositions.jsonl", {
                        "ordered_index": idx, "task_id": task_id,
                        "status": failure_class, "terminal": True,
                        "attempt_count": build_no,
                        "failure_log_path": str(build_log),
                        "failure_log_sha256": sha256_file(build_log),
                        "model_calls": 0,
                    })
                    dispositions_by_id[task_id] = {"terminal": True}
                    task_specific_build_failure = True
                    break
                if failure_class != "EXTERNAL_INFRASTRUCTURE_FAILURE":
                    blocked_status = (
                        f"{batch_label_upper}_STAGING_CONTRACT_BLOCKED"
                        if failure_class == "RUNNER_STAGING_CONTRACT_FAILURE"
                        else f"{batch_label_upper}_BUILD_FAILURE_UNCLASSIFIED_BLOCKED"
                    )
                    atomic_json(root / "evidence" / "state.json", {
                        "status": blocked_status,
                        "ordered_index": idx, "task_id": task_id,
                        "build_status": build.get("status"),
                        "failure_classification": failure_class,
                        "failure_log_path": str(build_log),
                        "failure_log_sha256": sha256_file(build_log),
                        "counters": {
                            "model_calls": 0, "target_model_reward_rollouts": 0,
                            "optimizer_updates": 0, "critic_calls": 0,
                            "teacher_forwards": 0, "formal_evaluation_trajectories": 0,
                        },
                    })
                    raise RuntimeError(f"unclassified/non-infrastructure build failure at {idx}/{task_id}: {failure_class}")
            if sif_path is None:
                if task_specific_build_failure:
                    continue
                if latest_build_by_id.get(task_id, {}).get("failure_classification") != "EXTERNAL_INFRASTRUCTURE_FAILURE":
                    raise RuntimeError(f"candidate build ended without a qualified SIF: {idx}/{task_id}")
                append_jsonl(root / "evidence" / "candidate_dispositions.jsonl", {
                    "ordered_index": idx, "task_id": task_id,
                    "status": "EXCLUDED_UNSTABLE_BUILD_AFTER_BOUNDED_INFRA_ATTEMPTS",
                    "last_observed_status": latest_build_by_id.get(task_id, {}).get("status"),
                    "last_failure_classification": latest_build_by_id.get(task_id, {}).get("failure_classification"),
                    "terminal": True,
                    "build_attempt_count": sum(1 for row in existing_builds if row.get("task_id") == task_id),
                    "model_calls": 0,
                })
                dispositions_by_id[task_id] = {"terminal": True}
                continue
        if sif_path is None:
            continue

        used_attempts = len(prior)
        terminal_failure = False
        while used_attempts < MAX_ATTEMPTS_PER_CANDIDATE:
            attempt_no = used_attempts + 1
            label = f"{batch_label}_{idx:04d}_{task_id}_attempt{attempt_no}"
            row = r2.run_qualification(
                root=root,
                task={**item, "source_relative_path": stream_row["source_relative_path"]},
                task_dir=staged_dir, sif=sif_path, bundle=bundle, apptainer=args.apptainer,
                runtime_manifest_sha256=runtime_sha, relay_manifest_sha256=relay_sha,
                attempt_label=label,
            )
            row["canonical_source_path"] = str(source_dir)
            row["staged_source_path"] = str(staged_dir)
            row["attempt_number"] = attempt_no
            row["attempt_count"] = attempt_no
            row["gate_pass"] = bool(r2.gate_pass(row, runtime_sha, relay_sha))
            row["sif"] = {"path": str(sif_path), "bytes": sif_path.stat().st_size, "sha256": sha256_file(sif_path)}
            append_jsonl(attempts_path, row)
            existing_attempts.append(row)
            attempts_by_id.setdefault(task_id, []).append(row)
            append_jsonl(events_path, {"event": "runtime_qualification_attempt", "ordered_index": idx, "task_id": task_id, "attempt": attempt_no, "status": row.get("status"), "gate_pass": row["gate_pass"], "timestamp_utc": time.time()})
            print(json.dumps({"ordered_index": idx, "task_id": task_id, "attempt": attempt_no, "status": row.get("status"), "gate_pass": row["gate_pass"]}, sort_keys=True), flush=True)
            used_attempts = attempt_no
            status = str(row.get("status", ""))
            if status_is_integrity(status):
                raise RuntimeError(f"integrity/protocol violation at {idx}/{task_id}: {status}")
            if status == "RUNTIME_QUALIFIED":
                if not row["gate_pass"]:
                    raise RuntimeError(f"qualification evidence failed frozen r2 gate at {idx}/{task_id}")
                accepted.append({**row, "attempt_count": used_attempts})
                break
            if clean_pool.is_candidate_specific_failure(row):
                append_jsonl(root / "evidence" / "candidate_dispositions.jsonl", {
                    "ordered_index": idx, "task_id": task_id, "status": status,
                    "terminal": True, "attempt_count": used_attempts, "model_calls": 0,
                })
                dispositions_by_id[task_id] = {"terminal": True}
                terminal_failure = True
                break
            if used_attempts >= MAX_ATTEMPTS_PER_CANDIDATE:
                append_jsonl(root / "evidence" / "candidate_dispositions.jsonl", {
                    "ordered_index": idx, "task_id": task_id,
                    "status": "EXCLUDED_UNSTABLE_RUNTIME_CANDIDATE",
                    "last_observed_status": status, "terminal": True,
                    "attempt_count": used_attempts, "model_calls": 0,
                })
                dispositions_by_id[task_id] = {"terminal": True}
                terminal_failure = True
                break
        if not terminal_failure and used_attempts == 0:
            raise RuntimeError(f"candidate processing ended without an attempt: {task_id}")

    if len(accepted) < QUALIFIED_COUNT:
        atomic_json(root / "evidence" / "state.json", {
            "status": f"{batch_label_upper}_QUALIFICATION_INCOMPLETE",
            "batch_number": args.batch_number,
            "start_after_ordered_index": args.start_after_ordered_index,
            "qualified_count": len(accepted), "required_count": QUALIFIED_COUNT,
            "next_screen_rank": args.first_screen_rank,
            "last_ordered_index": max((int(row["ordered_index"]) for row in accepted), default=None),
            "counters": {"model_calls": 0, "target_model_reward_rollouts": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0, "formal_evaluation_trajectories": 0},
        })
        return 3

    selected = sorted(accepted, key=lambda row: int(row["ordered_index"]))[:QUALIFIED_COUNT]
    if len(selected) != QUALIFIED_COUNT:
        raise RuntimeError("selected candidate count mismatch")
    summary = seal_batch_manifests(root, selected, ordered_by_index, staged_by_index,
                                   source_by_index, base_sif,
                                   stream["canonical_manifest_sha256"], code_identity,
                                   batch_number=args.batch_number,
                                   start_after_index=args.start_after_ordered_index,
                                   first_screen_rank=args.first_screen_rank)
    atomic_json(root / "evidence" / "state.json", summary)
    print(json.dumps(summary, sort_keys=True), flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-number", type=int, default=1)
    parser.add_argument("--start-after-ordered-index", type=int, default=START_AFTER_INDEX)
    parser.add_argument("--first-screen-rank", type=int, default=FIRST_SCREEN_RANK)
    parser.add_argument("--make-candidate-stream", action="store_true")
    parser.add_argument("--ordered-universe", type=Path, required=True)
    parser.add_argument("--contamination-ledger", type=Path, required=True)
    parser.add_argument("--candidate-stream", type=Path)
    parser.add_argument("--output-candidate-stream", type=Path)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--source-base", type=Path, action="append", default=[])
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--apptainer", type=Path)
    parser.add_argument("--base-sif", type=Path)
    parser.add_argument("--build-timeout-s", type=float, default=1800.0)
    args = parser.parse_args()
    if args.make_candidate_stream:
        if not args.output_candidate_stream:
            parser.error("--output-candidate-stream is required with --make-candidate-stream")
        universe_bytes = args.ordered_universe.read_bytes()
        contamination_bytes = args.contamination_ledger.read_bytes()
        payload = candidate_stream_payload(
            json.loads(universe_bytes), json.loads(contamination_bytes),
            hashlib.sha256(universe_bytes).hexdigest(), hashlib.sha256(contamination_bytes).hexdigest(),
        )
        if args.output_candidate_stream.exists():
            raise RuntimeError(f"refusing to overwrite existing candidate stream: {args.output_candidate_stream}")
        atomic_json(args.output_candidate_stream, payload)
        print(json.dumps({"candidate_count": payload["eligible_candidate_count"], "stream_count": payload["stream_record_count"], "sha256": payload["canonical_manifest_sha256"]}, sort_keys=True))
        return 0
    required = (args.candidate_stream, args.root, args.bundle, args.apptainer, args.base_sif)
    if any(value is None for value in required) or not args.source_base:
        parser.error("run mode requires --candidate-stream, --root, --bundle, --apptainer, --base-sif, and at least one --source-base")
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
