"""Model-free Protocol 166 authorization and recovery identity checks."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


AUTH_STATUS = "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V3"
RETIRED_STATUSES = {
    "TASK04_MODEL_CALL_AUTHORIZED",
    "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2",
}
EXPECTED_EXECUTION_ORDER = ["LR-LOW"]
EXPECTED_ARMS = [{"name": "LR-LOW", "learning_rate": 5e-7}]
EXPECTED_SCOPE = {
    "model_path": "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B",
    "seed": 17,
    "optimizer_updates": 10,
    "training_rollouts": 160,
    "endpoint_trajectories": 40,
}
EXPECTED_OUTPUT_ROOTS = {
    "run_root": "/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/runs/lr_low_recovery166",
    "endpoint_root": "/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/runs/lr_low_recovery166_endpoint",
    "compatibility_root": "/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/compat/lr_low_recovery166_update10",
}
REQUIRED_BINDING_KEYS = {
    "protocol166_bootstrap_sha256",
    "unique_lr_low_contract_sha256",
    "execution_bundle_inventory_sha256",
    "recovery_resolved_config_sha256",
    "task04_train_parquet_sha256",
    "rollout_seed_map_sha256",
    "endpoint_manifest_sha256",
    "task03_trainer_sha256",
    "live_audit_sha256",
    "disk_reservation_evidence_sha256",
    "premodel_manifest_sha256",
}
REQUIRED_ONE_SHOT = {
    "no_retry_or_resume": True,
    "no_high": True,
    "fresh_initialization": True,
    "exactly_one_run": True,
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_v3_authorization(
    auth: dict[str, Any],
    *,
    expected_sha256: str,
    actual_bindings: dict[str, str],
    actual_output_roots: dict[str, str],
) -> None:
    status = auth.get("status")
    if status in RETIRED_STATUSES or status != AUTH_STATUS:
        raise ValueError(f"authorization status is not V3 LOW-only: {status!r}")
    if auth.get("execution_order") != EXPECTED_EXECUTION_ORDER:
        raise ValueError("V3 execution_order must contain LR-LOW only")
    if auth.get("arms") != EXPECTED_ARMS:
        raise ValueError("V3 arms must contain exactly LR-LOW at 5e-7")
    if auth.get("scope") != EXPECTED_SCOPE:
        raise ValueError("V3 scope differs from the frozen fresh-replacement scope")
    one_shot = auth.get("one_shot")
    if not isinstance(one_shot, dict) or any(
        one_shot.get(key) is not value for key, value in REQUIRED_ONE_SHOT.items()
    ):
        raise ValueError("V3 one-shot restrictions are incomplete")
    bindings = auth.get("binding_hashes")
    if not isinstance(bindings, dict) or set(bindings) != REQUIRED_BINDING_KEYS:
        raise ValueError("V3 binding_hashes key set is not exact")
    if bindings != actual_bindings:
        raise ValueError("V3 binding hashes do not match current sealed files")
    if auth.get("output_roots") != EXPECTED_OUTPUT_ROOTS:
        raise ValueError("V3 output roots do not match the fresh recovery namespace")
    if actual_output_roots != EXPECTED_OUTPUT_ROOTS:
        raise ValueError("launcher output roots do not match Protocol 166")
    canonical = (json.dumps(auth, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if hashlib.sha256(canonical).hexdigest() != expected_sha256:
        raise ValueError("authorization bytes differ from the externally verified V3 SHA256")
