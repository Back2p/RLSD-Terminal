#!/usr/bin/env python3
"""Frozen, read-only Qwen difficulty screening for Formal v2.3 Endless.

This runner is intentionally separate from training.  It accepts only the
post-Phase-A 96-task training-screen manifest, executes exactly eight
seeded rollouts per task, fsyncs the raw turn journal before every environment
step through the validated Stage 0A generator, and fsyncs one canonical JSONL
outcome after each completed rollout.  Any inference/lifecycle exception stops
without resampling the affected slot.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from typing import Any
from uuid import uuid4


SOURCE_COMMIT = "99f4c74b75faacf21e53d3dc01df170902e924cb"
DATASET_REVISION = "26ecf78458e7f756e4d06780d5fbf3dd78e91815"
FROZEN_MANIFEST_SCHEMA = "formal_v23_h8_diversity_screen_execution_manifest_v1"
FROZEN_MANIFEST_STATUS = "FORMAL_V23_H8_SCREEN_FROZEN_MODEL_FREE_768_KEYS"
# Filled from the model-free manifest freeze commit before any model call.
FROZEN_MANIFEST_CANONICAL_SHA256 = "7f803d7f70ac4151fc3bfbeb4d5c96563948053af0d27015548e7af4f7bf6ba4"
SOURCE_RESOLUTION_SCHEMA = "formal_v23_h8_source_resolution_manifest_v1"
SOURCE_RESOLUTION_STATUS = "FORMAL_V23_H8_SOURCE_RESOLUTION_MODEL_FREE_PASS"
BATCH1_MANIFEST_STATUS = "FORMAL_V23_H8_BATCH1_SCREEN_FROZEN_MODEL_FREE_256_KEYS"
BATCH1_MANIFEST_CANONICAL_SHA256 = "725eb2446aa48e5fd03f37e21ad28811f14b31f1c7a52b5c8be0e9e7d0509fd4"
BATCH1_SOURCE_RESOLUTION_SCHEMA = "formal_v23_h8_batch1_source_resolution_manifest_v1"
BATCH1_SOURCE_RESOLUTION_STATUS = "BATCH1_SOURCE_HASH_PREFLIGHT_PASS_MODEL_FREE"
BATCH1_TYPE_MANIFEST_SCHEMA = "formal_v23_h8_batch1_candidate_type_manifest_v1"
BATCH1_TYPE_MANIFEST_STATUS = "FROZEN_MODEL_FREE_BEFORE_BATCH1_QWEN"
BATCH1_QUALIFICATION_MANIFEST_SCHEMA = "formal_v23_h8_batch1_runtime_qualification_manifest_v1"
BATCH1_QUALIFICATION_MANIFEST_STATUS = "BATCH1_32_RUNTIME_QUALIFIED_MODEL_FREE"
BATCH2_MANIFEST_STATUS = "FORMAL_V23_H8_BATCH2_SCREEN_FROZEN_MODEL_FREE_256_KEYS"
BATCH2_SOURCE_RESOLUTION_SCHEMA = "formal_v23_h8_batch2_source_resolution_manifest_v1"
BATCH2_SOURCE_RESOLUTION_STATUS = "BATCH2_SOURCE_HASH_PREFLIGHT_PASS_MODEL_FREE"
BATCH2_TYPE_MANIFEST_SCHEMA = "formal_v23_h8_batch2_candidate_type_manifest_v1"
BATCH2_TYPE_MANIFEST_STATUS = "FROZEN_MODEL_FREE_BEFORE_BATCH2_QWEN"
BATCH2_QUALIFICATION_MANIFEST_SCHEMA = "formal_v23_h8_batch2_runtime_qualification_manifest_v1"
BATCH2_QUALIFICATION_MANIFEST_STATUS = "BATCH2_32_RUNTIME_QUALIFIED_MODEL_FREE"
BATCH1_CANDIDATE_STREAM_SHA256 = "e278433d3b2e96d328f919b99e26ff37ee5fffd0ae5b413122f54ebdaaf495f3"
LEGACY_STDIO_RETRY_AUTH_EVENT = "APPROVED_EXACT_INFRA_RETRY_AFTER_STDIO_REPAIR"
LIFECYCLE_RETRY_AUTH_EVENT = "APPROVED_EXACT_INFRA_RETRY_AFTER_LIFECYCLE_REPAIR"
LIFECYCLE_RETRY_STARTED_EVENT = "EXACT_INFRA_RETRY_ATTEMPT_STARTED"
PROTOCOL_G = 4096
CONTEXT_LIMIT = 40960
SAFETY_MARGIN = 256
MAX_INPUT_LENGTH = CONTEXT_LIMIT - PROTOCOL_G - SAFETY_MARGIN  # 36608
HORIZON = 8
ROLLOUTS_PER_TASK = 8
SEED_BASE = 70000
EXPECTED_TASKS = 96
MAX_GLOBAL_SCREEN_RANK = 256
ENV_ID = "termigen_formal_v23_h8_screen"
DEPENDENCY_STRATEGY = "formal_v23_r2_fully_offline_managed_cpython_uv_cache"
R2_RUNTIME_MANIFEST_SHA256 = "59c2a245379ae86564837c7f64b750e7b7381702826b0efc7cb9c5db25287032"
R2_RELAY_MANIFEST_SHA256 = "b472e6c911859fea4214706c1249da2881ef1ba45766b670e4354d02abb9dab1"
R2_BUNDLE_MANIFEST_SHA256 = "d6bf0cbd4baf0e72c182f356c1629bc92463e11e7f92d98111f35a638933ba08"
# Keep Ray's Unix socket path below Linux's AF_UNIX limit while remaining in
# the project owner's YWJ tree.  The longer historical project path makes
# ``ray/session_.../sockets/plasma_store`` exceed 107 bytes.
RAY_TMPDIR = "/mnt/data/ywj/fv23h8_ray"
# The reusable Stage 0A config helper predates this frozen screening protocol
# and only accepts its 256/512/1024/2048 calibration cells.  Use its highest
# cell as a structural template, then set the independently frozen screening
# budget fields explicitly below.  No Stage 0A source or scientific setting
# is changed by this compatibility bridge.
STAGE0A_CONFIG_TEMPLATE_BUDGET = 2048


def effective_seed(screen_rank: int, slot: int) -> int:
    if not 1 <= screen_rank <= MAX_GLOBAL_SCREEN_RANK:
        raise ValueError(f"screen_rank must be in 1..{MAX_GLOBAL_SCREEN_RANK}")
    if not 1 <= slot <= ROLLOUTS_PER_TASK:
        raise ValueError("slot must be in 1..8")
    return SEED_BASE + (screen_rank - 1) * ROLLOUTS_PER_TASK + (slot - 1)


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_sha256(root: Path) -> str:
    """Match the Phase-A canonical task-tree hash exactly."""
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def build_dependency_relay_contract(
    relay: Path,
    managed_python: Path,
    uv_cache: Path,
    relay_logs: Path,
) -> dict[str, Any]:
    """Return the frozen r2 fully-offline dependency relay contract."""
    if not relay.is_dir():
        raise RuntimeError(f"dependency relay is not a directory: {relay}")
    if not managed_python.is_dir():
        raise RuntimeError(f"managed Python directory is not available: {managed_python}")
    if not uv_cache.is_dir():
        raise RuntimeError(f"seeded uv cache directory is not available: {uv_cache}")
    required = (
        relay / "root_local_bin" / "uv",
        relay / "root_local_bin" / "uvx-real",
        relay / "root_local_bin" / "curl",
        relay / "root_local_bin" / "apt-get",
        relay / "apt_archives",
        managed_python / "cpython-3.12.14-linux-x86_64-gnu" / "bin" / "python3.12",
    )
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise RuntimeError(f"dependency relay is incomplete: {missing}")
    return {
        "dependency_strategy": DEPENDENCY_STRATEGY,
        "dependency_relay": str(relay),
        "managed_python": str(managed_python),
        "uv_cache": str(uv_cache),
        "relay_logs": str(relay_logs),
        "instance_binds": [
            f"{relay / 'root_local_bin'}:/root/.local/bin:ro",
            f"{relay / 'apt_archives'}:/var/cache/apt/archives:ro",
            f"{uv_cache}:/root/.cache/uv:rw",
            f"{managed_python}:/root/.local/share/uv/python:ro",
            f"{relay_logs}:/root/formal-v23-logs:rw",
        ],
        "instance_environment": {
            "HOME": "/root",
            "PATH": "/root/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "FORMAL_V23_RELAY_BIN": "/root/.local/bin",
            "UV_OFFLINE": "1",
            "UV_PYTHON_DOWNLOADS": "never",
            "UV_PYTHON_INSTALL_DIR": "/root/.local/share/uv/python",
            "UV_CACHE_DIR": "/root/.cache/uv",
            "UV_PYTHON": "/root/.local/share/uv/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3.12",
        },
    }


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def load_events(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    if not path.exists():
        return events
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise RuntimeError(f"screening event line {line_number} is not an object")
        events.append(value)
    return events


def screening_counters(
    rows: dict[tuple[int, int], dict[str, Any]],
    events: list[dict[str, Any]],
) -> dict[str, int]:
    """Keep canonical outcomes and model-call attempts distinct.

    The original rank-4/slot-1 lifecycle incident consumed a target-model
    request but never produced a canonical outcome.  Failure events are
    therefore counted as attempts, while canonical rows are counted as valid
    outcomes. An authorized retry start with neither a canonical row nor a
    later failure is conservatively counted as an in-flight attempt.
    """

    infrastructure_failed = sum(
        1
        for event in events
        if event.get("event") == "screening_request_or_lifecycle_failure"
        and event.get("status")
        in {"BLOCKED_ENDLESS_INTEGRITY", "FORMAL_SCREEN_INFRA_BLOCKED"}
    )
    retry_keys = {
        (int(event["screen_rank"]), int(event["rollout_slot"]))
        for event in events
        if event.get("event") in {
            LEGACY_STDIO_RETRY_AUTH_EVENT,
            LIFECYCLE_RETRY_STARTED_EVENT,
        }
        and "screen_rank" in event
        and "rollout_slot" in event
    }
    retries = len(retry_keys)
    pending_retry_keys: set[tuple[int, int]] = set()
    for start_index, event in enumerate(events):
        if event.get("event") != LIFECYCLE_RETRY_STARTED_EVENT:
            continue
        key = _event_screening_key(event)
        if key is None or key in rows:
            continue
        later_failure = any(
            later.get("event") == "screening_request_or_lifecycle_failure"
            and _event_screening_key(later) == key
            for later in events[start_index + 1 :]
        )
        if not later_failure:
            pending_retry_keys.add(key)
    return {
        "canonical_valid_outcomes": len(rows),
        "target_model_call_attempts": len(rows) + infrastructure_failed + len(pending_retry_keys),
        "infrastructure_failed_attempts": infrastructure_failed,
        "infrastructure_retries": retries,
    }


def _event_screening_key(event: dict[str, Any]) -> tuple[int, int] | None:
    if "screen_rank" not in event or "rollout_slot" not in event:
        return None
    return int(event["screen_rank"]), int(event["rollout_slot"])


def retry_authorization_for_failed_key(
    *,
    key: tuple[int, int],
    task: dict[str, Any],
    events: list[dict[str, Any]],
    canonical_rows: dict[tuple[int, int], dict[str, Any]],
) -> dict[str, Any] | None:
    """Fail closed on every failed, noncanonical key without one exact auth.

    A durable retry-start event consumes the authorization before inference.
    Therefore a runner restart cannot repeat a key after an ambiguous crash.
    The old rank4 event schema is accepted only for that historical key.
    """

    rank, slot = key
    seed = effective_seed(rank, slot)
    failures = [
        (index, event)
        for index, event in enumerate(events)
        if event.get("event") == "screening_request_or_lifecycle_failure"
        and _event_screening_key(event) == key
    ]
    if not failures:
        return None

    for _, failure in failures:
        if failure.get("task_id") != task.get("task_id") or int(failure.get("effective_seed", -1)) != seed:
            raise RuntimeError(
                f"FORMAL_SCREEN_INFRA_BLOCKED: prior failed key identity mismatch at rank={rank} slot={slot}"
            )
    if len(failures) != 1:
        raise RuntimeError(
            f"FORMAL_SCREEN_INFRA_BLOCKED: multiple lifecycle failures already exist at rank={rank} slot={slot}"
        )

    authorization_events = [
        (index, event)
        for index, event in enumerate(events)
        if event.get("event") in {LEGACY_STDIO_RETRY_AUTH_EVENT, LIFECYCLE_RETRY_AUTH_EVENT}
        and _event_screening_key(event) == key
    ]
    if len(authorization_events) != 1:
        raise RuntimeError(
            f"FORMAL_SCREEN_INFRA_BLOCKED: failed key rank={rank} slot={slot} has no unique explicit retry authorization"
        )

    failure_index, failure = failures[0]
    authorization_index, authorization = authorization_events[0]
    if authorization_index <= failure_index:
        raise RuntimeError(
            f"FORMAL_SCREEN_INFRA_BLOCKED: retry authorization does not follow original failure at rank={rank} slot={slot}"
        )
    if authorization.get("task_id") != task.get("task_id") or int(authorization.get("effective_seed", -1)) != seed:
        raise RuntimeError(
            f"FORMAL_SCREEN_INFRA_BLOCKED: retry authorization identity mismatch at rank={rank} slot={slot}"
        )

    event_type = authorization.get("event")
    if event_type == LIFECYCLE_RETRY_AUTH_EVENT:
        adapter_hash = authorization.get("repaired_adapter_sha256")
        if (
            authorization.get("status") != "AUTHORIZED"
            or authorization.get("original_failure_event_sha256") != canonical_sha(failure)
            or not isinstance(authorization.get("repair_commit"), str)
            or not authorization["repair_commit"]
            or authorization.get("prior_valid_canonical_outcome_exists") is not False
            or authorization.get("retry_count") != 1
            or authorization.get("adaptive_resampling") is not False
            or not isinstance(adapter_hash, str)
            or len(adapter_hash) != 64
            or any(character not in "0123456789abcdef" for character in adapter_hash.lower())
        ):
            raise RuntimeError(
                f"FORMAL_SCREEN_INFRA_BLOCKED: malformed lifecycle retry authorization at rank={rank} slot={slot}"
            )
    elif event_type == LEGACY_STDIO_RETRY_AUTH_EVENT and key == (4, 1):
        identity = authorization.get("original_failed_attempt_identity", {})
        if (
            authorization.get("prior_valid_canonical_outcome_exists") is not False
            or authorization.get("retry_count") != 1
            or authorization.get("adaptive_resampling") is not False
            or identity.get("screen_rank") != rank
            or identity.get("rollout_slot") != slot
            or identity.get("task_id") != task.get("task_id")
            or int(identity.get("effective_seed", -1)) != seed
        ):
            raise RuntimeError(
                f"FORMAL_SCREEN_INFRA_BLOCKED: malformed legacy retry authorization at rank={rank} slot={slot}"
            )
        if key not in canonical_rows:
            raise RuntimeError(
                f"FORMAL_SCREEN_INFRA_BLOCKED: legacy retry authorization has no durable attempt-start evidence at rank={rank} slot={slot}"
            )
    else:
        raise RuntimeError(
            f"FORMAL_SCREEN_INFRA_BLOCKED: retry authorization type is not valid for rank={rank} slot={slot}"
        )

    retry_started = any(
        event.get("event") == LIFECYCLE_RETRY_STARTED_EVENT
        and _event_screening_key(event) == key
        and index > authorization_index
        for index, event in enumerate(events)
    )
    if retry_started and key not in canonical_rows:
        raise RuntimeError(
            f"FORMAL_SCREEN_INFRA_BLOCKED: exact retry was already started at rank={rank} slot={slot}"
        )
    if any(
        event.get("event") == "screening_request_or_lifecycle_failure"
        and _event_screening_key(event) == key
        and index > authorization_index
        for index, event in enumerate(events)
    ):
        raise RuntimeError(
            f"FORMAL_SCREEN_INFRA_BLOCKED: exact retry already failed at rank={rank} slot={slot}"
        )
    if key in canonical_rows:
        if event_type == LIFECYCLE_RETRY_AUTH_EVENT and not retry_started:
            raise RuntimeError(
                f"FORMAL_SCREEN_INFRA_BLOCKED: canonical retry outcome lacks its durable retry-start event at rank={rank} slot={slot}"
            )
        return authorization
    return authorization


def repository_head(repo_root: Path) -> str:
    configured = os.environ.get("FORMAL_V23_REPAIR_COMMIT", "").strip()
    if configured:
        return configured
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return "UNKNOWN"
    head = (result.stdout or "").strip()
    return head if result.returncode == 0 and head else "UNKNOWN"


def validate_retry_repair_identity(
    authorization: dict[str, Any], *, repo_root: Path
) -> None:
    """Bind an exact lifecycle retry to the committed adapter actually loaded."""

    if authorization.get("event") != LIFECYCLE_RETRY_AUTH_EVENT:
        return
    expected_commit = repository_head(repo_root)
    repair_commit = authorization.get("repair_commit")
    if (
        not isinstance(repair_commit, str)
        or len(repair_commit) != 40
        or any(character not in "0123456789abcdef" for character in repair_commit.lower())
        or repair_commit != expected_commit
    ):
        raise RuntimeError(
            "FORMAL_SCREEN_INFRA_BLOCKED: lifecycle retry authorization does not match the verified repair commit"
        )
    adapter_path = repo_root / "src" / "terminal_rlsd" / "termigen_env.py"
    if (
        not adapter_path.is_file()
        or authorization.get("repaired_adapter_sha256") != file_sha256(adapter_path)
    ):
        raise RuntimeError(
            "FORMAL_SCREEN_INFRA_BLOCKED: lifecycle retry authorization adapter hash does not match loaded code"
        )


def write_fsync_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def normalize_and_validate_frozen_manifest(
    manifest: dict[str, Any],
    expected_canonical_sha256: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate a frozen H8 screening manifest and normalize only in memory.

    Batch-0 and Batch-1 remain pinned by their committed hashes. Batch-2's
    committed hash is supplied by the operator from the independently
    verified pre-Qwen freeze commit; the runner still recomputes the canonical
    body hash. The manifest on disk is never rewritten.
    """
    if manifest.get("schema_version") != FROZEN_MANIFEST_SCHEMA:
        raise RuntimeError("unsupported frozen screening manifest schema")
    if manifest.get("status") == FROZEN_MANIFEST_STATUS:
        profile = {
            "name": "batch_000",
            "status": FROZEN_MANIFEST_STATUS,
            "expected_count": 96,
            "first_rank": 1,
            "canonical_sha256": FROZEN_MANIFEST_CANONICAL_SHA256,
        }
    elif manifest.get("status") == BATCH1_MANIFEST_STATUS:
        profile = {
            "name": "batch_001",
            "status": BATCH1_MANIFEST_STATUS,
            "expected_count": 32,
            "first_rank": 97,
            "canonical_sha256": BATCH1_MANIFEST_CANONICAL_SHA256,
        }
    elif manifest.get("status") == BATCH2_MANIFEST_STATUS:
        if expected_canonical_sha256 is None:
            raise RuntimeError("Batch-2 requires the independently committed expected canonical manifest SHA256")
        profile = {
            "name": "batch_002",
            "status": BATCH2_MANIFEST_STATUS,
            "expected_count": 32,
            "first_rank": 129,
            "canonical_sha256": expected_canonical_sha256,
        }
    else:
        raise RuntimeError("screening manifest status is not an explicitly supported frozen profile")
    declared_manifest_hash = manifest.get("canonical_manifest_sha256")
    canonical_payload = dict(manifest)
    canonical_payload.pop("canonical_manifest_sha256", None)
    if declared_manifest_hash != profile["canonical_sha256"]:
        raise RuntimeError("frozen screening manifest declared canonical hash mismatch")
    if canonical_sha(canonical_payload) != profile["canonical_sha256"]:
        raise RuntimeError("frozen screening manifest canonical hash mismatch")
    if profile["name"] in {"batch_001", "batch_002"}:
        batch_number = 1 if profile["name"] == "batch_001" else 2
        expected_stream_sha = BATCH1_CANDIDATE_STREAM_SHA256
        if (
            manifest.get("batch_number") != batch_number
            or manifest.get("formal_horizon") != "H8"
            or manifest.get("rollouts_per_task") != ROLLOUTS_PER_TASK
            or manifest.get("seed_formula") != "70000 + (screen_rank - 1) * 8 + (rollout_slot - 1)"
            or manifest.get("candidate_stream_sha256") != expected_stream_sha
        ):
            raise RuntimeError(f"Batch-{batch_number} screening protocol identity mismatch")
        _require_zero_counters(
            manifest,
            ("model_calls", "target_model_reward_rollouts", "optimizer_updates", "critic_calls", "teacher_forwards", "formal_evaluation_trajectories", "blind_evaluation_trajectories"),
            f"Batch-{batch_number} pre-Qwen screening manifest counters",
        )

    tasks = manifest.get("screening_tasks")
    expected_count = int(profile["expected_count"])
    first_rank = int(profile["first_rank"])
    expected_ranks = list(range(first_rank, first_rank + expected_count))
    if not isinstance(tasks, list) or len(tasks) != expected_count:
        raise RuntimeError(f"{profile['name']} frozen manifest must contain exactly {expected_count} screening tasks")
    if [int(item.get("screen_rank", -1)) for item in tasks] != expected_ranks:
        raise RuntimeError(f"screen ranks are not exactly {expected_ranks[0]}..{expected_ranks[-1]}")

    task_by_rank: dict[int, dict[str, Any]] = {}
    task_ids: set[str] = set()
    for item in tasks:
        rank = int(item.get("screen_rank", -1))
        if item.get("boundary_role") != "training_screen":
            raise RuntimeError(f"non-training task entered model screening: rank {rank}")
        if item.get("target_model_screening_allowed") is not True:
            raise RuntimeError(f"target-model screening is not allowed for rank {rank}")
        if int(item.get("ordered_index", -1)) < 25:
            raise RuntimeError(f"blind/alternate identity entered model screening: rank {rank}")
        task_id = item.get("task_id")
        if not isinstance(task_id, str) or not task_id or task_id in task_ids:
            raise RuntimeError(f"duplicate/invalid screening task identity at rank {rank}")
        sif = item.get("sif")
        if not isinstance(sif, dict) or not isinstance(sif.get("path"), str):
            raise RuntimeError(f"frozen SIF path missing for rank {rank}")
        for field in ("sha256", "bytes"):
            if field not in sif:
                raise RuntimeError(f"frozen SIF {field} missing for rank {rank}")
        task_ids.add(task_id)
        task_by_rank[rank] = item

    if profile["name"] == "batch_002":
        ordered_indices = [int(task.get("ordered_index", -1)) for task in tasks]
        qualified_ranks = [int(task.get("qualified_rank", -1)) for task in tasks]
        if (
            any(index <= 290 for index in ordered_indices)
            or ordered_indices != sorted(ordered_indices)
            or len(set(ordered_indices)) != expected_count
            or qualified_ranks != list(range(1, expected_count + 1))
        ):
            raise RuntimeError("Batch-2 task identities must be the ordered first 32 qualified candidates after index 290")

    rollout_keys = manifest.get("rollout_keys")
    expected_key_count = expected_count * ROLLOUTS_PER_TASK
    if not isinstance(rollout_keys, list) or len(rollout_keys) != expected_key_count:
        raise RuntimeError(f"frozen screening manifest must contain exactly {expected_key_count} rollout keys")
    expected_keys = {
        (rank, slot)
        for rank in expected_ranks
        for slot in range(1, ROLLOUTS_PER_TASK + 1)
    }
    observed_keys: set[tuple[int, int]] = set()
    for key in rollout_keys:
        rank = int(key.get("screen_rank", -1))
        slot = int(key.get("rollout_slot", -1))
        cell = (rank, slot)
        if cell in observed_keys or cell not in expected_keys:
            raise RuntimeError(f"duplicate/missing/invalid canonical rollout key: {cell}")
        observed_keys.add(cell)
        task = task_by_rank[rank]
        expected = {
            "canonical_key": f"screen_rank_{rank:03d}_slot_{slot:02d}",
            "task_id": task["task_id"],
            "ordered_index": int(task["ordered_index"]),
            "qualified_rank": int(task["qualified_rank"]),
            "task_tree_sha256": task["task_tree_sha256"],
            "sif_sha256": task["sif"]["sha256"],
            "sif_bytes": int(task["sif"]["bytes"]),
            "sif_server_path": task["sif"]["path"],
            "effective_seed": effective_seed(rank, slot),
        }
        for field, value in expected.items():
            if key.get(field) != value:
                raise RuntimeError(f"rollout-key cross-check failed for {cell}: {field}")
    if observed_keys != expected_keys:
        raise RuntimeError("rollout-key Cartesian set is incomplete")

    normalized = dict(manifest)
    normalized["training_screen_tasks"] = tasks
    normalized["_runner_profile"] = profile
    audit = {
        "schema_version": FROZEN_MANIFEST_SCHEMA,
        "status": profile["status"],
        "profile": profile["name"],
        "task_count": len(tasks),
        "rollout_key_count": len(rollout_keys),
        "screen_rank_range": [expected_ranks[0], expected_ranks[-1]],
        "seed_range": [effective_seed(expected_ranks[0], 1), effective_seed(expected_ranks[-1], ROLLOUTS_PER_TASK)],
        "blind_tasks_rejected": True,
        "canonical_manifest_sha256": declared_manifest_hash,
        "normalized_in_memory_only": True,
    }
    return normalized, audit


def load_source_resolution_manifest(
    path: Path,
    manifest: dict[str, Any],
    type_manifest_path: Path | None = None,
    qualification_manifest_path: Path | None = None,
) -> dict[int, dict[str, Any]]:
    """Validate the model-free per-task source map before importing Ray/Qwen."""
    if not path.is_file():
        raise RuntimeError(f"source-resolution manifest is missing: {path}")
    bytes_before = file_sha256(path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    profile = manifest.get("_runner_profile", {})
    if profile.get("name") == "batch_001":
        return load_batch1_source_resolution_manifest(
            path,
            bytes_before,
            payload,
            manifest,
            type_manifest_path,
            qualification_manifest_path,
        )
    if profile.get("name") == "batch_002":
        return load_batch2_source_resolution_manifest(
            path,
            bytes_before,
            payload,
            manifest,
            type_manifest_path,
            qualification_manifest_path,
        )
    if payload.get("schema_version") != SOURCE_RESOLUTION_SCHEMA:
        raise RuntimeError("unsupported source-resolution manifest schema")
    if payload.get("status") != SOURCE_RESOLUTION_STATUS:
        raise RuntimeError("source-resolution manifest is not model-free PASS")
    declared = payload.get("canonical_manifest_sha256")
    body = dict(payload)
    body.pop("canonical_manifest_sha256", None)
    if not isinstance(declared, str) or canonical_sha(body) != declared:
        raise RuntimeError("source-resolution manifest canonical hash mismatch")
    records = payload.get("records")
    if not isinstance(records, list) or len(records) != EXPECTED_TASKS:
        raise RuntimeError("source-resolution manifest must contain exactly 96 records")

    tasks = manifest["training_screen_tasks"]
    expected_by_rank = {int(task["screen_rank"]): task for task in tasks}
    resolved: dict[int, dict[str, Any]] = {}
    required_files = (
        "environment/container.def",
        "environment/task.json",
        "environment/test_initial_state.py",
        "instruction.md",
        "task.toml",
        "solution/solve.sh",
        "tests/test.sh",
        "tests/test_final_state.py",
    )
    for record in records:
        rank = int(record.get("screen_rank", -1))
        task = expected_by_rank.get(rank)
        if task is None or rank in resolved:
            raise RuntimeError(f"invalid/duplicate source-resolution rank: {rank}")
        for field in ("ordered_index", "task_id", "task_tree_sha256", "resolved_canonical_source_path"):
            if field not in record:
                raise RuntimeError(f"source-resolution field missing for rank {rank}: {field}")
        if record["task_id"] != task["task_id"]:
            raise RuntimeError(f"source-resolution task mismatch at rank {rank}")
        if int(record["ordered_index"]) != int(task["ordered_index"]):
            raise RuntimeError(f"source-resolution ordered-index mismatch at rank {rank}")
        if record["task_tree_sha256"] != task["task_tree_sha256"]:
            raise RuntimeError(f"source-resolution tree identity mismatch at rank {rank}")
        if record.get("frozen_type_record_sha256") != task.get("type_record_sha256"):
            raise RuntimeError(f"source-resolution type identity mismatch at rank {rank}")

        task_root = Path(record["resolved_canonical_source_path"])
        if not task_root.is_dir():
            raise RuntimeError(f"resolved source directory is missing at rank {rank}: {task_root}")
        missing = [relative for relative in required_files if not (task_root / relative).is_file()]
        if missing:
            raise RuntimeError(f"resolved source files missing at rank {rank}: {missing}")
        actual_tree = tree_sha256(task_root)
        if actual_tree != task["task_tree_sha256"]:
            raise RuntimeError(f"resolved source tree hash failed at rank {rank}: {actual_tree}")
        if record.get("recomputed_task_tree_sha256") != actual_tree:
            raise RuntimeError(f"source-resolution recomputed tree mismatch at rank {rank}")

        for field, relative in (
            ("instruction_sha256", "instruction.md"),
            ("task_json_sha256", "environment/task.json"),
            ("task_toml_sha256", "task.toml"),
        ):
            expected_hash = record.get(field)
            actual_hash = file_sha256(task_root / relative)
            if expected_hash != actual_hash:
                raise RuntimeError(f"source-resolution {field} mismatch at rank {rank}")
        tests_root = task_root / "tests"
        if not tests_root.is_dir() or not any(tests_root.iterdir()):
            raise RuntimeError(f"resolved tests subtree is missing/empty at rank {rank}")
        if record.get("tests_tree_sha256") != tree_sha256(tests_root):
            raise RuntimeError(f"source-resolution tests tree mismatch at rank {rank}")

        sif = task["sif"]
        sif_path = Path(sif["path"])
        if not sif_path.is_file() or sif_path.stat().st_size != int(sif["bytes"]):
            raise RuntimeError(f"source-resolution SIF size gate failed at rank {rank}: {sif_path}")
        if file_sha256(sif_path) != sif["sha256"]:
            raise RuntimeError(f"source-resolution SIF hash gate failed at rank {rank}: {sif_path}")
        resolved[rank] = record

    if set(resolved) != set(expected_by_rank):
        raise RuntimeError("source-resolution manifest rank set is incomplete")
    if file_sha256(path) != bytes_before:
        raise RuntimeError("source-resolution manifest changed during validation")
    return resolved


def _require_zero_counters(payload: dict[str, Any], fields: tuple[str, ...], label: str) -> None:
    for field in fields:
        value = payload.get(field)
        if value not in (0, None):
            raise RuntimeError(f"{label} must be model-free; {field}={value!r}")


def load_batch1_source_resolution_manifest(
    path: Path,
    bytes_before: str,
    payload: dict[str, Any],
    manifest: dict[str, Any],
    type_manifest_path: Path | None,
    qualification_manifest_path: Path | None,
) -> dict[int, dict[str, Any]]:
    return load_batch_source_resolution_manifest(
        path, bytes_before, payload, manifest, type_manifest_path,
        qualification_manifest_path, batch_number=1,
    )


def load_batch2_source_resolution_manifest(
    path: Path,
    bytes_before: str,
    payload: dict[str, Any],
    manifest: dict[str, Any],
    type_manifest_path: Path | None,
    qualification_manifest_path: Path | None,
) -> dict[int, dict[str, Any]]:
    return load_batch_source_resolution_manifest(
        path, bytes_before, payload, manifest, type_manifest_path,
        qualification_manifest_path, batch_number=2,
    )


def load_batch_source_resolution_manifest(
    path: Path,
    bytes_before: str,
    payload: dict[str, Any],
    manifest: dict[str, Any],
    type_manifest_path: Path | None,
    qualification_manifest_path: Path | None,
    *,
    batch_number: int,
) -> dict[int, dict[str, Any]]:
    """Validate batch-specific cross-manifest links and live source/SIF bytes."""
    schema = f"formal_v23_h8_batch{batch_number}_source_resolution_manifest_v1"
    status = f"BATCH{batch_number}_SOURCE_HASH_PREFLIGHT_PASS_MODEL_FREE"
    type_schema = f"formal_v23_h8_batch{batch_number}_candidate_type_manifest_v1"
    type_status = f"FROZEN_MODEL_FREE_BEFORE_BATCH{batch_number}_QWEN"
    qualification_schema = f"formal_v23_h8_batch{batch_number}_runtime_qualification_manifest_v1"
    qualification_status = f"BATCH{batch_number}_32_RUNTIME_QUALIFIED_MODEL_FREE"
    if payload.get("schema_version") != schema:
        raise RuntimeError(f"unsupported Batch-{batch_number} source-resolution manifest schema")
    if payload.get("status") != status:
        raise RuntimeError(f"Batch-{batch_number} source-resolution manifest is not model-free PASS")
    expected_raw_sha = manifest.get("source_resolution_manifest_sha256")
    if not isinstance(expected_raw_sha, str) or bytes_before != expected_raw_sha:
        raise RuntimeError(f"Batch-{batch_number} source-resolution raw SHA256 does not match the frozen execution manifest")
    if payload.get("candidate_stream_sha256") != manifest.get("candidate_stream_sha256"):
        raise RuntimeError(f"Batch-{batch_number} source-resolution candidate stream identity mismatch")
    if payload.get("implementation_identity_sha256") != manifest.get("implementation_identity_sha256"):
        raise RuntimeError(f"Batch-{batch_number} implementation identity mismatch in source resolution")
    if payload.get("type_manifest_sha256") != manifest.get("type_manifest_sha256"):
        raise RuntimeError(f"Batch-{batch_number} type-manifest cross-link mismatch in source resolution")
    if payload.get("runtime_identity") != manifest.get("runtime_identity"):
        raise RuntimeError(f"Batch-{batch_number} runtime identity mismatch in source resolution")
    _require_zero_counters(
        payload.get("counters", {}),
        ("model_calls", "target_model_reward_rollouts", "optimizer_updates", "critic_calls", "teacher_forwards", "formal_evaluation_trajectories", "blind_evaluation_trajectories"),
        f"Batch-{batch_number} source-resolution counters",
    )

    if type_manifest_path is None or not type_manifest_path.is_file():
        raise RuntimeError(f"Batch-{batch_number} requires the frozen candidate-type manifest")
    if qualification_manifest_path is None or not qualification_manifest_path.is_file():
        raise RuntimeError(f"Batch-{batch_number} requires the frozen qualification manifest")
    if file_sha256(type_manifest_path) != manifest.get("type_manifest_sha256"):
        raise RuntimeError(f"Batch-{batch_number} candidate-type manifest raw SHA256 mismatch")
    if file_sha256(qualification_manifest_path) != manifest.get("qualification_manifest_sha256"):
        raise RuntimeError(f"Batch-{batch_number} qualification manifest raw SHA256 mismatch")

    typed = json.loads(type_manifest_path.read_text(encoding="utf-8"))
    typed_body = dict(typed)
    typed_declared = typed_body.pop("canonical_manifest_sha256", None)
    if (
        typed.get("schema_version") != type_schema
        or typed.get("status") != type_status
        or typed.get("candidate_stream_sha256") != manifest.get("candidate_stream_sha256")
        or typed.get("implementation_identity_sha256") != manifest.get("implementation_identity_sha256")
        or typed_declared != canonical_sha(typed_body)
    ):
        raise RuntimeError(f"Batch-{batch_number} candidate-type manifest schema/status/canonical hash mismatch")
    _require_zero_counters(typed, ("model_calls_before_freeze", "reward_observations_before_freeze"), f"Batch-{batch_number} type-manifest counters")

    qualification = json.loads(qualification_manifest_path.read_text(encoding="utf-8"))
    if (
        qualification.get("schema_version") != qualification_schema
        or qualification.get("status") != qualification_status
        or qualification.get("candidate_stream_sha256") != manifest.get("candidate_stream_sha256")
        or qualification.get("implementation_identity_sha256") != manifest.get("implementation_identity_sha256")
        or qualification.get("runtime_identity") != manifest.get("runtime_identity")
    ):
        raise RuntimeError(f"Batch-{batch_number} qualification manifest schema/status/identity mismatch")
    _require_zero_counters(
        qualification.get("counters", {}),
        ("model_calls", "target_model_reward_rollouts", "optimizer_updates", "critic_calls", "teacher_forwards", "formal_evaluation_trajectories", "blind_evaluation_trajectories"),
        f"Batch-{batch_number} qualification counters",
    )

    tasks = manifest["training_screen_tasks"]
    source_records = payload.get("records")
    type_records = typed.get("records")
    qualification_records = qualification.get("records")
    expected_count = len(tasks)
    if not all(isinstance(rows, list) and len(rows) == expected_count for rows in (source_records, type_records, qualification_records)):
        raise RuntimeError(f"Batch-{batch_number} source/type/qualification manifests do not contain the exact frozen task count")
    by_rank = {
        name: {int(row.get("screen_rank", -1)): row for row in rows}
        for name, rows in (
            ("source", source_records),
            ("type", type_records),
            ("qualification", qualification_records),
        )
    }
    expected_ranks = {int(task["screen_rank"]) for task in tasks}
    if any(set(records) != expected_ranks for records in by_rank.values()):
        raise RuntimeError(f"Batch-{batch_number} source/type/qualification rank sets differ from the frozen screening manifest")

    required_files = (
        "environment/container.def",
        "environment/task.json",
        "environment/test_initial_state.py",
        "instruction.md",
        "task.toml",
        "solution/solve.sh",
        "tests/test.sh",
        "tests/test_final_state.py",
    )
    resolved: dict[int, dict[str, Any]] = {}
    for task in tasks:
        rank = int(task["screen_rank"])
        source_record = by_rank["source"][rank]
        type_record = by_rank["type"][rank]
        qualification_record = by_rank["qualification"][rank]
        identity = ("screen_rank", "ordered_index", "task_id", "task_tree_sha256")
        for field in identity:
            expected = task.get(field)
            if source_record.get(field) != expected or type_record.get(field) != expected or qualification_record.get(field) != expected:
                raise RuntimeError(f"Batch-{batch_number} per-task cross-manifest identity mismatch at rank {rank}: {field}")
        if task.get("qualified_rank") != qualification_record.get("qualified_rank") or task.get("qualified_rank") != source_record.get("qualified_rank"):
            raise RuntimeError(f"Batch-{batch_number} qualified-rank mismatch at rank {rank}")
        if type_record.get("primary_family") != task.get("primary_family"):
            raise RuntimeError(f"Batch-{batch_number} frozen family mismatch at rank {rank}")
        if canonical_sha(type_record) != task.get("type_record_sha256"):
            raise RuntimeError(f"Batch-{batch_number} frozen type-record hash mismatch at rank {rank}")
        if source_record.get("metadata_file_sha256") != type_record.get("metadata_file_sha256"):
            raise RuntimeError(f"Batch-{batch_number} frozen metadata hashes disagree at rank {rank}")
        if source_record.get("qualification_row_sha256") != qualification_record.get("qualification_row_sha256"):
            raise RuntimeError(f"Batch-{batch_number} qualification-row hash mismatch at rank {rank}")
        attempt_count = int(qualification_record.get("attempt_count", -1))
        if qualification_record.get("qualification_status") != "RUNTIME_QUALIFIED" or attempt_count < 1:
            raise RuntimeError(f"Batch-{batch_number} task is not a qualified runtime row at rank {rank}")
        if batch_number == 1 and attempt_count != 1:
            raise RuntimeError(f"Batch-1 task is not a single-attempt RUNTIME_QUALIFIED row at rank {rank}")
        sif = task["sif"]
        if source_record.get("sif") != sif or qualification_record.get("sif") != sif:
            raise RuntimeError(f"Batch-{batch_number} SIF cross-manifest identity mismatch at rank {rank}")
        canonical_source_path = source_record.get("canonical_source_path")
        if not isinstance(canonical_source_path, str) or not canonical_source_path:
            raise RuntimeError(f"Batch-{batch_number} canonical source path missing at rank {rank}")
        task_root = Path(canonical_source_path)
        if not task_root.is_dir():
            raise RuntimeError(f"Batch-{batch_number} canonical source directory missing at rank {rank}: {task_root}")
        missing = [relative for relative in required_files if not (task_root / relative).is_file()]
        if missing:
            raise RuntimeError(f"Batch-{batch_number} source files missing at rank {rank}: {missing}")
        if tree_sha256(task_root) != task["task_tree_sha256"]:
            raise RuntimeError(f"Batch-{batch_number} source task-tree SHA256 mismatch at rank {rank}")
        for relative, key in (
            ("instruction.md", "instruction.md"),
            ("environment/task.json", "task.json"),
            ("task.toml", "task.toml"),
        ):
            if file_sha256(task_root / relative) != source_record["metadata_file_sha256"].get(key):
                raise RuntimeError(f"Batch-{batch_number} source metadata hash mismatch at rank {rank}: {key}")
        sif_path = Path(sif["path"])
        if not sif_path.is_file() or sif_path.stat().st_size != int(sif["bytes"]):
            raise RuntimeError(f"Batch-{batch_number} SIF size mismatch at rank {rank}: {sif_path}")
        if file_sha256(sif_path) != sif["sha256"]:
            raise RuntimeError(f"Batch-{batch_number} SIF SHA256 mismatch at rank {rank}: {sif_path}")
        runtime = manifest.get("runtime_identity", {})
        if source_record.get("runtime_manifest_sha256") != runtime.get("runtime_manifest_sha256"):
            raise RuntimeError(f"Batch-{batch_number} runtime manifest identity mismatch at rank {rank}")
        if source_record.get("runtime_version") != runtime.get("runtime_version"):
            raise RuntimeError(f"Batch-{batch_number} runtime version mismatch at rank {rank}")
        if source_record.get("relay_manifest_sha256") != runtime.get("relay_manifest_sha256"):
            raise RuntimeError(f"Batch-{batch_number} relay manifest identity mismatch at rank {rank}")
        if source_record.get("relay_version") != runtime.get("relay_version"):
            raise RuntimeError(f"Batch-{batch_number} relay version mismatch at rank {rank}")
        if source_record.get("source_relative_path") != task.get("source_relative_task_path"):
            raise RuntimeError(f"Batch-{batch_number} source-relative path mismatch at rank {rank}")
        if type_record.get("source_relative_path") != task.get("source_relative_task_path"):
            raise RuntimeError(f"Batch-{batch_number} type-record source-relative path mismatch at rank {rank}")
        resolved[rank] = {**source_record, "resolved_canonical_source_path": canonical_source_path}

    for check_path, expected_hash, label in (
        (path, bytes_before, "source-resolution"),
        (type_manifest_path, manifest["type_manifest_sha256"], "type"),
        (qualification_manifest_path, manifest["qualification_manifest_sha256"], "qualification"),
    ):
        if file_sha256(check_path) != expected_hash:
            raise RuntimeError(f"Batch-{batch_number} {label} manifest changed during validation")
    return resolved


def load_rows(path: Path) -> dict[tuple[int, int], dict[str, Any]]:
    rows: dict[tuple[int, int], dict[str, Any]] = {}
    if not path.exists():
        return rows
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        key = (int(row["screen_rank"]), int(row["rollout_slot"]))
        if key in rows:
            raise RuntimeError(f"duplicate canonical screening row at line {line_number}: {key}")
        if row.get("valid_outcome") is not True:
            raise RuntimeError(f"incomplete/noncanonical row cannot be resumed: {key}")
        if int(row.get("effective_seed", -1)) != effective_seed(*key):
            raise RuntimeError(f"seed mismatch in existing row {key}")
        rows[key] = row
    return rows


def task_summary(manifest: dict[str, Any], rows: dict[tuple[int, int], dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for task in manifest["training_screen_tasks"]:
        rank = int(task["screen_rank"])
        current = [rows[(rank, slot)] for slot in range(1, 9) if (rank, slot) in rows]
        rewards = [float(row["verifier_reward"]) for row in sorted(current, key=lambda x: x["rollout_slot"])]
        successes = sum(value == 1.0 for value in rewards)
        result.append(
            {
                "screen_rank": rank,
                "ordered_index": int(task["ordered_index"]),
                "task_id": task["task_id"],
                "primary_family": task.get("primary_family", "UNKNOWN"),
                "rollouts_completed": len(rewards),
                "rewards": rewards,
                "successes": successes if len(rewards) == 8 else None,
                "difficulty_band": (
                    "FLOOR" if successes == 0 else
                    "HARD_RESERVE" if successes == 1 else
                    "CORE_MIXED" if 2 <= successes <= 6 else
                    "NEAR_CEILING"
                ) if len(rewards) == 8 else None,
            }
        )
    return result


def build_config(model_path: str):
    from omegaconf import OmegaConf
    from formal_v22_stage0a_action_format import build_config as build_stage0a_config

    cfg = build_stage0a_config(model_path, STAGE0A_CONFIG_TEMPLATE_BUDGET, "current_thinking")
    # The pinned Stage 0A topology uses TP=4.  Two identical inference
    # engines use all eight available 4090s without changing sampling,
    # tokenizer, parser, or episode semantics.
    cfg.generator.num_inference_engines = 2
    cfg.trainer.seed = SEED_BASE
    cfg.generator.max_turns = HORIZON
    cfg.generator.max_input_length = MAX_INPUT_LENGTH
    cfg.generator.sampling_params.max_generate_length = PROTOCOL_G
    cfg.generator.sampling_params.stop = ["</command>", "</action>"]
    cfg.generator.sampling_params.include_stop_str_in_output = True
    if int(cfg.generator.max_input_length) != MAX_INPUT_LENGTH:
        raise RuntimeError("screening max_input_length compatibility override failed")
    if int(cfg.generator.sampling_params.max_generate_length) != PROTOCOL_G:
        raise RuntimeError("screening generation budget compatibility override failed")
    return cfg


def build_instrumented_client(engines, stage0a_module):
    """Keep exact token/stop metadata on the path into Stage0AGenerator."""
    return stage0a_module.InstrumentedInferenceEngineClient(engines)


async def run(args: argparse.Namespace) -> int:
    manifest_bytes_before = file_sha256(args.manifest)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    manifest, manifest_audit = normalize_and_validate_frozen_manifest(
        manifest, expected_canonical_sha256=args.expected_manifest_canonical_sha256
    )
    tasks = manifest["training_screen_tasks"]
    source_map = load_source_resolution_manifest(
        args.source_resolution_manifest,
        manifest,
        args.type_manifest,
        args.qualification_manifest,
    )
    source_resolution_manifest_sha256 = file_sha256(args.source_resolution_manifest)
    manifest_bytes_after = file_sha256(args.manifest)
    if manifest_bytes_after != manifest_bytes_before:
        raise RuntimeError("frozen screening manifest changed during preflight")

    manifest_sha256 = manifest_audit["canonical_manifest_sha256"]
    expected_rollouts = int(manifest_audit["rollout_key_count"])
    expected_by_rank = {int(task["screen_rank"]): task for task in tasks}

    if args.validate_only:
        if not args.model.is_dir():
            raise RuntimeError(f"model directory is missing: {args.model}")
        if not args.apptainer.is_file() or not os.access(args.apptainer, os.X_OK):
            raise RuntimeError(f"Apptainer executable is missing or not executable: {args.apptainer}")
        if not (args.repo_root / "scripts" / "formal_v22_stage0a_action_format.py").is_file():
            raise RuntimeError("pinned Stage 0A action-format helper is missing from repo-root")
        if not (args.repo_root / "src" / "terminal_rlsd" / "termigen_env.py").is_file():
            raise RuntimeError("TermiGen stdio-lifecycle adapter is missing from repo-root")
        relay_contract = build_dependency_relay_contract(
            args.dependency_relay,
            args.managed_python,
            args.bundle / "relay" / "uv_cache_seed",
            args.output_root / "relay_logs",
        )
        if args.output_root.exists() and any(args.output_root.iterdir()):
            raise RuntimeError(f"validate-only requires an unused output root: {args.output_root}")
        disk_probe = args.output_root.resolve()
        while not disk_probe.exists():
            disk_probe = disk_probe.parent
        disk_free_bytes = shutil.disk_usage(disk_probe).free
        minimum_free_bytes = 1_100_000_000_000
        if disk_free_bytes < minimum_free_bytes:
            raise RuntimeError(
                f"screening storage guard failed: free={disk_free_bytes}, minimum={minimum_free_bytes}"
            )
        print(json.dumps({
            "status": "MODEL_FREE_PREFLIGHT_PASS",
            "profile": manifest_audit["profile"],
            "canonical_manifest_sha256": manifest_sha256,
            "source_resolution_manifest_sha256": source_resolution_manifest_sha256,
            "task_count": len(tasks),
            "screen_rank_range": manifest_audit["screen_rank_range"],
            "rollout_key_count": expected_rollouts,
            "seed_range": manifest_audit["seed_range"],
            "source_and_sif_hashes_verified": True,
            "dependency_strategy": relay_contract["dependency_strategy"],
            "disk_free_bytes": disk_free_bytes,
            "disk_minimum_free_bytes": minimum_free_bytes,
            "target_model_calls": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "blind_evaluation_trajectories": 0,
        }, sort_keys=True), flush=True)
        return 0

    output = args.output_root.resolve()
    output.mkdir(parents=True, exist_ok=True)
    uv_cache = output / "uv_cache"
    uv_seed = args.bundle / "relay" / "uv_cache_seed"
    if not uv_cache.exists():
        if not uv_seed.is_dir():
            raise RuntimeError(f"r2 uv cache seed is missing: {uv_seed}")
        shutil.copytree(uv_seed, uv_cache, symlinks=True)
    relay_logs = output / "relay_logs"
    relay_logs.mkdir(parents=True, exist_ok=True)
    dependency_contract = build_dependency_relay_contract(
        args.dependency_relay,
        args.managed_python,
        uv_cache,
        relay_logs,
    )
    ledger_path = output / "formal_v23_h8_screen_rollouts.jsonl"
    summary_path = output / "formal_v23_h8_screen_summary.json"
    events_path = output / "formal_v23_h8_screen_events.jsonl"
    rows = load_rows(ledger_path)
    events = load_events(events_path)
    expected_cells = {
        (rank, slot)
        for rank in expected_by_rank
        for slot in range(1, ROLLOUTS_PER_TASK + 1)
    }
    if not set(rows).issubset(expected_cells):
        raise RuntimeError("existing canonical ledger contains keys outside the frozen manifest")
    for key, row in rows.items():
        task = expected_by_rank[key[0]]
        if (
            row.get("task_id") != task.get("task_id")
            or int(row.get("ordered_index", -1)) != int(task["ordered_index"])
            or row.get("task_tree_sha256") != task.get("task_tree_sha256")
            or row.get("sif_sha256") != task.get("sif", {}).get("sha256")
        ):
            raise RuntimeError(f"existing canonical ledger identity differs from frozen task at {key}")
    if any(
        "screen_rank" in event and int(event["screen_rank"]) not in expected_by_rank
        for event in events
    ):
        raise RuntimeError("existing event ledger contains ranks outside the frozen manifest")
    for rank, task in expected_by_rank.items():
        for slot in range(1, ROLLOUTS_PER_TASK + 1):
            authorization = retry_authorization_for_failed_key(
                key=(rank, slot),
                task=task,
                events=events,
                canonical_rows=rows,
            )
            if authorization is not None:
                validate_retry_repair_identity(authorization, repo_root=args.repo_root)
    counters = screening_counters(rows, events)
    write_fsync_json(summary_path, {
        "schema_version": "formal_v23_h8_diversity_screen_summary_v1",
        "status": "IN_PROGRESS",
        "completed_rollouts": len(rows),
        "expected_rollouts": expected_rollouts,
        "tasks": task_summary(manifest, rows),
        "screening_manifest_sha256": manifest_sha256,
        "source_resolution_manifest_sha256": source_resolution_manifest_sha256,
        "formal_horizon": "H8",
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "model_calls": counters["target_model_call_attempts"],
        "canonical_valid_outcomes": counters["canonical_valid_outcomes"],
        "target_model_call_attempts": counters["target_model_call_attempts"],
        "infrastructure_failed_attempts": counters["infrastructure_failed_attempts"],
        "infrastructure_retries": counters["infrastructure_retries"],
        "target_model_reward_rollouts": len(rows),
        "dependency_strategy": dependency_contract["dependency_strategy"],
        "dependency_relay": dependency_contract["dependency_relay"],
        "managed_python": dependency_contract["managed_python"],
        "uv_cache": dependency_contract["uv_cache"],
    })

    os.environ.update(
        {
            "PYTHONHASHSEED": str(SEED_BASE),
            "VLLM_USE_V1": "1",
            "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
            "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
            "VLLM_USE_RAY_SPMD_WORKER": "1",
            "VLLM_USE_RAY_COMPILED_DAG": "0",
            "VLLM_RAY_PER_WORKER_GPUS": "1",
            "RAY_TMPDIR": RAY_TMPDIR,
        }
    )

    import ray
    import formal_v22_stage0a_action_format as stage0a
    from skyrl_gym.envs import register
    from skyrl_gym.envs.registration import registry
    from skyrl_train.entrypoints.main_base import create_ray_wrapped_inference_engines_from_config
    from skyrl_train.generators.skyrl_gym_generator import SkyRLGymGenerator
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE
    from transformers import AutoTokenizer

    existing = registry.get(ENV_ID)
    if existing is None:
        register(id=ENV_ID, entry_point="terminal_rlsd.termigen_skyrl_env:TermiGenSkyRLEnv")
    elif getattr(existing, "entry_point", None) != "terminal_rlsd.termigen_skyrl_env:TermiGenSkyRLEnv":
        raise RuntimeError(f"environment registry collision for {ENV_ID}")

    tokenizer = AutoTokenizer.from_pretrained(str(args.model), trust_remote_code=True, use_fast=True)
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id
    cfg = build_config(str(args.model))
    config_payload = {
        "model": str(args.model),
        "thinking_mode": "thinking_on",
        "generation_budget": PROTOCOL_G,
        "context_limit": CONTEXT_LIMIT,
        "max_input_length": MAX_INPUT_LENGTH,
        "context_formula": "40960 - 4096 - 256 = 36608",
        "horizon": HORIZON,
        "rollouts_per_task": ROLLOUTS_PER_TASK,
        "seed_formula": "70000 + (screen_rank - 1) * 8 + (rollout_slot - 1)",
        "temperature": 0.7,
        "top_p": 0.95,
        "min_p": 0.0,
        "top_k": -1,
        "stop": ["</command>", "</action>"],
        "include_stop_str_in_output": True,
        "num_inference_engines": 2,
        "inference_engine_tensor_parallel_size": 4,
            "screening_manifest_sha256": manifest_sha256,
        "source_resolution_manifest_sha256": source_resolution_manifest_sha256,
        "runtime_manifest_sha256": R2_RUNTIME_MANIFEST_SHA256,
        "relay_manifest_sha256": R2_RELAY_MANIFEST_SHA256,
        "bundle_manifest_sha256": R2_BUNDLE_MANIFEST_SHA256,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "dependency_strategy": dependency_contract["dependency_strategy"],
        "dependency_relay": dependency_contract["dependency_relay"],
    }
    write_fsync_json(output / "resolved_screening_config.json", config_payload)

    ray.init(
        runtime_env={
            "env_vars": {
                "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
                "VLLM_USE_V1": "1",
                "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
                "PYTHONPATH": str(args.repo_root / "src") + ":" + str(args.repo_root / "scripts"),
                "RAY_TMPDIR": RAY_TMPDIR,
            }
        },
        ignore_reinit_error=True,
    )
    engines = []
    client = None
    try:
        # The pinned Stage0A helper has a historical module-level HORIZON=4.
        # Override only that runner-local compatibility constant so the frozen
        # v2.3 H8 contract reaches both the environment and loop guard.
        stage0a.HORIZON = HORIZON
        stage0a.install_instrumented_vllm_actor()
        engines = create_ray_wrapped_inference_engines_from_config(cfg, None, tokenizer)
        client = build_instrumented_client(engines, stage0a)
        base = SkyRLGymGenerator(
            generator_cfg=cfg.generator,
            skyrl_gym_cfg=cfg.environment.skyrl_gym,
            inference_engine_client=client,
            tokenizer=tokenizer,
            model_name=str(args.model),
        )
        generator = stage0a.Stage0AGenerator(base, client, PROTOCOL_G, MAX_INPUT_LENGTH, "current_thinking")
        for task in tasks:
            rank = int(task["screen_rank"])
            task_root = Path(source_map[rank]["resolved_canonical_source_path"])
            instruction = (task_root / "instruction.md").read_text(encoding="utf-8").strip()
            agent_timeout_s, verifier_timeout_s = stage0a.load_task_timeouts(task_root)
            for slot in range(1, ROLLOUTS_PER_TASK + 1):
                key = (rank, slot)
                if key in rows:
                    continue
                retry_authorization = retry_authorization_for_failed_key(
                    key=key,
                    task=task,
                    events=events,
                    canonical_rows=rows,
                )
                retry_authorized = retry_authorization is not None
                seed = effective_seed(rank, slot)
                runtime_root = output / "runtime" / f"rank_{rank:03d}" / f"slot_{slot:02d}"
                journal = runtime_root / "raw_assistant_outputs.jsonl"
                extra = {
                    "extra_info": {
                        "task_id": task["task_id"],
                        "task_instruction": instruction,
                        "source_path": str(task_root),
                        "sif_path": task["sif"]["path"],
                        "tests_path": str(task_root / "tests"),
                        "runtime_root": str(runtime_root),
                        "apptainer_path": str(args.apptainer),
                        "source_commit": SOURCE_COMMIT,
                        "sif_sha256": task["sif"]["sha256"],
                        "agent_timeout_sec": agent_timeout_s,
                        "verifier_timeout_sec": verifier_timeout_s,
                        "screen_rank": rank,
                        "rollout_slot": slot,
                        "effective_seed": seed,
                        "generation_budget": PROTOCOL_G,
                        "journal_path": str(journal),
                        "dependency_strategy": dependency_contract["dependency_strategy"],
                        "dependency_relay": dependency_contract["dependency_relay"],
                        "instance_binds": dependency_contract["instance_binds"],
                        "instance_environment": dependency_contract["instance_environment"],
                    },
                    "max_turns": HORIZON,
                }
                prompt = [
                    {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE},
                    {"role": "user", "content": instruction},
                ]
                started = datetime.now(timezone.utc).isoformat()
                if retry_authorization is not None:
                    retry_started = {
                        "schema_version": "formal_v23_h8_diversity_screen_event_v1",
                        "event": LIFECYCLE_RETRY_STARTED_EVENT,
                        "status": "STARTED",
                        "screen_rank": rank,
                        "rollout_slot": slot,
                        "effective_seed": seed,
                        "task_id": task["task_id"],
                        "authorization_event_sha256": canonical_sha(retry_authorization),
                        "retry_count": 1,
                        "adaptive_resampling": False,
                        "started_at": started,
                    }
                    append_jsonl(events_path, retry_started)
                    events.append(retry_started)
                try:
                    result = await generator.agent_loop(
                        copy.deepcopy(prompt),
                        ENV_ID,
                        extra,
                        stage0a.sampling_params(seed, PROTOCOL_G),
                    )
                except Exception as exc:
                    failure_event = {
                        "schema_version": "formal_v23_h8_diversity_screen_event_v1",
                        "event": "screening_request_or_lifecycle_failure",
                        "status": "FORMAL_SCREEN_INFRA_BLOCKED" if retry_authorized else "BLOCKED_ENDLESS_INTEGRITY",
                        "screen_rank": rank,
                        "rollout_slot": slot,
                        "effective_seed": seed,
                        "task_id": task["task_id"],
                        "detail": repr(exc),
                        "raw_journal_path": str(journal),
                    }
                    append_jsonl(events_path, failure_event)
                    events.append(failure_event)
                    if retry_authorized:
                        raise RuntimeError(
                            f"FORMAL_SCREEN_INFRA_BLOCKED at rank={rank} slot={slot}; no second retry authorized"
                        ) from exc
                    raise RuntimeError(f"screening stopped at rank={rank} slot={slot}; no resampling authorized") from exc
                reward = float(result["reward"])
                if reward not in (0.0, 1.0):
                    raise RuntimeError(f"non-binary verifier reward at rank={rank} slot={slot}: {reward}")
                row = {
                    "schema_version": "formal_v23_h8_diversity_screen_rollout_v1",
                    "valid_outcome": True,
                    "screen_rank": rank,
                    "ordered_index": int(task["ordered_index"]),
                    "task_id": task["task_id"],
                    "rollout_slot": slot,
                    "effective_seed": seed,
                    "seed_formula": "70000 + (screen_rank - 1) * 8 + (rollout_slot - 1)",
                    "source_commit": SOURCE_COMMIT,
                    "dataset_revision": DATASET_REVISION,
                    "task_tree_sha256": task["task_tree_sha256"],
                    "primary_family": task.get("primary_family", "UNKNOWN"),
                    "sif_sha256": task["sif"]["sha256"],
                    "model_path": str(args.model),
                    "generation_budget": PROTOCOL_G,
                    "max_input_length": MAX_INPUT_LENGTH,
                    "horizon": HORIZON,
                    "sampling_params": stage0a.sampling_params(seed, PROTOCOL_G),
                    "raw_journal_path": str(journal),
                    "raw_journal_exists": journal.is_file(),
                    "raw_journal_sha256": file_sha256(journal) if journal.is_file() else None,
                    "response_ids_sha256": result.get("response_ids_sha256"),
                    "loss_mask_sha256": result.get("loss_mask_sha256"),
                    "prompt_ids_sha256": result.get("prompt_ids_sha256"),
                    "turn_count": len(result.get("turns", [])),
                    "turns": result.get("turns", []),
                    "fully_parser_valid": bool(result.get("fully_parser_valid")),
                    "episode_termination_cause": result.get("episode_termination_cause"),
                    "verifier_reward": reward,
                    "success": reward == 1.0,
                    "model_calls": 1,
                    "optimizer_updates": 0,
                    "critic_calls": 0,
                    "teacher_forwards": 0,
                    "blind_evaluation_trajectories": 0,
                    "dependency_strategy": dependency_contract["dependency_strategy"],
                    "dependency_relay": dependency_contract["dependency_relay"],
                    "managed_python": dependency_contract["managed_python"],
                    "uv_cache": dependency_contract["uv_cache"],
                    "runtime_manifest_sha256": R2_RUNTIME_MANIFEST_SHA256,
                    "relay_manifest_sha256": R2_RELAY_MANIFEST_SHA256,
                    "bundle_manifest_sha256": R2_BUNDLE_MANIFEST_SHA256,
                    "started_at_utc": started,
                    "completed_at_utc": datetime.now(timezone.utc).isoformat(),
                    "elapsed_seconds": time.time() - datetime.fromisoformat(started).timestamp(),
                    "trajectory_sha256": canonical_sha({
                        "task_id": task["task_id"],
                        "screen_rank": rank,
                        "slot": slot,
                        "seed": seed,
                        "reward": reward,
                        "turns": result.get("turns", []),
                        "response_ids_sha256": result.get("response_ids_sha256"),
                        "loss_mask_sha256": result.get("loss_mask_sha256"),
                    }),
                }
                append_jsonl(ledger_path, row)
                rows[key] = row
                counters = screening_counters(rows, load_events(events_path))
                write_fsync_json(summary_path, {
                    "schema_version": "formal_v23_h8_diversity_screen_summary_v1",
                    "status": "IN_PROGRESS",
                    "completed_rollouts": len(rows),
                    "expected_rollouts": expected_rollouts,
                    "tasks": task_summary(manifest, rows),
                    "screening_manifest_sha256": manifest_sha256,
                    "formal_horizon": "H8",
                    "model_calls": len(rows),
                    "target_model_reward_rollouts": len(rows),
                    "optimizer_updates": 0,
                    "critic_calls": 0,
                    "teacher_forwards": 0,
                    "blind_evaluation_trajectories": 0,
                    "canonical_valid_outcomes": counters["canonical_valid_outcomes"],
                    "target_model_call_attempts": counters["target_model_call_attempts"],
                    "infrastructure_failed_attempts": counters["infrastructure_failed_attempts"],
                    "infrastructure_retries": counters["infrastructure_retries"],
                    "model_calls": counters["target_model_call_attempts"],
                    "target_model_reward_rollouts": counters["canonical_valid_outcomes"],
                })
                print(json.dumps({"screen_rank": rank, "slot": slot, "task_id": task["task_id"], "reward": reward, "completed": len(rows)}, sort_keys=True), flush=True)
    finally:
        if client is not None:
            try:
                await client.teardown()
            except Exception:
                pass
        try:
            ray.shutdown()
        except Exception:
            pass
    final_summary = json.loads(summary_path.read_text(encoding="utf-8"))
    counters = screening_counters(rows, load_events(events_path))
    final_summary["status"] = "COMPLETE"
    final_summary["completed_rollouts"] = len(rows)
    final_summary["screening_manifest_sha256"] = manifest_sha256
    final_summary["source_resolution_manifest_sha256"] = source_resolution_manifest_sha256
    final_summary.update(counters)
    final_summary["model_calls"] = counters["target_model_call_attempts"]
    final_summary["target_model_reward_rollouts"] = counters["canonical_valid_outcomes"]
    final_summary["task_counts_by_band"] = {
        band: sum(1 for item in final_summary["tasks"] if item.get("difficulty_band") == band)
        for band in ("FLOOR", "HARD_RESERVE", "CORE_MIXED", "NEAR_CEILING")
    }
    final_summary["family_counts"] = {
        family: sum(1 for item in final_summary["tasks"] if item.get("primary_family") == family)
        for family in sorted({item.get("primary_family", "UNKNOWN") for item in final_summary["tasks"]})
    }
    write_fsync_json(summary_path, final_summary)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--expected-manifest-canonical-sha256")
    parser.add_argument("--source-resolution-manifest", type=Path, required=True)
    parser.add_argument("--type-manifest", type=Path)
    parser.add_argument("--qualification-manifest", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--dependency-relay", type=Path, required=True)
    parser.add_argument("--managed-python", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
