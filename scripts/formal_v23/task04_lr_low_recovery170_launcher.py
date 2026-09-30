#!/usr/bin/env python3
"""Future TASK04 V5 scientific launcher; permanently disabled by Protocol170.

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
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


V5_EXECUTION_ENABLED = False
TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
TASK03_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04")
PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
EVIDENCE_REL = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
AUTH_PATH = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json"
RUN_STARTED_NAME = "RUN_STARTED.json"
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
        real_v5_bindings,
        validate_real_v5_authorization,
    )
    from verify_task04_recovery170_bundle import verify_bundle

    inventory_path = evidence / "manifests/task04_execution_bundle_recovery170_sha256.json"
    config_path = evidence / "configs/lr_low_recovery170_v5_resolved.json"
    inventory = verify_bundle(bundle, inventory_path, expected_source_commit=None)
    validate_real_v5_authorization(
        auth,
        expected_sha256=expected_auth_sha,
        actual_bindings=real_v5_bindings(bundle),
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
    collision_candidates = [
        *(Path(value) for value in EXPECTED_OUTPUT_ROOTS.values()),
        resource_path,
        run_started,
        TASK04_ROOT / "status/v5_dispatch",
    ]
    assert_no_output_collisions(collision_candidates)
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
        "output_roots_absent": True,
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
    env = dict(os.environ)
    env["TASK03_TRAINER_SOURCE"] = str(TASK03_ROOT / "runtime/turn_credit_pilot_train.py")
    env["TASK04_LR_ARM"] = "LR-LOW"
    env["PYTHONPATH"] = os.pathsep.join((
        str(evidence / "runtime"),
        str(TASK03_ROOT / "runtime"),
        str(TASK03_ROOT / "runtime/terminal_overlay"),
    ))
    env["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
    env["PYTHONUNBUFFERED"] = "1"
    result = subprocess.run(
        [str(PYTHON), str(bootstrap), "--resolved-config", str(config_path)],
        cwd=TASK04_ROOT, env=env, check=False,
    )
    return result.returncode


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
