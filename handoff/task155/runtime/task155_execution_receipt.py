"""Task155 namespace and direct-authorization wrapper for the V2 receipt facts.

The integrity digest is not a signature. This module never issues authenticated
observations and requires the run's independently persisted authorization
record bytes when sealing or verifying a receipt.
"""
from __future__ import annotations

import json
import re
from typing import Any, Mapping, Sequence

from handoff.task153.runtime.task153_execution_receipt import (
    Task153ReceiptError,
    canonical_bytes,
    seal_receipt,
    sha256_bytes,
    validate_receipt,
)


SCHEMA = "TASK155_REAL_EXECUTION_RECEIPT_V1"
AUTHORIZATION_SCHEMA = "TASK155_DIRECT_AUTHORIZATION_RECORD_V1"
AUTHORIZATION_SOURCE = "TASK155_DIRECT_USER_INSTRUCTION"
AUTHORIZATION_SCOPE = (
    "one CPU-only index134 engineering Canary using synthetic inference; no model, GPU, "
    "Reference, Claim, or Task151 preliminary slots; no retry or resume"
)
TASK155_RUN_ID = "task155-canary-001"
TASK155_TASK_ID = "task_000000_f592bd63"
TASK155_ORDERED_INDEX = 134
HEX40 = re.compile(r"^[0-9a-f]{40}$")


class Task155ReceiptError(ValueError):
    """Raised when Task155 run authority or execution facts do not reconcile."""


def authorization_record(execution_commit: str) -> dict[str, Any]:
    if not isinstance(execution_commit, str) or not HEX40.fullmatch(execution_commit):
        raise Task155ReceiptError("Task155 authorization requires a full execution commit")
    return {
        "schema": AUTHORIZATION_SCHEMA,
        "run_id": TASK155_RUN_ID,
        "execution_commit": execution_commit,
        "source": AUTHORIZATION_SOURCE,
        "scope": AUTHORIZATION_SCOPE,
        "max_runs": 1,
        "claim_allowed": False,
        "model_loading_allowed": False,
        "gpu_allowed": False,
        "reference_allowed": False,
        "task151_slots_allowed": False,
    }


def authorization_record_bytes(execution_commit: str) -> bytes:
    return canonical_bytes(authorization_record(execution_commit)) + b"\n"


def _validate_authorization_record(
    raw: bytes, *, receipt: Mapping[str, Any],
) -> dict[str, Any]:
    try:
        record = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Task155ReceiptError("Task155 authorization record is not valid JSON") from exc
    expected = authorization_record(str(receipt.get("execution_commit", "")))
    if record != expected or raw != authorization_record_bytes(expected["execution_commit"]):
        raise Task155ReceiptError("Task155 authorization record differs from the direct grant")
    authorization = receipt.get("authorization")
    if (not isinstance(authorization, Mapping)
            or authorization.get("source") != AUTHORIZATION_SOURCE
            or authorization.get("authorization_record_sha256") != sha256_bytes(raw)
            or authorization.get("claim_created") is not False
            or authorization.get("claim_id") is not None
            or authorization.get("approved_by") != "direct-user-task155-instruction"
            or authorization.get("scope") != AUTHORIZATION_SCOPE):
        raise Task155ReceiptError("Task155 receipt does not bind the direct authorization bytes")
    return record


def validate_task155_receipt(
    receipt: Mapping[str, Any], *, authorization_record_raw: bytes,
    protocol_schedule: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    if (not isinstance(receipt, Mapping)
            or receipt.get("schema") != SCHEMA
            or receipt.get("run_id") != TASK155_RUN_ID):
        raise Task155ReceiptError("receipt is not in the Task155 run namespace")
    _validate_authorization_record(authorization_record_raw, receipt=receipt)
    try:
        checked = validate_receipt(
            receipt, protocol_schedule=protocol_schedule,
            run_namespace="task155", expected_schema=SCHEMA,
            expected_authorization_source=AUTHORIZATION_SOURCE,
        )
    except Task153ReceiptError as exc:
        raise Task155ReceiptError("Task155 receipt facts failed shared contract validation") from exc
    if (checked["status"] != "COMPLETE"
            or checked["run_class"] != "ENGINEERING_CANARY"
            or checked["evidence_class"] != "SYNTHETIC_FIXTURE"
            or checked["task"]["task_id"] != TASK155_TASK_ID
            or checked["task"]["ordered_index"] != TASK155_ORDERED_INDEX
            or checked["execution_facts"]["claim_created"] is not False
            or checked["execution_facts"]["model_loaded"] is not False
            or checked["execution_facts"]["gpu_used"] is not False
            or checked["execution_facts"]["reference_executed"] is not False
            or checked["execution_facts"]["task151_protocol_slots_executed"] != 0):
        raise Task155ReceiptError("Task155 receipt exceeds its CPU engineering authorization")
    return dict(checked)


def seal_task155_receipt(
    payload: Mapping[str, Any], *, authorization_record_raw: bytes,
    protocol_schedule: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise Task155ReceiptError("Task155 receipt payload must be an object")
    value = dict(payload)
    value["schema"] = SCHEMA
    try:
        receipt = seal_receipt(
            value, protocol_schedule=protocol_schedule,
            run_namespace="task155", expected_schema=SCHEMA,
            expected_authorization_source=AUTHORIZATION_SOURCE,
        )
    except Task153ReceiptError as exc:
        raise Task155ReceiptError("Task155 receipt could not be sealed") from exc
    return validate_task155_receipt(
        receipt, authorization_record_raw=authorization_record_raw,
        protocol_schedule=protocol_schedule,
    )


__all__ = [
    "AUTHORIZATION_SCOPE", "AUTHORIZATION_SCHEMA", "AUTHORIZATION_SOURCE",
    "SCHEMA", "TASK155_ORDERED_INDEX", "TASK155_RUN_ID", "TASK155_TASK_ID",
    "Task155ReceiptError", "authorization_record", "authorization_record_bytes",
    "seal_task155_receipt", "validate_task155_receipt",
]
