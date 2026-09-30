#!/usr/bin/env python3
"""Stdlib-only Protocol170 fixture executor; never a scientific launcher."""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
from datetime import datetime, timezone
from pathlib import Path


FIXTURE_ROOT = Path("/mnt/data/ywj/formal_v23_task04_transport170/protocol170_v5_bridge_fixture")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
ALLOWED_CASES = {"gate_d", "gate_e_disconnect", "gate_e_postaccept_failure"}


def atomic_create_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(payload, stream, sort_keys=True, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state-dir", required=True, type=Path)
    parser.add_argument("--identity-sha256", required=True)
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--exit-code", type=int, default=0)
    args = parser.parse_args()
    if socket.gethostname() != "lh4090-node031":
        raise SystemExit("fixture executor must run on lh4090-node031")
    if args.case_id not in ALLOWED_CASES or not HEX64.fullmatch(args.identity_sha256) or not 0 <= args.exit_code <= 125:
        raise SystemExit("invalid fixture identity or exit code")
    root = FIXTURE_ROOT.resolve()
    state = args.state_dir.resolve()
    if state == root or root not in state.parents or state.name != args.case_id:
        raise SystemExit("fixture executor path is outside its isolated test namespace")
    marker = {
        "protocol": 170,
        "status": "FAKE_EXECUTOR_COMPLETED" if args.exit_code == 0 else "FAKE_EXECUTOR_EXIT_NONZERO",
        "operation": "stdlib_fake_executor_only",
        "host": socket.gethostname(),
        "utc": datetime.now(timezone.utc).isoformat(),
        "fixture_case_id": args.case_id,
        "identity_sha256": args.identity_sha256,
        "execution_count": 1,
        "exit_code": args.exit_code,
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
    }
    atomic_create_json(state / "FAKE_EXECUTOR_EXECUTION.json", marker)
    return args.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
