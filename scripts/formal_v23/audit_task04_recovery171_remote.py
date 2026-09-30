#!/usr/bin/env python3
"""Fresh read-only host/GPU/disk and immutable-attempt audit for Protocol171."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
TRANSPORT_ROOT = Path("/mnt/data/ywj/formal_v23_task04_transport171")
EVIDENCE_REL = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
V4_AUTH_SHA256 = "d8f4dff854cc2aa8b4c1f975c3e4244019fe7423f14f3538cb0bf5848a8b640f"
V4_HARD_STOP_SHA256 = "540f11b234658bdd0459eace45e33ba6860c8bd71f0c088ad1acb6786ca30b26"
EXPECTED_V2_RECORD = "48c336e280edef68a110ec41a315c4d51eaecde0aede3e2930db3c8f75948590"
EXPECTED_V2_AUTH = "eaefaee7cbc3394ba402be33e5c1407656ce1000208e8b39c2ada1418a715994"
EXPECTED_V3_AUTH = "eb16eb2f0fce0e6a4af9d064b0998b7348d89dd82b7b2ff089b5423f7ad64096"
EXPECTED_V3_STOP = "ecf39f12dd59a5c1445f806eab3c626d8634f64a604599dd8122925666d4d97b"
V5_AUTH = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json"
V5_DISPATCH = TASK04_ROOT / "status/v5_dispatch"
V5_RESOURCE = TASK04_ROOT / "status/lr_low_recovery170_v5_train_start_resource_preflight.json"
V5_RUN = TASK04_ROOT / "runs/lr_low_recovery169_v5"
V5_ENDPOINT = TASK04_ROOT / "runs/lr_low_recovery169_v5_endpoint"
V5_COMPAT = TASK04_ROOT / "compat/lr_low_recovery169_v5_update10"
TASK_PROCESS_MARKERS = (
    "task03", "task04", "turn_credit_pilot_train.py",
    "launch_task04_lr_low_recovery", "task04_lr_low_recovery",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_hash(path: Path, expected: str, label: str) -> str:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"immutable {label} is absent or symlinked: {path}")
    actual = sha256_file(path)
    if actual != expected:
        raise RuntimeError(f"immutable {label} SHA256 changed: {actual}")
    return actual


def active_task_processes() -> list[dict[str, Any]]:
    ancestors: set[int] = set()
    current = os.getpid()
    while current > 1:
        ancestors.add(current)
        try:
            current = int(Path(f"/proc/{current}/stat").read_text().split()[3])
        except (OSError, ValueError, IndexError):
            break
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) in ancestors:
            continue
        try:
            command = entry.joinpath("cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        lowered = command.lower()
        if any(marker in lowered for marker in TASK_PROCESS_MARKERS) or f"{TASK04_ROOT}/runs/" in command:
            found.append({"pid": int(entry.name), "cmdline": command[:500]})
    return found


def gpu_state() -> dict[str, Any]:
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,name,memory.used", "--format=csv,noheader,nounits"],
        check=True, capture_output=True, text=True,
    )
    gpus = []
    for line in result.stdout.splitlines():
        index, name, memory = (value.strip() for value in line.split(","))
        gpus.append({"index": int(index), "name": name, "memory_used_mib": int(memory)})
    compute = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"],
        check=True, capture_output=True, text=True,
    )
    return {"gpus": gpus, "compute_processes": compute.stdout.strip()}


def atomic_write(path: Path, payload: bytes) -> None:
    if path.exists() or path.is_symlink():
        raise RuntimeError(f"Gate E evidence already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    dirfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dirfd)
    finally:
        os.close(dirfd)


def audit(bundle: Path) -> dict[str, Any]:
    if socket.gethostname() != "lh4090-node031":
        raise RuntimeError(f"unexpected host: {socket.gethostname()}")
    if any(name in sys.modules for name in ("torch", "ray", "vllm", "transformers")):
        raise RuntimeError("model/runtime import detected before Gate E")
    sys.path.insert(0, str(bundle / "scripts/formal_v23"))
    sys.path.insert(0, str(bundle / EVIDENCE_REL / "runtime"))
    from task04_lr_low_recovery167_preflight import _verify_preserved_attempts, project_resource_guard
    from task04_lr_low_recovery170_launcher import V5_EXECUTION_ENABLED as LAUNCHER_ENABLED
    from task04_lr_low_recovery169_dispatcher import V5_EXECUTION_ENABLED as DISPATCHER_ENABLED
    from task04_lr_low_recovery169_wrapper import V5_EXECUTION_ENABLED as WRAPPER_ENABLED

    if LAUNCHER_ENABLED or DISPATCHER_ENABLED or WRAPPER_ENABLED:
        raise RuntimeError("V5 execution switch is enabled")
    preserved = _verify_preserved_attempts(bundle)
    exact_preserved = {
        "v2_record_sha256": EXPECTED_V2_RECORD,
        "v2_authorization_evidence_sha256": EXPECTED_V2_AUTH,
        "v3_authorization_evidence_sha256": EXPECTED_V3_AUTH,
        "v3_hard_stop_record_sha256": EXPECTED_V3_STOP,
    }
    for key, value in exact_preserved.items():
        if preserved.get(key) != value:
            raise RuntimeError(f"immutable V2/V3 evidence differs: {key}")

    v4_auth = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V4.json"
    v4_hard_stop = bundle / EVIDENCE_REL / "status/task04_lr_low_recovery167_v4_launcher_transport_hard_stop.json"
    v4 = {
        "v4_authorization_sha256": verify_hash(v4_auth, V4_AUTH_SHA256, "retired V4 authorization"),
        "v4_hard_stop_sha256": verify_hash(v4_hard_stop, V4_HARD_STOP_SHA256, "retired V4 hard-stop"),
    }
    official_paths = [V5_AUTH, V5_DISPATCH, V5_RESOURCE, V5_RUN, V5_ENDPOINT, V5_COMPAT]
    existing = [str(path) for path in official_paths if path.exists() or path.is_symlink()]
    if existing:
        raise RuntimeError(f"official V5 authorization/dispatch/output/resource paths unexpectedly exist: {existing}")
    if TRANSPORT_ROOT.is_symlink():
        raise RuntimeError("Protocol171 transport root is symlinked")

    processes = active_task_processes()
    if processes:
        raise RuntimeError(f"active TASK03/TASK04 process detected: {processes}")
    gpu = gpu_state()
    if len(gpu["gpus"]) != 8 or any(
        item["name"] != "NVIDIA GeForce RTX 4090" or item["memory_used_mib"] != 0
        for item in gpu["gpus"]
    ):
        raise RuntimeError(f"eight idle RTX4090 requirement failed: {gpu['gpus']}")
    if gpu["compute_processes"]:
        raise RuntimeError(f"NVIDIA compute process list is nonempty: {gpu['compute_processes']}")
    disk = project_resource_guard(shutil.disk_usage("/mnt/data").free)
    if disk["projected_free_bytes"] < disk["disk_guard_bytes"]:
        raise RuntimeError("fresh projected free space is below the frozen 1.1 TB guard")

    sessions_result = subprocess.run(["tmux", "list-sessions", "-F", "#S"], capture_output=True, text=True)
    sessions = sorted(line.strip() for line in sessions_result.stdout.splitlines() if line.strip())
    task_sessions = [
        name for name in sessions
        if ("task03" in name.lower() or "task04" in name.lower())
        and name != "docker_registry_proxy_20260901"
    ]
    if task_sessions:
        raise RuntimeError(f"TASK03/TASK04 tmux session exists: {task_sessions}")

    loaded = sorted(name for name in ("torch", "ray", "vllm", "transformers") if name in sys.modules)
    if loaded:
        raise RuntimeError(f"model/runtime import detected during Gate E: {loaded}")
    return {
        "status": "TASK04_RECOVERY171_GATE_E_FRESH_HOST_AUDIT_PASS",
        "protocol": 171,
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "gpus": gpu["gpus"],
        "nvidia_compute_processes": gpu["compute_processes"],
        "matching_task_processes": processes,
        "tmux_sessions_observed_not_modified": sessions,
        "unrelated_proxy_session_left_untouched": "docker_registry_proxy_20260901" in sessions,
        "cleanup_performed": False,
        "official_v5_auth_dispatch_output_resource_paths_absent": [str(path) for path in official_paths],
        "v2_v3_immutable_verification": preserved,
        **v4,
        **disk,
        "projected_free_at_or_above_guard": True,
        "v5_switches_false": True,
        "model_runtime_imports": loaded,
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-root", type=Path, required=True)
    parser.add_argument("--attestation", type=Path, required=True)
    args = parser.parse_args()
    payload = audit(args.bundle_root.resolve(strict=True))
    encoded = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode("utf-8")
    atomic_write(args.attestation, encoded)
    print(json.dumps({**payload, "attestation_sha256": hashlib.sha256(encoded).hexdigest()}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
