"""Shared model-free preflight for Protocol 167 Gate C, Gate D, and launcher.

This module is deliberately stdlib-only at import time. Its checks never
instantiate a model, import torch/Ray/vLLM, create a run root, or consume an
authorization. The launcher and Gate D call the same ``run_preflight`` path.
"""

from __future__ import annotations

import hashlib
import inspect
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
TASK03_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04")
N20_ROOT = Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927")
MODEL_ROOT = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
EVIDENCE_RELATIVE = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
EXPECTED_BASE_CONFIG_SHA256 = "5225bcaabd8f142548d76e0f973d35263186b8d0008e7537af7f2bea276d343d"
EXPECTED_V2_RECORD_SHA256 = "48c336e280edef68a110ec41a315c4d51eaecde0aede3e2930db3c8f75948590"
EXPECTED_V2_AUTH_SHA256 = "eaefaee7cbc3394ba402be33e5c1407656ce1000208e8b39c2ada1418a715994"
EXPECTED_V3_AUTH_SHA256 = "eb16eb2f0fce0e6a4af9d064b0998b7348d89dd82b7b2ff089b5423f7ad64096"
EXPECTED_V3_HARD_STOP_SHA256 = "ecf39f12dd59a5c1445f806eab3c626d8634f64a604599dd8122925666d4d97b"
V2_RECORD_NAME = "task04_lr_low_v2_one_shot_hard_stop_20260930.json"
V2_AUTH_NAME = "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2.json"
V3_AUTH_NAME = "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V3.json"
V3_HARD_STOP_NAME = "task04_lr_low_recovery166_v3_prelaunch_hard_stop.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_exclusive_json(path: Path, value: dict[str, Any]) -> None:
    if path.exists() or path.is_symlink():
        raise RuntimeError(f"preflight attestation already exists: {path}")
    if not path.parent.is_dir():
        raise RuntimeError(f"attestation parent must already exist: {path.parent}")
    payload = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    dirfd = os.open(path.parent, os.O_RDONLY)
    os.fsync(dirfd)
    os.close(dirfd)


def _active_task_processes() -> list[dict[str, Any]]:
    ancestors: set[int] = set()
    pid = os.getpid()
    while pid > 1:
        ancestors.add(pid)
        try:
            pid = int(Path(f"/proc/{pid}/stat").read_text().split()[3])
        except (FileNotFoundError, ProcessLookupError, ValueError, IndexError):
            break
    matches: list[dict[str, Any]] = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) in ancestors:
            continue
        try:
            command = entry.joinpath("cmdline").read_bytes().replace(bytes([0]), b" ").decode(errors="replace")
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        if "turn_credit_pilot_train.py" in command or f"{TASK04_ROOT}/runs/" in command:
            matches.append({"pid": int(entry.name), "cmdline": command[:500]})
    return matches


def _verify_inventory(bundle_root: Path, inventory_path: Path, expected_source_commit: str) -> tuple[dict[str, Any], list[str]]:
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    if inventory.get("status") != "TASK04_RECOVERY167_EXECUTION_BUNDLE_HASH_VERIFIED" or inventory.get("protocol") != 167:
        raise RuntimeError("Protocol 167 bundle inventory status/protocol mismatch")
    if inventory.get("source_git_commit") != expected_source_commit:
        raise RuntimeError("bundle inventory source commit mismatch")
    verified = []
    for item in inventory.get("files", []):
        rel = Path(item["path"])
        if rel.is_absolute() or ".." in rel.parts:
            raise RuntimeError(f"unsafe inventory path: {rel}")
        path = bundle_root / rel
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"bundle source absent or symlinked: {rel}")
        if path.stat().st_size != item["size_bytes"] or sha256_file(path) != item["sha256"]:
            raise RuntimeError(f"bundle source hash mismatch: {rel}")
        verified.append(rel.as_posix())
    if len(verified) != inventory.get("verified_file_count") or not verified:
        raise RuntimeError("bundle inventory count mismatch")
    return inventory, verified


def _verify_frozen_inputs(bundle_root: Path) -> dict[str, Any]:
    scripts = bundle_root / "scripts/formal_v23"
    evidence = bundle_root / EVIDENCE_RELATIVE
    sys.path.insert(0, str(scripts))
    sys.path.insert(0, str(evidence / "runtime"))
    import build_task04_grpo_lr_premodel as source_builder

    source_hashes: dict[str, str] = {}
    for key, (relative, expected) in source_builder.FROZEN_SOURCES.items():
        if relative is not None:
            path = TASK03_ROOT / relative
        elif key == "evaluation_manifest":
            path = TASK03_ROOT / "manifests/task03_eval_manifest.json"
        elif key == "n20_training_parquet":
            path = N20_ROOT / "data/train20_seed17.parquet"
        elif key == "base_model_config":
            path = MODEL_ROOT / "config.json"
        else:
            raise RuntimeError(f"unmapped source binding: {key}")
        actual = sha256_file(path)
        if actual != expected:
            raise RuntimeError(f"frozen source hash mismatch for {key}: {actual}")
        source_hashes[key] = actual

    task03_manifest = json.loads((TASK03_ROOT / "manifests/task03_premodel_manifest.json").read_text(encoding="utf-8"))
    model_files = source_builder.verify_model_file_identity(
        MODEL_ROOT, task03_manifest["source_inputs"]["model"]
    )
    manifest_path = TASK04_ROOT / "manifests/task04_premodel_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("status") != "TASK04_MODEL_FREE_INPUTS_BUILT_NO_MODEL_AUTHORIZATION":
        raise RuntimeError("TASK04 frozen premodel manifest status changed")
    if model_files != manifest.get("frozen_model_file_identity"):
        raise RuntimeError("live Qwen3-8B identity differs from frozen TASK04 manifest")

    derived = []
    for item in manifest["files_excluding_this_manifest"]:
        path = TASK04_ROOT / item["path"]
        if path.is_symlink() or not path.is_file() or path.stat().st_size != item["size_bytes"] or sha256_file(path) != item["sha256"]:
            raise RuntimeError(f"derived TASK04 input hash mismatch: {item['path']}")
        derived.append(item["path"])
    if len(derived) != 6:
        raise RuntimeError(f"expected six derived inputs, found {len(derived)}")

    import pyarrow.parquet as pq
    source_rows = pq.read_table(TASK03_ROOT / "data/task03_train_seed17_schedule20001_20020.parquet").to_pylist()
    derived_rows = pq.read_table(TASK04_ROOT / "data/task04_train_seed17_first10.parquet").to_pylist()
    if len(source_rows) != 80 or len(derived_rows) != 40:
        raise RuntimeError("frozen training Parquet row count mismatch")
    if [source_builder.canonical_sha(row) for row in derived_rows] != [source_builder.canonical_sha(row) for row in source_rows[:40]]:
        raise RuntimeError("TASK04 rows differ from frozen TASK03 first-ten prefix")
    return {
        "source_hashes": source_hashes,
        "model_loader_files": len(model_files),
        "model_loader_bytes": sum(item["bytes"] for item in model_files),
        "model_loader_identity": model_files,
        "derived_artifacts": derived,
        "derived_row_count": len(derived_rows),
        "task04_premodel_manifest_sha256": sha256_file(manifest_path),
    }


def _verify_config(bundle_root: Path) -> dict[str, Any]:
    scripts = bundle_root / "scripts/formal_v23"
    evidence = bundle_root / EVIDENCE_RELATIVE
    sys.path.insert(0, str(scripts))
    sys.path.insert(0, str(evidence / "runtime"))
    import build_task04_lr_low_recovery167_config as config_builder

    base_path = evidence / "configs/lr_low_resolved.json"
    recovery_path = evidence / "configs/lr_low_recovery167_resolved.json"
    diff_path = evidence / "manifests/task04_lr_low_recovery167_config_diff.json"
    base_bytes = base_path.read_bytes()
    if sha256_file(base_path) != EXPECTED_BASE_CONFIG_SHA256:
        raise RuntimeError("frozen base LR-LOW config hash changed")
    recovery_bytes = recovery_path.read_bytes()
    base = json.loads(base_bytes)
    recovery = json.loads(recovery_bytes)
    expected, expected_report = config_builder.build_recovery_config(base)
    if recovery != expected:
        raise RuntimeError("resolved Protocol 167 config differs from deterministic operational-only build")
    observed = tuple(sorted(config_builder.json_pointer_diff(base, recovery)))
    if observed != tuple(sorted(config_builder.ALLOWED_JSON_POINTERS)):
        raise RuntimeError(f"Protocol 167 config diff is not exact allowlist: {observed}")
    diff = json.loads(diff_path.read_text(encoding="utf-8"))
    if diff.get("status") != "TASK04_RECOVERY167_CONFIG_ALLOWLIST_PASS" or diff.get("observed_json_pointer_diff") != list(observed):
        raise RuntimeError("Protocol 167 config diff evidence mismatch")
    if recovery["trainer"]["policy"]["model"]["path"] != str(MODEL_ROOT):
        raise RuntimeError("Qwen3-8B path changed")
    if recovery["trainer"]["policy"]["optimizer_config"]["lr"] != 5e-7 or recovery["trainer"]["seed"] != 17:
        raise RuntimeError("LR/seed changed")
    if recovery["trainer"]["resume_mode"] != "none" or recovery["trainer"]["resume_path"] is not None:
        raise RuntimeError("resume must remain disabled")
    return {
        "base_config_sha256": sha256_file(base_path),
        "recovery_config_sha256": sha256_file(recovery_path),
        "config_diff_sha256": sha256_file(diff_path),
        "config_diff": list(observed),
        "config_allowlist_exact": True,
        "resolved_config": recovery,
    }


def _verify_preserved_attempts(bundle_root: Path) -> dict[str, Any]:
    evidence = bundle_root / EVIDENCE_RELATIVE
    v2_record_path = evidence / "manifests" / V2_RECORD_NAME
    v2_auth_path = evidence / "manifests" / V2_AUTH_NAME
    v3_auth_evidence_path = evidence / "manifests" / V3_AUTH_NAME
    v3_hard_stop_path = evidence / "status" / V3_HARD_STOP_NAME
    for path, expected, label in (
        (v2_record_path, EXPECTED_V2_RECORD_SHA256, "V2 record"),
        (v2_auth_path, EXPECTED_V2_AUTH_SHA256, "V2 authorization evidence"),
        (v3_auth_evidence_path, EXPECTED_V3_AUTH_SHA256, "V3 authorization evidence"),
        (v3_hard_stop_path, EXPECTED_V3_HARD_STOP_SHA256, "V3 hard-stop record"),
    ):
        if sha256_file(path) != expected:
            raise RuntimeError(f"immutable {label} SHA changed")
    v2_record = json.loads(v2_record_path.read_text(encoding="utf-8"))
    if v2_record.get("status") != "TASK04_LR_LOW_ONE_SHOT_HARD_STOP_INCOMPLETE_AFTER_U1" or v2_record.get("hard_stop", {}).get("no_retry_or_resume") is not True:
        raise RuntimeError("V2 one-shot hard-stop disposition changed")
    verified_v2 = []
    for item in v2_record["remote_artifacts"]:
        path = TASK04_ROOT / item["path"]
        if path.is_symlink() or not path.is_file() or path.stat().st_size != item["bytes"] or sha256_file(path) != item["sha256"]:
            raise RuntimeError(f"immutable V2 raw artifact changed: {item['path']}")
        verified_v2.append({"path": item["path"], "sha256": item["sha256"], "bytes": item["bytes"]})
    v3_runtime_path = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V3.json"
    if not v3_runtime_path.is_file() or v3_runtime_path.is_symlink() or sha256_file(v3_runtime_path) != EXPECTED_V3_AUTH_SHA256:
        raise RuntimeError("installed V3 authorization bytes changed or are absent")
    v3_stop = json.loads(v3_hard_stop_path.read_text(encoding="utf-8"))
    if v3_stop.get("status") != "TASK04_LR_LOW_RECOVERY166_V3_LAUNCH_HARD_STOP_PRE_MODEL" or v3_stop.get("invocation_count") != 1:
        raise RuntimeError("V3 consumed one-shot hard-stop evidence changed")
    return {
        "v2_record_sha256": sha256_file(v2_record_path),
        "v2_authorization_evidence_sha256": sha256_file(v2_auth_path),
        "v2_raw_artifacts": verified_v2,
        "v3_authorization_evidence_sha256": sha256_file(v3_auth_evidence_path),
        "v3_authorization_runtime_sha256": sha256_file(v3_runtime_path),
        "v3_hard_stop_record_sha256": sha256_file(v3_hard_stop_path),
        "v2_v3_evidence_preserved": True,
    }


def project_resource_guard(free_bytes: int) -> dict[str, int]:
    """Execute the actual frozen two-argument LOW projection and guard check."""
    runtime = Path(__file__).resolve().parent
    sys.path.insert(0, str(runtime))
    import task04_lr_low_optimizer_contract as low_contract
    import task04_optimizer_contract as base_contract

    signature = inspect.signature(low_contract.projected_free_bytes)
    positional = [
        parameter for parameter in signature.parameters.values()
        if parameter.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    if len(positional) != 2 or low_contract.FUTURE_ARM_PAIRS != 1 or low_contract.MILESTONE_STEPS != (10,):
        raise RuntimeError("LR-LOW wrapper API or frozen reservation contract changed")
    projected = low_contract.projected_free_bytes(int(free_bytes), ())
    base_projected = base_contract.projected_free_bytes(
        int(free_bytes), (), low_contract.FUTURE_ARM_PAIRS
    )
    if projected != base_projected:
        raise RuntimeError("LR-LOW wrapper projection differs from base contract")
    reservation = int(free_bytes) - projected
    expected_reservation = base_contract.projected_remaining_bytes((), low_contract.FUTURE_ARM_PAIRS)
    if reservation != expected_reservation:
        raise RuntimeError("disk reservation differs from frozen contract")
    guard = int(base_contract.DISK_GUARD_BYTES)
    if projected < guard:
        raise RuntimeError(f"projected free space {projected} is below guard {guard}")
    return {
        "disk_free_bytes": int(free_bytes),
        "disk_reservation_bytes": reservation,
        "projected_free_bytes": int(projected),
        "disk_guard_bytes": guard,
        "future_arm_pairs": int(low_contract.FUTURE_ARM_PAIRS),
    }


def run_preflight(*, bundle_root: Path, inventory_path: Path, source_commit: str, attestation_path: Path, purpose: str) -> dict[str, Any]:
    """Run the single shared pre-model path and write one exclusive attestation."""
    forbidden_loaded = sorted(name for name in ("torch", "ray", "vllm") if name in sys.modules)
    if forbidden_loaded:
        raise RuntimeError(f"forbidden model/runtime packages already imported: {forbidden_loaded}")
    if socket.gethostname() != "lh4090-node031":
        raise RuntimeError(f"unexpected host: {socket.gethostname()}")
    bundle_root = bundle_root.resolve(strict=True)
    evidence = bundle_root / EVIDENCE_RELATIVE
    inventory_path = inventory_path.resolve(strict=True)
    inventory, inventory_files = _verify_inventory(bundle_root, inventory_path, source_commit)
    frozen = _verify_frozen_inputs(bundle_root)
    config = _verify_config(bundle_root)
    preserved = _verify_preserved_attempts(bundle_root)

    run = TASK04_ROOT / "runs/lr_low_recovery167"
    endpoint = TASK04_ROOT / "runs/lr_low_recovery167_endpoint"
    compat = TASK04_ROOT / "compat/lr_low_recovery167_update10"
    output_paths = [
        run, endpoint, compat,
        TASK04_ROOT / "status/lr_low_recovery167_train_start_resource_preflight.json",
        run / "status/RUN_STARTED.json",
        TASK04_ROOT / "runs/lr_low_recovery166",
        TASK04_ROOT / "runs/lr_low_recovery166_endpoint",
        TASK04_ROOT / "compat/lr_low_recovery166_update10",
        TASK04_ROOT / "status/lr_low_recovery166_train_start_resource_preflight.json",
    ]
    collisions = [str(path) for path in output_paths if path.exists() or path.is_symlink()]
    if collisions:
        raise RuntimeError(f"recovery output collision; no path will be overwritten: {collisions}")
    if attestation_path.exists() or attestation_path.is_symlink():
        raise RuntimeError(f"attestation path already exists: {attestation_path}")

    active = _active_task_processes()
    if active:
        raise RuntimeError(f"active TASK03/TASK04 trainer process found: {active}")
    gpu_result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,name,memory.used", "--format=csv,noheader,nounits"],
        check=True, capture_output=True, text=True,
    )
    gpus = []
    for line in gpu_result.stdout.strip().splitlines():
        index, name, memory = [piece.strip() for piece in line.split(",")]
        gpus.append({"index": int(index), "name": name, "memory_used_mib": int(memory)})
    if len(gpus) != 8 or any(gpu["name"] != "NVIDIA GeForce RTX 4090" or gpu["memory_used_mib"] != 0 for gpu in gpus):
        raise RuntimeError(f"8x RTX4090 idle gate failed: {gpus}")
    compute = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    if compute:
        raise RuntimeError(f"NVIDIA compute processes are present: {compute}")

    runtime = evidence / "runtime"
    sys.path.insert(0, str(runtime))
    import task04_lr_low_optimizer_contract as low_contract
    import task04_optimizer_contract as base_contract
    free = shutil.disk_usage("/mnt/data").free
    disk = project_resource_guard(free)
    if not attestation_path.parent.is_dir():
        raise RuntimeError(f"attestation parent is absent: {attestation_path.parent}")

    loaded = sorted(name for name in ("torch", "ray", "vllm") if name in sys.modules)
    if loaded:
        raise RuntimeError(f"model/runtime packages imported during shared preflight: {loaded}")
    launcher = evidence / "runner/launch_task04_lr_low_recovery167.sh"
    helper_path = Path(__file__).resolve()
    result = {
        "status": {
            "gate_c": "TASK04_RECOVERY167_GATE_C_LIVE_HOST_AUDIT_PASS",
            "gate_d": "TASK04_RECOVERY167_LAUNCHER_EQUIVALENT_MODEL_FREE_PREFLIGHT_PASS",
            "launcher": "TASK04_RECOVERY167_SHARED_LAUNCHER_RESOURCE_GATE_PASS",
        }.get(purpose, "TASK04_RECOVERY167_INVALID_PREFLIGHT_PURPOSE"),
        "preflight_purpose": purpose,
        "protocol": 167,
        "utc_time": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "source_git_commit": source_commit,
        "bundle_root": str(bundle_root),
        "bundle_inventory_sha256": sha256_file(inventory_path),
        "bundle_file_count": len(inventory_files),
        "bundle_files_verified": inventory_files,
        "preflight_helper_path": str(helper_path),
        "preflight_helper_sha256": sha256_file(helper_path),
        "launcher_path": str(launcher),
        "launcher_sha256": sha256_file(launcher),
        "inventory_and_frozen_bindings_verified": True,
        "frozen_source_hashes": frozen["source_hashes"],
        "model_loader_files": frozen["model_loader_files"],
        "model_loader_bytes": frozen["model_loader_bytes"],
        "derived_artifacts": frozen["derived_artifacts"],
        "derived_row_count": frozen["derived_row_count"],
        "task04_premodel_manifest_sha256": frozen["task04_premodel_manifest_sha256"],
        "recovery_config_sha256": config["recovery_config_sha256"],
        "config_diff_sha256": config["config_diff_sha256"],
        "config_diff": config["config_diff"],
        "config_allowlist_exact": config["config_allowlist_exact"],
        "v2_v3_preservation": preserved,
        "output_roots_absent": [str(path) for path in output_paths],
        "output_root_absent_count": len(output_paths),
        **disk,
        "projection_signature_positional_parameters": [p.name for p in inspect.signature(low_contract.projected_free_bytes).parameters.values()],
        "wrapper_projection_equals_base_contract": True,
        "gpus": gpus,
        "nvidia_smi_compute_processes": compute,
        "active_task_processes": active,
        "model_runtime_imported": loaded,
        "model_instantiated": False,
        "model_calls": 0,
        "generation": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
        "run_root_created": False,
        "run_started_written": False,
        "authorization_read_or_consumed": False,
    }
    _write_exclusive_json(attestation_path, result)
    return result


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-root", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--attestation", type=Path, required=True)
    parser.add_argument("--purpose", choices=("gate_c", "gate_d", "launcher"), required=True)
    args = parser.parse_args()
    result = run_preflight(
        bundle_root=args.bundle_root,
        inventory_path=args.inventory,
        source_commit=args.source_commit,
        attestation_path=args.attestation,
        purpose=args.purpose,
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
