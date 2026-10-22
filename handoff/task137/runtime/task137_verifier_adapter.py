#!/usr/bin/env python3
"""Run one frozen verifier suite once and emit a Task137 structured receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time

from task137_contract import classify_result, validate_config
from task137_policy import observe_pristine_path_state, validate_runtime_verifier_source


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


def canonical_json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8") + b"\n"


def _mount_path(raw: str) -> str:
    return (raw.replace("\\040", " ").replace("\\011", "\t")
            .replace("\\012", "\n").replace("\\134", "\\"))


def _mount_record(target: Path) -> dict[str, object] | None:
    wanted = str(target)
    for line in Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines():
        fields = line.split()
        try:
            separator = fields.index("-")
        except ValueError:
            continue
        if len(fields) <= separator + 3 or _mount_path(fields[4]) != wanted:
            continue
        mount_options = set(fields[5].split(","))
        return {
            "mountpoint": wanted,
            # mountinfo field 6 describes this mount's VFS flags. The final
            # super-options field describes the underlying filesystem and may
            # legitimately remain rw for a read-only bind mount.
            "read_only": "ro" in mount_options,
            "read_write": "rw" in mount_options,
        }
    return None


def validate_reference_mount_contract(
    phase: str, config: dict, *, reference_root: Path = Path("/task137-reference")
) -> dict[str, object]:
    """Reject answer mounts in Pristine and require an exact RO bind in Reference."""
    root = reference_root
    script = root / "solve.sh"
    mount = _mount_record(root)
    if phase == "pristine":
        if os.path.lexists(root) or mount is not None:
            raise RuntimeError("Pristine must not expose the Reference mount")
        return {"phase": phase, "reference_mounted": False,
                "reference_script_read": False, "mount_read_only": None}
    if phase != "reference":
        raise RuntimeError("Reference mount contract is not defined for this phase")
    if (mount is None or mount["read_only"] is not True or mount["read_write"] is True
            or not script.is_file() or script.is_symlink() or not os.access(script, os.R_OK)):
        raise RuntimeError("Reference requires a readable, exact, read-only bind mount")
    digest = sha256_file(script)
    if digest != config["reference"]["sha256"]:
        raise RuntimeError("mounted Reference SHA256 differs from the frozen config")
    mode = format(stat.S_IMODE(script.stat().st_mode), "03o")
    if mode != config["reference"]["mode_octal"]:
        raise RuntimeError("mounted Reference mode differs from the frozen config")
    return {"phase": phase, "reference_mounted": True,
            "reference_script_read": True, "reference_sha256": digest,
            "reference_mode_octal": mode, "mount_read_only": True}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", required=True, choices=("pristine", "reference"))
    parser.add_argument("--config", type=Path, default=Path("/task137/task_config.json"))
    parser.add_argument("--test-file", type=Path, default=Path("/tests/test_final_state.py"))
    parser.add_argument("--evidence-dir", type=Path, default=Path("/evidence"))
    parser.add_argument("--reward-file", type=Path, default=Path("/logs/verifier/reward.txt"))
    parser.add_argument("--source-check-only", action="store_true",
                        help="validate production phase mounts and frozen source identities without running pytest")
    args = parser.parse_args()

    started = time.monotonic()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    validate_config(config)
    try:
        mount_contract = validate_reference_mount_contract(args.phase, config)
        source_contract = validate_runtime_verifier_source(
            config, args.test_file, phase=args.phase,
            reference_path=(Path("/task137-reference/solve.sh")
                           if args.phase == "reference" else None),
        )
    except Exception as exc:
        if args.source_check_only:
            print(json.dumps({
                "schema": "TASK137_PRODUCTION_SOURCE_CHECK_V1",
                "status": "REJECTED", "phase": args.phase,
                "error_type": type(exc).__name__,
                "error_sha256": hashlib.sha256(str(exc).encode("utf-8")).hexdigest(),
                "pytest_executed": False,
            }, sort_keys=True))
            return 2
        raise
    if args.source_check_only:
        print(json.dumps({
            "schema": "TASK137_PRODUCTION_SOURCE_CHECK_V1", "status": "PASS",
            "phase": args.phase, "mount_contract": mount_contract,
            "source_contract": source_contract, "pytest_executed": False,
            "reference_executed": False, "reward_written": False,
        }, sort_keys=True))
        return 0
    test_sha = sha256_file(args.test_file)
    if test_sha != config["verifier"]["sha256"]:
        raise SystemExit("frozen Verifier SHA256 mismatch")

    args.evidence_dir.mkdir(parents=True, exist_ok=True)
    junit_path = args.evidence_dir / "verifier.junit.xml"
    stdout_path = args.evidence_dir / "verifier.stdout.txt"
    stderr_path = args.evidence_dir / "verifier.stderr.txt"
    rc_path = args.evidence_dir / "pytest.returncode.txt"
    call_report_path = args.evidence_dir / "pytest.call_reports.jsonl"
    write_exclusive(call_report_path, b"")
    path_state = None
    if args.phase == "pristine":
        path_state = observe_pristine_path_state(config)
        if path_state.get("status") != "PASS":
            raise SystemExit("Task137 Pristine output-path state violates the frozen policy")
    environment = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONPATH": "/task137-pytest-compat:/task137-deps:/task137",
        "PYTHONNOUSERSITE": "1", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1", "LANG": "C.UTF-8",
        "TASK137_FAILURE_EVIDENCE_FILE": str(call_report_path),
    }
    command = [sys.executable, "-S", "-m", "pytest", str(args.test_file), "-v",
               "-p", "no:cacheprovider", "-p", "task137_pytest_plugin",
               "--junitxml", str(junit_path), "--tb=short"]
    timeout = int(config.get("execution", {}).get("pytest_timeout_seconds", 600))
    timed_out = False
    try:
        result = subprocess.run(command, cwd="/home/user", env=environment,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=timeout, check=False)
        returncode, stdout_bytes, stderr_bytes = result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        returncode = 124
        stdout_bytes = exc.stdout if isinstance(exc.stdout, bytes) else b""
        stderr_bytes = exc.stderr if isinstance(exc.stderr, bytes) else b""
    write_exclusive(stdout_path, stdout_bytes)
    write_exclusive(stderr_path, stderr_bytes)
    write_exclusive(rc_path, f"{returncode}\n".encode("ascii"))
    junit_text = junit_path.read_text(encoding="utf-8") if junit_path.is_file() else None
    stdout_text = stdout_bytes.decode("utf-8", errors="replace")
    if timed_out:
        classification = {"status": "INVALID_TIMEOUT", "reason": "fixed pytest timeout exceeded", "reward": None}
    else:
        classification = classify_result(config=config, junit_xml=junit_text,
                                          returncode=returncode, stdout=stdout_text,
                                          phase=args.phase,
                                          call_report_jsonl=call_report_path.read_text(encoding="utf-8"),
                                          path_state=path_state,
                                          directory_state=(path_state or {}).get("directory_state"),
                                          verifier_source_path=str(args.test_file))
    expected = {"pristine": ("VALID_NEGATIVE", "0"),
                "reference": ("VALID_POSITIVE", "1")}[args.phase]
    valid = (classification.get("status"), classification.get("reward")) == expected
    receipt = {
        "schema": "TASK137_VERIFIER_ADAPTER_RESULT_V1",
        "task_id": config["task_id"], "ordered_index": config["ordered_index"],
        "phase": args.phase, "test_sha256": test_sha,
        "config_sha256": sha256_file(args.config),
        "pytest_returncode": returncode, "timed_out": timed_out,
        "junit_sha256": sha256_file(junit_path) if junit_path.is_file() else None,
        "call_report_sha256": sha256_file(call_report_path),
        "initial_path_state": path_state,
        "stdout_sha256": sha256_file(stdout_path), "stderr_sha256": sha256_file(stderr_path),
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
