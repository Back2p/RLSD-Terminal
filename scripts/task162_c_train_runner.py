#!/usr/bin/env python3
"""Preflight and run the independent, one-shot Task162 C-group identity."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import pwd
import socket
import subprocess
import sys
import time
from typing import Any, Mapping

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from terminal_rlsd.task160_training import (  # noqa: E402
    TASK117_MODEL_PATH,
    TASK117_MODEL_TREE_SHA256,
    TASK160_BUDGET_SCHEMA,
    TASK162_RUN_ID,
    TASK86_SCHEDULE_SHA256,
    validate_task160_c_training_contract,
)
from scripts import task160_c_train_runner as shared  # noqa: E402


EXPECTED_HOST = shared.EXPECTED_HOST
EXPECTED_PYTHON = shared.EXPECTED_PYTHON
TASK162_ROOT = Path("/mnt/data/ywj/task162_c_hindsight_rlsd_seed17_20261024")
RUN_ROOT = TASK162_ROOT / "run"
ARTIFACT_ROOT = TASK162_ROOT / "artifacts"
AUTH_PATH = RUN_ROOT / "TASK162_GPU_AUTHORIZATION.json"
CLAIM_PATH = RUN_ROOT / "TASK162_C_CLAIM.json"
STARTED_PATH = RUN_ROOT / "RUN_STARTED.json"
CONSUMED_PATH = RUN_ROOT / "TASK162_C_ONE_SHOT_CONSUMED.json"
RESULT_PATH = RUN_ROOT / "TASK162_C_TRAINING_RESULT.json"
TRAINING_DEADLINE_UNIX = shared.TRAINING_DEADLINE_UNIX


def _sha256_file(path: Path) -> str:
    return shared.sha256_file(path)


def _write_exclusive(path: Path, payload: Mapping[str, Any]) -> None:
    shared._write_json_exclusive(path, payload)


def _prepare_task162_runtime_dirs(config: Mapping[str, Any]) -> list[str]:
    runtime = config["task86"]["training_runtime"]
    paths = [
        RUN_ROOT,
        Path(runtime["run_root"]),
        Path(runtime["ipc_parent"]),
        Path(runtime["tmp_parent"]),
    ]
    for path in paths:
        if path.exists() and (path.is_symlink() or not path.is_dir()):
            raise RuntimeError(f"Task162 runtime path is not a real directory: {path}")
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(path, 0o700)
        info = path.stat(follow_symlinks=False)
        if info.st_uid != os.getuid() or info.st_mode & 0o777 != 0o700:
            raise RuntimeError(f"Task162 runtime directory is not privately owned: {path}")
    runtime_root = Path(runtime["run_root"])
    for relative in (
        "home", "tmp", "cache", "cache/huggingface", "cache/huggingface/hub",
        "cache/huggingface/transformers", "cache/torch", "cache/cuda",
        "cache/torch_extensions", "cache/triton", "cache/vllm", "cache/apptainer",
        "cache/apptainer_tmp",
    ):
        target = runtime_root / relative
        target.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(target, 0o700)
    return [str(path) for path in paths]


def _assert_task162_unconsumed() -> None:
    for path in (AUTH_PATH, CLAIM_PATH, STARTED_PATH, CONSUMED_PATH, RESULT_PATH):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Task162 one-shot identity already exists; refusing reuse: {path}")
    if RUN_ROOT.exists() and (RUN_ROOT.is_symlink() or not RUN_ROOT.is_dir()):
        raise RuntimeError("Task162 run root is not a real directory")
    for relative in ("trainer.log", "checkpoints", "exports", "metrics"):
        path = RUN_ROOT / relative
        if path.is_symlink() or (path.is_file() and path.exists()):
            raise FileExistsError(f"Task162 training output already exists; refusing reuse: {path}")
        if path.is_dir() and any(item.is_file() or item.is_symlink() for item in path.rglob("*")):
            raise FileExistsError(f"Task162 training output already exists; refusing reuse: {path}")


def _required_path(path_value: str, *, label: str, directory: bool) -> Path:
    path = Path(path_value)
    if path.is_symlink():
        raise RuntimeError(f"Task162 {label} must not be a symlink: {path}")
    resolved = path.resolve(strict=True)
    if directory:
        valid = resolved.is_dir()
    else:
        valid = resolved.is_file() and resolved.stat().st_size > 0
    if not valid or not os.access(resolved, os.R_OK):
        raise RuntimeError(f"Task162 {label} is missing, empty, or unreadable: {resolved}")
    return resolved


def _check_task117_metadata(config: Mapping[str, Any]) -> dict[str, Any]:
    """Check model structure without rereading multi-GB weight contents."""
    task86 = config["task86"]
    root = _required_path(str(task86["model_path"]), label="Task117 model root", directory=True)
    if root != Path(TASK117_MODEL_PATH):
        raise RuntimeError("Task162 model path differs from the frozen Task117 initialization")
    identity = task86["model_identity"]
    model_config_path = _required_path(str(root / "config.json"), label="Task117 model config", directory=False)
    config_bytes = model_config_path.read_bytes()
    config_sha = hashlib.sha256(config_bytes).hexdigest()
    if config_sha != identity.get("config_sha256"):
        raise RuntimeError("Task117 small model config identity mismatch")
    model_config = json.loads(config_bytes)
    if model_config.get("model_type") != "qwen3":
        raise RuntimeError("Task117 model config is not the expected Qwen3 family")

    index_path = _required_path(str(root / "model.safetensors.index.json"), label="Task117 weight index", directory=False)
    if index_path.stat().st_size > 2 * 1024 * 1024:
        raise RuntimeError("Task117 weight index is unexpectedly large")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    weight_map = index.get("weight_map")
    if not isinstance(weight_map, dict) or not weight_map:
        raise RuntimeError("Task117 weight index has no weight map")
    shard_names = sorted(set(weight_map.values()))
    if any(Path(name).name != name for name in shard_names):
        raise RuntimeError("Task117 weight index contains an unsafe shard path")
    shard_sizes = {}
    for name in shard_names:
        shard = _required_path(str(root / name), label=f"Task117 shard {name}", directory=False)
        shard_sizes[name] = shard.stat().st_size

    files = [item for item in root.rglob("*") if item.is_file()]
    if any(item.is_symlink() for item in files):
        raise RuntimeError("Task117 model tree contains a symlink")
    observed_bytes = sum(item.stat().st_size for item in files)
    if len(files) != identity.get("file_count") or observed_bytes != identity.get("bytes"):
        raise RuntimeError("Task117 model file count/size differs from the frozen metadata")
    return {
        "path": str(root),
        "provenance": identity.get("provenance_label"),
        "declared_tree_sha256": identity.get("tree_sha256"),
        "tree_sha256_recomputed": False,
        "integrity_check": "readability_and_file_size_metadata_only; full content hash intentionally skipped",
        "file_count": len(files),
        "bytes": observed_bytes,
        "config_sha256": config_sha,
        "weight_shards": shard_sizes,
    }


def _check_task86_inputs_light(config: Mapping[str, Any], *, expected_run_id: str) -> dict[str, Any]:
    """Validate the frozen schedule contract and paths without hashing large inputs."""
    import pyarrow.parquet as pq

    task86 = config["task86"]
    parquet_path = _required_path(str(task86["training_parquet"]), label="Task86 TRAIN10 parquet", directory=False)
    schedule_path = _required_path(str(task86["schedule_manifest"]), label="Task86 schedule", directory=False)
    if schedule_path.stat().st_size > 2 * 1024 * 1024:
        raise RuntimeError("Task86 schedule manifest is unexpectedly large")
    rows = pq.read_table(parquet_path, columns=["extra_info"]).to_pylist()
    contract = validate_task160_c_training_contract(config, rows, expected_run_id=expected_run_id)
    schedule = json.loads(schedule_path.read_text(encoding="utf-8"))
    entries = schedule.get("entries")
    if not isinstance(entries, list) or len(entries) != len(rows):
        raise RuntimeError("Task86 schedule entry count differs from TRAIN10 metadata")

    observed_entries = []
    for row in rows:
        info = row["extra_info"]
        source = _required_path(str(info["source_path"]), label=f"Task source {info['task_id']}", directory=True)
        tests = _required_path(str(info["tests_path"]), label=f"Task tests {info['task_id']}", directory=True)
        sif = _required_path(str(info["sif_path"]), label=f"Task SIF {info['task_id']}", directory=False)
        observed_entries.append({
            "task_id": str(info["task_id"]),
            "update": int(info["schedule_update"]),
            "sif_path": str(sif),
            "sif_sha256_declared": str(info["sif_sha256"]),
            "source_path": str(source),
            "tests_path": str(tests),
        })
    for index, (entry, observed) in enumerate(zip(entries, observed_entries, strict=True)):
        if (
            entry.get("task_id") != observed["task_id"]
            or entry.get("update") != observed["update"]
            or entry.get("sif_path") != observed["sif_path"]
            or entry.get("sif_sha256") != observed["sif_sha256_declared"]
        ):
            raise RuntimeError(f"Task86 schedule and TRAIN10 row differ at entry {index}")
    if schedule.get("seed") != 17 or schedule.get("derived_parquet_rows") != 20:
        raise RuntimeError("Task86 schedule seed or row count differs from the frozen run")
    return {
        "contract": contract,
        "parquet_path": str(parquet_path),
        "parquet_bytes": parquet_path.stat().st_size,
        "schedule_path": str(schedule_path),
        "schedule_bytes": schedule_path.stat().st_size,
        "train_rows": len(rows),
        "distinct_train_tasks": len({item["task_id"] for item in observed_entries}),
        "source_tests_sif_paths_readable": len(observed_entries),
        "content_hashes_recomputed": False,
        "frozen_parquet_sha256_declared": task86.get("training_parquet_sha256"),
        "frozen_schedule_sha256_declared": task86.get("schedule_manifest_sha256"),
        "sif_sha256_values_crosschecked_against_schedule": True,
    }


def _validate_manifest(config: Mapping[str, Any], manifest: Mapping[str, Any], *, config_sha: str,
                       expected_commit: str) -> None:
    task86 = config.get("task86")
    if not isinstance(task86, Mapping):
        raise RuntimeError("Task162 config has no task86 identity")
    if manifest.get("schema") != "TASK162_C_CONFIG_MANIFEST_V1":
        raise RuntimeError("Task162 manifest schema mismatch")
    if manifest.get("status") != "PREPARED_PENDING_SEPARATE_GPU_EXECUTION_RELEASE":
        raise RuntimeError("Task162 manifest is not in the frozen prepared state")
    expected = {
        "run_id": TASK162_RUN_ID,
        "execution_commit": expected_commit,
        "resolved_config_sha256": config_sha,
        "model_tree_sha256": TASK117_MODEL_TREE_SHA256,
        "task86_schedule_sha256": TASK86_SCHEDULE_SHA256,
        "expected_updates": 5,
        "max_rollouts": 80,
        "planned_run_root": str(RUN_ROOT),
        "planned_claim_path": str(CLAIM_PATH),
        "planned_run_started_path": str(STARTED_PATH),
        "planned_one_shot_marker_path": str(CONSUMED_PATH),
        "claim_created": False,
        "run_started": False,
        "one_shot_consumed": False,
        "gpu_started": False,
    }
    for key, value in expected.items():
        if manifest.get(key) != value:
            raise RuntimeError(f"Task162 manifest mismatch at {key}")
    if manifest.get("task86_train_parquet_sha256") != task86.get("training_parquet_sha256"):
        raise RuntimeError("Task162 manifest TRAIN10 identity mismatch")


def preflight(*, config_path: Path, manifest_path: Path, expected_commit: str,
              persist: bool = True) -> dict[str, Any]:
    if socket.gethostname() != EXPECTED_HOST or sys.version.split()[0] != EXPECTED_PYTHON:
        raise RuntimeError("Task162 requires the authorized server and Python 3.12.14")
    config_raw = config_path.read_bytes()
    config_sha = hashlib.sha256(config_raw).hexdigest()
    config = json.loads(config_raw)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if Path(manifest.get("resolved_config_path", "")).resolve(strict=False) != config_path.resolve(strict=False):
        raise RuntimeError("Task162 manifest resolved-config path mismatch")
    _validate_manifest(config, manifest, config_sha=config_sha, expected_commit=expected_commit)
    task86 = config["task86"]
    runtime = task86.get("training_runtime", {})
    budget = task86.get("training_budget", {})
    if task86.get("execution_commit") != expected_commit:
        raise RuntimeError("Task162 resolved-config execution commit mismatch")
    if budget.get("run_id") != TASK162_RUN_ID or runtime.get("run_id") != TASK162_RUN_ID:
        raise RuntimeError("Task162 resolved-config run identity mismatch")
    if budget.get("schema") != TASK160_BUDGET_SCHEMA:
        raise RuntimeError("Task162 five-update budget schema mismatch")
    if Path(runtime.get("run_root", "")).resolve(strict=False) != (RUN_ROOT / "runtime").resolve(strict=False):
        raise RuntimeError("Task162 resolved-config runtime root escapes its independent run root")
    if runtime.get("ipc_parent") != "/mnt/data/ywj/t162ci" or runtime.get("tmp_parent") != "/mnt/data/ywj/t162tm":
        raise RuntimeError("Task162 must use its frozen independent short IPC and temporary roots")
    if runtime.get("ray_temp_dir") != "/mnt/data/ywj/t162ci/ray":
        raise RuntimeError("Task162 Ray temporary path differs from its frozen short IPC root")
    _assert_task162_unconsumed()

    source_files = shared._validate_source_bindings(config, expected_commit)
    input_identity = _check_task86_inputs_light(config, expected_run_id=TASK162_RUN_ID)
    model_identity = _check_task117_metadata(config)
    runtime_dirs = _prepare_task162_runtime_dirs(config)
    resources = shared._resource_snapshot()
    startup = shared._run_trainer_startup_check(config_path, config)
    now = int(time.time())
    if now >= TRAINING_DEADLINE_UNIX:
        raise RuntimeError("the current weekly exclusive GPU authorization window has expired")

    result: dict[str, Any] = {
        "schema": "TASK162_C_PRECLAIM_RESULT_V1",
        "status": "PRECLAIM_PASS",
        "run_id": TASK162_RUN_ID,
        "execution_commit": expected_commit,
        "resolved_config_sha256": config_sha,
        "model_identity": model_identity,
        "input_identity": input_identity,
        "task162_contract": input_identity["contract"],
        "source_file_sha256_verified": source_files,
        "runtime_private_directories": runtime_dirs,
        "trainer_startup_check": startup,
        "resource_snapshot": resources,
        "authorization_window_deadline_unix": TRAINING_DEADLINE_UNIX,
        "claim_created": False,
        "run_started": False,
        "one_shot_consumed": False,
        "ray_initialized": False,
        "cuda_initialized": False,
        "model_loaded": False,
    }
    if persist:
        ARTIFACT_ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = ARTIFACT_ROOT / f"TASK162_PRECLAIM_{time.time_ns()}_{os.getpid()}.json"
        _write_exclusive(target, result)
        result["preclaim_record_path"] = str(target)
    return result


def _validate_authorization(path: Path, *, config_sha: str, expected_commit: str) -> dict[str, Any]:
    raw = path.read_bytes()
    info = path.stat(follow_symlinks=False)
    if path.is_symlink() or not path.is_file() or info.st_uid != os.getuid() or info.st_mode & 0o777 != 0o600:
        raise RuntimeError("Task162 authorization must be a current-user-owned regular 0600 file")
    record = json.loads(raw)
    expected = {
        "schema": "TASK162_C_GPU_AUTHORIZATION_V1",
        "status": "APPROVED_FOR_ONE_FIVE_UPDATE_C_RUN",
        "run_id": TASK162_RUN_ID,
        "execution_commit": expected_commit,
        "resolved_config_sha256": config_sha,
        "model_tree_sha256": TASK117_MODEL_TREE_SHA256,
        "task86_schedule_sha256": TASK86_SCHEDULE_SHA256,
        "gpu_indices": list(range(8)),
        "full_machine_exclusive_8x4090": True,
        "max_optimizer_updates": 5,
        "max_rollouts": 80,
        "scope": "single Task162-C five-update Hindsight+RLSD run; no A/B training",
        "execution_os_user": pwd.getpwuid(os.getuid()).pw_name,
        "execution_uid": os.getuid(),
    }
    for key, value in expected.items():
        if record.get(key) != value:
            raise RuntimeError(f"Task162 GPU authorization mismatch at {key}")
    for key in ("authorization_id", "authorized_by", "authorization_source", "resource_basis", "signature"):
        if not isinstance(record.get(key), str) or not record[key].strip():
            raise RuntimeError(f"Task162 GPU authorization is missing {key}")
    approved_at, expires_at = record.get("approved_at_unix"), record.get("expires_at_unix")
    if type(approved_at) is not int or type(expires_at) is not int:
        raise RuntimeError("Task162 authorization timestamps must be integer Unix seconds")
    now = int(time.time())
    if approved_at > now or not now < expires_at <= TRAINING_DEADLINE_UNIX:
        raise RuntimeError("Task162 authorization is not currently valid or exceeds the weekly window")
    return record


def _run_once(*, config_path: Path, manifest_path: Path, expected_commit: str,
              authorization_path: Path) -> dict[str, Any]:
    config_sha = _sha256_file(config_path)
    authorization = _validate_authorization(
        authorization_path, config_sha=config_sha, expected_commit=expected_commit
    )
    preclaim = preflight(
        config_path=config_path, manifest_path=manifest_path,
        expected_commit=expected_commit, persist=True,
    )
    config = json.loads(config_path.read_text(encoding="utf-8"))
    _assert_task162_unconsumed()
    _write_exclusive(AUTH_PATH, authorization)
    consumed_at = int(time.time())
    _write_exclusive(CONSUMED_PATH, {
        "schema": "TASK162_C_ONE_SHOT_CONSUMED_V1",
        "status": "CONSUMED",
        "run_id": TASK162_RUN_ID,
        "consumed_at_unix": consumed_at,
        "execution_commit": expected_commit,
        "resolved_config_sha256": config_sha,
        "reason": "Task162 five-update C-group training execution has begun",
        "retry": False,
        "resume": False,
    })
    _write_exclusive(CLAIM_PATH, {
        "schema": "TASK162_C_TRAINING_CLAIM_V1",
        "status": "CLAIM_CONSUMED",
        "run_id": TASK162_RUN_ID,
        "created_at_unix": consumed_at,
        "execution_commit": expected_commit,
        "resolved_config_sha256": config_sha,
        "retry": False,
        "resume": False,
    })
    _write_exclusive(STARTED_PATH, {
        "schema": "TASK162_C_RUN_STARTED_V1",
        "status": "RUN_STARTED",
        "run_id": TASK162_RUN_ID,
        "started_at_unix": consumed_at,
        "execution_commit": expected_commit,
        "resolved_config_sha256": config_sha,
        "authorization_sha256": _sha256_file(AUTH_PATH),
        "resource_snapshot": preclaim["resource_snapshot"],
        "one_shot_consumed": True,
    })

    runtime = config["task86"]["training_runtime"]
    roots = [str(Path(value).resolve(strict=True)) for value in config["task86"]["pythonpath_roots"]]
    from terminal_rlsd.task159_smoke import build_task86_smoke_worker_env

    env = build_task86_smoke_worker_env(
        base_env=os.environ,
        pythonpath_roots=roots,
        helper_root=runtime["apptainer_helper_root"],
        ipc_parent=runtime["ipc_parent"],
        tmp_parent=runtime["tmp_parent"],
        run_root=runtime["run_root"],
        gpu_ids=runtime["gpu_ids"],
    )
    env["CUDA_VISIBLE_DEVICES"] = ",".join(str(value) for value in runtime["gpu_ids"])
    env["PYTHONPATH"] = os.pathsep.join(roots)
    cwd = Path(roots[2]).resolve(strict=True)
    trainer = PROJECT_ROOT / "scripts/turn_credit_pilot_train.py"
    log_path = RUN_ROOT / "trainer.log"
    timed_out = False
    close_resource: dict[str, Any] = {"log_path": str(log_path)}
    returncode = -1
    try:
        with log_path.open("x", encoding="utf-8") as log:
            proc = subprocess.Popen(
                [sys.executable, str(trainer), "--resolved-config", str(config_path.resolve(strict=True))],
                cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT,
                start_new_session=True, text=True,
            )
            remaining = min(
                int(runtime["max_runtime_seconds"]),
                max(1, authorization["expires_at_unix"] - int(time.time())),
            )
            returncode, timed_out, close_resource = shared._monitor_child(
                proc, log_path, timeout_seconds=remaining
            )
            log.flush()
            os.fsync(log.fileno())
        result = shared._audit_outputs(
            config, expected_commit=expected_commit, returncode=returncode,
            timed_out=timed_out, run_id=TASK162_RUN_ID,
            result_schema="TASK162_C_TRAINING_RESULT_V1",
            hash_export_content=False,
        )
    except Exception as exc:
        result = {
            "schema": "TASK162_C_TRAINING_RESULT_V1",
            "status": "FAILED",
            "run_id": TASK162_RUN_ID,
            "execution_commit": expected_commit,
            "returncode": returncode,
            "timed_out": timed_out,
            "audit_error": f"{type(exc).__name__}: {exc}",
            "dev40": "NOT_RUN_AFTER_TRAINING_OR_AUDIT_FAILURE",
        }
    result["resource_close"] = close_resource
    result["preclaim_record_path"] = preclaim.get("preclaim_record_path")
    result["one_shot_consumed"] = True
    result["run_started"] = True
    try:
        result["resource_snapshot_after_run"] = shared._resource_snapshot(require_warning_line=False)
        result["post_run_resource_gate"] = "PASS"
    except Exception as exc:
        result["resource_snapshot_after_run"] = None
        result["post_run_resource_gate"] = "FAIL"
        result["post_run_resource_error"] = f"{type(exc).__name__}: {exc}"
        result["status"] = "FAILED"
    _write_exclusive(RESULT_PATH, result)
    result["result_path"] = str(RESULT_PATH)
    if result["status"] != "SUCCESS":
        raise RuntimeError(f"Task162 run did not satisfy its frozen contract; see {RESULT_PATH}")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--preflight-only", action="store_true")
    group.add_argument("--run-once", action="store_true")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--authorization-record", type=Path)
    args = parser.parse_args()
    if args.preflight_only:
        result = preflight(
            config_path=args.config, manifest_path=args.manifest,
            expected_commit=args.expected_commit, persist=True,
        )
    else:
        if args.authorization_record is None:
            parser.error("--run-once requires a separately approved --authorization-record")
        result = _run_once(
            config_path=args.config, manifest_path=args.manifest,
            expected_commit=args.expected_commit,
            authorization_path=args.authorization_record,
        )
    print(json.dumps(result, sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    main()
