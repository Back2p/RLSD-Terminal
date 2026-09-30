"""Protocol170 V5 bridge helpers; stdlib-only and permanently disabled here."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import task04_lr_low_recovery169_contract as v5_contract


PROTOCOL = 170
V5_EXECUTION_ENABLED = True
TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
TASK03_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04")
V5_DISPATCH_ROOT = TASK04_ROOT / "status/v5_dispatch"
TRANSPORT170_ROOT = Path("/mnt/data/ywj/formal_v23_task04_transport170")
FIXTURE_ROOT = TRANSPORT170_ROOT / "protocol170_v5_bridge_fixture"
FIXTURE_AUTH_REL = Path("tests/fixtures/task04_recovery170_v5_bridge_auth")
FIXTURE_CASES = ("gate_d", "gate_e_disconnect", "gate_e_postaccept_failure")
HEX64 = re.compile(r"^[0-9a-f]{64}$")

OPERATIONAL_POINTERS = (
    "/trainer/ckpt_path",
    "/trainer/export_path",
    "/trainer/project_name",
    "/trainer/run_name",
    "/trainer/turn_credit/accounting_path",
    "/trainer/turn_credit/optimizer_event_path",
    "/trainer/turn_credit/provenance_path",
)

V5_RUN_ROOT = str(TASK04_ROOT / "runs/lr_low_recovery169_v5")
V5_ENDPOINT_ROOT = str(TASK04_ROOT / "runs/lr_low_recovery169_v5_endpoint")
V5_COMPAT_ROOT = str(TASK04_ROOT / "compat/lr_low_recovery169_v5_update10")
EXPECTED_OUTPUT_ROOTS = {
    "run_root": V5_RUN_ROOT,
    "endpoint_root": V5_ENDPOINT_ROOT,
    "compatibility_root": V5_COMPAT_ROOT,
}


def canonical_sha256(value: dict[str, Any]) -> str:
    encoded = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def fixture_auth_payload(case_id: str) -> dict[str, Any]:
    if case_id not in FIXTURE_CASES:
        raise ValueError(f"unknown Protocol170 fixture case: {case_id!r}")
    return {
        "status": v5_contract.AUTH_STATUS,
        "protocol": PROTOCOL,
        "model_free_fixture": True,
        "fixture_namespace": "protocol170_v5_bridge_fixture",
        "fixture_case_id": case_id,
        "science_execution_authorized": False,
        "operation": "stdlib_fake_executor_only",
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation": 0,
    }


def validate_fixture_auth(
    auth: dict[str, Any],
    *,
    case_id: str,
    expected_sha256: str,
    actual_fixture_sha256: str,
    fixture_auth_path: Path,
    bundle_root: Path,
    state_dir: Path,
    fixture_root: Path = FIXTURE_ROOT,
) -> str:
    expected = fixture_auth_payload(case_id)
    if auth != expected:
        raise ValueError("synthetic V5 fixture auth differs from the sealed fixture schema")
    canonical = canonical_sha256(auth)
    if not HEX64.fullmatch(expected_sha256) or canonical != expected_sha256:
        raise ValueError("synthetic fixture canonical SHA256 mismatch")
    if not HEX64.fullmatch(actual_fixture_sha256):
        raise ValueError("synthetic fixture file SHA256 is malformed")
    bundle = bundle_root.resolve(strict=True)
    fixture_path = fixture_auth_path.resolve(strict=True)
    fixture_prefix = (bundle / FIXTURE_AUTH_REL).resolve(strict=True)
    if fixture_path.parent != fixture_prefix or fixture_path.name != f"{case_id}.json":
        raise ValueError("synthetic fixture auth is outside the isolated tests/fixtures namespace")
    if fixture_path == TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5.json":
        raise ValueError("fixture may not occupy the official V5 authorization path")
    if hashlib.sha256(fixture_path.read_bytes()).hexdigest() != actual_fixture_sha256:
        raise ValueError("synthetic fixture raw-file SHA256 mismatch")
    root = Path(fixture_root).resolve()
    raw_state = Path(state_dir)
    if raw_state.is_symlink():
        raise ValueError("fixture state path is a symlink")
    state = raw_state.resolve()
    if state == root or root not in state.parents or state.name != case_id:
        raise ValueError("fixture state path is outside its isolated case namespace")
    if state.exists() and not state.is_dir():
        raise ValueError("fixture state path is not a regular directory")
    return canonical


def validate_real_v5_authorization(
    auth: dict[str, Any],
    *,
    expected_sha256: str,
    actual_bindings: dict[str, str],
    actual_output_roots: dict[str, str],
) -> None:
    v5_contract.validate_v5_authorization(
        auth,
        expected_sha256=expected_sha256,
        actual_bindings=actual_bindings,
        actual_output_roots=actual_output_roots,
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def real_v5_bindings(bundle_root: Path) -> dict[str, str]:
    """Resolve exact future authorization bindings without importing runtime code."""
    bundle = bundle_root.resolve(strict=True)
    evidence = bundle / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01"
    task03 = TASK03_ROOT
    task04 = TASK04_ROOT
    paths = {
        "recovery_resolved_config_sha256": evidence / "configs/lr_low_recovery170_v5_resolved.json",
        "execution_bundle_inventory_sha256": evidence / "manifests/task04_execution_bundle_recovery172_v5_enabled_r2_sha256.json",
        "task04_train_parquet_sha256": task04 / "data/task04_train_seed17_first10.parquet",
        "rollout_seed_map_sha256": task04 / "manifests/task04_rollout_seed_map.json",
        "endpoint_manifest_sha256": task03 / "manifests/task03_eval_manifest.json",
        "premodel_manifest_sha256": task04 / "manifests/task04_premodel_manifest.json",
        "task03_trainer_sha256": task03 / "runtime/turn_credit_pilot_train.py",
        "protocol169_sha256": bundle / "docs/169_TASK04_LR_LOW_TRANSPORT_SAFE_DISPATCH_RECOVERY.md",
        "protocol170_sha256": bundle / "docs/170_TASK04_LR_LOW_V5_TRANSPORT_BRIDGE_MODEL_FREE.md",
        "protocol171_sha256": bundle / "docs/171_TASK04_LR_LOW_V5_REAL_PATH_MODEL_FREE_QUALIFICATION.md",
        "runtime_environment_contract_sha256": bundle / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/task04_lr_low_recovery171_runtime_environment_diff.json",
        "dispatcher_sha256": bundle / "scripts/formal_v23/task04_lr_low_recovery169_dispatcher.py",
        "wrapper_sha256": bundle / "scripts/formal_v23/task04_lr_low_recovery169_wrapper.py",
        "scientific_launcher_sha256": bundle / "scripts/formal_v23/launch_task04_lr_low_recovery170_v5.sh",
        "scientific_launcher_python_sha256": bundle / "scripts/formal_v23/task04_lr_low_recovery170_launcher.py",
        "gate_c_audit_sha256": evidence / "status/task04_lr_low_recovery170_gate_c.json",
        "gate_d_canary_sha256": evidence / "status/protocol170_bridge_canaries/task04_lr_low_recovery170_gate_d.json",
        "gate_e_canary_sha256": evidence / "status/protocol170_bridge_canaries/task04_lr_low_recovery170_gate_e.json",
        "gate_a_attestation_sha256": evidence / "status/task04_lr_low_recovery171_gate_a.json",
        "gate_b_attestation_sha256": evidence / "status/task04_lr_low_recovery171_gate_b.json",
        "gate_c_real_path_preflight_sha256": evidence / "status/task04_lr_low_recovery171_gate_c_real_path_preflight.json",
        "gate_d_runtime_import_sha256": evidence / "status/task04_lr_low_recovery171_gate_d_runtime_import.json",
        "gate_e_live_audit_sha256": evidence / "status/task04_lr_low_recovery171_gate_e_live_audit.json",
    }
    return {key: sha256_file(path) for key, path in paths.items()}
