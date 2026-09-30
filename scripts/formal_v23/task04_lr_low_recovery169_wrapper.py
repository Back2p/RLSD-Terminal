"""Detached, stdlib-only Protocol169 canary wrapper.

V5 scientific execution is intentionally not enabled in Protocol 169.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
CANARY_ROOT = TASK04_ROOT / "status/protocol169_canary"
V5_AUTH = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json"
V5_EXECUTION_ENABLED = True
FIXTURE_ROOT = Path("/mnt/data/ywj/formal_v23_task04_transport170/protocol170_v5_bridge_fixture")
HEX64 = set("0123456789abcdef")


def _is_sha256(value: str) -> bool:
    return len(value) == 64 and set(value) <= HEX64


def _contained(path: Path, root: Path) -> bool:
    resolved_path = path.resolve(strict=True)
    resolved_root = root.resolve(strict=True)
    return resolved_path != resolved_root and resolved_root in resolved_path.parents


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


def run_canary(args: argparse.Namespace) -> int:
    if socket.gethostname() != "lh4090-node031":
        raise SystemExit(f"unexpected host: {socket.gethostname()}")
    if any(name in sys.modules for name in ("torch", "ray", "vllm")):
        raise SystemExit("model/runtime import detected in the model-free canary")
    if not _is_sha256(args.identity_sha256):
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


def run_v5_fixture(args: argparse.Namespace) -> int:
    """Execute only the isolated Protocol170 synthetic-auth fake executor."""
    if args.fixture_only is not True:
        raise SystemExit("V5 fixture execution requires the explicit fixture-only flag")
    if socket.gethostname() != "lh4090-node031":
        raise SystemExit(f"unexpected host: {socket.gethostname()}")
    if any(name in sys.modules for name in ("torch", "ray", "vllm", "transformers")):
        raise SystemExit("model/runtime import detected in the V5 fixture wrapper")
    if not _is_sha256(args.identity_sha256):
        raise SystemExit("fixture identity must be a lowercase SHA256")
    from task04_lr_low_recovery170_contract import validate_fixture_auth

    bundle = Path(args.bundle_root).resolve(strict=True)
    state_dir = Path(args.state_dir).resolve()
    fixture_auth_path = Path(args.fixture_auth_file)
    executor = Path(args.executor).resolve(strict=True)
    dispatcher_path = bundle / "scripts/formal_v23/task04_lr_low_recovery169_dispatcher.py"
    wrapper_path = Path(__file__).resolve(strict=True)
    fixture_root = FIXTURE_ROOT.resolve()
    if state_dir == fixture_root or fixture_root not in state_dir.parents or state_dir.name != args.fixture_case_id:
        raise SystemExit("fixture state path is outside the isolated Protocol170 namespace")
    fixture_auth = json.loads(fixture_auth_path.read_text(encoding="utf-8"))
    canonical_auth_sha = validate_fixture_auth(
        fixture_auth,
        case_id=args.fixture_case_id,
        expected_sha256=args.fixture_auth_sha256,
        actual_fixture_sha256=args.fixture_auth_raw_sha256,
        fixture_auth_path=fixture_auth_path,
        bundle_root=bundle,
        state_dir=state_dir,
        fixture_root=fixture_root,
    )
    if args.identity_sha256 != canonical_auth_sha:
        raise SystemExit("fixture identity must equal the synthetic authorization canonical SHA")
    session_name = f"task04_lr_low_v5_{canonical_auth_sha[:16]}"
    if args.session_name != session_name:
        raise SystemExit("unexpected deterministic V5 fixture session name")
    if not _is_sha256(args.dispatcher_sha256) or not _is_sha256(args.wrapper_sha256):
        raise SystemExit("dispatcher/wrapper SHA256 is malformed")
    if file_sha256(dispatcher_path) != args.dispatcher_sha256:
        raise SystemExit("dispatcher SHA256 mismatch")
    if file_sha256(wrapper_path) != args.wrapper_sha256:
        raise SystemExit("wrapper SHA256 mismatch")
    if file_sha256(executor) != args.executor_sha256 or args.launcher_sha256 != args.executor_sha256:
        raise SystemExit("fixture fake-executor SHA256 mismatch")
    if not _contained(executor, bundle / "scripts/formal_v23"):
        raise SystemExit("fixture executor is outside the sealed bundle")

    claim_path = state_dir / "DISPATCH_CLAIM.json"
    if not claim_path.is_file() or claim_path.is_symlink():
        raise SystemExit("V5 fixture dispatch claim is absent")
    claim = json.loads(claim_path.read_text(encoding="utf-8"))
    expected_claim = {
        "protocol": 170,
        "mode": "v5_model_free_fixture",
        "dispatch_identity_sha256": canonical_auth_sha,
        "authorization_sha256": canonical_auth_sha,
        "fixed_session_name": session_name,
        "dispatcher_sha256": args.dispatcher_sha256,
        "wrapper_sha256": args.wrapper_sha256,
        "launcher_sha256": args.launcher_sha256,
        "run_namespace": str(state_dir),
        "host": "lh4090-node031",
    }
    if any(claim.get(key) != value for key, value in expected_claim.items()):
        raise SystemExit("V5 fixture claim identity/hash binding mismatch")
    common = {
        **expected_claim,
        "canary_identity_sha256": canonical_auth_sha,
        "utc": datetime.now(timezone.utc).isoformat(),
        "remote_pid": os.getpid(),
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
    }
    atomic_create_json(state_dir / "DISPATCH_ACCEPTED.json", {
        **common, "status": "PROTOCOL170_V5_FIXTURE_DISPATCH_ACCEPTED",
    })
    atomic_create_json(state_dir / "LAUNCHER_ENTERED.json", {
        **common, "status": "PROTOCOL170_V5_FIXTURE_EXECUTOR_ENTERED",
    })
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(executor), "--state-dir", str(state_dir),
         "--identity-sha256", canonical_auth_sha, "--case-id", args.fixture_case_id,
         "--exit-code", str(args.fixture_exit_code)],
        capture_output=True, text=True, check=False,
    )
    atomic_create_json(state_dir / "EXECUTOR_EXIT.json", {
        **common,
        "status": "PROTOCOL170_V5_FIXTURE_EXECUTOR_EXITED",
        "exit_code": result.returncode,
        "stdout": result.stdout[-1000:],
        "stderr": result.stderr[-1000:],
    })
    if result.returncode != 0:
        return result.returncode
    atomic_create_json(state_dir / "CANARY_COMPLETE.json", {
        **common, "status": "PROTOCOL170_V5_FIXTURE_COMPLETE",
        "execution_count": 1, "operation": "stdlib_fake_executor_only",
    })
    return 0


def run_v5_scientific(args: argparse.Namespace) -> int:
    """Future real path. Protocol170 keeps the hard-coded switch disabled."""
    if V5_EXECUTION_ENABLED is not True:
        raise SystemExit("Protocol170 V5 scientific execution is disabled before authorization/markers")
    if args.fixture_only:
        raise SystemExit("fixture-only and scientific V5 modes are mutually exclusive")
    if socket.gethostname() != "lh4090-node031":
        raise SystemExit(f"unexpected host: {socket.gethostname()}")
    if any(name in sys.modules for name in ("torch", "ray", "vllm", "transformers")):
        raise SystemExit("model/runtime imported before the verified V5 launcher")
    from task04_lr_low_recovery170_contract import (
        EXPECTED_OUTPUT_ROOTS, V5_DISPATCH_ROOT, canonical_sha256,
        validate_real_v5_authorization,
        real_v5_bindings,
    )

    auth_path = Path(args.auth_file).resolve(strict=True)
    if auth_path != V5_AUTH.resolve():
        raise SystemExit("real V5 authorization path is not the frozen official path")
    auth = json.loads(auth_path.read_text(encoding="utf-8"))
    canonical_auth_sha = canonical_sha256(auth)
    if canonical_auth_sha != args.auth_sha256:
        raise SystemExit("real V5 authorization canonical SHA256 mismatch")
    bundle = Path(args.bundle_root).resolve(strict=True)
    scientific_python_launcher = bundle / "scripts/formal_v23/task04_lr_low_recovery170_launcher.py"
    if not _contained(scientific_python_launcher, bundle / "scripts/formal_v23"):
        raise SystemExit("scientific Python launcher is outside the sealed bundle")
    if not args.scientific_python_launcher_sha256 or not _is_sha256(args.scientific_python_launcher_sha256):
        raise SystemExit("real V5 dispatch lacks a valid scientific Python launcher SHA256")
    if file_sha256(scientific_python_launcher) != args.scientific_python_launcher_sha256:
        raise SystemExit("scientific Python launcher SHA256 mismatch")
    bindings = real_v5_bindings(bundle)
    validate_real_v5_authorization(
        auth,
        expected_sha256=args.auth_sha256,
        actual_bindings=bindings,
        actual_output_roots=dict(EXPECTED_OUTPUT_ROOTS),
    )
    if not _contained(Path(args.launcher), bundle / "scripts/formal_v23"):
        raise SystemExit("scientific launcher is outside the sealed bundle")
    if file_sha256(Path(args.launcher)) != args.launcher_sha256:
        raise SystemExit("scientific launcher SHA256 mismatch")
    state_dir = Path(args.state_dir).resolve()
    expected_state = (V5_DISPATCH_ROOT / canonical_auth_sha[:16]).resolve()
    if state_dir != expected_state:
        raise SystemExit("real V5 dispatch state does not match the canonical authorization identity")
    if any(Path(value).exists() or Path(value).is_symlink() for value in EXPECTED_OUTPUT_ROOTS.values()):
        raise SystemExit("real V5 scientific output collision; refusing overwrite")
    claim = state_dir / "DISPATCH_CLAIM.json"
    if not claim.is_file() or claim.is_symlink():
        raise SystemExit("real V5 wrapper has no durable dispatch claim")
    expected_claim = {
        "protocol": 170,
        "mode": "v5_scientific",
        "dispatch_identity_sha256": canonical_auth_sha,
        "authorization_sha256": args.auth_sha256,
        "dispatcher_sha256": args.dispatcher_sha256,
        "wrapper_sha256": args.wrapper_sha256,
        "launcher_sha256": args.launcher_sha256,
        "scientific_launcher_python_sha256": args.scientific_python_launcher_sha256,
        "fixed_session_name": f"task04_lr_low_v5_{canonical_auth_sha[:16]}",
        "run_namespace": str(state_dir),
        "host": "lh4090-node031",
    }
    observed_claim = json.loads(claim.read_text(encoding="utf-8"))
    if any(observed_claim.get(key) != value for key, value in expected_claim.items()):
        raise SystemExit("real V5 dispatch claim binding mismatch")
    common = {
        **expected_claim,
        "utc": datetime.now(timezone.utc).isoformat(),
        "remote_pid": os.getpid(),
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
    }
    atomic_create_json(state_dir / "DISPATCH_ACCEPTED.json", {
        **common, "status": "PROTOCOL170_V5_DISPATCH_ACCEPTED",
    })
    atomic_create_json(state_dir / "LAUNCHER_ENTERED.json", {
        **common, "status": "PROTOCOL170_V5_LAUNCHER_ENTERED",
    })
    env = dict(os.environ)
    env["TASK04_AUTH_SHA256"] = args.auth_sha256
    result = subprocess.run(
        [str(Path(args.launcher).resolve()), "--bundle-root", str(bundle)],
        env=env,
        check=False,
    )
    atomic_create_json(state_dir / "SCIENTIFIC_LAUNCHER_EXIT.json", {
        **common,
        "status": "PROTOCOL170_V5_SCIENTIFIC_LAUNCHER_EXITED",
        "exit_code": result.returncode,
    })
    return result.returncode


def run(args: argparse.Namespace) -> int:
    if args.mode == "canary":
        if args.fixture_only:
            raise SystemExit("Protocol169 canary mode cannot enter the V5 fixture path")
        return run_canary(args)
    if args.mode == "v5":
        if args.fixture_only:
            return run_v5_fixture(args)
        return run_v5_scientific(args)
    raise SystemExit("unsupported wrapper mode")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("canary", "v5"), required=True)
    parser.add_argument("--identity-sha256", required=True)
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--session-name", required=True)
    parser.add_argument("--dispatcher-sha256", required=True)
    parser.add_argument("--wrapper-sha256", required=True)
    parser.add_argument("--launcher-sha256", required=True)
    parser.add_argument("--scientific-python-launcher-sha256")
    parser.add_argument("--executor-seconds", type=float, default=1.0)
    parser.add_argument("--session-hold-seconds", type=float, default=5.0)
    parser.add_argument("--fixture-only", action="store_true")
    parser.add_argument("--fixture-case-id")
    parser.add_argument("--fixture-auth-file")
    parser.add_argument("--fixture-auth-sha256")
    parser.add_argument("--fixture-auth-raw-sha256")
    parser.add_argument("--bundle-root")
    parser.add_argument("--executor")
    parser.add_argument("--executor-sha256")
    parser.add_argument("--fixture-exit-code", type=int, default=0)
    parser.add_argument("--auth-file")
    parser.add_argument("--auth-sha256")
    parser.add_argument("--launcher")
    args = parser.parse_args()
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
