#!/usr/bin/env python3
"""Frozen-grid N20 BASE evaluator and model-free preflight.

This evaluator intentionally reads only the public student prompt fields from
the training Parquet.  In particular, it never passes oracle_guideline or any
teacher-only sidecar to the student environment.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path
from typing import Any


TASK03_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build03")
N20_ROOT = Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927")
ROOT = TASK03_ROOT
MANIFEST = TASK03_ROOT / "manifests/task03_eval_manifest.json"
TRAIN_PARQUET = N20_ROOT / "data/train20_seed17.parquet"
BASE_MODEL = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
MODEL = BASE_MODEL
EXPECTED_MANIFEST_SHA256 = "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864"
EXPECTED_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
EXPECTED_MODEL_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
EXPECTED_ENV_CLASS = "termigen_formal_v23_h8_screen"
MAX_INPUT_TOKENS = 36608
MAX_GENERATE_TOKENS_PER_TURN = 4096
MAX_TURNS = 8
MAX_OUTPUT_CHARS = 20000
DISK_GUARD_BYTES = 1100000000000
CONDITION = ""
RUN_DIR: Path | None = None
PREFLIGHT_PATH: Path | None = None
EVAL_TARGETS = {
    "TASK03_BASE_RUNTIME_MATCHED": (BASE_MODEL, TASK03_ROOT / "runs/eval_base_reference"),
    "TASK03_GRPO_UPDATE_5": (TASK03_ROOT / "runs/task03_grpo_seed17_fullft_20updates/exports/global_step_5/policy", TASK03_ROOT / "runs/eval_step_05"),
    "TASK03_GRPO_UPDATE_10": (TASK03_ROOT / "runs/task03_grpo_seed17_fullft_20updates/exports/global_step_10/policy", TASK03_ROOT / "runs/eval_step_10"),
    "TASK03_GRPO_UPDATE_20": (TASK03_ROOT / "runs/task03_grpo_seed17_fullft_20updates/exports/global_step_20/policy", TASK03_ROOT / "runs/eval_step_20"),
}


def configure_eval_target(condition: str) -> None:
    global CONDITION, MODEL, RUN_DIR, PREFLIGHT_PATH
    if condition not in EVAL_TARGETS:
        raise ValueError(f"unknown TASK03 evaluation condition: {condition}")
    CONDITION = condition
    MODEL, RUN_DIR = EVAL_TARGETS[condition]
    PREFLIGHT_PATH = TASK03_ROOT / "preflight" / f"{condition.lower()}_preflight.json"


def model_free_model_identity() -> dict[str, Any]:
    if MODEL.is_symlink() or not MODEL.is_dir():
        raise RuntimeError(f"evaluation model must be an ordinary directory: {MODEL}")
    config_path = MODEL / "config.json"
    if not config_path.is_file():
        raise RuntimeError(f"evaluation model config missing: {config_path}")
    config_sha = sha_file(config_path)
    if MODEL == BASE_MODEL:
        if config_sha != EXPECTED_MODEL_CONFIG_SHA256:
            raise RuntimeError("frozen Qwen3-8B config SHA256 mismatch")
        return {"path": str(MODEL), "config_sha256": config_sha, "weight_index_sha256": None, "weight_shards": []}

    allowed = {path.resolve() for path, _ in EVAL_TARGETS.values() if path != BASE_MODEL}
    if MODEL.resolve() not in allowed:
        raise RuntimeError(f"evaluation checkpoint path is outside the frozen TASK03 allowlist: {MODEL}")
    index_path = MODEL / "model.safetensors.index.json"
    if not index_path.is_file():
        raise RuntimeError(f"TASK03 HF export index missing: {index_path}")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    weight_map = index.get("weight_map")
    if not isinstance(weight_map, dict) or not weight_map:
        raise RuntimeError("TASK03 HF export has an empty/invalid safetensors weight_map")
    expected_keys = set(weight_map)
    observed_keys: set[str] = set()
    shard_rows = []
    for shard_name in sorted(set(weight_map.values())):
        shard_rel = Path(str(shard_name))
        if shard_rel.is_absolute() or ".." in shard_rel.parts:
            raise RuntimeError(f"unsafe TASK03 shard path in export index: {shard_name}")
        shard_path = MODEL / shard_rel
        if not shard_path.is_file() or shard_path.is_symlink():
            raise RuntimeError(f"TASK03 HF export shard missing or symlinked: {shard_path}")
        from safetensors import safe_open
        with safe_open(str(shard_path), framework="pt", device="cpu") as handle:
            shard_keys = set(handle.keys())
        if observed_keys & shard_keys:
            raise RuntimeError("duplicate tensor keys across TASK03 safetensors shards")
        observed_keys.update(shard_keys)
        shard_rows.append({"path": str(shard_path), "bytes": shard_path.stat().st_size, "sha256": sha_file(shard_path), "tensor_count": len(shard_keys)})
    if observed_keys != expected_keys:
        raise RuntimeError("TASK03 safetensors shard tensor keys do not exactly match the export index")
    from transformers import AutoConfig
    AutoConfig.from_pretrained(str(MODEL), local_files_only=True, trust_remote_code=False)
    return {"path": str(MODEL), "config_sha256": config_sha, "weight_index_sha256": sha_file(index_path), "weight_shards": shard_rows}


EXTRA_INFO_ALLOWLIST = (
    "task_id",
    "task_instruction",
    "sif_path",
    "sif_sha256",
    "tests_path",
    "apptainer_path",
    "source_commit",
    "source_path",
    "task_tree_sha256",
    "agent_timeout_sec",
    "verifier_timeout_sec",
    "instance_binds",
    "instance_environment",
)


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def tree_sha(path: Path) -> str:
    digest = hashlib.sha256()
    for file_path in sorted(item for item in path.rglob("*") if item.is_file()):
        relative = file_path.relative_to(path).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(file_path.stat().st_size.to_bytes(8, "big"))
        with file_path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def write_new_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(fd, "wb", closefd=False) as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def load_and_verify() -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, Any]]:
    if sha_file(MANIFEST) != EXPECTED_MANIFEST_SHA256:
        raise RuntimeError("frozen N20 evaluation manifest SHA256 mismatch")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("status") != "FROZEN_BEFORE_FIRST_N20_MODEL_CALL":
        raise RuntimeError("N20 evaluation manifest is not frozen before model calls")
    if manifest.get("repository") != "Back2p/RLSD-Terminal":
        raise RuntimeError("unexpected evaluation manifest repository")
    evaluation = manifest["evaluation"]
    if evaluation.get("scope") != "IN_POOL_SAME_TASK_IDENTITIES_AS_TRAINING":
        raise RuntimeError("unexpected N20 evaluation scope")
    if evaluation.get("task_count") != 20 or evaluation.get("trajectory_count") != 40:
        raise RuntimeError("frozen N20 evaluation grid is not 20 tasks x 2 slots")
    if evaluation.get("horizon_turns") != MAX_TURNS or evaluation.get("max_input_tokens") != MAX_INPUT_TOKENS:
        raise RuntimeError("frozen N20 H8/context budget mismatch")
    if evaluation.get("max_generate_tokens_per_turn") != MAX_GENERATE_TOKENS_PER_TURN:
        raise RuntimeError("frozen N20 per-turn generation budget mismatch")
    if evaluation.get("environment", {}).get("max_output_length") != MAX_OUTPUT_CHARS:
        raise RuntimeError("frozen N20 environment output cap mismatch")
    sampling = evaluation.get("generation_sampling", {})
    expected_sampling = {
        "temperature": 0,
        "top_p": 1,
        "top_k": -1,
        "min_p": 0,
        "stop": ["</command>", "</action>"],
        "include_stop_str_in_output": True,
    }
    if sampling != expected_sampling:
        raise RuntimeError("frozen N20 sampling settings differ from expected exact values")
    if manifest.get("model", {}).get("id") != "Qwen3-8B" or Path(manifest["model"]["path"]) != BASE_MODEL:
        raise RuntimeError("frozen evaluator model is not the exact Qwen3-8B path")
    if sha_file(BASE_MODEL / "config.json") != EXPECTED_MODEL_CONFIG_SHA256:
        raise RuntimeError("frozen Qwen3-8B config SHA256 mismatch")
    model_identity = model_free_model_identity()
    if sha_file(TRAIN_PARQUET) != EXPECTED_PARQUET_SHA256:
        raise RuntimeError("frozen N20 training Parquet SHA256 mismatch")

    import pyarrow.parquet as pq

    rows = pq.read_table(TRAIN_PARQUET).to_pylist()
    if len(rows) != 20:
        raise RuntimeError(f"expected 20 N20 training rows, found {len(rows)}")
    row_by_task: dict[str, dict[str, Any]] = {}
    for row in rows:
        info = row.get("extra_info") or {}
        task_id = str(info.get("task_id", ""))
        if not task_id or task_id in row_by_task:
            raise RuntimeError("N20 Parquet has missing or duplicate task_id")
        row_by_task[task_id] = row
    entries = manifest.get("entries", [])
    if len(entries) != 40:
        raise RuntimeError("frozen N20 evaluation manifest must have exactly 40 entries")
    pairs = [(entry["task_id"], int(entry["eval_slot"])) for entry in entries]
    if len(set(pairs)) != 40 or {slot for _, slot in pairs} != {0, 1}:
        raise RuntimeError("N20 evaluation task/slot identities are not a complete unique grid")
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE

    sif_checked: set[str] = set()
    source_checked: set[str] = set()
    for entry in entries:
        task_id = entry["task_id"]
        if task_id not in row_by_task:
            raise RuntimeError(f"eval task absent from frozen training Parquet: {task_id}")
        row = row_by_task[task_id]
        info = row.get("extra_info") or {}
        prompt = row.get("prompt")
        if row.get("env_class") != EXPECTED_ENV_CLASS or entry.get("env_class") != EXPECTED_ENV_CLASS:
            raise RuntimeError("N20 evaluation env_class differs from frozen TermiGen H8 env")
        if not isinstance(prompt, list) or len(prompt) != 2:
            raise RuntimeError(f"N20 task prompt is not exactly system + user: {task_id}")
        if prompt[0] != {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE}:
            raise RuntimeError(f"frozen H8 system prompt mismatch: {task_id}")
        if prompt[1].get("role") != "user" or prompt[1].get("content") != info.get("task_instruction"):
            raise RuntimeError(f"frozen task instruction mismatch: {task_id}")
        if canonical_sha(prompt) != entry.get("student_prompt_sha256"):
            raise RuntimeError(f"frozen student prompt SHA256 mismatch: {task_id}")
        if hashlib.sha256(str(info["task_instruction"]).encode("utf-8")).hexdigest() != entry.get("task_instruction_sha256"):
            raise RuntimeError(f"frozen task instruction SHA256 mismatch: {task_id}")
        if "oracle_guideline" in json.dumps(prompt, ensure_ascii=False):
            raise RuntimeError(f"teacher-only oracle material found in the frozen student prompt: {task_id}")
        if "oracle_guideline" in EXTRA_INFO_ALLOWLIST:
            raise RuntimeError("teacher-only oracle field was added to the student environment allowlist")
        for key in ("sif_path", "sif_sha256", "source_path", "task_tree_sha256", "source_commit", "tests_path", "apptainer_path"):
            if not info.get(key):
                raise RuntimeError(f"missing frozen runtime field {key}: {task_id}")
        if str(info["sif_path"]) != str(entry["sif_path"]) or str(info["sif_sha256"]) != str(entry["sif_sha256"]):
            raise RuntimeError(f"N20 Parquet and eval manifest SIF identity mismatch: {task_id}")
        sif_path = Path(entry["sif_path"])
        if task_id not in sif_checked:
            if not sif_path.is_file() or sif_path.stat().st_size != int(entry["sif_bytes"]):
                raise RuntimeError(f"frozen N20 SIF missing or size mismatch: {task_id}")
            if sha_file(sif_path) != entry["sif_sha256"]:
                raise RuntimeError(f"frozen N20 SIF SHA256 mismatch: {task_id}")
            sif_checked.add(task_id)
        source_path = Path(entry["source_path"])
        if task_id not in source_checked:
            if not source_path.is_dir() or tree_sha(source_path) != entry["source_tree_sha256"]:
                raise RuntimeError(f"frozen N20 source tree SHA256 mismatch: {task_id}")
            source_checked.add(task_id)
        if not Path(info["tests_path"]).is_dir() or not os.access(info["apptainer_path"], os.X_OK):
            raise RuntimeError(f"frozen verifier or Apptainer executable unavailable: {task_id}")
        if int(info["agent_timeout_sec"]) != 300 or int(info["verifier_timeout_sec"]) != int(entry["verifier_timeout_sec"]):
            raise RuntimeError(f"frozen N20 timeout identity mismatch: {task_id}")

    disk_free = shutil.disk_usage(ROOT).free
    if disk_free < DISK_GUARD_BYTES:
        raise RuntimeError(f"disk free space {disk_free} below frozen 1.1 TB guard")
    if RUN_DIR.exists():
        raise RuntimeError(f"TASK03 eval output already exists; refusing any rerun: {RUN_DIR}")
    # Build the exact current-thinking tokenizer and fixed sampling object on CPU;
    # this does not instantiate a model or issue an inference request.
    from transformers import AutoTokenizer
    from formal_v22_stage0a_action_format import ModeAwareTokenizer
    from vllm import SamplingParams

    raw_tokenizer = AutoTokenizer.from_pretrained(str(BASE_MODEL), local_files_only=True, use_fast=True)
    raw_tokenizer.padding_side = "left"
    tokenizer = ModeAwareTokenizer(raw_tokenizer, "current_thinking")
    lengths: dict[str, int] = {}
    for task_id, row in row_by_task.items():
        token_ids = tokenizer.apply_chat_template(
            row["prompt"], add_generation_prompt=False, tokenize=True
        )
        if not isinstance(token_ids, list) or not token_ids:
            raise RuntimeError(f"tokenizer returned an empty or invalid prompt: {task_id}")
        if len(token_ids) > MAX_INPUT_TOKENS:
            raise RuntimeError(f"frozen N20 prompt exceeds 36,608-token cap: {task_id} ({len(token_ids)})")
        lengths[task_id] = len(token_ids)
    sampling_params = SamplingParams(
        temperature=0.0,
        top_p=1.0,
        top_k=-1,
        min_p=0.0,
        max_tokens=MAX_GENERATE_TOKENS_PER_TURN,
        stop=["</command>", "</action>"],
        include_stop_str_in_output=True,
        seed=170010,
    )
    del sampling_params
    return manifest, entries, row_by_task, {
        "manifest_sha256": EXPECTED_MANIFEST_SHA256,
        "parquet_sha256": EXPECTED_PARQUET_SHA256,
        "model_config_sha256": EXPECTED_MODEL_CONFIG_SHA256,
        "evaluation_model_identity": model_identity,
        "condition": CONDITION,
        "qualified_tasks": len(row_by_task),
        "eval_trajectories": len(entries),
        "sif_hashes_verified": len(sif_checked),
        "source_tree_hashes_verified": len(source_checked),
        "tokenized_prompt_lengths": lengths,
        "free_bytes": disk_free,
        "student_side_allowlist": list(EXTRA_INFO_ALLOWLIST),
        "teacher_only_guideline_in_student_inputs": False,
        "model_calls": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "status": "TASK03_EVAL_MODEL_FREE_PREFLIGHT_PASS",
    }


def run_model_free_adapter_probe(rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    import uuid

    import skyrl_gym
    from skyrl_gym.envs import register
    from skyrl_gym.envs.registration import registry
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE

    env_id = EXPECTED_ENV_CLASS
    entry_point = "n20_termigen_adapter:N20TermiGenSkyRLEnv"
    existing = registry.get(env_id)
    if existing is None:
        register(id=env_id, entry_point=entry_point)
    elif getattr(existing, "entry_point", None) != entry_point:
        raise RuntimeError(f"N20 adapter model-free probe registry collision: {env_id}")
    task_id = next(iter(rows))
    row = rows[task_id]
    raw_info = row.get("extra_info") or {}
    extra_info = {key: raw_info[key] for key in EXTRA_INFO_ALLOWLIST}
    probe_id = uuid.uuid4().hex
    runtime_root = ROOT / "preflight" / "n20_adapter_module_probe" / probe_id
    extra_info["runtime_root"] = str(runtime_root)
    extra_info["journal_path"] = str(runtime_root / "terminal_env_journal.jsonl")
    extra_info["rollout_slot"] = 0
    extra_info["effective_seed"] = 170010
    if "oracle_guideline" in extra_info:
        raise RuntimeError("teacher-only guideline entered model-free adapter probe")
    environment = skyrl_gym.make(
        env_id,
        env_config={},
        extras={"extra_info": extra_info, "max_turns": MAX_TURNS},
    )
    prompt = [dict(message) for message in row["prompt"]]
    if prompt[0] != {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE}:
        raise RuntimeError("adapter probe system prompt differs from frozen N20 prompt")
    history, _ = environment.init(prompt)
    if history != prompt:
        raise RuntimeError("adapter probe changed frozen N20 prompt")
    try:
        result = environment.step("<command>pwd</command>")
        returncode = (result.get("metadata") or {}).get("returncode")
        if returncode != 0 or result.get("done"):
            raise RuntimeError(f"model-free adapter command probe failed: {result}")
        reward, _ = environment.finalize()
        if float(reward) != 0.0:
            raise RuntimeError(f"pristine task unexpectedly passed verifier in adapter probe: {reward}")
        return {
            "status": "N20_TERMIGEN_ADAPTER_MODULE_MODEL_FREE_PASS",
            "task_id": task_id,
            "probe_id": probe_id,
            "command": "pwd",
            "command_returncode": returncode,
            "pristine_verifier_reward": float(reward),
            "model_calls": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
        }
    finally:
        environment.close()


def _append_fsync(path: Path, value: dict[str, Any], *, create: bool = False) -> None:
    flags = os.O_WRONLY | os.O_APPEND
    if create:
        flags |= os.O_CREAT | os.O_EXCL
    fd = os.open(path, flags, 0o644)
    try:
        payload = (json.dumps(value, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
        os.write(fd, payload)
        os.fsync(fd)
    finally:
        os.close(fd)


def run_base(manifest: dict[str, Any], entries: list[dict[str, Any]], rows: dict[str, dict[str, Any]], preflight: dict[str, Any]) -> None:
    if not PREFLIGHT_PATH.is_file():
        raise RuntimeError("BASE model-free preflight record is missing")
    recorded_preflight = json.loads(PREFLIGHT_PATH.read_text(encoding="utf-8"))
    stable_recorded = {key: value for key, value in recorded_preflight.items() if key != "free_bytes"}
    stable_current = {key: value for key, value in preflight.items() if key != "free_bytes"}
    if stable_recorded != stable_current:
        raise RuntimeError("TASK03 preflight record does not match current frozen identities")
    if RUN_DIR.exists():
        raise RuntimeError("BASE eval run directory already exists; no resume or rerun is allowed")
    os.environ["VLLM_USE_V1"] = "1"
    os.environ["VLLM_ENABLE_V1_MULTIPROCESSING"] = "0"
    os.environ["VLLM_ALLOW_INSECURE_SERIALIZATION"] = "1"
    os.environ["VLLM_USE_RAY_SPMD_WORKER"] = "1"
    os.environ["VLLM_USE_RAY_COMPILED_DAG"] = "0"
    os.environ["VLLM_RAY_PER_WORKER_GPUS"] = "1"
    os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"

    from transformers import AutoTokenizer
    from formal_v22_stage0a_action_format import ModeAwareTokenizer
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE
    from vllm import LLM, SamplingParams
    from skyrl_gym.envs import register
    from skyrl_gym.envs.registration import registry

    env_id = EXPECTED_ENV_CLASS
    entry_point = "n20_termigen_adapter:N20TermiGenSkyRLEnv"
    existing = registry.get(env_id)
    if existing is None:
        register(id=env_id, entry_point=entry_point)
    elif getattr(existing, "entry_point", None) != entry_point:
        raise RuntimeError(f"N20 environment registry collision: {env_id}")

    RUN_DIR.mkdir(parents=True, exist_ok=False)
    for p in (RUN_DIR / "runtime", RUN_DIR / "evidence"):
        p.mkdir(parents=True, exist_ok=False)
    run_started_path = RUN_DIR / "RUN_STARTED.json"
    write_new_json(
        run_started_path,
        {
            "condition": CONDITION,
            "started_unix": time.time(),
            "evaluation_manifest_sha256": EXPECTED_MANIFEST_SHA256,
            "training_parquet_sha256": EXPECTED_PARQUET_SHA256,
            "model_path": str(MODEL),
            "model_config_sha256": EXPECTED_MODEL_CONFIG_SHA256,
            "trajectory_target": 40,
            "max_turns": MAX_TURNS,
            "model_calls": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
        },
    )
    events_path = RUN_DIR / "events.jsonl"
    results_path = RUN_DIR / "trajectories.jsonl"
    output_path = RUN_DIR / "assistant_outputs.jsonl"
    for p in (events_path, results_path, output_path):
        _append_fsync(p, {"event": "file_created"}, create=True)

    raw_tokenizer = AutoTokenizer.from_pretrained(str(BASE_MODEL), local_files_only=True, use_fast=True)
    raw_tokenizer.padding_side = "left"
    tokenizer = ModeAwareTokenizer(raw_tokenizer, "current_thinking")
    llm = None
    model_calls = 0
    completed = 0
    try:
        llm = LLM(
            model=str(MODEL),
            tensor_parallel_size=4,
            dtype="bfloat16",
            max_model_len=MAX_INPUT_TOKENS,
            gpu_memory_utilization=0.4,
            max_num_seqs=4,
            max_num_batched_tokens=4096,
            enable_chunked_prefill=True,
            enable_prefix_caching=False,
            enforce_eager=True,
            trust_remote_code=False,
        )
        _append_fsync(events_path, {"event": "model_engine_initialized", "model_calls": model_calls})
        total_timeout_count = 0
        total_parser_failures = 0
        total_turns = 0
        reward_sum = 0.0
        for entry in entries:
            task_id = entry["task_id"]
            slot = int(entry["eval_slot"])
            eval_seed = int(entry["eval_seed"])
            row = rows[task_id]
            raw_info = row.get("extra_info") or {}
            extra_info = {key: raw_info[key] for key in EXTRA_INFO_ALLOWLIST}
            if "oracle_guideline" in extra_info or "oracle_guideline" in json.dumps(row["prompt"], ensure_ascii=False):
                raise RuntimeError("teacher-only sidecar reached BASE evaluator")
            traj_id = f"n20_{entry['n20_task_order']:02d}_{task_id}_slot{slot}"
            runtime_root = RUN_DIR / "runtime" / traj_id
            if runtime_root.exists():
                raise FileExistsError(f"refusing to reuse N20 BASE runtime root: {runtime_root}")
            extra_info["runtime_root"] = str(runtime_root)
            extra_info["journal_path"] = str(runtime_root / "terminal_env_journal.jsonl")
            extra_info["rollout_slot"] = slot
            extra_info["effective_seed"] = eval_seed
            extras = {"extra_info": extra_info, "max_turns": MAX_TURNS}
            if row["prompt"][0] != {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE}:
                raise RuntimeError(f"BASE prompt changed after preflight: {task_id}")
            env = __import__(entry_point.split(":")[0], fromlist=[entry_point.split(":")[1]])
            env_cls = getattr(env, entry_point.split(":")[1])
            environment = env_cls(env_config={}, extras=extras)
            history, _ = environment.init([dict(msg) for msg in row["prompt"]])
            if history != row["prompt"]:
                raise RuntimeError(f"environment altered frozen student prompt: {task_id}")
            turn_rows: list[dict[str, Any]] = []
            last_step: dict[str, Any] | None = None
            termination = "max_turns_without_done"
            try:
                for turn_index in range(MAX_TURNS):
                    prompt_ids = tokenizer.apply_chat_template(
                        history, add_generation_prompt=False, tokenize=True
                    )
                    if len(prompt_ids) > MAX_INPUT_TOKENS:
                        if not environment._done:
                            reward, _ = environment.finalize()
                            last_step = {"reward": reward, "done": True, "metadata": {"context_limit_finalize": True}}
                        termination = "conversation_context_limit"
                        break
                    request_seed = eval_seed
                    params = SamplingParams(
                        temperature=0.0,
                        top_p=1.0,
                        top_k=-1,
                        min_p=0.0,
                        max_tokens=MAX_GENERATE_TOKENS_PER_TURN,
                        stop=["</command>", "</action>"],
                        include_stop_str_in_output=True,
                        seed=request_seed,
                    )
                    model_calls += 1
                    _append_fsync(
                        events_path,
                        {
                            "event": "target_model_generation_request_attempt",
                            "condition": CONDITION,
                            "task_id": task_id,
                            "eval_slot": slot,
                            "eval_seed": eval_seed,
                            "turn_index": turn_index,
                            "prompt_tokens": len(prompt_ids),
                            "model_calls": model_calls,
                        },
                    )
                    request_started = time.time()
                    outputs = llm.generate(
                        [{"prompt_token_ids": prompt_ids}], params, use_tqdm=False
                    )
                    if len(outputs) != 1 or len(outputs[0].outputs) != 1:
                        raise RuntimeError("vLLM returned a non-singleton BASE generation result")
                    completion = outputs[0].outputs[0]
                    generated_text = completion.text
                    if not isinstance(generated_text, str):
                        raise RuntimeError("vLLM BASE generation returned non-text response")
                    _append_fsync(
                        output_path,
                        {
                            "task_id": task_id,
                            "eval_slot": slot,
                            "eval_seed": eval_seed,
                            "turn_index": turn_index,
                            "raw_assistant_text": generated_text,
                            "raw_assistant_sha256": hashlib.sha256(generated_text.encode("utf-8")).hexdigest(),
                            "generated_token_count": len(completion.token_ids),
                            "finish_reason": completion.finish_reason,
                        },
                    )
                    step = environment.step(generated_text)
                    last_step = step
                    metadata = dict(step.get("metadata") or {})
                    action = step.get("postprocessed_action")
                    assistant_content = action if action is not None else generated_text
                    history = history + [{"role": "assistant", "content": assistant_content}] + [
                        dict(message) for message in step.get("observations", [])
                    ]
                    turn_record = {
                        "turn_index": turn_index,
                        "generated_token_count": len(completion.token_ids),
                        "finish_reason": completion.finish_reason,
                        "elapsed_generation_sec": time.time() - request_started,
                        "invalid_action": bool(metadata.get("invalid_action", False)),
                        "command_timeout": bool(metadata.get("command_timeout", False))
                        or bool(environment.turn_records and environment.turn_records[-1].get("timed_out", False)),
                        "environment_done": bool(step.get("done", False)),
                        "returncode": metadata.get("returncode"),
                    }
                    turn_rows.append(turn_record)
                    if turn_record["invalid_action"]:
                        total_parser_failures += 1
                    if turn_record["command_timeout"]:
                        total_timeout_count += 1
                    if bool(step.get("done", False)):
                        termination = "environment_done"
                        break
                    next_ids = tokenizer.apply_chat_template(history, add_generation_prompt=False, tokenize=True)
                    if len(next_ids) > MAX_INPUT_TOKENS:
                        reward, _ = environment.finalize()
                        last_step = {"reward": reward, "done": True, "metadata": {"context_limit_finalize": True}}
                        termination = "conversation_context_limit"
                        break
                if last_step is None:
                    raise RuntimeError("BASE trajectory produced no verifier result")
                if not bool(last_step.get("done", False)):
                    reward, _ = environment.finalize()
                    last_step = {"reward": reward, "done": True, "metadata": {"max_turns_finalize": True}}
                reward = float(last_step["reward"])
                if reward not in (0.0, 1.0):
                    raise RuntimeError(f"BASE verifier reward is not binary: {reward}")
                result = {
                    "condition": CONDITION,
                    "n20_task_order": int(entry["n20_task_order"]),
                    "task_id": task_id,
                    "primary_family": entry["primary_family"],
                    "eval_slot": slot,
                    "eval_seed": eval_seed,
                    "reward": int(reward),
                    "turn_count": len(turn_rows),
                    "termination_cause": termination,
                    "timeout_count": sum(1 for item in turn_rows if item["command_timeout"]),
                    "parser_failure_count": sum(1 for item in turn_rows if item["invalid_action"]),
                    "runtime_failure_count": 0,
                    "turns": turn_rows,
                    "source_tree_sha256": entry["source_tree_sha256"],
                    "sif_sha256": entry["sif_sha256"],
                    "student_prompt_sha256": entry["student_prompt_sha256"],
                    "target_model_generation_requests": len(turn_rows),
                }
                _append_fsync(results_path, result)
                completed += 1
                total_turns += len(turn_rows)
                reward_sum += reward
                _append_fsync(
                    events_path,
                    {"event": "trajectory_canonical_result", "task_id": task_id, "eval_slot": slot, "reward": int(reward), "completed": completed, "target": 40},
                )
                print(json.dumps({"progress": f"{completed}/40", "task_id": task_id, "slot": slot, "reward": int(reward), "model_calls": model_calls}), flush=True)
            except Exception as exc:
                try:
                    environment.close()
                except Exception:
                    pass
                _append_fsync(
                    events_path,
                    {
                        "event": "trajectory_runtime_failure_stop_no_retry",
                        "task_id": task_id,
                        "eval_slot": slot,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                        "completed_trajectories": completed,
                        "model_calls": model_calls,
                        "traceback": traceback.format_exc(),
                    },
                )
                raise
        summary = {
            "status": f"{CONDITION}_EVAL_COMPLETE",
            "condition": CONDITION,
            "evaluation_manifest_sha256": EXPECTED_MANIFEST_SHA256,
            "training_parquet_sha256": EXPECTED_PARQUET_SHA256,
            "model_config_sha256": EXPECTED_MODEL_CONFIG_SHA256,
            "completed_trajectories": completed,
            "target_trajectories": 40,
            "success_count": int(reward_sum),
            "success_rate": reward_sum / 40,
            "mean_turns": total_turns / 40,
            "timeout_count": total_timeout_count,
            "parser_failure_count": total_parser_failures,
            "runtime_failure_count": 0,
            "model_calls": model_calls,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "blind_evaluation_trajectories": 0,
            "formal_evaluation_trajectories": 0,
            "terminal_bench_trajectories": 0,
            "scope": "IN_POOL_PRELIMINARY_TASK03_ENDPOINT",
        }
        write_new_json(RUN_DIR / "summary.json", summary)
        _append_fsync(events_path, {"event": "run_complete", **summary})
        print(json.dumps(summary, sort_keys=True), flush=True)
    finally:
        if llm is not None:
            del llm
        import gc

        gc.collect()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight-only", action="store_true")
    parser.add_argument("--run-eval", action="store_true")
    parser.add_argument("--condition", required=True, choices=sorted(EVAL_TARGETS))
    args = parser.parse_args()
    if args.preflight_only == args.run_eval:
        parser.error("choose exactly one of --preflight-only or --run-eval")
    configure_eval_target(args.condition)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    if args.preflight_only and PREFLIGHT_PATH.exists():
        raise RuntimeError(f"TASK03 eval preflight record already exists; refusing overwrite: {PREFLIGHT_PATH}")
    manifest, entries, rows, report = load_and_verify()
    report["evaluator_script_sha256"] = sha_file(Path(__file__).resolve())
    report["adapter_module_sha256"] = sha_file(Path(__file__).resolve().parent / "n20_termigen_adapter.py")
    if args.preflight_only:
        report["adapter_probe"] = run_model_free_adapter_probe(rows)
        write_new_json(PREFLIGHT_PATH, report)
        print(json.dumps(report, sort_keys=True, indent=2), flush=True)
        return
    saved_preflight = json.loads(PREFLIGHT_PATH.read_text(encoding="utf-8")) if PREFLIGHT_PATH.is_file() else None
    if not isinstance(saved_preflight, dict) or saved_preflight.get("status") != "TASK03_EVAL_MODEL_FREE_PREFLIGHT_PASS":
        raise RuntimeError("N20 BASE eval did not have a durable PASS preflight")
    report["adapter_probe"] = saved_preflight.get("adapter_probe")
    run_base(manifest, entries, rows, report)


if __name__ == "__main__":
    main()
