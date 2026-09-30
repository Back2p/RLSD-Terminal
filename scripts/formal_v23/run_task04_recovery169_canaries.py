#!/usr/bin/env python3
"""Run Protocol169 detached-dispatch canaries over the real SSH transport."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
TASK04_EVIDENCE = ROOT / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01"
DISPATCHER = ROOT / "scripts/formal_v23/task04_lr_low_recovery169_dispatcher.py"
WRAPPER = ROOT / "scripts/formal_v23/task04_lr_low_recovery169_wrapper.py"
REMOTE = "ywj@120.221.130.26"
PORT = 56015
REMOTE_CANARY_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/protocol169_canary")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def identity(canary_id: str) -> str:
    payload = (json.dumps({"protocol": 169, "canary_id": canary_id}, sort_keys=True, separators=(",", ":")) + "\n").encode()
    return sha256_bytes(payload)


def state_dir(canary_id: str) -> Path:
    if not canary_id.replace("_", "").isalnum():
        raise ValueError("canary id must be alphanumeric/underscore")
    return REMOTE_CANARY_ROOT / canary_id


def ssh_argv(remote_command: str, *, proxy_failure: bool = False) -> list[str]:
    argv = ["ssh", "-p", str(PORT), "-o", "BatchMode=yes", "-o", "ConnectTimeout=12"]
    if proxy_failure:
        argv += ["-o", "ProxyCommand=/usr/bin/false"]
    return argv + [REMOTE, remote_command]


def run_ssh(remote_command: str, *, timeout: float = 20, proxy_failure: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ssh_argv(remote_command, proxy_failure=proxy_failure),
        capture_output=True, text=True, timeout=timeout,
    )


def parse_json_result(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    if result.returncode != 0:
        raise RuntimeError(f"remote command exited {result.returncode}: {result.stderr[-2000:]} {result.stdout[-2000:]}")
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError(f"remote command returned no JSON: {result.stderr}")
    try:
        return json.loads(lines[-1])
    except json.JSONDecodeError as error:
        raise RuntimeError(f"remote command did not return JSON: {result.stdout[-2000:]} {result.stderr[-2000:]}") from error


def remote_dispatch_command(remote_root: Path, canary_id: str, *, response_delay: int = 0, executor_seconds: float = 0.5, hold_seconds: float = 8) -> str:
    digest = identity(canary_id)
    remote_dispatcher = remote_root / "scripts/formal_v23" / DISPATCHER.name
    remote_wrapper = remote_root / "scripts/formal_v23" / WRAPPER.name
    args = [
        "python3", "-B", str(remote_dispatcher), "remote-dispatch",
        "--mode", "canary", "--identity-sha256", digest,
        "--state-dir", str(state_dir(canary_id)),
        "--dispatcher", str(remote_dispatcher), "--dispatcher-sha256", sha256_file(DISPATCHER),
        "--wrapper", str(remote_wrapper), "--wrapper-sha256", sha256_file(WRAPPER),
        "--launcher-sha256", sha256_file(WRAPPER),
        "--transport-root", str(remote_root),
        "--executor-seconds", str(executor_seconds),
        "--session-hold-seconds", str(hold_seconds),
        "--response-delay-seconds", str(response_delay),
    ]
    return " ".join(shlex.quote(item) for item in args)


def remote_status_command(remote_root: Path, canary_id: str) -> str:
    remote_dispatcher = remote_root / "scripts/formal_v23" / DISPATCHER.name
    args = [
        "python3", "-B", str(remote_dispatcher), "remote-status",
        "--mode", "canary", "--identity-sha256", identity(canary_id),
        "--state-dir", str(state_dir(canary_id)),
    ]
    return " ".join(shlex.quote(item) for item in args)


def remote_acceptance_claim(status: dict[str, Any]) -> dict[str, Any] | None:
    """The remote exclusive claim—not a later wrapper marker—is acceptance."""
    marker = status.get("markers", {}).get("DISPATCH_CLAIM.json")
    return marker if isinstance(marker, dict) else None


def wait_complete(remote_root: Path, canary_id: str, timeout_seconds: float = 25) -> dict[str, Any]:
    end = time.monotonic() + timeout_seconds
    last: dict[str, Any] = {}
    while time.monotonic() < end:
        result = run_ssh(remote_status_command(remote_root, canary_id), timeout=15)
        last = parse_json_result(result)
        if "CANARY_COMPLETE.json" in last.get("markers", {}):
            return last
        time.sleep(0.4)
    raise TimeoutError(f"canary did not complete: {json.dumps(last, sort_keys=True)}")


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
        "protocol": 169,
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": "lh4090-node031",
        "transport": "ssh -p 56015",
        "controller_sha256": sha256_file(Path(__file__).resolve()),
        "dispatcher_sha256": sha256_file(DISPATCHER),
        "wrapper_sha256": sha256_file(WRAPPER),
        "model_free_canary_only": True,
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
        "checkpoint_or_export": False,
    }


def gate_d(remote_root: Path) -> dict[str, Any]:
    canary_id = "gate_d_normal_dispatch_claim_boundary_v2"
    first = parse_json_result(run_ssh(remote_dispatch_command(remote_root, canary_id)))
    completed = wait_complete(remote_root, canary_id)
    accepted_bytes = completed["markers"]["DISPATCH_ACCEPTED.json"]
    duplicate = parse_json_result(run_ssh(remote_dispatch_command(remote_root, canary_id)))
    final = parse_json_result(run_ssh(remote_status_command(remote_root, canary_id)))
    if first.get("status") != "REMOTE_DISPATCH_ACCEPTED" or not first.get("new_session"):
        raise AssertionError(f"Gate D first dispatch was not newly accepted: {first}")
    if duplicate.get("status") != "ALREADY_ACCEPTED" or duplicate.get("new_session"):
        raise AssertionError(f"Gate D duplicate was not query-only: {duplicate}")
    if accepted_bytes != final.get("markers", {}).get("DISPATCH_ACCEPTED.json"):
        raise AssertionError("Gate D duplicate changed the acceptance marker")
    complete = final.get("markers", {}).get("CANARY_COMPLETE.json", {})
    if complete.get("execution_count") != 1 or final.get("status") != "COMPLETED":
        raise AssertionError(f"Gate D execution was not exactly once: {final}")
    return {
        **base_record(),
        "status": "TASK04_RECOVERY169_GATE_D_NORMAL_DETACHED_CANARY_PASS",
        "canary_id": canary_id,
        "identity_sha256": identity(canary_id),
        "first_dispatch": first,
        "duplicate_dispatch": duplicate,
        "final_remote_status": final,
        "dispatch_request_count": 2,
        "remote_session_created_count": 1,
        "execution_count": 1,
        "acceptance_marker_unchanged_after_duplicate": True,
    }


def gate_e_accept_then_disconnect(remote_root: Path) -> dict[str, Any]:
    canary_id = "gate_e_accept_then_disconnect"
    command = remote_dispatch_command(remote_root, canary_id, response_delay=30, executor_seconds=2.5, hold_seconds=8)
    client = subprocess.Popen(ssh_argv(command), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    accepted = None
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        status = parse_json_result(run_ssh(remote_status_command(remote_root, canary_id), timeout=15))
        marker = remote_acceptance_claim(status)
        if marker is not None:
            accepted = status
            break
        if client.poll() is not None:
            stdout, stderr = client.communicate()
            raise RuntimeError(
                "Gate E case 1 dispatcher client exited before remote acceptance: "
                + json.dumps({"returncode": client.returncode, "stdout": stdout, "stderr": stderr, "last_status": status}, sort_keys=True)
            )
        time.sleep(0.35)
    if accepted is None:
        if client.poll() is None:
            client.terminate()
            try:
                client.wait(timeout=5)
            except subprocess.TimeoutExpired:
                client.kill()
                client.wait(timeout=5)
        stdout, stderr = client.communicate()
        last_status = parse_json_result(run_ssh(remote_status_command(remote_root, canary_id), timeout=15))
        raise TimeoutError(
            "Gate E case 1 did not observe DISPATCH_CLAIM before local disconnect: "
            + json.dumps({"returncode": client.returncode, "stdout": stdout, "stderr": stderr, "last_status": last_status}, sort_keys=True)
        )
    # Intentionally terminate only this local SSH transport process after remote acceptance.
    client.send_signal(signal.SIGTERM)
    try:
        client.wait(timeout=5)
    except subprocess.TimeoutExpired:
        client.kill()
        client.wait(timeout=5)
    completed = wait_complete(remote_root, canary_id)
    duplicate = parse_json_result(run_ssh(remote_dispatch_command(remote_root, canary_id)))
    final = parse_json_result(run_ssh(remote_status_command(remote_root, canary_id)))
    complete = final.get("markers", {}).get("CANARY_COMPLETE.json", {})
    if duplicate.get("status") != "ALREADY_ACCEPTED" or duplicate.get("new_session"):
        raise AssertionError(f"case 1 duplicate dispatch was not blocked: {duplicate}")
    if complete.get("execution_count") != 1 or final.get("status") != "COMPLETED":
        raise AssertionError(f"case 1 did not complete exactly once after disconnect: {final}")
    return {
        **base_record(),
        "status": "TASK04_RECOVERY169_GATE_E_ACCEPTED_THEN_DISCONNECT_PASS",
        "canary_id": canary_id,
        "identity_sha256": identity(canary_id),
        "client_disconnected_after_remote_acceptance": True,
        "client_transport_exit_after_disconnect": client.returncode,
        "remote_acceptance_boundary": "DISPATCH_CLAIM_exclusive_fsync",
        "remote_acceptance_claim": accepted.get("markers", {}).get("DISPATCH_CLAIM.json"),
        "remote_acceptance_observed_before_disconnect": remote_acceptance_claim(accepted) is not None,
        "accepted_state_survived_reconnect": bool(completed.get("markers", {}).get("DISPATCH_ACCEPTED.json")),
        "duplicate_dispatch": duplicate,
        "final_remote_status": final,
        "remote_session_created_count": 1,
        "execution_count": 1,
    }


def gate_e_preaccept_failure_then_transport_retry(remote_root: Path) -> dict[str, Any]:
    canary_id = "gate_e_preaccept_failure_then_retry"
    baseline = parse_json_result(run_ssh(remote_status_command(remote_root, canary_id)))
    if baseline.get("status") != "NOT_ACCEPTED" or baseline.get("markers"):
        raise AssertionError(f"case 2 canary namespace was not absent before test: {baseline}")
    failed = run_ssh(remote_dispatch_command(remote_root, canary_id), timeout=15, proxy_failure=True)
    if failed.returncode == 0:
        raise AssertionError("case 2 intentional pre-accept transport failure unexpectedly succeeded")
    after_failure = parse_json_result(run_ssh(remote_status_command(remote_root, canary_id)))
    if after_failure.get("status") != "NOT_ACCEPTED" or after_failure.get("markers") or after_failure.get("blockers"):
        raise AssertionError(f"remote state appeared before acceptance: {after_failure}")
    accepted = parse_json_result(run_ssh(remote_dispatch_command(remote_root, canary_id)))
    completed = wait_complete(remote_root, canary_id)
    duplicate = parse_json_result(run_ssh(remote_dispatch_command(remote_root, canary_id)))
    final = parse_json_result(run_ssh(remote_status_command(remote_root, canary_id)))
    complete = final.get("markers", {}).get("CANARY_COMPLETE.json", {})
    if accepted.get("status") != "REMOTE_DISPATCH_ACCEPTED" or not accepted.get("new_session"):
        raise AssertionError(f"case 2 transport retry did not dispatch once: {accepted}")
    if duplicate.get("status") != "ALREADY_ACCEPTED" or duplicate.get("new_session"):
        raise AssertionError(f"case 2 duplicate was not blocked: {duplicate}")
    if complete.get("execution_count") != 1 or final.get("status") != "COMPLETED":
        raise AssertionError(f"case 2 did not execute exactly once: {final}")
    return {
        **base_record(),
        "status": "TASK04_RECOVERY169_GATE_E_PREACCEPT_TRANSPORT_RETRY_PASS",
        "canary_id": canary_id,
        "identity_sha256": identity(canary_id),
        "intentional_preaccept_transport_failure": {
            "returncode": failed.returncode,
            "stderr": failed.stderr[-1500:],
        },
        "remote_state_absent_after_transport_failure": True,
        "accepted_state_survived_retry": bool(completed.get("markers", {}).get("DISPATCH_ACCEPTED.json")),
        "accepted_dispatch": accepted,
        "duplicate_dispatch": duplicate,
        "final_remote_status": final,
        "remote_session_created_count": 1,
        "execution_count": 1,
        "transport_retry_is_not_scientific_retry": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gate", choices=("d", "e-accepted", "e-preaccept"), required=True)
    parser.add_argument("--output-dir", type=Path, default=TASK04_EVIDENCE / "status")
    parser.add_argument("--remote-root", type=Path, default=Path("/mnt/data/ywj/formal_v23_task04_transport169"))
    args = parser.parse_args()
    if args.gate == "d":
        result = gate_d(args.remote_root)
        name = "task04_lr_low_recovery169_gate_d_normal_canary.json"
    elif args.gate == "e-accepted":
        result = gate_e_accept_then_disconnect(args.remote_root)
        name = "task04_lr_low_recovery169_gate_e_accepted_disconnect.json"
    else:
        result = gate_e_preaccept_failure_then_transport_retry(args.remote_root)
        name = "task04_lr_low_recovery169_gate_e_preaccept_retry.json"
    output = args.output_dir / name
    write_record(output, result)
    print(json.dumps({"status": result["status"], "evidence": str(output), "sha256": sha256_file(output)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
