#!/usr/bin/env python3
"""Run the frozen Verifier once and score reconciled JUnit + pytest evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from importlib import metadata

from task130_verifier_contract import classify_result


EXPECTED_TEST_SHA256 = "4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15"
EXPECTED_PYTHON = "3.12.15"
EXPECTED_DISTRIBUTIONS = {
    "pytest": "8.4.1", "pluggy": "1.6.0", "iniconfig": "2.3.0",
    "packaging": "25.0", "pygments": "2.19.2",
}
SYNTHETIC_CASE_FILE = "TASK130_SYNTHETIC_CASE.json"
SYNTHETIC_FAULTS = {"none", "missing-xml", "corrupt-xml", "returncode-mismatch", "console-mismatch"}
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_exclusive(path: Path, payload: str) -> None:
    with path.open("x", encoding="utf-8") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def write_result(path: Path, result: dict[str, object]) -> None:
    write_exclusive(path, json.dumps(result, sort_keys=True, indent=2) + "\n")


def dependencies() -> dict[str, str]:
    observed = {name: metadata.version(name) for name in EXPECTED_DISTRIBUTIONS}
    if observed != EXPECTED_DISTRIBUTIONS:
        raise RuntimeError("offline pytest distribution inventory mismatch")
    return observed


def synthetic_contract(test_file: Path) -> dict[str, object]:
    contract_path = Path("/tests") / SYNTHETIC_CASE_FILE
    if str(test_file) != "/tests/test_case.py" or not test_file.is_file() or not contract_path.is_file():
        raise RuntimeError("synthetic case files are missing or use unexpected paths")
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    if contract.get("schema") != "TASK130_SYNTHETIC_CASE_V1":
        raise RuntimeError("synthetic contract schema mismatch")
    if contract.get("test_file_sha256") != sha256(test_file):
        raise RuntimeError("synthetic test fixture SHA256 mismatch")
    case_id = contract.get("case_id")
    if not isinstance(case_id, str) or not case_id.startswith("synthetic-"):
        raise RuntimeError("synthetic case identity invalid")
    if contract.get("phase") not in {"pristine", "reference"}:
        raise RuntimeError("synthetic phase is invalid")
    case_ids = contract.get("expected_case_id_sha256")
    if (not isinstance(case_ids, list) or len(case_ids) != 4
            or any(not isinstance(value, str) or not _SHA256_RE.fullmatch(value) for value in case_ids)
            or len(set(case_ids)) != 4):
        raise RuntimeError("synthetic expected testcase identity set is invalid")
    allowlist = contract.get("negative_absence_allowlist", {})
    if not isinstance(allowlist, dict) or any(
        not isinstance(key, str) or not _SHA256_RE.fullmatch(key)
        or not isinstance(value, str) or not _SHA256_RE.fullmatch(value)
        for key, value in allowlist.items()
    ):
        raise RuntimeError("synthetic negative-case policy is invalid")
    return contract


def apply_synthetic_fault(fault: str, stdout: str, returncode: int, xml_path: Path) -> tuple[str, int]:
    """Inject parser-boundary faults only in the explicitly synthetic E2E mode."""
    if fault == "missing-xml":
        xml_path.unlink(missing_ok=True)
    elif fault == "corrupt-xml":
        xml_path.write_text("<testsuites><testsuite", encoding="utf-8")
    elif fault == "returncode-mismatch":
        return stdout, 1 if returncode == 0 else 0
    elif fault == "console-mismatch":
        stdout += "\n============================== 4 failed in 0.01s ==============================\n"
    return stdout, returncode


def run(args: argparse.Namespace) -> tuple[dict[str, object], int]:
    evidence = args.evidence_dir
    evidence.mkdir(parents=True, exist_ok=True)
    if args.reward_file.exists():
        raise RuntimeError("reward output already exists; refusing overwrite")
    if any("site-packages" in entry for entry in sys.path):
        raise RuntimeError("system site-packages leaked into isolated verifier adapter")
    if sys.version.split()[0] != EXPECTED_PYTHON:
        raise RuntimeError("container Python version differs from the frozen Task125 image")
    observed_distributions = dependencies()

    expected_case_ids = None
    negative_allowlist = None
    if args.mode == "production":
        if args.synthetic_fault != "none":
            raise RuntimeError("fault injection is prohibited in production mode")
        if str(args.test_file) != "/tests/test_final_state.py" or not args.test_file.is_file():
            raise RuntimeError("frozen verifier path is missing or unexpected")
        observed_test_sha = sha256(args.test_file)
        if observed_test_sha != EXPECTED_TEST_SHA256:
            raise RuntimeError("frozen verifier SHA256 mismatch")
        phase = args.phase
        case_id = "f592bd63-frozen-verifier"
        fault = "none"
    else:
        if args.synthetic_fault not in SYNTHETIC_FAULTS:
            raise RuntimeError("synthetic fault mode is invalid")
        synthetic = synthetic_contract(args.test_file)
        observed_test_sha = sha256(args.test_file)
        phase = str(synthetic["phase"])
        if args.phase != phase:
            raise RuntimeError("synthetic CLI phase differs from its bound contract")
        expected_case_ids = synthetic["expected_case_id_sha256"]
        negative_allowlist = synthetic["negative_absence_allowlist"]
        case_id = str(synthetic["case_id"])
        fault = args.synthetic_fault

    xml_path = evidence / "verifier.junit.xml"
    stdout_path = evidence / "verifier.stdout.txt"
    stderr_path = evidence / "verifier.stderr.txt"
    returncode_path = evidence / "pytest.returncode.txt"
    if any(path.exists() for path in (xml_path, stdout_path, stderr_path, returncode_path,
                                      evidence / "verifier_adapter_result.json")):
        raise RuntimeError("verifier evidence path already contains output")

    command = [sys.executable, "-S", "-m", "pytest", str(args.test_file), "-v", f"--junitxml={xml_path}"]
    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": "/home/user", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
        "PYTHONPATH": "/task130-deps", "PYTHONNOUSERSITE": "1",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONDONTWRITEBYTECODE": "1",
        "NO_COLOR": "1",
    }
    timeout = False
    try:
        process = subprocess.run(
            command, cwd="/home/user", env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            timeout=300, check=False,
        )
        stdout, stderr, actual_returncode = process.stdout, process.stderr, process.returncode
    except subprocess.TimeoutExpired as exc:
        timeout = True
        stdout = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode(errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        actual_returncode = 124

    if fault != "none":
        stdout, actual_returncode = apply_synthetic_fault(fault, stdout, actual_returncode, xml_path)
    write_exclusive(stdout_path, stdout)
    write_exclusive(stderr_path, stderr)
    write_exclusive(returncode_path, f"{actual_returncode}\n")
    xml_text = xml_path.read_text(encoding="utf-8", errors="replace") if xml_path.is_file() else None

    if timeout:
        classification: dict[str, object] = {
            "status": "INVALID_TIMEOUT", "reason": "pytest timed out", "reward": None,
        }
    else:
        classification = classify_result(
            junit_xml=xml_text, returncode=actual_returncode, stdout=stdout,
            phase=phase, expected_case_id_sha256=expected_case_ids,
            negative_absence_allowlist=negative_allowlist, expected_count=4,
        )
    valid = classification.get("status") in {"VALID_POSITIVE", "VALID_NEGATIVE"}
    adapter_result: dict[str, object] = {
        "schema": "TASK130_VERIFIER_ADAPTER_RESULT_V1",
        "mode": args.mode,
        "phase": phase,
        "case_id": case_id,
        "status": classification["status"],
        "reason": classification.get("reason"),
        "test_sha256": observed_test_sha,
        "python": sys.version.split()[0],
        "distributions": observed_distributions,
        "command": command,
        "cwd": "/home/user",
        "pytest_returncode": actual_returncode,
        "junit_present": xml_path.is_file(),
        "junit_sha256": sha256(xml_path) if xml_path.is_file() else None,
        "stdout_sha256": sha256(stdout_path),
        "stderr_sha256": sha256(stderr_path),
        "classification": classification,
        "reward": classification.get("reward") if valid else None,
        "reward_written": False,
        "pytest_plugin_autoload": False,
        "network_downloads": 0,
        "fault_injection": fault if args.mode == "synthetic-e2e" else None,
    }
    result_path = evidence / "verifier_adapter_result.json"
    if valid:
        write_exclusive(args.reward_file, str(classification["reward"]) + "\n")
        adapter_result["reward_written"] = True
    write_result(result_path, adapter_result)
    if valid:
        return adapter_result, 0
    return adapter_result, 51


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("production", "synthetic-e2e"), default="production")
    parser.add_argument("--phase", choices=("pristine", "reference"), required=True)
    parser.add_argument("--test-file", type=Path, required=True)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--reward-file", type=Path, required=True)
    parser.add_argument("--synthetic-fault", choices=sorted(SYNTHETIC_FAULTS), default="none")
    args = parser.parse_args()
    try:
        result, exit_code = run(args)
        print(json.dumps(result, sort_keys=True, ensure_ascii=False))
        return exit_code
    except Exception as exc:
        record = {
            "schema": "TASK130_VERIFIER_ADAPTER_RESULT_V1",
            "mode": args.mode,
            "phase": args.phase,
            "status": "INVALID_PREEXECUTION",
            "reason": f"{type(exc).__name__}: {str(exc)[:500]}",
            "reward": None,
            "reward_written": False,
        }
        try:
            args.evidence_dir.mkdir(parents=True, exist_ok=True)
            write_result(args.evidence_dir / "verifier_adapter_result.json", record)
        except Exception:
            pass
        print(json.dumps(record, sort_keys=True), file=sys.stderr)
        return 52


if __name__ == "__main__":
    raise SystemExit(main())
