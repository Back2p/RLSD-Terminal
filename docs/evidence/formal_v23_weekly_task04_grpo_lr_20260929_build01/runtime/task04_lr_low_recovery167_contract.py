"""Future V4 LOW-only authorization contract; defines no authorization bytes."""

from __future__ import annotations

import hashlib
import json
from typing import Any


AUTH_STATUS = "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V4"
RETIRED_STATUSES = {
    "TASK04_MODEL_CALL_AUTHORIZED",
    "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2",
    "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V3",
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
    "run_root": "/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/runs/lr_low_recovery167",
    "endpoint_root": "/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/runs/lr_low_recovery167_endpoint",
    "compatibility_root": "/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/compat/lr_low_recovery167_update10",
}
REQUIRED_BINDING_KEYS = {
    "preflight_helper_sha256",
    "execution_bundle_inventory_sha256",
    "recovery_resolved_config_sha256",
    "task04_train_parquet_sha256",
    "rollout_seed_map_sha256",
    "endpoint_manifest_sha256",
    "task03_trainer_sha256",
    "gate_c_audit_sha256",
    "gate_d_preflight_sha256",
    "premodel_manifest_sha256",
}
REQUIRED_ONE_SHOT = {
    "no_retry_or_resume": True,
    "no_high": True,
    "fresh_initialization": True,
    "exactly_one_run": True,
}


def validate_v4_authorization(
    auth: dict[str, Any], *, expected_sha256: str,
    actual_bindings: dict[str, str], actual_output_roots: dict[str, str],
) -> None:
    status = auth.get("status")
    if status in RETIRED_STATUSES or status != AUTH_STATUS:
        raise ValueError(f"authorization must be a future V4 LOW-only record, got {status!r}")
    if auth.get("execution_order") != EXPECTED_EXECUTION_ORDER or auth.get("arms") != EXPECTED_ARMS:
        raise ValueError("V4 must authorize exactly LR-LOW at 5e-7")
    if auth.get("scope") != EXPECTED_SCOPE:
        raise ValueError("V4 scope differs from the frozen fresh LOW scope")
    one_shot = auth.get("one_shot")
    if not isinstance(one_shot, dict) or any(one_shot.get(key) is not value for key, value in REQUIRED_ONE_SHOT.items()):
        raise ValueError("V4 one-shot restrictions are incomplete")
    bindings = auth.get("binding_hashes")
    if not isinstance(bindings, dict) or set(bindings) != REQUIRED_BINDING_KEYS or bindings != actual_bindings:
        raise ValueError("V4 binding set/values differ from the exact current package")
    if auth.get("output_roots") != EXPECTED_OUTPUT_ROOTS or actual_output_roots != EXPECTED_OUTPUT_ROOTS:
        raise ValueError("V4 output roots differ from the unique recovery167 namespace")
    canonical = (json.dumps(auth, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if hashlib.sha256(canonical).hexdigest() != expected_sha256:
        raise ValueError("V4 authorization bytes differ from the externally verified SHA256")
