#!/usr/bin/env python3
"""Task39 matched-arm preflight and atomic one-shot training launcher.

The CPU preflight is repeatable and never creates a Claim. ``--run-once`` is
fail-closed and requires a fresh, user-issued current eight-GPU authorization.
GPU-visible containers block by default; only an exact user-authorized passive
listener may be exempted, and then only with no CUDA process and zero GPU memory.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time
from typing import Any


TASK39_ROOT = Path("/mnt/data/ywj/task39_rebuilt_environment_20261026")
EXPECTED_PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
MIN_FREE_BYTES = 192 * 1024**3
PROJECTED_OUTPUT_BYTES = 2 * 98_291_990_640 + 2 * 32_760_000_000 + 16 * 1024**3
GPU_UUIDS = [
    "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
    "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
    "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
    "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
    "GPU-c864a3c2-62de-9294-0351-07ac36735d4f",
    "GPU-218deb0f-9e30-8fd0-a9e3-dd04e1962d7a",
    "GPU-dcc8a9a9-80db-18d6-12fe-535337516dc7",
    "GPU-5445fba8-bd1c-f11f-889b-280f85e7859c",
]
R0_TREE = "56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e"
R0_MANIFEST_SHA = "d724c0daa2a843e4a17e5ef3a41c55a04fc218b9448c47e9ab45463522b86ecd"
SOURCE_PARQUET_SHA = "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c"
SOURCE_SCHEDULE_SHA = "85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94"
EVAL_SIF_MANIFEST_SHA = "aa4f19e4e54cbb8b804c23ddc0144ce564c9282f425859ea6b6705142d5f2e6e"
EVAL_SIF_INTERNAL_SHA = "9645504b857aba9cbbd69d8c75063ca35ca3ce684c8a6e2e488f5120fce60465"
PREREGISTRATION_SHA = "e607715616a4e690a3634706f6f64f971035142e10f4991ff39bd084bedaa4af"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return value


def _git_identity(config: dict[str, Any], expected_commit: str) -> dict[str, Any]:
    root = Path(config["task86"]["project_root"]).resolve(strict=True)
    head = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    dirty = subprocess.check_output(["git", "-C", str(root), "status", "--porcelain"], text=True).strip()
    if head != expected_commit or config["task86"].get("execution_commit") != expected_commit:
        raise RuntimeError(f"Task39 execution SHA mismatch: {head}")
    if dirty:
        raise RuntimeError("Task39 training requires a clean execution checkout")
    return {"project_root": str(root), "commit": head, "clean": True}


def _read_gpu_snapshot() -> dict[str, Any]:
    query = subprocess.check_output(
        [
            "nvidia-smi",
            "--query-gpu=index,uuid,pci.bus_id,memory.total,memory.used,utilization.gpu",
            "--format=csv,noheader,nounits",
        ],
        text=True,
    )
    devices = []
    for row in csv.reader(query.splitlines(), skipinitialspace=True):
        if len(row) != 6:
            raise RuntimeError(f"nvidia-smi returned an invalid GPU row: {row}")
        index, uuid, pci, total, used, util = row
        devices.append(
            {
                "index": int(index),
                "uuid": uuid.strip(),
                "pci_bus_id": pci.strip(),
                "memory_total_mib": int(total),
                "memory_used_mib": int(used),
                "utilization_percent": int(util),
            }
        )
    if [item["uuid"] for item in devices] != GPU_UUIDS:
        raise RuntimeError("Task39 GPU index-to-UUID map differs from the frozen eight-card inventory")
    compute_raw = subprocess.check_output(
        [
            "nvidia-smi",
            "--query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory",
            "--format=csv,noheader,nounits",
        ],
        text=True,
    ).strip()
    compute_apps = []
    if compute_raw:
        for row in csv.reader(compute_raw.splitlines(), skipinitialspace=True):
            if len(row) >= 4:
                compute_apps.append(
                    {"uuid": row[0].strip(), "pid": row[1].strip(), "process": row[2].strip(), "used_memory": row[3].strip()}
                )
    return {"devices": devices, "compute_apps": compute_apps}


def _gpu_containers() -> list[dict[str, Any]]:
    if shutil.which("docker") is None:
        raise RuntimeError("Task39 cannot verify GPU-container allocations because Docker CLI is unavailable")
    ids = subprocess.run(["docker", "ps", "-q"], text=True, capture_output=True, check=False)
    if ids.returncode != 0:
        raise RuntimeError(
            "Task39 cannot verify GPU-container allocations: "
            f"docker ps failed ({ids.returncode}): {ids.stderr.strip()}"
        )
    if not ids.stdout.strip():
        return []
    inspect = subprocess.run(
        ["docker", "inspect", *ids.stdout.split()],
        text=True,
        capture_output=True,
        check=False,
    )
    if inspect.returncode != 0:
        raise RuntimeError(
            "Task39 cannot verify GPU-container allocations: "
            f"docker inspect failed ({inspect.returncode}): {inspect.stderr.strip()}"
        )
    raw = inspect.stdout
    containers = json.loads(raw)
    gpu = []
    for item in containers:
        devices = item.get("HostConfig", {}).get("DeviceRequests") or []
        if any("gpu" in [str(cap).lower() for group in req.get("Capabilities", []) for cap in group] for req in devices):
            gpu.append(
                {
                    "id": str(item.get("Id", ""))[:12],
                    "name": str(item.get("Name", "")).lstrip("/"),
                    "status": item.get("State", {}).get("Status"),
                    "gpu_device_requests": devices,
                }
            )
    return gpu


def _validate_passive_gpu_container_allowlist(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list):
        raise ValueError("Task39 passive GPU container allowlist must be a list")
    allowed: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            raise ValueError("Task39 passive GPU container allowlist entries must be objects")
        container_id = item.get("id")
        name = item.get("name")
        reason = item.get("reason")
        if (
            not isinstance(container_id, str)
            or not re.fullmatch(r"[0-9a-f]{12}", container_id)
            or container_id in seen
            or not isinstance(name, str)
            or not name.strip()
            or not isinstance(reason, str)
            or not reason.strip()
        ):
            raise ValueError("Task39 passive GPU container allowlist entry is malformed or duplicated")
        allowed.append({"id": container_id, "name": name.strip(), "reason": reason.strip()})
        seen.add(container_id)
    return allowed


def _classify_gpu_containers(
    containers: list[dict[str, Any]], allowlist: list[dict[str, str]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    allow_by_id = {item["id"]: item for item in allowlist}
    passive: list[dict[str, Any]] = []
    conflicting: list[dict[str, Any]] = []
    for container in containers:
        allowed = allow_by_id.get(container.get("id"))
        if allowed and container.get("name") == allowed["name"] and container.get("status") == "running":
            passive.append({**container, "authorization_reason": allowed["reason"]})
        else:
            conflicting.append(container)
    return passive, conflicting


def _assert_gpu_allocation_safe(
    gpu: dict[str, Any], containers: list[dict[str, Any]], allowlist: list[dict[str, str]]
) -> list[dict[str, Any]]:
    passive_containers, conflicting_containers = _classify_gpu_containers(containers, allowlist)
    devices = gpu.get("devices", [])
    if len(devices) != 8:
        raise RuntimeError("Task39 resource check requires the complete eight-GPU snapshot")
    max_used = max(device["memory_used_mib"] for device in devices)
    max_util = max(device["utilization_percent"] for device in devices)
    # A user-authorized passive listener is exempt from the container-access
    # flag only while no CUDA process is present and every GPU has zero used
    # memory. All other GPU containers remain conflicts.
    passive_gpu_is_idle = not passive_containers or max_used == 0
    if gpu.get("compute_apps") or conflicting_containers or not passive_gpu_is_idle or max_used > 512 or max_util > 10:
        raise RuntimeError(
            "Task39 requires an unoccupied exclusive eight-GPU allocation; "
            f"compute_apps={gpu.get('compute_apps')}, conflicting_gpu_containers={conflicting_containers}, "
            f"authorized_passive_gpu_containers={passive_containers}, "
            f"max_memory_used_mib={max_used}, max_utilization={max_util}%"
        )
    return passive_containers


def _resource_snapshot(
    *, authorized_passive_gpu_containers: list[dict[str, str]] | None = None
) -> dict[str, Any]:
    gpu = _read_gpu_snapshot()
    memory = {}
    for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
        if line.startswith("MemAvailable:"):
            memory["available_bytes"] = int(line.split()[1]) * 1024
            break
    if "available_bytes" not in memory:
        raise RuntimeError("cannot read MemAvailable from /proc/meminfo")
    disk = shutil.disk_usage(TASK39_ROOT)
    containers = _gpu_containers()
    passive_containers = _assert_gpu_allocation_safe(
        gpu, containers, authorized_passive_gpu_containers or []
    )
    if memory["available_bytes"] < 128 * 1024**3:
        raise RuntimeError(f"Task39 MemAvailable below 128 GiB: {memory['available_bytes']}")
    required = MIN_FREE_BYTES + PROJECTED_OUTPUT_BYTES
    if disk.free < required:
        raise RuntimeError(
            f"Task39 projected disk gate failed: free={disk.free}, projected_outputs={PROJECTED_OUTPUT_BYTES}, "
            f"required_reserve={MIN_FREE_BYTES}"
        )
    return {
        "captured_at_unix": int(time.time()),
        "gpu": gpu,
        "gpu_containers": containers,
        "authorized_passive_gpu_containers": passive_containers,
        "memory_available_bytes": memory["available_bytes"],
        "data_mount": {"path": str(TASK39_ROOT), "free_bytes": disk.free, "total_bytes": disk.total},
        "projected_output_bytes": PROJECTED_OUTPUT_BYTES,
        "required_postrun_free_bytes": MIN_FREE_BYTES,
        "resource_gate": "PASS",
    }


def _verify_authorization(path: Path | None, arm: str) -> dict[str, Any] | None:
    if path is None:
        return None
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("Task39 resource authorization must be a regular, non-symlink JSON file")
    stat = path.stat()
    if stat.st_uid != os.geteuid() or stat.st_mode & 0o077:
        raise PermissionError("Task39 authorization file must be owned by the current user with mode 0600 or stricter")
    auth = read_json(path)
    now = int(time.time())
    passive_allowlist = _validate_passive_gpu_container_allowlist(
        auth.get("passive_gpu_container_allowlist", [])
    )
    if (
        auth.get("schema") != "TASK39_CURRENT_8GPU_AUTHORIZATION_V1"
        or auth.get("status") != "APPROVED"
        or not isinstance(auth.get("authorization_id"), str)
        or not auth["authorization_id"].strip()
        or auth.get("authorized_by") != "yaowenjia"
        or not isinstance(auth.get("authorization_source"), str)
        or not auth["authorization_source"].strip()
        or auth.get("full_machine_exclusive_8x4090") is not True
        or auth.get("gpu_uuids") != GPU_UUIDS
        or arm not in auth.get("authorized_arms", [])
        or auth.get("dev64_authorized") is not True
        or type(auth.get("approved_at_unix")) is not int
        or type(auth.get("expires_at_unix")) is not int
        or not auth["approved_at_unix"] <= now < auth["expires_at_unix"]
    ):
        raise RuntimeError("Task39 current resource authorization does not satisfy the frozen scope/time contract")
    return {
        "path": str(path.resolve()),
        "sha256": sha256_file(path),
        "authorization_id": auth["authorization_id"],
        "authorized_by": auth["authorized_by"],
        "approved_at_unix": auth["approved_at_unix"],
        "expires_at_unix": auth["expires_at_unix"],
        "gpu_uuids": auth["gpu_uuids"],
        "passive_gpu_container_allowlist": passive_allowlist,
    }


def _verify_artifacts(config_path: Path, manifest_path: Path, arm: str, expected_commit: str) -> dict[str, Any]:
    config = read_json(config_path)
    manifest = read_json(manifest_path)
    cfg_record = manifest.get("matched_arm_configurations", {}).get(arm)
    if (
        manifest.get("schema") != "task39_matched_ac_preclaim_artifact_manifest_v1"
        or manifest.get("status") != "CPU_MATERIALIZED_NO_CLAIM_NO_GPU"
        or manifest.get("execution_commit") != expected_commit
        or not isinstance(cfg_record, dict)
        or Path(cfg_record.get("path", "")).resolve(strict=True) != config_path.resolve(strict=True)
        or cfg_record.get("sha256") != sha256_file(config_path)
        or config.get("task39", {}).get("arm") != arm
    ):
        raise RuntimeError("Task39 config is not the frozen arm config in its common manifest")
    sys.path.insert(0, str(Path(config["task86"]["project_root"]).resolve(strict=True) / "src"))
    pair = {}
    for pair_arm in ("A", "C"):
        record = manifest.get("matched_arm_configurations", {}).get(pair_arm)
        if not isinstance(record, dict):
            raise RuntimeError("Task39 common manifest is missing one matched arm config")
        pair_path = Path(record["path"]).resolve(strict=True)
        if sha256_file(pair_path) != record.get("sha256"):
            raise RuntimeError(f"Task39 frozen {pair_arm} config SHA mismatch")
        pair[pair_arm] = read_json(pair_path)
    from terminal_rlsd.task39_training import assert_task39_matched_arm_configs

    assert_task39_matched_arm_configs(pair["A"], pair["C"])
    git = _git_identity(config, expected_commit)
    task86 = config["task86"]
    task39 = config["task39"]
    r0_manifest_path = Path(manifest["r0_identity"]["manifest_path"]).resolve(strict=True)
    if sha256_file(r0_manifest_path) != R0_MANIFEST_SHA or task39.get("r0_manifest_sha256") != R0_MANIFEST_SHA:
        raise RuntimeError("Task39 Task36 R0 manifest identity mismatch")
    from terminal_rlsd.task86_wiring import task117_model_tree_identity

    r0_path = Path(task86["model_path"]).resolve(strict=True)
    observed_model = task117_model_tree_identity(r0_path)
    if observed_model != (14, 16_397_433_728, R0_TREE):
        raise RuntimeError(f"Task39 preserved R0 model tree mismatch: {observed_model}")
    if task39.get("derived_parquet_sha256") != task86.get("training_parquet_sha256"):
        raise RuntimeError("Task39 training config disagrees on derived Parquet identity")
    source_parquet = Path(manifest["source_task86_parquet_path"]).resolve(strict=True)
    source_schedule = Path(manifest["source_task86_schedule_path"]).resolve(strict=True)
    if sha256_file(source_parquet) != SOURCE_PARQUET_SHA or sha256_file(source_schedule) != SOURCE_SCHEDULE_SHA:
        raise RuntimeError("Task39 frozen Task86 source Parquet or schedule identity mismatch")
    parquet = Path(task86["training_parquet"]).resolve(strict=True)
    if sha256_file(parquet) != task86["training_parquet_sha256"]:
        raise RuntimeError("Task39 derived TRAIN Parquet hash mismatch")
    if sha256_file(Path(task86["schedule_manifest_path"]).resolve(strict=True)) != task86["schedule_manifest_sha256"]:
        raise RuntimeError("Task39 derived schedule manifest hash mismatch")
    if sha256_file(Path(manifest["train_sif_manifest"]["path"]).resolve(strict=True)) != manifest["train_sif_manifest"]["sha256"]:
        raise RuntimeError("Task39 shared TRAIN SIF manifest hash mismatch")
    train_manifest = read_json(Path(manifest["train_sif_manifest"]["path"]))
    for record in train_manifest.get("records", []):
        sif = Path(record["path"]).resolve(strict=True)
        if sif.is_symlink() or sif.stat().st_size != record["bytes"] or sha256_file(sif) != record["sha256"]:
            raise RuntimeError(f"Task39 Task86 TRAIN SIF identity mismatch: {record.get('task_id')}")

    eval_manifest_path = Path(manifest["new_eval_environment"]["sif_manifest_path"]).resolve(strict=True)
    prereg_path = Path(manifest["new_eval_environment"]["preregistration_path"]).resolve(strict=True)
    if sha256_file(prereg_path) != PREREGISTRATION_SHA or task39.get("preregistration_sha256") != PREREGISTRATION_SHA:
        raise RuntimeError("Task39 environment preregistration identity mismatch")
    if sha256_file(eval_manifest_path) != EVAL_SIF_MANIFEST_SHA or task39.get("environment_manifest_sha256") != EVAL_SIF_MANIFEST_SHA:
        raise RuntimeError("Task39 new evaluation SIF manifest file hash mismatch")
    eval_manifest = read_json(eval_manifest_path)
    if eval_manifest.get("manifest_sha256") != EVAL_SIF_INTERNAL_SHA or len(eval_manifest.get("records", [])) != 16:
        raise RuntimeError("Task39 evaluation SIF lock is incomplete")
    for record in eval_manifest["records"]:
        if record.get("status") != "BUILD_PASS" or record.get("test_sections_executed") is not False:
            raise RuntimeError("Task39 evaluation SIF was not built with the locked --notest contract")
        sif = Path(record["sif_path"]).resolve(strict=True)
        if sif.is_symlink() or sif.stat().st_size != record["sif_bytes"] or sha256_file(sif) != record["sif_sha256"]:
            raise RuntimeError(f"Task39 rebuilt evaluation SIF does not match its frozen hash: {record.get('task_id')}")
    if manifest["new_eval_environment"].get("sif_manifest_internal_sha256") != EVAL_SIF_INTERNAL_SHA:
        raise RuntimeError("Task39 internal evaluation SIF manifest identity mismatch")
    return {
        "config_sha256": sha256_file(config_path),
        "manifest_sha256": sha256_file(manifest_path),
        "git": git,
        "r0_tree_sha256": observed_model[2],
        "train_parquet_sha256": sha256_file(parquet),
        "train_sif_count": len(train_manifest.get("records", [])),
        "eval_sif_count": len(eval_manifest["records"]),
        "heldout_task_contents_opened": False,
        "verifier_or_test_sections_run": False,
    }


def _run_trainer_startup(config_path: Path, config: dict[str, Any]) -> dict[str, Any]:
    if Path(sys.executable).resolve() != EXPECTED_PYTHON.resolve():
        raise RuntimeError(f"Task39 must use the frozen venv Python: {EXPECTED_PYTHON}; got {sys.executable}")
    roots = [str(Path(root).resolve(strict=True)) for root in config["task86"]["pythonpath_roots"]]
    cwd = Path(roots[2]).resolve(strict=True)
    launcher = Path(config["task86"]["project_root"]) / "scripts/task39_ac_launch.py"
    result = subprocess.run(
        [str(EXPECTED_PYTHON), str(launcher), "--startup-check", "--resolved-config", str(config_path.resolve(strict=True))],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "Task39 real production Trainer startup-check failed before Claim: "
            f"exit={result.returncode}; stdout={result.stdout[-4000:]}; stderr={result.stderr[-4000:]}"
        )
    marker = "TASK159_TRAINER_STARTUP_CHECK="
    line = next((line for line in result.stdout.splitlines() if line.startswith(marker)), None)
    if line is None:
        raise RuntimeError("Task39 startup-check exited 0 without its production PASS receipt")
    receipt = json.loads(line[len(marker) :])
    if receipt.get("status") != "PASS" or receipt.get("ray_initialized") is not False or receipt.get("cuda_initialized") is not False or receipt.get("model_loaded") is not False:
        raise RuntimeError("Task39 Trainer startup receipt violates the CPU-only boundary")
    dirs_marker = "TASK39_PRIVATE_RUNTIME_DIRECTORIES="
    dirs_line = next((line for line in result.stdout.splitlines() if line.startswith(dirs_marker)), None)
    if dirs_line is None:
        raise RuntimeError("Task39 launcher omitted its private runtime directory audit")
    receipt["private_runtime_directories"] = json.loads(dirs_line[len(dirs_marker) :])
    return receipt


def _write_exclusive(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    previous_umask = os.umask(0o077)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, sort_keys=True, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.umask(previous_umask)


def preflight(config_path: Path, manifest_path: Path, arm: str, expected_commit: str,
              authorization_path: Path | None) -> dict[str, Any]:
    config_path = config_path.resolve(strict=True)
    manifest_path = manifest_path.resolve(strict=True)
    config = read_json(config_path)
    identity = _verify_artifacts(config_path, manifest_path, arm, expected_commit)
    task39 = config["task39"]
    run_root = Path(config["task86"]["training_runtime"]["run_root"])
    experiment_root = run_root.parents[1]
    claim_path = TASK39_ROOT / "claims" / f"{task39['run_id']}.claim.json"
    state_path = experiment_root / "run" / "task39_run_state.json"
    if claim_path.exists() or claim_path.is_symlink():
        raise FileExistsError(f"Task39 one-shot Claim already exists: {claim_path}")
    if state_path.exists() or state_path.is_symlink():
        raise FileExistsError(f"Task39 run state already exists: {state_path}")
    # This executes the real Trainer config/process path but does not start Ray,
    # initialize CUDA, load weights, or create a Claim.
    startup = _run_trainer_startup(config_path, config)
    authorization = _verify_authorization(authorization_path, arm)
    resources = _resource_snapshot(
        authorized_passive_gpu_containers=(authorization or {}).get("passive_gpu_container_allowlist", [])
    )
    return {
        "schema": "task39_ac_training_preflight_v1",
        "status": "PRECLAIM_PASS" if authorization else "CPU_PRECLAIM_PASS_CURRENT_GPU_AUTH_REQUIRED",
        "arm": arm,
        "run_id": task39["run_id"],
        "identity": identity,
        "trainer_startup": startup,
        "runtime_directories": startup["private_runtime_directories"],
        "resources": resources,
        "authorization": authorization,
        "claim_exists": False,
        "model_loaded": False,
        "ray_initialized": False,
        "cuda_initialized": False,
        "training_started": False,
    }


def run_once(config_path: Path, manifest_path: Path, arm: str, expected_commit: str,
             authorization_path: Path) -> dict[str, Any]:
    report = preflight(config_path, manifest_path, arm, expected_commit, authorization_path)
    config = read_json(config_path)
    run_id = config["task39"]["run_id"]
    runtime = config["task86"]["training_runtime"]
    experiment_root = Path(runtime["run_root"]).parents[1]
    run_dir = experiment_root / "run"
    claim_path = TASK39_ROOT / "claims" / f"{run_id}.claim.json"
    log_path = run_dir / "logs" / "trainer.log"
    state_path = run_dir / "task39_run_state.json"
    exit_path = run_dir / "trainer.exit_code"
    for path in (log_path, state_path, exit_path):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Task39 refuses pre-existing run artifact: {path}")
    if shutil.which("tmux") is None:
        raise RuntimeError("tmux is required for Task39 persistent training; no Claim was created")
    session = f"t39-{arm.lower()}-seed17"
    existing = subprocess.run(["tmux", "has-session", "-t", session], capture_output=True, check=False)
    if existing.returncode == 0:
        raise RuntimeError(f"Task39 tmux session already exists: {session}")

    authorization = report["authorization"]
    claim = {
        "schema": "task39_ac_training_claim_v1",
        "status": "CLAIM_CONSUMED",
        "claim_id": f"{run_id}-attempt01",
        "run_id": run_id,
        "arm": arm,
        "execution_commit": expected_commit,
        "resolved_config_sha256": report["identity"]["config_sha256"],
        "manifest_sha256": report["identity"]["manifest_sha256"],
        "authorization_id": authorization["authorization_id"],
        "authorization_sha256": authorization["sha256"],
        "created_at_unix": int(time.time()),
        "max_updates": 3,
        "max_rollouts": 48,
        "retry_allowed": False,
    }
    _write_exclusive(claim_path, claim)
    state = {
        "schema": "task39_ac_run_state_v1",
        "status": "RUN_STARTED",
        "run_id": run_id,
        "arm": arm,
        "claim_id": claim["claim_id"],
        "started_at_unix": int(time.time()),
        "claim_path": str(claim_path),
        "log_path": str(log_path),
        "trainer_exit_code_path": str(exit_path),
        "preflight": report,
    }
    _write_exclusive(state_path, state)
    log_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    launcher = Path(config["task86"]["project_root"]) / "scripts/task39_ac_launch.py"
    argv = [
        str(EXPECTED_PYTHON), str(launcher), "--train", "--resolved-config", str(config_path.resolve(strict=True))
    ]
    shell = (
        "set +e; "
        + " ".join(shlex.quote(part) for part in argv)
        + " > " + shlex.quote(str(log_path)) + " 2>&1; rc=$?; "
        + "printf '%s\\n' \"$rc\" > " + shlex.quote(str(exit_path)) + "; "
        + "exit \"$rc\""
    )
    cwd = str(Path(config["task86"]["pythonpath_roots"][2]).resolve(strict=True))
    started = subprocess.run(
        ["tmux", "new-session", "-d", "-s", session, "-c", cwd, "/bin/bash", "-lc", shell],
        text=True,
        capture_output=True,
        check=False,
    )
    if started.returncode != 0:
        # The Claim remains consumed and immutable; this is not retried.
        raise RuntimeError(f"Task39 Claim was consumed but tmux failed to start: {started.stderr.strip()}")
    return {
        "schema": "task39_ac_training_start_v1",
        "status": "RUN_STARTED",
        "run_id": run_id,
        "arm": arm,
        "claim_id": claim["claim_id"],
        "claim_path": str(claim_path),
        "tmux_session": session,
        "log_path": str(log_path),
        "exit_code_path": str(exit_path),
        "training_started": True,
        "updates_cap": 3,
        "rollouts_cap": 48,
    }


def status_for(run_id: str) -> dict[str, Any]:
    claim = TASK39_ROOT / "claims" / f"{run_id}.claim.json"
    states = list(TASK39_ROOT.glob(f"runs/{run_id}/run/task39_run_state.json"))
    if not claim.is_file():
        return {"run_id": run_id, "status": "NO_CLAIM"}
    receipt = read_json(claim)
    if not states:
        return {"run_id": run_id, "status": "CLAIM_CONSUMED_STATE_MISSING", "claim": receipt}
    state = read_json(states[0])
    exit_path = Path(state["trainer_exit_code_path"])
    if exit_path.is_file():
        code = int(exit_path.read_text(encoding="ascii").strip())
        return {"run_id": run_id, "status": "RUN_FINISHED", "exit_code": code, "claim": receipt, "state": state}
    return {"run_id": run_id, "status": "RUNNING_OR_EXIT_NOT_RECORDED", "claim": receipt, "state": state}


def main() -> None:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight-only", action="store_true")
    mode.add_argument("--run-once", action="store_true")
    mode.add_argument("--status", action="store_true")
    parser.add_argument("--arm", choices=["A", "C"])
    parser.add_argument("--config", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--expected-commit")
    parser.add_argument("--authorization-record", type=Path)
    parser.add_argument("--run-id")
    args = parser.parse_args()
    if args.status:
        if not args.run_id:
            parser.error("--status requires --run-id")
        output = status_for(args.run_id)
    else:
        if not all((args.arm, args.config, args.manifest, args.expected_commit)):
            parser.error("preflight/run-once require --arm, --config, --manifest, and --expected-commit")
        if args.run_once and args.authorization_record is None:
            parser.error("--run-once requires a fresh current --authorization-record; no claim was created")
        if args.run_once:
            output = run_once(args.config, args.manifest, args.arm, args.expected_commit, args.authorization_record)
        else:
            output = preflight(args.config, args.manifest, args.arm, args.expected_commit, args.authorization_record)
    print("TASK39_AC_RUNNER=" + json.dumps(output, ensure_ascii=False, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
