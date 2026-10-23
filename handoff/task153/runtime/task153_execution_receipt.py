"""Versioned unsigned receipt contract for Task153 and future real runs.

This module records execution facts; its SHA256 envelope is an integrity check,
not a signature or proof of producer identity. It deliberately has no signing
key and cannot issue OBSERVED_AUTHENTICATED evidence.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Mapping, Sequence

from handoff.task152.runtime.task152_reward_bridge import (
    RewardBridgeError,
    validate_reward_projection,
)


SCHEMA = "TASK153_REAL_EXECUTION_RECEIPT_V2"
EVIDENCE_CLASSES = {
    "SYNTHETIC_FIXTURE",
    "EXPLORATORY_UNAUTHENTICATED",
    "OBSERVED_AUTHENTICATED",
}
RUN_CLASSES = {"ENGINEERING_CANARY", "PRELIMINARY_PILOT"}
VERIFIER_STATES = {
    "VALID_NEGATIVE", "VALID_POSITIVE", "PARSER_FAILURE", "RUNTIME_FAILURE",
    "TIMEOUT", "INVALID_ENVIRONMENT", "NOT_RUN",
}
NON_SCORED = {
    "PARSER_FAILURE", "RUNTIME_FAILURE", "TIMEOUT", "INVALID_ENVIRONMENT", "NOT_RUN",
}
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX40 = re.compile(r"^[0-9a-f]{40}$")
IMAGE_ID = re.compile(r"^sha256:[0-9a-f]{64}$")
TASK_ID = re.compile(r"^task_[0-9]{6}_[0-9a-f]{8}$")
MODEL_CONDITIONS = {"M0", "M3", "M2_POSTHOC_CANDIDATE"}
TASK151_PROTOCOL_SHA256 = "d3d6f088dc527d15b3adf8186622205c13bb3d1753a469cb4cbcb473f8ca0611"


class Task153ReceiptError(ValueError):
    """Raised for malformed or overstated Task153 execution evidence."""


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _require_sha(value: Any, field: str, *, nullable: bool = False) -> None:
    if nullable and value is None:
        return
    if not isinstance(value, str) or not HEX64.fullmatch(value):
        raise Task153ReceiptError(f"{field} must be a lowercase SHA256")


def seal_receipt(
    payload: Mapping[str, Any], *,
    protocol_schedule: Sequence[Mapping[str, Any]] | None = None,
    run_namespace: str = "task153",
    expected_schema: str = SCHEMA,
    expected_authorization_source: str | None = None,
) -> dict[str, Any]:
    """Add an unsigned integrity digest and validate; never signs or authenticates."""
    if not isinstance(payload, Mapping):
        raise Task153ReceiptError("receipt payload must be an object")
    receipt = dict(payload)
    receipt.pop("receipt_integrity_sha256", None)
    receipt["receipt_integrity_sha256"] = sha256_bytes(canonical_bytes(receipt) + b"\n")
    validate_receipt(
        receipt, protocol_schedule=protocol_schedule,
        run_namespace=run_namespace, expected_schema=expected_schema,
        expected_authorization_source=expected_authorization_source,
    )
    return receipt


def validate_receipt(
    receipt: Mapping[str, Any], *,
    protocol_schedule: Sequence[Mapping[str, Any]] | None = None,
    run_namespace: str = "task153",
    expected_schema: str = SCHEMA,
    expected_authorization_source: str | None = None,
) -> dict[str, Any]:
    if run_namespace not in {"task153", "task155"}:
        raise Task153ReceiptError("receipt namespace is not registered")
    if expected_schema != SCHEMA and not (
            run_namespace == "task155"
            and expected_schema == "TASK155_REAL_EXECUTION_RECEIPT_V1"):
        raise Task153ReceiptError("receipt schema is not registered for this namespace")
    fields = {
        "schema", "status", "run_class", "evidence_class", "run_id",
        "execution_commit", "authorization", "task", "runtime", "model", "generation",
        "sources", "execution_facts", "protocol", "docker", "verifier",
        "capture", "artifacts", "limitations", "receipt_integrity_sha256",
    }
    if not isinstance(receipt, Mapping) or set(receipt) != fields:
        raise Task153ReceiptError("Task153 receipt field set is not exact")
    payload = dict(receipt)
    claimed_integrity = payload.pop("receipt_integrity_sha256")
    _require_sha(claimed_integrity, "receipt_integrity_sha256")
    if sha256_bytes(canonical_bytes(payload) + b"\n") != claimed_integrity:
        raise Task153ReceiptError("receipt integrity digest mismatch")

    if receipt.get("schema") != expected_schema:
        raise Task153ReceiptError("receipt schema does not match its namespace")
    if receipt.get("evidence_class") not in EVIDENCE_CLASSES:
        raise Task153ReceiptError("unknown evidence class")
    if receipt.get("evidence_class") == "OBSERVED_AUTHENTICATED":
        raise Task153ReceiptError("no independent signer registry exists; authenticated evidence is unissuable")
    if receipt.get("run_class") not in RUN_CLASSES:
        raise Task153ReceiptError("unsupported run class")
    if receipt.get("status") not in {"COMPLETE", "FAILED", "NOT_RUN"}:
        raise Task153ReceiptError("invalid receipt status")
    if not isinstance(receipt.get("run_id"), str) or not re.fullmatch(
            rf"{re.escape(run_namespace)}-[A-Za-z0-9_-]{{1,80}}", receipt["run_id"]):
        raise Task153ReceiptError("run identity is invalid")
    if not isinstance(receipt.get("execution_commit"), str) or not HEX40.fullmatch(
            receipt["execution_commit"]):
        raise Task153ReceiptError("execution commit must be a full Git SHA")

    authorization = receipt.get("authorization")
    if (not isinstance(authorization, Mapping)
            or set(authorization) != {
                "source", "authorization_record_sha256", "claim_created", "claim_id",
                "approved_by", "scope",
            }
            or not isinstance(authorization.get("source"), str)
            or not authorization["source"].strip()
            or not isinstance(authorization.get("scope"), str)
            or not authorization["scope"].strip()
            or type(authorization.get("claim_created")) is not bool):
        raise Task153ReceiptError("authorization facts are malformed")
    _require_sha(authorization.get("authorization_record_sha256"), "authorization record SHA")
    if (expected_authorization_source is not None
            and authorization.get("source") != expected_authorization_source):
        raise Task153ReceiptError("authorization source does not match the receipt namespace")
    if authorization["claim_created"]:
        if (not isinstance(authorization.get("claim_id"), str)
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", authorization["claim_id"])
                or not isinstance(authorization.get("approved_by"), str)
                or not authorization["approved_by"].strip()):
            raise Task153ReceiptError("created Claim lacks truthful authorization identity")
    elif authorization.get("claim_id") is not None:
        raise Task153ReceiptError("claim_id must be null when no Claim was created")

    task = receipt.get("task")
    if (not isinstance(task, Mapping)
            or set(task) != {"task_id", "ordered_index", "source_tree_sha256", "image_id"}
            or not isinstance(task.get("task_id"), str) or not TASK_ID.fullmatch(task["task_id"])
            or type(task.get("ordered_index")) is not int or task["ordered_index"] < 0
            or not isinstance(task.get("image_id"), str) or not IMAGE_ID.fullmatch(task["image_id"])):
        raise Task153ReceiptError("task/environment identity is malformed")
    _require_sha(task.get("source_tree_sha256"), "task source tree SHA")

    runtime = receipt.get("runtime")
    if (not isinstance(runtime, Mapping) or not runtime
            or any(not isinstance(name, str) or not name
                   for name in runtime)
            or any(not isinstance(value, str) or not HEX64.fullmatch(value)
                   for value in runtime.values())):
        raise Task153ReceiptError("runtime identity inventory is malformed")

    model = receipt.get("model")
    if (not isinstance(model, Mapping)
            or set(model) != {
                "condition", "model_tree_sha256", "tokenizer_tree_sha256",
                "model_loaded", "gpu_used", "gpu_uuids",
            }
            or model.get("condition") not in MODEL_CONDITIONS
            or type(model.get("model_loaded")) is not bool
            or type(model.get("gpu_used")) is not bool
            or not isinstance(model.get("gpu_uuids"), list)
            or any(not isinstance(item, str) or not item.strip() for item in model["gpu_uuids"])):
        raise Task153ReceiptError("model execution identity is malformed")
    _require_sha(model.get("model_tree_sha256"), "model tree SHA", nullable=not model["model_loaded"])
    _require_sha(model.get("tokenizer_tree_sha256"), "tokenizer tree SHA", nullable=not model["model_loaded"])
    if not model["model_loaded"] and (model.get("gpu_used") or model.get("gpu_uuids")):
        raise Task153ReceiptError("GPU use cannot be claimed without a loaded model")
    if not model["gpu_used"] and model["gpu_uuids"]:
        raise Task153ReceiptError("GPU UUIDs are present while gpu_used is false")
    if model["gpu_used"] and not model["gpu_uuids"]:
        raise Task153ReceiptError("GPU use requires the observed GPU UUID inventory")

    generation = receipt.get("generation")
    if (not isinstance(generation, Mapping)
            or set(generation) != {"source", "request_count", "response_count"}
            or generation.get("source") not in {"SYNTHETIC_FIXTURE", "VLLM_PRODUCTION"}
            or type(generation.get("request_count")) is not int
            or type(generation.get("response_count")) is not int
            or generation["request_count"] < 0
            or generation["request_count"] > 8
            or generation["response_count"] < 0
            or generation["response_count"] > generation["request_count"]):
        raise Task153ReceiptError("generation facts are malformed or exceed the one-rollout bound")

    sources = receipt.get("sources")
    expected_sources = {
        "generation": generation.get("source"),
        "agent_loop": "STAGE0A_PRODUCTION",
        "action_parser": "STAGE0A_PRODUCTION",
        "environment": "TERMIGEN_REAL_DOCKER",
        "observation": "DOCKER_EXECUTION_OUTPUT",
        "verifier": "TASK132_FROZEN_VERIFIER",
        "closeout": "TASK150_UNSIGNED_CAPTURE",
    }
    synthetic_adapter_sources = {
        **expected_sources,
        "environment": "SYNTHETIC_ADAPTER_FIXTURE",
        "observation": "SYNTHETIC_ADAPTER_OUTPUT",
        "verifier": "TASK132_FROZEN_VERIFIER_FIXTURE",
    }
    synthetic_adapter_selected = sources == synthetic_adapter_sources
    if (sources != expected_sources
            and not (receipt.get("evidence_class") == "SYNTHETIC_FIXTURE"
                     and synthetic_adapter_selected)):
        raise Task153ReceiptError("source provenance differs from the declared producers")

    facts = receipt.get("execution_facts")
    expected_facts = {
        "claim_created": authorization["claim_created"],
        "model_loaded": model["model_loaded"],
        "gpu_used": model["gpu_used"],
        "reference_executed": False,
        "formal_evaluation_started": receipt["run_class"] == "PRELIMINARY_PILOT",
        "docker_builds": 0,
        "docker_pulls": 0,
        "task151_protocol_slots_executed": 0 if receipt["run_class"] == "ENGINEERING_CANARY" else 1,
    }
    if (not isinstance(facts, Mapping) or set(facts) != set(expected_facts)
            or dict(facts) != expected_facts):
        raise Task153ReceiptError("execution facts contradict model, authorization, or scope")

    protocol = receipt.get("protocol")
    if (not isinstance(protocol, Mapping)
            or set(protocol) != {"schema", "sha256", "status", "planned_slots", "executed_slots", "slot"}
            or protocol.get("schema") != "TASK151_PRELIMINARY_2TASK_PROTOCOL_V1"
            or protocol.get("sha256") != TASK151_PROTOCOL_SHA256
            or protocol.get("planned_slots") != 24
            or type(protocol.get("executed_slots")) is not int):
        raise Task153ReceiptError("Task151 protocol reference is malformed")
    if receipt["run_class"] == "ENGINEERING_CANARY":
        if protocol.get("status") != "FROZEN_NOT_EXECUTED" or protocol.get("executed_slots") != 0 or protocol.get("slot") is not None:
            raise Task153ReceiptError("engineering canary cannot consume Task151 slots")
    else:
        slot = protocol.get("slot")
        if (protocol.get("status") != "ONE_PRELIMINARY_SLOT_EXECUTED"
                or protocol.get("executed_slots") != 1
                or not isinstance(slot, Mapping)
                or set(slot) != {"condition", "task_id", "seed", "slot"}
                or slot.get("condition") != model["condition"]
                or slot.get("task_id") != task["task_id"]
                or type(slot.get("seed")) is not int
                or type(slot.get("slot")) is not int
                or slot["slot"] not in {0, 1}):
            raise Task153ReceiptError("preliminary receipt lacks one exact model/task/seed/slot identity")
        if not authorization["claim_created"] or not model["model_loaded"]:
            raise Task153ReceiptError("preliminary execution requires an authorized Claim and loaded model")
        if (protocol_schedule is None
                or not any(dict(row) == dict(slot) for row in protocol_schedule)):
            raise Task153ReceiptError("preliminary slot is not in the caller-verified frozen schedule")

    if receipt["evidence_class"] == "SYNTHETIC_FIXTURE":
        if (receipt["run_class"] != "ENGINEERING_CANARY"
                or generation["source"] != "SYNTHETIC_FIXTURE"
                or model["model_loaded"] or model["gpu_used"]
                or authorization["claim_created"]):
            raise Task153ReceiptError("synthetic fixture cannot be relabelled as real execution")
    elif generation["source"] != "VLLM_PRODUCTION" or not model["model_loaded"]:
        raise Task153ReceiptError("unauthenticated observed execution requires a real loaded model producer")

    docker = receipt.get("docker")
    docker_fields = {
        "network", "privileged", "gpu_device_requests", "docker_socket_mount_present",
        "reference_mount_present", "cleanup_status", "uid", "gid", "cap_eff_hex",
        "cap_drop", "cap_add", "memory_bytes", "pids_limit", "root_free_before_bytes",
        "root_free_after_bytes", "initial_snapshot_sha256", "pytest_environment",
    }
    if (not isinstance(docker, Mapping) or set(docker) != docker_fields
            or docker.get("privileged") is not False
            or type(docker.get("gpu_device_requests")) is not int or docker["gpu_device_requests"] != 0
            or docker.get("docker_socket_mount_present") is not False
            or docker.get("reference_mount_present") is not False):
        raise Task153ReceiptError("Docker execution facts violate the CPU canary contract")
    if synthetic_adapter_selected and receipt.get("evidence_class") == "SYNTHETIC_FIXTURE":
        if (docker.get("network") != "SYNTHETIC_FIXTURE"
                or docker.get("cleanup_status") != "SYNTHETIC_ADAPTER_NO_CONTAINER"
                or docker.get("uid") is not None or docker.get("gid") is not None
                or docker.get("cap_eff_hex") != "NOT_APPLICABLE"
                or docker.get("cap_drop") != ["NOT_APPLICABLE"]
                or docker.get("cap_add") != []
                or docker.get("memory_bytes") != 0 or docker.get("pids_limit") != 0
                or docker.get("root_free_before_bytes") != 0
                or docker.get("root_free_after_bytes") != 0
                or docker.get("pytest_environment") != {
                    "mode": "FROZEN_FIXTURE", "pytest_executed": False,
                }):
            raise Task153ReceiptError("synthetic adapter facts claim a real container execution")
    else:
        if (docker.get("network") != "none"
                or docker.get("cleanup_status") != "OWNED_CONTAINER_ABSENT"
                or type(docker.get("uid")) is not int or type(docker.get("gid")) is not int
                or docker.get("cap_eff_hex") != "0x2"
                or docker.get("cap_drop") != ["ALL"] or docker.get("cap_add") != ["DAC_OVERRIDE"]
                or docker.get("memory_bytes") != 2 * 1024**3 or docker.get("pids_limit") != 256
                or type(docker.get("root_free_before_bytes")) is not int
                or type(docker.get("root_free_after_bytes")) is not int
                or docker["root_free_before_bytes"] <= 44 * 1024**3
                or docker["root_free_after_bytes"] <= 40 * 1024**3
                or not isinstance(docker.get("pytest_environment"), Mapping)):
            raise Task153ReceiptError("Docker execution facts violate the CPU canary contract")
        _require_sha(docker.get("initial_snapshot_sha256"), "initial snapshot SHA")
        probe = docker["pytest_environment"]
        if (probe.get("python") != "3.12.15"
                or probe.get("distributions") != {
                    "pytest": "8.4.1", "pluggy": "1.6.0", "iniconfig": "2.3.0",
                    "packaging": "25.0", "pygments": "2.19.2",
                }
                or not isinstance(probe.get("pytest_module"), str)
                or not probe["pytest_module"].startswith("/task132-deps/")
                or not isinstance(probe.get("sys_path"), list)
                or "/task132-deps" not in probe["sys_path"]
                or not isinstance(probe.get("metadata_paths"), Mapping)
                or set(probe["metadata_paths"]) != {
                    "pytest", "pluggy", "iniconfig", "packaging", "pygments",
                }
                or any(not isinstance(path, str) or not path.startswith("/task132-deps/")
                       for path in probe["metadata_paths"].values())):
            raise Task153ReceiptError("in-container pytest import/metadata proof is missing")

    verifier = receipt.get("verifier")
    verifier_fields = {
        "status", "phase", "reward", "raw_reward", "reward_written", "test_sha256",
        "test_count", "passed",
        "failed", "errors", "skipped", "pytest_returncode", "junit_sha256",
        "stdout_sha256", "stderr_sha256", "adapter_result_sha256",
        "reward_file_sha256", "reward_bridge_sha256",
    }
    if not isinstance(verifier, Mapping) or set(verifier) != verifier_fields:
        raise Task153ReceiptError("Verifier result fields are malformed")
    if verifier.get("status") not in VERIFIER_STATES:
        raise Task153ReceiptError("unknown Verifier terminal state")
    if verifier.get("phase") not in {None, "pristine", "reference"}:
        raise Task153ReceiptError("Verifier phase is invalid")
    if verifier["status"] == "NOT_RUN":
        if verifier.get("phase") is not None:
            raise Task153ReceiptError("NOT_RUN Verifier cannot claim an executed phase")
    elif verifier.get("phase") not in {"pristine", "reference"}:
        raise Task153ReceiptError("executed Verifier status must identify its phase")
    for key in ("test_count", "passed", "failed", "errors", "skipped"):
        if type(verifier.get(key)) is not int or verifier[key] < 0:
            raise Task153ReceiptError(f"Verifier {key} is invalid")
    if type(verifier.get("pytest_returncode")) is not int or type(verifier.get("reward_written")) is not bool:
        raise Task153ReceiptError("Verifier return code/reward-written facts are invalid")
    if verifier["status"] in NON_SCORED:
        if (verifier.get("reward") is not None
                or verifier.get("raw_reward") is not None
                or verifier["reward_written"]
                or verifier.get("reward_file_sha256") is not None
                or verifier.get("reward_bridge_sha256") is not None):
            raise Task153ReceiptError("non-scored execution status cannot contain a reward")
    elif verifier["status"] in {"VALID_NEGATIVE", "VALID_POSITIVE"}:
        expected_phase = "pristine" if verifier["status"] == "VALID_NEGATIVE" else "reference"
        if verifier["phase"] != expected_phase:
            raise Task153ReceiptError("Verifier status and phase are inconsistent")
        try:
            validate_reward_projection(
                status=verifier["status"], raw_reward=verifier.get("raw_reward"),
                reward=verifier.get("reward"), reward_written=verifier["reward_written"],
            )
        except RewardBridgeError as exc:
            raise Task153ReceiptError("raw and normalized verifier rewards disagree") from exc
        if verifier["status"] == "VALID_NEGATIVE" and (
                verifier["reward"] != 0 or not verifier["reward_written"] or verifier["test_count"] < 1
                or verifier["passed"] + verifier["failed"] != verifier["test_count"]
                or verifier["failed"] < 1 or verifier["errors"] or verifier["skipped"]
                or verifier["pytest_returncode"] != 1):
            raise Task153ReceiptError("valid negative does not reconcile with complete pytest execution")
        if verifier["status"] == "VALID_POSITIVE" and (
                verifier["reward"] != 1 or not verifier["reward_written"] or verifier["test_count"] < 1
                or verifier["passed"] != verifier["test_count"] or verifier["failed"]
                or verifier["errors"] or verifier["skipped"] or verifier["pytest_returncode"] != 0):
            raise Task153ReceiptError("valid positive does not reconcile with complete pytest execution")
        _require_sha(verifier.get("reward_file_sha256"), "Verifier reward-file SHA")
        _require_sha(verifier.get("reward_bridge_sha256"), "Verifier reward-bridge SHA")
    else:
        raise Task153ReceiptError("unsupported scored Verifier state")
    _require_sha(verifier.get("test_sha256"), "Verifier test SHA", nullable=verifier["status"] == "NOT_RUN")
    for key in ("junit_sha256", "stdout_sha256", "stderr_sha256", "adapter_result_sha256"):
        _require_sha(verifier.get(key), f"Verifier {key}", nullable=verifier["status"] == "NOT_RUN")

    capture = receipt.get("capture")
    capture_fields = {
        "status", "signing_status", "signatures_present", "observed_receipt_issued",
        "manifest_sha256", "event_log_sha256", "event_chain_tip_sha256", "request_count",
        "tool_action_count", "observation_count", "event_count",
    }
    if not isinstance(capture, Mapping) or set(capture) != capture_fields:
        raise Task153ReceiptError("Task150 capture summary fields are malformed")
    if (capture.get("signing_status") != "PRODUCTION_PROVENANCE_PENDING"
            or capture.get("signatures_present") is not False
            or capture.get("observed_receipt_issued") is not False):
        raise Task153ReceiptError("Task153 has no independent signer and cannot issue authenticated receipts")
    for key in ("request_count", "tool_action_count", "observation_count", "event_count"):
        if type(capture.get(key)) is not int or capture[key] < 0:
            raise Task153ReceiptError(f"capture {key} is invalid")
    for key in ("manifest_sha256", "event_log_sha256", "event_chain_tip_sha256"):
        _require_sha(capture.get(key), f"capture {key}", nullable=capture.get("status") != "UNSIGNED_CAPTURE_VALID")
    if capture.get("status") == "UNSIGNED_CAPTURE_VALID":
        if (capture["request_count"] != generation["request_count"]
                or capture["tool_action_count"] != 1 or capture["observation_count"] != 1
                or capture["event_count"] < 5 or verifier["status"] not in {"VALID_NEGATIVE", "VALID_POSITIVE"}):
            raise Task153ReceiptError("complete capture does not reconcile with generation/action/verifier")
    elif capture.get("status") not in {"INCOMPLETE", "NOT_RUN"}:
        raise Task153ReceiptError("unknown Task150 capture status")

    artifacts = receipt.get("artifacts")
    artifact_fields = {
        "generation_log_sha256", "action_log_sha256", "observation_sha256",
        "runtime_manifest_sha256", "event_log_sha256", "verifier_reward_bridge_sha256",
    }
    if not isinstance(artifacts, Mapping) or set(artifacts) != artifact_fields:
        raise Task153ReceiptError("artifact digest inventory is malformed")
    for key, value in artifacts.items():
        _require_sha(value, f"artifact {key}", nullable=receipt["status"] != "COMPLETE")
    if receipt["status"] == "COMPLETE":
        if (artifacts["event_log_sha256"] != capture["event_log_sha256"]
                or artifacts["verifier_reward_bridge_sha256"] != verifier["reward_bridge_sha256"]
                or capture["request_count"] != generation["request_count"]
                or verifier["test_sha256"] is None):
            raise Task153ReceiptError("receipt artifact/capture/verifier identities do not reconcile")

    limitations = receipt.get("limitations")
    if (not isinstance(limitations, list)
            or any(not isinstance(item, str) or not item.strip() for item in limitations)):
        raise Task153ReceiptError("receipt limitations must be explicit text")
    if receipt["status"] == "COMPLETE":
        if (verifier["status"] not in {"VALID_NEGATIVE", "VALID_POSITIVE"}
                or capture["status"] != "UNSIGNED_CAPTURE_VALID"
                or generation["request_count"] < 1
                or generation["response_count"] != generation["request_count"]):
            raise Task153ReceiptError("complete receipt lacks a full generation-to-verifier closeout")
    elif receipt["status"] == "NOT_RUN":
        if (generation["request_count"] != 0 or generation["response_count"] != 0
                or verifier["status"] != "NOT_RUN" or capture["status"] != "NOT_RUN"):
            raise Task153ReceiptError("NOT_RUN receipt contains execution evidence")
    return dict(receipt)


__all__ = [
    "SCHEMA", "Task153ReceiptError", "canonical_bytes", "seal_receipt",
    "sha256_bytes", "validate_receipt",
]
