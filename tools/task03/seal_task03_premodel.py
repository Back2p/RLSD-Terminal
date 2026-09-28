#!/usr/bin/env python3
"""Run the final model-free TASK03 prelaunch gates and fsync one attestation."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04")
PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
ATTESTATION = ROOT / "status/TASK03_PREMODEL_ATTESTATION.json"
BASE_PREFLIGHT = ROOT / "preflight/task03_base_runtime_matched_preflight.json"
RUNTIME_PREFLIGHT = ROOT / "preflight/task03_runtime_import_preflight.json"


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def write_new_json(path: Path, value: dict[str, Any]) -> None:
    payload = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    parent = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)


def parse_json_stdout(result: subprocess.CompletedProcess[str], label: str) -> dict[str, Any]:
    if result.returncode != 0:
        raise RuntimeError(f"{label} failed with exit={result.returncode}: {result.stderr[-4000:]}")
    try:
        parsed = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{label} did not produce one JSON document: {exc}") from exc
    if not isinstance(parsed, dict):
        raise RuntimeError(f"{label} JSON result is not an object")
    return parsed


def require_zero_counters(value: dict[str, Any], label: str) -> None:
    expected = (
        "model_calls",
        "target_model_reward_rollouts",
        "optimizer_updates",
        "critic_calls",
        "teacher_forwards",
        "blind_evaluation_trajectories",
        "formal_evaluation_trajectories",
    )
    nonzero = {key: value.get(key) for key in expected if value.get(key, 0) != 0}
    if nonzero:
        raise RuntimeError(f"{label} has nonzero/missing-as-nonzero counters: {nonzero}")


def model_free_preflight_env(plan: list[str]) -> dict[str, str]:
    """Build an import environment that cannot add bytecode to frozen runtime."""
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(plan)
    env["CUDA_VISIBLE_DEVICES"] = ""
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def reverse_record_static_files(
    root: Path,
    manifest: dict[str, Any],
    manifest_path: Path,
    sums_path: Path,
) -> dict[str, dict[str, Any]]:
    """Return the complete frozen inventory, including the separately declared Parquet."""
    static_files: dict[str, dict[str, Any]] = {}
    for rel, item in manifest["artifacts"]["files"].items():
        static_files[rel] = {"bytes": int(item["bytes"]), "sha256": str(item["sha256"])}
    training = manifest["artifacts"]["training_parquet"]
    training_path = Path(str(training["path"]))
    training_rel = training_path.relative_to(root).as_posix()
    if training_rel != "data/task03_train_seed17_schedule20001_20020.parquet":
        raise RuntimeError(f"unexpected frozen training Parquet path: {training_rel}")
    static_files[training_rel] = {
        "bytes": int(training["bytes"]),
        "sha256": str(training["sha256"]),
    }
    manifest_rel = manifest_path.relative_to(root).as_posix()
    if manifest_rel != "manifests/task03_premodel_manifest.json":
        raise RuntimeError(f"unexpected TASK03 package manifest path: {manifest_rel}")
    static_files[manifest_rel] = {
        "bytes": manifest_path.stat().st_size,
        "sha256": sha_file(manifest_path),
    }
    sums_rel = sums_path.relative_to(root).as_posix()
    if sums_rel != "SHA256SUMS":
        raise RuntimeError(f"unexpected TASK03 package checksum path: {sums_rel}")
    static_files[sums_rel] = {"bytes": sums_path.stat().st_size, "sha256": sha_file(sums_path)}
    return static_files


def validate_reverse_record(path: Path, manifest_path: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("status") != "TASK03_PREMODEL_PACKAGE_REVERSE_VERIFIED":
        raise RuntimeError("GitHub reverse-verification record has the wrong status")
    if record.get("repository") != "Back2p/RLSD-Terminal" or record.get("github_reverse_verified") is not True:
        raise RuntimeError("GitHub reverse-verification record is not bound to the authoritative repository")
    commit_sha = str(record.get("github_commit_sha", ""))
    if len(commit_sha) != 40 or any(ch not in "0123456789abcdef" for ch in commit_sha):
        raise RuntimeError("reverse-verification record lacks a full Git commit SHA")
    manifest_sha = sha_file(manifest_path)
    if record.get("task03_premodel_manifest_sha256") != manifest_sha:
        raise RuntimeError("reverse-verification record binds a different TASK03 manifest")

    sums = ROOT / "SHA256SUMS"
    static_files = reverse_record_static_files(ROOT, manifest, manifest_path, sums)
    if canonical(record.get("static_files")) != canonical(static_files):
        raise RuntimeError("reverse-verification file inventory differs from the current static package")
    for rel, item in static_files.items():
        path_on_host = ROOT / rel
        if not path_on_host.is_file() or path_on_host.stat().st_size != item["bytes"] or sha_file(path_on_host) != item["sha256"]:
            raise RuntimeError(f"reverse-verification package file mismatch: {rel}")
    return {
        "github_commit_sha": commit_sha,
        "record_path": str(path),
        "record_sha256": sha_file(path),
        "task03_premodel_manifest_sha256": manifest_sha,
        "static_file_count": len(static_files),
        "static_files": static_files,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reverse-verification-record", type=Path, required=True)
    args = parser.parse_args()
    root = ROOT.resolve(strict=True)
    manifest_path = root / "manifests/task03_premodel_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if Path(sys.executable).resolve() != PYTHON.resolve(strict=True):
        raise RuntimeError(f"expected pinned Python {PYTHON}, got {sys.executable}")
    if platform.python_version() != "3.12.14":
        raise RuntimeError(f"expected Python 3.12.14, got {platform.python_version()}")
    if ATTESTATION.exists() or (root / "status/TASK03_MODEL_CALL_AUTHORIZED.json").exists():
        raise RuntimeError("TASK03 attestation/auth already exists; refusing overwrite or replay")
    if BASE_PREFLIGHT.exists() or RUNTIME_PREFLIGHT.exists():
        raise RuntimeError("a model-free preflight output already exists; preserve it and stop")

    reverse_record = validate_reverse_record(args.reverse_verification_record, manifest_path, manifest)
    builder = Path(__file__).with_name("build_task03_assets.py")
    verify = subprocess.run(
        [str(PYTHON), str(builder), "--verify-only"],
        check=False,
        capture_output=True,
        text=True,
    )
    verify_result = parse_json_stdout(verify, "TASK03 model-free package verification")
    if verify_result.get("status") != "TASK03_MODEL_FREE_VERIFY_PASS":
        raise RuntimeError(f"TASK03 package verification status mismatch: {verify_result.get('status')}")
    require_zero_counters(verify_result, "TASK03 package verification")
    if verify_result.get("task03_processes"):
        raise RuntimeError("TASK03 runner/evaluator process is already active")

    plan = manifest["effective_runtime_import_plan"]["pythonpath_order"]
    env = model_free_preflight_env(plan)

    runtime_preflight = subprocess.run(
        [
            str(PYTHON),
            str(root / "runner/runtime_preflight.py"),
            "--root",
            str(root),
            "--output",
            str(RUNTIME_PREFLIGHT),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    runtime_result = parse_json_stdout(runtime_preflight, "TASK03 runtime import preflight")
    if runtime_result.get("status") != "TASK03_RUNTIME_IMPORT_PREFLIGHT_PASS" or runtime_result.get("model_instantiated") is not False:
        raise RuntimeError("TASK03 runtime import preflight did not pass model-free")
    require_zero_counters(runtime_result, "TASK03 runtime import preflight")

    evaluator = root / "runtime/task03_eval.py"
    base_preflight = subprocess.run(
        [
            str(PYTHON),
            str(evaluator),
            "--preflight-only",
            "--condition",
            "TASK03_BASE_RUNTIME_MATCHED",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    base_result = parse_json_stdout(base_preflight, "TASK03 runtime-matched BASE model-free preflight")
    if base_result.get("status") != "TASK03_EVAL_MODEL_FREE_PREFLIGHT_PASS":
        raise RuntimeError("TASK03 BASE evaluation model-free preflight did not pass")
    require_zero_counters(base_result, "TASK03 BASE evaluation preflight")
    adapter_probe = base_result.get("adapter_probe")
    if not isinstance(adapter_probe, dict) or adapter_probe.get("status") != "N20_TERMIGEN_ADAPTER_MODULE_MODEL_FREE_PASS":
        raise RuntimeError("TASK03 BASE preflight lacks a passing model-free terminal adapter probe")
    if any(adapter_probe.get(key, 0) != 0 for key in ("model_calls", "optimizer_updates", "critic_calls", "teacher_forwards")):
        raise RuntimeError("TASK03 BASE adapter probe unexpectedly has a model/training counter")

    free_bytes = shutil.disk_usage("/mnt/data").free
    planned = int(verify_result["planned_task03_task04_bytes_with_contingency"])
    projected_free = free_bytes - planned
    guard = int(manifest["output_plan"]["disk_guard_bytes"])
    if projected_free < guard:
        raise RuntimeError(f"TASK03 premodel attestation disk projection failed: {projected_free} < {guard}")
    gpu = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=index,name,memory.used,utilization.gpu",
            "--format=csv,noheader,nounits",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    gpu_rows = []
    for line in gpu.stdout.strip().splitlines():
        index, name, memory, utilization = [part.strip() for part in line.split(",")]
        gpu_rows.append({"index": int(index), "name": name, "memory_used_mib": int(memory), "utilization_percent": int(utilization)})
    if len(gpu_rows) != 8 or any(row["name"] != "NVIDIA GeForce RTX 4090" or row["memory_used_mib"] != 0 for row in gpu_rows):
        raise RuntimeError(f"TASK03 premodel attestation requires eight idle RTX 4090s: {gpu_rows}")

    outputs = {
        "runtime_import_preflight": {"path": str(RUNTIME_PREFLIGHT), "sha256": sha_file(RUNTIME_PREFLIGHT), "status": runtime_result["status"]},
        "base_eval_preflight": {"path": str(BASE_PREFLIGHT), "sha256": sha_file(BASE_PREFLIGHT), "status": base_result["status"]},
    }
    zero_counters = {
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
    }
    attestation = {
        "schema_version": "formal_v23_task03_premodel_attestation_v1",
        "status": "TASK03_PREMODEL_ATTESTATION_PASS",
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "python": str(Path(sys.executable).resolve()),
        "python_version": platform.python_version(),
        "repository": "Back2p/RLSD-Terminal",
        "protocol_base_main_sha": manifest["protocol_base_main_sha"],
        "github_reverse_verification": reverse_record,
        "task03_premodel_manifest_sha256": sha_file(manifest_path),
        "builder_sha256": sha_file(builder),
        "model_path": manifest["frozen_regime"]["model_path"],
        "preflight_outputs": outputs,
        "free_disk_bytes": free_bytes,
        "planned_remaining_bytes_with_contingency": planned,
        "projected_free_disk_bytes": projected_free,
        "disk_guard_bytes": guard,
        "gpus": gpu_rows,
        "model_instantiated": False,
        "runner_started": False,
        "counters": zero_counters,
        "scope": "MODEL_FREE_PRELAUNCH_VERIFICATION_ONLY",
    }
    write_new_json(ATTESTATION, attestation)
    print(json.dumps({"status": attestation["status"], "attestation_sha256": sha_file(ATTESTATION), "counters": zero_counters, "free_disk_bytes": free_bytes, "projected_free_disk_bytes": projected_free, "gpus": gpu_rows}, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
