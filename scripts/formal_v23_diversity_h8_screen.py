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
PROTOCOL_G = 4096
CONTEXT_LIMIT = 40960
SAFETY_MARGIN = 256
MAX_INPUT_LENGTH = CONTEXT_LIMIT - PROTOCOL_G - SAFETY_MARGIN  # 36608
HORIZON = 8
ROLLOUTS_PER_TASK = 8
SEED_BASE = 70000
EXPECTED_TASKS = 96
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
    if not 1 <= screen_rank <= EXPECTED_TASKS:
        raise ValueError("screen_rank must be in 1..96")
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
    outcomes.  Exact retry authorization is counted independently.
    """

    infrastructure_failed = sum(
        1
        for event in events
        if event.get("event") == "screening_request_or_lifecycle_failure"
        and event.get("status")
        in {"BLOCKED_ENDLESS_INTEGRITY", "FORMAL_SCREEN_INFRA_BLOCKED"}
    )
    retries = sum(
        1
        for event in events
        if event.get("event") == "APPROVED_EXACT_INFRA_RETRY_AFTER_STDIO_REPAIR"
    )
    return {
        "canonical_valid_outcomes": len(rows),
        "target_model_call_attempts": len(rows) + infrastructure_failed,
        "infrastructure_failed_attempts": infrastructure_failed,
        "infrastructure_retries": retries,
    }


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


def write_fsync_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def normalize_and_validate_frozen_manifest(manifest: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate the immutable Boundary-A manifest and normalize only in memory.

    The manifest on disk is never rewritten.  The returned payload adds the
    old internal ``training_screen_tasks`` alias solely so the existing
    summary code can consume the exact Boundary-A ``screening_tasks`` list.
    """
    if manifest.get("schema_version") != FROZEN_MANIFEST_SCHEMA:
        raise RuntimeError("unsupported frozen screening manifest schema")
    if manifest.get("status") != FROZEN_MANIFEST_STATUS:
        raise RuntimeError("screening manifest is not Boundary-A frozen")
    declared_manifest_hash = manifest.get("canonical_manifest_sha256")
    canonical_payload = dict(manifest)
    canonical_payload.pop("canonical_manifest_sha256", None)
    if declared_manifest_hash != FROZEN_MANIFEST_CANONICAL_SHA256:
        raise RuntimeError("frozen screening manifest declared canonical hash mismatch")
    if canonical_sha(canonical_payload) != FROZEN_MANIFEST_CANONICAL_SHA256:
        raise RuntimeError("frozen screening manifest canonical hash mismatch")

    tasks = manifest.get("screening_tasks")
    if not isinstance(tasks, list) or len(tasks) != EXPECTED_TASKS:
        raise RuntimeError("frozen screening manifest must contain exactly 96 screening tasks")
    if [int(item.get("screen_rank", -1)) for item in tasks] != list(range(1, EXPECTED_TASKS + 1)):
        raise RuntimeError("screen ranks are not exactly 1..96")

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

    rollout_keys = manifest.get("rollout_keys")
    if not isinstance(rollout_keys, list) or len(rollout_keys) != EXPECTED_TASKS * ROLLOUTS_PER_TASK:
        raise RuntimeError("frozen screening manifest must contain exactly 768 rollout keys")
    expected_keys = {(rank, slot) for rank in range(1, EXPECTED_TASKS + 1) for slot in range(1, ROLLOUTS_PER_TASK + 1)}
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
    audit = {
        "schema_version": FROZEN_MANIFEST_SCHEMA,
        "status": FROZEN_MANIFEST_STATUS,
        "task_count": len(tasks),
        "rollout_key_count": len(rollout_keys),
        "screen_rank_range": [1, EXPECTED_TASKS],
        "seed_range": [effective_seed(1, 1), effective_seed(EXPECTED_TASKS, ROLLOUTS_PER_TASK)],
        "blind_tasks_rejected": True,
        "canonical_manifest_sha256": declared_manifest_hash,
        "normalized_in_memory_only": True,
    }
    return normalized, audit


def load_source_resolution_manifest(
    path: Path,
    manifest: dict[str, Any],
) -> dict[int, dict[str, Any]]:
    """Validate the model-free per-task source map before importing Ray/Qwen."""
    if not path.is_file():
        raise RuntimeError(f"source-resolution manifest is missing: {path}")
    bytes_before = file_sha256(path)
    payload = json.loads(path.read_text(encoding="utf-8"))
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
    manifest, manifest_audit = normalize_and_validate_frozen_manifest(manifest)
    tasks = manifest["training_screen_tasks"]
    source_map = load_source_resolution_manifest(args.source_resolution_manifest, manifest)
    source_resolution_manifest_sha256 = file_sha256(args.source_resolution_manifest)
    manifest_bytes_after = file_sha256(args.manifest)
    if manifest_bytes_after != manifest_bytes_before:
        raise RuntimeError("frozen screening manifest changed during preflight")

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
    counters = screening_counters(rows, events)
    write_fsync_json(summary_path, {
        "schema_version": "formal_v23_h8_diversity_screen_summary_v1",
        "status": "IN_PROGRESS",
        "completed_rollouts": len(rows),
        "expected_rollouts": EXPECTED_TASKS * ROLLOUTS_PER_TASK,
        "tasks": task_summary(manifest, rows),
        "screening_manifest_sha256": FROZEN_MANIFEST_CANONICAL_SHA256,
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
        "screening_manifest_sha256": FROZEN_MANIFEST_CANONICAL_SHA256,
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
                retry_authorized = any(
                    event.get("event") == "APPROVED_EXACT_INFRA_RETRY_AFTER_STDIO_REPAIR"
                    and int(event.get("screen_rank", -1)) == rank
                    and int(event.get("rollout_slot", -1)) == slot
                    for event in events
                )
                retry_failed = any(
                    event.get("event") == "screening_request_or_lifecycle_failure"
                    and event.get("status") == "FORMAL_SCREEN_INFRA_BLOCKED"
                    and int(event.get("screen_rank", -1)) == rank
                    and int(event.get("rollout_slot", -1)) == slot
                    for event in events
                )
                original_blocked = any(
                    int(event.get("screen_rank", -1)) == rank
                    and int(event.get("rollout_slot", -1)) == slot
                    and event.get("status") == "BLOCKED_ENDLESS_INTEGRITY"
                    for event in events
                )
                if key == (4, 1) and original_blocked and not retry_authorized:
                    authorization = {
                        "schema_version": "formal_v23_h8_diversity_screen_event_v1",
                        "event": "APPROVED_EXACT_INFRA_RETRY_AFTER_STDIO_REPAIR",
                        "status": "AUTHORIZED",
                        "screen_rank": rank,
                        "rollout_slot": slot,
                        "effective_seed": effective_seed(rank, slot),
                        "task_id": task["task_id"],
                        "repair_commit": repository_head(args.repo_root),
                        "repair_adapter_sha256": file_sha256(args.repo_root / "src" / "terminal_rlsd" / "termigen_env.py"),
                        "original_failed_attempt_identity": {
                            "screen_rank": rank,
                            "rollout_slot": slot,
                            "effective_seed": effective_seed(rank, slot),
                            "task_id": task["task_id"],
                        },
                        "prior_valid_canonical_outcome_exists": False,
                        "retry_count": 1,
                        "adaptive_resampling": False,
                    }
                    append_jsonl(events_path, authorization)
                    events.append(authorization)
                    retry_authorized = True
                if key == (4, 1) and retry_failed:
                    raise RuntimeError(
                        "FORMAL_SCREEN_INFRA_BLOCKED: rank=4 slot=1 already consumed its only exact retry"
                    )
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
                    "expected_rollouts": EXPECTED_TASKS * ROLLOUTS_PER_TASK,
                    "tasks": task_summary(manifest, rows),
                    "screening_manifest_sha256": FROZEN_MANIFEST_CANONICAL_SHA256,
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
    final_summary["screening_manifest_sha256"] = FROZEN_MANIFEST_CANONICAL_SHA256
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
    parser.add_argument("--source-resolution-manifest", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--dependency-relay", type=Path, required=True)
    parser.add_argument("--managed-python", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
