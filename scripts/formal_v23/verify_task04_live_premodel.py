#!/usr/bin/env python3
"""Recheck sealed TASK04 inputs and live resources without loading a model."""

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


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def process_ancestors(pid: int) -> set[int]:
    result: set[int] = set()
    while pid > 1:
        result.add(pid)
        try:
            pid = int(Path(f"/proc/{pid}/stat").read_text().split()[3])
        except (FileNotFoundError, ProcessLookupError, ValueError, IndexError):
            break
    return result


def matching_runs() -> list[dict[str, Any]]:
    excluded = process_ancestors(os.getpid())
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) in excluded:
            continue
        try:
            command = (entry / "cmdline").read_bytes().replace(bytes([0]), b" ").decode(errors="replace")
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        if "turn_credit_pilot_train.py" in command or "/runs/lr_low" in command or "/runs/lr_high" in command:
            found.append({"pid": int(entry.name), "cmdline": command[:500]})
    return found


def write_exclusive_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    dirfd = os.open(str(path.parent), os.O_RDONLY)
    os.fsync(dirfd)
    os.close(dirfd)


def verify(bundle_root: Path, bundle_commit: str, output: Path) -> dict[str, Any]:
    evidence = bundle_root / EVIDENCE_RELATIVE
    sys.path.insert(0, str(bundle_root / "scripts/formal_v23"))
    import build_task04_grpo_lr_premodel as builder

    root = TASK04_ROOT
    sha = sha256_file
    manifest_path = root / "manifests/task04_premodel_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("status") != "TASK04_MODEL_FREE_INPUTS_BUILT_NO_MODEL_AUTHORIZATION":
        raise RuntimeError("unexpected frozen TASK04 manifest status")

    verified_sources: dict[str, str] = {}
    for key, (relative, expected) in builder.FROZEN_SOURCES.items():
        if relative is not None:
            path = TASK03_ROOT / relative
        elif key == "n20_training_parquet":
            path = N20_ROOT / "data/train20_seed17.parquet"
        elif key == "base_model_config":
            path = MODEL_ROOT / "config.json"
        else:
            raise RuntimeError(f"unmapped frozen source: {key}")
        actual = sha(path)
        if actual != expected:
            raise RuntimeError(f"frozen source SHA mismatch {key}: {actual}")
        verified_sources[key] = actual

    task03_manifest = json.loads((TASK03_ROOT / "manifests/task03_premodel_manifest.json").read_text())
    model_identity = builder.verify_model_file_identity(MODEL_ROOT, task03_manifest["source_inputs"]["model"])
    if model_identity != manifest["frozen_model_file_identity"]:
        raise RuntimeError("live Qwen3-8B loader file identity differs from TASK04 frozen manifest")

    artifacts = []
    for record in manifest["files_excluding_this_manifest"]:
        path = root / record["path"]
        if path.stat().st_size != record["size_bytes"] or sha(path) != record["sha256"]:
            raise RuntimeError(f"derived TASK04 artifact mismatch: {record['path']}")
        artifacts.append(record["path"])
    if len(artifacts) != 6:
        raise RuntimeError(f"expected six derived artifacts, found {len(artifacts)}")

    import pyarrow.parquet as pq

    source_rows = pq.read_table(TASK03_ROOT / "data/task03_train_seed17_schedule20001_20020.parquet").to_pylist()
    derived_rows = pq.read_table(root / "data/task04_train_seed17_first10.parquet").to_pylist()
    if len(source_rows) != 80 or len(derived_rows) != 40:
        raise RuntimeError("TASK04 train parquet row count mismatch")
    if [builder.canonical_sha(row) for row in derived_rows] != [builder.canonical_sha(row) for row in source_rows[:40]]:
        raise RuntimeError("TASK04 rows differ from frozen TASK03 first-10-update prefix")
    row_manifest = json.loads((root / "manifests/task04_train_rows_manifest.json").read_text())
    if row_manifest.get("row_count") != 40 or [r["canonical_row_sha256"] for r in row_manifest["rows"]] != [builder.canonical_sha(r) for r in derived_rows]:
        raise RuntimeError("TASK04 row manifest differs from derived rows")

    schedule = json.loads((root / "manifests/task04_training_schedule.json").read_text())
    seed_map = json.loads((root / "manifests/task04_rollout_seed_map.json").read_text())
    if len(schedule["batches"]) != 10 or sum(int(batch["trajectory_count"]) for batch in schedule["batches"]) != 160:
        raise RuntimeError("TASK04 schedule is not ten 16-rollout updates")
    if seed_map.get("entry_count") != 1280 or seed_map.get("unique_seed_count") != 1280:
        raise RuntimeError("TASK04 first-10 rollout seed map mismatch")

    base_config = json.loads((TASK03_ROOT / "configs/task03_resolved.json").read_text())
    config_diffs = {}
    for arm, expected_lr in (("lr_low", 5e-7), ("lr_high", 2e-6)):
        config = json.loads((root / f"configs/{arm}_resolved.json").read_text())
        differences = builder.diff_paths(base_config, config)
        if differences != builder.ALLOWED_CONFIG_DIFFS:
            raise RuntimeError(f"unexpected {arm} resolved config diff: {sorted(differences)}")
        if config["trainer"]["policy"]["optimizer_config"]["lr"] != expected_lr:
            raise RuntimeError(f"wrong frozen learning rate for {arm}")
        config_diffs[arm] = sorted(differences)

    candidates = []
    for arm in ("lr_low", "lr_high"):
        candidates.extend((
            root / f"runs/{arm}/checkpoints",
            root / f"runs/{arm}/exports",
            root / f"runs/{arm}_endpoint",
            root / f"compat/{arm}_update10",
        ))
    absent = [str(path) for path in candidates if not path.exists() and not path.is_symlink()]
    if len(absent) != 8:
        raise RuntimeError(f"candidate output path collision: absent {len(absent)}/8")
    active = matching_runs()
    if active:
        raise RuntimeError(f"active TASK03/TASK04 training path detected: {active}")

    gpu_result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,name,memory.used", "--format=csv,noheader,nounits"],
        check=True, capture_output=True, text=True,
    )
    gpus = []
    for line in gpu_result.stdout.strip().splitlines():
        index, name, memory = [part.strip() for part in line.split(",")]
        gpus.append({"index": int(index), "name": name, "memory_used_mib": int(memory)})
    if len(gpus) != 8 or any(gpu["name"] != "NVIDIA GeForce RTX 4090" or gpu["memory_used_mib"] != 0 for gpu in gpus):
        raise RuntimeError(f"eight-GPU idle gate failed: {gpus}")
    compute_processes = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()

    sys.path.insert(0, str(evidence / "runtime"))
    from task04_optimizer_contract import DISK_GUARD_BYTES, projected_free_bytes
    free = shutil.disk_usage("/mnt/data").free
    projected = projected_free_bytes(free, (), 1)
    if projected < DISK_GUARD_BYTES:
        raise RuntimeError(f"TASK04 full reservation falls below disk guard: {projected}")
    loaded = sorted(name for name in ("torch", "ray", "vllm") if name in sys.modules)
    if loaded:
        raise RuntimeError(f"model/runtime packages unexpectedly imported: {loaded}")
    if output.exists() or output.is_symlink():
        raise RuntimeError(f"prelaunch evidence path already exists: {output}")

    result = {
        "status": "TASK04_FRESH_MODEL_FREE_PRELAUNCH_AUDIT_PASS",
        "utc_time": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "bundle_commit": bundle_commit,
        "bundle_root": str(bundle_root),
        "verifier_sha256": sha(Path(__file__).resolve()),
        "premodel_manifest_sha256": sha(manifest_path),
        "derived_artifact_count": len(artifacts),
        "derived_artifacts": artifacts,
        "source_hashes_verified": verified_sources,
        "model_loader_files": len(model_identity),
        "model_loader_bytes": sum(item["bytes"] for item in model_identity),
        "derived_rows": len(derived_rows),
        "derived_rows_match_source_prefix": True,
        "schedule_updates": len(schedule["batches"]),
        "train_trajectories_per_arm": 160,
        "unique_rollout_seed_entries": seed_map["unique_seed_count"],
        "config_diff_paths": config_diffs,
        "config_allowlist_exact": True,
        "candidate_output_roots_absent": len(absent),
        "disk_free_bytes": free,
        "disk_reservation_bytes": free - projected,
        "projected_free_bytes": projected,
        "disk_guard_bytes": DISK_GUARD_BYTES,
        "gpus": gpus,
        "nvidia_smi_compute_processes": compute_processes,
        "active_task_runs": active,
        "unrelated_agentworld_proxy_preserved": True,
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
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.bundle_root, args.bundle_commit, args.output), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
