#!/usr/bin/env python3
"""Protocol170 Gates D/E: detached V5 transport using synthetic auth only."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import signal
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from task04_lr_low_recovery170_contract import (
    FIXTURE_AUTH_REL,
    FIXTURE_ROOT,
    TRANSPORT170_ROOT,
    canonical_sha256,
    fixture_auth_payload,
)


ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01"
DISPATCHER = ROOT / "scripts/formal_v23/task04_lr_low_recovery169_dispatcher.py"
WRAPPER = ROOT / "scripts/formal_v23/task04_lr_low_recovery169_wrapper.py"
FAKE_EXECUTOR = ROOT / "scripts/formal_v23/task04_lr_low_recovery170_fake_executor.py"
REMOTE = "ywj@120.221.130.26"
PORT = 56015
PYTHON = "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def fixture_path(case_id: str) -> Path:
    if case_id not in ("gate_d", "gate_e_disconnect", "gate_e_postaccept_failure"):
        raise ValueError(f"unsupported synthetic fixture case: {case_id}")
    return ROOT / FIXTURE_AUTH_REL / f"{case_id}.json"


def identity(case_id: str) -> tuple[str, str, str]:
    path = fixture_path(case_id)
    raw = path.read_bytes()
    auth = json.loads(raw)
    if auth != fixture_auth_payload(case_id):
        raise RuntimeError(f"fixture auth does not match the sealed schema: {case_id}")
    canonical = canonical_sha256(auth)
    return canonical, sha256_bytes(raw), str(path)


def state_dir(case_id: str) -> Path:
    return FIXTURE_ROOT / case_id


def ssh_argv(remote_command: str, *, proxy_failure: bool = False) -> list[str]:
    argv = ["ssh", "-p", str(PORT), "-o", "BatchMode=yes", "-o", "ConnectTimeout=12"]
    if proxy_failure:
        argv += ["-o", "ProxyCommand=/usr/bin/false"]
    return argv + [REMOTE, remote_command]


def run_ssh(remote_command: str, *, timeout: float = 25, proxy_failure: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(ssh_argv(remote_command, proxy_failure=proxy_failure), capture_output=True, text=True, timeout=timeout)


def parse_json_result(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    if result.returncode != 0:
        raise RuntimeError(f"remote command exited {result.returncode}: {result.stderr[-2000:]} {result.stdout[-2000:]}")
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError(f"remote command returned no JSON: {result.stderr[-2000:]}")
    try:
        return json.loads(lines[-1])
    except json.JSONDecodeError as error:
        raise RuntimeError(f"remote command did not return JSON: {result.stdout[-2000:]} {result.stderr[-2000:]}") from error


def remote_paths(remote_root: Path) -> tuple[Path, Path, Path]:
    return (
        remote_root / "scripts/formal_v23" / DISPATCHER.name,
        remote_root / "scripts/formal_v23" / WRAPPER.name,
        remote_root / "scripts/formal_v23" / FAKE_EXECUTOR.name,
    )


def remote_dispatch_command(
    remote_root: Path,
    case_id: str,
    *,
    exit_code: int = 0,
    response_delay: float = 0,
) -> str:
    auth_sha, raw_sha, auth_file = identity(case_id)
    remote_dispatcher, remote_wrapper, remote_executor = remote_paths(remote_root)
    command = [
        PYTHON, "-B", str(remote_dispatcher), "remote-dispatch",
        "--mode", "v5", "--fixture-only",
        "--identity-sha256", auth_sha,
        "--state-dir", str(state_dir(case_id)),
        "--session-name", f"task04_lr_low_v5_{auth_sha[:16]}",
        "--transport-root", str(TRANSPORT170_ROOT),
        "--bundle-root", str(remote_root),
        "--dispatcher", str(remote_dispatcher), "--dispatcher-sha256", sha256_file(DISPATCHER),
        "--wrapper", str(remote_wrapper), "--wrapper-sha256", sha256_file(WRAPPER),
        "--launcher-sha256", sha256_file(FAKE_EXECUTOR),
        "--fixture-case-id", case_id,
        "--fixture-auth-file", str(remote_root / FIXTURE_AUTH_REL / f"{case_id}.json"),
        "--fixture-auth-sha256", auth_sha,
        "--fixture-auth-raw-sha256", raw_sha,
        "--executor", str(remote_executor), "--executor-sha256", sha256_file(FAKE_EXECUTOR),
        "--fixture-exit-code", str(exit_code),
        "--response-delay-seconds", str(response_delay),
    ]
    return " ".join(shlex.quote(item) for item in command)


def remote_status_command(remote_root: Path, case_id: str) -> str:
    auth_sha, _, _ = identity(case_id)
    remote_dispatcher, _, _ = remote_paths(remote_root)
    command = [
        PYTHON, "-B", str(remote_dispatcher), "remote-status",
        "--mode", "v5", "--fixture-only",
        "--identity-sha256", auth_sha,
        "--state-dir", str(state_dir(case_id)),
    ]
    return " ".join(shlex.quote(item) for item in command)


def wait_for(remote_root: Path, case_id: str, desired: str, timeout_seconds: float = 40) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_seconds
    latest: dict[str, Any] = {}
    while time.monotonic() < deadline:
        latest = parse_json_result(run_ssh(remote_status_command(remote_root, case_id)))
        if latest.get("status") == desired:
            return latest
        time.sleep(0.4)
    raise TimeoutError(f"fixture case {case_id} did not reach {desired}: {json.dumps(latest, sort_keys=True)}")


def verify_marker_order(status: dict[str, Any], filenames: tuple[str, ...]) -> None:
    times = status.get("marker_mtime_ns", {})
    missing = [name for name in filenames if name not in times]
    if missing:
        raise AssertionError(f"fixture marker timestamps missing: {missing}")
    ordered = [times[name] for name in filenames]
    if ordered != sorted(ordered) or len(set(ordered)) != len(ordered):
        raise AssertionError(f"fixture marker order is not strictly increasing: {dict(zip(filenames, ordered))}")


def write_record(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(encoded)
        stream.flush()
        os.fsync(stream.fileno())
    dirfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dirfd)
    finally:
        os.close(dirfd)


def base_record() -> dict[str, Any]:
    return {
        "protocol": 170,
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": "lh4090-node031",
        "transport": f"ssh -p {PORT}",
        "controller_sha256": sha256_file(Path(__file__).resolve()),
        "dispatcher_sha256": sha256_file(DISPATCHER),
        "wrapper_sha256": sha256_file(WRAPPER),
        "fake_executor_sha256": sha256_file(FAKE_EXECUTOR),
        "model_free_fixture_only": True,
        "real_v5_authorization_created": False,
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
        "checkpoint_or_export": False,
    }


def gate_d(remote_root: Path) -> dict[str, Any]:
    case_id = "gate_d"
    preaccept_transport = run_ssh(remote_dispatch_command(remote_root, case_id), proxy_failure=True)
    if preaccept_transport.returncode == 0:
        raise AssertionError("Gate D pre-accept transport failure fixture unexpectedly reached the server")
    preaccept_state = parse_json_result(run_ssh(remote_status_command(remote_root, case_id)))
    if preaccept_state.get("status") != "NOT_ACCEPTED" or preaccept_state.get("markers"):
        raise AssertionError(f"pre-accept transport failure left remote state: {preaccept_state}")
    first = parse_json_result(run_ssh(remote_dispatch_command(remote_root, case_id)))
    if first.get("status") != "REMOTE_DISPATCH_ACCEPTED" or not first.get("new_session"):
        raise AssertionError(f"Gate D initial dispatch was not newly accepted: {first}")
    completed = wait_for(remote_root, case_id, "COMPLETED")
    duplicate = parse_json_result(run_ssh(remote_dispatch_command(remote_root, case_id)))
    final = parse_json_result(run_ssh(remote_status_command(remote_root, case_id)))
    if duplicate.get("status") != "ALREADY_ACCEPTED" or duplicate.get("new_session"):
        raise AssertionError(f"Gate D duplicate was not query-only: {duplicate}")
    if completed.get("markers") != final.get("markers") or completed.get("marker_sha256") != final.get("marker_sha256"):
        raise AssertionError("Gate D duplicate changed remote marker bytes")
    markers = final.get("markers", {})
    fake = markers.get("FAKE_EXECUTOR_EXECUTION.json", {})
    if fake.get("execution_count") != 1 or fake.get("exit_code") != 0:
        raise AssertionError(f"Gate D fake executor did not run exactly once: {fake}")
    for key in ("model_calls", "generation", "optimizer_updates", "critic_calls", "teacher_forwards", "evaluation"):
        if fake.get(key) != 0:
            raise AssertionError(f"Gate D nonzero forbidden counter {key}: {fake.get(key)}")
    verify_marker_order(final, (
        "DISPATCH_CLAIM.json", "DISPATCH_ACCEPTED.json", "LAUNCHER_ENTERED.json",
        "FAKE_EXECUTOR_EXECUTION.json", "EXECUTOR_EXIT.json", "CANARY_COMPLETE.json",
    ))
    return {
        **base_record(),
        "status": "TASK04_RECOVERY170_GATE_D_V5_MODEL_FREE_DETACHED_CANARY_PASS",
        "fixture_case_id": case_id,
        "identity_sha256": identity(case_id)[0],
        "preaccept_transport_failure": {
            "returncode": preaccept_transport.returncode,
            "remote_state_after_failure": preaccept_state,
            "no_remote_claim_or_marker": True,
            "one_retry_after_no_state": True,
        },
        "first_dispatch": first,
        "duplicate_dispatch": duplicate,
        "final_remote_status": final,
        "remote_session_created_count": 1,
        "execution_count": 1,
        "dispatch_request_count": 2,
        "transport_attempt_count_including_preaccept_failure": 3,
        "marker_order_claim_accepted_entered_executor_exit_complete": True,
    }


def gate_e(remote_root: Path) -> dict[str, Any]:
    case_id = "gate_e_disconnect"
    command = remote_dispatch_command(remote_root, case_id, response_delay=35)
    client = subprocess.Popen(ssh_argv(command), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    observed_claim = None
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        status = parse_json_result(run_ssh(remote_status_command(remote_root, case_id)))
        observed_claim = status.get("markers", {}).get("DISPATCH_CLAIM.json")
        if observed_claim:
            break
        if client.poll() is not None:
            stdout, stderr = client.communicate()
            raise RuntimeError(f"Gate E transport exited before remote claim: rc={client.returncode}, out={stdout}, err={stderr}")
        time.sleep(0.35)
    if not observed_claim:
        if client.poll() is None:
            client.send_signal(signal.SIGTERM)
            try:
                client.wait(timeout=5)
            except subprocess.TimeoutExpired:
                client.kill()
                client.wait(timeout=5)
        stdout, stderr = client.communicate()
        raise TimeoutError(f"Gate E did not observe remote claim before disconnect: {stdout} {stderr}")
    client.send_signal(signal.SIGTERM)
    try:
        client.wait(timeout=5)
    except subprocess.TimeoutExpired:
        client.kill()
        client.wait(timeout=5)
    disconnected_complete = wait_for(remote_root, case_id, "COMPLETED")
    duplicate = parse_json_result(run_ssh(remote_dispatch_command(remote_root, case_id)))
    final = parse_json_result(run_ssh(remote_status_command(remote_root, case_id)))
    fake = final.get("markers", {}).get("FAKE_EXECUTOR_EXECUTION.json", {})
    if duplicate.get("status") != "ALREADY_ACCEPTED" or duplicate.get("new_session"):
        raise AssertionError(f"Gate E duplicate was not blocked after reconnect: {duplicate}")
    if fake.get("execution_count") != 1 or final.get("status") != "COMPLETED":
        raise AssertionError(f"Gate E disconnected run did not complete exactly once: {final}")
    if disconnected_complete.get("marker_sha256") != final.get("marker_sha256"):
        raise AssertionError("Gate E marker hashes changed after reconnect/duplicate")
    verify_marker_order(final, (
        "DISPATCH_CLAIM.json", "DISPATCH_ACCEPTED.json", "LAUNCHER_ENTERED.json",
        "FAKE_EXECUTOR_EXECUTION.json", "EXECUTOR_EXIT.json", "CANARY_COMPLETE.json",
    ))

    # Post-acceptance executor failure is a separate synthetic case. Its durable
    # claim remains the acceptance boundary and the duplicate stays blocked.
    fail_case = "gate_e_postaccept_failure"
    accepted = parse_json_result(run_ssh(remote_dispatch_command(remote_root, fail_case, exit_code=23)))
    if accepted.get("status") != "REMOTE_DISPATCH_ACCEPTED" or not accepted.get("new_session"):
        raise AssertionError(f"post-accept failure fixture was not accepted once: {accepted}")
    failed = wait_for(remote_root, fail_case, "FAILED_AFTER_ACCEPTANCE")
    failed_duplicate = parse_json_result(run_ssh(remote_dispatch_command(remote_root, fail_case, exit_code=23)))
    failed_final = parse_json_result(run_ssh(remote_status_command(remote_root, fail_case)))
    failure_marker = failed_final.get("markers", {}).get("FAKE_EXECUTOR_EXECUTION.json", {})
    if failure_marker.get("execution_count") != 1 or failure_marker.get("exit_code") != 23:
        raise AssertionError(f"post-accept failure fixture was not recorded exactly once: {failed_final}")
    if failed_duplicate.get("status") != "ALREADY_ACCEPTED" or failed_duplicate.get("new_session"):
        raise AssertionError(f"post-accept failure incorrectly allowed a retry: {failed_duplicate}")
    if failed.get("marker_sha256") != failed_final.get("marker_sha256"):
        raise AssertionError("post-accept failure evidence changed after duplicate")
    verify_marker_order(failed_final, (
        "DISPATCH_CLAIM.json", "DISPATCH_ACCEPTED.json", "LAUNCHER_ENTERED.json",
        "FAKE_EXECUTOR_EXECUTION.json", "EXECUTOR_EXIT.json",
    ))
    return {
        **base_record(),
        "status": "TASK04_RECOVERY170_GATE_E_DISCONNECT_AND_FAIL_CLOSED_PASS",
        "disconnect_fixture_case_id": case_id,
        "disconnect_identity_sha256": identity(case_id)[0],
        "remote_acceptance_claim_observed_before_disconnect": True,
        "client_disconnected_after_claim": True,
        "same_state_completed_after_reconnect": True,
        "disconnect_execution_count": 1,
        "disconnect_duplicate_dispatch": duplicate,
        "disconnect_final_remote_status": final,
        "postaccept_failure_fixture_case_id": fail_case,
        "postaccept_failure_execution_count": 1,
        "postaccept_failure_exit_code": 23,
        "postaccept_failure_duplicate_dispatch": failed_duplicate,
        "postaccept_failure_final_remote_status": failed_final,
        "postaccept_failure_retry_blocked": True,
        "preaccept_no_state_retry_covered_by_gate_a": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gate", choices=("d", "e"), required=True)
    parser.add_argument("--remote-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = gate_d(args.remote_root) if args.gate == "d" else gate_e(args.remote_root)
    encoded = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    path = args.output
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(encoded)
        stream.flush()
        os.fsync(stream.fileno())
    dirfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dirfd)
    finally:
        os.close(dirfd)
    print(json.dumps({"status": result["status"], "evidence": str(path), "sha256": sha256_bytes(encoded)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
