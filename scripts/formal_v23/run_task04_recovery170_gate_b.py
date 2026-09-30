#!/usr/bin/env python3
"""Verify the sealed Protocol170 inventory and scientific config."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
from datetime import datetime, timezone
from pathlib import Path

from verify_task04_recovery170_bundle import verify_bundle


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
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--source-commit")
    parser.add_argument("--attestation", type=Path, required=True)
    args = parser.parse_args()
    report = verify_bundle(args.root.resolve(strict=True), args.inventory.resolve(strict=True), args.source_commit)
    payload = {
        **report,
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
    }
    encoded = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode()
    write_exclusive(args.attestation, encoded)
    print(json.dumps({**payload, "attestation_sha256": hashlib.sha256(encoded).hexdigest()}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
