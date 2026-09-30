#!/usr/bin/env python3
"""Run the complete pinned-Python model-free TASK04 test suite."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_exclusive(path: Path, payload: bytes) -> None:
    if path.exists() or path.is_symlink():
        raise RuntimeError(f"Gate A evidence already exists: {path}")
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
    parser.add_argument("--attestation", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    if socket.gethostname() != "lh4090-node031" or not PYTHON.is_file() or not os.access(PYTHON, os.X_OK):
        raise SystemExit("Protocol171 Gate A requires the pinned Python runtime on lh4090-node031")
    env = dict(os.environ)
    env.update({"PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1"})
    command = [str(PYTHON), "-B", "-m", "unittest", "discover", "-s", "tests", "-p", "test_task04*.py"]
    result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True)
    output = (result.stdout + result.stderr).strip()
    match = re.search(r"Ran (\d+) tests?", output)
    count = int(match.group(1)) if match else None
    failure_match = re.search(r"FAILED \(([^)]*)\)", output)
    failure_summary = failure_match.group(1) if failure_match else None
    failure_counts = [int(value) for value in re.findall(r"(?:failures|errors)=(\d+)", failure_summary or "")]
    failed_count = sum(failure_counts) if failure_summary is not None else (0 if result.returncode == 0 else None)
    payload = {
        "status": "TASK04_RECOVERY171_GATE_A_MODEL_FREE_TESTS_PASS" if result.returncode == 0 and count and failed_count == 0 else "TASK04_RECOVERY171_GATE_A_MODEL_FREE_TESTS_FAIL",
        "protocol": 171,
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "python": sys.version.split()[0],
        "python_path": str(PYTHON),
        "root": str(root),
        "command": command,
        "returncode": result.returncode,
        "tests_run": count,
        "tests_failed": failed_count,
        "failure_summary": failure_summary,
        "unittest_output": output,
        "model_free": True,
        "authorization_created": False,
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
        "checkpoint_or_export": False,
    }
    encoded = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode("utf-8")
    write_exclusive(args.attestation, encoded)
    print(json.dumps({**payload, "attestation_sha256": hashlib.sha256(encoded).hexdigest()}, sort_keys=True))
    return 0 if payload["status"].endswith("PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main())
