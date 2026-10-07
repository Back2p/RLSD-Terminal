#!/usr/bin/env python3
"""One-shot, SSH-disconnect-safe supervisor for a sealed R3 job.

The caller creates an exclusive immutable claim before asking tmux to run this
module. The supervisor itself runs inside a uniquely named tmux session, then
spawns the fixed child in its own session with stdout/stderr redirected to a
durable log. Status polling is read-only and never dispatches work.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time
import uuid
from typing import Any


GENERIC_DISPATCH_CLAIM_STATUS = "R3_JOB_DISPATCH_CLAIMED"
GATE_E_DISPATCH_CLAIM_STATUS = "R3_PROTOCOL196_GATE_E_LOAD_ONLY_CLAIMED"
GATE_E_PROTOCOL = "Protocol196"
GATE_E_STAGE = "gate-e-load-only"
GATE_E_JOB_ID = "r3_sft_protocol196_gate_e_load_only"
GATE_E_SESSION_NAME = "r3_sft_protocol196_gate_e_load_only"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def write_new_json(path: Path, payload: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def read_json(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"expected regular JSON file: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RuntimeError(f"expected JSON object: {path}")
    return value


def session_exists(session_name: str) -> bool:
    result = subprocess.run(
        ["tmux", "has-session", "-t", session_name],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    return result.returncode == 0


def approved_session_name(session_name: str) -> bool:
    return isinstance(session_name, str) and session_name.startswith("r3_sft_protocol196_")


def approved_dispatch_claim_status(claim: dict[str, Any]) -> bool:
    """Accept ordinary jobs or the one exact Protocol196 Gate E claim shape."""

    if claim.get("status") == GENERIC_DISPATCH_CLAIM_STATUS:
        return True
    return (
        claim.get("status") == GATE_E_DISPATCH_CLAIM_STATUS
        and claim.get("protocol") == GATE_E_PROTOCOL
        and claim.get("stage") == GATE_E_STAGE
        and claim.get("job_id") == GATE_E_JOB_ID
        and claim.get("session_name") == GATE_E_SESSION_NAME
        and claim.get("retry_permitted") is False
        and claim.get("resume_permitted") is False
    )


def submit_tmux_supervisor(claim_path: Path, supervisor_path: Path) -> dict[str, Any]:
    """Submit a previously O_EXCL-created claim at most once to tmux.

    The durable submission marker is created *before* invoking tmux. If the
    caller loses its SSH response after tmux accepted the request, a later
    caller sees that marker and cannot submit the same claim a second time.
    """

    claim_path = Path(claim_path)
    if claim_path.is_symlink() or claim_path.parent.is_symlink():
        raise RuntimeError("dispatch claim or its containing directory must not be a symlink")
    claim_path = claim_path.resolve(strict=True)
    supervisor_path = Path(supervisor_path)
    if supervisor_path.is_symlink():
        raise RuntimeError("job supervisor source must not be a symlink")
    supervisor_path = supervisor_path.resolve(strict=True)
    claim = read_json(claim_path)
    required = {
        "status",
        "job_id",
        "session_name",
        "argv",
        "cwd",
        "environment",
        "environment_sha256",
        "stdout_stderr_log",
        "supervisor_sha256",
        "dispatch_result_path",
    }
    if not required.issubset(claim):
        raise RuntimeError(f"dispatch claim lacks fields: {sorted(required - set(claim))}")
    if not approved_dispatch_claim_status(claim):
        raise RuntimeError("job dispatch claim status is not the required one-shot state")
    job_id = claim["job_id"]
    if not isinstance(job_id, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", job_id) is None:
        raise RuntimeError("job_id must be a bounded path-safe identifier")
    if claim["supervisor_sha256"] != sha256_file(supervisor_path):
        raise RuntimeError("job supervisor bytes differ from the frozen dispatch claim")
    environment = claim["environment"]
    if not isinstance(environment, dict) or not environment or not all(
        isinstance(key, str) and isinstance(value, str) for key, value in environment.items()
    ):
        raise RuntimeError("job environment must be an explicit string mapping")
    if canonical_sha(environment) != claim["environment_sha256"]:
        raise RuntimeError("job environment digest mismatch")
    if not isinstance(claim["argv"], list) or not claim["argv"] or not all(
        isinstance(part, str) for part in claim["argv"]
    ):
        raise RuntimeError("job argv must be a nonempty exact string array")
    if not Path(claim["cwd"]).is_dir() or Path(claim["cwd"]).is_symlink():
        raise RuntimeError("job working directory is absent or unsafe")

    result_path = Path(claim["dispatch_result_path"])
    if result_path.parent.resolve() != claim_path.parent.resolve():
        raise RuntimeError("dispatch result must be co-located with the immutable claim")
    if result_path.name != f"{job_id}.dispatch.json":
        raise RuntimeError("dispatch result path does not match the immutable job_id")
    if result_path.exists() or result_path.is_symlink():
        raise FileExistsError("one-shot dispatch result already exists; will not resubmit")
    submission_path = claim_path.parent / f"{job_id}.tmux_submission_attempted.json"
    if submission_path.exists() or submission_path.is_symlink():
        raise FileExistsError("one-shot tmux submission was already attempted; will not resubmit")

    session_name = claim["session_name"]
    if not approved_session_name(session_name):
        raise RuntimeError("job tmux session name is outside an approved R3 one-shot namespace")
    if session_exists(session_name):
        raise RuntimeError(f"one-shot tmux session already exists; will not resubmit: {session_name}")
    log_path = Path(claim["stdout_stderr_log"])
    if log_path.parent.resolve() != claim_path.parent.resolve():
        raise RuntimeError("one-shot job log must be co-located with the immutable claim")
    if log_path.exists() or log_path.is_symlink():
        raise FileExistsError("one-shot job log already exists; will not resubmit")

    runner_argv = [
        sys.executable,
        str(supervisor_path),
        "run-claimed-job",
        str(claim_path),
    ]
    command = shlex.join(runner_argv)
    launched_utc = utc_now()
    submission_record = {
        "status": "R3_JOB_TMUX_SUBMISSION_ATTEMPTED",
        "job_id": claim["job_id"],
        "session_name": session_name,
        "claim_sha256": sha256_file(claim_path),
        "supervisor_sha256": sha256_file(supervisor_path),
        "supervisor_argv": runner_argv,
        "tmux_command_sha256": hashlib.sha256(command.encode()).hexdigest(),
        "submission_attempted_utc": launched_utc,
        "retry_permitted": False,
        "resume_permitted": False,
    }
    # This O_EXCL+fsync write must precede the side effect. Even if SSH or the
    # tmux client loses its response after server acceptance, no second submit
    # can pass this point.
    write_new_json(submission_path, submission_record)
    result = subprocess.run(
        ["tmux", "new-session", "-d", "-s", session_name, command],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    record = {
        "status": "R3_JOB_TMUX_SUBMITTED" if result.returncode == 0 else "R3_JOB_TMUX_SUBMIT_ERROR",
        "job_id": claim["job_id"],
        "session_name": session_name,
        "claim_sha256": sha256_file(claim_path),
        "supervisor_sha256": sha256_file(supervisor_path),
        "supervisor_argv": runner_argv,
        "tmux_command_sha256": hashlib.sha256(command.encode()).hexdigest(),
        "tmux_returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "submitted_utc": launched_utc,
    }
    write_new_json(result_path, record)
    if result.returncode != 0:
        raise RuntimeError(
            "tmux dispatch failed after the durable one-shot claim; this job is consumed and must not be resubmitted"
        )
    return record


def run_claimed_job(claim_path: Path, supervisor_path: Path) -> int:
    claim_path = Path(claim_path)
    if claim_path.is_symlink() or claim_path.parent.is_symlink():
        raise RuntimeError("dispatch claim or its containing directory must not be a symlink")
    claim_path = claim_path.resolve(strict=True)
    claim = read_json(claim_path)
    if not approved_dispatch_claim_status(claim):
        raise RuntimeError("refusing to run without the immutable dispatch claim")
    job_id = claim.get("job_id")
    if not isinstance(job_id, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", job_id) is None:
        raise RuntimeError("claimed job_id is not a bounded path-safe identifier")
    if claim.get("supervisor_sha256") != sha256_file(supervisor_path):
        raise RuntimeError("supervisor source changed after dispatch claim")
    if canonical_sha(claim.get("environment")) != claim.get("environment_sha256"):
        raise RuntimeError("claimed environment changed")
    submission_path = claim_path.parent / f"{job_id}.tmux_submission_attempted.json"
    if submission_path.is_symlink() or not submission_path.is_file():
        raise RuntimeError("durable pre-submit marker missing; refusing child launch")
    submission = read_json(submission_path)
    if (
        submission.get("status") != "R3_JOB_TMUX_SUBMISSION_ATTEMPTED"
        or submission.get("job_id") != job_id
        or submission.get("claim_sha256") != sha256_file(claim_path)
        or submission.get("supervisor_sha256") != sha256_file(supervisor_path)
        or submission.get("session_name") != claim.get("session_name")
        or submission.get("retry_permitted") is not False
    ):
        raise RuntimeError("durable pre-submit marker does not bind this exact one-shot claim")
    if session_exists(claim["session_name"]) is False:
        raise RuntimeError("claimed tmux session disappeared before supervisor start")

    root = claim_path.parent
    lock = root / f"{claim['job_id']}.supervisor_claim.lock"
    write_new_json(
        lock,
        {
            "status": "R3_JOB_SUPERVISOR_CLAIMED",
            "job_id": claim["job_id"],
            "claim_sha256": sha256_file(claim_path),
            "supervisor_pid": os.getpid(),
            "supervisor_started_utc": utc_now(),
        },
    )
    request_path = root / f"{claim['job_id']}.child_launch_requested.json"
    process_path = root / f"{claim['job_id']}.child_process_started.json"
    exit_path = root / f"{claim['job_id']}.child_exit.json"
    log_path = Path(claim["stdout_stderr_log"])
    if any(path.exists() or path.is_symlink() for path in (request_path, process_path, exit_path, log_path)):
        raise FileExistsError("job supervisor evidence/log path exists; will not retry or overwrite")

    env = claim["environment"]
    argv = claim["argv"]
    cwd = Path(claim["cwd"])
    if not cwd.is_dir() or cwd.is_symlink():
        raise RuntimeError("child working directory became absent or unsafe")

    write_new_json(
        request_path,
        {
            "status": "R3_JOB_CHILD_LAUNCH_REQUESTED",
            "job_id": claim["job_id"],
            "claim_sha256": sha256_file(claim_path),
            "argv": argv,
            "argv_sha256": canonical_sha(argv),
            "cwd": str(cwd),
            "environment_sha256": claim["environment_sha256"],
            "log_path": str(log_path),
            "requested_utc": utc_now(),
        },
    )
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    process: subprocess.Popen[bytes] | None = None
    started = time.monotonic()
    with os.fdopen(log_fd, "ab", buffering=0) as log_handle:
        header = {
            "event": "R3_CHILD_PROCESS_STARTING",
            "job_id": claim["job_id"],
            "argv": argv,
            "cwd": str(cwd),
            "environment_sha256": claim["environment_sha256"],
            "utc": utc_now(),
        }
        log_handle.write((json.dumps(header, sort_keys=True) + "\n").encode())
        os.fsync(log_handle.fileno())
        process = subprocess.Popen(
            argv,
            cwd=str(cwd),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        write_new_json(
            process_path,
            {
                "status": "R3_JOB_CHILD_RUNNING",
                "job_id": claim["job_id"],
                "claim_sha256": sha256_file(claim_path),
                "pid": process.pid,
                "process_group_id": process.pid,
                "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                "argv": argv,
                "argv_sha256": canonical_sha(argv),
                "cwd": str(cwd),
                "environment_sha256": claim["environment_sha256"],
                "started_utc": utc_now(),
            },
        )
        return_code = process.wait()
        log_handle.write(
            (
                json.dumps(
                    {
                        "event": "R3_CHILD_PROCESS_EXITED",
                        "job_id": claim["job_id"],
                        "return_code": return_code,
                        "elapsed_seconds": time.monotonic() - started,
                        "utc": utc_now(),
                    },
                    sort_keys=True,
                )
                + "\n"
            ).encode()
        )
        os.fsync(log_handle.fileno())
    write_new_json(
        exit_path,
        {
            "status": "R3_JOB_CHILD_EXITED",
            "job_id": claim["job_id"],
            "claim_sha256": sha256_file(claim_path),
            "process_started_sha256": sha256_file(process_path),
            "return_code": return_code,
            "signal": -return_code if return_code < 0 else None,
            "elapsed_seconds": time.monotonic() - started,
            "stdout_stderr_log": str(log_path),
            "stdout_stderr_log_sha256": sha256_file(log_path),
            "exited_utc": utc_now(),
        },
    )
    return int(return_code)


def _proc_argv(pid: int) -> list[str] | None:
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except (FileNotFoundError, PermissionError, ProcessLookupError):
        return None
    return [part.decode("utf-8", errors="replace") for part in raw.split(b"\0") if part]


def inspect_claim(claim_path: Path) -> dict[str, Any]:
    claim_path = Path(claim_path)
    claim = read_json(claim_path)
    root = claim_path.parent
    job_id = claim["job_id"]
    process_path = root / f"{job_id}.child_process_started.json"
    exit_path = root / f"{job_id}.child_exit.json"
    launch_path = root / f"{job_id}.child_launch_requested.json"
    submission_path = root / f"{job_id}.tmux_submission_attempted.json"
    submission_record = (
        read_json(submission_path)
        if submission_path.is_file() and not submission_path.is_symlink()
        else None
    )
    if exit_path.is_file() and not exit_path.is_symlink():
        exit_record = read_json(exit_path)
        state = "EXITED_OK" if exit_record.get("return_code") == 0 else "EXITED_NONZERO"
        return {
            "status": state,
            "claim_sha256": sha256_file(claim_path),
            "child_exit": exit_record,
            "tmux_submission": submission_record,
            "tmux_session_exists": session_exists(claim["session_name"]),
        }
    if process_path.is_file() and not process_path.is_symlink():
        process_record = read_json(process_path)
        observed_boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        pid = int(process_record["pid"])
        observed_argv = _proc_argv(pid)
        try:
            observed_pgid = os.getpgid(pid)
        except (ProcessLookupError, PermissionError):
            observed_pgid = None
        alive = (
            observed_boot_id == process_record.get("boot_id")
            and observed_argv == claim.get("argv")
            and observed_pgid == process_record.get("process_group_id")
        )
        return {
            "status": "RUNNING" if alive else "CHILD_GONE_EXIT_RECORD_MISSING",
            "claim_sha256": sha256_file(claim_path),
            "child_process": process_record,
            "child_argv": observed_argv,
            "observed_process_group_id": observed_pgid,
            "tmux_submission": submission_record,
            "tmux_session_exists": session_exists(claim["session_name"]),
        }
    if launch_path.is_file() and not launch_path.is_symlink():
        return {
            "status": "LAUNCH_OUTCOME_UNKNOWN_FAIL_CLOSED",
            "claim_sha256": sha256_file(claim_path),
            "child_launch_requested": read_json(launch_path),
            "tmux_submission": submission_record,
            "tmux_session_exists": session_exists(claim["session_name"]),
        }
    if submission_record is not None:
        return {
            "status": "SUBMISSION_OUTCOME_UNKNOWN_FAIL_CLOSED",
            "claim_sha256": sha256_file(claim_path),
            "tmux_submission": submission_record,
            "tmux_session_exists": session_exists(claim["session_name"]),
        }
    return {
        "status": "CLAIMED_SUPERVISOR_NOT_CONFIRMED_FAIL_CLOSED",
        "claim_sha256": sha256_file(claim_path),
        "tmux_session_exists": session_exists(claim["session_name"]),
    }


def self_test() -> dict[str, Any]:
    """Exercise the exact tmux supervisor path with CPU-only dummy children."""

    if subprocess.run(["tmux", "-V"], capture_output=True, text=True, check=False).returncode != 0:
        raise RuntimeError("tmux is required for the supervisor self-test")
    records: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="r3_protocol196_supervisor_test_") as temp:
        root = Path(temp)
        for label, code in (("success", 0), ("nonzero", 23), ("disconnect_reconnect", 0)):
            job_id = f"selftest_{label}_{uuid.uuid4().hex[:10]}"
            session = f"r3_sft_protocol196_selftest_{uuid.uuid4().hex[:10]}"
            marker = root / f"{job_id}.count"
            log = root / f"{job_id}.log"
            claim_path = root / f"{job_id}.claim.json"
            dispatch_result_path = root / f"{job_id}.dispatch.json"
            child_code = (
                "import os,pathlib,sys,time; p=pathlib.Path(sys.argv[1]); "
                "f=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600); "
                "os.write(f,b'x'); os.fsync(f); os.close(f); "
                "time.sleep(0.4); sys.exit(int(sys.argv[2]))"
            )
            env = {
                "HOME": os.environ.get("HOME", "/tmp"),
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "LANG": "C.UTF-8",
                "PYTHONUNBUFFERED": "1",
            }
            claim = {
                "status": "R3_JOB_DISPATCH_CLAIMED",
                "job_id": job_id,
                "session_name": session,
                "argv": [sys.executable, "-c", child_code, str(marker), str(code)],
                "cwd": str(root),
                "environment": env,
                "environment_sha256": canonical_sha(env),
                "stdout_stderr_log": str(log),
                "supervisor_sha256": sha256_file(Path(__file__).resolve()),
                "dispatch_result_path": str(dispatch_result_path),
            }
            write_new_json(claim_path, claim)
            dispatch = submit_tmux_supervisor(claim_path, Path(__file__).resolve())
            if label == "disconnect_reconnect":
                # Model the SSH caller returning immediately; only a later
                # status query observes completion and never sends a second job.
                time.sleep(0.8)
            deadline = time.monotonic() + 20
            observed: dict[str, Any] = {}
            while time.monotonic() < deadline:
                if (root / f"{job_id}.child_exit.json").is_file():
                    observed = inspect_claim(claim_path)
                    break
                time.sleep(0.1)
            if not observed:
                observed = inspect_claim(claim_path)
                raise RuntimeError(f"self-test child did not exit: {observed}")
            expected_state = "EXITED_OK" if code == 0 else "EXITED_NONZERO"
            if observed.get("status") != expected_state:
                raise AssertionError(f"self-test state mismatch: {observed}")
            if not marker.is_file() or marker.read_bytes() != b"x":
                raise AssertionError("self-test child ran zero or multiple times")
            try:
                submit_tmux_supervisor(claim_path, Path(__file__).resolve())
            except RuntimeError:
                duplicate_rejected = True
            except FileExistsError:
                duplicate_rejected = True
            else:
                duplicate_rejected = False
            if not duplicate_rejected:
                raise AssertionError("duplicate dispatch was not rejected")
            records.append(
                {
                    "case": label,
                    "expected_return_code": code,
                    "observed_status": observed["status"],
                    "duplicate_dispatch_rejected": duplicate_rejected,
                    "one_execution_only": marker.read_bytes() == b"x",
                    "claim_sha256": sha256_file(claim_path),
                    "dispatch_sha256": sha256_file(dispatch_result_path),
                    "log_sha256": sha256_file(log),
                }
            )
            if session_exists(session):
                subprocess.run(
                    ["tmux", "kill-session", "-t", session],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )

        # Simulate the dangerous case: the real tmux server accepts a job but
        # the SSH-facing client loses its acknowledgement. A durable marker
        # must make the subsequent call fail before another `new-session`.
        label = "accepted_then_ack_lost"
        job_id = f"selftest_{label}_{uuid.uuid4().hex[:10]}"
        session = f"r3_sft_protocol196_selftest_{uuid.uuid4().hex[:10]}"
        marker = root / f"{job_id}.count"
        log = root / f"{job_id}.log"
        claim_path = root / f"{job_id}.claim.json"
        dispatch_result_path = root / f"{job_id}.dispatch.json"
        child_code = (
            "import os,pathlib,sys,time; p=pathlib.Path(sys.argv[1]); "
            "f=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600); "
            "os.write(f,b'x'); os.fsync(f); os.close(f); time.sleep(0.4)"
        )
        env = {
            "HOME": os.environ.get("HOME", "/tmp"),
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "LANG": "C.UTF-8",
            "PYTHONUNBUFFERED": "1",
        }
        claim = {
            "status": "R3_JOB_DISPATCH_CLAIMED",
            "job_id": job_id,
            "session_name": session,
            "argv": [sys.executable, "-c", child_code, str(marker)],
            "cwd": str(root),
            "environment": env,
            "environment_sha256": canonical_sha(env),
            "stdout_stderr_log": str(log),
            "supervisor_sha256": sha256_file(Path(__file__).resolve()),
            "dispatch_result_path": str(dispatch_result_path),
        }
        write_new_json(claim_path, claim)
        real_run = subprocess.run
        new_session_calls = 0

        def accept_then_drop_ack(argv, *args, **kwargs):
            nonlocal new_session_calls
            if argv[:2] == ["tmux", "new-session"]:
                new_session_calls += 1
                accepted = real_run(argv, *args, **kwargs)
                if accepted.returncode == 0:
                    raise subprocess.TimeoutExpired(argv, kwargs.get("timeout", 20))
                return accepted
            return real_run(argv, *args, **kwargs)

        subprocess.run = accept_then_drop_ack
        try:
            try:
                submit_tmux_supervisor(claim_path, Path(__file__).resolve())
            except subprocess.TimeoutExpired:
                ack_loss_observed = True
            else:
                ack_loss_observed = False
        finally:
            subprocess.run = real_run
        submission_path = root / f"{job_id}.tmux_submission_attempted.json"
        if not ack_loss_observed or not submission_path.is_file():
            raise AssertionError("lost-ack case did not preserve the pre-submit one-shot marker")

        duplicate_tmux_calls = 0

        def count_new_session_calls(argv, *args, **kwargs):
            nonlocal duplicate_tmux_calls
            if argv[:2] == ["tmux", "new-session"]:
                duplicate_tmux_calls += 1
            return real_run(argv, *args, **kwargs)

        subprocess.run = count_new_session_calls
        try:
            try:
                submit_tmux_supervisor(claim_path, Path(__file__).resolve())
            except FileExistsError:
                duplicate_rejected = True
            else:
                duplicate_rejected = False
        finally:
            subprocess.run = real_run
        if not duplicate_rejected or duplicate_tmux_calls != 0:
            raise AssertionError("lost-ack duplicate was not rejected before tmux submission")

        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not (root / f"{job_id}.child_exit.json").is_file():
            time.sleep(0.1)
        observed = inspect_claim(claim_path)
        if observed.get("status") != "EXITED_OK" or marker.read_bytes() != b"x":
            raise AssertionError(f"lost-ack child did not execute exactly once: {observed}")
        records.append(
            {
                "case": label,
                "ack_loss_after_server_acceptance": True,
                "duplicate_rejected_before_tmux": duplicate_rejected,
                "tmux_new_session_invocations": new_session_calls + duplicate_tmux_calls,
                "one_execution_only": marker.read_bytes() == b"x",
                "submission_marker_sha256": sha256_file(submission_path),
                "claim_sha256": sha256_file(claim_path),
                "child_exit_sha256": sha256_file(root / f"{job_id}.child_exit.json"),
                "log_sha256": sha256_file(log),
            }
        )
        if session_exists(session):
            subprocess.run(
                ["tmux", "kill-session", "-t", session],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
    return {
        "status": "R3_PROTOCOL196_TMUX_SUPERVISOR_SELFTEST_PASS",
        "cases": records,
        "training_or_model_activity": 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("run-claimed-job", "status", "self-test"))
    parser.add_argument("claim", nargs="?")
    args = parser.parse_args()
    if args.mode == "self-test":
        result = self_test()
    elif args.mode == "status":
        if not args.claim:
            parser.error("status requires a claim path")
        result = inspect_claim(Path(args.claim))
    else:
        if not args.claim:
            parser.error("run-claimed-job requires a claim path")
        return_code = run_claimed_job(Path(args.claim), Path(__file__).resolve())
        raise SystemExit(return_code)
    print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
