#!/usr/bin/env python3
"""Fresh model-free Gate C audit for the Protocol 166 LOW recovery namespace."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
TASK03_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04")
N20_ROOT = Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927")
MODEL_ROOT = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
EVIDENCE_RELATIVE = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
RECOVERY_ROOT = TASK04_ROOT / "runs/lr_low_recovery166"
ENDPOINT_ROOT = TASK04_ROOT / "runs/lr_low_recovery166_endpoint"
COMPAT_ROOT = TASK04_ROOT / "compat/lr_low_recovery166_update10"
V3_AUTH_RUNTIME = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V3.json"
V2_RECORD_NAME = "task04_lr_low_v2_one_shot_hard_stop_20260930.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_exclusive_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    dirfd = os.open(path.parent, os.O_RDONLY)
    os.fsync(dirfd)
    os.close(dirfd)


def active_task_processes() -> list[dict[str, Any]]:
    excluded: set[int] = set()
    pid = os.getpid()
    while pid > 1:
        excluded.add(pid)
        try:
            pid = int(Path(f"/proc/{pid}/stat").read_text().split()[3])
        except (FileNotFoundError, ProcessLookupError, ValueError, IndexError):
            break
    active: list[dict[str, Any]] = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) in excluded:
            continue
        try:
            command = (entry / "cmdline").read_bytes().replace(bytes([0]), b" ").decode(errors="replace")
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        if "turn_credit_pilot_train.py" in command or "formal_v23_weekly_task04_grpo_lr_20260929_build01/runs/" in command:
            active.append({"pid": int(entry.name), "cmdline": command[:500]})
    return active


def _verify_bundle_inventory(bundle_root: Path, inventory_path: Path) -> tuple[dict[str, Any], list[str]]:
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    if inventory.get("status") != "TASK04_RECOVERY166_EXECUTION_BUNDLE_HASH_VERIFIED":
        raise RuntimeError("Protocol 166 bundle inventory status is not PASS")
    verified: list[str] = []
    for item in inventory.get("files", []):
        rel = Path(item["path"])
        if rel.is_absolute() or ".." in rel.parts:
            raise RuntimeError(f"unsafe bundle inventory path: {rel}")
        path = bundle_root / rel
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"bundle inventory source missing or symlinked: {rel}")
        if path.stat().st_size != item["size_bytes"] or sha256_file(path) != item["sha256"]:
            raise RuntimeError(f"bundle inventory SHA mismatch: {rel}")
        verified.append(rel.as_posix())
    if len(verified) != inventory.get("verified_file_count") or not verified:
        raise RuntimeError("bundle inventory file count mismatch")
    return inventory, verified


def verify(bundle_root: Path, bundle_commit: str, inventory_path: Path, output: Path) -> dict[str, Any]:
    if socket.gethostname() != "lh4090-node031":
        raise RuntimeError(f"wrong host for live Gate C audit: {socket.gethostname()}")
    evidence = bundle_root / EVIDENCE_RELATIVE
    sys.path.insert(0, str(bundle_root / "scripts/formal_v23"))
    sys.path.insert(0, str(evidence / "runtime"))
    import build_task04_grpo_lr_premodel as builder
    from build_task04_lr_low_recovery166_config import (
        ALLOWED_JSON_POINTERS,
        EXPECTED_BASE_CONFIG_SHA256,
        json_pointer_diff,
    )
    from task04_optimizer_contract import DISK_GUARD_BYTES, projected_free_bytes

    inventory, inventory_files = _verify_bundle_inventory(bundle_root, inventory_path)
    root = TASK04_ROOT
    manifest_path = root / "manifests/task04_premodel_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("status") != "TASK04_MODEL_FREE_INPUTS_BUILT_NO_MODEL_AUTHORIZATION":
        raise RuntimeError("unexpected frozen TASK04 input manifest status")

    verified_sources: dict[str, str] = {}
    for key, (relative, expected) in builder.FROZEN_SOURCES.items():
        if relative is not None:
            path = TASK03_ROOT / relative
        elif key == "evaluation_manifest":
            path = TASK03_ROOT / "manifests/task03_eval_manifest.json"
        elif key == "n20_training_parquet":
            path = N20_ROOT / "data/train20_seed17.parquet"
        elif key == "base_model_config":
            path = MODEL_ROOT / "config.json"
        else:
            raise RuntimeError(f"unmapped frozen source: {key}")
        actual = sha256_file(path)
        if actual != expected:
            raise RuntimeError(f"frozen source SHA mismatch {key}: {actual}")
        verified_sources[key] = actual

    task03_manifest = json.loads((TASK03_ROOT / "manifests/task03_premodel_manifest.json").read_text())
    model_identity = builder.verify_model_file_identity(MODEL_ROOT, task03_manifest["source_inputs"]["model"])
    if model_identity != manifest["frozen_model_file_identity"]:
        raise RuntimeError("live Qwen3-8B loader identity differs from frozen TASK04 manifest")

    # The evidence record is in the GitHub/recovery bundle; its artifact paths
    # are relative to the live TASK04 root. Do not expect a second copy of the
    # manifest under the server run root.
    old_v2 = json.loads(
        (evidence / "manifests" / V2_RECORD_NAME).read_text(encoding="utf-8")
    )
    if old_v2.get("status") != "TASK04_LR_LOW_ONE_SHOT_HARD_STOP_INCOMPLETE_AFTER_U1":
        raise RuntimeError("preserved V2 failure record status changed")
    if old_v2["hard_stop"].get("no_retry_or_resume") is not True:
        raise RuntimeError("V2 one-shot no-retry evidence is missing")
    preserved_v2_artifacts = []
    for item in old_v2["remote_artifacts"]:
        path = root / item["path"]
        if not path.is_file() or path.is_symlink():
            raise RuntimeError(f"preserved V2 artifact missing or symlinked: {item['path']}")
        if path.stat().st_size != item["bytes"] or sha256_file(path) != item["sha256"]:
            raise RuntimeError(f"preserved V2 artifact changed: {item['path']}")
        preserved_v2_artifacts.append(item["path"])

    derived_artifacts = []
    for item in manifest["files_excluding_this_manifest"]:
        path = root / item["path"]
        if path.stat().st_size != item["size_bytes"] or sha256_file(path) != item["sha256"]:
            raise RuntimeError(f"derived TASK04 artifact mismatch: {item['path']}")
        derived_artifacts.append(item["path"])
    if len(derived_artifacts) != 6:
        raise RuntimeError(f"expected six derived TASK04 artifacts, found {len(derived_artifacts)}")

    import pyarrow.parquet as pq
    source_rows = pq.read_table(TASK03_ROOT / "data/task03_train_seed17_schedule20001_20020.parquet").to_pylist()
    derived_rows = pq.read_table(root / "data/task04_train_seed17_first10.parquet").to_pylist()
    if len(source_rows) != 80 or len(derived_rows) != 40:
        raise RuntimeError("TASK04 train parquet row count mismatch")
    if [builder.canonical_sha(row) for row in derived_rows] != [builder.canonical_sha(row) for row in source_rows[:40]]:
        raise RuntimeError("TASK04 rows differ from frozen TASK03 first-ten-update prefix")

    base_config_path = root / "configs/lr_low_resolved.json"
    recovery_config_path = evidence / "configs/lr_low_recovery166_resolved.json"
    config_diff_path = evidence / "manifests/task04_lr_low_recovery166_config_diff.json"
    base_config = json.loads(base_config_path.read_text(encoding="utf-8"))
    recovery_config = json.loads(recovery_config_path.read_text(encoding="utf-8"))
    if sha256_file(base_config_path) != EXPECTED_BASE_CONFIG_SHA256:
        raise RuntimeError("frozen base LR-LOW config SHA changed")
    observed_diff = tuple(sorted(json_pointer_diff(base_config, recovery_config)))
    if observed_diff != tuple(sorted(ALLOWED_JSON_POINTERS)):
        raise RuntimeError(f"recovery config diff is not exact allowlist: {observed_diff}")
    diff_record = json.loads(config_diff_path.read_text(encoding="utf-8"))
    if diff_record.get("status") != "TASK04_RECOVERY166_CONFIG_ALLOWLIST_PASS" or diff_record.get("observed_json_pointer_diff") != list(observed_diff):
        raise RuntimeError("recovery config diff evidence does not match live config")
    expected_run = root / "runs/lr_low_recovery166"
    if recovery_config["trainer"]["ckpt_path"] != str(expected_run / "checkpoints"):
        raise RuntimeError("recovery checkpoint path is not the exact new namespace")
    if recovery_config["trainer"]["export_path"] != str(expected_run / "exports"):
        raise RuntimeError("recovery export path is not the exact new namespace")
    if recovery_config["trainer"]["policy"]["optimizer_config"]["lr"] != 5e-7 or recovery_config["trainer"]["seed"] != 17:
        raise RuntimeError("recovery config changed frozen LR or seed")
    if recovery_config["trainer"]["resume_mode"] != "none" or recovery_config["trainer"]["resume_path"] is not None:
        raise RuntimeError("recovery config is not a fresh initialization")

    inventory_sha = sha256_file(inventory_path)
    current_files = {
        "recovery_launcher_sha256": sha256_file(evidence / "runner/launch_task04_lr_low_recovery166.sh"),
        "prelaunch_verifier_sha256": sha256_file(bundle_root / "scripts/formal_v23/verify_task04_lr_low_recovery166_prelaunch.py"),
        "bootstrap_sha256": sha256_file(evidence / "runtime/task04_train_bootstrap.py"),
        "unique_contract_sha256": sha256_file(evidence / "runtime/task04_lr_low_optimizer_contract.py"),
        "recovery_config_sha256": sha256_file(recovery_config_path),
        "training_parquet_sha256": sha256_file(root / "data/task04_train_seed17_first10.parquet"),
        "seed_map_sha256": sha256_file(root / "manifests/task04_rollout_seed_map.json"),
        "endpoint_manifest_sha256": sha256_file(TASK03_ROOT / "manifests/task03_eval_manifest.json"),
        "task03_trainer_sha256": sha256_file(TASK03_ROOT / "runtime/turn_credit_pilot_train.py"),
        "premodel_manifest_sha256": sha256_file(manifest_path),
    }
    if current_files["task03_trainer_sha256"] != "fbd06f09062680a70f6a5f98b5d339978ae6343bc4138a1348a45f45909a456d":
        raise RuntimeError("frozen TASK03 trainer SHA mismatch")

    absent_candidates = [
        expected_run,
        ENDPOINT_ROOT,
        COMPAT_ROOT,
        root / "status/lr_low_recovery166_train_start_resource_preflight.json",
        expected_run / "status/RUN_STARTED.json",
        V3_AUTH_RUNTIME,
    ]
    collisions = [str(path) for path in absent_candidates if path.exists() or path.is_symlink()]
    if collisions:
        raise RuntimeError(f"Protocol 166 recovery output collision: {collisions}")

    active = active_task_processes()
    if active:
        raise RuntimeError(f"active TASK03/TASK04 process found: {active}")
    gpu_result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,name,memory.used", "--format=csv,noheader,nounits"],
        check=True, capture_output=True, text=True,
    )
    gpus = []
    for line in gpu_result.stdout.strip().splitlines():
        index, name, memory = [part.strip() for part in line.split(",")]
        gpus.append({"index": int(index), "name": name, "memory_used_mib": int(memory)})
    if len(gpus) != 8 or any(gpu["name"] != "NVIDIA GeForce RTX 4090" or gpu["memory_used_mib"] != 0 for gpu in gpus):
        raise RuntimeError(f"8x RTX4090 idle gate failed: {gpus}")
    compute = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    free = shutil.disk_usage("/mnt/data").free
    projected = projected_free_bytes(free, (), 1)
    if projected < DISK_GUARD_BYTES:
        raise RuntimeError(f"LOW plus future-arm reservation violates 1.1TB guard: {projected}")
    loaded = sorted(name for name in ("torch", "ray", "vllm") if name in sys.modules)
    if loaded:
        raise RuntimeError(f"model/runtime package imported during model-free audit: {loaded}")
    if output.exists() or output.is_symlink():
        raise RuntimeError(f"Gate C output already exists: {output}")

    result = {
        "status": "TASK04_RECOVERY166_LIVE_MODEL_FREE_AUDIT_PASS",
        "protocol": 166,
        "utc_time": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "bundle_commit": bundle_commit,
        "bundle_root": str(bundle_root),
        "bundle_inventory_sha256": inventory_sha,
        "bundle_file_count": len(inventory_files),
        "bundle_files_verified": inventory_files,
        "main_bound_files": current_files,
        "premodel_manifest_sha256": sha256_file(manifest_path),
        "frozen_sources_verified": verified_sources,
        "model_loader_files": len(model_identity),
        "model_loader_bytes": sum(item["bytes"] for item in model_identity),
        "derived_artifacts_verified": derived_artifacts,
        "source_prefix_rows": len(derived_rows),
        "recovery_config_sha256": current_files["recovery_config_sha256"],
        "config_allowlist_exact": True,
        "config_diff": list(observed_diff),
        "v2_failure_artifacts_preserved": preserved_v2_artifacts,
        "v2_failure_artifact_count": len(preserved_v2_artifacts),
        "recovery_output_roots_absent": [str(path) for path in absent_candidates],
        "recovery_output_root_absent_count": len(absent_candidates),
        "disk_free_bytes": free,
        "disk_reservation_bytes": free - projected,
        "projected_free_bytes": projected,
        "disk_guard_bytes": DISK_GUARD_BYTES,
        "future_arm_pairs_reserved": 1,
        "gpus": gpus,
        "nvidia_smi_compute_processes": compute,
        "active_task_processes": active,
        "model_runtime_imported": loaded,
        "model_instantiated": False,
        "model_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluations": 0,
    }
    write_exclusive_json(output, result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-root", type=Path, required=True)
    parser.add_argument("--bundle-commit", required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.bundle_root, args.bundle_commit, args.inventory, args.output), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
