"""Idempotent remote dispatch primitive for Protocol 169 model-free canaries.

Importing this module uses only the Python standard library.  Scientific V5
execution is deliberately disabled here; a future separately authorized
protocol must bind and enable its launcher.
"""

from __future__ import annotations

import argparse
import hashlib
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

from task04_lr_low_recovery170_contract import (
    EXPECTED_OUTPUT_ROOTS as V5_EXPECTED_OUTPUT_ROOTS,
    FIXTURE_ROOT as V5_FIXTURE_ROOT,
    TASK04_ROOT as V5_TASK04_ROOT,
    TRANSPORT170_ROOT,
    V5_EXECUTION_ENABLED,
    canonical_sha256,
    real_v5_bindings,
    validate_fixture_auth,
    validate_real_v5_authorization,
)


TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
TRANSPORT_ROOT = Path("/mnt/data/ywj/formal_v23_task04_transport169")
CANARY_ROOT = TASK04_ROOT / "status/protocol169_canary"
V5_DISPATCH_ROOT = TASK04_ROOT / "status/v5_dispatch"
V5_AUTH = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json"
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


def safe_state_dir(mode: str, path: Path, *, fixture_only: bool = False) -> Path:
    """Accept only the dedicated canary or future-V5 namespace."""
    expected_root = (
        CANARY_ROOT if mode == "canary"
        else V5_FIXTURE_ROOT if mode == "v5" and fixture_only
        else V5_DISPATCH_ROOT if mode == "v5"
        else None
    )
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


def is_matching_wrapper_process(cmdline: str, identity_sha256: str, mode: str = "canary") -> bool:
    """Match exact wrapper argv/mode/identity, never a status query carrying the hash."""
    if mode not in ("canary", "v5") or not HEX64.fullmatch(identity_sha256):
        return False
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
        flag_values("--mode") == [mode]
        and flag_values("--identity-sha256") == [identity_sha256]
    )


def matching_dispatch_processes(identity_sha256: str, mode: str = "canary") -> list[dict[str, object]]:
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
        if is_matching_wrapper_process(cmdline, identity_sha256, mode):
            matches.append({"pid": int(entry.name), "cmdline": cmdline[:500]})
    return matches


def _marker_snapshot(
    mode: str, identity: str, state_dir: Path, run_root: Path | None,
    *, fixture_only: bool = False,
) -> Snapshot:
    name = session_name(mode, identity)
    processes = matching_dispatch_processes(identity, mode)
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


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _contained(path: Path, root: Path) -> bool:
    path = path.resolve(strict=True)
    root = root.resolve(strict=True)
    return path != root and root in path.parents


def _remote_dispatch_v5_fixture(args: argparse.Namespace) -> int:
    """Run only a synthetic-auth, stdlib fake-executor transport fixture."""
    if args.fixture_only is not True:
        raise SystemExit("V5 fixture dispatch requires the explicit fixture-only flag")
    if socket.gethostname() != "lh4090-node031":
        raise SystemExit(f"unexpected host: {socket.gethostname()}")
    if any(name == "torch" or name == "ray" or name.startswith("vllm") or name.startswith("transformers") for name in sys.modules):
        raise SystemExit("model/runtime import detected before Protocol170 fixture dispatch")

    identity = args.identity_sha256
    if not HEX64.fullmatch(identity):
        raise SystemExit("fixture identity must be a lowercase SHA256")
    from task04_lr_low_recovery170_contract import FIXTURE_CASES, FIXTURE_AUTH_REL, validate_fixture_auth

    if args.fixture_case_id not in FIXTURE_CASES:
        raise SystemExit("unknown Protocol170 fixture case")
    transport_root = Path(args.transport_root).resolve(strict=True)
    transport_base = TRANSPORT170_ROOT.resolve(strict=True)
    if transport_root != transport_base and transport_base not in transport_root.parents:
        raise SystemExit("Protocol170 transport root is outside its dedicated namespace")
    bundle = Path(args.bundle_root).resolve(strict=True)
    if bundle != transport_root and transport_root not in bundle.parents:
        raise SystemExit("Protocol170 fixture bundle is outside its dedicated transport root")

    dispatcher_path = Path(args.dispatcher).resolve(strict=True)
    wrapper = Path(args.wrapper).resolve(strict=True)
    executor = Path(args.executor).resolve(strict=True)
    for path in (dispatcher_path, wrapper, executor):
        if not _contained(path, bundle):
            raise SystemExit(f"Protocol170 fixture executable is outside the sealed bundle: {path}")
    _verify_file_sha(dispatcher_path, args.dispatcher_sha256)
    _verify_file_sha(wrapper, args.wrapper_sha256)
    _verify_file_sha(executor, args.executor_sha256)
    if args.launcher_sha256 != args.executor_sha256:
        raise SystemExit("fixture launcher hash must bind the exact fake executor bytes")

    fixture_auth_path = Path(args.fixture_auth_file).resolve(strict=True)
    expected_fixture_parent = (bundle / FIXTURE_AUTH_REL).resolve(strict=True)
    if fixture_auth_path.parent != expected_fixture_parent or fixture_auth_path.name != f"{args.fixture_case_id}.json":
        raise SystemExit("synthetic authorization is outside the sealed fixture directory")
    fixture_auth = json.loads(fixture_auth_path.read_text(encoding="utf-8"))
    state_dir = safe_state_dir("v5", Path(args.state_dir), fixture_only=True)
    expected_state_dir = Path(os.path.abspath(V5_FIXTURE_ROOT / args.fixture_case_id))
    if state_dir != expected_state_dir:
        raise SystemExit("fixture state directory does not match its isolated case id")
    canonical_auth_sha = validate_fixture_auth(
        fixture_auth,
        case_id=args.fixture_case_id,
        expected_sha256=args.fixture_auth_sha256,
        actual_fixture_sha256=args.fixture_auth_raw_sha256,
        fixture_auth_path=fixture_auth_path,
        bundle_root=bundle,
        state_dir=state_dir,
        fixture_root=V5_FIXTURE_ROOT,
    )
    if identity != canonical_auth_sha:
        raise SystemExit("fixture dispatch identity must equal canonical synthetic-auth SHA256")
    name = session_name("v5", identity)
    if args.session_name is not None and args.session_name != name:
        raise SystemExit("fixture session name is not the fixed V5 identity-derived name")
    if not 0 <= args.fixture_exit_code <= 125:
        raise SystemExit("fixture executor exit code must be between 0 and 125")
    if not 0 <= args.response_delay_seconds <= 120:
        raise SystemExit("fixture response delay is outside the bounded test range")

    # Synthetic fixtures must never share a path with the real V5 authorization
    # or any scientific output root. This check is read-only.
    if V5_AUTH.exists() or V5_AUTH.is_symlink():
        raise SystemExit("official V5 authorization unexpectedly exists during fixture dispatch")
    collisions = [str(Path(value)) for value in V5_EXPECTED_OUTPUT_ROOTS.values()
                  if Path(value).exists() or Path(value).is_symlink()]
    if collisions:
        raise SystemExit(f"official V5 output collision during fixture dispatch: {collisions}")
    if state_dir.exists() or state_dir.is_symlink():
        # A duplicate is query-only; do not rewrite any existing marker.
        snapshot = _marker_snapshot("v5", identity, state_dir, None, fixture_only=True)
        decision = {
            "status": "ALREADY_ACCEPTED" if snapshot.blockers() else "FIXTURE_STATE_COLLISION_FAIL_CLOSED",
            "blockers": snapshot.blockers(),
            "new_session": False,
            "session_name": name,
            "identity_sha256": identity,
            "state_dir": str(state_dir),
            "remote_acceptance_boundary": "DISPATCH_CLAIM_exclusive_fsync",
        }
        print(json.dumps(decision, sort_keys=True))
        return 0 if decision["status"] == "ALREADY_ACCEPTED" else 75

    def snapshot() -> Snapshot:
        return _marker_snapshot("v5", identity, state_dir, None, fixture_only=True)

    def create_claim() -> tuple[bool, str]:
        claim = {
            "protocol": 170,
            "status": "PROTOCOL170_V5_FIXTURE_DISPATCH_CLAIMED",
            "mode": "v5_model_free_fixture",
            "dispatch_identity_sha256": identity,
            "authorization_sha256": canonical_auth_sha,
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
            return False, "exclusive fixture dispatch claim already exists"
        return True, "exclusive fixture dispatch claim fsynced"

    def create_session() -> tuple[bool, str]:
        wrapper_command = "exec " + " ".join(shlex.quote(str(item)) for item in (
            sys.executable, "-B", str(wrapper),
            "--mode", "v5", "--fixture-only",
            "--identity-sha256", identity,
            "--state-dir", str(state_dir),
            "--session-name", name,
            "--dispatcher-sha256", args.dispatcher_sha256,
            "--wrapper-sha256", args.wrapper_sha256,
            "--launcher-sha256", args.launcher_sha256,
            "--bundle-root", str(bundle),
            "--fixture-case-id", args.fixture_case_id,
            "--fixture-auth-file", str(fixture_auth_path),
            "--fixture-auth-sha256", args.fixture_auth_sha256,
            "--fixture-auth-raw-sha256", args.fixture_auth_raw_sha256,
            "--executor", str(executor),
            "--executor-sha256", args.executor_sha256,
            "--fixture-exit-code", str(args.fixture_exit_code),
        ))
        result = subprocess.run(
            ["tmux", "new-session", "-d", "-s", name, wrapper_command],
            capture_output=True, text=True,
        )
        return result.returncode == 0, (result.stdout + result.stderr).strip()

    decision = dispatch_once(snapshot=snapshot, create_claim=create_claim, create_session=create_session)
    decision.update({
        "session_name": name,
        "identity_sha256": identity,
        "state_dir": str(state_dir),
        "remote_acceptance_boundary": "DISPATCH_CLAIM_exclusive_fsync",
        "mode": "v5_model_free_fixture",
        "utc": datetime.now(timezone.utc).isoformat(),
    })
    print(json.dumps(decision, sort_keys=True))
    if decision["status"] in ("NOT_ACCEPTED", "REMOTE_ACCEPTED_SESSION_FAILED"):
        return 75
    if decision["status"] == "REMOTE_DISPATCH_ACCEPTED" and args.response_delay_seconds:
        time.sleep(args.response_delay_seconds)
    return 0


def _remote_dispatch_v5_scientific(args: argparse.Namespace) -> int:
    """Future V5 path: fail before any state mutation in this protocol."""
    if V5_EXECUTION_ENABLED is not True:
        raise SystemExit("Protocol170 V5 scientific dispatch is disabled before DISPATCH_CLAIM")
    if socket.gethostname() != "lh4090-node031":
        raise SystemExit(f"unexpected host: {socket.gethostname()}")
    if any(name == "torch" or name == "ray" or name.startswith("vllm") or name.startswith("transformers") for name in sys.modules):
        raise SystemExit("model/runtime import detected before V5 scientific launcher")
    bundle = Path(args.bundle_root).resolve(strict=True)
    transport_root = Path(args.transport_root).resolve(strict=True)
    transport_base = TRANSPORT170_ROOT.resolve(strict=True)
    if transport_root != transport_base and transport_base not in transport_root.parents:
        raise SystemExit("Protocol170 V5 transport root is outside its dedicated namespace")
    if bundle != transport_root and transport_root not in bundle.parents:
        raise SystemExit("Protocol170 V5 bundle is outside its dedicated transport root")
    dispatcher_path = Path(args.dispatcher).resolve(strict=True)
    wrapper = Path(args.wrapper).resolve(strict=True)
    launcher = Path(args.launcher).resolve(strict=True)
    scientific_python_launcher = bundle / "scripts/formal_v23/task04_lr_low_recovery170_launcher.py"
    for path in (dispatcher_path, wrapper, launcher, scientific_python_launcher):
        if not _contained(path, bundle):
            raise SystemExit(f"V5 executable is outside the sealed bundle: {path}")
    _verify_file_sha(dispatcher_path, args.dispatcher_sha256)
    _verify_file_sha(wrapper, args.wrapper_sha256)
    _verify_file_sha(launcher, args.launcher_sha256)
    scientific_python_launcher_sha256 = _file_sha256(scientific_python_launcher)
    auth_path = Path(args.auth_file).resolve(strict=True)
    if auth_path != V5_AUTH.resolve() or auth_path.is_symlink():
        raise SystemExit("V5 authorization path is not the exact official path")
    if not HEX64.fullmatch(args.auth_sha256):
        raise SystemExit("V5 canonical authorization SHA256 is malformed")
    from task04_lr_low_recovery170_contract import (
        EXPECTED_OUTPUT_ROOTS, real_v5_bindings, validate_real_v5_authorization,
    )
    auth = json.loads(auth_path.read_text(encoding="utf-8"))
    validate_real_v5_authorization(
        auth,
        expected_sha256=args.auth_sha256,
        actual_bindings=real_v5_bindings(bundle),
        actual_output_roots=dict(EXPECTED_OUTPUT_ROOTS),
    )
    identity = canonical_sha256(auth)
    if identity != args.identity_sha256:
        raise SystemExit("V5 dispatch identity does not equal canonical authorization SHA256")
    state_dir = safe_state_dir("v5", Path(args.state_dir), fixture_only=False)
    expected_state = Path(os.path.abspath(V5_DISPATCH_ROOT / identity[:16]))
    if state_dir != expected_state:
        raise SystemExit("V5 dispatch state directory is not the authorization-derived namespace")
    name = session_name("v5", identity)
    if args.session_name is not None and args.session_name != name:
        raise SystemExit("V5 fixed session name mismatch")
    collisions = [str(Path(value)) for value in V5_EXPECTED_OUTPUT_ROOTS.values()
                  if Path(value).exists() or Path(value).is_symlink()]
    if collisions:
        raise SystemExit(f"V5 output collision before dispatch claim: {collisions}")
    if args.auth_sha256 != canonical_sha256(auth):
        raise SystemExit("V5 auth canonical SHA256 mismatch")

    def snapshot() -> Snapshot:
        run_root = Path(V5_EXPECTED_OUTPUT_ROOTS["run_root"])
        return _marker_snapshot("v5", identity, state_dir, run_root, fixture_only=False)

    def create_claim() -> tuple[bool, str]:
        claim = {
            "protocol": 170,
            "status": "PROTOCOL170_V5_REMOTE_DISPATCH_CLAIMED",
            "mode": "v5_scientific",
            "dispatch_identity_sha256": identity,
            "authorization_sha256": args.auth_sha256,
            "dispatcher_sha256": args.dispatcher_sha256,
            "wrapper_sha256": args.wrapper_sha256,
            "launcher_sha256": args.launcher_sha256,
            "scientific_launcher_python_sha256": scientific_python_launcher_sha256,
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
            return False, "exclusive V5 dispatch claim already exists"
        return True, "exclusive V5 dispatch claim fsynced"

    def create_session() -> tuple[bool, str]:
        command = "exec " + " ".join(shlex.quote(str(item)) for item in (
            sys.executable, "-B", str(wrapper),
            "--mode", "v5", "--identity-sha256", identity,
            "--state-dir", str(state_dir), "--session-name", name,
            "--dispatcher-sha256", args.dispatcher_sha256,
            "--wrapper-sha256", args.wrapper_sha256,
            "--launcher-sha256", args.launcher_sha256,
            "--scientific-python-launcher-sha256", scientific_python_launcher_sha256,
            "--bundle-root", str(bundle), "--auth-file", str(auth_path),
            "--auth-sha256", args.auth_sha256,
            "--launcher", str(launcher),
        ))
        result = subprocess.run(["tmux", "new-session", "-d", "-s", name, command], capture_output=True, text=True)
        return result.returncode == 0, (result.stdout + result.stderr).strip()

    decision = dispatch_once(snapshot=snapshot, create_claim=create_claim, create_session=create_session)
    decision.update({
        "session_name": name,
        "identity_sha256": identity,
        "state_dir": str(state_dir),
        "remote_acceptance_boundary": "DISPATCH_CLAIM_exclusive_fsync",
        "mode": "v5_scientific",
    })
    print(json.dumps(decision, sort_keys=True))
    return 0 if decision["status"] not in ("NOT_ACCEPTED", "REMOTE_ACCEPTED_SESSION_FAILED") else 75


def _remote_dispatch(args: argparse.Namespace) -> int:
    if args.mode == "v5":
        if args.fixture_only:
            return _remote_dispatch_v5_fixture(args)
        return _remote_dispatch_v5_scientific(args)
    if socket.gethostname() != "lh4090-node031":
        raise SystemExit(f"unexpected host: {socket.gethostname()}")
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
    fixture_only = bool(args.fixture_only)
    if args.mode == "v5" and not fixture_only and V5_EXECUTION_ENABLED is not True:
        # Read-only status of the official namespace is permitted while the
        # launcher is disabled; this does not create directories or markers.
        state_dir = safe_state_dir("v5", Path(args.state_dir), fixture_only=False)
    else:
        state_dir = safe_state_dir(args.mode, Path(args.state_dir), fixture_only=fixture_only)
    snapshot = _marker_snapshot(args.mode, identity, state_dir, None, fixture_only=fixture_only)
    name = session_name(args.mode, identity)
    status = "ALREADY_ACCEPTED" if snapshot.blockers() else "NOT_ACCEPTED"
    if (state_dir / "CANARY_COMPLETE.json").is_file():
        status = "COMPLETED"
    elif (state_dir / "EXECUTOR_EXIT.json").is_file():
        exit_marker = json.loads((state_dir / "EXECUTOR_EXIT.json").read_text(encoding="utf-8"))
        if exit_marker.get("exit_code") != 0:
            status = "FAILED_AFTER_ACCEPTANCE"
    markers = {}
    marker_sha256 = {}
    marker_mtime_ns = {}
    for filename in (
        "DISPATCH_CLAIM.json", "DISPATCH_ACCEPTED.json", "LAUNCHER_ENTERED.json",
        "EXECUTOR_EXIT.json", "FAKE_EXECUTOR_EXECUTION.json", "CANARY_COMPLETE.json",
    ):
        path = state_dir / filename
        if path.is_file() and not path.is_symlink():
            raw = path.read_bytes()
            markers[filename] = json.loads(raw)
            marker_sha256[filename] = hashlib.sha256(raw).hexdigest()
            marker_mtime_ns[filename] = path.stat().st_mtime_ns
    print(json.dumps({
        "status": status,
        "session_name": name,
        "identity_sha256": identity,
        "state_dir": str(state_dir),
        "blockers": snapshot.blockers(),
        "markers": markers,
        "marker_sha256": marker_sha256,
        "marker_mtime_ns": marker_mtime_ns,
        "matching_processes": matching_dispatch_processes(identity, args.mode),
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
    dispatch.add_argument("--fixture-only", action="store_true")
    dispatch.add_argument("--fixture-case-id")
    dispatch.add_argument("--fixture-auth-file")
    dispatch.add_argument("--fixture-auth-sha256")
    dispatch.add_argument("--fixture-auth-raw-sha256")
    dispatch.add_argument("--bundle-root")
    dispatch.add_argument("--executor")
    dispatch.add_argument("--executor-sha256")
    dispatch.add_argument("--fixture-exit-code", type=int, default=0)
    dispatch.add_argument("--session-name")
    dispatch.add_argument("--auth-file")
    dispatch.add_argument("--auth-sha256")
    dispatch.add_argument("--launcher")
    dispatch.set_defaults(func=_remote_dispatch)
    status = sub.add_parser("remote-status")
    status.add_argument("--mode", choices=("canary", "v5"), required=True)
    status.add_argument("--identity-sha256", required=True)
    status.add_argument("--state-dir", required=True)
    status.add_argument("--fixture-only", action="store_true")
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
