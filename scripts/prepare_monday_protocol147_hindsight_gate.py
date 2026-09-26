#!/usr/bin/env python3
"""Freeze a fresh, isolated Protocol 147 HINDSIGHT DEV4 gate attempt.

This is model-free. It verifies the already-frozen HINDSIGHT/DEV4 inputs,
preserves references to prior attempts, and writes a fresh config + immutable
prelaunch manifest using exclusive-create and fsync. It never starts a model.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import shutil
import socket
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


EXEC_ROOT = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d"
)
CONFIG_DIR = EXEC_ROOT / "configs/dev4_common_worker_identity_74c5b8e"
OVERLAY_ROOT = EXEC_ROOT / "runtime_overlay_protocol147_a09ec52_retry1"
ARTIFACT_ROOT = EXEC_ROOT / "protocol147_hindsight_critic_budget_20260927"
RUNTIME_ROOT = Path("/mnt/data/ywj/rlsd_terminal_runtime08")
SKYRL_ROOT = RUNTIME_ROOT / "tmp/skyrl-upstream/skyrl-train"
REPO_ROOT = EXEC_ROOT / "repo"
MODEL_PATH = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
MODEL_CONFIG = MODEL_PATH / "config.json"
DATA_PATH = EXEC_ROOT / "prepared/dev4_seed17.parquet"
SOURCE_PROVENANCE = EXEC_ROOT / "prepared/dev4_seed17_common_worker_source_only.provenance.jsonl"
CONFIG_MANIFEST = CONFIG_DIR / "config_manifest.json"
PURE_PASS = EXEC_ROOT / "actor_mask_evidence_4529511/pure_rlsd_actor_mask_retry1.json"
OLD_HINDSIGHT_ATTEMPTS = (
    {
        "attempt_id": "hindsight_actor_mask_gate1_dev4_20260926",
        "manifest": CONFIG_DIR / "hindsight_actor_mask_gate1.attempt_manifest.json",
        "accounting": EXEC_ROOT
        / "runs/dev4_common_worker_gate_74c5b8e/gate/hindsight_actor_mask_gate1/metrics/accounting.jsonl",
        "classification": "preserved_pre_model_ray_socket_startup_failure",
    },
    {
        "attempt_id": "hindsight_actor_mask_startupfix1_dev4_20260926",
        "manifest": CONFIG_DIR / "hindsight_actor_mask_startupfix1.attempt_manifest.json",
        "accounting": EXEC_ROOT
        / "runs/dev4_common_worker_gate_74c5b8e/gate/hindsight_actor_mask_startupfix1/metrics/accounting.jsonl",
        "classification": "preserved_engineering_attempt_not_method_gate_pass",
    },
    {
        "attempt_id": "hindsight_protocol147_critic1024_dev4_seed17_20260927",
        "manifest": EXEC_ROOT
        / "configs/protocol147_hindsight_critic1024/attempt_manifest.json",
        "accounting": EXEC_ROOT
        / "runs/dev4_protocol147_hindsight/gate/hindsight_critic1024/metrics/accounting.jsonl",
        "classification": "preserved_pre_model_launcher_config_manifest_path_validation_failure",
    },
)
EXPECTED_MAIN = "d7cf4cffe3a3d68916b6de00f025e03eb4bce7fd"
EXPECTED_BASE_REPO = "e8bac9460466da7747625ce764677ca15a062398"
EXPECTED_SKYRL = "fc591709e31e215c0147db748cb03208bb1c9e8b"
EXPECTED_CONFIG_MANIFEST_SHA256 = "51753bc72b4f1a1be039bf6337f847ca297a66ee2b8c4f6880133b8bbfd61275"
EXPECTED_CONFIG_SHA256 = "3d1d1e38791da713202c7e8cc94d3c56eafad755885ecd3fc871a9f36701f9b7"
EXPECTED_DATA_SHA256 = "490cca4034453cbb8a6e024ef9e6c1ad7d7c7d40b64beaeaf739a34de0e4c5a6"
EXPECTED_PROVENANCE_SHA256 = "97943a4965400132b0ab5511de3f67e530c9da3a0867d5325bcfa7ab67919464"
EXPECTED_PURE_PASS_SHA256 = "4e91a3f99ee5218ecc61c8264b31e349042729034212e9edb40a09b5af6df004"
EXPECTED_QWEN_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
DISK_GUARD_BYTES = 1_100_000_000_000
ATTEMPT_ID = "hindsight_protocol147_critic1024_retry1_dev4_seed17_20260927"
VARIANT = "protocol147_critic1024_retry1"
RUN_ROOT = EXEC_ROOT / "runs/dev4_protocol147_hindsight/gate/hindsight_critic1024_retry1"
LOG_PATH = EXEC_ROOT / "logs/dev4_gate/hindsight_protocol147_critic1024_retry1.log"
SCRATCH_ROOT = Path("/mnt/data/ywj/m147_hindsight_critic1024_retry1")
RAY_TMP_ROOT = Path("/tmp/m147h_retry1")
ATTEMPT_CONFIG = EXEC_ROOT / "configs/protocol147_hindsight_critic1024_retry1/hindsight.json"
ATTEMPT_MANIFEST = EXEC_ROOT / "configs/protocol147_hindsight_critic1024_retry1/attempt_manifest.json"
PREPARATION_REPORT = EXEC_ROOT / "configs/protocol147_hindsight_critic1024_retry1/preparation_preflight.json"
PREFLIGHT_REPORT = ARTIFACT_ROOT / "HINDSIGHT_CRITIC_OUTPUT_BUDGET_PREFLIGHT.json"
LAUNCH_SCRIPT = OVERLAY_ROOT / "scripts/launch_monday_protocol147_hindsight_gate.sh"
PREFLIGHT_SCRIPT = OVERLAY_ROOT / "scripts/preflight_monday_hindsight_critic_budget.py"
SUMMARY_SCRIPT = OVERLAY_ROOT / "scripts/summarize_monday_hindsight_critic_evidence.py"
WORKER_SCRIPT = OVERLAY_ROOT / "scripts/turn_credit_pilot_train.py"


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def write_exclusive_fsynced(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    try:
        offset = 0
        while offset < len(payload):
            offset += os.write(fd, payload[offset:])
        os.fsync(fd)
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def replace_prefix(value: Any, old: str, new: str, count: list[int]) -> Any:
    if isinstance(value, str):
        if value.startswith(old):
            count[0] += 1
            return new + value[len(old) :]
        return value
    if isinstance(value, list):
        return [replace_prefix(item, old, new, count) for item in value]
    if isinstance(value, dict):
        return {key: replace_prefix(item, old, new, count) for key, item in value.items()}
    return value


def gpu_memory_used_mib() -> int:
    output = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        text=True,
    )
    return sum(int(line.strip()) for line in output.splitlines() if line.strip())


def active_pilot_trainers() -> list[str]:
    output = subprocess.check_output(["ps", "-eo", "args="], text=True)
    own = Path(__file__).name
    return [
        line.strip()
        for line in output.splitlines()
        if "turn_credit_pilot_train.py" in line and own not in line
    ]


def attempt_summary(previous: dict[str, str]) -> dict[str, Any]:
    manifest_path = Path(previous["manifest"])
    accounting_path = Path(previous["accounting"])
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    accounting_events = []
    if accounting_path.exists():
        for line in accounting_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                accounting_events.append(json.loads(line))
    outputs = [
        event
        for event in accounting_events
        if event.get("event") == "hindsight_critic_output_before_parse"
    ]
    parse_events = [
        event
        for event in accounting_events
        if event.get("event") == "hindsight_critic_parse_completed"
    ]
    return {
        "attempt_id": previous["attempt_id"],
        "classification": previous["classification"],
        "manifest_path": str(manifest_path),
        "manifest_sha256": sha256_bytes(manifest_bytes),
        "manifest_status": manifest.get("status"),
        "accounting_path": str(accounting_path),
        "accounting_sha256": sha256_file(accounting_path) if accounting_path.exists() else None,
        "critic_output_records": len(outputs),
        "critic_parse_records": len(parse_events),
        "critic_valid_records": sum(bool(event.get("parse_valid")) for event in parse_events),
        "critic_invalid_records": sum(not bool(event.get("parse_valid")) for event in parse_events),
        "accounting_exists": accounting_path.exists(),
        "weights_resumed": False,
        "rollouts_reused": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--authoritative-main-commit", required=True)
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    if args.authoritative_main_commit != EXPECTED_MAIN:
        raise ValueError("authoritative CURRENT_TASK commit differs from the fetched Protocol 147 main")

    for path in (ATTEMPT_CONFIG, ATTEMPT_MANIFEST, PREPARATION_REPORT, RUN_ROOT, LOG_PATH, SCRATCH_ROOT, RAY_TMP_ROOT):
        if path.exists():
            raise FileExistsError(f"fresh Protocol 147 output path already exists: {path}")
    if not PREFLIGHT_REPORT.is_file():
        raise FileNotFoundError(f"required model-free budget marker missing: {PREFLIGHT_REPORT}")
    preflight_bytes = PREFLIGHT_REPORT.read_bytes()
    preflight = json.loads(preflight_bytes.decode("utf-8"))
    if preflight.get("marker") != "HINDSIGHT_CRITIC_OUTPUT_BUDGET_PREFLIGHT_PASS":
        raise ValueError("required critic budget preflight marker does not PASS")

    config_manifest_bytes = CONFIG_MANIFEST.read_bytes()
    if sha256_bytes(config_manifest_bytes) != EXPECTED_CONFIG_MANIFEST_SHA256:
        raise ValueError("frozen DEV4 config-manifest hash changed")
    config_manifest = json.loads(config_manifest_bytes.decode("utf-8"))
    source_config_path = CONFIG_DIR / "hindsight.json"
    source_config_bytes = source_config_path.read_bytes()
    if sha256_bytes(source_config_bytes) != EXPECTED_CONFIG_SHA256:
        raise ValueError("frozen HINDSIGHT source config hash changed")
    if config_manifest["methods"]["hindsight"]["sha256"] != EXPECTED_CONFIG_SHA256:
        raise ValueError("source config no longer matches the frozen method manifest")
    if sha256_file(DATA_PATH) != EXPECTED_DATA_SHA256:
        raise ValueError("DEV4 dataset hash changed")
    if sha256_file(SOURCE_PROVENANCE) != EXPECTED_PROVENANCE_SHA256:
        raise ValueError("source-only DEV4 provenance hash changed")
    if sha256_file(MODEL_CONFIG) != EXPECTED_QWEN_CONFIG_SHA256:
        raise ValueError("Qwen3-8B model config hash changed")
    model_config = json.loads(MODEL_CONFIG.read_text(encoding="utf-8"))
    if model_config.get("model_type") != "qwen3" or int(model_config.get("max_position_embeddings", 0)) < 9216:
        raise ValueError("exact Qwen3-8B critic context qualification failed")
    if not MODEL_PATH.is_dir():
        raise FileNotFoundError(MODEL_PATH)

    repo_head = subprocess.check_output(
        ["env", "-u", "LD_LIBRARY_PATH", "git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
        text=True,
    ).strip()
    repo_status = subprocess.check_output(
        ["env", "-u", "LD_LIBRARY_PATH", "git", "-C", str(REPO_ROOT), "status", "--porcelain"],
        text=True,
    )
    skyrl_head = subprocess.check_output(
        ["env", "-u", "LD_LIBRARY_PATH", "git", "-C", str(SKYRL_ROOT), "rev-parse", "HEAD"],
        text=True,
    ).strip()
    if repo_head != EXPECTED_BASE_REPO or repo_status:
        raise ValueError("server base repo is not the recorded clean frozen checkout")
    if skyrl_head != EXPECTED_SKYRL:
        raise ValueError("pinned SkyRL source identity changed")

    pure_pass_bytes = PURE_PASS.read_bytes()
    if sha256_bytes(pure_pass_bytes) != EXPECTED_PURE_PASS_SHA256:
        raise ValueError("previous PURE_RLSD gate PASS evidence hash changed")
    pure_pass = json.loads(pure_pass_bytes.decode("utf-8"))
    if pure_pass.get("event") != "PURE_RLSD_METHOD_GATE_PASS":
        raise ValueError("PURE_RLSD method gate is not recorded PASS")
    previous_attempts = [attempt_summary(item) for item in OLD_HINDSIGHT_ATTEMPTS]

    source_config = json.loads(source_config_bytes.decode("utf-8"))
    validate_values = {
        "model_path": source_config["trainer"]["policy"]["model"]["path"],
        "train_data": source_config["data"]["train_data"],
        "seed": source_config["trainer"]["seed"],
        "resume_mode": source_config["trainer"]["resume_mode"],
        "sequence_parallel_size": source_config["trainer"]["policy"]["sequence_parallel_size"],
        "vllm_tensor_parallel_size": source_config["generator"]["inference_engine_tensor_parallel_size"],
        "max_turns": source_config["generator"]["max_turns"],
        "samples_per_prompt": source_config["generator"]["n_samples_per_prompt"],
        "condition": source_config["trainer"]["turn_credit"]["condition"],
        "terminal_rlsd_enabled": source_config["trainer"]["terminal_rlsd"]["enabled"],
    }
    expected_values = {
        "model_path": str(MODEL_PATH),
        "train_data": [str(DATA_PATH)],
        "seed": 17,
        "resume_mode": "none",
        "sequence_parallel_size": 2,
        "vllm_tensor_parallel_size": 4,
        "max_turns": 8,
        "samples_per_prompt": 4,
        "condition": "hindsight",
        "terminal_rlsd_enabled": False,
    }
    if validate_values != expected_values:
        raise ValueError(f"frozen HINDSIGHT method profile changed: {validate_values}")

    source_run_root = Path(source_config["trainer"]["ckpt_path"]).parent
    run_root = RUN_ROOT
    config = copy.deepcopy(source_config)
    replacements = [0]
    config = replace_prefix(config, str(source_run_root), str(run_root), replacements)
    config["trainer"]["run_name"] = "formal_v23_monday_gate_hindsight_protocol147_critic1024_retry1_dev4_seed17"
    restored = copy.deepcopy(config)
    restored = replace_prefix(restored, str(run_root), str(source_run_root), [0])
    restored["trainer"]["run_name"] = source_config["trainer"]["run_name"]
    if restored != source_config:
        raise ValueError("attempt config changes frozen HINDSIGHT settings outside isolated output paths")
    if replacements[0] < 5:
        raise ValueError("expected output-path fields were not isolated into the new attempt")
    config_bytes = (json.dumps(config, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    config_sha = sha256_bytes(config_bytes)

    ray_socket_probe = RAY_TMP_ROOT / "ray/session_2026-12-31_23-59-59_9999999_99999999/sockets/plasma_store"
    ray_socket_bytes = len(os.fsencode(ray_socket_probe))
    tmpdir_bytes = len(os.fsencode(RAY_TMP_ROOT / "tmp"))
    if ray_socket_bytes >= 108 or tmpdir_bytes >= 108:
        raise ValueError(f"Protocol 147 Ray temporary path exceeds AF_UNIX limit: {ray_socket_bytes}")

    available_bytes = shutil.disk_usage("/mnt/data/ywj").free
    gpu_used_mib = gpu_memory_used_mib()
    active = active_pilot_trainers()
    if available_bytes <= DISK_GUARD_BYTES:
        raise RuntimeError("storage guard is not above 1.1 TB")
    if gpu_used_mib > 1024:
        raise RuntimeError("unexpected GPU allocation before fresh HINDSIGHT gate")
    if active:
        raise RuntimeError(f"another Monday pilot trainer is active: {active}")

    attempt = {
        "schema_version": "formal_v23_monday_protocol147_hindsight_gate_attempt_v1",
        "status": "PRELAUNCH_VALIDATED_NOT_STARTED",
        "attempt_id": ATTEMPT_ID,
        "attempt_variant": VARIANT,
        "method": "hindsight",
        "authorization": {
            "authoritative_main_commit": EXPECTED_MAIN,
            "current_task_main_commit": EXPECTED_MAIN,
            "protocol": "docs/147_DEADLINE_AUTONOMOUS_EXECUTION_AND_CONTEXT_HEADROOM.md",
            "protocol_commit": "4cc1b8e8b1655212f8576f2699406be75885be35",
        },
        "server": {
            "hostname": socket.gethostname(),
            "base_repo_head": repo_head,
            "pinned_skyrl_head": skyrl_head,
            "runtime_repo_is_old_clean_base": True,
            "runtime_overlay_is_exact_hashed_protocol147_worker": True,
        },
        "attempt_config": {"path": str(ATTEMPT_CONFIG), "sha256": config_sha},
        "attempt_paths": {
            "run_root": str(RUN_ROOT),
            "log_path": str(LOG_PATH),
            "scratch_root": str(SCRATCH_ROOT),
            "ray_tmp_root": str(RAY_TMP_ROOT),
            "launcher_path": str(LAUNCH_SCRIPT),
            "launcher_sha256": sha256_file(LAUNCH_SCRIPT),
            "preflight_script_path": str(PREFLIGHT_SCRIPT),
            "preflight_script_sha256": sha256_file(PREFLIGHT_SCRIPT),
            "preflight_report_path": str(PREFLIGHT_REPORT),
            "preflight_report_sha256": sha256_bytes(preflight_bytes),
            "summarizer_path": str(SUMMARY_SCRIPT),
            "summarizer_sha256": sha256_file(SUMMARY_SCRIPT),
            "prepare_script_path": str(Path(__file__).resolve()),
            "prepare_script_sha256": sha256_file(Path(__file__).resolve()),
        },
        "runtime_overlay": {
            "path": str(OVERLAY_ROOT),
            "worker_path": str(WORKER_SCRIPT),
            "worker_sha256": sha256_file(WORKER_SCRIPT),
            "preflight_script_sha256": sha256_file(PREFLIGHT_SCRIPT),
            "evidence_summarizer_sha256": sha256_file(SUMMARY_SCRIPT),
        },
        "frozen_profile": {
            "model_path": str(MODEL_PATH),
            "model_config_sha256": sha256_file(MODEL_CONFIG),
            "supported_context_tokens": int(model_config["max_position_embeddings"]),
            "dev4_dataset_path": str(DATA_PATH),
            "dev4_dataset_sha256": EXPECTED_DATA_SHA256,
            "source_only_provenance_sha256": EXPECTED_PROVENANCE_SHA256,
            "seed": 17,
            "policy_sequence_parallel_size": 2,
            "vllm_tensor_parallel_size": 4,
            "horizon": 8,
            "rollouts_per_task": 4,
            "fresh_gate_rollouts": 16,
            "optimizer_updates_target": 1,
            "resume_mode": "none",
            "critic_max_input_tokens": 8192,
            "critic_max_generate_tokens": 1024,
            "critic_request_max_tokens_all_turn_counts": 1024,
            "critic_temperature": 0.0,
            "critic_top_p": 1.0,
            "critic_top_k": -1,
            "critic_min_p": 0.0,
            "prompt_parser_schema_transform_changed": False,
        },
        "preflight": {
            "marker": preflight.get("marker"),
            "report_sha256": sha256_bytes(preflight_bytes),
            "model_calls": 0,
            "optimizer_updates": 0,
        },
        "prior_hindsight_attempts_preserved": previous_attempts,
        "pure_rlsd_gate_pass_evidence_sha256": sha256_bytes(pure_pass_bytes),
        "prelaunch_snapshot": {
            "observed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "disk_available_bytes": available_bytes,
            "disk_guard_minimum_bytes": DISK_GUARD_BYTES,
            "gpu_memory_used_mib_total": gpu_used_mib,
            "active_monday_pilot_trainers": active,
            "new_attempt_output_paths_absent": True,
            "ray_socket_probe": str(ray_socket_probe),
            "ray_socket_probe_utf8_bytes": ray_socket_bytes,
            "ray_unix_socket_limit_bytes_exclusive": 108,
            "fresh_rollouts_generated": False,
        },
        "counters_before_launch": {
            "model_calls": 0,
            "target_model_reward_rollouts": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "optimizer_updates": 0,
            "blind_evaluation_trajectories": 0,
            "formal_evaluation_trajectories": 0,
        },
    }
    attempt_bytes = (json.dumps(attempt, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    preparation = {
        "status": "MONDAY_PROTOCOL147_HINDSIGHT_GATE_PREPARATION_PASS",
        "attempt_id": ATTEMPT_ID,
        "authoritative_main_commit": EXPECTED_MAIN,
        "source_config_sha256": EXPECTED_CONFIG_SHA256,
        "new_config_sha256": config_sha,
        "attempt_manifest_sha256": sha256_bytes(attempt_bytes),
        "preflight_report_sha256": sha256_bytes(preflight_bytes),
        "prior_attempts_preserved": previous_attempts,
        "prelaunch_snapshot": attempt["prelaunch_snapshot"],
        "counters_before_launch": attempt["counters_before_launch"],
        "will_write": bool(args.prepare),
    }

    if args.prepare:
        if ATTEMPT_CONFIG.exists() or ATTEMPT_MANIFEST.exists() or PREPARATION_REPORT.exists():
            raise FileExistsError("Protocol 147 attempt outputs appeared; refusing overwrite")
        write_exclusive_fsynced(PREPARATION_REPORT, (json.dumps(preparation, sort_keys=True, indent=2) + "\n").encode())
        write_exclusive_fsynced(ATTEMPT_CONFIG, config_bytes)
        write_exclusive_fsynced(ATTEMPT_MANIFEST, attempt_bytes)
    print(json.dumps(preparation, sort_keys=True))


if __name__ == "__main__":
    main()
