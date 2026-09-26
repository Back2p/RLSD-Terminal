#!/usr/bin/env python3
"""Create one immutable PURE_RLSD retry config/manifest from frozen primary inputs."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path


GUARD_BYTES = 1_100_000_000_000
EXPECTED_SKYRL_COMMIT = "fc591709e31e215c0147db748cb03208bb1c9e8b"
RECOVERY_PROTOCOL_COMMIT = "1dc7aafdcc866919e4939646b65ae4e58c1cbee5"
CURRENT_TASK_ORIGIN_COMMIT = "f300fe2fe98d4c421b5127e227181259c546f52e"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _replace_prefix(value, old: str, new: str, counter: list[int]):
    if isinstance(value, str):
        if value.startswith(old):
            counter[0] += 1
            return new + value[len(old) :]
        return value
    if isinstance(value, list):
        return [_replace_prefix(item, old, new, counter) for item in value]
    if isinstance(value, dict):
        return {key: _replace_prefix(item, old, new, counter) for key, item in value.items()}
    return value


def _write_exclusive(path: Path, payload: bytes) -> None:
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


def _gpu_used_mib() -> int:
    result = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        text=True,
    )
    return sum(int(line.strip()) for line in result.splitlines() if line.strip())


def _target_runner_active() -> bool:
    result = subprocess.check_output(["ps", "-eo", "args="], text=True)
    return any(
        "turn_credit_pilot_train.py" in line
        for line in result.splitlines()
        if "prepare_monday_pure_rlsd_rowalign_retry.py" not in line
    )


def prepare(args) -> dict:
    source_config = args.source_config
    source_manifest_path = args.source_manifest
    config_path = args.config_path
    manifest_path = args.manifest_path
    run_root = args.run_root
    log_path = args.log_path
    scratch_root = args.scratch_root
    launch_script = args.launch_script

    if config_path.exists() or manifest_path.exists():
        raise FileExistsError("retry config or attempt manifest already exists; refusing overwrite")
    for path in (run_root, log_path, scratch_root):
        if path.exists():
            raise FileExistsError(f"retry output path already exists: {path}")
    if not launch_script.is_file():
        raise FileNotFoundError(launch_script)

    source_config_bytes = source_config.read_bytes()
    source_config_sha = hashlib.sha256(source_config_bytes).hexdigest()
    source_manifest = json.loads(source_manifest_path.read_text(encoding="utf-8"))
    if source_config_sha != args.expected_primary_config_sha256:
        raise ValueError("frozen primary PURE_RLSD config hash changed")
    if source_manifest.get("status") != "PRELAUNCH_VALIDATED_NOT_STARTED":
        raise ValueError("primary manifest is not the frozen prelaunch snapshot")
    if source_manifest.get("method") != "pure_rlsd":
        raise ValueError("primary manifest method is not PURE_RLSD")
    if source_manifest["attempt_config"]["config_sha256"] != source_config_sha:
        raise ValueError("primary manifest/config hash mismatch")
    if any(int(value) != 0 for value in source_manifest["counters_before_launch"].values()):
        raise ValueError("primary prelaunch counter snapshot is not all zero")
    if source_manifest["server"]["hostname"] != "lh4090-node031":
        raise ValueError("unexpected server hostname")
    if source_manifest["server"]["base_head"] != "e8bac9460466da7747625ce764677ca15a062398":
        raise ValueError("unexpected server checkout head")
    if source_manifest["frozen_profile"]["model_path"] != "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B":
        raise ValueError("frozen model path changed")
    if source_manifest["frozen_profile"]["seed"] != 17:
        raise ValueError("frozen seed changed")
    if source_manifest["frozen_profile"]["policy_sequence_parallel_size"] != 2:
        raise ValueError("frozen policy SP changed")
    if source_manifest["frozen_profile"]["vllm_tensor_parallel_size"] != 4:
        raise ValueError("frozen vLLM TP changed")
    if source_manifest["frozen_profile"]["horizon"] != 8:
        raise ValueError("frozen H8 changed")
    if source_manifest["frozen_profile"]["fresh_gate_rollouts_target"] != 16:
        raise ValueError("frozen rollout target changed")
    if source_manifest["frozen_profile"]["optimizer_updates_target"] != 1:
        raise ValueError("frozen optimizer target changed")
    if source_manifest["frozen_profile"]["resume_mode"] != "none":
        raise ValueError("retry must initialize from exact model, without resume")

    old_run_root = source_manifest["attempt_paths"]["run_root"]
    new_config = json.loads(source_config_bytes)
    replacements = [0]
    new_config = _replace_prefix(new_config, old_run_root, str(run_root), replacements)
    if replacements[0] < 1:
        raise ValueError("no run-output paths were isolated in the retry config")
    normalized = _replace_prefix(copy.deepcopy(new_config), str(run_root), old_run_root, [0])
    if normalized != json.loads(source_config_bytes):
        raise ValueError("retry config differs from frozen primary beyond output-path isolation")
    if new_config["trainer"]["turn_credit"]["condition"] != "pure_rlsd":
        raise ValueError("retry method condition changed")
    if new_config["trainer"]["terminal_rlsd"]["enabled"] is not True:
        raise ValueError("PURE_RLSD teacher path is not enabled")
    if new_config["trainer"]["policy"]["sequence_parallel_size"] != 2:
        raise ValueError("retry SP2 changed")
    if new_config["generator"]["inference_engine_tensor_parallel_size"] != 4:
        raise ValueError("retry TP4 changed")
    if new_config["trainer"]["seed"] != 17 or new_config["trainer"]["resume_mode"] != "none":
        raise ValueError("retry seed or resume mode changed")
    if new_config["generator"]["max_turns"] != 8 or new_config["generator"]["n_samples_per_prompt"] != 4:
        raise ValueError("retry H8/rollouts-per-task changed")

    config_payload = (json.dumps(new_config, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    config_sha = hashlib.sha256(config_payload).hexdigest()
    manifest = copy.deepcopy(source_manifest)
    manifest["attempt_id"] = "pure_rlsd_retry1_dev4_rowalign143_20260926"
    manifest["attempt_variant"] = "retry1"
    manifest["authorization"]["current_task_main_commit"] = args.authoritative_main_commit
    manifest["authorization"]["current_task_file_origin_commit"] = CURRENT_TASK_ORIGIN_COMMIT
    manifest["authorization"]["row_alignment_code_commit"] = args.row_alignment_code_commit
    manifest["authorization"]["row_alignment_protocol_commit"] = RECOVERY_PROTOCOL_COMMIT
    manifest["authorization"]["recovery_protocol_commit"] = RECOVERY_PROTOCOL_COMMIT
    manifest["server"]["observed_authoritative_main_commit"] = args.authoritative_main_commit
    manifest["overlay"]["remote_root"] = str(args.row_alignment_root)
    manifest["overlay"]["row_alignment_patch_sha256"] = args.row_alignment_patch_sha256
    manifest["overlay"]["row_alignment_preflight_sha256"] = args.row_alignment_preflight_sha256
    manifest["overlay"]["row_alignment_test_sha256"] = args.row_alignment_test_sha256
    manifest["overlay"]["row_alignment_overlay_training_batch_sha256"] = args.overlay_training_batch_sha256
    manifest["overlay"]["active_training_batch_sha256"] = args.active_training_batch_sha256
    manifest["overlay"]["worker_utils_sha256"] = args.worker_utils_sha256
    manifest["overlay"]["overlay_verifier_sha256"] = args.overlay_verifier_sha256
    manifest["attempt_config"]["path"] = str(config_path)
    manifest["attempt_config"]["config_sha256"] = config_sha
    manifest["attempt_config"]["config_sha256_expected"] = config_sha
    manifest["attempt_paths"]["run_root"] = str(run_root)
    manifest["attempt_paths"]["log_path"] = str(log_path)
    manifest["attempt_paths"]["scratch_root"] = str(scratch_root)
    manifest["attempt_paths"]["launch_script_path"] = str(launch_script)
    manifest["attempt_paths"]["launch_script_sha256"] = sha256(launch_script)
    manifest["prelaunch_snapshot"] = {
        "observed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "disk_available_bytes": shutil.disk_usage("/mnt/data/ywj").free,
        "disk_guard_minimum_bytes": GUARD_BYTES,
        "gpu_memory_used_mib_total": _gpu_used_mib(),
        "target_runner_active": _target_runner_active(),
        "attempt_output_paths_absent": True,
        "short_ray_tmp_root_absent": not Path(manifest["frozen_profile"]["ray_tmp_root"]).exists(),
        "row_alignment_preflight_status": "MONDAY_ROW_ALIGNMENT_16_TO_8_TO_1_PREFLIGHT_PASS",
        "new_rollouts_generated": False,
    }
    if manifest["prelaunch_snapshot"]["disk_available_bytes"] <= GUARD_BYTES:
        raise RuntimeError("storage guard is not above 1.1 TB")
    if manifest["prelaunch_snapshot"]["gpu_memory_used_mib_total"] > 1024:
        raise RuntimeError("unexpected GPU allocation before gate")
    if manifest["prelaunch_snapshot"]["target_runner_active"]:
        raise RuntimeError("target pilot runner is already active")
    if manifest["counters_before_launch"] != {key: 0 for key in manifest["counters_before_launch"]}:
        raise RuntimeError("attempt counters must begin at zero")

    manifest["attempt_config"]["config_sha256"] = config_sha
    manifest["attempt_config"]["config_sha256_expected"] = config_sha
    manifest_payload = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    _write_exclusive(config_path, config_payload)
    _write_exclusive(manifest_path, manifest_payload)
    return {
        "status": manifest["status"],
        "method": manifest["method"],
        "attempt_id": manifest["attempt_id"],
        "config_sha256": config_sha,
        "attempt_manifest_sha256": hashlib.sha256(manifest_payload).hexdigest(),
        "launch_script_sha256": manifest["attempt_paths"]["launch_script_sha256"],
        "output_path_replacements": replacements[0],
        "model_calls": 0,
        "optimizer_updates": 0,
        "teacher_forwards": 0,
        "critic_calls": 0,
        "disk_available_bytes": manifest["prelaunch_snapshot"]["disk_available_bytes"],
        "gpu_memory_used_mib_total": manifest["prelaunch_snapshot"]["gpu_memory_used_mib_total"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-config", required=True, type=Path)
    parser.add_argument("--source-manifest", required=True, type=Path)
    parser.add_argument("--config-path", required=True, type=Path)
    parser.add_argument("--manifest-path", required=True, type=Path)
    parser.add_argument("--run-root", required=True, type=Path)
    parser.add_argument("--log-path", required=True, type=Path)
    parser.add_argument("--scratch-root", required=True, type=Path)
    parser.add_argument("--launch-script", required=True, type=Path)
    parser.add_argument("--row-alignment-root", required=True, type=Path)
    parser.add_argument("--authoritative-main-commit", required=True)
    parser.add_argument("--row-alignment-code-commit", required=True)
    parser.add_argument("--expected-primary-config-sha256", required=True)
    parser.add_argument("--row-alignment-patch-sha256", required=True)
    parser.add_argument("--row-alignment-preflight-sha256", required=True)
    parser.add_argument("--row-alignment-test-sha256", required=True)
    parser.add_argument("--overlay-training-batch-sha256", required=True)
    parser.add_argument("--active-training-batch-sha256", required=True)
    parser.add_argument("--worker-utils-sha256", required=True)
    parser.add_argument("--overlay-verifier-sha256", required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args), sort_keys=True))
