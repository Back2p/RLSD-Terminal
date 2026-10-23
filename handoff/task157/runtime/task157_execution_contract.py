"""Task157 versioned CPU-Canary identity and unsigned receipt contracts.

SHA256 values provide integrity checks only. This module has no signing key and
cannot issue OBSERVED_AUTHENTICATED evidence or create a Supervisor grant.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Mapping


RUN_ID = "task157-canary-001"
TASK_ID = "task_000000_f592bd63"
ORDERED_INDEX = 134
RECEIPT_SCHEMA = "TASK157_CPU_ENGINEERING_RECEIPT_V1"
AUTHORIZATION_SCHEMA = "TASK157_CPU_CANARY_AUTHORIZATION_V1"
AUTHORIZATION_SOURCE = "TASK157_SUPERVISOR_CPU_CANARY_AUTHORIZATION"
AUTHORIZATION_SCOPE = (
    "one CPU-only index134 engineering Canary using synthetic inference; no model, GPU, "
    "Reference, Claim, or Task151 preliminary slots; no retry or resume"
)
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
IMAGE_ID = re.compile(r"^sha256:[0-9a-f]{64}$")
EVIDENCE_CLASSES = {"SYNTHETIC_FIXTURE", "EXPLORATORY_UNAUTHENTICATED"}
VERIFIER_RESULTS = {
    "VALID_NEGATIVE": ("pristine", 0, "0"),
    "VALID_POSITIVE": ("reference", 1, "1"),
}
NON_SCORED = {
    "PARSER_FAILURE", "RUNTIME_FAILURE", "TIMEOUT", "INVALID_ENVIRONMENT", "NOT_RUN",
}


class Task157ContractError(ValueError):
    """Malformed Task157 identity, authorization, or receipt facts."""


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _require_sha(value: Any, name: str) -> None:
    if not isinstance(value, str) or not HEX64.fullmatch(value):
        raise Task157ContractError(f"{name} must be a lowercase SHA256")


def validate_authorization_record(record: Any, *, expected_execution_commit: str) -> dict[str, Any]:
    """Validate the exact future approval record; no record is generated here."""
    fields = {
        "schema", "status", "run_id", "execution_commit", "authorization_id",
        "approval_artifact_sha256", "source", "approved_by", "scope", "max_runs",
        "claim_allowed", "model_loading_allowed", "gpu_allowed", "reference_allowed",
        "task151_slots_allowed",
    }
    if not isinstance(record, Mapping) or set(record) != fields:
        raise Task157ContractError("Task157 authorization record fields are not exact")
    _require_sha(record.get("approval_artifact_sha256"), "approval_artifact_sha256")
    if (record.get("schema") != AUTHORIZATION_SCHEMA
            or record.get("status") != "APPROVED"
            or record.get("run_id") != RUN_ID
            or not isinstance(expected_execution_commit, str)
            or not HEX40.fullmatch(expected_execution_commit)
            or record.get("execution_commit") != expected_execution_commit
            or not isinstance(record.get("authorization_id"), str)
            or not record["authorization_id"].strip()
            or record.get("source") != AUTHORIZATION_SOURCE
            or not isinstance(record.get("approved_by"), str)
            or not record["approved_by"].strip()
            or record.get("scope") != AUTHORIZATION_SCOPE
            or type(record.get("max_runs")) is not int or record.get("max_runs") != 1
            or any(record.get(field) is not False for field in (
                "claim_allowed", "model_loading_allowed", "gpu_allowed",
                "reference_allowed", "task151_slots_allowed"))):
        raise Task157ContractError("Task157 authorization is absent, mismatched, or overbroad")
    return dict(record)


def authorization_bytes(record: Mapping[str, Any], *, expected_execution_commit: str) -> bytes:
    checked = validate_authorization_record(record, expected_execution_commit=expected_execution_commit)
    return canonical_bytes(checked) + b"\n"


def assert_execution_identity_binding(*, stage0a_extras: Mapping[str, Any],
                                      checkout_sha: str,
                                      authorization_record_value: Mapping[str, Any],
                                      receipt: Mapping[str, Any]) -> dict[str, str]:
    """Bind source_commit, checkout, authorization, and final receipt one-to-one."""
    info = stage0a_extras.get("extra_info") if isinstance(stage0a_extras, Mapping) else None
    if not isinstance(info, Mapping):
        raise Task157ContractError("Stage0A extras lack extra_info")
    source_commit = info.get("source_commit")
    if not isinstance(receipt, Mapping):
        raise Task157ContractError("planned/final receipt is not an object")
    if not isinstance(checkout_sha, str) or not HEX40.fullmatch(checkout_sha):
        raise Task157ContractError("actual checkout SHA is malformed")
    auth = validate_authorization_record(
        authorization_record_value, expected_execution_commit=checkout_sha,
    )
    receipt_commit = receipt.get("execution_commit") if isinstance(receipt, Mapping) else None
    if (not isinstance(source_commit, str) or not HEX40.fullmatch(source_commit)
            or source_commit != checkout_sha
            or auth.get("execution_commit") != checkout_sha
            or receipt_commit != checkout_sha
            or receipt.get("run_id") != RUN_ID):
        raise Task157ContractError("Stage0A, checkout, authorization, and receipt commits differ")
    return {
        "stage0a_source_commit": source_commit,
        "actual_checkout_sha": checkout_sha,
        "authorization_execution_commit": auth["execution_commit"],
        "receipt_execution_commit": receipt_commit,
    }


def _validate_verifier(value: Any) -> dict[str, Any]:
    fields = {
        "status", "phase", "reward", "raw_reward", "pytest_returncode", "test_count",
        "passed", "failed", "errors", "skipped", "junit_sha256", "stdout_sha256",
        "stderr_sha256", "pytest_returncode_sha256", "adapter_result_sha256", "reward_file_sha256",
        "reward_bridge_sha256",
    }
    if not isinstance(value, Mapping) or set(value) != fields:
        raise Task157ContractError("Verifier receipt fields are malformed")
    for field in ("test_count", "passed", "failed", "errors", "skipped", "pytest_returncode"):
        if type(value.get(field)) is not int or value[field] < 0:
            raise Task157ContractError(f"Verifier {field} is invalid")
    for field in ("junit_sha256", "stdout_sha256", "stderr_sha256", "pytest_returncode_sha256", "adapter_result_sha256",
                  "reward_file_sha256", "reward_bridge_sha256"):
        _require_sha(value.get(field), f"verifier.{field}")
    status = value.get("status")
    if status in VERIFIER_RESULTS:
        phase, reward, raw = VERIFIER_RESULTS[status]
        if (value.get("phase") != phase or type(value.get("reward")) is not int
                or value.get("reward") != reward or value.get("raw_reward") != raw
                or value["test_count"] != 4
                or value["passed"] + value["failed"] != value["test_count"]
                or value["errors"] or value["skipped"]
                or value["failed"] != (0 if reward else value["test_count"])
                or value["passed"] != (value["test_count"] if reward else 0)
                or value["pytest_returncode"] != (0 if reward else 1)):
            raise Task157ContractError("scored Verifier facts do not reconcile")
    elif status in NON_SCORED:
        if value.get("reward") is not None or value.get("raw_reward") is not None:
            raise Task157ContractError("non-scored Verifier state must not contain a reward")
    else:
        raise Task157ContractError("unknown Verifier state")
    return dict(value)


def seal_task157_receipt(payload: Mapping[str, Any], *, authorization_record_raw: bytes) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise Task157ContractError("receipt payload must be an object")
    value = dict(payload)
    value["schema"] = RECEIPT_SCHEMA
    value.pop("receipt_integrity_sha256", None)
    value["receipt_integrity_sha256"] = sha256_bytes(canonical_bytes(value) + b"\n")
    return validate_task157_receipt(value, authorization_record_raw=authorization_record_raw)


def validate_task157_receipt(receipt: Mapping[str, Any], *,
                             authorization_record_raw: bytes) -> dict[str, Any]:
    fields = {
        "schema", "status", "evidence_class", "run_id", "execution_commit",
        "authorization", "execution_binding", "task", "model", "verifier", "capture",
        "artifacts", "receipt_integrity_sha256",
    }
    if not isinstance(receipt, Mapping) or set(receipt) != fields:
        raise Task157ContractError("Task157 receipt fields are not exact")
    payload = dict(receipt)
    integrity = payload.pop("receipt_integrity_sha256")
    _require_sha(integrity, "receipt_integrity_sha256")
    if sha256_bytes(canonical_bytes(payload) + b"\n") != integrity:
        raise Task157ContractError("Task157 receipt integrity digest mismatch")
    commit = receipt.get("execution_commit")
    if (receipt.get("schema") != RECEIPT_SCHEMA or receipt.get("status") != "COMPLETE"
            or receipt.get("evidence_class") not in EVIDENCE_CLASSES
            or receipt.get("run_id") != RUN_ID or not isinstance(commit, str)
            or not HEX40.fullmatch(commit)):
        raise Task157ContractError("Task157 receipt identity or evidence class is invalid")
    try:
        auth = json.loads(authorization_record_raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Task157ContractError("authorization bytes are malformed") from exc
    checked_auth = validate_authorization_record(auth, expected_execution_commit=commit)
    if authorization_record_raw != canonical_bytes(checked_auth) + b"\n":
        raise Task157ContractError("authorization bytes are not canonical")
    auth_fields = {
        "source", "authorization_record_sha256", "claim_created", "claim_id", "approved_by", "scope",
    }
    authorization = receipt.get("authorization")
    if (not isinstance(authorization, Mapping) or set(authorization) != auth_fields
            or authorization.get("source") != AUTHORIZATION_SOURCE
            or authorization.get("authorization_record_sha256") != sha256_bytes(authorization_record_raw)
            or authorization.get("claim_created") is not False
            or authorization.get("claim_id") is not None
            or authorization.get("approved_by") != checked_auth["approved_by"]
            or authorization.get("scope") != AUTHORIZATION_SCOPE):
        raise Task157ContractError("receipt does not bind the exact authorization record")
    binding = receipt.get("execution_binding")
    binding_fields = {
        "stage0a_source_commit", "actual_checkout_sha", "authorization_execution_commit",
        "receipt_execution_commit",
    }
    if not isinstance(binding, Mapping) or set(binding) != binding_fields:
        raise Task157ContractError("execution binding fields are malformed")
    if any(not isinstance(value, str) or value != commit for value in binding.values()):
        raise Task157ContractError("four execution commit identities do not agree")
    task = receipt.get("task")
    if (not isinstance(task, Mapping)
            or set(task) != {"task_id", "ordered_index", "source_tree_sha256", "image_id"}
            or task.get("task_id") != TASK_ID or task.get("ordered_index") != ORDERED_INDEX
            or not isinstance(task.get("source_tree_sha256"), str)
            or not HEX64.fullmatch(task["source_tree_sha256"])
            or not isinstance(task.get("image_id"), str) or not IMAGE_ID.fullmatch(task["image_id"])):
        raise Task157ContractError("Task157 environment identity is malformed")
    model = receipt.get("model")
    if (not isinstance(model, Mapping)
            or set(model) != {"condition", "model_loaded", "gpu_used", "gpu_uuids"}
            or model.get("condition") != "M0" or model.get("model_loaded") is not False
            or model.get("gpu_used") is not False or model.get("gpu_uuids") != []):
        raise Task157ContractError("Task157 CPU engineering receipt overstates model/GPU use")
    _validate_verifier(receipt.get("verifier"))
    capture = receipt.get("capture")
    capture_fields = {
        "status", "signing_status", "signatures_present", "observed_receipt_issued",
        "identity_sha256", "manifest_sha256", "event_log_sha256", "event_chain_tip_sha256",
        "request_count", "tool_action_count", "observation_count", "event_count",
    }
    if (not isinstance(capture, Mapping) or set(capture) != capture_fields
            or capture.get("status") != "UNSIGNED_CAPTURE_VALID"
            or capture.get("signing_status") != "PRODUCTION_PROVENANCE_PENDING"
            or capture.get("signatures_present") is not False
            or capture.get("observed_receipt_issued") is not False):
        raise Task157ContractError("Task150 capture state is malformed or overstated")
    for field in ("identity_sha256", "manifest_sha256", "event_log_sha256", "event_chain_tip_sha256"):
        _require_sha(capture.get(field), f"capture.{field}")
    for field in ("request_count", "tool_action_count", "observation_count", "event_count"):
        if type(capture.get(field)) is not int or capture[field] < 0:
            raise Task157ContractError(f"capture.{field} is invalid")
    if (capture["tool_action_count"] != 1 or capture["observation_count"] != 1
            or not 1 <= capture["request_count"] <= 8 or capture["event_count"] < 5):
        raise Task157ContractError("Task150 capture counts do not describe one completed action")
    artifacts = receipt.get("artifacts")
    artifact_fields = {
        "capture_manifest_sha256", "capture_event_log_sha256", "verifier_bridge_sha256",
        "adapter_result_sha256", "reward_file_sha256", "junit_sha256", "stdout_sha256",
        "stderr_sha256", "pytest_returncode_sha256",
    }
    if not isinstance(artifacts, Mapping) or set(artifacts) != artifact_fields:
        raise Task157ContractError("receipt artifact inventory is malformed")
    for field, value in artifacts.items():
        _require_sha(value, f"artifacts.{field}")
    if (artifacts["capture_manifest_sha256"] != capture["manifest_sha256"]
            or artifacts["capture_event_log_sha256"] != capture["event_log_sha256"]
            or artifacts["verifier_bridge_sha256"] != receipt["verifier"]["reward_bridge_sha256"]
            or artifacts["adapter_result_sha256"] != receipt["verifier"]["adapter_result_sha256"]
            or artifacts["reward_file_sha256"] != receipt["verifier"]["reward_file_sha256"]
            or artifacts["junit_sha256"] != receipt["verifier"]["junit_sha256"]
            or artifacts["stdout_sha256"] != receipt["verifier"]["stdout_sha256"]
            or artifacts["stderr_sha256"] != receipt["verifier"]["stderr_sha256"]
            or artifacts["pytest_returncode_sha256"] != receipt["verifier"]["pytest_returncode_sha256"]):
        raise Task157ContractError("receipt artifacts disagree with capture or verifier facts")
    return dict(receipt)


__all__ = [
    "AUTHORIZATION_SCHEMA", "AUTHORIZATION_SCOPE", "AUTHORIZATION_SOURCE", "ORDERED_INDEX",
    "RECEIPT_SCHEMA", "RUN_ID", "TASK_ID", "Task157ContractError", "assert_execution_identity_binding",
    "authorization_bytes", "canonical_bytes", "seal_task157_receipt", "sha256_bytes",
    "validate_authorization_record", "validate_task157_receipt",
]
