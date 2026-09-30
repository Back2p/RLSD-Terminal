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
PROTOCOL169_BUNDLE_ROOT = Path("/mnt/data/ywj/formal_v23_task04_transport169/reseal_protocol169_gate_e_process_match_20260930")
EVIDENCE_REL = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
V4_AUTH_SHA256 = "d8f4dff854cc2aa8b4c1f975c3e4244019fe7423f14f3538cb0bf5848a8b640f"
V4_STOP_SHA256 = "540f11b234658bdd0459eace45e33ba6860c8bd71f0c088ad1acb6786ca30b26"
TRANSPORT_ROOT = Path("/mnt/data/ywj/formal_v23_task04_transport169")
HISTORICAL_CANARY_ID = "gate_d_normal_dispatch"
HISTORICAL_CANARY_RECORDS = {
    "gate_d_normal_dispatch": "status/task04_lr_low_recovery169_gate_d_normal_canary.json",
    "gate_d_normal_dispatch_claim_boundary_v2": "status/protocol169_gate_c_history_canaries/task04_lr_low_recovery169_gate_d_normal_canary.json",
}
PENDING_CANARY_IDS = (
    "gate_e_accept_then_disconnect",
    "gate_e_preaccept_failure_then_retry",
)
CANARY_MARKERS = (
    "DISPATCH_CLAIM.json",
    "DISPATCH_ACCEPTED.json",
    "LAUNCHER_ENTERED.json",
    "CANARY_COMPLETE.json",
)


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


def canary_identity(canary_id: str) -> str:
    payload = (json.dumps(
        {"protocol": 169, "canary_id": canary_id},
        sort_keys=True, separators=(",", ":"),
    ) + "\n").encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def audit_canary_history(
    canary_root: Path,
    gate_d_records: dict[str, dict[str, object]],
    existing_sessions: set[str],
) -> dict[str, object]:
    """Accept only sealed completed D canaries; reject surprises and pending state."""
    if canary_root.is_symlink():
        raise SystemExit(f"Protocol169 canary status root must not be a symlink: {canary_root}")
    children = list(canary_root.iterdir()) if canary_root.exists() else []
    names = sorted(child.name for child in children)
    expected_names = sorted(HISTORICAL_CANARY_RECORDS)
    if names != expected_names:
        raise SystemExit(f"unexpected Protocol169 canary history entries: {names}")
    if sorted(gate_d_records) != expected_names:
        raise SystemExit("sealed historical Gate D record set is incomplete")

    historical: list[dict[str, object]] = []
    zero_counters = (
        "model_calls", "generation", "optimizer_updates", "critic_calls",
        "teacher_forwards", "evaluation",
    )
    for canary_id in expected_names:
        state_dir = canary_root / canary_id
        if state_dir.is_symlink() or not state_dir.is_dir():
            raise SystemExit(f"historical Gate D canary path is not a regular directory: {state_dir}")
        marker_entries = sorted(path.name for path in state_dir.iterdir())
        if marker_entries != sorted(CANARY_MARKERS):
            raise SystemExit(f"historical Gate D marker set differs from sealed completion: {marker_entries}")
        gate_d = gate_d_records[canary_id]
        identity = canary_identity(canary_id)
        if (
            gate_d.get("status") != "TASK04_RECOVERY169_GATE_D_NORMAL_DETACHED_CANARY_PASS"
            or gate_d.get("canary_id") != canary_id
            or gate_d.get("identity_sha256") != identity
            or gate_d.get("execution_count") != 1
            or gate_d.get("remote_session_created_count") != 1
            or gate_d.get("model_free_canary_only") is not True
        ):
            raise SystemExit("sealed historical Gate D record is not an exact one-execution PASS")
        if any(gate_d.get(name) != 0 for name in zero_counters):
            raise SystemExit("sealed historical Gate D record contains nonzero scientific counters")

        final_status = gate_d.get("final_remote_status")
        expected_markers = final_status.get("markers") if isinstance(final_status, dict) else None
        session_name = final_status.get("session_name") if isinstance(final_status, dict) else None
        if (
            not isinstance(expected_markers, dict)
            or set(expected_markers) != set(CANARY_MARKERS)
            or final_status.get("status") != "COMPLETED"
            or final_status.get("identity_sha256") != identity
            or session_name != f"task04_p169_canary_{identity[:16]}"
        ):
            raise SystemExit("sealed historical Gate D final status/marker contract is incomplete")
        if session_name in existing_sessions:
            raise SystemExit(f"historical Gate D canary session is still active: {session_name}")

        marker_hashes: dict[str, str] = {}
        for filename in CANARY_MARKERS:
            marker_path = state_dir / filename
            if marker_path.is_symlink() or not marker_path.is_file():
                raise SystemExit(f"historical Gate D marker is missing or unsafe: {marker_path}")
            marker = json.loads(marker_path.read_text(encoding="utf-8"))
            if marker != expected_markers[filename]:
                raise SystemExit(f"historical Gate D marker differs from sealed record: {filename}")
            if (
                marker.get("protocol") != 169
                or marker.get("mode") != "model_free_canary"
                or marker.get("host") != "lh4090-node031"
                or marker.get("canary_identity_sha256") != identity
                or marker.get("dispatch_identity_sha256") != identity
                or marker.get("fixed_session_name") != session_name
                or any(marker.get(name) != 0 for name in zero_counters)
            ):
                raise SystemExit(f"historical Gate D marker violates the model-free identity contract: {filename}")
            if filename == "CANARY_COMPLETE.json" and (
                marker.get("execution_count") != 1
                or marker.get("operation") != "stdlib_sleep_only"
            ):
                raise SystemExit("historical Gate D completion marker is not exactly one stdlib-only execution")
            marker_hashes[filename] = sha256_file(marker_path)
        historical.append({
            "canary_id": canary_id,
            "identity_sha256": identity,
            "execution_count": 1,
            "session_absent": True,
            "marker_sha256": marker_hashes,
        })

    pending_absent = []
    for canary_id in PENDING_CANARY_IDS:
        pending_identity = canary_identity(canary_id)
        pending_session = f"task04_p169_canary_{pending_identity[:16]}"
        if (canary_root / canary_id).exists() or (canary_root / canary_id).is_symlink():
            raise SystemExit(f"pending Protocol169 canary already has remote state: {canary_id}")
        if pending_session in existing_sessions:
            raise SystemExit(f"pending Protocol169 canary session already exists: {pending_session}")
        pending_absent.append(canary_id)

    return {
        "historical_completed_canaries": historical,
        "pending_canary_ids_absent": pending_absent,
        "canary_namespace_matches_sealed_history": True,
    }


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
    if collisions:
        raise SystemExit(f"future V5 output/auth paths must remain absent: {collisions}")
    if len(gpus) != 8 or any(gpu["name"] != "NVIDIA GeForce RTX 4090" or gpu["memory_used_mib"] != 0 for gpu in gpus):
        raise SystemExit(f"8x idle RTX4090 audit failed: {gpus}")
    if compute or processes:
        raise SystemExit(f"compute or TASK04 process is active: compute={compute!r} processes={processes!r}")
    tmux = subprocess.run(["tmux", "list-sessions", "-F", "#{session_name}"], capture_output=True, text=True)
    if tmux.returncode not in (0, 1):
        raise SystemExit(f"could not read tmux session inventory: {tmux.stderr.strip()}")
    existing_sessions = set(tmux.stdout.strip().splitlines()) if tmux.returncode == 0 else set()
    gate_d_records = {}
    gate_d_record_hashes = {}
    for canary_id, rel_path in HISTORICAL_CANARY_RECORDS.items():
        gate_d_record_path = PROTOCOL169_BUNDLE_ROOT / EVIDENCE_REL / rel_path
        if gate_d_record_path.is_symlink() or not gate_d_record_path.is_file():
            raise SystemExit(f"sealed historical Gate D record is missing or unsafe: {gate_d_record_path}")
        gate_d_records[canary_id] = json.loads(gate_d_record_path.read_text(encoding="utf-8"))
        gate_d_record_hashes[canary_id] = sha256_file(gate_d_record_path)
    canary_history = audit_canary_history(
        TASK04_ROOT / "status/protocol169_canary",
        gate_d_records,
        existing_sessions,
    )

    result = {
        "status": "TASK04_RECOVERY169_GATE_C_LIVE_MODEL_FREE_AUDIT_PASS",
        "protocol": 169,
        "utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "retired_v4_authorization_sha256": sha256_file(v4_auth),
        "retired_v4_authorization_evidence_sha256": sha256_file(v4_auth_evidence),
        "v4_hard_stop_sha256": sha256_file(v4_stop),
        "historical_gate_d_record_sha256": gate_d_record_hashes,
        "v2_v3_immutable_verification": preserved,
        "gpus": gpus,
        "nvidia_compute_processes": compute,
        "matching_task04_processes": processes,
        "tmux_sessions_observed_not_modified": tmux.stdout.strip().splitlines() if tmux.returncode == 0 else [],
        "future_v5_paths_absent": [str(path) for path in future_paths],
        "future_v5_path_collision_count": 0,
        **canary_history,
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
