"""Strict receipt envelope for the Task152 engineering-only Docker canary.

This schema is deliberately separate from Task151's future pilot and from
Task146's authenticated 288-slot evaluator. It cannot represent model output
as observed evidence or issue an authenticated receipt.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Mapping

from handoff.task152.runtime.task152_reward_bridge import (
    RewardBridgeError,
    validate_reward_projection,
)


SCHEMA = "TASK152_REAL_EXECUTION_ENGINEERING_CANARY_V2"
TASK_ID = "task_000000_f592bd63"
IMAGE_ID = "sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334"
TASK151_PROTOCOL_SHA256 = "d3d6f088dc527d15b3adf8186622205c13bb3d1753a469cb4cbcb473f8ca0611"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX40 = re.compile(r"^[0-9a-f]{40}$")


class Task152ReceiptError(ValueError):
    """Raised when a Task152 receipt is malformed or overstates its evidence."""


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _normalize_capability_list(value: Any) -> list[str] | None:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value):
        return None
    normalized = []
    for item in value:
        name = item.upper()
        if name.startswith("CAP_"):
            name = name[4:]
        normalized.append(name)
    return sorted(normalized)


def seal_receipt(payload: Mapping[str, Any]) -> dict[str, Any]:
    receipt = dict(payload)
    receipt.pop("receipt_sha256", None)
    receipt["receipt_sha256"] = sha256_bytes(canonical_bytes(receipt) + b"\n")
    validate_receipt(receipt)
    return receipt


def validate_receipt(receipt: Mapping[str, Any]) -> dict[str, Any]:
    expected_fields = {
        "schema", "status", "run_class", "evidence_class", "run_id",
        "execution_commit", "task", "runtime", "sources", "execution_facts",
        "capture", "docker", "action", "verifier", "protocol_reference",
        "limitations", "receipt_sha256",
    }
    if not isinstance(receipt, Mapping) or set(receipt) != expected_fields:
        raise Task152ReceiptError("Task152 receipt field set is not exact")
    payload = dict(receipt)
    claimed = payload.pop("receipt_sha256")
    if not isinstance(claimed, str) or not HEX64.fullmatch(claimed):
        raise Task152ReceiptError("Task152 receipt digest is malformed")
    if sha256_bytes(canonical_bytes(payload) + b"\n") != claimed:
        raise Task152ReceiptError("Task152 receipt digest mismatch")
    if (receipt.get("schema") != SCHEMA
            or receipt.get("status") != "ENGINEERING_CANARY_COMPLETE"
            or receipt.get("run_class") != "ENGINEERING_CANARY"
            or receipt.get("evidence_class") != "EXPLORATORY_UNAUTHENTICATED"):
        raise Task152ReceiptError("Task152 receipt has an invalid scope or evidence class")
    if not isinstance(receipt.get("run_id"), str) or not receipt["run_id"]:
        raise Task152ReceiptError("Task152 run identity is missing")
    if not isinstance(receipt.get("execution_commit"), str) or not HEX40.fullmatch(receipt["execution_commit"]):
        raise Task152ReceiptError("Task152 execution commit is invalid")

    task = receipt.get("task")
    if (not isinstance(task, Mapping) or set(task) != {"task_id", "ordered_index", "source_tree_sha256"}
            or task.get("task_id") != TASK_ID or task.get("ordered_index") != 134
            or not isinstance(task.get("source_tree_sha256"), str)
            or not HEX64.fullmatch(task["source_tree_sha256"])):
        raise Task152ReceiptError("Task152 Canary task identity is invalid")
    runtime = receipt.get("runtime")
    if (not isinstance(runtime, Mapping) or not runtime
            or any(not isinstance(key, str) or not isinstance(value, str)
                   or not HEX64.fullmatch(value) for key, value in runtime.items())):
        raise Task152ReceiptError("Task152 runtime hash inventory is invalid")

    sources = receipt.get("sources")
    required_sources = {
        "generation": "SYNTHETIC_FIXTURE",
        "action_parser": "STAGE0A_PRODUCTION",
        "environment": "TASK152_REAL_DOCKER_CPU_ADAPTER",
        "observation": "REAL_DOCKER_STDOUT_STDERR",
        "verifier": "TASK132_FROZEN_VERIFIER_ADAPTER",
        "closeout": "TASK150_UNSIGNED_PRODUCER_CAPTURE",
    }
    if sources != required_sources:
        raise Task152ReceiptError("Task152 source provenance does not match the declared canary")

    facts = receipt.get("execution_facts")
    if (not isinstance(facts, Mapping)
            or facts != {
                "claim_created": False,
                "model_loaded": False,
                "gpu_used": False,
                "reference_executed": False,
                "formal_evaluation_started": False,
                "docker_builds": 0,
                "docker_pulls": 0,
                "task151_protocol_slots_executed": 0,
            }):
        raise Task152ReceiptError("Task152 execution facts overstate or omit the authorized scope")

    capture = receipt.get("capture")
    capture_fields = {
        "status", "evidence_class", "signing_status", "observed_receipt_issued",
        "claim_created", "model_loaded_by_test", "gpu_used", "signatures_present",
        "request_count", "tool_action_count", "observation_count", "event_count",
        "manifest_sha256", "event_log_sha256", "event_chain_tip_sha256",
    }
    if (not isinstance(capture, Mapping) or set(capture) != capture_fields
            or capture.get("status") != "UNSIGNED_CAPTURE_VALID"
            or capture.get("evidence_class") != "UNSIGNED_PENDING_PRODUCER_AUTH"
            or capture.get("signing_status") != "PRODUCTION_PROVENANCE_PENDING"
            or capture.get("observed_receipt_issued") is not False
            or capture.get("claim_created") is not False
            or capture.get("model_loaded_by_test") is not False
            or capture.get("gpu_used") is not False
            or capture.get("signatures_present") is not False
            or type(capture.get("request_count")) is not int
            or not 1 <= capture["request_count"] <= 8
            or type(capture.get("tool_action_count")) is not int
            or capture["tool_action_count"] != 1
            or type(capture.get("observation_count")) is not int
            or capture["observation_count"] != 1
            or type(capture.get("event_count")) is not int
            or capture["event_count"] < 5):
        raise Task152ReceiptError("Task150 capture is not an unsigned, complete single-action canary")
    for key in ("manifest_sha256", "event_log_sha256", "event_chain_tip_sha256"):
        if not isinstance(capture.get(key), str) or not HEX64.fullmatch(capture[key]):
            raise Task152ReceiptError(f"Task150 capture {key} is invalid")

    docker = receipt.get("docker")
    docker_fields = {
        "image_id", "network", "privileged", "gpu_device_requests",
        "cuda_visible_devices_empty", "reference_mount_present",
        "docker_socket_mount_present", "cleanup_status", "root_free_before_bytes",
        "root_free_after_bytes", "initial_snapshot_sha256", "uid", "gid",
        "cap_eff_hex", "cap_drop_configured", "cap_add_configured",
        "cap_drop_normalized", "cap_add_normalized", "memory_bytes", "pids_limit",
    }
    if (not isinstance(docker, Mapping) or set(docker) != docker_fields
            or docker.get("image_id") != IMAGE_ID
            or docker.get("network") != "none"
            or docker.get("privileged") is not False
            or type(docker.get("gpu_device_requests")) is not int
            or docker.get("gpu_device_requests") != 0
            or docker.get("cuda_visible_devices_empty") is not True
            or docker.get("reference_mount_present") is not False
            or docker.get("docker_socket_mount_present") is not False
            or docker.get("cleanup_status") != "OWNED_CONTAINER_ABSENT"
            or type(docker.get("uid")) is not int or docker.get("uid") != 0
            or type(docker.get("gid")) is not int or docker.get("gid") != 0
            or docker.get("cap_eff_hex") != "0x2"
            or _normalize_capability_list(docker.get("cap_drop_configured")) != ["ALL"]
            or _normalize_capability_list(docker.get("cap_add_configured")) != ["DAC_OVERRIDE"]
            or docker.get("cap_drop_normalized") != ["ALL"]
            or docker.get("cap_add_normalized") != ["DAC_OVERRIDE"]
            or docker.get("cap_drop_normalized") != _normalize_capability_list(docker.get("cap_drop_configured"))
            or docker.get("cap_add_normalized") != _normalize_capability_list(docker.get("cap_add_configured"))
            or docker.get("memory_bytes") != 2 * 1024**3
            or docker.get("pids_limit") != 256
            or type(docker.get("root_free_before_bytes")) is not int
            or type(docker.get("root_free_after_bytes")) is not int
            or docker["root_free_before_bytes"] <= 44 * 1024**3
            or docker["root_free_after_bytes"] <= 40 * 1024**3
            or docker["root_free_before_bytes"] - docker["root_free_after_bytes"] >= int(2.25 * 1024**3)
            or not isinstance(docker.get("initial_snapshot_sha256"), str)
            or not HEX64.fullmatch(docker["initial_snapshot_sha256"])):
        raise Task152ReceiptError("Task152 Docker boundary or cleanup facts do not match")

    action = receipt.get("action")
    action_fields = {
        "source", "returncode", "timed_out", "command_sha256", "stdout_sha256",
        "stderr_sha256", "observation_sha256", "generation_request_count",
    }
    if (not isinstance(action, Mapping) or set(action) != action_fields
            or action.get("source") != "SYNTHETIC_MODEL_OUTPUT_PARSED_BY_STAGE0A"
            or type(action.get("returncode")) is not int or action.get("returncode") != 0
            or action.get("timed_out") is not False):
        raise Task152ReceiptError("Task152 action is not a completed synthetic canary action")
    for key in ("command_sha256", "stdout_sha256", "stderr_sha256", "observation_sha256"):
        if not isinstance(action.get(key), str) or not HEX64.fullmatch(action[key]):
            raise Task152ReceiptError(f"Task152 action {key} is invalid")
    if type(action.get("generation_request_count")) is not int or not 1 <= action["generation_request_count"] <= 8:
        raise Task152ReceiptError("Task152 generation count exceeds the canary contract")
    if action["generation_request_count"] != capture["request_count"]:
        raise Task152ReceiptError("Task152 capture and action generation counts disagree")

    verifier = receipt.get("verifier")
    verifier_fields = {
        "status", "phase", "reward", "raw_reward", "reward_written",
        "reward_file_sha256", "reward_bridge_sha256", "frozen_test_sha256", "test_count",
        "execution_errors", "skipped", "passed", "failed", "pytest_returncode",
        "junit_sha256", "stdout_sha256", "stderr_sha256", "adapter_result_sha256",
    }
    if not isinstance(verifier, Mapping) or set(verifier) != verifier_fields:
        raise Task152ReceiptError("Task132 frozen Verifier result fields are malformed")
    try:
        validate_reward_projection(
            status=verifier.get("status"), raw_reward=verifier.get("raw_reward"),
            reward=verifier.get("reward"), reward_written=verifier.get("reward_written"),
        )
    except RewardBridgeError as exc:
        raise Task152ReceiptError("Task132 reward string and normalized numeric result disagree") from exc
    if (verifier.get("status") != "VALID_NEGATIVE"
            or verifier.get("phase") != "pristine"
            or verifier.get("reward") != 0
            or verifier.get("raw_reward") != "0"
            or verifier.get("reward_written") is not True
            or verifier.get("frozen_test_sha256") != "4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15"
            or any(type(verifier.get(key)) is not int for key in (
                "test_count", "execution_errors", "skipped", "passed", "failed", "pytest_returncode",
            ))
            or verifier.get("test_count") != 4
            or verifier.get("passed") != 0
            or verifier.get("failed") != 4
            or verifier.get("pytest_returncode") != 1
            or verifier.get("execution_errors") != 0
            or verifier.get("skipped") != 0):
        raise Task152ReceiptError("Task132 frozen Verifier result is not the expected engineering Canary negative")
    for key in ("junit_sha256", "stdout_sha256", "stderr_sha256", "adapter_result_sha256"):
        if not isinstance(verifier.get(key), str) or not HEX64.fullmatch(verifier[key]):
            raise Task152ReceiptError(f"Task132 verifier {key} is invalid")
    for key in ("reward_file_sha256", "reward_bridge_sha256"):
        if not isinstance(verifier.get(key), str) or not HEX64.fullmatch(verifier[key]):
            raise Task152ReceiptError(f"Task132 verifier {key} is invalid")

    protocol = receipt.get("protocol_reference")
    if (not isinstance(protocol, Mapping)
            or protocol != {
                "schema": "TASK151_PRELIMINARY_2TASK_PROTOCOL_V1",
                "sha256": TASK151_PROTOCOL_SHA256,
                "status": "FROZEN_NOT_EXECUTED",
                "planned_slots": 24,
                "executed_slots": 0,
            }):
        raise Task152ReceiptError("Task151 preliminary protocol was executed or misrepresented")
    limitations = receipt.get("limitations")
    if (not isinstance(limitations, list) or len(limitations) < 4
            or any(not isinstance(item, str) or not item.strip() for item in limitations)):
        raise Task152ReceiptError("Task152 limitations are missing")
    return dict(receipt)


__all__ = ["SCHEMA", "Task152ReceiptError", "canonical_bytes", "seal_receipt", "sha256_bytes", "validate_receipt"]
