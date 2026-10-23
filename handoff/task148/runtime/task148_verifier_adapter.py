#!/usr/bin/env python3
"""Task148/149 phase adapter using the frozen Task144 per-case contract."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from task148_contract import classify_result
from task148_policy import Task148PolicyError, observe_output_state, validate_runtime_sources


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_exclusive(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def canonical_json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8") + b"\n"


def _reference_mount(phase: str, config: dict) -> tuple[dict, Path | None]:
    root = Path("/task137-reference")
    script = root / "solve.sh"
    mounted = root.is_dir() and not root.is_symlink()
    if phase == "pristine":
        if mounted or os.path.lexists(root):
            raise Task148PolicyError("Pristine must not mount the frozen Reference")
        return {"reference_mounted": False, "reference_read": False}, None
    if (not mounted or script.is_symlink() or not script.is_file()
            or not os.access(script, os.R_OK)
            or sha256_file(script) != config["reference"]["sha256"]):
        raise Task148PolicyError("Reference phase requires the exact readable frozen script")
    return {"reference_mounted": True, "reference_read": True,
            "reference_sha256": sha256_file(script)}, script


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", required=True, choices=("pristine", "reference"))
    parser.add_argument("--test-file", type=Path, default=Path("/tests/test_final_state.py"))
    parser.add_argument("--config", type=Path, default=Path("/task137/task_config.json"))
    parser.add_argument("--evidence-dir", type=Path, default=Path("/evidence"))
    parser.add_argument("--reward-file", type=Path, default=Path("/logs/verifier/reward.txt"))
    parser.add_argument("--source-check-only", action="store_true")
    args = parser.parse_args()
    started = time.monotonic()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    mount = None
    try:
        mount, reference_path = _reference_mount(args.phase, config)
        source = validate_runtime_sources(config, args.test_file, phase=args.phase,
                                          reference_path=reference_path)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"schema": "TASK137_PRODUCTION_SOURCE_CHECK_V1",
                          "status": "REJECTED", "phase": args.phase,
                          "error_type": type(exc).__name__,
                          "error_sha256": hashlib.sha256(str(exc).encode()).hexdigest(),
                          "pytest_executed": False, "reference_executed": False}, sort_keys=True))
        return 2
    if args.source_check_only:
        print(json.dumps({"schema": "TASK137_PRODUCTION_SOURCE_CHECK_V1", "status": "PASS",
                          "phase": args.phase, "mount_contract": mount,
                          "source_contract": source, "pytest_executed": False,
                          "reference_executed": False, "reward_written": False}, sort_keys=True))
        return 0

    args.evidence_dir.mkdir(parents=True, exist_ok=True)
    runtime = Path("/task137")
    case_map_path = runtime / "task148_case_map.json"
    call_report_path = args.evidence_dir / "pytest.call_reports.jsonl"
    write_exclusive(call_report_path, b"")
    path_state = observe_output_state(config) if args.phase == "pristine" else None
    if args.phase == "pristine" and path_state.get("status") != "PASS":
        classification = {"status": "INVALID", "reward": None,
                          "reason": "frozen initial output/path state is invalid"}
        returncode = 2
        stdout_bytes = stderr_bytes = b""
        timed_out = False
        junit_path = args.evidence_dir / "verifier.junit.xml"
    else:
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "PYTHONPATH": "/task137-pytest-compat:/task137-deps:/task137",
            "PYTHONNOUSERSITE": "1", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1", "LANG": "C.UTF-8",
            "TASK148_CALL_REPORT_PATH": str(call_report_path),
            "TASK148_CASE_MAP_PATH": str(case_map_path),
        }
        junit_path = args.evidence_dir / "verifier.junit.xml"
        command = [sys.executable, "-S", "-m", "pytest", str(args.test_file), "-v",
                   "-p", "no:cacheprovider", "-p", "task148_pytest_plugin",
                   "--junitxml", str(junit_path), "--tb=short"]
        timeout = int(config.get("execution", {}).get("pytest_timeout_seconds", 600))
        timed_out = False
        try:
            run = subprocess.run(command, cwd="/home/user", env=env,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, timeout=timeout, check=False)
            returncode, stdout_bytes, stderr_bytes = run.returncode, run.stdout, run.stderr
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            returncode = 124
            stdout_bytes = exc.stdout if isinstance(exc.stdout, bytes) else b""
            stderr_bytes = exc.stderr if isinstance(exc.stderr, bytes) else b""
        write_exclusive(args.evidence_dir / "verifier.stdout.txt", stdout_bytes)
        write_exclusive(args.evidence_dir / "verifier.stderr.txt", stderr_bytes)
        write_exclusive(args.evidence_dir / "pytest.returncode.txt", f"{returncode}\n".encode("ascii"))
        if timed_out:
            classification = {"status": "INVALID_TIMEOUT", "reward": None,
                              "reason": "fixed pytest timeout exceeded"}
        else:
            semantic = config["semantic_audit"]
            classification = classify_result(
                policy=semantic["policy"], evidence=semantic["evidence"],
                junit_xml=junit_path.read_text(encoding="utf-8") if junit_path.is_file() else None,
                stdout=stdout_bytes.decode("utf-8", errors="replace"), returncode=returncode,
                phase=args.phase,
                call_report_jsonl=call_report_path.read_text(encoding="utf-8"),
                source_path=args.test_file,
                directory_state=(path_state or {}).get("directory_state"), path_state=path_state,
            )

    expected = {"pristine": ("VALID_NEGATIVE", "0"),
                "reference": ("VALID_POSITIVE", "1")}[args.phase]
    valid = (classification.get("status"), classification.get("reward")) == expected
    receipt = {
        "schema": "TASK148_VERIFIER_ADAPTER_RESULT_V1",
        "task_id": config["task_id"], "ordered_index": config["ordered_index"],
        "phase": args.phase, "test_sha256": config["verifier"]["sha256"],
        "config_sha256": sha256_file(args.config), "pytest_returncode": returncode,
        "timed_out": timed_out,
        "junit_sha256": sha256_file(junit_path) if junit_path.is_file() else None,
        "call_report_sha256": sha256_file(call_report_path),
        "stdout_sha256": sha256_file(args.evidence_dir / "verifier.stdout.txt")
        if (args.evidence_dir / "verifier.stdout.txt").is_file() else None,
        "stderr_sha256": sha256_file(args.evidence_dir / "verifier.stderr.txt")
        if (args.evidence_dir / "verifier.stderr.txt").is_file() else None,
        "initial_path_state": path_state,
        "status": classification.get("status", "INVALID"),
        "reward": classification.get("reward"), "reward_written": valid,
        "classification": classification,
        "duration_seconds": round(time.monotonic() - started, 3),
    }
    write_exclusive(args.evidence_dir / "verifier_adapter_result.json", canonical_json(receipt))
    if valid:
        write_exclusive(args.reward_file, f"{expected[1]}\n".encode("ascii"))
        print(json.dumps({"status": expected[0], "reward": expected[1]}, sort_keys=True))
        return 0
    print(json.dumps({"status": receipt["status"], "reward": None}, sort_keys=True))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
