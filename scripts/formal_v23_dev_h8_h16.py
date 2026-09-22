#!/usr/bin/env python3
"""Formal v2.3 DEV-only paired H8/H16 calibration runner.

The runner owns exactly the ten permanently consumed DEV identities from
Protocol 106.  It reuses the audited Stage 0A vLLM instrumentation, but freezes
the horizon, seed schedule, r2 offline runtime, and evidence schema locally.
There is no optimizer, critic, teacher, guideline, formal evaluation, or
formal-pool task access in this script.
"""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any
from uuid import uuid4


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

import formal_v22_stage0a_action_format as stage0a  # noqa: E402
import formal_v23_r2_forward_only_phase_a as r2  # noqa: E402


PROTOCOL_COMMIT = "6846b8668e3a2714cd74ccac8d269a932e15cba2"
SOURCE_COMMIT = "99f4c74b75faacf21e53d3dc01df170902e924cb"
DATASET_REVISION = "26ecf78458e7f756e4d06780d5fbf3dd78e91815"
RUNTIME_VERSION = "formal-v23-forward-only-offline-runtime-20260922-r2"
RELAY_VERSION = "formal-v23-forward-only-offline-relay-20260922-r2"
RUNTIME_MANIFEST_SHA256 = "59c2a245379ae86564837c7f64b750e7b7381702826b0efc7cb9c5db25287032"
RELAY_MANIFEST_SHA256 = "b472e6c911859fea4214706c1249da2881ef1ba45766b670e4354d02abb9dab1"
BUNDLE_MANIFEST_SHA256 = "d6bf0cbd4baf0e72c182f356c1629bc92463e11e7f92d98111f35a638933ba08"
MODEL_PATH = "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B"
CONTEXT_LIMIT = 40960
GENERATION_BUDGET = 4096
SAFETY_MARGIN = 256
MAX_INPUT_LENGTH = CONTEXT_LIMIT - GENERATION_BUDGET - SAFETY_MARGIN
TASKS = (
    "task_000000_015c9641",
    "task_000000_01ee6df4",
    "task_000000_0228cd64",
    "task_000000_02943f57",
    "task_000000_0319faa5",
    "task_000000_0326fa70",
    "task_000000_03444611",
    "task_000000_034899ca",
    "task_000000_036e5aea",
    "task_000000_03886675",
)
HORIZONS = (8, 16)
SLOTS = 8
EXPECTED_PER_HORIZON = len(TASKS) * SLOTS
EXPECTED_TOTAL = EXPECTED_PER_HORIZON * len(HORIZONS)
DEV_SEED_BASE = 62000
ENV_ENTRY_POINT = "terminal_rlsd.termigen_skyrl_env:TermiGenSkyRLEnv"

EXPECTED_SIFS = {
    "task_000000_015c9641": (51056640, "670163db01af101c6a4b2af7454f89668c7fe55fd087a9c81f6888db60ded74f"),
    "task_000000_01ee6df4": (49573888, "441859c578d161ce58b84fe57994a5cafe0ce8f3d1418319ff70cbba6c959c58"),
    "task_000000_0228cd64": (49569792, "d7a524cbde6877a40df3f40a806b615a438343e6a6d035d0c271e7518132ce4c"),
    "task_000000_02943f57": (53411840, "4624a4833c64117a270d67d98c43ca58d5dbc678787725cd35337033dae38eba"),
    "task_000000_0319faa5": (104902656, "60e4cddc00be31c7ced814f2395faa52a50db27aba0823d1d30fc32ea8911606"),
    "task_000000_0326fa70": (49569792, "c66ba205e9e569083dcddba1400c5e83db432e8bf6112a886f8e28ba22b010d8"),
    "task_000000_03444611": (76926976, "ceb780dc2d478f3df4b4c748c64d6cea0e658bc3ffaebdf610376b755ff4504f"),
    "task_000000_034899ca": (49569792, "b55ef25899e40d1fa5f45006a3fc324aa41aa050b389750a5d197cca4773d793"),
    "task_000000_036e5aea": (104898560, "63c1208259f650ed4a9ff464145a644ac2fe4fbca267d5dca9369be625c523dd"),
    "task_000000_03886675": (49565696, "37cfbf694b55e9f38bbceb4ebab24533d204a8a46cfb227c9976f519d83fac1c"),
}

EXPECTED_MODEL = {
    "config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
    "generation_config_sha256": "2325da0f15bb848e018c5ae071b7943332e9f871d6b60e2ed22ca97d4cb993d2",
    "tokenizer_config_sha256": "d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101",
    "tokenizer_json_sha256": "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4",
    "safetensors_index_sha256": "f9fdbcb91c23971c13ec5d5f2573d2349e8f61f2f049371ec699281748fdb1bc",
    "weight_shards": {
        "model-00001-of-00005.safetensors": {"bytes": 3996250744, "sha256": "31d6a825ae35f11fb85b195b4c42c146c051e446433125a215336abdf95cbf5f"},
        "model-00002-of-00005.safetensors": {"bytes": 3993160032, "sha256": "5991236cea6fe21f3d43cab0f0e84448734fbbe0789816202989f2ddc9d18282"},
        "model-00003-of-00005.safetensors": {"bytes": 3959604768, "sha256": "c5185c4794be2d8a9784d5753c9922db38df478ce11f9ed0b415b7304d896836"},
        "model-00004-of-00005.safetensors": {"bytes": 3187841392, "sha256": "b5ee7de71fbf17db3d5704e0c8f2bc7d005ca9e1d7ca2aeb19827b0cfcaa917a"},
        "model-00005-of-00005.safetensors": {"bytes": 1244659840, "sha256": "20c2d6366ab85c90786ccdd829cd2b9e7d30ef3b2ebbb998280e7e4014b542ff"},
    },
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def write_fsync_json(path: Path, value: Any) -> None:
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


def effective_seed(task_index: int, slot: int) -> int:
    if not 0 <= task_index < len(TASKS) or not 1 <= slot <= SLOTS:
        raise ValueError("invalid DEV task index or slot")
    return DEV_SEED_BASE + task_index * SLOTS + (slot - 1)


def resolve_task(task_id: str, args: argparse.Namespace) -> tuple[Path, Path]:
    if task_id == "task_000000_015c9641":
        return args.readiness_root / task_id, args.readiness_root / "staged" / task_id / "container.sif"
    return args.source_root / task_id, args.sif_root / f"{task_id}.sif"


def model_identity(model: Path) -> dict[str, Any]:
    if str(model.resolve()) != MODEL_PATH:
        raise RuntimeError(f"wrong model path; exact historical Qwen3-8B required: {model}")
    if not model.is_dir():
        raise RuntimeError(f"model directory missing: {model}")
    files = {
        "config_sha256": model / "config.json",
        "generation_config_sha256": model / "generation_config.json",
        "tokenizer_config_sha256": model / "tokenizer_config.json",
        "tokenizer_json_sha256": model / "tokenizer.json",
        "safetensors_index_sha256": model / "model.safetensors.index.json",
    }
    actual: dict[str, Any] = {key: sha256_file(path) for key, path in files.items() if path.is_file()}
    if actual != {key: EXPECTED_MODEL[key] for key in files}:
        raise RuntimeError(f"Qwen3-8B metadata hash mismatch: {actual}")
    shards: dict[str, Any] = {}
    for name, expected in EXPECTED_MODEL["weight_shards"].items():
        path = model / name
        if not path.is_file() or path.stat().st_size != expected["bytes"]:
            raise RuntimeError(f"model shard size mismatch: {path}")
        actual_hash = sha256_file(path)
        if actual_hash != expected["sha256"]:
            raise RuntimeError(f"model shard hash mismatch: {path}")
        shards[name] = {"bytes": path.stat().st_size, "sha256": actual_hash}
    return {"path": str(model), "model_family": "Qwen3-8B", **actual, "weight_shards": shards, "context_limit": CONTEXT_LIMIT}


def verify_bundle(bundle: Path, bundle_manifest: Path) -> dict[str, Any]:
    if sha256_file(bundle_manifest) != BUNDLE_MANIFEST_SHA256:
        raise RuntimeError("r2 bundle manifest file hash mismatch")
    payload = json.loads(bundle_manifest.read_text(encoding="utf-8"))
    if payload.get("manifest_sha256") != RUNTIME_MANIFEST_SHA256 or payload.get("runtime_version") != RUNTIME_VERSION:
        raise RuntimeError("r2 runtime identity mismatch")
    if payload.get("relay_version") != RELAY_VERSION:
        raise RuntimeError("r2 relay identity mismatch")
    required = (
        bundle / "relay" / "root_local_bin" / "apt-get",
        bundle / "relay" / "root_local_bin" / "curl",
        bundle / "relay" / "root_local_bin" / "uv",
        bundle / "relay" / "uv_cache_seed",
        bundle / "managed_python" / "cpython-3.12.14-linux-x86_64-gnu" / "bin" / "python3.12",
    )
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise RuntimeError("r2 bundle missing: " + ", ".join(missing))
    return payload


def task_records(args: argparse.Namespace) -> list[dict[str, Any]]:
    records = []
    for task_index, task_id in enumerate(TASKS):
        source, sif = resolve_task(task_id, args)
        expected_bytes, expected_sha = EXPECTED_SIFS[task_id]
        if not source.is_dir() or not sif.is_file():
            raise RuntimeError(f"missing DEV source/SIF for {task_id}: {source}, {sif}")
        if sif.stat().st_size != expected_bytes or sha256_file(sif) != expected_sha:
            raise RuntimeError(f"SIF identity mismatch for {task_id}")
        records.append(
            {
                "task_index": task_index,
                "task_id": task_id,
                "source_path": str(source),
                "source_tree_sha256": r2.tree_summary(source)["tree_sha256"],
                "sif": {"path": str(sif), "bytes": expected_bytes, "sha256": expected_sha},
            }
        )
    return records


def runtime_contract(bundle: Path, cache: Path, logs: Path) -> dict[str, Any]:
    relay = bundle / "relay"
    return {
        "instance_binds": [
            f"{relay / 'root_local_bin'}:/root/.local/bin:ro",
            f"{relay / 'apt_archives'}:/var/cache/apt/archives:ro",
            f"{cache}:/root/.cache/uv:rw",
            f"{bundle / 'managed_python'}:/root/.local/share/uv/python:ro",
            f"{logs}:/root/formal-v23-logs:rw",
        ],
        "instance_environment": {
            "HOME": "/root",
            "PATH": "/root/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "FORMAL_V23_RELAY_BIN": "/root/.local/bin",
            "FORMAL_V23_APT_RELAY_LOG": "/root/formal-v23-logs/apt.log",
            "UV_OFFLINE": "1",
            "UV_PYTHON_DOWNLOADS": "never",
            "UV_PYTHON_INSTALL_DIR": "/root/.local/share/uv/python",
            "UV_CACHE_DIR": "/root/.cache/uv",
            "UV_PYTHON": "/root/.local/share/uv/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3.12",
            "PIP_NO_INDEX": "1",
        },
    }


def load_rows(path: Path) -> dict[tuple[int, int, int], dict[str, Any]]:
    rows = {}
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            key = (int(row["horizon"]), int(row["task_index"]), int(row["slot"]))
            if key in rows:
                raise RuntimeError(f"duplicate rollout key: {key}")
            rows[key] = row
    return rows


def blocked_keys(path: Path) -> set[tuple[int, int, int]]:
    result = set()
    if not path.exists():
        return result
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            event = json.loads(line)
            if event.get("event") == "rollout_blocked":
                result.add((int(event["horizon"]), int(event["task_index"]), int(event["slot"])))
    return result


def build_config(model: Path, horizon: int):
    from omegaconf import OmegaConf

    stage0a.HORIZON = horizon
    # Keep the legacy Stage 0A ladder helper unchanged.  Protocol 106 freezes
    # a separate G=4096 contract, so construct that config explicitly here
    # instead of smuggling 4096 through the old 256..2048 validator.
    return OmegaConf.create(
        {
            "generator": {
                "backend": "vllm",
                "run_engines_locally": True,
                "num_inference_engines": 2,
                "inference_engine_tensor_parallel_size": 4,
                "model_dtype": "bfloat16",
                "vllm_v1_disable_multiproc": True,
                "enable_prefix_caching": False,
                "enforce_eager": True,
                "max_input_length": MAX_INPUT_LENGTH,
                "max_num_batched_tokens": 4096,
                "max_num_seqs": 4,
                "gpu_memory_utilization": 0.40,
                "async_engine": True,
                "batched": False,
                "max_turns": horizon,
                "use_conversation_multi_turn": True,
                "thinking_mode": "thinking_on",
                "zero_reward_on_non_stop": False,
                "sampling_params": {
                    "max_generate_length": GENERATION_BUDGET,
                    "temperature": 0.7,
                    "top_p": 0.95,
                    "min_p": 0.0,
                    "top_k": -1,
                    "stop": ["</command>", "</action>"],
                    "include_stop_str_in_output": True,
                    "seed": DEV_SEED_BASE,
                },
            },
            "trainer": {
                "seed": DEV_SEED_BASE,
                "policy": {"model": {"path": str(model)}},
                "placement": {"colocate_all": False},
            },
            "environment": {"skyrl_gym": {"max_env_workers": 1}},
        }
    )


def row_from_result(
    *, result: dict[str, Any], task: dict[str, Any], horizon: int, slot: int, seed: int,
    model: dict[str, Any], config_sha256: str, runtime: dict[str, Any], runtime_root: Path,
) -> dict[str, Any]:
    turns = list(result.get("turns", []))
    journal = runtime_root / "raw_assistant_outputs.jsonl"
    cause = result.get("episode_termination_cause")
    reward = float(result.get("reward", 0.0))
    if reward not in (0.0, 1.0):
        raise RuntimeError(f"non-binary reward for {task['task_id']} H{horizon} slot {slot}: {reward}")
    done_turns = [int(turn["turn_index"]) for turn in turns if turn.get("environment_done")]
    generated = [int(turn["actual_generated_tokens"]) for turn in turns]
    return {
        "schema_version": "formal_v23_dev_h8_h16_rollout_v1",
        "valid_outcome": True,
        "task_index": task["task_index"],
        "task_id": task["task_id"],
        "horizon": horizon,
        "slot": slot,
        "effective_seed": seed,
        "source_commit": SOURCE_COMMIT,
        "dataset_revision": DATASET_REVISION,
        "source_tree_sha256": task["source_tree_sha256"],
        "sif": task["sif"],
        "model": model,
        "thinking_mode": "thinking_on",
        "generation_budget": GENERATION_BUDGET,
        "max_input_length": MAX_INPUT_LENGTH,
        "context_limit": CONTEXT_LIMIT,
        "generation_config_sha256": config_sha256,
        "sampling_params": stage0a.sampling_params(seed, GENERATION_BUDGET),
        "runtime_version": RUNTIME_VERSION,
        "runtime_manifest_sha256": RUNTIME_MANIFEST_SHA256,
        "relay_version": RELAY_VERSION,
        "relay_manifest_sha256": RELAY_MANIFEST_SHA256,
        "bundle_manifest_sha256": BUNDLE_MANIFEST_SHA256,
        "raw_journal_path": str(journal),
        "raw_journal_sha256": sha256_file(journal) if journal.is_file() else None,
        "turn_count": len(turns),
        "turns": turns,
        "final_reward": reward,
        "success": reward == 1.0,
        "termination_reason": cause,
        "horizon_hit": cause == "max_turns_without_done",
        "done_before_horizon": cause == "environment_done" and len(turns) < horizon,
        "unfinished_at_limit": cause == "max_turns_without_done",
        "final_action_type": turns[-1].get("parser_class") if turns else None,
        "success_turn_index": done_turns[0] if reward == 1.0 and done_turns else None,
        "parser_invalid_turn_count": sum(turn.get("parser_class") == "parser_invalid" for turn in turns),
        "command_timeout_count": sum(bool(turn.get("command_timeout")) for turn in turns),
        "fully_parser_valid": bool(result.get("fully_parser_valid")),
        "generated_tokens_per_turn": generated,
        "generated_tokens_total": sum(generated),
        "response_token_count": result.get("response_token_count"),
        "response_ids_sha256": result.get("response_ids_sha256"),
        "loss_mask_sha256": result.get("loss_mask_sha256"),
        "prompt_ids_sha256": result.get("prompt_ids_sha256"),
        "wall_clock_duration_sec": None,
        "model_calls": 1,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "guideline_used": False,
        "blind_evaluation_trajectories": 0,
        "dependency_strategy": "formal_v23_r2_fully_offline_managed_cpython_uv_cache",
        "runtime_contract": runtime,
    }


def horizon_metrics(rows: list[dict[str, Any]], horizon: int) -> dict[str, Any]:
    turns = [turn for row in rows for turn in row.get("turns", [])]
    total_turns = len(turns)
    successes = sum(int(row["success"]) for row in rows)
    task_successes = {task_id: sum(int(row["success"]) for row in rows if row["task_id"] == task_id) for task_id in TASKS}
    return {
        "horizon": horizon,
        "rollouts": len(rows),
        "successes": successes,
        "success_fraction": successes / len(rows) if rows else 0.0,
        "task_successes": task_successes,
        "floor_tasks_0_of_8": sum(value == 0 for value in task_successes.values()),
        "mixed_tasks_1_to_6_of_8": sum(1 <= value <= 6 for value in task_successes.values()),
        "near_ceiling_tasks_7_to_8_of_8": sum(value >= 7 for value in task_successes.values()),
        "horizon_hit_fraction": sum(int(row["horizon_hit"]) for row in rows) / len(rows) if rows else 0.0,
        "done_before_horizon_fraction": sum(int(row["done_before_horizon"]) for row in rows) / len(rows) if rows else 0.0,
        "unfinished_at_limit_fraction": sum(int(row["unfinished_at_limit"]) for row in rows) / len(rows) if rows else 0.0,
        "fully_parser_valid_fraction": sum(int(row["fully_parser_valid"]) for row in rows) / len(rows) if rows else 0.0,
        "parser_invalid_turn_fraction": sum(int(row["parser_invalid_turn_count"]) for row in rows) / total_turns if total_turns else 1.0,
        "command_timeout_turn_fraction": sum(int(row["command_timeout_count"]) for row in rows) / total_turns if total_turns else 1.0,
        "lifecycle_failures": 0,
        "generated_tokens_total": sum(int(row["generated_tokens_total"]) for row in rows),
        "final_action_distribution": dict(Counter(str(row["final_action_type"]) for row in rows)),
        "termination_distribution": dict(Counter(str(row["termination_reason"]) for row in rows)),
    }


def summarize(rows: dict[tuple[int, int, int], dict[str, Any]], positive_summary: dict[str, Any], execution_manifest: dict[str, Any]) -> dict[str, Any]:
    per_horizon = {h: horizon_metrics([row for key, row in rows.items() if key[0] == h], h) for h in HORIZONS}
    h8, h16 = per_horizon[8], per_horizon[16]
    paired = Counter()
    for task_index in range(len(TASKS)):
        for slot in range(1, SLOTS + 1):
            a = bool(rows[(8, task_index, slot)]["success"])
            b = bool(rows[(16, task_index, slot)]["success"])
            paired[f"{int(a)}->{int(b)}"] += 1
    clear = (
        h16["fully_parser_valid_fraction"] >= 0.80
        and h16["parser_invalid_turn_fraction"] <= 0.20
        and h16["command_timeout_turn_fraction"] <= 0.05
        and h16["lifecycle_failures"] == 0
        and h16["unfinished_at_limit_fraction"] <= 0.20
        and (
            h16["successes"] - h8["successes"] >= 8
            or (h8["horizon_hit_fraction"] - h16["horizon_hit_fraction"] >= 0.15 and h16["successes"] >= h8["successes"] - 2)
            or sum(h8["task_successes"][task] == 0 and h16["task_successes"][task] > 0 for task in TASKS) >= 2
        )
    )
    h8_sufficient = (
        h8["fully_parser_valid_fraction"] >= 0.80
        and h8["parser_invalid_turn_fraction"] <= 0.20
        and h8["command_timeout_turn_fraction"] <= 0.05
        and h8["lifecycle_failures"] == 0
        and h8["horizon_hit_fraction"] <= 0.10
        and h16["successes"] - h8["successes"] <= 3
        and sum(h8["task_successes"][task] == 0 and h16["task_successes"][task] > 0 for task in TASKS) < 2
    )
    if len(rows) != EXPECTED_TOTAL:
        status = "DEV_H8_H16_INFRA_BLOCKED"
    elif clear:
        status = "DEV_H16_CLEAR_SUPPORT"
    elif h16["fully_parser_valid_fraction"] >= 0.80 and h16["parser_invalid_turn_fraction"] <= 0.20 and h16["command_timeout_turn_fraction"] <= 0.05 and h16["lifecycle_failures"] == 0 and (h16["horizon_hit_fraction"] < h8["horizon_hit_fraction"] or h16["done_before_horizon_fraction"] > h8["done_before_horizon_fraction"]):
        status = "DEV_H16_DIRECTIONAL_SUPPORT"
    elif h8_sufficient:
        status = "DEV_H8_SUFFICIENT"
    else:
        status = "DEV_HORIZON_INCONCLUSIVE"
    return {
        "schema_version": "formal_v23_dev_h8_h16_summary_v1",
        "status": status,
        "positive_control": {"status": positive_summary.get("status"), "passed": positive_summary.get("passed"), "sha256": positive_summary.get("_sha256")},
        "execution_manifest_sha256": execution_manifest.get("manifest_sha256"),
        "expected_total_rollouts": EXPECTED_TOTAL,
        "completed_total_rollouts": len(rows),
        "per_horizon": per_horizon,
        "paired_slot_transitions": dict(sorted(paired.items())),
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "privileged_guideline_uses": 0,
        "formal_training_screen_rollouts": 0,
        "blind_evaluation_trajectories": 0,
        "reward_used_for_adaptive_selection": False,
    }


async def run_horizon(args: argparse.Namespace, horizon: int, tasks: list[dict[str, Any]], rows: dict[tuple[int, int, int], dict[str, Any]], events_path: Path, model: dict[str, Any], config_sha: str) -> None:
    stage0a.HORIZON = horizon
    horizon_root = args.output_root / f"horizon_{horizon:02d}"
    horizon_root.mkdir(parents=True, exist_ok=True)
    cache = horizon_root / "uv_cache"
    if not cache.exists():
        r2.copy_seed(args.bundle / "relay" / "uv_cache_seed", cache)
    relay_logs = horizon_root / "relay_logs"
    relay_logs.mkdir(parents=True, exist_ok=True)
    contract = runtime_contract(args.bundle, cache, relay_logs)
    ray_tmp = Path(f"/mnt/data/ywj/fv23h{horizon}rt")
    ray_tmp.mkdir(parents=True, exist_ok=True)
    os.environ.update({
        "PYTHONHASHSEED": "62000",
        "VLLM_USE_V1": "1",
        "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
        "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
        "VLLM_USE_RAY_SPMD_WORKER": "1",
        "VLLM_USE_RAY_COMPILED_DAG": "0",
        "VLLM_RAY_PER_WORKER_GPUS": "1",
        "RAY_TMPDIR": str(ray_tmp),
        "RAY_ADDRESS": "",
    })
    import ray
    from skyrl_gym.envs import register
    from skyrl_gym.envs.registration import registry
    from skyrl_train.entrypoints.main_base import create_ray_wrapped_inference_engines_from_config
    from skyrl_train.generators.skyrl_gym_generator import SkyRLGymGenerator
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE
    from transformers import AutoTokenizer

    env_id = f"termigen_v23_dev_h{horizon}"
    existing = registry.get(env_id)
    if existing is None:
        register(id=env_id, entry_point=ENV_ENTRY_POINT)
    elif getattr(existing, "entry_point", None) != ENV_ENTRY_POINT:
        raise RuntimeError(f"environment registry collision for {env_id}")
    tokenizer = AutoTokenizer.from_pretrained(str(args.model), trust_remote_code=True, use_fast=True)
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id
    cfg = build_config(args.model, horizon)
    ray.init(
        address=None,
        _temp_dir=str(ray_tmp),
        runtime_env={"env_vars": {"VLLM_ALLOW_INSECURE_SERIALIZATION": "1", "VLLM_USE_V1": "1", "VLLM_ENABLE_V1_MULTIPROCESSING": "0", "PYTHONPATH": os.environ.get("PYTHONPATH", str(REPO_ROOT / "src") + ":" + str(REPO_ROOT / "scripts"))}},
        ignore_reinit_error=False,
    )
    engines = []
    client = None
    try:
        stage0a.install_instrumented_vllm_actor()
        engines = create_ray_wrapped_inference_engines_from_config(cfg, None, tokenizer)
        client = stage0a.InstrumentedInferenceEngineClient(engines)
        base = SkyRLGymGenerator(
            generator_cfg=cfg.generator,
            skyrl_gym_cfg=cfg.environment.skyrl_gym,
            inference_engine_client=client,
            tokenizer=tokenizer,
            model_name=str(args.model),
        )
        generator = stage0a.Stage0AGenerator(base, client, GENERATION_BUDGET, MAX_INPUT_LENGTH, "thinking_on")
        for task in tasks:
            source = Path(task["source_path"])
            instruction = (source / "instruction.md").read_text(encoding="utf-8").strip()
            agent_timeout, verifier_timeout = stage0a.load_task_timeouts(source)
            for slot in range(1, SLOTS + 1):
                key = (horizon, int(task["task_index"]), slot)
                if key in rows:
                    continue
                if key in blocked_keys(events_path):
                    raise RuntimeError(f"blocked key cannot be resampled: {key}")
                seed = effective_seed(int(task["task_index"]), slot)
                runtime_root = horizon_root / "runtime" / f"task_{int(task['task_index']):02d}" / f"slot_{slot:02d}"
                journal = runtime_root / "raw_assistant_outputs.jsonl"
                extra = {
                    "extra_info": {
                        "task_id": task["task_id"],
                        "task_instruction": instruction,
                        "sif_path": task["sif"]["path"],
                        "tests_path": str(source / "tests"),
                        "runtime_root": str(runtime_root),
                        "apptainer_path": str(args.apptainer),
                        "source_commit": SOURCE_COMMIT,
                        "sif_sha256": task["sif"]["sha256"],
                        "agent_timeout_sec": agent_timeout,
                        "verifier_timeout_sec": verifier_timeout,
                        "task_index": int(task["task_index"]),
                        "rollout_slot": slot,
                        "effective_seed": seed,
                        "thinking_mode": "thinking_on",
                        "generation_budget": GENERATION_BUDGET,
                        "max_input_length": MAX_INPUT_LENGTH,
                        "instance_binds": contract["instance_binds"],
                        "instance_environment": contract["instance_environment"],
                        "runtime_version": RUNTIME_VERSION,
                        "relay_version": RELAY_VERSION,
                        "bundle_manifest_sha256": BUNDLE_MANIFEST_SHA256,
                    },
                    "max_turns": horizon,
                }
                prompt = [{"role": "system", "content": ENDLESS_SYSTEM_MESSAGE}, {"role": "user", "content": instruction}]
                started = datetime.now(timezone.utc)
                try:
                    result = await generator.agent_loop(prompt, env_id, extra, stage0a.sampling_params(seed, GENERATION_BUDGET))
                except Exception as exc:
                    append_jsonl(events_path, {"schema_version": "formal_v23_dev_h8_h16_event_v1", "event": "rollout_blocked", "status": "DEV_H8_H16_INFRA_BLOCKED", "horizon": horizon, "task_index": task["task_index"], "slot": slot, "effective_seed": seed, "task_id": task["task_id"], "detail": repr(exc), "occurred_before_canonical_row": True})
                    raise
                row = row_from_result(
                    result=result, task=task, horizon=horizon, slot=slot, seed=seed,
                    model=model, config_sha256=config_sha, runtime=contract, runtime_root=runtime_root,
                )
                row["started_at_utc"] = started.isoformat()
                row["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
                append_jsonl(args.rollouts_path, row)
                rows[key] = row
                write_fsync_json(args.output_root / "progress.json", {"completed_rollouts": len(rows), "expected_rollouts": EXPECTED_TOTAL, "last": {"horizon": horizon, "task_id": task["task_id"], "slot": slot}, "model_calls": len(rows), "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0, "formal_evaluation_trajectories": 0})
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


def build_execution_manifest(args: argparse.Namespace, tasks: list[dict[str, Any]], model: dict[str, Any], bundle_payload: dict[str, Any]) -> dict[str, Any]:
    config = {
        "model": model,
        "thinking_mode": "thinking_on",
        "generation_budget": GENERATION_BUDGET,
        "context_limit": CONTEXT_LIMIT,
        "max_input_length": MAX_INPUT_LENGTH,
        "context_formula": "40960 - 4096 - 256 = 36608",
        "temperature": 0.7,
        "top_p": 0.95,
        "min_p": 0.0,
        "top_k": -1,
        "stop": ["</command>", "</action>"],
        "include_stop_str_in_output": True,
        "inference_engines": 2,
        "tensor_parallel_size": 4,
    }
    payload: dict[str, Any] = {
        "schema_version": "formal_v23_dev_h8_h16_execution_manifest_v1",
        "status": "FROZEN_BEFORE_FIRST_INFERENCE",
        "protocol_commit": PROTOCOL_COMMIT,
        "runner_path": str(Path(__file__).resolve()),
        "runner_sha256": sha256_file(Path(__file__).resolve()),
        "model_identity": model,
        "task_order": [task["task_id"] for task in tasks],
        "tasks": tasks,
        "horizons": [{"max_turns": h, "rollouts": EXPECTED_PER_HORIZON} for h in HORIZONS],
        "paired_seed_formula": "62000 + task_index * 8 + (slot - 1)",
        "generation_config": config,
        "generation_config_sha256": canonical_sha(config),
        "runtime_version": RUNTIME_VERSION,
        "runtime_manifest_sha256": RUNTIME_MANIFEST_SHA256,
        "relay_version": RELAY_VERSION,
        "relay_manifest_sha256": RELAY_MANIFEST_SHA256,
        "bundle_manifest_sha256": BUNDLE_MANIFEST_SHA256,
        "bundle_manifest_payload_sha256": bundle_payload.get("manifest_sha256"),
        "positive_control_path": str(args.positive_control_summary),
        "positive_control_sha256": sha256_file(args.positive_control_summary),
        "formal_pool_model_calls_before_inference": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "privileged_guideline_uses": 0,
        "formal_training_screen_rollouts": 0,
        "blind_evaluation_trajectories": 0,
        "reward_used_for_selection": False,
        "no_reward_resampling": True,
        "execution_order": ["H8", "H16"],
    }
    payload["manifest_sha256"] = canonical_sha(payload)
    return payload


async def main_async(args: argparse.Namespace) -> int:
    if args.output_root.exists():
        raise RuntimeError(f"output root already exists; no implicit resume: {args.output_root}")
    args.output_root.mkdir(parents=True)
    os.umask(0o022)
    model = model_identity(args.model)
    bundle_payload = verify_bundle(args.bundle, args.bundle_manifest)
    positive = json.loads(args.positive_control_summary.read_text(encoding="utf-8"))
    positive["_sha256"] = sha256_file(args.positive_control_summary)
    if positive.get("status") != "DEV_POSITIVE_CONTROL_PASS" or positive.get("passed") != 10 or positive.get("failed") != 0:
        raise RuntimeError("10/10 DEV positive-control gate is not PASS")
    tasks = task_records(args)
    execution_manifest = build_execution_manifest(args, tasks, model, bundle_payload)
    write_fsync_json(args.output_root / "execution_manifest.json", execution_manifest)
    # The manifest must be sealed before importing Ray/vLLM or making the first
    # target-model request.
    if json.loads((args.output_root / "execution_manifest.json").read_text())["status"] != "FROZEN_BEFORE_FIRST_INFERENCE":
        raise RuntimeError("execution manifest did not seal")
    args.rollouts_path = args.output_root / "rollouts.jsonl"
    args.events_path = args.output_root / "events.jsonl"
    rows = load_rows(args.rollouts_path)
    if rows:
        raise RuntimeError("existing rollout rows are not allowed in a fresh frozen run")
    for horizon in HORIZONS:
        await run_horizon(args, horizon, tasks, rows, args.events_path, model, execution_manifest["generation_config_sha256"])
    summary = summarize(rows, positive, execution_manifest)
    write_fsync_json(args.output_root / "summary.json", summary)
    print(json.dumps({"status": summary["status"], "completed_rollouts": len(rows), "expected_rollouts": EXPECTED_TOTAL}, sort_keys=True))
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser()
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--source-root", type=Path, required=True)
    p.add_argument("--sif-root", type=Path, required=True)
    p.add_argument("--readiness-root", type=Path, required=True)
    p.add_argument("--bundle", type=Path, required=True)
    p.add_argument("--bundle-manifest", type=Path, required=True)
    p.add_argument("--positive-control-summary", type=Path, required=True)
    p.add_argument("--apptainer", type=Path, required=True)
    p.add_argument("--output-root", type=Path, required=True)
    return p


if __name__ == "__main__":
    cli = parser().parse_args()
    raise SystemExit(asyncio.run(main_async(cli)))
