#!/usr/bin/env python3
"""Run one frozen verifier once and emit a fail-closed structured receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any

from task133_contract import Task133ContractError, classify_result, validate_config


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_exclusive(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", required=True, choices=("pristine", "reference"))
    parser.add_argument("--test-file", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--reward-file", type=Path, required=True)
    args = parser.parse_args()

    evidence = args.evidence_dir
    evidence.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    config: dict[str, Any] = json.loads(args.config.read_text(encoding="utf-8"))
    validate_config(config)
    observed_test_sha = sha256_file(args.test_file)
    expected_test_sha = config["verifier"]["sha256"]
    if observed_test_sha != expected_test_sha:
        raise SystemExit("frozen verifier source hash mismatch")

    junit_path = evidence / "verifier.junit.xml"
    stdout_path = evidence / "verifier.stdout.txt"
    stderr_path = evidence / "verifier.stderr.txt"
    returncode_path = evidence / "pytest.returncode.txt"
    timeout_seconds = 600
    command = [
        sys.executable, "-S", "-m", "pytest", str(args.test_file), "-v",
        "-p", "no:cacheprovider", "--junitxml", str(junit_path), "--tb=short",
    ]
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONPATH": "/task133-pytest-compat:/task133-deps:/task133",
        "PYTHONNOUSERSITE": "1",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "NO_COLOR": "1",
        "LANG": "C.UTF-8",
    }
    timed_out = False
    try:
        result = subprocess.run(
            command, cwd="/home/user", env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout_seconds,
            check=False,
        )
        pytest_rc = result.returncode
        stdout_bytes, stderr_bytes = result.stdout, result.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        pytest_rc = 124
        stdout_bytes = exc.stdout if isinstance(exc.stdout, bytes) else b""
        stderr_bytes = exc.stderr if isinstance(exc.stderr, bytes) else b""
    write_exclusive(stdout_path, stdout_bytes)
    write_exclusive(stderr_path, stderr_bytes)
    write_exclusive(returncode_path, f"{pytest_rc}\n".encode("ascii"))

    xml_text = junit_path.read_text(encoding="utf-8", errors="strict") if junit_path.is_file() else None
    stdout_text = stdout_bytes.decode("utf-8", errors="replace")
    if timed_out:
        classification: dict[str, Any] = {
            "status": "INVALID_TIMEOUT", "reason": "pytest exceeded the fixed timeout", "reward": None,
        }
    else:
        classification = classify_result(
            config=config, junit_xml=xml_text, returncode=pytest_rc,
            stdout=stdout_text, phase=args.phase,
        )

    expected_status, expected_reward = (
        ("VALID_NEGATIVE", "0") if args.phase == "pristine"
        else ("VALID_POSITIVE", "1")
    )
    valid = classification.get("status") == expected_status and classification.get("reward") == expected_reward
    receipt = {
        "schema": "TASK133_VERIFIER_ADAPTER_RESULT_V1",
        "task_id": config["task_id"],
        "phase": args.phase,
        "mode": "synthetic-e2e" if config.get("synthetic_only") is True else "production",
        "status": classification.get("status", "INVALID"),
        "reward": classification.get("reward"),
        "reward_written": bool(valid),
        "test_sha256": observed_test_sha,
        "expected_test_count": config["verifier"]["expected_case_count"],
        "expected_case_id_sha256": config["verifier"]["expected_case_id_sha256"],
        "pytest_returncode": pytest_rc,
        "timed_out": timed_out,
        "junit_sha256": sha256_file(junit_path) if junit_path.is_file() else None,
        "stdout_sha256": sha256_file(stdout_path),
        "stderr_sha256": sha256_file(stderr_path),
        "classification": classification,
        "duration_seconds": round(time.monotonic() - started, 3),
        "python_version": sys.version.split()[0],
    }
    write_exclusive(evidence / "verifier_adapter_result.json", json.dumps(
        receipt, sort_keys=True, separators=(",", ":")
    ).encode("utf-8") + b"\n")
    if valid:
        write_exclusive(args.reward_file, f"{expected_reward}\n".encode("ascii"))
        print(json.dumps({"status": expected_status, "reward": expected_reward}, sort_keys=True))
        return 0
    print(json.dumps({"status": classification.get("status", "INVALID"), "reward": None}, sort_keys=True))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
