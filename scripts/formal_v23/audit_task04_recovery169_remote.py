"""Read-only Protocol169 Gate C host audit; standard-library only."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
BUNDLE_ROOT = Path("/mnt/data/ywj/formal_v23_task04_execution_bundle_recovery167_c0cca57")
EVIDENCE_REL = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
V4_AUTH_SHA256 = "d8f4dff854cc2aa8b4c1f975c3e4244019fe7423f14f3538cb0bf5848a8b640f"
V4_STOP_SHA256 = "540f11b234658bdd0459eace45e33ba6860c8bd71f0c088ad1acb6786ca30b26"
TRANSPORT_ROOT = Path("/mnt/data/ywj/formal_v23_task04_transport169")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run(argv: list[str]) -> str:
    result = subprocess.run(argv, check=True, capture_output=True, text=True)
    return result.stdout.strip()


def active_task_processes() -> list[dict[str, object]]:
    ancestors = {os.getpid()}
    current = os.getpid()
    while current > 1:
        try:
            current = int(Path(f"/proc/{current}/stat").read_text().split()[3])
        except (OSError, ValueError, IndexError):
            break
        ancestors.add(current)
    needles = (
        "turn_credit_pilot_train.py",
        "/runs/lr_low_recovery167",
        "/runs/lr_low_recovery169_v5",
        "task04_lr_low_recovery169_wrapper.py",
    )
    matches = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) in ancestors:
            continue
        try:
            cmd = entry.joinpath("cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        if any(needle in cmd for needle in needles):
            matches.append({"pid": int(entry.name), "cmdline": cmd[:500]})
    return matches


def main() -> int:
    if socket.gethostname() != "lh4090-node031":
        raise SystemExit(f"unexpected host: {socket.gethostname()}")
    if any(name in sys.modules for name in ("torch", "ray", "vllm")):
        raise SystemExit("Gate C must remain model/runtime-import free")

    v4_auth = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V4.json"
    v4_stop = TRANSPORT_ROOT / EVIDENCE_REL / "status/task04_lr_low_recovery167_v4_launcher_transport_hard_stop.json"
    v4_auth_evidence = TRANSPORT_ROOT / EVIDENCE_REL / "manifests/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V4.json"
    if (
        sha256_file(v4_auth) != V4_AUTH_SHA256
        or sha256_file(v4_auth_evidence) != V4_AUTH_SHA256
        or sha256_file(v4_stop) != V4_STOP_SHA256
    ):
        raise SystemExit("V4 retired authorization or hard-stop evidence changed")

    sys.path.insert(0, str(BUNDLE_ROOT / EVIDENCE_REL / "runtime"))
    import task04_lr_low_recovery167_preflight as preflight

    preserved = preflight._verify_preserved_attempts(BUNDLE_ROOT)
    gpu_stdout = run([
        "nvidia-smi", "--query-gpu=index,name,memory.used", "--format=csv,noheader,nounits",
    ])
    gpus = []
    for line in gpu_stdout.splitlines():
        index, name, memory = [piece.strip() for piece in line.split(",")]
        gpus.append({"index": int(index), "name": name, "memory_used_mib": int(memory)})
    compute = run([
        "nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader",
    ])
    processes = active_task_processes()
    disk = preflight.project_resource_guard(shutil.disk_usage("/mnt/data").free)

    future_paths = [
        TASK04_ROOT / "status/v5_dispatch",
        TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json",
        TASK04_ROOT / "runs/lr_low_recovery169_v5",
        TASK04_ROOT / "runs/lr_low_recovery169_v5_endpoint",
        TASK04_ROOT / "compat/lr_low_recovery169_v5_update10",
        TASK04_ROOT / "status/lr_low_recovery169_v5_train_start_resource_preflight.json",
    ]
    collisions = [str(path) for path in future_paths if path.exists() or path.is_symlink()]
    canary_root = TASK04_ROOT / "status/protocol169_canary"
    if canary_root.exists() or canary_root.is_symlink():
        raise SystemExit(f"Protocol169 canary status root unexpectedly already exists: {canary_root}")
    if collisions:
        raise SystemExit(f"future V5 output/auth paths must remain absent: {collisions}")
    if len(gpus) != 8 or any(gpu["name"] != "NVIDIA GeForce RTX 4090" or gpu["memory_used_mib"] != 0 for gpu in gpus):
        raise SystemExit(f"8x idle RTX4090 audit failed: {gpus}")
    if compute or processes:
        raise SystemExit(f"compute or TASK04 process is active: compute={compute!r} processes={processes!r}")
    tmux = subprocess.run(["tmux", "list-sessions", "-F", "#{session_name}"], capture_output=True, text=True)

    result = {
        "status": "TASK04_RECOVERY169_GATE_C_LIVE_MODEL_FREE_AUDIT_PASS",
        "protocol": 169,
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "retired_v4_authorization_sha256": sha256_file(v4_auth),
        "retired_v4_authorization_evidence_sha256": sha256_file(v4_auth_evidence),
        "v4_hard_stop_sha256": sha256_file(v4_stop),
        "v2_v3_immutable_verification": preserved,
        "gpus": gpus,
        "nvidia_compute_processes": compute,
        "matching_task04_processes": processes,
        "tmux_sessions_observed_not_modified": tmux.stdout.strip().splitlines() if tmux.returncode == 0 else [],
        "future_v5_paths_absent": [str(path) for path in future_paths],
        "future_v5_path_collision_count": 0,
        "canary_status_root_absent_before_gates_d_e": True,
        **disk,
        "projected_free_at_or_above_guard": disk["projected_free_bytes"] >= disk["disk_guard_bytes"],
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
        "cleanup_performed": False,
        "unrelated_processes_stopped": False,
    }
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
