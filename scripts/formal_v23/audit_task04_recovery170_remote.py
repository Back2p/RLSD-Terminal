#!/usr/bin/env python3
"""Read-only fresh Gate C audit for the Protocol170 V5 bridge."""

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
TRANSPORT_ROOT = Path("/mnt/data/ywj/formal_v23_task04_transport170")
FIXTURE_ROOT = TRANSPORT_ROOT / "protocol170_v5_bridge_fixture"
V4_AUTH_SHA256 = "d8f4dff854cc2aa8b4c1f975c3e4244019fe7423f14f3538cb0bf5848a8b640f"
V4_HARD_STOP_SHA256 = "540f11b234658bdd0459eace45e33ba6860c8bd71f0c088ad1acb6786ca30b26"
EXPECTED_V2_RECORD = "48c336e280edef68a110ec41a315c4d51eaecde0aede3e2930db3c8f75948590"
EXPECTED_V2_AUTH = "eaefaee7cbc3394ba402be33e5c1407656ce1000208e8b39c2ada1418a715994"
EXPECTED_V3_AUTH = "eb16eb2f0fce0e6a4af9d064b0998b7348d89dd82b7b2ff089b5423f7ad64096"
EXPECTED_V3_STOP = "ecf39f12dd59a5c1445f806eab3c626d8634f64a604599dd8122925666d4d97b"
EVIDENCE_REL = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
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


def active_task_processes() -> list[dict[str, Any]]:
    ancestors: set[int] = set()
    pid = os.getpid()
    while pid > 1:
        ancestors.add(pid)
        try:
            pid = int(Path(f"/proc/{pid}/stat").read_text().split()[3])
        except (OSError, ValueError, IndexError):
            break
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) in ancestors:
            continue
        try:
            cmd = entry.joinpath("cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        lowered = cmd.lower()
        if any(marker in lowered for marker in TASK_PROCESS_MARKERS) or f"{TASK04_ROOT}/runs/" in cmd:
            found.append({"pid": int(entry.name), "cmdline": cmd[:500]})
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
        ["nvidia-smi", "--query-compute-apps=pid,process_name", "--format=csv,noheader"],
        capture_output=True, text=True,
    )
    return {"gpus": gpus, "compute_processes": compute.stdout.strip()}


def verify_hash(path: Path, expected: str, label: str) -> str:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"immutable {label} is absent or a symlink: {path}")
    actual = sha256_file(path)
    if actual != expected:
        raise RuntimeError(f"immutable {label} hash changed: {actual}")
    return actual


def audit(bundle: Path) -> dict[str, Any]:
    if socket.gethostname() != "lh4090-node031":
        raise RuntimeError(f"unexpected host: {socket.gethostname()}")
    scripts = bundle / "scripts/formal_v23"
    evidence_runtime = bundle / EVIDENCE_REL / "runtime"
    sys.path.insert(0, str(scripts))
    sys.path.insert(0, str(evidence_runtime))

    # Reuse Protocol167's exact immutable V2/V3 verification and single shared
    # resource projection/guard implementation; do not fork either contract.
    from task04_lr_low_recovery167_preflight import (
        _verify_preserved_attempts,
        project_resource_guard,
    )
    preserved = _verify_preserved_attempts(bundle)
    if preserved["v2_record_sha256"] != EXPECTED_V2_RECORD:
        raise RuntimeError("V2 hard-stop record hash differs from the frozen Protocol169 reference")
    if preserved["v2_authorization_evidence_sha256"] != EXPECTED_V2_AUTH:
        raise RuntimeError("V2 authorization evidence hash differs from the frozen reference")
    if preserved["v3_authorization_evidence_sha256"] != EXPECTED_V3_AUTH:
        raise RuntimeError("V3 authorization evidence hash differs from the frozen reference")
    if preserved["v3_hard_stop_record_sha256"] != EXPECTED_V3_STOP:
        raise RuntimeError("V3 hard-stop evidence hash differs from the frozen reference")

    v4_auth = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V4.json"
    v4_hard_stop = bundle / EVIDENCE_REL / "status/task04_lr_low_recovery167_v4_launcher_transport_hard_stop.json"
    v4_hashes = {
        "v4_authorization_sha256": verify_hash(v4_auth, V4_AUTH_SHA256, "V4 authorization"),
        "v4_hard_stop_sha256": verify_hash(v4_hard_stop, V4_HARD_STOP_SHA256, "V4 hard-stop record"),
    }

    paths = [
        TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json",
        TASK04_ROOT / "status/v5_dispatch",
        TASK04_ROOT / "status/lr_low_recovery170_v5_train_start_resource_preflight.json",
        TASK04_ROOT / "runs/lr_low_recovery169_v5",
        TASK04_ROOT / "runs/lr_low_recovery169_v5_endpoint",
        TASK04_ROOT / "compat/lr_low_recovery169_v5_update10",
    ]
    existing = [str(path) for path in paths if path.exists() or path.is_symlink()]
    if existing:
        raise RuntimeError(f"official V5 auth/output/dispatch paths unexpectedly exist: {existing}")
    if FIXTURE_ROOT.exists() or FIXTURE_ROOT.is_symlink():
        raise RuntimeError(f"Protocol170 fixture root must be absent before Gates D/E: {FIXTURE_ROOT}")

    active = active_task_processes()
    if active:
        raise RuntimeError(f"TASK03/TASK04 training process detected: {active}")
    gpu = gpu_state()
    if len(gpu["gpus"]) != 8 or any(
        gpu_item["name"] != "NVIDIA GeForce RTX 4090" or gpu_item["memory_used_mib"] != 0
        for gpu_item in gpu["gpus"]
    ):
        raise RuntimeError(f"eight idle RTX4090 Gate C requirement failed: {gpu['gpus']}")
    if gpu["compute_processes"]:
        raise RuntimeError(f"NVIDIA compute process list is nonempty: {gpu['compute_processes']}")

    disk = project_resource_guard(shutil.disk_usage("/mnt/data").free)
    sessions = subprocess.run(["tmux", "list-sessions", "-F", "#S"], capture_output=True, text=True)
    observed_sessions = sorted(line.strip() for line in sessions.stdout.splitlines() if line.strip())
    task_sessions = [
        name for name in observed_sessions
        if ("task03" in name.lower() or "task04" in name.lower())
        and name != "docker_registry_proxy_20260901"
    ]
    if task_sessions:
        raise RuntimeError(f"TASK03/TASK04 tmux session exists: {task_sessions}")

    return {
        "status": "TASK04_RECOVERY170_GATE_C_LIVE_MODEL_FREE_AUDIT_PASS",
        "protocol": 170,
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "gpus": gpu["gpus"],
        "nvidia_compute_processes": gpu["compute_processes"],
        "matching_task04_processes": active,
        "tmux_sessions_observed_not_modified": observed_sessions,
        "unrelated_processes_stopped": False,
        "cleanup_performed": False,
        "official_v5_auth_and_output_paths_absent": [str(path) for path in paths],
        "fixture_root_absent_before_canaries": True,
        "v2_v3_immutable_verification": preserved,
        **v4_hashes,
        **disk,
        "projected_free_at_or_above_guard": disk["projected_free_bytes"] >= disk["disk_guard_bytes"],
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
    args = parser.parse_args()
    print(json.dumps(audit(args.bundle_root.resolve(strict=True)), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
