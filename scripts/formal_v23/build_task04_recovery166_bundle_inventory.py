#!/usr/bin/env python3
"""Seal the exact Git-tracked source set used by the Protocol 166 bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any


EVIDENCE_PREFIX = "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/"
INVENTORY_RELATIVE = EVIDENCE_PREFIX + "manifests/task04_execution_bundle_recovery166_final_sha256.json"
EXACT_FILES = {
    "codex/CURRENT_TASK.md",
    "docs/166_TASK04_LR_LOW_FINAL_ONLY_CONTRACT_RECOVERY.md",
    "tests/test_task04_grpo_lr_model_free.py",
    "tests/test_task04_lr_low_recovery166.py",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def included(path: str) -> bool:
    return (
        path in EXACT_FILES
        or path == INVENTORY_RELATIVE
        or path.startswith("scripts/formal_v23/")
        or path.startswith(EVIDENCE_PREFIX)
    )


def build_inventory(repo: Path, source_commit: str, bundle_root: str) -> dict[str, Any]:
    listed = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", source_commit],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    paths = sorted(path for path in listed if included(path) and path != INVENTORY_RELATIVE)
    if not paths or not EXACT_FILES.issubset(paths):
        raise ValueError("Git source commit does not contain the complete Protocol 166 source set")
    files = []
    for rel in paths:
        path = repo / rel
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"source file is missing or symlinked: {rel}")
        committed_blob = subprocess.run(
            ["git", "rev-parse", f"{source_commit}:{rel}"],
            cwd=repo,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        actual_blob = subprocess.run(
            ["git", "hash-object", str(path)],
            cwd=repo,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        if actual_blob != committed_blob:
            raise ValueError(f"working tree differs from source commit at {rel}")
        files.append({
            "path": rel,
            "git_blob_sha": committed_blob,
            "size_bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        })
    return {
        "status": "TASK04_RECOVERY166_EXECUTION_BUNDLE_HASH_VERIFIED",
        "protocol": 166,
        "source_git_commit": source_commit,
        "bundle_root": bundle_root,
        "inventory_excluded_from_self_hash": INVENTORY_RELATIVE,
        "verified_file_count": len(files),
        "files": files,
    }


def write_exclusive(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    dirfd = os.open(path.parent, os.O_RDONLY)
    os.fsync(dirfd)
    os.close(dirfd)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--bundle-root", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    record = build_inventory(args.repo.resolve(), args.source_commit, args.bundle_root)
    data = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()
    write_exclusive(args.output, data)
    print(json.dumps({
        "status": record["status"],
        "source_git_commit": record["source_git_commit"],
        "verified_file_count": record["verified_file_count"],
        "inventory_sha256": hashlib.sha256(data).hexdigest(),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
