#!/usr/bin/env python3
"""Materialize a new Task161-C identity without creating or consuming a run."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from terminal_rlsd.task160_training import (  # noqa: E402
    TASK117_MODEL_TREE_SHA256,
    TASK160_BUDGET_SCHEMA,
    TASK160_RUN_ID,
    TASK161_RUN_ID,
    TASK86_SCHEDULE_SHA256,
    TASK86_TRAIN_PARQUET_SHA256,
)


EXPECTED_HOST = "lh4090-node031"
EXPECTED_PYTHON = "3.12.14"
EXPECTED_BASE_CONFIG_SHA256 = "d2aeee65859bbab72ee336cb9df6a808e7d231e048b6ae58e606c6086d6af130"
TASK160_ROOT = Path("/mnt/data/ywj/task160_c_hindsight_rlsd_seed17_20261024")
TASK160_CODE_ROOT = TASK160_ROOT / "code_26f0420"
TASK160_BASE_CONFIG = TASK160_ROOT / "artifacts/TASK160_C_HIERARCHICAL_SEED17_RESOLVED_92f566f2.json"
TASK161_ROOT = Path("/mnt/data/ywj/task161_c_hindsight_rlsd_seed17_20261024")
TASK161_RUN_ROOT = TASK161_ROOT / "run"
TASK161_ARTIFACT_ROOT = TASK161_ROOT / "artifacts"
TASK161_IPC_ROOT = Path("/mnt/data/ywj/t161ci")
TASK161_TMP_ROOT = Path("/mnt/data/ywj/t161tm")
TASK161_CLAIM = TASK161_RUN_ROOT / "TASK161_C_CLAIM.json"
TASK161_STARTED = TASK161_RUN_ROOT / "RUN_STARTED.json"
TASK161_CONSUMED = TASK161_RUN_ROOT / "TASK161_C_ONE_SHOT_CONSUMED.json"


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


def _rebase(value: Any, *, old_code: str, new_code: str, old_root: str, new_root: str) -> Any:
    if isinstance(value, dict):
        return {key: _rebase(child, old_code=old_code, new_code=new_code, old_root=old_root, new_root=new_root)
                for key, child in value.items()}
    if isinstance(value, list):
        return [_rebase(child, old_code=old_code, new_code=new_code, old_root=old_root, new_root=new_root)
                for child in value]
    if isinstance(value, str):
        if value == old_code or value.startswith(old_code + os.sep):
            return new_code + value[len(old_code):]
        if value == old_root or value.startswith(old_root + os.sep):
            return new_root + value[len(old_root):]
    return value


def materialize(expected_commit: str) -> dict[str, Any]:
    if os.uname().nodename != EXPECTED_HOST or sys.version.split()[0] != EXPECTED_PYTHON:
        raise RuntimeError("Task161 config materialization requires the authorized server Python 3.12.14")
    if len(expected_commit) != 40 or any(ch not in "0123456789abcdef" for ch in expected_commit):
        raise ValueError("execution commit must be a full lowercase Git SHA")
    actual_commit = subprocess.check_output(
        ["git", "-C", str(PROJECT_ROOT), "rev-parse", "HEAD"], text=True
    ).strip()
    dirty = subprocess.check_output(
        ["git", "-C", str(PROJECT_ROOT), "status", "--porcelain"], text=True
    ).strip()
    if actual_commit != expected_commit or dirty:
        raise RuntimeError("Task161 requires the exact clean execution checkout")
    base_raw = TASK160_BASE_CONFIG.read_bytes()
    if sha256_bytes(base_raw) != EXPECTED_BASE_CONFIG_SHA256:
        raise RuntimeError("Task160 frozen five-update C config identity mismatch")

    for path in (TASK161_CLAIM, TASK161_STARTED, TASK161_CONSUMED,
                 TASK161_ARTIFACT_ROOT / "TASK161_C_ONE_SHOT_CONSUMED.json"):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Task161 path already exists; refusing reuse: {path}")
    if TASK161_RUN_ROOT.exists():
        if TASK161_RUN_ROOT.is_symlink() or not TASK161_RUN_ROOT.is_dir():
            raise RuntimeError("Task161 run root is not a real directory")
        unexpected = [item.name for item in TASK161_RUN_ROOT.iterdir() if item.name != "runtime"]
        if unexpected:
            raise FileExistsError(f"Task161 run root contains unexpected pre-existing entries: {unexpected}")
    commit_short = expected_commit[:8]
    config_path = TASK161_ARTIFACT_ROOT / f"TASK161_C_HIERARCHICAL_SEED17_RESOLVED_{commit_short}.json"
    manifest_path = TASK161_ARTIFACT_ROOT / f"TASK161_C_CONFIG_MANIFEST_{commit_short}.json"
    auth_draft_path = TASK161_ARTIFACT_ROOT / f"TASK161_C_GPU_AUTHORIZATION_DRAFT_{commit_short}.json"
    for path in (config_path, manifest_path, auth_draft_path):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Task161 artifact already exists; refusing overwrite: {path}")

    config = json.loads(base_raw)
    task86 = config["task86"]
    if task86["training_budget"]["run_id"] != TASK160_RUN_ID:
        raise RuntimeError("source config does not carry the frozen Task160 run identity")
    if task86["model_identity"].get("tree_sha256") != TASK117_MODEL_TREE_SHA256:
        raise RuntimeError("Task117 model tree identity differs from the frozen common initialization")
    if task86.get("schedule_manifest_sha256") != TASK86_SCHEDULE_SHA256:
        raise RuntimeError("Task86 frozen schedule identity mismatch")
    if task86.get("training_parquet_sha256") != TASK86_TRAIN_PARQUET_SHA256:
        raise RuntimeError("Task86 TRAIN10 identity mismatch")

    task86["execution_commit"] = expected_commit
    task86["project_root"] = str(PROJECT_ROOT.resolve(strict=True))
    task86["schema"] = "task161_task86_train10_resolved_config_v1"
    config = _rebase(
        config,
        old_code=str(TASK160_CODE_ROOT),
        new_code=str(PROJECT_ROOT.resolve(strict=True)),
        old_root=str(TASK160_ROOT),
        new_root=str(TASK161_ROOT),
    )
    task86 = config["task86"]
    task86["execution_commit"] = expected_commit
    task86["project_root"] = str(PROJECT_ROOT.resolve(strict=True))
    task86["schema"] = "task161_task86_train10_resolved_config_v1"
    task86["training_budget"]["run_id"] = TASK161_RUN_ID
    task86["training_runtime"].update(
        {
            "schema": "task161_c_training_runtime_v1",
            "run_id": TASK161_RUN_ID,
            "run_root": str(TASK161_RUN_ROOT / "runtime"),
            "ipc_parent": str(TASK161_IPC_ROOT),
            "tmp_parent": str(TASK161_TMP_ROOT),
            "ray_temp_dir": str(TASK161_IPC_ROOT / "ray"),
            "max_optimizer_updates": 5,
            "max_rollouts": 80,
        }
    )
    task86["runtime_root"] = str(TASK161_RUN_ROOT / "runtime")

    trainer = config["trainer"]
    trainer.update(
        {
            "project_name": "task161_task86_seed17",
            "run_name": "task161_c_hindsight_rlsd_seed17",
            "ckpt_path": str(TASK161_RUN_ROOT / "checkpoints"),
            "export_path": str(TASK161_RUN_ROOT / "exports"),
        }
    )
    trainer["turn_credit"]["accounting_path"] = str(TASK161_RUN_ROOT / "metrics/accounting.jsonl")
    trainer["turn_credit"]["provenance_path"] = str(TASK161_RUN_ROOT / "metrics/provenance.jsonl")
    trainer["terminal_rlsd"]["evidence_dir"] = str(TASK161_RUN_ROOT / "metrics/terminal_rlsd_evidence")

    bindings = task86["source_file_sha256"]
    for name, binding in bindings.items():
        path = Path(binding["path"]).resolve(strict=True)
        binding["path"] = str(path)
        binding["sha256"] = sha256_file(path)
    bindings["task161_trainer_entry"] = {
        "path": str(PROJECT_ROOT / "scripts/turn_credit_pilot_train.py"),
        "sha256": sha256_file(PROJECT_ROOT / "scripts/turn_credit_pilot_train.py"),
    }
    bindings["task161_training_contract"] = {
        "path": str(PROJECT_ROOT / "src/terminal_rlsd/task160_training.py"),
        "sha256": sha256_file(PROJECT_ROOT / "src/terminal_rlsd/task160_training.py"),
    }
    bindings["task161_config_materializer"] = {
        "path": str(PROJECT_ROOT / "scripts/task161_c_prepare.py"),
        "sha256": sha256_file(PROJECT_ROOT / "scripts/task161_c_prepare.py"),
    }
    bindings["task161_runner"] = {
        "path": str(PROJECT_ROOT / "scripts/task161_c_train_runner.py"),
        "sha256": sha256_file(PROJECT_ROOT / "scripts/task161_c_train_runner.py"),
    }
    for name, binding in bindings.items():
        path = Path(binding["path"]).resolve(strict=True)
        if sha256_file(path) != binding["sha256"]:
            raise RuntimeError(f"Task161 source file binding mismatch: {name}")

    TASK161_ARTIFACT_ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    config_bytes = (json.dumps(config, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    _write_exclusive(config_path, config)
    config_sha = sha256_bytes(config_bytes)

    manifest = {
        "schema": "TASK161_C_CONFIG_MANIFEST_V1",
        "status": "PREPARED_PENDING_SEPARATE_GPU_EXECUTION_RELEASE",
        "run_id": TASK161_RUN_ID,
        "execution_commit": expected_commit,
        "resolved_config_path": str(config_path),
        "resolved_config_sha256": config_sha,
        "source_task160_config_sha256": EXPECTED_BASE_CONFIG_SHA256,
        "model_tree_sha256": TASK117_MODEL_TREE_SHA256,
        "task86_schedule_sha256": TASK86_SCHEDULE_SHA256,
        "task86_train_parquet_sha256": TASK86_TRAIN_PARQUET_SHA256,
        "expected_updates": 5,
        "max_rollouts": 80,
        "planned_run_root": str(TASK161_RUN_ROOT),
        "planned_claim_path": str(TASK161_CLAIM),
        "planned_run_started_path": str(TASK161_STARTED),
        "planned_one_shot_marker_path": str(TASK161_CONSUMED),
        "claim_created": False,
        "run_started": False,
        "one_shot_consumed": False,
        "gpu_started": False,
    }
    _write_exclusive(manifest_path, manifest)

    authorization_draft = {
        "schema": "TASK161_C_GPU_AUTHORIZATION_V1",
        "status": "PENDING_SEPARATE_GPU_EXECUTION_RELEASE",
        "authorization_id": None,
        "run_id": TASK161_RUN_ID,
        "authorized_by": None,
        "authorization_source": None,
        "approved_at_unix": None,
        "expires_at_unix": None,
        "execution_commit": expected_commit,
        "resolved_config_sha256": config_sha,
        "model_tree_sha256": TASK117_MODEL_TREE_SHA256,
        "task86_schedule_sha256": TASK86_SCHEDULE_SHA256,
        "gpu_indices": list(range(8)),
        "full_machine_exclusive_8x4090": True,
        "max_optimizer_updates": 5,
        "max_rollouts": 80,
        "scope": "single Task161-C five-update Hindsight+RLSD run; no A/B training",
        "signature": None,
        "note": "Unsigned draft only; no authorization, Claim, or execution is created by this file.",
    }
    _write_exclusive(auth_draft_path, authorization_draft)
    return {
        "status": "PREPARED_PENDING_SEPARATE_GPU_EXECUTION_RELEASE",
        "run_id": TASK161_RUN_ID,
        "execution_commit": expected_commit,
        "resolved_config_path": str(config_path),
        "resolved_config_sha256": config_sha,
        "manifest_path": str(manifest_path),
        "authorization_draft_path": str(auth_draft_path),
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
