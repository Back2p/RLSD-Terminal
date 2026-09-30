#!/usr/bin/env python3
"""Build a Git-bound Protocol169 source/runtime bundle inventory."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any


EVIDENCE_PREFIX = "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/"
INVENTORY_RELATIVE = EVIDENCE_PREFIX + "manifests/task04_execution_bundle_recovery169_gate_e_process_match_sha256.json"
EXACT_FILES = {
    "codex/CURRENT_TASK.md",
    "docs/167_TASK04_LR_LOW_MODEL_FREE_RESOURCE_GATE_RECOVERY.md",
    "docs/169_TASK04_LR_LOW_TRANSPORT_SAFE_DISPATCH_RECOVERY.md",
    "scripts/formal_v23/build_task04_recovery169_bundle_inventory.py",
    "scripts/formal_v23/task04_lr_low_recovery169_contract.py",
    "scripts/formal_v23/task04_lr_low_recovery169_dispatcher.py",
    "scripts/formal_v23/task04_lr_low_recovery169_wrapper.py",
    "scripts/formal_v23/audit_task04_recovery169_remote.py",
    "scripts/formal_v23/run_task04_recovery169_canaries.py",
    "scripts/formal_v23/verify_task04_recovery169_bundle.py",
    "scripts/formal_v23/run_task04_recovery169_gate_a.py",
    "tests/test_task04_lr_low_recovery169.py",
    "tests/test_task04_lr_low_recovery167.py",
    "tests/test_task04_lr_low_recovery166.py",
    "tests/test_task04_grpo_lr_model_free.py",
}
TASK03_TEST_DEPENDENCY_FILES = {
    "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/configs/task03_resolved.json",
    "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/manifests/task03_premodel_manifest.json",
    "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/manifests/task03_rollout_seed_map.json",
    "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/manifests/task03_training_schedule.json",
    "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/runtime/task03_eval.py",
    "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/runtime/turn_credit_pilot_train.py",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def included(path: str) -> bool:
    return path != INVENTORY_RELATIVE and (
        path in EXACT_FILES
        or path in TASK03_TEST_DEPENDENCY_FILES
        or path.startswith("scripts/formal_v23/")
        or path.startswith(EVIDENCE_PREFIX)
    )


def build_inventory(repo: Path, source_commit: str, bundle_root: str) -> dict[str, Any]:
    tracked = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", source_commit],
        cwd=repo, check=True, capture_output=True, text=True,
    ).stdout.splitlines()
    paths = sorted(path for path in tracked if included(path) and path != INVENTORY_RELATIVE)
    if not EXACT_FILES.issubset(paths):
        missing = sorted(EXACT_FILES - set(paths))
        raise ValueError(f"Protocol169 source set is incomplete in source commit: {missing}")
    if not TASK03_TEST_DEPENDENCY_FILES.issubset(paths):
        missing = sorted(TASK03_TEST_DEPENDENCY_FILES - set(paths))
        raise ValueError(f"frozen TASK03 test dependency set is incomplete in source commit: {missing}")
    files = []
    for rel in paths:
        path = repo / rel
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"source file is absent or symlinked: {rel}")
        committed_blob = subprocess.run(
            ["git", "rev-parse", f"{source_commit}:{rel}"], cwd=repo,
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        actual_blob = subprocess.run(
            ["git", "hash-object", str(path)], cwd=repo,
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        if committed_blob != actual_blob:
            raise ValueError(f"working-tree bytes differ from source commit for {rel}")
        files.append({
            "path": rel,
            "git_blob_sha": committed_blob,
            "size_bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        })
    return {
        "status": "TASK04_RECOVERY169_EXECUTION_BUNDLE_HASH_VERIFIED",
        "protocol": 169,
        "source_git_commit": source_commit,
        "bundle_root": bundle_root,
        "inventory_excluded_from_self_hash": INVENTORY_RELATIVE,
        "inherited_protocol167_inventory_sha256": "009fa1cfd4343ebc78c2aa90af80a286860dfd9aa9ed782172ed5bcd49950f63",
        "verified_file_count": len(files),
        "files": files,
    }


def write_exclusive(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    dirfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dirfd)
    finally:
        os.close(dirfd)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--bundle-root", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    record = build_inventory(args.repo.resolve(), args.source_commit, args.bundle_root)
    payload = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()
    write_exclusive(args.output, payload)
    print(json.dumps({
        "status": record["status"],
        "source_git_commit": record["source_git_commit"],
        "verified_file_count": record["verified_file_count"],
        "inventory_sha256": hashlib.sha256(payload).hexdigest(),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
