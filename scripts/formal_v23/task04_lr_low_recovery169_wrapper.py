"""Detached, stdlib-only Protocol169 canary wrapper.

V5 scientific execution is intentionally not enabled in Protocol 169.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
CANARY_ROOT = TASK04_ROOT / "status/protocol169_canary"


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_create_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.parent / f".{path.name}.tmp.{os.getpid()}.{time.time_ns()}"
    data = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode("utf-8")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temp, path)
        dirfd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
    finally:
        try:
            temp.unlink()
        except FileNotFoundError:
            pass


def run(args: argparse.Namespace) -> int:
    if args.mode != "canary":
        raise SystemExit("Protocol169 wrapper is canary-only; no V5 scientific launch is enabled")
    if socket.gethostname() != "lh4090-node031":
        raise SystemExit(f"unexpected host: {socket.gethostname()}")
    if any(name in sys.modules for name in ("torch", "ray", "vllm")):
        raise SystemExit("model/runtime import detected in the model-free canary")
    if len(args.identity_sha256) != 64 or any(ch not in "0123456789abcdef" for ch in args.identity_sha256):
        raise SystemExit("canary identity must be a lowercase SHA256")
    state_dir = Path(args.state_dir).resolve()
    expected_root = CANARY_ROOT.resolve()
    if state_dir == expected_root or expected_root not in state_dir.parents:
        raise SystemExit("canary state path is outside the dedicated canary namespace")
    wrapper = Path(__file__).resolve(strict=True)
    if file_sha256(wrapper) != args.wrapper_sha256:
        raise SystemExit("wrapper SHA256 mismatch")
    if args.session_name != f"task04_p169_canary_{args.identity_sha256[:16]}":
        raise SystemExit("unexpected canary session name")
    if args.launcher_sha256 != args.wrapper_sha256:
        raise SystemExit("canary executor hash must bind the wrapper bytes")
    common = {
        "protocol": 169,
        "mode": "model_free_canary",
        "dispatch_identity_sha256": args.identity_sha256,
        "authorization_sha256": None,
        "canary_identity_sha256": args.identity_sha256,
        "dispatcher_sha256": args.dispatcher_sha256,
        "wrapper_sha256": args.wrapper_sha256,
        "launcher_sha256": args.launcher_sha256,
        "host": socket.gethostname(),
        "utc": datetime.now(timezone.utc).isoformat(),
        "fixed_session_name": args.session_name,
        "remote_pid": os.getpid(),
        "run_namespace": str(state_dir),
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
    }
    claim_path = state_dir / "DISPATCH_CLAIM.json"
    if not claim_path.is_file() or claim_path.is_symlink():
        raise SystemExit("remote dispatcher claim is absent; wrapper will not execute")
    claim = json.loads(claim_path.read_text(encoding="utf-8"))
    if (
        claim.get("dispatch_identity_sha256") != args.identity_sha256
        or claim.get("fixed_session_name") != args.session_name
        or claim.get("dispatcher_sha256") != args.dispatcher_sha256
        or claim.get("wrapper_sha256") != args.wrapper_sha256
        or claim.get("launcher_sha256") != args.launcher_sha256
    ):
        raise SystemExit("remote dispatcher claim identity/session mismatch")
    atomic_create_json(state_dir / "DISPATCH_ACCEPTED.json", {**common, "status": "PROTOCOL169_REMOTE_DISPATCH_ACCEPTED"})
    atomic_create_json(state_dir / "LAUNCHER_ENTERED.json", {**common, "status": "PROTOCOL169_CANARY_EXECUTOR_ENTERED"})
    time.sleep(args.executor_seconds)
    atomic_create_json(state_dir / "CANARY_COMPLETE.json", {
        **common,
        "status": "PROTOCOL169_CANARY_COMPLETE",
        "execution_count": 1,
        "operation": "stdlib_sleep_only",
    })
    time.sleep(args.session_hold_seconds)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("canary", "v5"), required=True)
    parser.add_argument("--identity-sha256", required=True)
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--session-name", required=True)
    parser.add_argument("--dispatcher-sha256", required=True)
    parser.add_argument("--wrapper-sha256", required=True)
    parser.add_argument("--launcher-sha256", required=True)
    parser.add_argument("--executor-seconds", type=float, default=1.0)
    parser.add_argument("--session-hold-seconds", type=float, default=5.0)
    args = parser.parse_args()
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
