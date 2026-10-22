#!/usr/bin/env python3
"""Run the frozen pytest assertions without the test.sh network bootstrap."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from importlib import metadata

from task128_verifier_contract import VerifierContractError, parse_pytest_summary


EXPECTED_TEST_SHA256 = "4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15"
EXPECTED_PYTHON = "3.12.15"
EXPECTED_DISTRIBUTIONS = {
    "pytest": "8.4.1",
    "pluggy": "1.6.0",
    "iniconfig": "2.3.0",
    "packaging": "25.0",
    "pygments": "2.19.2",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_exclusive(path: Path, text: str) -> None:
    with path.open("x", encoding="utf-8") as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())


def write_json_exclusive(path: Path, value: dict[str, object]) -> None:
    write_exclusive(path, json.dumps(value, sort_keys=True, indent=2) + "\n")


def classify_pytest_result(returncode: int, stdout: str) -> tuple[dict[str, int | str | float], str]:
    """Map only complete four-pass/four-fail pytest outcomes to binary reward."""
    if returncode == 0:
        return parse_pytest_summary(stdout, expected_count=4, expected_kind="passed"), "1"
    if returncode == 1:
        return parse_pytest_summary(stdout, expected_count=4, expected_kind="failed"), "0"
    raise VerifierContractError(f"pytest returned infrastructure/error code {returncode}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-file", type=Path, required=True)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--reward-file", type=Path, required=True)
    args = parser.parse_args()
    evidence = args.evidence_dir
    test_file = args.test_file
    if str(test_file) != "/tests/test_final_state.py" or not test_file.is_file():
        raise RuntimeError("frozen verifier path is missing or unexpected")
    observed_test_sha = sha256(test_file)
    if observed_test_sha != EXPECTED_TEST_SHA256:
        raise RuntimeError("frozen verifier SHA256 mismatch")
    if sys.version.split()[0] != EXPECTED_PYTHON:
        raise RuntimeError("container Python version differs from the frozen Task125 image")
    observed_distributions = {name: metadata.version(name) for name in EXPECTED_DISTRIBUTIONS}
    if observed_distributions != EXPECTED_DISTRIBUTIONS:
        raise RuntimeError("offline pytest distribution inventory mismatch")
    if any("site-packages" in path for path in sys.path):
        raise RuntimeError("system site-packages leaked into isolated verifier adapter")

    command = [sys.executable, "-S", "-m", "pytest", str(test_file), "-v"]
    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": "/home/user",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONPATH": "/task128-deps",
        "PYTHONNOUSERSITE": "1",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    result = subprocess.run(
        command,
        cwd="/home/user",
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=300,
        check=False,
    )
    write_exclusive(evidence / "verifier.stdout.txt", result.stdout)
    write_exclusive(evidence / "verifier.stderr.txt", result.stderr)
    write_exclusive(evidence / "pytest.returncode.txt", f"{result.returncode}\n")
    try:
        pytest_summary, reward = classify_pytest_result(result.returncode, result.stdout)
    except VerifierContractError as exc:
        write_json_exclusive(evidence / "verifier_adapter_result.json", {
            "schema": "TASK128_VERIFIER_ADAPTER_RESULT_V1",
            "status": "PYTEST_EXECUTION_INVALID",
            "test_sha256": observed_test_sha,
            "python": sys.version.split()[0],
            "distributions": observed_distributions,
            "command": command,
            "cwd": "/home/user",
            "pytest_returncode": result.returncode,
            "reason": str(exc),
            "reward_written": False,
        })
        return 51

    write_json_exclusive(evidence / "verifier_adapter_result.json", {
        "schema": "TASK128_VERIFIER_ADAPTER_RESULT_V1",
        "status": "VALID_NEGATIVE" if reward == "0" else "VALID_POSITIVE",
        "test_sha256": observed_test_sha,
        "python": sys.version.split()[0],
        "distributions": observed_distributions,
        "command": command,
        "cwd": "/home/user",
        "pytest_returncode": result.returncode,
        "pytest_summary": pytest_summary,
        "reward": reward,
        "pytest_plugin_autoload": False,
        "network_downloads": 0,
    })
    write_exclusive(args.reward_file, reward + "\n")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"TASK128_VERIFIER_ADAPTER_ERROR={type(exc).__name__}:{exc}", file=sys.stderr)
        raise SystemExit(52)
