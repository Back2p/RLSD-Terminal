"""Idempotent remote dispatch primitive for Protocol 169 model-free canaries.

Importing this module uses only the Python standard library.  Scientific V5
execution is deliberately disabled here; a future separately authorized
protocol must bind and enable its launcher.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable


TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
TRANSPORT_ROOT = Path("/mnt/data/ywj/formal_v23_task04_transport169")
CANARY_ROOT = TASK04_ROOT / "status/protocol169_canary"
V5_DISPATCH_ROOT = TASK04_ROOT / "status/v5_dispatch"
V5_AUTH = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json"
V5_EXECUTION_ENABLED = False
HEX64 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class Snapshot:
    session_exists: bool = False
    claim_exists: bool = False
    accepted_exists: bool = False
    entered_exists: bool = False
    resource_preflight_exists: bool = False
    run_started_exists: bool = False
    run_root_exists: bool = False
    matching_process_exists: bool = False

    def blockers(self) -> list[str]:
        checks = (
            ("fixed_session", self.session_exists),
            ("dispatch_claim", self.claim_exists),
            ("dispatch_accepted", self.accepted_exists),
            ("launcher_entered", self.entered_exists),
            ("resource_preflight", self.resource_preflight_exists),
            ("run_started", self.run_started_exists),
            ("run_root", self.run_root_exists),
            ("matching_process", self.matching_process_exists),
        )
        return [name for name, present in checks if present]


def session_name(mode: str, identity_sha256: str) -> str:
    if not HEX64.fullmatch(identity_sha256):
        raise ValueError("dispatch identity must be a lowercase SHA256")
    if mode == "v5":
        return f"task04_lr_low_v5_{identity_sha256[:16]}"
    if mode == "canary":
        return f"task04_p169_canary_{identity_sha256[:16]}"
    raise ValueError(f"unsupported dispatch mode: {mode!r}")


def safe_state_dir(mode: str, path: Path) -> Path:
    """Accept only the dedicated canary or future-V5 namespace."""
    expected_root = CANARY_ROOT if mode == "canary" else V5_DISPATCH_ROOT if mode == "v5" else None
    if expected_root is None:
        raise ValueError(f"unsupported dispatch mode: {mode!r}")
    resolved_root = Path(os.path.abspath(expected_root))
    resolved_path = Path(os.path.abspath(path))
    if resolved_path == resolved_root or resolved_root not in resolved_path.parents:
        raise ValueError(f"state path is outside the dedicated {mode} namespace")
    cursor = Path(resolved_path.anchor)
    for component in resolved_path.parts[1:]:
        cursor = cursor / component
        if cursor.exists() and cursor.is_symlink():
            raise ValueError(f"symlinked state path component: {cursor}")
    return resolved_path


def existing_snapshot(state_dir: Path, *, session: bool, run_root: Path | None, process: bool) -> Snapshot:
    return Snapshot(
        session_exists=session,
        claim_exists=(state_dir / "DISPATCH_CLAIM.json").exists(),
        accepted_exists=(state_dir / "DISPATCH_ACCEPTED.json").exists(),
        entered_exists=(state_dir / "LAUNCHER_ENTERED.json").exists(),
        resource_preflight_exists=(state_dir / "train_start_resource_preflight.json").exists(),
        run_started_exists=(state_dir / "RUN_STARTED.json").exists() or (
            run_root is not None and (run_root / "status/RUN_STARTED.json").exists()
        ),
        run_root_exists=run_root is not None and (run_root.exists() or run_root.is_symlink()),
        matching_process_exists=process,
    )


def dispatch_once(
    *,
    snapshot: Callable[[], Snapshot],
    create_claim: Callable[[], tuple[bool, str]],
    create_session: Callable[[], tuple[bool, str]],
) -> dict[str, object]:
    """Create at most one session; repeated calls only report existing state."""
    before = snapshot()
    blockers = before.blockers()
    if blockers:
        return {"status": "ALREADY_ACCEPTED", "blockers": blockers, "new_session": False}
    claimed, claim_detail = create_claim()
    if not claimed:
        after_claim = snapshot()
        return {
            "status": "ACCEPTED_OR_AMBIGUOUS_FAIL_CLOSED" if after_claim.blockers() else "NOT_ACCEPTED",
            "blockers": after_claim.blockers(),
            "new_session": False,
            "detail": claim_detail,
        }
    created, detail = create_session()
    if created:
        return {
            "status": "REMOTE_DISPATCH_ACCEPTED",
            "blockers": ["dispatch_claim"],
            "new_session": True,
            "claim_detail": claim_detail,
            "detail": detail,
        }
    after = snapshot()
    after_blockers = after.blockers()
    if after_blockers:
        return {
            "status": "ACCEPTED_OR_AMBIGUOUS_FAIL_CLOSED",
            "blockers": after_blockers,
            "new_session": False,
            "detail": detail,
        }
    return {
        "status": "REMOTE_ACCEPTED_SESSION_FAILED",
        "blockers": ["dispatch_claim"],
        "new_session": False,
        "claim_detail": claim_detail,
        "detail": detail,
    }


def _atomic_create_json(path: Path, payload: dict[str, object]) -> None:
    """Publish a complete JSON marker atomically, exclusively, and durably."""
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


def _has_tmux_session(name: str) -> bool:
    result = subprocess.run(["tmux", "has-session", "-t", f"={name}"], capture_output=True)
    return result.returncode == 0


def _ancestor_pids() -> set[int]:
    result = {os.getpid()}
    current = os.getpid()
    while current > 1:
        try:
            current = int(Path(f"/proc/{current}/stat").read_text().split()[3])
        except (OSError, ValueError, IndexError):
            break
        result.add(current)
    return result


def is_matching_wrapper_process(cmdline: str, identity_sha256: str) -> bool:
    """Match only the detached canary wrapper, never a status query carrying the hash."""
    try:
        argv = shlex.split(cmdline)
    except ValueError:
        return False
    wrapper_positions = [
        index for index, value in enumerate(argv)
        if Path(value).name == "task04_lr_low_recovery169_wrapper.py"
    ]
    if len(wrapper_positions) != 1:
        return False

    def flag_values(flag: str) -> list[str]:
        return [argv[index + 1] for index, value in enumerate(argv[:-1]) if value == flag]

    return (
        flag_values("--mode") == ["canary"]
        and flag_values("--identity-sha256") == [identity_sha256]
    )


def matching_dispatch_processes(identity_sha256: str) -> list[dict[str, object]]:
    ancestors = _ancestor_pids()
    matches: list[dict[str, object]] = []
    proc = Path("/proc")
    for entry in proc.iterdir():
        if not entry.name.isdigit() or int(entry.name) in ancestors:
            continue
        try:
            cmdline = entry.joinpath("cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
        except (OSError, ProcessLookupError):
            continue
        if is_matching_wrapper_process(cmdline, identity_sha256):
            matches.append({"pid": int(entry.name), "cmdline": cmdline[:500]})
    return matches


def _marker_snapshot(mode: str, identity: str, state_dir: Path, run_root: Path | None) -> Snapshot:
    name = session_name(mode, identity)
    processes = matching_dispatch_processes(identity)
    return existing_snapshot(
        state_dir,
        session=_has_tmux_session(name),
        run_root=run_root,
        process=bool(processes),
    )


def _verify_file_sha(path: Path, expected: str) -> None:
    import hashlib

    if not HEX64.fullmatch(expected) or not path.is_file() or path.is_symlink():
        raise RuntimeError(f"required regular file/hash is invalid: {path}")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != expected:
        raise RuntimeError(f"SHA256 mismatch for {path}: {digest}")


def _remote_dispatch(args: argparse.Namespace) -> int:
    if socket.gethostname() != "lh4090-node031":
        raise SystemExit(f"unexpected host: {socket.gethostname()}")
    if args.mode == "v5":
        if V5_EXECUTION_ENABLED is not True:
            raise SystemExit("Protocol169 prepares V5 contract only; scientific V5 dispatch is disabled")
        raise SystemExit("V5 launcher integration requires a later separately authorized protocol")
    identity = args.identity_sha256
    name = session_name(args.mode, identity)
    state_dir = safe_state_dir(args.mode, Path(args.state_dir))
    if args.mode != "canary":
        raise SystemExit("only model-free canary dispatch is enabled")
    transport_root = Path(args.transport_root).resolve(strict=True)
    transport_base = TRANSPORT_ROOT.resolve(strict=True)
    if transport_root != transport_base and transport_base not in transport_root.parents:
        raise SystemExit("transport root must be the dedicated Protocol169 root or its isolated child")
    wrapper = Path(args.wrapper).resolve(strict=True)
    if transport_root not in wrapper.parents:
        raise SystemExit("canary wrapper must be in the dedicated Protocol169 transfer root")
    dispatcher_path = Path(args.dispatcher).resolve(strict=True)
    if transport_root not in dispatcher_path.parents:
        raise SystemExit("dispatcher must be in the dedicated Protocol169 transfer root")
    _verify_file_sha(wrapper, args.wrapper_sha256)
    _verify_file_sha(dispatcher_path, args.dispatcher_sha256)
    if args.launcher_sha256 != args.wrapper_sha256:
        raise SystemExit("canary executor hash must bind the exact model-free wrapper bytes")
    if not 0 <= args.response_delay_seconds <= 120:
        raise SystemExit("response delay must be between 0 and 120 seconds")

    state_dir.parent.mkdir(parents=True, exist_ok=True)

    def snapshot() -> Snapshot:
        return _marker_snapshot("canary", identity, state_dir, None)

    def create_claim() -> tuple[bool, str]:
        claim = {
            "protocol": 169,
            "status": "PROTOCOL169_REMOTE_DISPATCH_CLAIMED",
            "mode": "model_free_canary",
            "dispatch_identity_sha256": identity,
            "authorization_sha256": None,
            "canary_identity_sha256": identity,
            "dispatcher_sha256": args.dispatcher_sha256,
            "wrapper_sha256": args.wrapper_sha256,
            "launcher_sha256": args.launcher_sha256,
            "host": socket.gethostname(),
            "utc": datetime.now(timezone.utc).isoformat(),
            "fixed_session_name": name,
            "remote_pid": os.getpid(),
            "run_namespace": str(state_dir),
            "model_calls": 0,
            "generation": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "evaluation": 0,
        }
        try:
            _atomic_create_json(state_dir / "DISPATCH_CLAIM.json", claim)
        except FileExistsError:
            return False, "exclusive dispatch claim already exists"
        return True, "exclusive dispatch claim fsynced"

    def create_session() -> tuple[bool, str]:
        wrapper_command = "exec " + " ".join(
            shlex.quote(str(item)) for item in (
                sys.executable, "-B", str(wrapper), "--mode", "canary",
                "--identity-sha256", identity, "--state-dir", str(state_dir),
                "--session-name", name, "--dispatcher-sha256", args.dispatcher_sha256,
                "--wrapper-sha256", args.wrapper_sha256, "--launcher-sha256", args.launcher_sha256,
                "--executor-seconds", str(args.executor_seconds),
                "--session-hold-seconds", str(args.session_hold_seconds),
            )
        )
        result = subprocess.run(
            ["tmux", "new-session", "-d", "-s", name, wrapper_command],
            capture_output=True, text=True,
        )
        return result.returncode == 0, (result.stdout + result.stderr).strip()

    decision = dispatch_once(snapshot=snapshot, create_claim=create_claim, create_session=create_session)
    if decision["status"] == "REMOTE_DISPATCH_ACCEPTED":
        decision["session_name"] = name
        decision["identity_sha256"] = identity
        decision["remote_acceptance_boundary"] = "DISPATCH_CLAIM_exclusive_fsync"
        decision["state_dir"] = str(state_dir)
        decision["utc"] = datetime.now(timezone.utc).isoformat()
        if args.response_delay_seconds:
            time.sleep(args.response_delay_seconds)
    else:
        decision["session_name"] = name
        decision["identity_sha256"] = identity
        decision["state_dir"] = str(state_dir)
        decision["utc"] = datetime.now(timezone.utc).isoformat()
    print(json.dumps(decision, sort_keys=True))
    if decision["status"] in ("NOT_ACCEPTED", "REMOTE_ACCEPTED_SESSION_FAILED"):
        return 75
    return 0


def _remote_status(args: argparse.Namespace) -> int:
    if socket.gethostname() != "lh4090-node031":
        raise SystemExit(f"unexpected host: {socket.gethostname()}")
    identity = args.identity_sha256
    state_dir = safe_state_dir(args.mode, Path(args.state_dir))
    snapshot = _marker_snapshot(args.mode, identity, state_dir, None)
    name = session_name(args.mode, identity)
    status = "ALREADY_ACCEPTED" if snapshot.blockers() else "NOT_ACCEPTED"
    if (state_dir / "CANARY_COMPLETE.json").is_file():
        status = "COMPLETED"
    markers = {}
    for filename in ("DISPATCH_CLAIM.json", "DISPATCH_ACCEPTED.json", "LAUNCHER_ENTERED.json", "CANARY_COMPLETE.json"):
        path = state_dir / filename
        if path.is_file() and not path.is_symlink():
            markers[filename] = json.loads(path.read_text(encoding="utf-8"))
    print(json.dumps({
        "status": status,
        "session_name": name,
        "identity_sha256": identity,
        "state_dir": str(state_dir),
        "blockers": snapshot.blockers(),
        "markers": markers,
        "matching_processes": matching_dispatch_processes(identity),
    }, sort_keys=True))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    dispatch = sub.add_parser("remote-dispatch")
    dispatch.add_argument("--mode", choices=("canary", "v5"), required=True)
    dispatch.add_argument("--identity-sha256", required=True)
    dispatch.add_argument("--state-dir", required=True)
    dispatch.add_argument("--transport-root", default=str(TRANSPORT_ROOT))
    dispatch.add_argument("--dispatcher", required=True)
    dispatch.add_argument("--dispatcher-sha256", required=True)
    dispatch.add_argument("--wrapper", required=True)
    dispatch.add_argument("--wrapper-sha256", required=True)
    dispatch.add_argument("--launcher-sha256", required=True)
    dispatch.add_argument("--executor-seconds", type=float, default=1.0)
    dispatch.add_argument("--session-hold-seconds", type=float, default=5.0)
    dispatch.add_argument("--response-delay-seconds", type=float, default=0.0)
    dispatch.set_defaults(func=_remote_dispatch)
    status = sub.add_parser("remote-status")
    status.add_argument("--mode", choices=("canary", "v5"), required=True)
    status.add_argument("--identity-sha256", required=True)
    status.add_argument("--state-dir", required=True)
    status.set_defaults(func=_remote_status)
    args = parser.parse_args()
    if not HEX64.fullmatch(args.identity_sha256):
        raise SystemExit("identity must be a lowercase SHA256")
    if args.command == "remote-dispatch" and args.executor_seconds < 0.1:
        raise SystemExit("canary executor duration must be at least 0.1 seconds")
    if args.command == "remote-dispatch" and not 0 <= args.session_hold_seconds <= 30:
        raise SystemExit("session hold duration must be between 0 and 30 seconds")
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
