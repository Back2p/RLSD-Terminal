#!/usr/bin/env python3
"""Prepare an isolated Task162 C config without creating a Claim or run."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from terminal_rlsd.task160_training import (  # noqa: E402
    TASK117_MODEL_TREE_SHA256,
    TASK160_RUN_ID,
    TASK162_RUN_ID,
    TASK162_TEXT_TOKEN_BINDING_SCHEMA,
    TASK86_SCHEDULE_SHA256,
    TASK86_TRAIN_PARQUET_SHA256,
    validate_task160_c_training_contract,
)


EXPECTED_HOST = "lh4090-node031"
EXPECTED_PYTHON = "3.12.14"
EXPECTED_BASE_CONFIG_SHA256 = "d28fc958e6dd606d711f6b48d2587da228a87531f110f2d2b53d236de3e3013f"
TASK161_ROOT = Path("/mnt/data/ywj/task161_c_hindsight_rlsd_seed17_20261024")
TASK161_CODE_ROOT = TASK161_ROOT / "code_002c293"
TASK161_CONFIG = TASK161_ROOT / "artifacts/TASK161_C_HIERARCHICAL_SEED17_RESOLVED_002c293d.json"
TASK162_ROOT = Path("/mnt/data/ywj/task162_c_hindsight_rlsd_seed17_20261024")
TASK162_RUN_ROOT = TASK162_ROOT / "run"
TASK162_ARTIFACT_ROOT = TASK162_ROOT / "artifacts"
TASK162_IPC_ROOT = Path("/mnt/data/ywj/t162ci")
TASK162_TMP_ROOT = Path("/mnt/data/ywj/t162tm")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_exclusive(path: Path, payload: dict[str, Any]) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def _git_identity(expected_commit: str) -> dict[str, Any]:
    head = subprocess.check_output(
        ["git", "-C", str(PROJECT_ROOT), "rev-parse", "HEAD"], text=True
    ).strip()
    dirty = subprocess.check_output(
        ["git", "-C", str(PROJECT_ROOT), "status", "--porcelain"], text=True
    ).strip()
    if head != expected_commit or dirty:
        raise RuntimeError("Task162 requires the exact clean execution checkout")
    return {"execution_commit": head, "worktree_clean": True}


def _rebase(value: Any, *, old_code: str, new_code: str, old_root: str, new_root: str) -> Any:
    if isinstance(value, dict):
        return {
            key: _rebase(child, old_code=old_code, new_code=new_code, old_root=old_root, new_root=new_root)
            for key, child in value.items()
        }
    if isinstance(value, list):
        return [_rebase(child, old_code=old_code, new_code=new_code, old_root=old_root, new_root=new_root) for child in value]
    if isinstance(value, str):
        if value == old_code or value.startswith(old_code + os.sep):
            return new_code + value[len(old_code):]
        if value == old_root or value.startswith(old_root + os.sep):
            return new_root + value[len(old_root):]
    return value


def _source_bindings(config: dict[str, Any]) -> dict[str, dict[str, str]]:
    task86 = config["task86"]
    bindings = task86["source_file_sha256"]
    renamed = {
        "task161_config_materializer": "task162_config_materializer",
        "task161_runner": "task162_runner",
        "task161_trainer_entry": "task162_trainer_entry",
        "task161_training_contract": "task162_training_contract",
    }
    normalized: dict[str, dict[str, str]] = {}
    for name, binding in bindings.items():
        target_name = renamed.get(name, name)
        path = Path(binding["path"]).resolve(strict=True)
        try:
            path.relative_to(TASK161_CODE_ROOT)
        except ValueError:
            pass
        else:
            path = PROJECT_ROOT / path.relative_to(TASK161_CODE_ROOT)
        if not path.is_file() or path.is_symlink():
            raise RuntimeError(f"Task162 bound source file is missing or unsafe: {path}")
        normalized[target_name] = {"path": str(path), "sha256": sha256_file(path)}

    required = {
        "task162_config_materializer": PROJECT_ROOT / "scripts/task162_c_prepare.py",
        "task162_runner": PROJECT_ROOT / "scripts/task162_c_train_runner.py",
        "task162_trainer_entry": PROJECT_ROOT / "scripts/turn_credit_pilot_train.py",
        "task162_training_contract": PROJECT_ROOT / "src/terminal_rlsd/task160_training.py",
        "task162_vllm_capture": PROJECT_ROOT / "src/terminal_rlsd/task159_vllm_capture.py",
        "task162_turnwise_contract": PROJECT_ROOT / "src/terminal_rlsd/task86_turnwise.py",
    }
    for name, path in required.items():
        if not path.is_file() or path.is_symlink():
            raise RuntimeError(f"Task162 required source binding is missing or unsafe: {path}")
        normalized[name] = {"path": str(path.resolve()), "sha256": sha256_file(path)}
    task86["source_file_sha256"] = normalized
    return normalized


def _assert_reusable_empty_runtime_paths() -> None:
    """Reuse only the private directory skeleton left by preflight; never erase it."""
    for path in (TASK162_RUN_ROOT, TASK162_IPC_ROOT, TASK162_TMP_ROOT):
        if not path.exists():
            continue
        if path.is_symlink() or not path.is_dir():
            raise RuntimeError(f"Task162 runtime path is not a real directory: {path}")
        info = path.stat(follow_symlinks=False)
        if info.st_uid != os.getuid() or info.st_mode & 0o777 != 0o700:
            raise RuntimeError(f"Task162 runtime path is not privately owned: {path}")

    if TASK162_RUN_ROOT.exists():
        children = {item.name for item in TASK162_RUN_ROOT.iterdir()}
        if children - {"runtime"}:
            raise FileExistsError(f"Task162 run root contains unexpected prior output: {sorted(children)}")
        runtime_root = TASK162_RUN_ROOT / "runtime"
        if runtime_root.exists():
            if runtime_root.is_symlink() or not runtime_root.is_dir():
                raise RuntimeError("Task162 runtime skeleton is unsafe")
            if any(item.is_file() or item.is_symlink() for item in runtime_root.rglob("*")):
                raise FileExistsError("Task162 runtime contains prior files; refusing reuse")
    for path in (TASK162_IPC_ROOT, TASK162_TMP_ROOT):
        if path.exists() and any(path.iterdir()):
            raise FileExistsError(f"Task162 short runtime path is not empty: {path}")


def materialize(expected_commit: str) -> dict[str, Any]:
    if socket.gethostname() != EXPECTED_HOST or sys.version.split()[0] != EXPECTED_PYTHON:
        raise RuntimeError("Task162 config materialization requires the authorized server Python 3.12.14")
    if len(expected_commit) != 40 or any(char not in "0123456789abcdef" for char in expected_commit):
        raise ValueError("execution commit must be a full lowercase Git SHA")
    git = _git_identity(expected_commit)
    source_raw = TASK161_CONFIG.read_bytes()
    source_sha = sha256_bytes(source_raw)
    if source_sha != EXPECTED_BASE_CONFIG_SHA256:
        raise RuntimeError("Task161 frozen source config SHA mismatch")
    source = json.loads(source_raw)
    if source["task86"]["training_budget"]["run_id"] != "task161-c-hindsight-rlsd-seed17-five-updates":
        raise RuntimeError("Task161 source config has an unexpected run identity")
    if source["task86"]["model_identity"].get("tree_sha256") != TASK117_MODEL_TREE_SHA256:
        raise RuntimeError("Task117 model tree identity mismatch")
    if source["task86"].get("schedule_manifest_sha256") != TASK86_SCHEDULE_SHA256:
        raise RuntimeError("Task86 schedule identity mismatch")
    if source["task86"].get("training_parquet_sha256") != TASK86_TRAIN_PARQUET_SHA256:
        raise RuntimeError("Task86 TRAIN10 identity mismatch")

    _assert_reusable_empty_runtime_paths()

    commit_short = expected_commit[:8]
    config_path = TASK162_ARTIFACT_ROOT / f"TASK162_C_HIERARCHICAL_SEED17_RESOLVED_{commit_short}.json"
    manifest_path = TASK162_ARTIFACT_ROOT / f"TASK162_C_CONFIG_MANIFEST_{commit_short}.json"
    for path in (config_path, manifest_path):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Task162 preparation artifact already exists: {path}")

    config = _rebase(
        json.loads(source_raw),
        old_code=str(TASK161_CODE_ROOT),
        new_code=str(PROJECT_ROOT.resolve(strict=True)),
        old_root=str(TASK161_ROOT),
        new_root=str(TASK162_ROOT),
    )
    task86 = config["task86"]
    task86.update(
        {
            "schema": "task162_task86_train10_resolved_config_v1",
            "execution_commit": expected_commit,
            "project_root": str(PROJECT_ROOT.resolve(strict=True)),
            "token_text_binding_schema": TASK162_TEXT_TOKEN_BINDING_SCHEMA,
        }
    )
    task86["training_budget"]["run_id"] = TASK162_RUN_ID
    task86["training_runtime"].update(
        {
            "schema": "task162_c_training_runtime_v1",
            "run_id": TASK162_RUN_ID,
            "run_root": str(TASK162_RUN_ROOT / "runtime"),
            "ipc_parent": str(TASK162_IPC_ROOT),
            "tmp_parent": str(TASK162_TMP_ROOT),
            "ray_temp_dir": str(TASK162_IPC_ROOT / "ray"),
            "max_optimizer_updates": 5,
            "max_rollouts": 80,
        }
    )
    task86["runtime_root"] = str(TASK162_RUN_ROOT / "runtime")
    trainer = config["trainer"]
    trainer.update(
        {
            "project_name": "task162_task86_seed17",
            "run_name": "task162_c_hindsight_rlsd_seed17",
            "ckpt_path": str(TASK162_RUN_ROOT / "checkpoints"),
            "export_path": str(TASK162_RUN_ROOT / "exports"),
        }
    )
    trainer["turn_credit"]["accounting_path"] = str(TASK162_RUN_ROOT / "metrics/accounting.jsonl")
    trainer["turn_credit"]["provenance_path"] = str(TASK162_RUN_ROOT / "metrics/provenance.jsonl")
    trainer["terminal_rlsd"]["evidence_dir"] = str(TASK162_RUN_ROOT / "metrics/terminal_rlsd_evidence")
    bindings = _source_bindings(config)
    import pyarrow.parquet as pq

    train_rows = pq.read_table(task86["training_parquet"], columns=["extra_info"]).to_pylist()
    contract = validate_task160_c_training_contract(
        config, train_rows, expected_run_id=TASK162_RUN_ID
    )
    if contract.get("status") != "PASS":
        raise RuntimeError("Task162 frozen training contract failed")

    TASK162_ARTIFACT_ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    config_bytes = (json.dumps(config, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    _write_exclusive(config_path, config)
    config_sha = sha256_bytes(config_bytes)
    manifest = {
        "schema": "TASK162_C_CONFIG_MANIFEST_V1",
        "status": "PREPARED_PENDING_SEPARATE_GPU_EXECUTION_RELEASE",
        "run_id": TASK162_RUN_ID,
        **git,
        "resolved_config_path": str(config_path),
        "resolved_config_sha256": config_sha,
        "source_task161_config_sha256": source_sha,
        "model_tree_sha256": TASK117_MODEL_TREE_SHA256,
        "task86_schedule_sha256": TASK86_SCHEDULE_SHA256,
        "task86_train_parquet_sha256": TASK86_TRAIN_PARQUET_SHA256,
        "expected_updates": 5,
        "max_rollouts": 80,
        "planned_run_root": str(TASK162_RUN_ROOT),
        "planned_claim_path": str(TASK162_RUN_ROOT / "TASK162_C_CLAIM.json"),
        "planned_run_started_path": str(TASK162_RUN_ROOT / "RUN_STARTED.json"),
        "planned_one_shot_marker_path": str(TASK162_RUN_ROOT / "TASK162_C_ONE_SHOT_CONSUMED.json"),
        "claim_created": False,
        "run_started": False,
        "one_shot_consumed": False,
        "gpu_started": False,
        "token_text_binding_schema": TASK162_TEXT_TOKEN_BINDING_SCHEMA,
        "source_file_sha256": bindings,
    }
    _write_exclusive(manifest_path, manifest)
    return {
        "status": "PREPARED_PENDING_SEPARATE_GPU_EXECUTION_RELEASE",
        "run_id": TASK162_RUN_ID,
        "execution_commit": expected_commit,
        "resolved_config_path": str(config_path),
        "resolved_config_sha256": config_sha,
        "manifest_path": str(manifest_path),
        "claim_created": False,
        "run_started": False,
        "one_shot_consumed": False,
        "gpu_started": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--expected-commit", required=True)
    args = parser.parse_args()
    print(json.dumps(materialize(args.expected_commit), sort_keys=True))


if __name__ == "__main__":
    main()
