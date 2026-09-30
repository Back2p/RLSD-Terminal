#!/usr/bin/env python3
"""Build the deterministic Protocol171 scientific-runtime parity record."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from task04_lr_low_recovery171_runtime_env import build_runtime_environment_diff


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/task04_lr_low_recovery171_runtime_environment_diff.json"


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
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument("--bundle-root", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    repo = args.repo.resolve(strict=True)
    bundle = (args.bundle_root or repo).resolve(strict=True)
    report = build_runtime_environment_diff(repo, bundle)
    if report["status"] != "TASK04_RECOVERY171_RUNTIME_ENVIRONMENT_PARITY_PASS":
        print(json.dumps(report, sort_keys=True))
        return 1
    report["report_schema"] = "TASK04_RECOVERY171_RUNTIME_ENVIRONMENT_DIFF_V1"
    encoded = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode("utf-8")
    write_exclusive(args.output, encoded)
    print(json.dumps({
        "status": report["status"],
        "pythonpath_entry_count": report["pythonpath_entry_count"],
        "runtime_environment_sha256": hashlib.sha256(encoded).hexdigest(),
        "differences": report["differences"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
