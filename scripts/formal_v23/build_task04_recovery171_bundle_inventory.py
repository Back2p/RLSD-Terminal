#!/usr/bin/env python3
"""Create a Git-blob-verified enabled source inventory for Protocol172."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any


EVIDENCE_PREFIX = "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/"
INVENTORY_RELATIVE = EVIDENCE_PREFIX + "manifests/task04_execution_bundle_recovery172_v5_enabled_r2_sha256.json"
HEX40 = re.compile(r"^[0-9a-f]{40}$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def git_output(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def build_inventory(repo: Path, source_commit: str, bundle_root: str) -> dict[str, Any]:
    if not HEX40.fullmatch(source_commit):
        raise ValueError("source commit must be a full lowercase Git SHA")
    tracked = git_output(repo, "ls-tree", "-r", "--name-only", source_commit).splitlines()
    required = (
        "docs/171_TASK04_LR_LOW_V5_REAL_PATH_MODEL_FREE_QUALIFICATION.md",
        "docs/172_TASK04_LR_LOW_V5_ENABLED_EXECUTION.md",
        "scripts/formal_v23/task04_lr_low_recovery171_runtime_env.py",
        "tests/test_task04_lr_low_recovery171.py",
        "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/task04_lr_low_recovery171_runtime_environment_diff.json",
    )
    if any(path not in tracked for path in required):
        raise ValueError("Protocol172 source commit lacks required protocol/test/runtime-contract/report files")
    paths = sorted(path for path in tracked if path != INVENTORY_RELATIVE)
    files = []
    for rel in paths:
        path = repo / rel
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"source file is absent or symlinked: {rel}")
        committed_blob = git_output(repo, "rev-parse", f"{source_commit}:{rel}")
        actual_blob = git_output(repo, "hash-object", str(path))
        if committed_blob != actual_blob:
            raise ValueError(f"working-tree bytes differ from source commit for {rel}")
        files.append({
            "path": rel,
            "git_blob_sha": committed_blob,
            "size_bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        })
    return {
        "status": "TASK04_RECOVERY172_ENABLED_EXECUTION_BUNDLE_HASH_VERIFIED",
        "protocol": 172,
        "source_git_commit": source_commit,
        "bundle_root": bundle_root,
        "inventory_excluded_from_self_hash": INVENTORY_RELATIVE,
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
    encoded = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode("utf-8")
    write_exclusive(args.output, encoded)
    print(json.dumps({
        "status": record["status"],
        "source_git_commit": record["source_git_commit"],
        "verified_file_count": record["verified_file_count"],
        "inventory_sha256": hashlib.sha256(encoded).hexdigest(),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
