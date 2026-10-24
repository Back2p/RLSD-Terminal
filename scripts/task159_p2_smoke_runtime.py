#!/usr/bin/env python3
"""Task159-P2 one-shot GPU smoke preflight and launcher.

`--preflight-only` is read-only with respect to the run root, Claim, IPC roots,
model weights, and GPU execution. `--run-once` repeats the complete preflight,
then atomically consumes the unique run identity before spawning the frozen
Task159 trainer. No retry/resume mode exists.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import stat
import subprocess
import sys
import time
from typing import Any, Mapping

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from terminal_rlsd.task159_smoke import (
    P2R_E1_SMOKE_RUN_ID,
    P2R_E1_SMOKE_SCHEMA,
    SMOKE_RUN_ID,
    TASK86_FIRST_UPDATE_TASK_IDS,
    build_task86_smoke_worker_env,
    audit_private_runtime_directory,
    token_ids_sha256,
    validate_short_ipc_plan,
    validate_single_update_budget,
)


EXPECTED_HOST = "lh4090-node031"
EXPECTED_PYTHON = "3.12.14"
EXPECTED_SKYRL_COMMIT = "fc591709e31e215c0147db748cb03208bb1c9e8b"
EXPECTED_RLSD_PATCH_SHA256 = "1396a418e7eea8ef7a213e02ff869b65c53f3046eeccf5e7c360d42570308d3c"
EXPECTED_MODEL_TREE_SHA256 = "56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e"
EXPECTED_TASK86_PARQUET_SHA256 = "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c"
EXPECTED_TASK86_SCHEDULE_SHA256 = "85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94"
EXPECTED_RUN_ROOT = Path("/mnt/data/ywj/task159_p2_c_smoke_20261024/canary-001")
EXPECTED_IPC_PARENT = Path("/mnt/data/ywj/t159p2c24/i")
EXPECTED_TMP_PARENT = Path("/mnt/data/ywj/t159p2c24/m")
EXPECTED_SHORT_PATH_ROOT = Path("/mnt/data/ywj/t159p2c24")
P2R_E1_RUN_ROOT = Path("/mnt/data/ywj/task159_p2re1_c_smoke_20261024/canary-001")
P2R_E1_IPC_PARENT = Path("/tmp/t159e1c/i")
P2R_E1_TMP_PARENT = Path("/tmp/t159e1c/m")
P2R_E1_SHORT_PATH_ROOT = Path("/tmp/t159e1c")
P2R_E1_AUTHORIZATION_PATH = Path(
    "/mnt/data/ywj/task159_p2re1_c_smoke_20261024/TASK159_P2R_E1_GPU_SMOKE_AUTHORIZATION.json"
)
EXPECTED_HELPER_ROOT = Path("/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/x86_64")
EXPECTED_APPTAINER_VERSION = "apptainer version 1.5.3-3.el8"
MIN_ROOT_FREE_BYTES = 40 * 1024**3
MIN_DATA_FREE_BYTES = int(110.5 * 1024**3)
MIN_RAM_AVAILABLE_BYTES = 64 * 1024**3
MIN_SHM_FREE_BYTES = 32 * 1024**3
MIN_GPU_FREE_MIB = 20_000
MAX_RUNTIME_SECONDS = 8 * 60 * 60


def _runtime_profile(config: Mapping[str, Any], manifest: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Resolve one explicitly registered, immutable smoke namespace."""
    task86 = config.get("task86")
    if not isinstance(task86, Mapping):
        raise RuntimeError("smoke config is missing Task86 identity")
    budget = task86.get("smoke_budget")
    runtime = task86.get("smoke_runtime")
    if not isinstance(budget, Mapping) or not isinstance(runtime, Mapping):
        raise RuntimeError("smoke config is missing its budget/runtime identity")
    run_id = budget.get("run_id")
    if run_id == SMOKE_RUN_ID:
        profile = {
            "namespace": "TASK159_P2",
            "run_id": SMOKE_RUN_ID,
            "schema": "task159_p2_c_hierarchical_update1_v1",
            "manifest_status": "PRECLAIM_ARTIFACTS_MATERIALIZED_CPU_ONLY_NO_MODEL_LOAD",
            "config_sha_field": "resolved_config_sha256",
            "subset_field": "subset",
            "source_config_sha": lambda item: item.get("source_p1_c_config_sha256"),
            "run_root": EXPECTED_RUN_ROOT,
            "ipc_parent": EXPECTED_IPC_PARENT,
            "tmp_parent": EXPECTED_TMP_PARENT,
            "short_path_root": EXPECTED_SHORT_PATH_ROOT,
            "consumption_name": "TASK159_P2_ONE_SHOT_CONSUMED.json",
            "claim_name": "TASK159_P2_C_SMOKE_CLAIM.json",
            "run_started_schema": "TASK159_P2_RUN_STARTED_V1",
            "consumption_schema": "TASK159_P2_ONE_SHOT_CONSUMED_V1",
            "claim_schema": "TASK159_P2_C_SMOKE_CLAIM_V1",
            "preflight_schema": "TASK159_P2_C_SMOKE_PRECLAIM_V1",
            "result_schema": "TASK159_P2_C_SMOKE_RESULT_V1",
            "result_name": "TASK159_P2_GPU_SMOKE_RESULT.json",
        }
    elif run_id == P2R_E1_SMOKE_RUN_ID:
        profile = {
            "namespace": "TASK159_P2R_E1",
            "run_id": P2R_E1_SMOKE_RUN_ID,
            "schema": P2R_E1_SMOKE_SCHEMA,
            "manifest_status": "CONFIGS_MATERIALIZED_CPU_ONLY_NO_MODEL_LOAD_NO_RUN_ROOT",
            "config_sha_field": "c_smoke_config_sha256",
            "subset_field": "smoke_subset",
            "source_config_sha": lambda item: item.get("source_p1_config_sha256", {}).get("hierarchical"),
            "run_root": P2R_E1_RUN_ROOT,
            "ipc_parent": P2R_E1_IPC_PARENT,
            "tmp_parent": P2R_E1_TMP_PARENT,
            "short_path_root": P2R_E1_SHORT_PATH_ROOT,
            "consumption_name": "TASK159_P2R_E1_ONE_SHOT_CONSUMED.json",
            "claim_name": "TASK159_P2R_E1_C_SMOKE_CLAIM.json",
            "run_started_schema": "TASK159_P2R_E1_RUN_STARTED_V1",
            "consumption_schema": "TASK159_P2R_E1_ONE_SHOT_CONSUMED_V1",
            "claim_schema": "TASK159_P2R_E1_C_SMOKE_CLAIM_V1",
            "preflight_schema": "TASK159_P2R_E1_C_SMOKE_PRECLAIM_V1",
            "result_schema": "TASK159_P2R_E1_C_SMOKE_RESULT_V1",
            "result_name": "TASK159_P2R_E1_C_SMOKE_RESULT.json",
        }
    else:
        raise RuntimeError("smoke run ID is not registered in the frozen Task159 runner profiles")

    if budget.get("schema") != profile["schema"] or runtime.get("run_id") != profile["run_id"]:
        raise RuntimeError("smoke run ID, budget schema, and runtime identity do not match one registered profile")
    expected_paths = {
        "run_root": profile["run_root"],
        "ipc_parent": profile["ipc_parent"],
        "tmp_parent": profile["tmp_parent"],
        "ray_temp_dir": profile["ipc_parent"] / "ray",
    }
    if profile["namespace"] == "TASK159_P2R_E1":
        expected_paths.update(
            {
                "claim_path": profile["run_root"] / profile["claim_name"],
                "consumption_marker": profile["run_root"] / profile["consumption_name"],
                "run_started_path": profile["run_root"] / "RUN_STARTED.json",
                "result_path": profile["run_root"] / profile["result_name"],
            }
        )
    for name, expected in expected_paths.items():
        if Path(str(runtime.get(name, ""))) != expected:
            raise RuntimeError(f"{profile['namespace']} runtime path mismatch: {name}")
    if manifest is not None and manifest.get("status") != profile["manifest_status"]:
        raise RuntimeError(f"{profile['namespace']} preclaim manifest has an unexpected status")
    return profile


def _validate_p2re1_gpu_authorization(
    path: Path,
    *,
    config: Mapping[str, Any],
    config_sha256: str,
    execution_commit: str,
) -> dict[str, Any]:
    """Require a separate, scoped approval artifact before consuming the E1 run."""
    if path != P2R_E1_AUTHORIZATION_PATH:
        raise RuntimeError("Task159-P2R-E1 authorization must use its frozen approval-record path")
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("Task159-P2R-E1 authorization must be a regular non-symlink file")
    file_stat = path.stat(follow_symlinks=False)
    if (
        not stat.S_ISREG(file_stat.st_mode)
        or file_stat.st_uid != os.getuid()
        or (file_stat.st_mode & 0o022) != 0
    ):
        raise RuntimeError("Task159-P2R-E1 authorization file must be user-owned and not group/world writable")
    record = json.loads(path.read_text(encoding="utf-8"))
    expected = {
        "schema": "TASK159_P2R_E1_GPU_SMOKE_AUTHORIZATION_V1",
        "status": "APPROVED_FOR_SINGLE_UPDATE_C_SMOKE",
        "run_id": P2R_E1_SMOKE_RUN_ID,
        "execution_commit": execution_commit,
        "resolved_config_sha256": config_sha256,
        "model_tree_sha256": EXPECTED_MODEL_TREE_SHA256,
        "task86_schedule_sha256": EXPECTED_TASK86_SCHEDULE_SHA256,
        "gpu_indices": list(range(8)),
        "full_machine_exclusive_8x4090": True,
        "max_optimizer_updates": 1,
        "max_rollouts": 16,
        "scope": "single Task159-P2R-E1 C-group update smoke only",
    }
    required_keys = set(expected) | {
        "authorization_id",
        "authorized_by",
        "approved_at_unix",
        "expires_at_unix",
    }
    if (
        not isinstance(record, dict)
        or set(record) != required_keys
        or any(record.get(key) != value for key, value in expected.items())
    ):
        raise RuntimeError("Task159-P2R-E1 authorization record is missing or mismatched for this exact run")
    authorization_id = record.get("authorization_id")
    authorized_by = record.get("authorized_by")
    approved_at = record.get("approved_at_unix")
    expires_at = record.get("expires_at_unix")
    if (
        not isinstance(authorization_id, str)
        or not authorization_id.strip()
        or not isinstance(authorized_by, str)
        or not authorized_by.strip()
        or type(approved_at) not in (int, float)
        or type(expires_at) not in (int, float)
        or not math.isfinite(float(approved_at))
        or not math.isfinite(float(expires_at))
        or float(approved_at) > time.time()
        or float(expires_at) <= time.time()
        or float(expires_at) <= float(approved_at)
    ):
        raise RuntimeError("Task159-P2R-E1 authorization record is incomplete, future-dated, or expired")
    if config["task86"]["smoke_runtime"]["run_id"] != record["run_id"]:
        raise RuntimeError("Task159-P2R-E1 authorization run identity differs from the resolved config")
    return {
        "authorization_id": authorization_id,
        "authorized_by": authorized_by,
        "full_machine_exclusive_8x4090": True,
        "gpu_indices": list(range(8)),
        "scope": "single Task159-P2R-E1 C-group update smoke only",
        "approval_sha256": sha256_file(path),
        "expires_at_unix": float(expires_at),
    }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json_exclusive(path: Path, payload: Mapping[str, Any]) -> str:
    data = (json.dumps(dict(payload), sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    with path.open("xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    directory_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)
    return hashlib.sha256(data).hexdigest()


def _write_sha256_manifest(run_root: Path) -> Path:
    """Write and durably flush hashes for all current run artifacts."""
    sums_path = run_root / "SHA256SUMS.txt"
    with sums_path.open("x", encoding="utf-8") as sums:
        for path in sorted(run_root.rglob("*")):
            if path.is_file() and path != sums_path:
                sums.write(f"{sha256_file(path)}  {path.relative_to(run_root).as_posix()}\n")
        sums.flush()
        os.fsync(sums.fileno())
    return sums_path


TRAINER_STARTUP_CHECK_PREFIX = "TASK159_TRAINER_STARTUP_CHECK="


def _run_trainer_startup_check(
    command: list[str],
    *,
    cwd: Path,
    env: Mapping[str, str],
    expected_config_sha256: str,
) -> dict[str, Any]:
    """Run startup imports with the exact Python, cwd, and env before consumption."""
    if len(command) != 4 or command[2] != "--resolved-config":
        raise ValueError("startup check requires the frozen resolved-config trainer command")
    startup_command = [command[0], command[1], "--startup-check", command[2], command[3]]
    completed = subprocess.run(
        startup_command,
        cwd=cwd,
        env=dict(env),
        text=True,
        capture_output=True,
        timeout=180,
        check=False,
    )
    if completed.returncode != 0:
        detail = completed.stderr[-4000:].strip() or completed.stdout[-4000:].strip()
        raise RuntimeError(
            "Trainer startup check failed before the one-shot boundary "
            f"(exit={completed.returncode}): {detail}"
        )
    records = [
        line[len(TRAINER_STARTUP_CHECK_PREFIX) :]
        for line in completed.stdout.splitlines()
        if line.startswith(TRAINER_STARTUP_CHECK_PREFIX)
    ]
    if len(records) != 1:
        raise RuntimeError("Trainer startup check did not emit exactly one structured result")
    try:
        payload = json.loads(records[0])
    except json.JSONDecodeError as exc:
        raise RuntimeError("Trainer startup check emitted invalid JSON") from exc
    if (
        payload.get("schema") != "TASK159_TRAINER_STARTUP_CHECK_V1"
        or payload.get("status") != "PASS"
        or payload.get("resolved_config_sha256") != expected_config_sha256
        or payload.get("hydra_required_for_resolved_config") is not False
        or payload.get("ray_initialized") is not False
        or payload.get("cuda_initialized") is not False
        or payload.get("model_loaded") is not False
        or payload.get("trainer_instantiated") is not False
    ):
        raise RuntimeError("Trainer startup check returned a failed or mismatched contract")
    if payload.get("python_executable") != os.path.abspath(command[0]):
        raise RuntimeError("Trainer startup check used a different Python executable")
    if payload.get("cwd") != str(cwd.resolve(strict=True)):
        raise RuntimeError("Trainer startup check used a different cwd")
    return payload


def _run(args: list[str], *, timeout: int = 20) -> str:
    completed = subprocess.run(args, check=True, text=True, capture_output=True, timeout=timeout)
    return completed.stdout.strip()


def _read_mem_available() -> int:
    for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    raise RuntimeError("MemAvailable is unavailable from /proc/meminfo")


def _gpu_snapshot(*, require_idle: bool = True) -> dict[str, Any]:
    output = _run(
        [
            "nvidia-smi",
            "--query-gpu=index,name,uuid,memory.total,memory.used,memory.free,utilization.gpu",
            "--format=csv,noheader,nounits",
        ]
    )
    cards = []
    for row in csv.reader(output.splitlines(), skipinitialspace=True):
        if len(row) != 7:
            raise RuntimeError(f"unexpected nvidia-smi GPU inventory row: {row}")
        index, name, uuid, total, used, free, utilization = row
        cards.append(
            {
                "index": int(index),
                "name": name.strip(),
                "uuid": uuid.strip(),
                "memory_total_mib": int(total),
                "memory_used_mib": int(used),
                "memory_free_mib": int(free),
                "utilization_percent": int(utilization),
            }
        )
    if len(cards) != 8 or [card["index"] for card in cards] != list(range(8)):
        raise RuntimeError("expected the authorized eight-device RTX 4090 inventory")
    if any("4090" not in card["name"] for card in cards):
        raise RuntimeError("GPU inventory differs from the authorized RTX 4090 host")

    process_output = _run(
        ["nvidia-smi", "--query-compute-apps=pid,gpu_uuid,used_memory", "--format=csv,noheader,nounits"]
    )
    processes = []
    if process_output and "No running processes found" not in process_output:
        for row in csv.reader(process_output.splitlines(), skipinitialspace=True):
            if len(row) == 3:
                processes.append({"pid": int(row[0]), "gpu_uuid": row[1].strip(), "memory_mib": int(row[2])})
            elif any(item.strip() for item in row):
                raise RuntimeError(f"unexpected nvidia-smi compute process row: {row}")
    if require_idle and processes:
        raise RuntimeError(f"exclusive GPU precondition failed: {len(processes)} compute process(es) are active")
    if require_idle and any(card["memory_free_mib"] < MIN_GPU_FREE_MIB for card in cards):
        raise RuntimeError("at least one RTX 4090 has less than 20,000 MiB free")
    if require_idle and any(card["utilization_percent"] >= 20 for card in cards):
        raise RuntimeError("GPU utilization indicates a possible conflicting workload")
    return {
        "cards": cards,
        "compute_processes": processes,
        "exclusive_snapshot_pass": not processes,
        "idle_gate_enforced": require_idle,
    }


def _process_snapshot(*, require_clean: bool = True) -> dict[str, Any]:
    lines = _run(["ps", "-eo", "pid=,comm=,args="], timeout=20).splitlines()
    raylet = []
    apptainer = []
    for line in lines:
        fields = line.strip().split(None, 2)
        if len(fields) < 2:
            continue
        pid, comm = fields[:2]
        args = fields[2] if len(fields) > 2 else ""
        if comm == "raylet" or "/raylet" in args:
            raylet.append(int(pid))
        if comm in ("apptainer", "singularity") and ("task86" in args.lower() or "termigen" in args.lower()):
            apptainer.append(int(pid))
    if require_clean and (raylet or apptainer):
        raise RuntimeError(
            f"existing Ray/Task86 Apptainer process(es) conflict with isolated smoke: raylet={len(raylet)}, apptainer={len(apptainer)}"
        )
    return {
        "raylet_process_count": len(raylet),
        "raylet_pids": raylet,
        "task86_apptainer_process_count": len(apptainer),
        "task86_apptainer_pids": apptainer,
        "clean_gate_enforced": require_clean,
    }


def _resource_snapshot() -> dict[str, Any]:
    root = shutil.disk_usage("/")
    data = shutil.disk_usage("/mnt/data")
    shm = shutil.disk_usage("/dev/shm")
    ram = _read_mem_available()
    if root.free <= MIN_ROOT_FREE_BYTES:
        raise RuntimeError("root filesystem is at or below the 40 GiB reserve")
    if data.free < MIN_DATA_FREE_BYTES:
        raise RuntimeError("/mnt/data free space is below the frozen 110.5 GiB conservative reserve")
    if shm.free < MIN_SHM_FREE_BYTES:
        raise RuntimeError("/dev/shm free space is below 32 GiB")
    if ram < MIN_RAM_AVAILABLE_BYTES:
        raise RuntimeError("host MemAvailable is below the frozen 64 GiB Task86 runtime gate")
    return {
        "root_free_bytes": root.free,
        "root_free_gib": round(root.free / 1024**3, 3),
        "data_free_bytes": data.free,
        "data_free_gib": round(data.free / 1024**3, 3),
        "dev_shm_free_bytes": shm.free,
        "dev_shm_free_gib": round(shm.free / 1024**3, 3),
        "mem_available_bytes": ram,
        "mem_available_gib": round(ram / 1024**3, 3),
        "thresholds_pass": True,
    }


def _verify_git(project_root: Path, expected_commit: str) -> dict[str, Any]:
    head = _run(["git", "-C", str(project_root), "rev-parse", "HEAD"])
    dirty = _run(["git", "-C", str(project_root), "status", "--porcelain"])
    if head != expected_commit or dirty:
        raise RuntimeError(f"execution checkout must be clean at {expected_commit}; observed {head}")
    return {"head": head, "clean": True}


def _verify_tree_bindings(task86: Mapping[str, Any]) -> dict[str, str]:
    observed = {}
    for name, binding in task86["source_file_sha256"].items():
        path = Path(binding["path"]).resolve(strict=True)
        value = sha256_file(path)
        if value != binding["sha256"]:
            raise RuntimeError(f"frozen source binding mismatch: {name}")
        observed[name] = value
    return observed


def _verify_runtime_import_origins(task86: Mapping[str, Any]) -> dict[str, Any]:
    roots = [Path(value).resolve(strict=True) for value in task86["pythonpath_roots"]]
    if len(roots) < 9:
        raise RuntimeError("Task159-P2 requires the complete frozen Task86/SkyRL Python path list")
    root_set = set(roots)
    remaining = []
    for entry in sys.path:
        if not entry:
            continue
        try:
            if Path(entry).resolve() in root_set:
                continue
        except (OSError, RuntimeError):
            pass
        remaining.append(entry)
    # Match the production trainer's exact path precedence before inspecting
    # import origins.  The source snapshot (root 2) is intentionally not a Git
    # checkout; its bound file hashes are verified separately.
    sys.path[:] = [str(path) for path in roots] + remaining
    expected = {
        "skyrl_train.utils": roots[2] / "skyrl_train/utils/__init__.py",
        "skyrl_train.workers.worker": roots[2] / "skyrl_train/workers/worker.py",
        "skyrl_train.generators.skyrl_gym_generator": roots[2] / "skyrl_train/generators/skyrl_gym_generator.py",
        "skyrl_train.inference_engines.vllm.vllm_engine": roots[2] / "skyrl_train/inference_engines/vllm/vllm_engine.py",
        "skyrl_train.inference_engines.inference_engine_client": roots[2] / "skyrl_train/inference_engines/inference_engine_client.py",
        "skyrl_gym": roots[8] / "skyrl_gym/__init__.py",
    }
    observed: dict[str, str] = {}
    for module_name, expected_path in expected.items():
        spec = importlib.util.find_spec(module_name)
        if spec is None or not spec.origin:
            raise RuntimeError(f"Task159-P2 runtime module cannot be resolved: {module_name}")
        origin = Path(spec.origin).resolve(strict=True)
        if origin != expected_path.resolve(strict=True):
            raise RuntimeError(
                f"Task159-P2 runtime module import origin differs from its frozen path: {module_name}"
            )
        observed[module_name] = str(origin)

    upstream_root = roots[7]
    mirrored_modules = (
        "skyrl_train/utils/__init__.py",
        "skyrl_train/generators/skyrl_gym_generator.py",
        "skyrl_train/inference_engines/vllm/vllm_engine.py",
        "skyrl_train/inference_engines/inference_engine_client.py",
    )
    mirrored_hashes = {}
    for relative in mirrored_modules:
        source_copy = roots[2] / relative
        upstream_copy = upstream_root / relative
        if sha256_file(source_copy) != sha256_file(upstream_copy):
            raise RuntimeError(f"Task159-P2 SkyRL source snapshot differs from pinned upstream: {relative}")
        mirrored_hashes[relative] = sha256_file(source_copy)
    return {
        "status": "TASK159_P2_RUNTIME_IMPORT_ORIGINS_PASS",
        "observed_module_origins": observed,
        "mirrored_upstream_file_sha256": mirrored_hashes,
        "source_snapshot_worker_sha256": sha256_file(expected["skyrl_train.workers.worker"]),
        "source_snapshot_is_git_checkout": False,
        "upstream_git_checkout": str(upstream_root),
    }


def _verify_inputs(config: dict[str, Any], manifest: dict[str, Any], project_root: Path) -> dict[str, Any]:
    import pyarrow.parquet as pq

    profile = _runtime_profile(config, manifest)
    task86 = config["task86"]
    subset_path = Path(task86["training_parquet"]).resolve(strict=True)
    if sha256_file(subset_path) != task86["training_parquet_sha256"]:
        raise RuntimeError(f"{profile['namespace']} update-one subset Parquet SHA mismatch")
    subset_manifest = manifest.get(profile["subset_field"])
    if not isinstance(subset_manifest, Mapping) or task86["training_parquet_sha256"] != subset_manifest.get("sha256"):
        raise RuntimeError(f"{profile['namespace']} subset Parquet differs from the preclaim manifest")
    source_path = Path(task86["schedule_manifest"]).resolve(strict=True)
    if sha256_file(source_path) != EXPECTED_TASK86_SCHEDULE_SHA256:
        raise RuntimeError("Task86 frozen schedule manifest SHA mismatch")
    original_data = Path(
        "/mnt/data/ywj/task86_sft_grpo_20261018/data/grpo_train10_schedule_seed17_recovery03.parquet"
    )
    if sha256_file(original_data) != EXPECTED_TASK86_PARQUET_SHA256:
        raise RuntimeError("Task86 original frozen TRAIN Parquet SHA mismatch")
    if task86.get("original_training_parquet_sha256") != EXPECTED_TASK86_PARQUET_SHA256:
        raise RuntimeError("P2 config is not bound to the original frozen Task86 TRAIN Parquet")
    subset_rows = pq.read_table(subset_path).to_pylist()
    budget_audit = validate_single_update_budget(
        config, subset_rows, expected_run_id=profile["run_id"]
    )
    if budget_audit["ordered_task_ids"] != list(TASK86_FIRST_UPDATE_TASK_IDS):
        raise RuntimeError("P2 update-one task order is not the frozen Task86 order")
    if config["data"]["train_data"] != [str(subset_path)] or config["data"]["val_data"] != []:
        raise RuntimeError("SkyRL is not pointed exclusively at the frozen update-one subset")
    if type(config.get("generator", {}).get("num_inference_engines")) is not int or config["generator"]["num_inference_engines"] != 1:
        raise RuntimeError("raw-token client adapter requires exactly one frozen Student inference engine")
    critic_engine_count = config.get("turn_credit", {}).get("critic", {}).get("num_engines")
    if type(critic_engine_count) is not int or critic_engine_count != 1:
        raise RuntimeError("raw-token client adapter requires exactly one frozen Critic inference engine")
    if config["task86"].get("source_config_sha256") != profile["source_config_sha"](manifest):
        raise RuntimeError(f"{profile['namespace']} config does not record its frozen P1 C configuration identity")
    if config["task86"].get("model_identity", {}).get("tree_sha256") != EXPECTED_MODEL_TREE_SHA256:
        raise RuntimeError("Task117 M2_POSTHOC_CANDIDATE identity mismatch in resolved config")

    count, byte_count, tree_sha = _task117_tree_identity(project_root, task86)
    if (count, byte_count, tree_sha) != (
        int(task86["model_identity"]["file_count"]),
        int(task86["model_identity"]["bytes"]),
        EXPECTED_MODEL_TREE_SHA256,
    ):
        raise RuntimeError("live Task117 model tree identity mismatch")

    source_hashes = _verify_tree_bindings(task86)
    skyrl_root = Path(task86["pythonpath_roots"][7]).resolve(strict=True)
    skyrl_commit = _run(["git", "-C", str(skyrl_root), "rev-parse", "HEAD"])
    if skyrl_commit != EXPECTED_SKYRL_COMMIT:
        raise RuntimeError("pinned SkyRL source commit mismatch")
    patch_path = project_root / "patches/skyrl_fc591709_terminal_rlsd.patch"
    patch_sha = sha256_file(patch_path)
    if patch_sha != EXPECTED_RLSD_PATCH_SHA256:
        raise RuntimeError("Task158 production RLSD patch identity mismatch")
    if sys.version.split()[0] != EXPECTED_PYTHON:
        raise RuntimeError(f"fixed server Python must be {EXPECTED_PYTHON}; got {sys.version.split()[0]}")
    expected_python_launcher = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
    expected_python = expected_python_launcher.resolve(strict=True)
    if Path(sys.executable).absolute() != expected_python_launcher:
        raise RuntimeError("smoke must use the frozen rlsd_terminal_runtime08 venv launcher")
    if Path(sys.executable).resolve(strict=True) != expected_python:
        raise RuntimeError("smoke must run under the frozen rlsd_terminal_runtime08 Python 3.12.14")

    runtime_imports = _verify_runtime_import_origins(task86)

    return {
        "subset_sha256": task86["training_parquet_sha256"],
        "subset_rows": budget_audit["prompt_rows"],
        "subset_ordered_task_ids": budget_audit["ordered_task_ids"],
        "training_budget": budget_audit,
        "model": {
            "path": task86["model_path"],
            "file_count": count,
            "bytes": byte_count,
            "tree_sha256": tree_sha,
            "provenance_label": task86["model_identity"]["provenance_label"],
        },
        "source_sha256": source_hashes,
        "skyrl_commit": skyrl_commit,
        "runtime_imports": runtime_imports,
        "rlsd_patch_sha256": patch_sha,
        "python": sys.version.split()[0],
        "python_executable": str(expected_python),
        "python_launcher": os.path.abspath(sys.executable),
        "python_prefix": sys.prefix,
        "model_weights_loaded": False,
    }


def _task117_tree_identity(project_root: Path, task86: Mapping[str, Any]) -> tuple[int, int, str]:
    sys.path.insert(0, str(project_root / "src"))
    from terminal_rlsd.task86_wiring import task117_model_tree_identity

    return task117_model_tree_identity(Path(task86["model_path"]).resolve(strict=True))


def _sampled_turn_action_probe(
    *,
    config: dict[str, Any],
    project_root: Path,
    tokenizer: Any,
    template: str,
    template_override: Mapping[str, Any],
    generator_cls: Any | None = None,
) -> dict[str, Any]:
    """Validate P2R's per-Turn sampling targets through the production packer.

    The legacy continuous-response probe below intentionally binds assistant
    spans reconstructed from a normalized conversation. That is not the
    Task86 sampled-turn contract: TermiGen stores a parsed command in later
    History, while the Actor target remains the original wrapped completion.
    For sampled-turn configs, prove the exact request/target pair and the
    production turn packer's position receipt instead.
    """
    import copy

    task86 = config["task86"]
    sys.path.insert(0, str(project_root / "src"))
    sys.path.insert(0, str(project_root / "scripts"))
    from terminal_rlsd.task86_turnwise import (
        SYNTHETIC_SAMPLED_TOKEN_SOURCE,
        build_turn_position_receipt,
        generation_prompt_token_ids,
        make_turn_record,
        pack_turnwise_examples,
        token_ids_sha256,
        validate_decoded_action_binding,
        validate_turn_sampling_binding,
    )
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE, extract_terminal_action
    from terminal_rlsd.task159_smoke import _flat_ids

    if generator_cls is None:
        from skyrl_train.generators.skyrl_gym_generator import SkyRLGymGenerator

        generator_cls = SkyRLGymGenerator

    generator = generator_cls.__new__(generator_cls)
    generator.tokenizer = tokenizer
    generator.custom_chat_template = template
    history = [
        {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE},
        {"role": "user", "content": "Synthetic two-turn sampled-action alignment fixture."},
    ]
    raw_actions = ("<command>ls -la</command>", "<command>pwd</command>")
    observations = (
        [{"role": "user", "content": "synthetic observation after ls"}],
        [{"role": "user", "content": "synthetic observation after pwd"}],
    )
    episode_id = "task159-p2r-e1-preflight-episode"
    task_id = "task159-p2r-e1-synthetic-only"
    turn_records: list[dict[str, Any]] = []
    request_ids_by_turn: list[list[int]] = []
    sampled_ids_by_turn: list[list[int]] = []
    parsed_actions: list[str] = []

    for turn_index, (raw_action, turn_observations) in enumerate(zip(raw_actions, observations)):
        sampling_messages = copy.deepcopy(history)
        request_ids = generation_prompt_token_ids(tokenizer, sampling_messages)
        sampled_ids = _flat_ids(tokenizer(raw_action, add_special_tokens=False)["input_ids"])
        decoded_action = tokenizer.decode(
            sampled_ids,
            skip_special_tokens=True,
            clean_up_tokenization_spaces=False,
        )
        if decoded_action != raw_action:
            raise RuntimeError("synthetic sampled Action IDs do not decode to the original parser input")
        parsed = extract_terminal_action(decoded_action)
        if parsed.get("type") != "command" or not parsed.get("command"):
            raise RuntimeError("synthetic sampled Action failed the production TermiGen parser")
        parsed_actions.append(str(parsed["command"]))

        turn = make_turn_record(
            episode_id=episode_id,
            task_id=task_id,
            turn_index=turn_index,
            sampling_prompt_messages=sampling_messages,
            sampling_prompt_token_ids=request_ids,
            sampled_action_token_ids=sampled_ids,
            sampled_token_source=SYNTHETIC_SAMPLED_TOKEN_SOURCE,
            generated_action=decoded_action,
            environment_action=str(parsed["command"]),
            observations=turn_observations,
            stop_reason="stop",
            step_reward=0.0,
            returncode=0,
        )
        validate_turn_sampling_binding(
            turn,
            request_prompt_token_ids=request_ids,
            engine_response_token_ids=sampled_ids,
        )
        validate_decoded_action_binding(
            turn,
            tokenizer=tokenizer,
            generated_action=decoded_action,
        )
        turn_records.append(turn)
        request_ids_by_turn.append(request_ids)
        sampled_ids_by_turn.append(sampled_ids)

        # Match the pinned SkyRL history transition used after each TermiGen
        # step. The next inference request is tokenized from this normalized
        # History, never reconstructed by concatenating sampled Action IDs.
        history_input_ids = _flat_ids(
            tokenizer.apply_chat_template(history, add_generation_prompt=False, tokenize=True)
        )
        history, _, _, _ = generator._update_engine_input_chat_history(
            history,
            len(history),
            [],
            history_input_ids,
            str(parsed["command"]),
            turn_observations,
        )

    if parsed_actions != ["ls -la", "pwd"]:
        raise RuntimeError("TermiGen did not preserve the expected normalized History actions")
    if turn_records[0]["sampled_action_token_ids"] == _flat_ids(
        tokenizer(parsed_actions[0], add_special_tokens=False)["input_ids"]
    ):
        raise RuntimeError("fixture failed to distinguish raw sampled Action IDs from normalized command IDs")

    # Exercise the production packer and its identity-bearing position receipt.
    episode = {
        "rollout_id": episode_id,
        "task_id": task_id,
        "group_id": task_id,
        "seed": 17,
        "reward": 0.0,
        "turns": turn_records,
    }
    pad_token_id = tokenizer.pad_token_id
    if pad_token_id is None:
        pad_token_id = tokenizer.eos_token_id
    if type(pad_token_id) is not int:
        raise RuntimeError("Task117 tokenizer has no integer PAD or EOS ID for turnwise packing")
    packed = pack_turnwise_examples([episode], pad_token_id=pad_token_id)
    position_receipt = build_turn_position_receipt([episode], packed)
    if packed["episode_turn_ranges"] != [(0, 2)] or position_receipt["valid_turn_count"] != 2:
        raise RuntimeError("production turnwise packer changed Episode/Turn grouping")

    for row_index, turn in enumerate(turn_records):
        prompt_start, prompt_end = packed["position_spans"][row_index]["prompt_token_positions"]
        target_start, target_end = packed["position_spans"][row_index]["action_target_positions"]
        prompt_ids = turn["sampling_prompt_token_ids"]
        target_ids = turn["sampled_action_token_ids"]
        response_length = packed["response_lengths"][row_index]
        response_row = packed["response_ids"][row_index]
        loss_mask = packed["loss_mask"][row_index]
        if packed["sequences"][row_index][prompt_start:prompt_end] != prompt_ids:
            raise RuntimeError(f"turn {row_index} Actor prompt positions differ from the exact sampled prompt IDs")
        if packed["sequences"][row_index][target_start:target_end] != target_ids:
            raise RuntimeError(f"turn {row_index} Actor target positions differ from original sampled Action IDs")
        if response_length != len(target_ids) or response_row[:response_length] != target_ids:
            raise RuntimeError(f"turn {row_index} packed response IDs differ from the sampled completion")
        if loss_mask != [1] * response_length + [0] * (len(loss_mask) - response_length):
            raise RuntimeError(f"turn {row_index} Actor loss mask includes non-Action or padding positions")
        if position_receipt["turns"][row_index]["target_token_ids_sha256"] != token_ids_sha256(target_ids):
            raise RuntimeError(f"turn {row_index} position receipt is not bound to the sampled Action IDs")

    # Fail closed if a parser-normalized command is substituted for the raw
    # sample or if the second turn's actual sampling prompt is altered.
    try:
        validate_turn_sampling_binding(
            turn_records[0],
            request_prompt_token_ids=request_ids_by_turn[0],
            engine_response_token_ids=_flat_ids(tokenizer(parsed_actions[0], add_special_tokens=False)["input_ids"]),
        )
    except ValueError:
        normalized_command_substitution_rejected = True
    else:
        raise RuntimeError("turnwise binding accepted parser-normalized command IDs as sampled targets")
    wrong_prompt = list(request_ids_by_turn[1])
    wrong_prompt[-1] = wrong_prompt[-1] + 1
    try:
        validate_turn_sampling_binding(
            turn_records[1],
            request_prompt_token_ids=wrong_prompt,
            engine_response_token_ids=sampled_ids_by_turn[1],
        )
    except ValueError:
        wrong_second_turn_prompt_rejected = True
    else:
        raise RuntimeError("turnwise binding accepted a mismatched second-turn sampling prompt")

    return {
        "status": "TASK159_P2R_E1_SAMPLED_TURN_ACTION_MASK_PASS",
        "turn_representation_schema": task86.get("turn_representation_schema"),
        "tokenizer_path": str(Path(task86["model_path"]).resolve(strict=True)),
        "chat_template_sha256": hashlib.sha256(template.encode("utf-8")).hexdigest(),
        "template_override": dict(template_override),
        "tokenizer_only": True,
        "model_weights_loaded": False,
        "synthetic_turn_count": 2,
        "sampling_prompt_token_counts": [len(ids) for ids in request_ids_by_turn],
        "sampling_prompt_token_ids_sha256": [token_ids_sha256(ids) for ids in request_ids_by_turn],
        "sampled_action_token_counts": [len(ids) for ids in sampled_ids_by_turn],
        "sampled_action_token_ids_sha256": [token_ids_sha256(ids) for ids in sampled_ids_by_turn],
        "normalized_history_actions_differ_from_raw_sampled_targets": True,
        "episode_turn_ranges": [list(value) for value in packed["episode_turn_ranges"]],
        "action_loss_token_count": int(position_receipt["action_loss_token_count"]),
        "non_action_target_token_count": int(position_receipt["non_action_target_token_count"]),
        "actor_position_receipt_schema": position_receipt["schema"],
        "actor_prompt_target_positions_exact": True,
        "observation_and_template_tokens_outside_actor_targets": True,
        "normalized_command_substitution_rejected": normalized_command_substitution_rejected,
        "mismatched_turn2_prompt_rejected": wrong_second_turn_prompt_rejected,
    }


def _action_mask_probe(config: dict[str, Any], project_root: Path) -> dict[str, Any]:
    import copy

    from transformers import AutoTokenizer

    task86 = config["task86"]
    python_roots = [Path(value).resolve(strict=True) for value in task86["pythonpath_roots"]]
    for root in reversed(python_roots):
        sys.path.insert(0, str(root))
    sys.path.insert(0, str(project_root / "src"))
    sys.path.insert(0, str(project_root / "scripts"))
    from turn_credit_pilot_train import _install_task86_model_template_override
    from terminal_rlsd.task159_smoke import _flat_ids, encode_task86_action_response, token_ids_sha256
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE, extract_terminal_action
    from skyrl_train.generators import utils as skyrl_generator_utils

    override = _install_task86_model_template_override(task86)
    model_path = str(Path(task86["model_path"]).resolve(strict=True))
    tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True, trust_remote_code=True)
    # The Task86 override replaces this selector in the source module. Read it
    # after installation rather than retaining a stale imported function.
    template = skyrl_generator_utils.get_custom_chat_template(model_path)
    if not isinstance(template, str) or "{% generation" not in template:
        raise RuntimeError("Task86 patched tokenizer selector did not return a generation-aware template")
    if task86.get("turn_representation_schema") == "task86_sampled_turn_v1":
        return _sampled_turn_action_probe(
            config=config,
            project_root=project_root,
            tokenizer=tokenizer,
            template=template,
            template_override=override,
        )
    prompt = [
        {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE},
        {"role": "user", "content": "Synthetic tokenizer-only smoke prompt; do not execute."},
    ]
    history = copy.deepcopy(prompt)
    initial_ids = _flat_ids(
        tokenizer.apply_chat_template(history, add_generation_prompt=False, tokenize=True)
    )
    synthetic_sampled_ids = []
    for action, observation in (
        ("<command>printf synthetic-smoke</command>", "synthetic observation one"),
        ("<command>printf synthetic-finish</command>", "synthetic observation two"),
    ):
        # Mirror the production generator: retain the original sampled IDs,
        # but append the environment's postprocessed command to chat history.
        # This intentionally detects parser normalization that breaks the
        # sampled-token-to-actor-mask identity.
        synthetic_sampled_ids.append(
            _flat_ids(tokenizer(action, add_special_tokens=False)["input_ids"])
        )
        parsed_action = extract_terminal_action(action)
        if parsed_action.get("type") != "command" or not parsed_action.get("command"):
            raise RuntimeError("synthetic Task86 action did not pass the production parser")
        history.extend(
            [
                {"role": "assistant", "content": parsed_action["command"]},
                {"role": "user", "content": observation},
            ]
        )
        # This is the pinned SkyRL generator's custom-template branch: it
        # rebuilds the accumulated chat history with the tokenizer default.
        live_history_ids = _flat_ids(
            tokenizer.apply_chat_template(history, add_generation_prompt=False, tokenize=True)
        )
    response_messages = history[len(prompt) :]
    actual_suffix = live_history_ids[len(initial_ids) :]
    try:
        response_ids, loss_mask = encode_task86_action_response(
            tokenizer,
            response_messages,
            custom_chat_template=template,
            use_conversation_multi_turn=True,
            actual_response_ids=actual_suffix,
            sampled_action_token_ids=synthetic_sampled_ids,
            expected_action_message_count=2,
            max_response_tokens=max(1, len(actual_suffix)),
        )
    except ValueError as exc:
        if "differs from the original sampled vLLM token IDs" in str(exc):
            raise RuntimeError(
                "Task86 production postprocessed_action history cannot be bound to the original sampled vLLM token IDs"
            ) from exc
        raise
    if response_ids != actual_suffix or len(loss_mask) != len(actual_suffix):
        raise RuntimeError("Task86 action-mask preflight did not reproduce the live generation suffix")
    if any(value not in (0, 1) for value in loss_mask) or not any(loss_mask) or not any(value == 0 for value in loss_mask):
        raise RuntimeError("Task86 action/observation mask is not binary and role-separated")
    from terminal_rlsd.task159_smoke import _mask_runs

    spans = _mask_runs(loss_mask)
    if len(spans) != 2:
        raise RuntimeError("Task86 mask does not contain exactly one action span for each synthetic turn")
    observed_action_spans = [response_ids[start:end] for start, end in spans]
    if observed_action_spans != synthetic_sampled_ids:
        raise RuntimeError("Task86 tokenizer mask does not bind synthetic sampled action IDs to exact spans")
    im_end_id = tokenizer.convert_tokens_to_ids("<|im_end|>")
    if type(im_end_id) is not int or tokenizer.eos_token_id != im_end_id:
        raise RuntimeError("Task86 tokenizer does not bind <|im_end|> to its frozen EOS token ID")
    excluded_template_terminators = sum(
        end < len(response_ids) and response_ids[end] == im_end_id
        for _, end in spans
    )
    if excluded_template_terminators != len(spans):
        raise RuntimeError("Task86 action mask did not exclude exactly one template-added <|im_end|> per turn")
    return {
        "status": "TASK159_P2_LIVE_TOKENIZER_ACTION_MASK_PASS",
        "tokenizer_path": model_path,
        "template_sha256": hashlib.sha256(template.encode("utf-8")).hexdigest(),
        "template_override": override,
        "tokenizer_only": True,
        "model_weights_loaded": False,
        "synthetic_action_message_count": 2,
        "response_token_count": len(response_ids),
        "action_mask_token_count": sum(loss_mask),
        "excluded_observation_and_template_token_count": len(loss_mask) - sum(loss_mask),
        "action_mask_spans": spans,
        "response_ids_match_live_generator_suffix": True,
        "action_spans_match_synthetic_sampled_ids": True,
        "template_added_im_end_tokens_excluded_from_action_loss": excluded_template_terminators,
        "synthetic_sampled_action_token_id_sha256": [
            token_ids_sha256(values) for values in synthetic_sampled_ids
        ],
        "assistant_mask_is_not_all_ones": True,
        "assistant_mask_is_not_all_zeros": True,
    }


def preflight(*, config_path: Path, manifest_path: Path, expected_commit: str) -> dict[str, Any]:
    if platform.node().split(".")[0] != EXPECTED_HOST:
        raise RuntimeError(f"must run on the authorized Linux server {EXPECTED_HOST}")
    config_path = config_path.resolve(strict=True)
    manifest_path = manifest_path.resolve(strict=True)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    profile = _runtime_profile(config, manifest)
    config_sha = sha256_file(config_path)
    if config_sha != manifest.get(profile["config_sha_field"]):
        raise RuntimeError("resolved smoke config SHA differs from its artifact manifest")
    if config["task86"]["smoke_budget"]["run_id"] != profile["run_id"]:
        raise RuntimeError(f"{profile['namespace']} run ID differs from its frozen one-shot identity")
    if config["task86"].get("execution_commit") != expected_commit:
        raise RuntimeError("resolved config execution_commit differs from the clean checkout")
    if config["task86"]["project_root"] != str(Path(__file__).resolve().parents[1]):
        raise RuntimeError("config project root does not match the executing checkout")
    project_root = Path(config["task86"]["project_root"]).resolve(strict=True)
    code = _verify_git(project_root, expected_commit)
    if manifest.get("execution_commit") != expected_commit:
        raise RuntimeError("preclaim artifact manifest is not bound to this execution commit")

    task86 = config["task86"]
    runtime = task86["smoke_runtime"]
    if (
        Path(runtime["run_root"]) != profile["run_root"]
        or Path(runtime["ipc_parent"]) != profile["ipc_parent"]
        or Path(runtime["tmp_parent"]) != profile["tmp_parent"]
        or Path(runtime["apptainer_helper_root"]) != EXPECTED_HELPER_ROOT
        or list(runtime.get("gpu_ids", ())) != list(range(8))
    ):
        raise RuntimeError(f"{profile['namespace']} runtime paths or 8x4090 allocation differ from its frozen identity")
    paths = {
        "run_root": Path(runtime["run_root"]),
        "ipc_parent": Path(runtime["ipc_parent"]),
        "tmp_parent": Path(runtime["tmp_parent"]),
    }
    if runtime["ray_temp_dir"] != str(paths["ipc_parent"] / "ray"):
        raise RuntimeError("Ray temp path differs from the frozen short IPC root")
    ipc_audit = validate_short_ipc_plan(paths["ipc_parent"])
    run_parent = paths["run_root"].parent
    if run_parent.is_symlink():
        raise RuntimeError(f"{profile['namespace']} run-root parent must not be a symlink")
    if run_parent.exists():
        audit_private_runtime_directory(run_parent)
    if profile["short_path_root"].exists() or profile["short_path_root"].is_symlink():
        raise RuntimeError(f"{profile['namespace']} short-path namespace already exists; refusing reuse")
    for label, path in paths.items():
        if path.exists() or path.is_symlink():
            raise RuntimeError(f"{profile['namespace']} {label} already exists; refusing to reuse one-shot paths")
    for marker in (
        Path(runtime.get("claim_path", paths["run_root"] / profile["claim_name"])),
        Path(runtime.get("consumption_marker", paths["run_root"] / profile["consumption_name"])),
        Path(runtime.get("run_started_path", paths["run_root"] / "RUN_STARTED.json")),
    ):
        if marker.exists() or marker.is_symlink():
            raise RuntimeError(f"{profile['namespace']} one-shot marker already exists")

    helper_input = Path(runtime["apptainer_helper_root"])
    if helper_input.is_symlink():
        raise RuntimeError("Apptainer helper root must not be a symlink")
    helper_root = helper_input.resolve(strict=True)
    for relative in ("bin/apptainer", "utils/bin", "utils/lib"):
        path = helper_root / relative
        if path.is_symlink() or not path.exists():
            raise RuntimeError(f"frozen Apptainer helper component is missing or symlinked: {relative}")
    if not os.access(helper_root / "bin/apptainer", os.X_OK):
        raise RuntimeError("frozen Apptainer helper is not executable")
    worker_env = build_task86_smoke_worker_env(
        base_env=os.environ,
        pythonpath_roots=task86["pythonpath_roots"],
        helper_root=helper_root,
        ipc_parent=paths["ipc_parent"],
        tmp_parent=paths["tmp_parent"],
        run_root=paths["run_root"],
        gpu_ids=runtime["gpu_ids"],
    )

    apptainer_env = os.environ.copy()
    apptainer_env.update(worker_env)
    apptainer_probe = subprocess.run(
        ["apptainer", "--version"],
        check=True,
        text=True,
        capture_output=True,
        timeout=15,
        env=apptainer_env,
    )
    observed_apptainer_version = apptainer_probe.stdout.strip()
    if observed_apptainer_version != EXPECTED_APPTAINER_VERSION:
        raise RuntimeError(
            "Task159-P2 helper PATH/LD_LIBRARY_PATH resolved an unexpected Apptainer version: "
            f"{observed_apptainer_version!r}"
        )

    inputs = _verify_inputs(config, manifest, project_root)
    gpu = _gpu_snapshot()
    processes = _process_snapshot()
    resources = _resource_snapshot()
    mask = _action_mask_probe(config, project_root)

    # Validate the exact resolved config through the pinned SkyRL validator;
    # this imports the stack but does not initialize Ray or load any model.
    sys.path[:0] = [str(Path(path)) for path in task86["pythonpath_roots"]]
    os.chdir(Path(task86["pythonpath_roots"][2]).resolve(strict=True))
    from omegaconf import OmegaConf
    from skyrl_train.utils import validate_cfg

    validate_cfg(OmegaConf.create(config))
    from terminal_rlsd.task159_vllm_capture import install_task159_vllm_token_capture

    token_capture = install_task159_vllm_token_capture()
    if token_capture.get("status") != "TASK159_P2_RAW_TOKEN_CAPTURE_INSTALLED":
        raise RuntimeError("Task159-P2 raw sampled-token capture installation failed")
    if token_capture.get("ray_initialized") is not False:
        raise RuntimeError("Task159-P2 preflight unexpectedly initialized Ray while installing token capture")
    result = {
        "schema": profile["preflight_schema"],
        "status": "PRECLAIM_PASS",
        "run_id": profile["run_id"],
        "host": platform.node(),
        "execution_commit": expected_commit,
        "resolved_config_path": str(config_path),
        "resolved_config_sha256": config_sha,
        "preclaim_manifest_sha256": sha256_file(manifest_path),
        "code_identity": code,
        "input_identity": inputs,
        "tokenizer_action_mask": mask,
        "skyrl_validate_cfg": "PASS; no Ray initialization or model load",
        "raw_vllm_token_capture": token_capture,
        "short_ipc": ipc_audit,
        "runtime_paths_absent": {label: True for label in paths},
        "worker_environment_contract": {
            "ray_tmpdir": worker_env["RAY_TMPDIR"],
            "vllm_rpc_base_path": worker_env["VLLM_RPC_BASE_PATH"],
            "helper_path_prefix": str(helper_root),
            "ld_library_helper_path": str(helper_root / "utils/lib"),
            "cuda_visible_devices_forwarded_to_workers": False,
        },
        "apptainer_binary_probe": {
            "status": "PASS",
            "version": observed_apptainer_version,
            "binary": worker_env["PATH"].split(os.pathsep)[0] + "/apptainer",
            "loaded_with_frozen_helper_library_path": True,
        },
        "gpu": gpu,
        "processes": processes,
        "resources": resources,
        "model_loaded": False,
        "ray_started": False,
        "claim_created": False,
        "one_shot_consumed": False,
    }
    return result


def _create_private_directory(path: Path, created: list[Path]) -> None:
    if path.is_symlink() or path.exists():
        raise FileExistsError(f"refusing to reuse Task159-P2 runtime directory: {path}")
    path.mkdir(mode=0o700, parents=False)
    path.chmod(0o700)
    audit_private_runtime_directory(path)
    created.append(path)


def _remove_only_new_empty_directories(created: list[Path]) -> None:
    for path in reversed(created):
        try:
            if path.is_dir() and not path.is_symlink():
                path.rmdir()
        except OSError:
            # Never remove non-empty content; preserve it for diagnosis.
            pass


def _critic_event_contract(
    events: list[dict[str, Any]],
    *,
    run_id: str,
    execution_commit: str,
    expected_trajectory_ids: list[str],
) -> dict[str, Any]:
    allowed = {"STARTED", "COMPLETED"}
    if any(
        event.get("schema") != "task159_p2_critic_request_v1"
        or event.get("run_id") != run_id
        or event.get("execution_commit") != execution_commit
        or event.get("status") not in allowed
        for event in events
    ):
        return {"pass": False, "requested": 0, "returned": 0, "trajectory_count": 0}
    started = [event for event in events if event["status"] == "STARTED"]
    completed = [event for event in events if event["status"] == "COMPLETED"]

    def identities(rows: list[dict[str, Any]], *, completed_phase: bool) -> list[str] | None:
        flattened = []
        for event in rows:
            ids = event.get("trajectory_ids")
            count_key = "returned_trajectory_count" if completed_phase else "requested_trajectory_count"
            count = event.get(count_key)
            if (
                not isinstance(ids, list)
                or any(not isinstance(item, str) or not item for item in ids)
                or type(count) is not int
                or count != len(ids)
            ):
                return None
            flattened.extend(ids)
        return flattened

    started_ids = identities(started, completed_phase=False)
    completed_ids = identities(completed, completed_phase=True)
    expected_ids = [f"critic-{rollout_id}" for rollout_id in expected_trajectory_ids]
    pairing_pass = (
        started_ids is not None
        and completed_ids is not None
        and len(expected_ids) == 16
        and len(set(expected_ids)) == 16
        and sorted(started_ids) == sorted(expected_ids)
        and sorted(completed_ids) == sorted(expected_ids)
        and len(started) == len(completed)
    )
    requested = sum(event.get("requested_trajectory_count", 0) for event in started)
    returned = sum(event.get("returned_trajectory_count", 0) for event in completed)
    return {
        "pass": pairing_pass,
        "requested": requested,
        "returned": returned,
        "trajectory_count": len(started_ids) if started_ids is not None else 0,
        "started_event_count": len(started),
        "completed_event_count": len(completed),
    }


def _sampled_action_token_binding(rows: list[dict[str, Any]]) -> dict[str, Any]:
    matched = 0
    passed = True
    for row in rows:
        metadata = row.get("metadata", {})
        hashes = metadata.get("sampled_action_token_id_sha256")
        counts = metadata.get("sampled_action_token_counts")
        turns = row.get("turns", [])
        if (
            not isinstance(hashes, list)
            or not isinstance(counts, list)
            or not isinstance(turns, list)
            or len(hashes) != len(counts)
            or len(hashes) != len(turns)
        ):
            passed = False
            continue
        for index, turn in enumerate(turns):
            ids = turn.get("action_token_ids") if isinstance(turn, dict) else None
            if (
                not isinstance(hashes[index], str)
                or not re.fullmatch(r"[0-9a-f]{64}", hashes[index])
                or type(counts[index]) is not int
                or not isinstance(ids, list)
            ):
                passed = False
                continue
            try:
                observed_hash = token_ids_sha256(ids)
            except (TypeError, ValueError):
                passed = False
                continue
            matched += 1
            if observed_hash != hashes[index] or len(ids) != counts[index]:
                passed = False
    return {"pass": passed and matched > 0, "verified_turn_count": matched}


def _turn_credit_audit(
    provenance_rows: list[dict[str, Any]], diagnostics: list[dict[str, Any]]
) -> dict[str, Any]:
    expected = {
        (str(row.get("rollout_id", "")), int(turn.get("turn_index", -1)))
        for row in provenance_rows
        for turn in row.get("turns", [])
    }
    records = [
        turn_record
        for update in diagnostics
        for turn_record in update.get("turn_credit_records", [])
        if isinstance(turn_record, dict)
    ]
    observed = [
        (str(item.get("rollout_id", "")), item.get("turn_index"))
        for item in records
    ]
    valid_values = all(
        type(item.get("turn_index")) is int
        and type(item.get("action_token_count")) is int
        and item.get("action_token_count", 0) > 0
        and type(item.get("episode_advantage")) in (int, float)
        and type(item.get("turn_advantage")) in (int, float)
        and math.isfinite(float(item.get("episode_advantage")))
        and math.isfinite(float(item.get("turn_advantage")))
        and (
            item.get("critic_score") is None
            or (type(item.get("critic_score")) in (int, float) and math.isfinite(float(item["critic_score"])))
        )
        for item in records
    )
    changed = sum(
        int(item["action_token_count"])
        for item in records
        if type(item.get("action_token_count")) is int
        and type(item.get("episode_advantage")) in (int, float)
        and type(item.get("turn_advantage")) in (int, float)
        and abs(float(item["episode_advantage"]) - float(item["turn_advantage"])) > 1e-8
    )
    total_action_tokens = sum(
        int(item["action_token_count"])
        for item in records
        if type(item.get("action_token_count")) is int
    )
    return {
        "pass": (
            bool(expected)
            and len(records) == len(expected)
            and len(set(observed)) == len(expected)
            and set(observed) == expected
            and valid_values
            and total_action_tokens > 0
        ),
        "turn_record_count": len(records),
        "expected_turn_count": len(expected),
        "changed_action_token_fraction": changed / max(1, total_action_tokens),
        "total_action_tokens": total_action_tokens,
    }


def _actor_loss_mask_audit(rows: list[dict[str, Any]]) -> dict[str, Any]:
    checked = 0
    action_tokens = 0
    excluded_tokens = 0
    passed = bool(rows)
    for row in rows:
        response_ids = row.get("response_token_ids")
        loss_mask = row.get("loss_mask")
        turns = row.get("turns")
        if (
            not isinstance(response_ids, list)
            or not isinstance(loss_mask, list)
            or not isinstance(turns, list)
            or len(response_ids) != len(loss_mask)
            or not response_ids
            or any(type(value) is not int or value not in (0, 1) for value in loss_mask)
        ):
            passed = False
            continue
        expected = [0] * len(loss_mask)
        intervals = []
        for turn in turns:
            start = turn.get("action_start")
            end = turn.get("action_end")
            if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(loss_mask):
                passed = False
                continue
            intervals.append((start, end))
            for index in range(start, end):
                if expected[index] != 0:
                    passed = False
                expected[index] = 1
        if sorted(intervals) != intervals or expected != loss_mask:
            passed = False
        if sum(loss_mask) == 0 or sum(loss_mask) == len(loss_mask):
            passed = False
        action_tokens += sum(loss_mask)
        excluded_tokens += len(loss_mask) - sum(loss_mask)
        checked += 1
    return {
        "pass": passed and checked == len(rows) and action_tokens > 0 and excluded_tokens > 0,
        "rollout_count": checked,
        "action_tokens": action_tokens,
        "excluded_tokens": excluded_tokens,
    }


def _rlsd_rank_metric_audit(
    rank_summaries: list[dict[str, Any]], *, run_id: str, execution_commit: str
) -> dict[str, Any]:
    metric_names = (
        "terminal_rlsd/teacher_forward_time",
        "terminal_rlsd/delta_abs_mean",
        "terminal_rlsd/delta_nonzero_ratio",
        "terminal_rlsd/effective_weight_changed_ratio",
        "terminal_rlsd/effective_advantage_changed_ratio",
        "terminal_rlsd/action_token_ratio",
        "policy_update_steps",
    )
    per_rank = []
    for summary in rank_summaries:
        metrics = summary.get("rlsd_activation_metrics")
        if (
            summary.get("run_id") != run_id
            or summary.get("execution_commit") != execution_commit
            or not isinstance(metrics, dict)
        ):
            return {"pass": False, "per_rank": []}
        values = {name: metrics.get(name) for name in metric_names}
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value))
            for value in values.values()
        ):
            return {"pass": False, "per_rank": []}
        if any(float(values[name]) <= 0 for name in metric_names[:-2]):
            return {"pass": False, "per_rank": []}
        if not 0 < float(values["terminal_rlsd/action_token_ratio"]) < 1:
            return {"pass": False, "per_rank": []}
        if abs(float(values["policy_update_steps"]) - 1) > 1e-8:
            return {"pass": False, "per_rank": []}
        rank = summary.get("rank")
        if type(rank) is not int:
            return {"pass": False, "per_rank": []}
        per_rank.append({"rank": rank, **{key: float(value) for key, value in values.items()}})
    ranks = [item["rank"] for item in per_rank]
    return {"pass": len(per_rank) == 4 and sorted(ranks) == [0, 1, 2, 3], "per_rank": per_rank}


def _optimizer_step_event_audit(
    events: list[dict[str, Any]], *, run_id: str, execution_commit: str
) -> dict[str, Any]:
    expected_ranks = set(range(4))
    paired: dict[int, dict[str, dict[str, Any]]] = {}
    for event in events:
        rank = event.get("rank")
        status = event.get("status")
        if (
            event.get("schema") != "task159_p2_optimizer_step_event_v1"
            or event.get("run_id") != run_id
            or event.get("execution_commit") != execution_commit
            or type(rank) is not int
            or rank not in expected_ranks
            or status not in ("STARTED", "COMPLETED")
            or event.get("attempt") != 1
        ):
            return {"pass": False, "rank_pairs": {}}
        rank_events = paired.setdefault(rank, {})
        if status in rank_events:
            return {"pass": False, "rank_pairs": {}}
        rank_events[status] = event
    passed = (
        set(paired) == expected_ranks
        and all(set(statuses) == {"STARTED", "COMPLETED"} for statuses in paired.values())
    )
    return {
        "pass": passed,
        "rank_pairs": {
            str(rank): sorted(statuses)
            for rank, statuses in sorted(paired.items())
        },
    }


def _p2re1_sha256(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _p2re1_read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file() or path.is_symlink():
        return []
    result = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"{path.name}:{line_number} must contain a JSON object")
        result.append(value)
    return result


def _p2re1_critic_event_audit(
    events: list[dict[str, Any]],
    *,
    run_id: str,
    execution_commit: str,
    expected_turn_counts: Mapping[str, int],
) -> dict[str, Any]:
    started_batches: dict[tuple[str, ...], dict[str, Any]] = {}
    completed_batches: dict[tuple[str, ...], dict[str, Any]] = {}
    valid = bool(events)
    for event in events:
        ids = event.get("trajectory_ids")
        status = event.get("status")
        count_key = "returned_trajectory_count" if status == "COMPLETED" else "requested_trajectory_count"
        count = event.get(count_key)
        if (
            event.get("schema") != "task159_p2_critic_request_v1"
            or event.get("run_id") != run_id
            or event.get("execution_commit") != execution_commit
            or status not in {"STARTED", "COMPLETED"}
            or not isinstance(ids, list)
            or not ids
            or any(not isinstance(item, str) or not item.startswith("critic-") for item in ids)
            or len(set(ids)) != len(ids)
            or type(count) is not int
            or count != len(ids)
            or type(event.get("turn_count")) is not int
            or event["turn_count"] <= 0
        ):
            valid = False
            continue
        rollout_ids = tuple(sorted(item.removeprefix("critic-") for item in ids))
        expected_turn_values = {expected_turn_counts.get(item) for item in rollout_ids}
        if expected_turn_values != {event["turn_count"]}:
            valid = False
        target = started_batches if status == "STARTED" else completed_batches
        if rollout_ids in target:
            valid = False
        target[rollout_ids] = event
        if status == "COMPLETED" and event.get("requested_trajectory_count") != len(ids):
            valid = False
    expected_ids = set(expected_turn_counts)
    started_ids = [item for batch in started_batches for item in batch]
    completed_ids = [item for batch in completed_batches for item in batch]
    valid = (
        valid
        and set(started_batches) == set(completed_batches)
        and sorted(started_ids) == sorted(expected_ids)
        and sorted(completed_ids) == sorted(expected_ids)
        and len(started_ids) == len(set(started_ids))
        and len(completed_ids) == len(set(completed_ids))
    )
    return {
        "pass": valid,
        "requested": len(started_ids),
        "returned": len(completed_ids),
        "started_event_count": len(started_batches),
        "completed_event_count": len(completed_batches),
    }


def _p2re1_actor_position_audit(
    receipt_root: Path,
    *,
    expected_turns: Mapping[tuple[str, str, int], Mapping[str, Any]],
    run_id: str,
    execution_commit: str,
) -> dict[str, Any]:
    receipts = []
    if receipt_root.is_dir() and not receipt_root.is_symlink():
        for path in sorted(receipt_root.glob("rank_*_global_*_local_*.json")):
            if path.is_symlink() or not path.is_file():
                return {"pass": False, "receipt_count": len(receipts), "verified_turn_count": 0}
            value = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(value, dict):
                return {"pass": False, "receipt_count": len(receipts), "verified_turn_count": 0}
            receipts.append(value)

    observed: set[tuple[str, str, int]] = set()
    ranks: set[int] = set()
    passed = len(receipts) >= 4
    for receipt in receipts:
        rank = receipt.get("rank")
        rows = receipt.get("turns")
        ranges = receipt.get("episode_turn_ranges")
        if (
            receipt.get("schema") != "task86_actor_turn_position_receipt_v1"
            or receipt.get("run_id") != run_id
            or receipt.get("execution_commit") != execution_commit
            or type(rank) is not int
            or rank not in range(4)
            or not isinstance(rows, list)
            or not isinstance(ranges, list)
            or receipt.get("valid_turn_count") != len(rows)
            or receipt.get("non_action_target_token_count") != 0
        ):
            passed = False
            continue
        ranks.add(rank)
        cursor = 0
        for item in ranges:
            if (
                not isinstance(item, list)
                or len(item) != 2
                or type(item[0]) is not int
                or type(item[1]) is not int
                or item[0] != cursor
                or item[1] <= item[0]
            ):
                passed = False
                break
            cursor = item[1]
        if not ranges or cursor != len(rows):
            passed = False

        episode_turns: dict[int, list[int]] = {}
        episode_identities: dict[int, tuple[str, str]] = {}
        action_count = 0
        for item in rows:
            if not isinstance(item, dict):
                passed = False
                continue
            episode_index = item.get("episode_index")
            turn_index = item.get("turn_index")
            episode_id = item.get("episode_id")
            task_id = item.get("task_id")
            key = (str(episode_id), str(task_id), turn_index)
            expected = expected_turns.get(key) if type(turn_index) is int else None
            target_positions = item.get("action_target_positions")
            logprob_positions = item.get("action_logprob_positions")
            target_count = item.get("target_token_count")
            if (
                type(episode_index) is not int
                or not 0 <= episode_index < len(ranges)
                or type(turn_index) is not int
                or turn_index < 0
                or not isinstance(episode_id, str)
                or not episode_id
                or not isinstance(task_id, str)
                or not task_id
                or expected is None
                or item.get("prompt_token_ids_sha256") != expected.get("prompt_sha256")
                or item.get("target_token_ids_sha256") != expected.get("action_sha256")
                or type(item.get("prompt_token_count")) is not int
                or item["prompt_token_count"] <= 0
                or type(target_count) is not int
                or target_count != expected.get("action_token_count")
                or item.get("action_loss_token_count") != target_count
                or item.get("non_action_target_token_count") != 0
                or not isinstance(target_positions, list)
                or len(target_positions) != 2
                or any(type(value) is not int for value in target_positions)
                or target_positions[0] < 1
                or target_positions[1] - target_positions[0] != target_count
                or logprob_positions != [target_positions[0] - 1, target_positions[1] - 1]
            ):
                passed = False
                continue
            observed.add(key)
            episode_turns.setdefault(episode_index, []).append(turn_index)
            identity = (episode_id, task_id)
            if episode_index in episode_identities and episode_identities[episode_index] != identity:
                passed = False
            episode_identities[episode_index] = identity
            action_count += target_count
        for episode_index, turn_range in enumerate(ranges):
            actual_indices = sorted(episode_turns.get(episode_index, []))
            if actual_indices != list(range(turn_range[1] - turn_range[0])):
                passed = False
        if receipt.get("action_loss_token_count") != action_count:
            passed = False

    passed = passed and ranks == {0, 1, 2, 3} and observed == set(expected_turns)
    return {
        "pass": passed,
        "receipt_count": len(receipts),
        "rank_ids": sorted(ranks),
        "verified_turn_count": len(observed),
        "expected_turn_count": len(expected_turns),
    }


def _audit_p2re1_run(
    *,
    run_root: Path,
    config: dict[str, Any],
    returncode: int | None,
    timed_out: bool,
    config_sha256: str,
    gpu_samples: list[dict[str, Any]],
) -> dict[str, Any]:
    """Audit the P2R sampled-Turn evidence without requiring legacy P2 spans."""
    task86 = config["task86"]
    profile = _runtime_profile(config)
    run_id = profile["run_id"]
    execution_commit = task86["execution_commit"]
    budget = task86["smoke_budget"]
    expected_task_ids = list(task86["ordered_task_ids_by_update"]["1"])
    provenance_path = Path(config["trainer"]["turn_credit"]["provenance_path"])
    evidence_root = Path(config["trainer"]["terminal_rlsd"]["evidence_dir"])
    metrics = run_root / "metrics"
    if (
        provenance_path.resolve(strict=False).parent != metrics.resolve(strict=False)
        or evidence_root.resolve(strict=False) != (metrics / "terminal_rlsd_evidence").resolve(strict=False)
        or Path(config["trainer"]["ckpt_path"]).resolve(strict=False)
        != (run_root / "checkpoints").resolve(strict=False)
        or Path(config["trainer"]["export_path"]).resolve(strict=False)
        != (run_root / "exports").resolve(strict=False)
    ):
        raise ValueError("P2R audit evidence paths must resolve within this isolated run root")
    audit_error = None
    provenance_rows: list[dict[str, Any]] = []
    diagnostics_rows: list[dict[str, Any]] = []
    turn_credit_batches: list[Any] = []
    checks: dict[str, Any] = {}

    try:
        provenance_records = _p2re1_read_jsonl(provenance_path)
        checks["provenance_present"] = bool(provenance_records)
        checks["provenance_schema"] = bool(provenance_records) and all(
            row.get("schema") == "task86_turnwise_credit_provenance_v1"
            and type(row.get("global_step")) is int
            and isinstance(row.get("diagnostics"), dict)
            and isinstance(row.get("episodes"), list)
            and isinstance(row.get("turn_credit_records"), list)
            for row in provenance_records
        )
        if not checks["provenance_schema"]:
            raise ValueError("missing or invalid task86_turnwise_credit_provenance_v1 evidence")
        global_steps = {row["global_step"] for row in provenance_records}
        checks["single_update_provenance"] = len(global_steps) == 1
        for row in provenance_records:
            diagnostics_rows.append(row["diagnostics"])
            provenance_rows.extend(row["episodes"])
            turn_credit_batches.extend(row["turn_credit_records"])
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        audit_error = {"error_type": type(exc).__name__, "error": str(exc)}
        checks.setdefault("provenance_present", provenance_path.is_file())
        checks.setdefault("provenance_schema", False)
        checks.setdefault("single_update_provenance", False)

    rollout_ids = [str(row.get("rollout_id", "")) for row in provenance_rows if isinstance(row, dict)]
    task_ids = [str(row.get("task_id", "")) for row in provenance_rows if isinstance(row, dict)]
    rewards = [row.get("terminal_reward") for row in provenance_rows if isinstance(row, dict)]
    rollout_counts = {task_id: task_ids.count(task_id) for task_id in expected_task_ids}
    expected_turns: dict[tuple[str, str, int], dict[str, Any]] = {}
    total_turn_count = 0
    total_action_tokens = 0
    generation_requests = 0
    episode_contract = (
        len(provenance_rows) == 16
        and len(expected_task_ids) == 4
        and len(set(expected_task_ids)) == 4
    )
    slots_by_task: dict[str, list[int]] = {task_id: [] for task_id in expected_task_ids}
    for episode in provenance_rows:
        if not isinstance(episode, dict):
            episode_contract = False
            continue
        task_id = episode.get("task_id")
        rollout_id = episode.get("rollout_id")
        turns = episode.get("turns")
        sampling_seeds = episode.get("rollout_sampling_seeds")
        reward = episode.get("terminal_reward")
        sample_index = episode.get("sample_index")
        rollout_slot = episode.get("rollout_slot")
        if (
            episode.get("turn_representation_schema") != "task86_sampled_turn_v1"
            or task_id not in expected_task_ids
            or not isinstance(rollout_id, str)
            or not rollout_id
            or not isinstance(turns, list)
            or not turns
            or not isinstance(sampling_seeds, list)
            or len(sampling_seeds) != len(turns)
            or any(type(seed) is not int for seed in sampling_seeds)
            or type(episode.get("seed")) is not int
            or episode.get("seed") != int(config["trainer"]["seed"])
            or episode.get("schedule_update") != 1
            or type(sample_index) is not int
            or type(rollout_slot) is not int
            or sample_index not in range(4)
            or rollout_slot not in range(4)
            or isinstance(reward, bool)
            or not isinstance(reward, (int, float))
            or not math.isfinite(float(reward))
            or not isinstance(episode.get("stop_reason"), str)
            or not episode.get("stop_reason")
        ):
            episode_contract = False
            continue
        slots_by_task[str(task_id)].append(rollout_slot)
        generation_requests += len(sampling_seeds)
        for turn_index, turn in enumerate(turns):
            total_turn_count += 1
            if not isinstance(turn, dict):
                episode_contract = False
                continue
            prompt_sha = turn.get("sampling_prompt_token_ids_sha256")
            action_sha = turn.get("sampled_action_token_ids_sha256")
            action_count = turn.get("sampled_action_token_count")
            if (
                type(turn.get("turn_index")) is not int
                or turn.get("turn_index") != turn_index
                or not _p2re1_sha256(prompt_sha)
                or not _p2re1_sha256(action_sha)
                or type(action_count) is not int
                or action_count <= 0
                or type(turn.get("action_mask_token_count")) is not int
                or turn.get("action_mask_token_count") != action_count
                or turn.get("sampled_token_source") != "task159_vllm_capture.response_token_ids"
                or turn.get("termination_token_policy") != "preserve_exact_returned_completion_ids_no_append_or_strip"
                or not isinstance(turn.get("stop_reason"), str)
                or not turn.get("stop_reason")
                or isinstance(turn.get("critic_score"), bool)
                or not isinstance(turn.get("critic_score"), (int, float))
                or not math.isfinite(float(turn["critic_score"]))
                or abs(float(turn["critic_score"])) > 1.0
            ):
                episode_contract = False
                continue
            key = (rollout_id, str(task_id), turn_index)
            if key in expected_turns:
                episode_contract = False
                continue
            expected_turns[key] = {
                "prompt_sha256": prompt_sha,
                "action_sha256": action_sha,
                "action_token_count": action_count,
            }
            total_action_tokens += action_count
        scores = episode.get("critic_scores")
        if (
            episode.get("critic_valid") is not True
            or episode.get("critic_fallback_reason") not in (None, "")
            or not isinstance(scores, list)
            or len(scores) != len(turns)
            or any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
                or abs(float(value)) > 1.0
                for value in scores
            )
            or any(
                not isinstance(turn, dict) or turn.get("critic_score") != scores[index]
                for index, turn in enumerate(turns)
            )
        ):
            episode_contract = False
    checks["episodes_and_turns"] = (
        episode_contract
        and len(set(rollout_ids)) == 16
        and rollout_counts == {task_id: 4 for task_id in expected_task_ids}
        and all(sorted(slots) == [0, 1, 2, 3] for slots in slots_by_task.values())
        and 0 < generation_requests <= int(budget["student_generation_request_upper_bound"])
        and total_turn_count == len(expected_turns)
    )

    credit_contract = len(turn_credit_batches) == len(provenance_rows) == 16
    changed_action_tokens = 0
    for episode, credit_rows in zip(provenance_rows, turn_credit_batches):
        turns = episode.get("turns", []) if isinstance(episode, dict) else []
        if not isinstance(credit_rows, list) or len(credit_rows) != len(turns):
            credit_contract = False
            continue
        for turn_index, (turn, credit) in enumerate(zip(turns, credit_rows)):
            if not isinstance(turn, dict) or not isinstance(credit, dict):
                credit_contract = False
                continue
            episode_advantage = credit.get("episode_advantage")
            turn_advantage = credit.get("turn_advantage")
            score = credit.get("critic_score")
            valid_numbers = all(
                not isinstance(value, bool)
                and isinstance(value, (int, float))
                and math.isfinite(float(value))
                for value in (episode_advantage, turn_advantage)
            )
            if score is not None:
                valid_numbers = valid_numbers and (
                    not isinstance(score, bool)
                    and isinstance(score, (int, float))
                    and math.isfinite(float(score))
                )
            if (
                credit.get("task_id") != episode.get("task_id")
                or credit.get("rollout_id") != episode.get("rollout_id")
                or type(credit.get("turn_index")) is not int
                or credit.get("turn_index") != turn_index
                or credit.get("sampled_action_token_ids_sha256") != turn.get("sampled_action_token_ids_sha256")
                or credit.get("action_token_count") != turn.get("sampled_action_token_count")
                or credit.get("critic_score") != turn.get("critic_score")
                or credit.get("critic_fallback") is not False
                or not valid_numbers
            ):
                credit_contract = False
            elif abs(float(episode_advantage) - float(turn_advantage)) > 1e-8:
                changed_action_tokens += int(credit["action_token_count"])

    diagnostics_contract = bool(diagnostics_rows) and all(
        item.get("condition") == "hierarchical"
        and item.get("episode_count") == 16
        and item.get("turn_count") == total_turn_count
        and item.get("action_token_count") == total_action_tokens
        and item.get("critic_fallback_count") == 0
        and item.get("critic_invalid_ratio") == 0.0
        and item.get("all_advantages_zero") is False
        and item.get("action_span_ownership_pass") is True
        and item.get("episode_grouping_preserved") is True
        and item.get("teacher_target_ids_equal_student") is True
        and isinstance(item.get("changed_action_token_fraction"), (int, float))
        and not isinstance(item.get("changed_action_token_fraction"), bool)
        and math.isfinite(float(item["changed_action_token_fraction"]))
        and float(item["changed_action_token_fraction"]) > 0.0
        for item in diagnostics_rows
    )
    checks["episode_turn_credit_binding"] = credit_contract and diagnostics_contract and changed_action_tokens > 0

    critic_events = _p2re1_read_jsonl(metrics / "critic_events.jsonl")
    expected_turn_counts = {
        str(row.get("rollout_id")): len(row.get("turns", []))
        for row in provenance_rows
        if isinstance(row, dict) and isinstance(row.get("rollout_id"), str)
    }
    critic_contract = _p2re1_critic_event_audit(
        critic_events,
        run_id=run_id,
        execution_commit=execution_commit,
        expected_turn_counts=expected_turn_counts,
    )
    checks["critic_events_and_responses"] = (
        checks["episodes_and_turns"]
        and critic_contract["pass"]
        and critic_contract["requested"] == 16
        and critic_contract["returned"] == 16
    )

    optimizer_root = evidence_root / "optimizer_step_events"
    rank_summaries = []
    optimizer_events = []
    if optimizer_root.is_dir() and not optimizer_root.is_symlink():
        for path in sorted(optimizer_root.glob("rank_*_summary.json")):
            if path.is_symlink() or not path.is_file():
                continue
            rank_summaries.append(json.loads(path.read_text(encoding="utf-8")))
        for path in sorted(optimizer_root.glob("rank_*_attempt_*.json")):
            if path.is_symlink() or not path.is_file():
                continue
            optimizer_events.append(json.loads(path.read_text(encoding="utf-8")))
    optimizer_event_contract = _optimizer_step_event_audit(
        optimizer_events,
        run_id=run_id,
        execution_commit=execution_commit,
    )
    summary_ranks = [item.get("rank") for item in rank_summaries if isinstance(item, dict)]
    microbatches = int(budget["expected_gradient_accumulation_steps"])
    rank_summaries_contract = (
        len(rank_summaries) == 4
        and sorted(summary_ranks) == [0, 1, 2, 3]
        and all(
            item.get("schema") == "task159_p2_optimizer_rank_summary_v1"
            and item.get("run_id") == run_id
            and item.get("execution_commit") == execution_commit
            and item.get("attempts") == item.get("completed") == item.get("policy_update_steps") == 1
            and item.get("training_microbatches") == microbatches
            and item.get("teacher_forward_calls") == microbatches
            for item in rank_summaries
        )
    )
    rlsd_contract = _rlsd_rank_metric_audit(
        rank_summaries,
        run_id=run_id,
        execution_commit=execution_commit,
    )
    actor_position_contract = _p2re1_actor_position_audit(
        evidence_root / "actor_turn_positions",
        expected_turns=expected_turns,
        run_id=run_id,
        execution_commit=execution_commit,
    )
    checks["actor_turn_positions"] = actor_position_contract["pass"]
    checks["four_policy_rank_summaries"] = rank_summaries_contract
    checks["four_optimizer_step_pairs"] = len(optimizer_events) == 8 and optimizer_event_contract["pass"]
    checks["rlsd_teacher_and_token_signal"] = rlsd_contract["pass"]

    checkpoint_root = Path(config["trainer"]["ckpt_path"])
    export_root = Path(config["trainer"]["export_path"])
    checkpoint_files = [
        path for path in checkpoint_root.rglob("*")
        if path.is_file() and not path.is_symlink() and path.stat().st_size > 0
    ] if checkpoint_root.is_dir() and not checkpoint_root.is_symlink() else []
    export_files = [
        path for path in export_root.rglob("*")
        if path.is_file() and not path.is_symlink() and path.stat().st_size > 0
    ] if export_root.is_dir() and not export_root.is_symlink() else []
    checks["checkpoint_or_export_artifact"] = bool(checkpoint_files or export_files)
    gpu_use_observed = any(
        isinstance(sample.get("compute_processes"), list) and bool(sample["compute_processes"])
        for sample in gpu_samples
    )
    checks["trainer_exit_zero"] = returncode == 0 and not timed_out
    checks["gpu_use_observed"] = gpu_use_observed
    optimizer_completed_ranks = sum(
        1 for event in optimizer_events
        if isinstance(event, dict) and event.get("status") == "COMPLETED"
    )
    successful = all(checks.values())
    critic_or_teacher_ran = bool(critic_events) or any(
        isinstance(item, dict)
        and type(item.get("teacher_forward_calls")) is int
        and item["teacher_forward_calls"] > 0
        for item in rank_summaries
    )
    effective_credit = checks.get("episode_turn_credit_binding", False) and checks.get("rlsd_teacher_and_token_signal", False)
    if successful:
        execution_state = "FULL_SUCCESS"
    elif optimizer_completed_ranks > 0:
        execution_state = "OPTIMIZER_UPDATED_POSTRUN_INCOMPLETE"
    elif critic_or_teacher_ran and not effective_credit:
        execution_state = "CREDIT_PATH_RAN_NO_EFFECTIVE_SIGNAL"
    elif provenance_rows:
        execution_state = "ROLLOUTS_PRODUCED_UPDATE_FAILED"
    else:
        execution_state = "EXECUTION_NOT_OBSERVED_OR_INCOMPLETE"

    artifacts = [
        {
            "kind": kind,
            "path": path.relative_to(root).as_posix(),
            "size_bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        for kind, root, paths in (
            ("checkpoint", checkpoint_root, checkpoint_files),
            ("export", export_root, export_files),
        )
        for path in paths
    ]
    return {
        "schema": profile["result_schema"],
        "auditor_schema": "task159_p2r_e1_postrun_audit_v1",
        "status": "SUCCESS" if successful else "FAILED",
        "execution_state": execution_state,
        "run_id": run_id,
        "execution_commit": execution_commit,
        "resolved_config_sha256": config_sha256,
        "model_identity": task86["model_identity"],
        "model_provenance": "M2_POSTHOC_CANDIDATE; not a standard completed SFT run",
        "seed": 17,
        "task_ids": expected_task_ids,
        "rollout_count": len(provenance_rows),
        "rollout_counts_by_task": rollout_counts,
        "turn_count": total_turn_count,
        "student_generation_requests": generation_requests,
        "episode_rewards": rewards,
        "critic_requested_trajectories": critic_contract["requested"],
        "critic_returned_trajectories": critic_contract["returned"],
        "critic_event_count": len(critic_events),
        "critic_event_pairing_pass": critic_contract["pass"],
        "actor_turn_position_contract": actor_position_contract,
        "hindsight_diagnostics": diagnostics_rows,
        "rlsd_rank_metrics": rlsd_contract["per_rank"],
        "optimizer_rank_summaries": rank_summaries,
        "optimizer_event_count": len(optimizer_events),
        "optimizer_completed_rank_count": optimizer_completed_ranks,
        "optimizer_event_contract": optimizer_event_contract,
        "gpu_samples": gpu_samples,
        "gpu_use_observed_during_run": gpu_use_observed,
        "checkpoint_or_export_artifacts": artifacts,
        "trainer_returncode": returncode,
        "timed_out": timed_out,
        "audit_error": audit_error,
        "checks": checks,
        "one_shot_consumed": True,
        "model_loaded": bool(rollout_ids and checks.get("episodes_and_turns", False)),
        "gpu_used": gpu_use_observed,
        "formal_evaluation": False,
    }


def _run_once(
    config_path: Path,
    manifest_path: Path,
    expected_commit: str,
    authorization_path: Path | None = None,
) -> dict[str, Any]:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    profile = _runtime_profile(config)
    config_sha = sha256_file(config_path)
    if profile["namespace"] == "TASK159_P2R_E1":
        if authorization_path is None:
            raise RuntimeError("Task159-P2R-E1 requires a separate exact-scope GPU authorization record")
        if authorization_path != P2R_E1_AUTHORIZATION_PATH or authorization_path.is_symlink():
            raise RuntimeError("Task159-P2R-E1 authorization path must be its frozen nonsymlink file")
        authorization = _validate_p2re1_gpu_authorization(
            authorization_path.resolve(strict=True),
            config=config,
            config_sha256=config_sha,
            execution_commit=expected_commit,
        )
    else:
        if authorization_path is not None:
            raise RuntimeError("legacy Task159-P2 does not accept a Task159-P2R-E1 authorization record")
        authorization = {
            "full_machine_exclusive_8x4090": True,
            "evidence": "explicit user confirmation in current conversation",
            "scope": "single Task159-P2 C-group update smoke only",
        }
    # Run every live gate again at the irreversible boundary.
    gate = preflight(config_path=config_path, manifest_path=manifest_path, expected_commit=expected_commit)
    task86 = config["task86"]
    runtime = task86["smoke_runtime"]
    run_root = Path(runtime["run_root"])
    ipc_parent = Path(runtime["ipc_parent"])
    tmp_parent = Path(runtime["tmp_parent"])
    consumption_path = Path(runtime.get("consumption_marker", run_root / profile["consumption_name"]))
    claim_path = Path(runtime.get("claim_path", run_root / profile["claim_name"]))
    run_started_path = Path(runtime.get("run_started_path", run_root / "RUN_STARTED.json"))
    result_path = Path(runtime.get("result_path", run_root / profile["result_name"]))
    created_directories: list[Path] = []
    subdirs = (
        "metrics",
        "checkpoints",
        "exports",
        "runtime",
        "cache",
        "home",
        "logs",
    )
    try:
        worker_env = build_task86_smoke_worker_env(
            base_env=os.environ,
            pythonpath_roots=task86["pythonpath_roots"],
            helper_root=runtime["apptainer_helper_root"],
            ipc_parent=ipc_parent,
            tmp_parent=tmp_parent,
            run_root=run_root,
            gpu_ids=runtime["gpu_ids"],
        )
        child_env = os.environ.copy()
        child_env.update(worker_env)
        child_env["CUDA_VISIBLE_DEVICES"] = ",".join(str(value) for value in runtime["gpu_ids"])
        skyrl_root = Path(task86["pythonpath_roots"][2]).resolve(strict=True)
        trainer_path = Path(task86["project_root"]) / "scripts/turn_credit_pilot_train.py"
        if not trainer_path.is_file() or not os.access(trainer_path, os.R_OK):
            raise RuntimeError("Task159-P2 production trainer entrypoint is missing or unreadable")
        command = [
            os.path.abspath(sys.executable),
            str(trainer_path),
            "--resolved-config",
            str(config_path.resolve(strict=True)),
        ]
        startup_check = _run_trainer_startup_check(
            command,
            cwd=skyrl_root,
            env=child_env,
            expected_config_sha256=gate["resolved_config_sha256"],
        )

        # The startup probe is deliberately before any run directory, Claim,
        # or consumption marker is created. If deterministic imports or the
        # resolved-config path fail, there is no one-shot-side effect.
        _create_private_directory(profile["short_path_root"], created_directories)
        _create_private_directory(ipc_parent, created_directories)
        _create_private_directory(tmp_parent, created_directories)
        if not run_root.parent.exists():
            _create_private_directory(run_root.parent, created_directories)
        _create_private_directory(run_root, created_directories)
        for relative in subdirs:
            _create_private_directory(run_root / relative, created_directories)

        startup_check_path = run_root / "TRAINER_STARTUP_CHECK.json"
        startup_check_file_sha = _write_json_exclusive(startup_check_path, startup_check)
        stdout_path = run_root / "logs/trainer.stdout.log"
        stderr_path = run_root / "logs/trainer.stderr.log"
        # Test the exact private log directory before the irreversible marker.
        probe_path = run_root / "logs/.preclaim_write_probe"
        with probe_path.open("xb") as probe:
            probe.write(b"task159-p2-preclaim\n")
            probe.flush()
            os.fsync(probe.fileno())
        probe_path.unlink()
    except Exception:
        _remove_only_new_empty_directories(created_directories)
        raise

    run_started_at = time.time()
    common = {
        "run_id": profile["run_id"],
        "execution_commit": expected_commit,
        "resolved_config_sha256": gate["resolved_config_sha256"],
        "preflight_result_sha256": hashlib.sha256(
            json.dumps(gate, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).hexdigest(),
        "model_tree_sha256": EXPECTED_MODEL_TREE_SHA256,
        "task86_original_parquet_sha256": EXPECTED_TASK86_PARQUET_SHA256,
        "task86_schedule_sha256": EXPECTED_TASK86_SCHEDULE_SHA256,
        "authorization": authorization,
        "trainer_startup_check_sha256": startup_check_file_sha,
        "created_at_unix": run_started_at,
    }
    # The consumption marker is the first durable claim-side effect. Any
    # failure after this point is a consumed one-shot and is never retried.
    _write_json_exclusive(
        consumption_path,
        {"schema": profile["consumption_schema"], "status": "CONSUMED_BEFORE_TRAINER_SPAWN", **common},
    )
    _write_json_exclusive(claim_path, {"schema": profile["claim_schema"], **common})
    _write_json_exclusive(
        run_started_path,
        {"schema": profile["run_started_schema"], "status": "RUN_STARTED", **common},
    )

    started = time.monotonic()
    timed_out = False
    returncode = None
    process: subprocess.Popen[str] | None = None
    gpu_samples: list[dict[str, Any]] = []
    try:
        with stdout_path.open("x", encoding="utf-8") as stdout_file, stderr_path.open("x", encoding="utf-8") as stderr_file:
            process = subprocess.Popen(
                command,
                cwd=skyrl_root,
                env=child_env,
                stdout=stdout_file,
                stderr=stderr_file,
                start_new_session=True,
                text=True,
            )
            trainer_pid = process.pid
            print(
                json.dumps(
                    {
                        "status": "TRAINER_STARTED",
                        "run_id": profile["run_id"],
                        "pid": process.pid,
                        "execution_commit": expected_commit,
                        "gpu_count": len(runtime["gpu_ids"]),
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
            next_heartbeat = time.monotonic() + 60
            next_gpu_sample = time.monotonic()
            while True:
                returncode = process.poll()
                if returncode is not None:
                    break
                now = time.monotonic()
                if now >= next_gpu_sample:
                    try:
                        gpu_samples.append({"elapsed_seconds": round(now - started, 3), **_gpu_snapshot(require_idle=False)})
                    except Exception as exc:
                        gpu_samples.append(
                            {
                                "elapsed_seconds": round(now - started, 3),
                                "snapshot_error": {"error_type": type(exc).__name__, "error": str(exc)},
                            }
                        )
                    next_gpu_sample = now + 15
                if now - started > MAX_RUNTIME_SECONDS:
                    timed_out = True
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        returncode = process.wait(timeout=60)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        returncode = process.wait(timeout=30)
                    break
                if now >= next_heartbeat:
                    print(
                        json.dumps(
                            {
                                "status": "TRAINER_RUNNING",
                                "run_id": profile["run_id"],
                                "elapsed_seconds": int(now - started),
                            },
                            sort_keys=True,
                        ),
                        flush=True,
                    )
                    next_heartbeat = now + 60
    except Exception as exc:
        returncode = None
        launch_error = {"error_type": type(exc).__name__, "error": str(exc)}
    else:
        launch_error = None

    try:
        result = audit_run(
            run_root=run_root,
            config=config,
            returncode=returncode,
            timed_out=timed_out,
            config_sha256=gate["resolved_config_sha256"],
            gpu_samples=gpu_samples,
        )
    except Exception as exc:
        result = {
            "schema": profile["result_schema"],
            "status": "FAILED",
            "run_id": profile["run_id"],
            "execution_commit": expected_commit,
            "audit_error": {"error_type": type(exc).__name__, "error": str(exc)},
            "one_shot_consumed": True,
            "formal_evaluation": False,
        }
    result["trainer_launch_error"] = launch_error
    result["preflight"] = gate
    result["trainer_startup_check"] = startup_check
    result["trainer_startup_check_sha256"] = startup_check_file_sha
    result["command"] = command
    result["trainer_pid"] = trainer_pid if process is not None else None
    result["elapsed_seconds"] = round(time.monotonic() - started, 3)
    result["run_started_at_unix"] = run_started_at
    try:
        result["gpu_after"] = _gpu_snapshot(require_idle=False)
    except Exception as exc:
        result["gpu_after"] = {"snapshot_error": {"error_type": type(exc).__name__, "error": str(exc)}}
    try:
        result["processes_after"] = _process_snapshot(require_clean=False)
    except Exception as exc:
        result["processes_after"] = {"snapshot_error": {"error_type": type(exc).__name__, "error": str(exc)}}
    try:
        result["resources_after"] = _resource_snapshot()
    except Exception as exc:
        result["resources_after"] = {"snapshot_error": {"error_type": type(exc).__name__, "error": str(exc)}}
    result["container_cleanup"] = "NOT_APPLICABLE; Task86 uses Apptainer/SIF, not Docker"
    release_checks = {
        "trainer_process_exited": process is None or process.poll() is not None,
        "no_compute_processes_after_run": not result.get("gpu_after", {}).get("compute_processes", ["snapshot-error"]),
        "no_ray_or_task86_apptainer_processes_after_run": (
            result.get("processes_after", {}).get("raylet_process_count") == 0
            and result.get("processes_after", {}).get("task86_apptainer_process_count") == 0
        ),
        "resource_reserve_maintained": result.get("resources_after", {}).get("thresholds_pass") is True,
    }
    result["release_checks"] = release_checks
    if not all(release_checks.values()):
        result["status"] = "FAILED"
    _write_json_exclusive(result_path, result)
    _write_sha256_manifest(run_root)
    print(json.dumps({"status": result["status"], "result_path": str(result_path), "one_shot_consumed": True}, sort_keys=True), flush=True)
    return result


def audit_run(
    *,
    run_root: Path,
    config: dict[str, Any],
    returncode: int | None,
    timed_out: bool,
    config_sha256: str,
    gpu_samples: list[dict[str, Any]],
) -> dict[str, Any]:
    task86 = config["task86"]
    profile = _runtime_profile(config)
    if profile["namespace"] == "TASK159_P2R_E1":
        try:
            return _audit_p2re1_run(
                run_root=run_root,
                config=config,
                returncode=returncode,
                timed_out=timed_out,
                config_sha256=config_sha256,
                gpu_samples=gpu_samples,
            )
        except Exception as exc:
            return {
                "schema": profile["result_schema"],
                "auditor_schema": "task159_p2r_e1_postrun_audit_v1",
                "status": "FAILED",
                "execution_state": "POSTRUN_AUDIT_INVALID",
                "run_id": profile["run_id"],
                "execution_commit": task86.get("execution_commit"),
                "resolved_config_sha256": config_sha256,
                "audit_error": {"error_type": type(exc).__name__, "error": str(exc)},
                "trainer_returncode": returncode,
                "timed_out": timed_out,
                "one_shot_consumed": True,
                "formal_evaluation": False,
            }
    run_id = profile["run_id"]
    budget = task86["smoke_budget"]
    metrics = run_root / "metrics"
    provenance_path = Path(config["trainer"]["turn_credit"]["provenance_path"])
    provenance_rows = []
    diagnostics = []
    if provenance_path.is_file():
        for line in provenance_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = json.loads(line)
                diagnostics.append(record.get("diagnostics", {}))
                provenance_rows.extend(record.get("trajectories", []))
    expected_task_ids = list(task86["ordered_task_ids_by_update"]["1"])
    rollout_task_ids = [str(row.get("task_id", "")) for row in provenance_rows]
    rollout_counts_by_task = {task_id: rollout_task_ids.count(task_id) for task_id in expected_task_ids}
    rewards = [float(row.get("terminal_reward", 0.0)) for row in provenance_rows]
    rollout_count = len(provenance_rows)
    student_generation_requests = sum(len(row.get("rollout_sampling_seeds", [])) for row in provenance_rows)
    critic_records = sum(
        1
        for row in provenance_rows
        if row.get("metadata", {}).get("critic_valid") is True
        and len(row.get("metadata", {}).get("critic_scores", [])) == len(row.get("turns", []))
    )
    all_critic_scores = [
        score
        for row in provenance_rows
        for score in row.get("metadata", {}).get("critic_scores", [])
    ]
    critic_event_path = metrics / "critic_events.jsonl"
    critic_events = []
    if critic_event_path.is_file():
        critic_events = [json.loads(line) for line in critic_event_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    critic_contract = _critic_event_contract(
        critic_events,
        run_id=run_id,
        execution_commit=task86["execution_commit"],
        expected_trajectory_ids=[str(row.get("rollout_id", "")) for row in provenance_rows],
    )
    critic_requested = critic_contract["requested"]
    critic_returned = critic_contract["returned"]

    step_root = metrics / "terminal_rlsd_evidence" / "optimizer_step_events"
    rank_summaries = []
    if step_root.is_dir():
        rank_summaries = [
            json.loads(path.read_text(encoding="utf-8")) for path in sorted(step_root.glob("rank_*_summary.json"))
        ]
    optimizer_events = []
    if step_root.is_dir():
        optimizer_events = [
            json.loads(path.read_text(encoding="utf-8")) for path in sorted(step_root.glob("rank_*_attempt_*.json"))
        ]

    sampled_token_audit = _sampled_action_token_binding(provenance_rows)
    actor_loss_mask_contract = _actor_loss_mask_audit(provenance_rows)
    turn_credit_contract = _turn_credit_audit(provenance_rows, diagnostics)
    rlsd_contract = _rlsd_rank_metric_audit(
        rank_summaries,
        run_id=run_id,
        execution_commit=task86["execution_commit"],
    )
    gpu_use_observed = any(
        isinstance(sample.get("compute_processes"), list) and bool(sample["compute_processes"])
        for sample in gpu_samples
    )

    files_export = []
    export_root = Path(config["trainer"]["export_path"])
    if export_root.exists():
        files_export = [path for path in export_root.rglob("*") if path.is_file()]
    checkpoint_root = Path(config["trainer"]["ckpt_path"])
    checkpoint_files = [path for path in checkpoint_root.rglob("*") if path.is_file()] if checkpoint_root.exists() else []

    optimizer_event_contract = _optimizer_step_event_audit(
        optimizer_events,
        run_id=run_id,
        execution_commit=task86["execution_commit"],
    )
    checks = {
        "trainer_exit_zero": returncode == 0 and not timed_out,
        "exactly_16_rollouts": rollout_count == 16,
        "exactly_four_rollouts_per_frozen_task": rollout_counts_by_task == {task_id: 4 for task_id in expected_task_ids},
        "only_frozen_update1_tasks": sorted(set(rollout_task_ids)) == sorted(expected_task_ids),
        "student_generation_requests_within_128": 0 < student_generation_requests <= 128,
        "all_16_critic_requests_returned": (
            critic_requested == 16
            and critic_returned == 16
            and critic_records == 16
            and critic_contract["pass"]
        ),
        "all_critic_scores_finite": bool(all_critic_scores)
        and len(all_critic_scores) == sum(len(row.get("turns", [])) for row in provenance_rows)
        and all(type(value) in (int, float) and abs(float(value)) <= 1.0 for value in all_critic_scores),
        "raw_sampled_token_ids_bound_to_actor_action_spans": sampled_token_audit["pass"],
        "actor_loss_mask_exactly_covers_action_spans_only": actor_loss_mask_contract["pass"],
        "turn_credit_records_match_every_action_span": turn_credit_contract["pass"],
        "hindsight_changed_action_credit": turn_credit_contract["pass"]
        and turn_credit_contract["changed_action_token_fraction"] > 0
        and bool(diagnostics)
        and any(float(item.get("changed_action_token_fraction", 0.0)) > 0 for item in diagnostics),
        "grpo_advantage_nonzero": bool(diagnostics)
        and all(item.get("all_advantages_zero") is False for item in diagnostics),
        "rlsd_metrics_show_real_teacher_and_token_reweighting": rlsd_contract["pass"],
        "actor_mask_has_action_and_nonaction_tokens": actor_loss_mask_contract["pass"]
        and rlsd_contract["pass"]
        and all(0 < item["terminal_rlsd/action_token_ratio"] < 1 for item in rlsd_contract["per_rank"]),
        "nonaction_tokens_excluded_from_actor_loss": actor_loss_mask_contract["pass"]
        and bool(diagnostics)
        and all(item.get("action_span_ownership_pass") is True for item in diagnostics)
        and rlsd_contract["pass"],
        "four_policy_ranks_one_optimizer_step_each": len(rank_summaries) == 4
        and {int(item.get("rank", -1)) for item in rank_summaries} == set(range(4))
        and all(
            item.get("run_id") == run_id
            and item.get("execution_commit") == task86["execution_commit"]
            and item.get("attempts") == item.get("completed") == item.get("policy_update_steps") == 1
            and item.get("training_microbatches") == budget["expected_gradient_accumulation_steps"]
            and item.get("teacher_forward_calls") == budget["expected_gradient_accumulation_steps"]
            for item in rank_summaries
        ),
        "optimizer_start_complete_event_pairs": len(optimizer_events) == 8
        and optimizer_event_contract["pass"],
        "gpu_use_observed_during_run": gpu_use_observed,
        "checkpoint_or_export_exists": bool(checkpoint_files or files_export),
    }
    qualified = all(checks.values())
    return {
        "schema": profile["result_schema"],
        "status": "SUCCESS" if qualified else "FAILED",
        "run_id": run_id,
        "execution_commit": task86["execution_commit"],
        "resolved_config_sha256": config_sha256,
        "model_identity": task86["model_identity"],
        "model_provenance": "M2_POSTHOC_CANDIDATE; not a standard completed SFT run",
        "seed": 17,
        "task_ids": expected_task_ids,
        "rollout_count": rollout_count,
        "student_generation_requests": student_generation_requests,
        "critic_requested_trajectories": critic_requested,
        "critic_returned_trajectories": critic_returned,
        "critic_valid_trajectory_records": critic_records,
        "critic_score_count": len(all_critic_scores),
        "critic_event_count": len(critic_events),
        "critic_event_pairing_pass": critic_contract["pass"],
        "rollout_counts_by_task": rollout_counts_by_task,
        "raw_sampled_action_token_turns_verified": sampled_token_audit["verified_turn_count"],
        "actor_loss_mask_contract": actor_loss_mask_contract,
        "turn_credit_contract": turn_credit_contract,
        "rlsd_rank_metrics": rlsd_contract["per_rank"],
        "gpu_samples": gpu_samples,
        "gpu_use_observed_during_run": gpu_use_observed,
        "episode_rewards": rewards,
        "hindsight_diagnostics": diagnostics,
        "rlsd": {
            "per_rank_activation_metrics": rlsd_contract["per_rank"],
            "teacher_forward_microbatches_expected": sum(
                int(item.get("training_microbatches", 0)) for item in rank_summaries
            ),
            "teacher_forward_calls_observed_by_no_grad_model_hook": sum(
                int(item.get("teacher_forward_calls", 0)) for item in rank_summaries
            ),
            "teacher_forward_contract": (
                "Task158 worker performs one no-grad Teacher forward per training microbatch; "
                "positive measured teacher_forward_time is required for every policy rank"
            ),
        },
        "optimizer_rank_summaries": rank_summaries,
        "optimizer_event_count": len(optimizer_events),
        "optimizer_event_contract": optimizer_event_contract,
        "trainer_returncode": returncode,
        "timed_out": timed_out,
        "checkpoint_files": [path.relative_to(checkpoint_root).as_posix() for path in checkpoint_files],
        "export_files": [path.relative_to(export_root).as_posix() for path in files_export],
        "checks": checks,
        "one_shot_consumed": True,
        "model_loaded": bool(checks["raw_sampled_token_ids_bound_to_actor_action_spans"] and rollout_count > 0),
        "gpu_used": gpu_use_observed,
        "formal_evaluation": False,
    }


def main() -> int:
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--preflight-only", action="store_true")
    group.add_argument("--run-once", action="store_true")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--authorization-record", type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.expected_commit):
        raise SystemExit("expected commit must be a full lowercase SHA")
    if args.preflight_only:
        result = preflight(config_path=args.config, manifest_path=args.manifest, expected_commit=args.expected_commit)
        print(json.dumps(result, sort_keys=True, ensure_ascii=False, indent=2))
        return 0
    result = _run_once(
        args.config,
        args.manifest,
        args.expected_commit,
        authorization_path=args.authorization_record,
    )
    return 0 if result["status"] == "SUCCESS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
