#!/usr/bin/env python3
"""Create a model-free, exclusive pre-model attestation for TASK02.

The committed builder's verify-only path re-hashes every frozen external and
derived input. This script adds a fresh state snapshot and writes exactly one
new attestation with O_EXCL + fsync. It does not launch or import a model.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task02_profile_20260928")
RUN = ROOT / "runs/task02_grpo_fullft_4task_seed17_update10001"
MANIFEST = ROOT / "manifests/task02_profile_manifest.json"
ATTESTATION = ROOT / "manifests/task02_pre_model_freeze_attestation.json"
MIN_FREE_BYTES = 1_100_000_000_000


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def gpu_snapshot() -> list[dict[str, object]]:
    output = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,name,memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
        check=True, capture_output=True, text=True,
    ).stdout.strip().splitlines()
    rows = []
    for line in output:
        fields = [value.strip() for value in line.split(",")]
        assert len(fields) == 4, line
        assert fields[1] == "NVIDIA GeForce RTX 4090", line
        assert int(fields[2].split()[0]) == 0, f"GPU memory is not idle: {line}"
        rows.append({"index": int(fields[0]), "name": fields[1],
                     "memory_used_mib": int(fields[2].split()[0]),
                     "utilization_percent": int(fields[3].split()[0])})
    assert len(rows) == 8, f"expected 8 GPUs, found {len(rows)}"
    return rows


def write_exclusive(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    directory_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--builder", required=True, type=Path)
    parser.add_argument("--candidate-main-sha", required=True)
    args = parser.parse_args()
    assert len(args.candidate_main_sha) == 40 and all(c in "0123456789abcdef" for c in args.candidate_main_sha)
    assert ROOT.is_dir() and MANIFEST.is_file()
    assert not ATTESTATION.exists(), f"refusing to overwrite existing attestation: {ATTESTATION}"

    spec = importlib.util.spec_from_file_location("task02_profile_builder", args.builder)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # This performs the full model-free frozen-input, runtime, config, derived
    # artifact, disk-guard, and idle-GPU verify-only checks.
    module.verify_only()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["status"] == "STAGED_PENDING_GITHUB_PREMODEL_SEAL"
    assert manifest["frozen_regime"]["expected_optimizer_updates"] == 1
    assert manifest["frozen_regime"]["fresh_trajectory_target"] == 16
    assert manifest["status_counters_before_model_call"] == {
        "model_calls": 0, "target_model_reward_rollouts": 0,
        "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0, "formal_evaluation_trajectories": 0,
    }
    assert not (ROOT / "status/start_time").exists()
    assert not (ROOT / "status/exit_code").exists()
    assert not (RUN / "runner.log").exists()
    for rel in ("checkpoints", "exports"):
        path = RUN / rel
        assert path.is_dir()
        assert not any(path.rglob("*")), f"expected empty pre-run {path}"
    for rel in ("status", "runtime/relay_logs", "runs/task02_grpo_fullft_4task_seed17_update10001/metrics"):
        path = ROOT / rel
        assert path.is_dir()
        assert not any(path.iterdir()), f"expected empty pre-run directory {path}"

    disk = shutil.disk_usage("/mnt/data/ywj")
    assert disk.free >= MIN_FREE_BYTES, f"disk guard failed: {disk.free} bytes free"
    gpus = gpu_snapshot()
    artifacts = {}
    for name, item in manifest["derived_artifacts"].items():
        if name == "builder_script_sha256":
            artifacts[name] = item
            continue
        path = Path(item["path"])
        assert path.is_file() and sha256(path) == item["sha256"]
        artifacts[name] = {"path": str(path), "bytes": path.stat().st_size, "sha256": item["sha256"]}
    payload = {
        "schema_version": "formal_v23_weekly_task02_premodel_attestation_v1",
        "status": "TASK02_PROFILE_PREMODEL_ATTESTATION_CANDIDATE",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "candidate_base_main_sha": args.candidate_main_sha,
        "profile_manifest_sha256": sha256(MANIFEST),
        "builder_script_path": str(args.builder.resolve()),
        "builder_script_sha256": sha256(args.builder),
        "derived_artifacts": artifacts,
        "prelaunch_state": {
            "hostname": subprocess.run(["hostname"], check=True, capture_output=True, text=True).stdout.strip(),
            "free_disk_bytes": disk.free,
            "disk_guard_bytes": MIN_FREE_BYTES,
            "gpus": gpus,
            "model_calls": 0, "target_model_reward_rollouts": 0,
            "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
            "blind_evaluation_trajectories": 0, "formal_evaluation_trajectories": 0,
            "runner_status": "NOT_STARTED",
            "checkpoint_files": 0, "export_files": 0,
        },
        "verification": {
            "committed_builder_verify_only_pass": True,
            "stable_frozen_inputs_and_derived_sha256_pass": True,
            "dynamic_disk_snapshot_rechecked_against_guard": True,
            "all_eight_gpus_memory_idle": True,
            "profile_status_and_output_dirs_empty": True,
            "model_free": True,
        },
    }
    encoded = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    write_exclusive(ATTESTATION, encoded)
    print(json.dumps({"status": payload["status"], "attestation": str(ATTESTATION),
                      "bytes": len(encoded), "sha256": sha256(ATTESTATION),
                      "model_calls": 0, "optimizer_updates": 0,
                      "free_disk_bytes": disk.free, "gpus_memory_idle": len(gpus)}, indent=2))


if __name__ == "__main__":
    main()
