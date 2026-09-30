#!/usr/bin/env python3
"""Future TASK04 V5 scientific launcher; disabled pending separate authorization.

All imports are standard-library-only until the execution switch is checked.
The launcher performs no model/runtime import and creates no output when the
Protocol170 switch is false. A later protocol must reseal this file before it
can be enabled.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


V5_EXECUTION_ENABLED = True
TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
TASK03_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04")
PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
EVIDENCE_REL = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
AUTH_PATH = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json"
RUN_STARTED_NAME = "RUN_STARTED.json"
DISPATCH_MARKER_NAMES = (
    "DISPATCH_CLAIM.json",
    "DISPATCH_ACCEPTED.json",
    "LAUNCHER_ENTERED.json",
)
DISPATCH_MARKER_STATUSES = {
    "DISPATCH_CLAIM.json": "PROTOCOL170_V5_REMOTE_DISPATCH_CLAIMED",
    "DISPATCH_ACCEPTED.json": "PROTOCOL170_V5_DISPATCH_ACCEPTED",
    "LAUNCHER_ENTERED.json": "PROTOCOL170_V5_LAUNCHER_ENTERED",
}
DISPATCH_COUNTER_FIELDS = (
    "model_calls", "generation", "optimizer_updates", "critic_calls",
    "teacher_forwards", "evaluation",
)
HEX64 = re.compile(r"^[0-9a-f]{64}$")
TASK_PROCESS_MARKERS = (
    "task03", "task04", "turn_credit_pilot_train.py",
    "launch_task04_lr_low_recovery", "task04_lr_low_recovery",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: dict[str, Any]) -> str:
    raw = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
    return hashlib.sha256(raw).hexdigest()


def write_exclusive_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    dirfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dirfd)
    finally:
        os.close(dirfd)


def validate_no_resume(config: dict[str, Any]) -> None:
    trainer = config.get("trainer", {})
    if trainer.get("resume_mode") != "none" or trainer.get("resume_path") is not None:
        raise RuntimeError("V5 resume is forbidden")
    if trainer.get("turn_credit", {}).get("checkpoint_steps") != [10]:
        raise RuntimeError("V5 checkpoint policy is not final-only U10")


def assert_no_output_collisions(paths: list[Path]) -> None:
    collisions = [str(path) for path in paths if path.exists() or path.is_symlink()]
    if collisions:
        raise RuntimeError(f"V5 output collision: {collisions}")


def _contains_symlink_component(path: Path) -> bool:
    absolute = Path(os.path.abspath(path))
    cursor = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        cursor = cursor / part
        if cursor.is_symlink():
            return True
    return False


def expected_v5_dispatch_bindings(
    *,
    auth_sha256: str,
    state_dir: Path,
    host: str,
    dispatcher_sha256: str,
    wrapper_sha256: str,
    launcher_sha256: str,
    scientific_launcher_python_sha256: str,
) -> dict[str, Any]:
    """Canonical immutable fields expected in all three real V5 markers."""
    if not HEX64.fullmatch(auth_sha256):
        raise RuntimeError("V5 authorization identity must be a lowercase SHA256")
    hashes = (dispatcher_sha256, wrapper_sha256, launcher_sha256, scientific_launcher_python_sha256)
    if any(not HEX64.fullmatch(value) for value in hashes):
        raise RuntimeError("V5 dispatch marker contains a malformed source SHA256")
    return {
        "protocol": 170,
        "mode": "v5_scientific",
        "dispatch_identity_sha256": auth_sha256,
        "authorization_sha256": auth_sha256,
        "dispatcher_sha256": dispatcher_sha256,
        "wrapper_sha256": wrapper_sha256,
        "launcher_sha256": launcher_sha256,
        "scientific_launcher_python_sha256": scientific_launcher_python_sha256,
        "fixed_session_name": f"task04_lr_low_v5_{auth_sha256[:16]}",
        "run_namespace": str(state_dir),
        "host": host,
    }


def validate_v5_dispatch_state_and_outputs(
    *,
    dispatch_root: Path,
    auth_sha256: str,
    expected_bindings: dict[str, Any],
    output_roots: dict[str, str],
    resource_preflight_path: Path,
    run_started_path: Path,
) -> dict[str, Any]:
    """Validate required transport markers and absent scientific outputs.

    This same read-only function is used by the real launcher and Protocol171
    synthetic preflight.  A valid per-identity dispatch state is an input,
    not an output collision.  All other identities/children fail closed.
    """
    if not HEX64.fullmatch(auth_sha256):
        raise RuntimeError("V5 authorization identity must be a lowercase SHA256")
    root = Path(os.path.abspath(dispatch_root))
    if _contains_symlink_component(root) or not root.is_dir():
        raise RuntimeError("official V5 dispatch root is missing, non-directory, or symlinked")
    state_dir = root / auth_sha256[:16]
    if _contains_symlink_component(state_dir) or not state_dir.is_dir():
        raise RuntimeError("exact authorization-derived V5 dispatch state is missing or unsafe")
    children = sorted(path.name for path in root.iterdir())
    if children != [auth_sha256[:16]]:
        raise RuntimeError(f"unexpected V5 dispatch identity child: {children}")
    marker_children = sorted(path.name for path in state_dir.iterdir())
    if marker_children != sorted(DISPATCH_MARKER_NAMES):
        raise RuntimeError(f"unknown, missing, or conflicting V5 dispatch marker: {marker_children}")
    if expected_bindings.get("run_namespace") != str(state_dir):
        raise RuntimeError("expected V5 dispatch bindings target a different state/run namespace")
    if expected_bindings.get("dispatch_identity_sha256") != auth_sha256:
        raise RuntimeError("expected V5 dispatch bindings target a different authorization identity")

    dynamic_fields = {"status", "utc", "remote_pid", *DISPATCH_COUNTER_FIELDS}
    expected_keys = set(expected_bindings) | dynamic_fields
    validated = {}
    marker_mtimes = {}
    for name in DISPATCH_MARKER_NAMES:
        path = state_dir / name
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"V5 dispatch marker is absent, non-regular, or symlinked: {name}")
        try:
            marker = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise RuntimeError(f"V5 dispatch marker is unreadable or invalid JSON: {name}") from error
        if not isinstance(marker, dict) or set(marker) != expected_keys:
            raise RuntimeError(f"V5 dispatch marker has unknown/missing fields: {name}")
        if any(marker.get(key) != value for key, value in expected_bindings.items()):
            raise RuntimeError(f"V5 dispatch marker identity/hash/host binding mismatch: {name}")
        if marker.get("status") != DISPATCH_MARKER_STATUSES[name]:
            raise RuntimeError(f"V5 dispatch marker status mismatch: {name}")
        try:
            utc_value = marker["utc"]
            if not isinstance(utc_value, str):
                raise ValueError("timestamp is not a string")
            parsed_utc = datetime.fromisoformat(utc_value.replace("Z", "+00:00"))
            if parsed_utc.tzinfo is None:
                raise ValueError("timestamp is not timezone-aware")
        except (TypeError, ValueError, AttributeError) as error:
            raise RuntimeError(f"V5 dispatch marker timestamp is invalid: {name}") from error
        if isinstance(marker.get("remote_pid"), bool) or not isinstance(marker.get("remote_pid"), int) or marker["remote_pid"] <= 0:
            raise RuntimeError(f"V5 dispatch marker remote PID is invalid: {name}")
        if any(isinstance(marker.get(counter), bool) or not isinstance(marker.get(counter), int) or marker[counter] != 0 for counter in DISPATCH_COUNTER_FIELDS):
            raise RuntimeError(f"nonzero model/runtime counter in pre-scientific marker: {name}")
        validated[name] = marker
        marker_mtimes[name] = path.stat().st_mtime_ns

    # The transport source call order is separately hash-bound.  Filesystem
    # mtimes may tie, so this check deliberately accepts nondecreasing times.
    ordered_mtimes = [marker_mtimes[name] for name in DISPATCH_MARKER_NAMES]
    if ordered_mtimes != sorted(ordered_mtimes):
        raise RuntimeError(f"V5 dispatch marker mtimes are reversed: {marker_mtimes}")

    collision_candidates = [*(Path(value) for value in output_roots.values()), resource_preflight_path, run_started_path]
    assert_no_output_collisions(collision_candidates)
    return {
        "status": "TASK04_RECOVERY171_REAL_PATH_PREFLIGHT_PASS",
        "dispatch_root": str(root),
        "dispatch_state_dir": str(state_dir),
        "identity_children": children,
        "validated_markers": list(DISPATCH_MARKER_NAMES),
        "marker_mtime_ns": marker_mtimes,
        "marker_mtime_ties_allowed": True,
        "scientific_outputs_absent": True,
        "markers": validated,
    }


def validate_v5_inputs(bundle: Path, expected_auth_sha: str) -> dict[str, Any]:
    """Read-only future authorization/config/hash/runtime/resource validation."""
    if socket.gethostname() != "lh4090-node031":
        raise RuntimeError(f"unexpected host: {socket.gethostname()}")
    if any(name == "torch" or name == "ray" or name.startswith("vllm") or name.startswith("transformers") for name in sys.modules):
        raise RuntimeError("model/runtime package imported before V5 preflight")
    if not PYTHON.is_file() or not os.access(PYTHON, os.X_OK):
        raise RuntimeError("pinned TASK04 Python runtime is unavailable")
    if AUTH_PATH.is_symlink() or not AUTH_PATH.is_file():
        raise RuntimeError("exact official V5 authorization is missing or symlinked")
    auth = json.loads(AUTH_PATH.read_text(encoding="utf-8"))
    if canonical_sha256(auth) != expected_auth_sha:
        raise RuntimeError("official V5 authorization canonical SHA256 mismatch")

    scripts = bundle / "scripts/formal_v23"
    evidence = bundle / EVIDENCE_REL
    sys.path.insert(0, str(scripts))
    sys.path.insert(0, str(evidence / "runtime"))
    from task04_lr_low_recovery170_contract import (
        EXPECTED_OUTPUT_ROOTS,
        V5_DISPATCH_ROOT,
        real_v5_bindings,
        validate_real_v5_authorization,
    )
    from verify_task04_recovery171_bundle import verify_bundle

    inventory_path = evidence / "manifests/task04_execution_bundle_recovery172_v5_enabled_r2_sha256.json"
    config_path = evidence / "configs/lr_low_recovery170_v5_resolved.json"
    inventory = verify_bundle(bundle, inventory_path, expected_source_commit=None)
    actual_bindings = real_v5_bindings(bundle)
    validate_real_v5_authorization(
        auth,
        expected_sha256=expected_auth_sha,
        actual_bindings=actual_bindings,
        actual_output_roots=dict(EXPECTED_OUTPUT_ROOTS),
    )
    config = json.loads(config_path.read_text(encoding="utf-8"))
    run_root = Path(EXPECTED_OUTPUT_ROOTS["run_root"])
    if config["trainer"]["policy"]["model"]["path"] != "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B":
        raise RuntimeError("frozen Qwen3-8B path changed")
    if config["trainer"]["policy"]["optimizer_config"]["lr"] != 5e-7 or config["trainer"]["seed"] != 17:
        raise RuntimeError("frozen LOW learning-rate or seed changed")
    if config["generator"]["max_turns"] != 8 or config["generator"]["n_samples_per_prompt"] != 4:
        raise RuntimeError("frozen H8/rollout count changed")
    validate_no_resume(config)
    expected_paths = {
        "ckpt_path": f"{run_root}/checkpoints",
        "export_path": f"{run_root}/exports",
    }
    for key, value in expected_paths.items():
        if config["trainer"].get(key) != value:
            raise RuntimeError(f"recovery config path mismatch: trainer.{key}")

    resource_path = TASK04_ROOT / "status/lr_low_recovery170_v5_train_start_resource_preflight.json"
    run_started = run_root / "status" / RUN_STARTED_NAME
    shell_launcher_path = bundle / "scripts/formal_v23/launch_task04_lr_low_recovery170_v5.sh"
    python_launcher_path = bundle / "scripts/formal_v23/task04_lr_low_recovery170_launcher.py"
    if Path(__file__).resolve(strict=True) != python_launcher_path.resolve(strict=True):
        raise RuntimeError("scientific Python launcher is not the exact sealed bundle file")
    if sha256_file(shell_launcher_path) != actual_bindings["scientific_launcher_sha256"]:
        raise RuntimeError("scientific shell launcher is not the exact sealed bundle file")
    if sha256_file(python_launcher_path) != actual_bindings["scientific_launcher_python_sha256"]:
        raise RuntimeError("scientific Python launcher SHA256 differs from the authorization binding")
    expected_marker_bindings = expected_v5_dispatch_bindings(
        auth_sha256=expected_auth_sha,
        state_dir=V5_DISPATCH_ROOT / expected_auth_sha[:16],
        host=socket.gethostname(),
        dispatcher_sha256=actual_bindings["dispatcher_sha256"],
        wrapper_sha256=actual_bindings["wrapper_sha256"],
        launcher_sha256=actual_bindings["scientific_launcher_sha256"],
        scientific_launcher_python_sha256=sha256_file(python_launcher_path),
    )
    dispatch_state = validate_v5_dispatch_state_and_outputs(
        dispatch_root=V5_DISPATCH_ROOT,
        auth_sha256=expected_auth_sha,
        expected_bindings=expected_marker_bindings,
        output_roots=dict(EXPECTED_OUTPUT_ROOTS),
        resource_preflight_path=resource_path,
        run_started_path=run_started,
    )
    active = active_task_processes()
    if active:
        raise RuntimeError(f"active TASK03/TASK04 process detected: {active}")
    gpu = gpu_snapshot()
    if len(gpu["gpus"]) != 8 or any(item["name"] != "NVIDIA GeForce RTX 4090" or item["memory_used_mib"] != 0 for item in gpu["gpus"]):
        raise RuntimeError(f"fresh 8x4090 idle check failed: {gpu['gpus']}")
    if gpu["compute_processes"]:
        raise RuntimeError(f"NVIDIA compute process list is nonempty: {gpu['compute_processes']}")

    # Shared Protocol167 helper is the sole projection/guard implementation.
    from task04_lr_low_recovery167_preflight import project_resource_guard

    disk = project_resource_guard(__import__("shutil").disk_usage("/mnt/data").free)
    return {
        "inventory": inventory,
        "config_sha256": sha256_file(config_path),
        "auth_sha256": expected_auth_sha,
        "gpu": gpu,
        "active_processes": active,
        "disk": disk,
        "dispatch_state": dispatch_state,
        "output_roots_absent": dispatch_state["scientific_outputs_absent"],
    }


def active_task_processes() -> list[dict[str, Any]]:
    ancestors: set[int] = set()
    pid = os.getpid()
    while pid > 1:
        ancestors.add(pid)
        try:
            pid = int(Path(f"/proc/{pid}/stat").read_text().split()[3])
        except (OSError, ValueError, IndexError):
            break
    matches = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) in ancestors:
            continue
        try:
            cmd = entry.joinpath("cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        lowered = cmd.lower()
        if any(marker in lowered for marker in TASK_PROCESS_MARKERS) or f"{TASK04_ROOT}/runs/" in cmd:
            matches.append({"pid": int(entry.name), "cmdline": cmd[:500]})
    return matches


def gpu_snapshot() -> dict[str, Any]:
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,name,memory.used", "--format=csv,noheader,nounits"],
        check=True, capture_output=True, text=True,
    )
    gpus = []
    for line in result.stdout.splitlines():
        index, name, memory = (item.strip() for item in line.split(","))
        gpus.append({"index": int(index), "name": name, "memory_used_mib": int(memory)})
    apps = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name", "--format=csv,noheader"], capture_output=True, text=True)
    return {"gpus": gpus, "compute_processes": apps.stdout.strip()}


def execute_enabled_v5(bundle: Path, expected_auth_sha: str) -> int:
    """Future execution path; unreachable until a later protocol reseals the switch."""
    preflight = validate_v5_inputs(bundle, expected_auth_sha)
    evidence = bundle / EVIDENCE_REL
    config_path = evidence / "configs/lr_low_recovery170_v5_resolved.json"
    from task04_lr_low_recovery170_contract import EXPECTED_OUTPUT_ROOTS
    run_root = Path(EXPECTED_OUTPUT_ROOTS["run_root"])
    resource = TASK04_ROOT / "status/lr_low_recovery170_v5_train_start_resource_preflight.json"
    write_exclusive_json(resource, {
        "status": "TASK04_RECOVERY170_V5_TRAIN_START_RESOURCE_PREFLIGHT_PASS",
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "launcher_sha256": sha256_file(Path(__file__)),
        "disk": preflight["disk"],
        "gpus": preflight["gpu"]["gpus"],
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
    })
    run_root.mkdir(parents=True, exist_ok=False)
    for name in ("status", "metrics", "checkpoints", "exports"):
        (run_root / name).mkdir()
    write_exclusive_json(run_root / "status" / RUN_STARTED_NAME, {
        "status": "TASK04_RECOVERY170_V5_RUN_STARTED",
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "authorization_sha256": expected_auth_sha,
        "model_calls": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
    })
    bootstrap = evidence / "runtime/task04_train_bootstrap.py"
    from task04_lr_low_recovery171_runtime_env import build_trainer_environment

    env = build_trainer_environment(os.environ, bundle_root=bundle)
    run_log = run_root / "runner.log"
    telemetry = run_root / "gpu_telemetry.csv"
    telemetry_stderr = run_root / "gpu_telemetry.stderr"
    for path in (run_log, telemetry, telemetry_stderr):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        os.close(fd)

    sampler: subprocess.Popen[bytes] | None = None
    run_rc = 127
    try:
        with telemetry.open("ab", buffering=0) as telemetry_stream, telemetry_stderr.open("ab", buffering=0) as telemetry_error:
            sampler = subprocess.Popen(
                ["nvidia-smi", "--query-gpu=index,timestamp,memory.used,utilization.gpu,power.draw", "--format=csv,noheader,nounits", "-l", "5"],
                stdout=telemetry_stream,
                stderr=telemetry_error,
            )
            with run_log.open("ab", buffering=0) as log_stream:
                try:
                    result = subprocess.run(
                        [str(PYTHON), str(bootstrap), "--resolved-config", str(config_path)],
                        cwd=TASK04_ROOT, env=env, stdout=log_stream, stderr=subprocess.STDOUT,
                        check=False,
                    )
                    run_rc = result.returncode
                except OSError as error:
                    log_stream.write(f"trainer launch error: {error!r}\n".encode("utf-8", "replace"))
                    run_rc = 127
    except OSError as error:
        with run_log.open("ab") as log_stream:
            log_stream.write(f"telemetry launch error: {error!r}\n".encode("utf-8", "replace"))
        run_rc = 127
    finally:
        if sampler is not None:
            sampler.terminate()
            try:
                sampler.wait(timeout=10)
            except subprocess.TimeoutExpired:
                sampler.kill()
                sampler.wait(timeout=10)
        write_exclusive_text(run_root / "status/exit_code", f"{run_rc}\n")
        write_exclusive_text(run_root / "status/end_time", datetime.now(timezone.utc).isoformat() + "\n")
    return run_rc


def write_exclusive_text(path: Path, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())
    dirfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dirfd)
    finally:
        os.close(dirfd)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-root", type=Path, required=True)
    parser.add_argument("--auth-sha256", default=os.environ.get("TASK04_AUTH_SHA256", ""))
    args = parser.parse_args()
    if V5_EXECUTION_ENABLED is not True:
        raise SystemExit("Protocol170 V5 launcher is disabled before auth, resource checks, or output creation")
    if not args.auth_sha256:
        raise SystemExit("TASK04_AUTH_SHA256 is required")
    return execute_enabled_v5(args.bundle_root.resolve(strict=True), args.auth_sha256)


if __name__ == "__main__":
    raise SystemExit(main())
