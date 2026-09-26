#!/usr/bin/env python3
"""Freeze one fresh PURE_RLSD actor-mask evidence certification attempt."""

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
EXPECTED_SOURCE_ATTEMPT = "pure_rlsd_retry1_dev4_rowalign143_20260926"
EXPECTED_SOURCE_TASK_ORIGIN = "f300fe2fe98d4c421b5127e227181259c546f52e"
EXPECTED_ROW_ALIGNMENT_COMMIT = "96eeeda99d166cc022ebb35f695c7abe666c3d16"
EXPECTED_CURRENT_TASK_ORIGIN = "30b0bcad57d190f4520c6cd5eba68d1a89dcdba1"
EXPECTED_SOURCE_RECOVERY_PROTOCOL_COMMIT = "1dc7aafdcc866919e4939646b65ae4e58c1cbee5"
EXPECTED_PROTOCOL_COMMIT = "f95c8e31a72e9fd67c52e9dc346ce132192f4379"
EXPECTED_ACTOR_MASK_IMPL_COMMIT = "45295111b740630f04e4dbe093aa2774f6859fb0"
EXPECTED_WORKER_SHA256 = "4abaae2631e0fc29256330fdb776c8662f740e454f8b9fd3491353e01b24b855"
EXPECTED_PREFLIGHT_SCRIPT_SHA256 = "d550709fe141a8fd7d2b8e8c383d1ce1fb95e7a793bda3444b48845efa53b4d7"
EXPECTED_PREFLIGHT_REPORT_SHA256 = "d210dec4baf2cf1f75d0830e238fda3e476b89da4ceece24e9e56cd77b9561cd"
EXPECTED_SKYRL_HASHES = {
    "PolicyLoss.forward_source": "57a6da4bd3f704e7714be621c24450a14b28bcc5bfe561b4fb5fec10ef2b7281",
    "worker_py": "5b495710f136d8dfa0dbd7d7727cbd4317158947367d599a513a9fa8e5143477",
    "worker_utils_py": "d517b7583439fb366ae5cd48d12e92af447663b1f2572a064926b5da2c0a87ce",
    "training_batch_py": "c0bf97683793296bf705f3358a7a8e26b1c6d1b413d10ccfa7b352173063cd53",
    "replay_buffer_py": "1439f92c0f9a72dc5c134f54d47f705f674cc4d4a085525823398d2226e9a178",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def write_exclusive(path: Path, payload: bytes) -> None:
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


def replace_prefix(value, old: str, new: str, count: list[int]):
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
    result = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        text=True,
    )
    return sum(int(line.strip()) for line in result.splitlines() if line.strip())


def target_runner_active() -> bool:
    result = subprocess.check_output(["ps", "-eo", "args="], text=True)
    return any(
        "turn_credit_pilot_train.py" in line
        for line in result.splitlines()
        if "prepare_monday_pure_rlsd_actor_mask_retry.py" not in line
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-config", required=True, type=Path)
    parser.add_argument("--source-manifest", required=True, type=Path)
    parser.add_argument("--config-path", required=True, type=Path)
    parser.add_argument("--manifest-path", required=True, type=Path)
    parser.add_argument("--run-root", required=True, type=Path)
    parser.add_argument("--log-path", required=True, type=Path)
    parser.add_argument("--scratch-root", required=True, type=Path)
    parser.add_argument("--launch-script", required=True, type=Path)
    parser.add_argument("--overlay-root", required=True, type=Path)
    parser.add_argument("--preflight-script", required=True, type=Path)
    parser.add_argument("--preflight-report", required=True, type=Path)
    parser.add_argument("--ray-tmp-root", required=True, type=Path)
    parser.add_argument("--authoritative-main-commit", required=True)
    args = parser.parse_args()

    if len(args.authoritative_main_commit) != 40 or any(
        character not in "0123456789abcdef" for character in args.authoritative_main_commit
    ):
        raise ValueError("authoritative main commit must be a full lowercase SHA")
    for path in (args.config_path, args.manifest_path, args.run_root, args.log_path, args.scratch_root):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite existing fresh-attempt path: {path}")
    if args.ray_tmp_root.exists():
        raise FileExistsError("isolated Ray tmp root already exists; refusing reuse")
    if not args.launch_script.is_file():
        raise FileNotFoundError(args.launch_script)

    source_config_bytes = args.source_config.read_bytes()
    source_config_sha = sha256_bytes(source_config_bytes)
    source_manifest = json.loads(args.source_manifest.read_text(encoding="utf-8"))
    if source_manifest.get("attempt_id") != EXPECTED_SOURCE_ATTEMPT:
        raise ValueError("source must be the preserved Protocol-143 row-alignment attempt config")
    if source_manifest.get("method") != "pure_rlsd":
        raise ValueError("source manifest is not PURE_RLSD")
    if source_manifest.get("status") != "PRELAUNCH_VALIDATED_NOT_STARTED":
        raise ValueError("source manifest is not the immutable prelaunch snapshot")
    if source_manifest["attempt_config"]["config_sha256"] != source_config_sha:
        raise ValueError("source config hash differs from its frozen manifest")
    if source_manifest["authorization"].get("current_task_file_origin_commit") != EXPECTED_SOURCE_TASK_ORIGIN:
        raise ValueError("source attempt was not frozen from the expected CURRENT_TASK revision")
    if source_manifest["authorization"].get("row_alignment_code_commit") != EXPECTED_ROW_ALIGNMENT_COMMIT:
        raise ValueError("source attempt does not bind the verified row-alignment code commit")
    if source_manifest["authorization"].get("recovery_protocol_commit") != EXPECTED_SOURCE_RECOVERY_PROTOCOL_COMMIT:
        raise ValueError("source attempt does not bind the Protocol-143 recovery commit")

    adapter_path = args.overlay_root / "scripts/turn_credit_pilot_train.py"
    preflight_bytes = args.preflight_report.read_bytes()
    preflight = json.loads(preflight_bytes.decode("utf-8"))
    if preflight.get("status") != "PURE_RLSD_ACTOR_MASK_EVIDENCE_PREFLIGHT_PASS":
        raise ValueError("actor-mask model-free preflight did not PASS")
    if (
        preflight.get("model_calls") != 0
        or preflight.get("optimizer_updates") != 0
        or preflight.get("ray_imported") is not False
        or preflight.get("cpu_only") is not True
    ):
        raise ValueError("preflight was not a CPU-only, model-free run")
    if sha256_file(adapter_path) != EXPECTED_WORKER_SHA256:
        raise ValueError("staged adapter hash does not match the committed implementation")
    if sha256_file(args.preflight_script) != EXPECTED_PREFLIGHT_SCRIPT_SHA256:
        raise ValueError("staged preflight script hash differs from the tested script")
    if sha256_file(args.preflight_report) != EXPECTED_PREFLIGHT_REPORT_SHA256:
        raise ValueError("captured preflight result hash differs from the reviewed result")
    if preflight["project"]["project_files"]["adapter_sha256"] != EXPECTED_WORKER_SHA256:
        raise ValueError("preflight did not test the exact staged adapter")
    if preflight["skyrl"]["sha256"] != EXPECTED_SKYRL_HASHES:
        raise ValueError("preflight SkyRL runtime hashes differ from the reviewed source")

    config = json.loads(source_config_bytes)
    frozen = source_manifest["frozen_profile"]
    expected_profile = {
        "model_path": "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B",
        "seed": 17,
        "policy_sequence_parallel_size": 2,
        "vllm_tensor_parallel_size": 4,
        "horizon": 8,
        "fresh_gate_rollouts_target": 16,
        "optimizer_updates_target": 1,
        "resume_mode": "none",
    }
    for key, expected in expected_profile.items():
        if frozen.get(key) != expected:
            raise ValueError(f"frozen source profile changed at {key}")
    if config["trainer"]["turn_credit"]["condition"] != "pure_rlsd":
        raise ValueError("source config condition is not pure_rlsd")
    if config["trainer"]["policy"]["model"]["path"] != expected_profile["model_path"]:
        raise ValueError("Qwen3-8B model path in source config changed")
    if config["trainer"]["terminal_rlsd"]["enabled"] is not True:
        raise ValueError("PURE_RLSD teacher path is not enabled")
    if config["trainer"]["policy"]["sequence_parallel_size"] != 2:
        raise ValueError("SP2 changed")
    if config["generator"]["inference_engine_tensor_parallel_size"] != 4:
        raise ValueError("TP4 changed")
    if config["trainer"]["seed"] != 17 or config["trainer"]["resume_mode"] != "none":
        raise ValueError("seed/resume policy changed")
    if config["generator"]["max_turns"] != 8 or config["generator"]["n_samples_per_prompt"] != 4:
        raise ValueError("H8 or 4 rollouts/task changed")
    if config["trainer"]["epochs"] != 1:
        raise ValueError("one-update gate budget changed")

    old_run_root = str(source_manifest["attempt_paths"]["run_root"])
    config_copy = copy.deepcopy(config)
    replacements = [0]
    config_copy = replace_prefix(config_copy, old_run_root, str(args.run_root), replacements)
    if replacements[0] < 1:
        raise ValueError("no run-specific paths were isolated in the fresh config")
    if replace_prefix(copy.deepcopy(config_copy), str(args.run_root), old_run_root, [0]) != config:
        raise ValueError("fresh config differs from source beyond isolated output paths")
    config_payload = (json.dumps(config_copy, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    config_sha = sha256_bytes(config_payload)

    manifest = copy.deepcopy(source_manifest)
    manifest["attempt_id"] = "pure_rlsd_actor_mask_retry1_dev4_20260926"
    manifest["attempt_variant"] = "actor_mask_retry1"
    manifest["authorization"]["current_task_main_commit"] = args.authoritative_main_commit
    manifest["authorization"]["current_task_file_origin_commit"] = EXPECTED_CURRENT_TASK_ORIGIN
    manifest["authorization"]["actor_mask_evidence_commit"] = EXPECTED_ACTOR_MASK_IMPL_COMMIT
    manifest["authorization"]["row_alignment_code_commit"] = EXPECTED_ROW_ALIGNMENT_COMMIT
    manifest["authorization"]["actor_mask_recovery_protocol_commit"] = EXPECTED_PROTOCOL_COMMIT
    manifest["server"]["observed_authoritative_main_commit"] = args.authoritative_main_commit
    manifest["overlay"]["remote_root"] = str(args.overlay_root)
    manifest["overlay"]["worker_sha256"] = EXPECTED_WORKER_SHA256
    manifest["overlay"]["actor_mask_evidence_commit"] = EXPECTED_ACTOR_MASK_IMPL_COMMIT
    manifest["overlay"]["actor_mask_preflight_script_sha256"] = EXPECTED_PREFLIGHT_SCRIPT_SHA256
    manifest["overlay"]["actor_mask_preflight_report_sha256"] = EXPECTED_PREFLIGHT_REPORT_SHA256
    manifest["actor_mask_evidence"] = {
        "status": "PURE_RLSD_ACTOR_MASK_EVIDENCE_PREFLIGHT_PASS",
        "preflight_script_sha256": EXPECTED_PREFLIGHT_SCRIPT_SHA256,
        "preflight_report_sha256": EXPECTED_PREFLIGHT_REPORT_SHA256,
        "adapter_sha256": EXPECTED_WORKER_SHA256,
        "no_model_calls_or_optimizer_updates": True,
    }
    manifest["attempt_config"]["path"] = str(args.config_path)
    manifest["attempt_config"]["config_sha256"] = config_sha
    manifest["attempt_config"]["config_sha256_expected"] = config_sha
    manifest["attempt_paths"]["run_root"] = str(args.run_root)
    manifest["attempt_paths"]["log_path"] = str(args.log_path)
    manifest["attempt_paths"]["scratch_root"] = str(args.scratch_root)
    manifest["attempt_paths"]["launch_script_path"] = str(args.launch_script)
    manifest["attempt_paths"]["launch_script_sha256"] = sha256_file(args.launch_script)
    manifest["attempt_paths"]["prepare_script_path"] = str(Path(__file__).resolve())
    manifest["attempt_paths"]["prepare_script_sha256"] = sha256_file(Path(__file__).resolve())
    manifest["prelaunch_snapshot"] = {
        "observed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "disk_available_bytes": shutil.disk_usage("/mnt/data/ywj").free,
        "disk_guard_minimum_bytes": GUARD_BYTES,
        "gpu_memory_used_mib_total": gpu_memory_used_mib(),
        "target_runner_active": target_runner_active(),
        "attempt_output_paths_absent": True,
        "ray_tmp_root_absent": True,
        "row_alignment_preflight_status": "MONDAY_ROW_ALIGNMENT_16_TO_8_TO_1_PREFLIGHT_PASS",
        "actor_mask_evidence_preflight_status": "PURE_RLSD_ACTOR_MASK_EVIDENCE_PREFLIGHT_PASS",
        "new_rollouts_generated": False,
    }
    if manifest["prelaunch_snapshot"]["disk_available_bytes"] <= GUARD_BYTES:
        raise RuntimeError("storage guard is not above 1.1 TB")
    if manifest["prelaunch_snapshot"]["gpu_memory_used_mib_total"] > 1024:
        raise RuntimeError("unexpected GPU allocation before gate")
    if manifest["prelaunch_snapshot"]["target_runner_active"]:
        raise RuntimeError("a pilot runner is already active")
    if any(int(value) != 0 for value in manifest["counters_before_launch"].values()):
        raise RuntimeError("fresh attempt counters must begin at zero")

    write_exclusive(args.config_path, config_payload)
    manifest_payload = (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    write_exclusive(args.manifest_path, manifest_payload)
    print(
        json.dumps(
            {
                "status": manifest["status"],
                "attempt_id": manifest["attempt_id"],
                "attempt_variant": manifest["attempt_variant"],
                "source_config_sha256": source_config_sha,
                "new_config_sha256": config_sha,
                "attempt_manifest_sha256": sha256_bytes(manifest_payload),
                "launch_script_sha256": manifest["attempt_paths"]["launch_script_sha256"],
                "runtime_adapter_sha256": EXPECTED_WORKER_SHA256,
                "actor_mask_preflight_script_sha256": EXPECTED_PREFLIGHT_SCRIPT_SHA256,
                "actor_mask_preflight_report_sha256": EXPECTED_PREFLIGHT_REPORT_SHA256,
                "path_replacements": replacements[0],
                "model_calls": 0,
                "optimizer_updates": 0,
                "teacher_forwards": 0,
                "critic_calls": 0,
                "prelaunch_snapshot": manifest["prelaunch_snapshot"],
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
