"""Prepared V5 authorization contract for Protocol 169.

This module contains validation rules only.  Protocol 169 creates no V5
authorization and does not enable a scientific launch.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


AUTH_STATUS = "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5"
RETIRED_STATUSES = {
    "TASK04_MODEL_CALL_AUTHORIZED",
    "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2",
    "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V3",
    "TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V4",
}
EXPECTED_EXECUTION_ORDER = ["LR-LOW"]
EXPECTED_ARMS = [{"name": "LR-LOW", "learning_rate": 5e-7}]
EXPECTED_SCOPE = {
    "model_path": "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B",
    "seed": 17,
    "optimizer_updates": 10,
    "training_rollouts": 160,
    "endpoint_trajectories": 40,
    "horizon": "H8",
    "rollouts_per_prompt": 4,
    "checkpoint_policy": "final_only_u10",
    "resume": "none",
}
EXPECTED_OUTPUT_ROOTS = {
    "run_root": "/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/runs/lr_low_recovery169_v5",
    "endpoint_root": "/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/runs/lr_low_recovery169_v5_endpoint",
    "compatibility_root": "/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/compat/lr_low_recovery169_v5_update10",
}
REQUIRED_BINDING_KEYS = {
    "recovery_resolved_config_sha256",
    "execution_bundle_inventory_sha256",
    "task04_train_parquet_sha256",
    "rollout_seed_map_sha256",
    "endpoint_manifest_sha256",
    "premodel_manifest_sha256",
    "task03_trainer_sha256",
    "protocol169_sha256",
    "protocol170_sha256",
    "protocol171_sha256",
    "runtime_environment_contract_sha256",
    "dispatcher_sha256",
    "wrapper_sha256",
    "scientific_launcher_sha256",
    "scientific_launcher_python_sha256",
    "gate_c_audit_sha256",
    "gate_d_canary_sha256",
    "gate_e_canary_sha256",
    "gate_a_attestation_sha256",
    "gate_b_attestation_sha256",
    "gate_c_real_path_preflight_sha256",
    "gate_d_runtime_import_sha256",
    "gate_e_live_audit_sha256",
}
REQUIRED_ONE_SHOT = {
    "one_scientific_dispatch": True,
    "transport_dispatch_is_idempotent": True,
    "transport_failure_before_remote_acceptance_does_not_consume_run": True,
    "no_retry_after_remote_acceptance": True,
    "no_resume": True,
    "no_high": True,
    "fresh_initialization": True,
}


def canonical_sha256(value: dict[str, Any]) -> str:
    encoded = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def validate_v5_authorization(
    auth: dict[str, Any],
    *,
    expected_sha256: str,
    actual_bindings: dict[str, str],
    actual_output_roots: dict[str, str],
) -> None:
    """Validate a future V5 record; no V5 record is created by this module."""
    status = auth.get("status")
    if status in RETIRED_STATUSES or status != AUTH_STATUS:
        raise ValueError(f"authorization must be a future V5 LOW-only record, got {status!r}")
    if auth.get("model_free_fixture") is True or "fixture_namespace" in auth or "fixture_case_id" in auth:
        raise ValueError("model-free V5 fixture cannot authorize scientific execution")
    if auth.get("execution_order") != EXPECTED_EXECUTION_ORDER or auth.get("arms") != EXPECTED_ARMS:
        raise ValueError("V5 must authorize exactly LR-LOW at 5e-7")
    if auth.get("scope") != EXPECTED_SCOPE:
        raise ValueError("V5 scope differs from the frozen fresh LOW scope")
    one_shot = auth.get("one_shot")
    if not isinstance(one_shot, dict) or one_shot != REQUIRED_ONE_SHOT:
        raise ValueError("V5 transport/one-shot restrictions are incomplete or broadened")
    bindings = auth.get("binding_hashes")
    if not isinstance(bindings, dict) or set(bindings) != REQUIRED_BINDING_KEYS or bindings != actual_bindings:
        raise ValueError("V5 binding set/values differ from the exact verified package")
    if auth.get("output_roots") != EXPECTED_OUTPUT_ROOTS or actual_output_roots != EXPECTED_OUTPUT_ROOTS:
        raise ValueError("V5 output roots differ from the unique recovery169 namespace")
    if canonical_sha256(auth) != expected_sha256:
        raise ValueError("V5 authorization canonical SHA256 mismatch")
