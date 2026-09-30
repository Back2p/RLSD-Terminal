#!/usr/bin/env python3
"""Run the full frozen TASK04 model-free unittest suite in the pinned runtime."""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    command = [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-p", "test_task04*.py"]
    result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True)
    output = (result.stdout + result.stderr).strip()
    match = re.search(r"Ran (\d+) tests?", output)
    count = int(match.group(1)) if match else None
    payload = {
        "status": "TASK04_RECOVERY169_GATE_A_MODEL_FREE_TESTS_PASS" if result.returncode == 0 and count else "TASK04_RECOVERY169_GATE_A_MODEL_FREE_TESTS_FAIL",
        "protocol": 169,
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "python": sys.version.split()[0],
        "root": str(root),
        "command": command,
        "returncode": result.returncode,
        "tests_run": count,
        "tests_failed": 0 if result.returncode == 0 and count else None,
        "unittest_output": output,
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
    }
    print(json.dumps(payload, sort_keys=True))
    return 0 if payload["status"].endswith("PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main())
