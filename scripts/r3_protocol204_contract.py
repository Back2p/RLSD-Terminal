"""Fail-closed Protocol204 authorization and one-shot claim primitives."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
R3_ROOT = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002")
STATUS_ROOT = R3_ROOT / "status_protocol204_20261008"
TRAIN_ROOT = R3_ROOT / "runs/sft_protocol204_selected19_seed17_3epoch"
ENDPOINT_ROOT = R3_ROOT / "runs/endpoint_sft_protocol204_u15_seed17_eval40"
TRAIN_JOB = "r3_sft_protocol204_training_seed17"
ENDPOINT_JOB = "r3_sft_protocol204_endpoint_seed17"
# The pinned supervisor accepts only this session namespace. Job IDs remain P204.
TRAIN_SESSION = "r3_sft_protocol197_protocol204_training_seed17"
ENDPOINT_SESSION = "r3_sft_protocol197_protocol204_endpoint_seed17"
EXPECTED_HOST = "lh4090-node031"
DISK_GUARD_BYTES = 1_100_000_000_000
DISK_RESERVE_BYTES = 50_000_000_000
P204_SCOPE = "one fresh selected19 U15 training then one frozen paired40 endpoint"


def sha_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return sha_bytes(raw)


def read_json(path: Path) -> dict[str, Any]:
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"Protocol204 expected regular JSON file: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RuntimeError(f"Protocol204 expected JSON object: {path}")
    return value


def write_new_json(path: Path, payload: dict[str, Any], *, mode: int = 0o600) -> str:
    """Create one exclusive JSON record and fsync both file and directory."""
    path = Path(path)
    parent = path.parent
    if parent.is_symlink() or not parent.is_dir():
        raise RuntimeError(f"Protocol204 evidence parent must already be a real directory: {parent}")
    cursor = parent
    while cursor != cursor.parent:
        if cursor.is_symlink():
            raise RuntimeError(f"Protocol204 evidence path traverses a symlink: {cursor}")
        cursor = cursor.parent
    raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, mode)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    dir_fd = os.open(parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return sha_file(path)


def exact_object(observed: Any, expected: dict[str, Any], *, label: str) -> dict[str, Any]:
    if not isinstance(observed, dict) or set(observed) != set(expected) or observed != expected:
        raise RuntimeError(f"Protocol204 {label} does not match its exact frozen contract")
    return observed


def authorization_payload(
    *,
    review_sha256: str,
    protocol_sha256: str,
    execution_binding_sha256: str,
    source_bindings: dict[str, str],
    input_bindings: dict[str, str],
    gate_bindings: dict[str, str],
) -> dict[str, Any]:
    return {
        "status": "R3_PROTOCOL204_MODEL_CALL_AUTHORIZED",
        "protocol": "Protocol204",
        "scope": P204_SCOPE,
        "review_authorization_sha256": review_sha256,
        "protocol_sha256": protocol_sha256,
        "execution_binding_sha256": execution_binding_sha256,
        "source_bindings": dict(sorted(source_bindings.items())),
        "input_bindings": dict(sorted(input_bindings.items())),
        "gate_bindings": dict(sorted(gate_bindings.items())),
        "dispatch_budget": {"training": 1, "endpoint": 1},
        "one_shot": {"no_retry_or_resume": True, "claim_before_child": True},
        "forbidden": [
            "resume", "retry", "second training dispatch", "extra seed", "R4",
            "blind evaluation", "Terminal-Bench", "cleanup", "other training",
        ],
    }


def validate_authorization(authorization: Any, *, expected: dict[str, Any]) -> dict[str, Any]:
    return exact_object(authorization, expected, label="machine authorization")


def validate_binding(binding: Any, *, expected: dict[str, Any]) -> dict[str, Any]:
    return exact_object(binding, expected, label="execution binding")


def build_claim(
    *,
    stage: str,
    job_id: str,
    session_name: str,
    argv: list[str],
    cwd: str,
    environment: dict[str, str],
    claim_path: Path,
    log_path: Path,
    dispatch_path: Path,
    authorization_sha256: str,
    execution_binding_sha256: str,
    supervisor_sha256: str,
    fresh_host_audit: dict[str, Any],
) -> dict[str, Any]:
    expected = {
        "training": (TRAIN_JOB, TRAIN_SESSION),
        "endpoint": (ENDPOINT_JOB, ENDPOINT_SESSION),
    }
    if stage not in expected or expected[stage] != (job_id, session_name):
        raise RuntimeError("Protocol204 claim uses an unknown stage/job/session identity")
    if not argv or not all(isinstance(arg, str) for arg in argv):
        raise RuntimeError("Protocol204 claim argv must be an exact nonempty string list")
    if not environment or not all(
        isinstance(key, str) and isinstance(value, str) for key, value in environment.items()
    ):
        raise RuntimeError("Protocol204 claim environment must be exact strings")
    return {
        "status": "R3_JOB_DISPATCH_CLAIMED",
        "protocol": "Protocol204",
        "stage": stage,
        "job_id": job_id,
        "session_name": session_name,
        "argv": list(argv),
        "cwd": cwd,
        "environment": dict(environment),
        "environment_sha256": canonical_sha(environment),
        "claim_path": str(claim_path),
        "stdout_stderr_log": str(log_path),
        "dispatch_result_path": str(dispatch_path),
        "authorization_sha256": authorization_sha256,
        "execution_binding_sha256": execution_binding_sha256,
        "supervisor_sha256": supervisor_sha256,
        "fresh_host_audit": fresh_host_audit,
        "retry_permitted": False,
        "resume_permitted": False,
    }


def validate_claim(claim: Any, *, stage: str, expected: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(claim, dict) or claim != expected:
        raise RuntimeError(f"Protocol204 {stage} claim is missing, altered, or out of scope")
    if claim.get("protocol") != "Protocol204" or claim.get("stage") != stage:
        raise RuntimeError("Protocol204 claim protocol/stage mismatch")
    if claim.get("retry_permitted") is not False or claim.get("resume_permitted") is not False:
        raise RuntimeError("Protocol204 claim permits retry or resume")
    if canonical_sha(claim.get("environment")) != claim.get("environment_sha256"):
        raise RuntimeError("Protocol204 claim environment digest mismatch")
    return claim
