"""Strict host boundary for Task132's string-valued verifier reward.

Task132 is frozen and emits the exact JSON strings ``"0"`` / ``"1"``.
This module is the single conversion point for Task152/153: it reclassifies
the persisted pytest evidence with the frozen Task132 contract, checks the
adapter and reward-file bytes against that result, and only then projects an
integer reward for host APIs.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Mapping, Sequence

from handoff.task132.runtime.task132_verifier_contract import (
    FROZEN_CASE_ID_SHA256,
    FROZEN_NEGATIVE_ABSENCE_ALLOWLIST,
    FROZEN_TEST_SHA256,
    VerifierContractError,
    classify_result,
)


BRIDGE_SCHEMA = "TASK154_VERIFIER_REWARD_BRIDGE_V1"
ADAPTER_SCHEMA = "TASK132_VERIFIER_ADAPTER_RESULT_V1"
EXPECTED_PYTHON = "3.12.15"
EXPECTED_DISTRIBUTIONS = {
    "pytest": "8.4.1", "pluggy": "1.6.0", "iniconfig": "2.3.0",
    "packaging": "25.0", "pygments": "2.19.2",
}
EXPECTED_CASE_ID = "f592bd63-frozen-verifier"
HEX64 = re.compile(r"^[0-9a-f]{64}$")


class RewardBridgeError(ValueError):
    """Raised when frozen adapter, pytest evidence, and reward file disagree."""


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _require_sha(value: Any, field: str) -> str:
    if not isinstance(value, str) or not HEX64.fullmatch(value):
        raise RewardBridgeError(f"{field} must be a lowercase SHA256")
    return value


def _read_json(raw: bytes, label: str) -> Any:
    if not isinstance(raw, bytes):
        raise RewardBridgeError(f"{label} must be supplied as original bytes")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RewardBridgeError(f"{label} is not valid UTF-8 JSON") from exc


def _reward_for_status(status: Any, raw_reward: Any) -> int:
    if not isinstance(status, str) or status not in {"VALID_NEGATIVE", "VALID_POSITIVE"}:
        raise RewardBridgeError("only scored Task132 statuses can carry a reward")
    if type(raw_reward) is not str or raw_reward not in {"0", "1"}:
        raise RewardBridgeError("frozen adapter reward must be exactly the string '0' or '1'")
    expected = {"VALID_NEGATIVE": "0", "VALID_POSITIVE": "1"}[status]
    if raw_reward != expected:
        raise RewardBridgeError("Verifier status and raw reward string disagree")
    # Conversion occurs only after exact string and status validation.
    return 0 if raw_reward == "0" else 1


def validate_reward_projection(
    *, status: Any, raw_reward: Any, reward: Any, reward_written: Any,
) -> int:
    """Validate an already-normalized projection without converting it again."""
    expected = _reward_for_status(status, raw_reward)
    if type(reward) is not int or reward != expected:
        raise RewardBridgeError("normalized integer reward differs from frozen raw reward")
    if reward_written is not True:
        raise RewardBridgeError("scored verifier result is not backed by a written reward file")
    return expected


def _int_field(value: Any, field: str) -> int:
    if type(value) is not int or value < 0:
        raise RewardBridgeError(f"{field} must be a nonnegative integer")
    return value


def normalize_adapter_evidence(
    *,
    adapter_result_raw: bytes,
    reward_file_raw: bytes,
    junit_raw: bytes,
    stdout_raw: bytes,
    stderr_raw: bytes,
    pytest_returncode_raw: bytes,
    expected_test_sha256: str = FROZEN_TEST_SHA256,
    expected_case_id_sha256: Sequence[str] = tuple(sorted(FROZEN_CASE_ID_SHA256)),
    negative_absence_allowlist: Mapping[str, str] = FROZEN_NEGATIVE_ABSENCE_ALLOWLIST,
    expected_count: int = 4,
) -> dict[str, Any]:
    """Recompute and normalize one persisted Task132 adapter result.

    Inputs are the original file bytes, not regenerated JSON or text. The
    Task132 production classifier is authoritative for the phase semantics;
    this function requires its output to agree byte-for-byte by digest and
    structurally with the adapter receipt before deriving an integer reward.
    """
    adapter = _read_json(adapter_result_raw, "Task132 adapter result")
    if not isinstance(adapter, Mapping) or adapter.get("schema") != ADAPTER_SCHEMA:
        raise RewardBridgeError("Task132 adapter schema identity mismatch")
    if (adapter.get("mode") != "production"
            or adapter.get("case_id") != EXPECTED_CASE_ID
            or adapter.get("python") != EXPECTED_PYTHON
            or adapter.get("distributions") != EXPECTED_DISTRIBUTIONS
            or adapter.get("pytest_plugin_autoload") is not False
            or type(adapter.get("network_downloads")) is not int
            or adapter.get("network_downloads") != 0
            or adapter.get("fault_injection") is not None):
        raise RewardBridgeError("Task132 adapter runtime/source identity is invalid")

    phase = adapter.get("phase")
    if not isinstance(phase, str) or phase not in {"pristine", "reference"}:
        raise RewardBridgeError("Task132 adapter phase is invalid")
    if adapter.get("test_sha256") != expected_test_sha256:
        raise RewardBridgeError("Task132 frozen test source SHA256 mismatch")
    if adapter.get("junit_present") is not True:
        raise RewardBridgeError("Task132 adapter does not record a JUnit result")

    command = adapter.get("command")
    if (not isinstance(command, list) or len(command) != 7
            or not isinstance(command[0], str)
            or command[0].rsplit("/", 1)[-1] not in {"python", "python3"}
            or command[1:] != [
                "-S", "-m", "pytest", "/tests/test_final_state.py", "-v",
                "--junitxml=/evidence/verifier.junit.xml",
            ]
            or adapter.get("cwd") != "/home/user"):
        raise RewardBridgeError("Task132 pytest command identity is invalid")

    junit_sha = sha256_bytes(junit_raw)
    stdout_sha = sha256_bytes(stdout_raw)
    stderr_sha = sha256_bytes(stderr_raw)
    adapter_sha = sha256_bytes(adapter_result_raw)
    reward_file_sha = sha256_bytes(reward_file_raw)
    if adapter.get("junit_sha256") != junit_sha:
        raise RewardBridgeError("Task132 JUnit digest differs from the persisted XML")
    if adapter.get("stdout_sha256") != stdout_sha or adapter.get("stderr_sha256") != stderr_sha:
        raise RewardBridgeError("Task132 console digest differs from persisted pytest output")

    rc_map = {b"0\n": 0, b"1\n": 1}
    if pytest_returncode_raw not in rc_map:
        raise RewardBridgeError("pytest return-code file is missing or noncanonical")
    pytest_returncode = rc_map[pytest_returncode_raw]
    if (type(adapter.get("pytest_returncode")) is not int
            or adapter["pytest_returncode"] != pytest_returncode):
        raise RewardBridgeError("Task132 adapter and pytest return codes disagree")

    try:
        junit_text = junit_raw.decode("utf-8")
        stdout_text = stdout_raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise RewardBridgeError("pytest XML/console evidence is not valid UTF-8") from exc
    try:
        classification = classify_result(
            junit_xml=junit_text,
            returncode=pytest_returncode,
            stdout=stdout_text,
            phase=phase,
            expected_case_id_sha256=expected_case_id_sha256,
            negative_absence_allowlist=negative_absence_allowlist,
            expected_count=expected_count,
        )
    except VerifierContractError as exc:
        raise RewardBridgeError("frozen Task132 classifier could not consume persisted evidence") from exc
    if classification != adapter.get("classification"):
        raise RewardBridgeError("recomputed frozen classification differs from adapter receipt")
    status = classification.get("status")
    raw_reward = adapter.get("reward")
    if (adapter.get("status") != status
            or classification.get("reward") != raw_reward
            or adapter.get("reward_written") is not True):
        raise RewardBridgeError("Task132 status, classification, and reward-written facts disagree")
    normalized_reward = _reward_for_status(status, raw_reward)
    if reward_file_raw != raw_reward.encode("ascii") + b"\n":
        raise RewardBridgeError("reward file bytes do not exactly match the frozen adapter string")

    junit = classification.get("junit")
    if not isinstance(junit, Mapping):
        raise RewardBridgeError("recomputed JUnit classification is missing")
    cases = junit.get("case_id_sha256")
    expected_cases = sorted(expected_case_id_sha256)
    if (junit.get("tests") != expected_count
            or junit.get("unique_testcases") != expected_count
            or junit.get("identity_complete") is not True
            or cases != expected_cases):
        raise RewardBridgeError("recomputed pytest testcase identity/count is incomplete")

    result = {
        "schema": BRIDGE_SCHEMA,
        "status": status,
        "phase": phase,
        "raw_reward": raw_reward,
        "normalized_reward": normalized_reward,
        "reward_written": True,
        "test_sha256": expected_test_sha256,
        "case_id_sha256": expected_cases,
        "test_count": expected_count,
        "passed": _int_field(junit.get("passed"), "JUnit passed"),
        "failed": _int_field(junit.get("failures"), "JUnit failures"),
        "errors": _int_field(junit.get("errors"), "JUnit errors"),
        "skipped": _int_field(junit.get("skipped"), "JUnit skipped"),
        "pytest_returncode": pytest_returncode,
        "junit_sha256": junit_sha,
        "stdout_sha256": stdout_sha,
        "stderr_sha256": stderr_sha,
        "adapter_result_sha256": adapter_sha,
        "reward_file_sha256": reward_file_sha,
        "python": EXPECTED_PYTHON,
        "distributions": dict(EXPECTED_DISTRIBUTIONS),
    }
    validate_reward_bridge_record(
        result, expected_test_sha256=expected_test_sha256,
        expected_case_id_sha256=expected_case_id_sha256,
        expected_count=expected_count,
    )
    return result


def validate_reward_bridge_record(
    value: Any, *, expected_test_sha256: str = FROZEN_TEST_SHA256,
    expected_case_id_sha256: Sequence[str] = tuple(sorted(FROZEN_CASE_ID_SHA256)),
    expected_count: int = 4,
) -> dict[str, Any]:
    fields = {
        "schema", "status", "phase", "raw_reward", "normalized_reward",
        "reward_written", "test_sha256", "case_id_sha256", "test_count",
        "passed", "failed", "errors", "skipped", "pytest_returncode",
        "junit_sha256", "stdout_sha256", "stderr_sha256",
        "adapter_result_sha256", "reward_file_sha256", "python", "distributions",
    }
    if not isinstance(value, Mapping) or set(value) != fields:
        raise RewardBridgeError("normalized reward bridge fields are not exact")
    record = dict(value)
    if record["schema"] != BRIDGE_SCHEMA:
        raise RewardBridgeError("unsupported reward bridge schema")
    if not isinstance(record["phase"], str) or record["phase"] not in {"pristine", "reference"}:
        raise RewardBridgeError("reward bridge phase is invalid")
    if record["test_sha256"] != expected_test_sha256:
        raise RewardBridgeError("reward bridge does not identify its bound verifier test")
    if (record["case_id_sha256"] != sorted(expected_case_id_sha256)
            or record["test_count"] != expected_count
            or record["python"] != EXPECTED_PYTHON
            or record["distributions"] != EXPECTED_DISTRIBUTIONS):
        raise RewardBridgeError("reward bridge source/test inventory is invalid")
    for field in ("test_count", "passed", "failed", "errors", "skipped"):
        _int_field(record[field], field)
    if type(record["pytest_returncode"]) is not int or record["reward_written"] is not True:
        raise RewardBridgeError("reward bridge return-code or reward-written fact is invalid")
    validate_reward_projection(
        status=record["status"], raw_reward=record["raw_reward"],
        reward=record["normalized_reward"], reward_written=record["reward_written"],
    )
    if record["status"] == "VALID_NEGATIVE":
        if (record["phase"] != "pristine" or record["test_count"] != 4
                or record["passed"] != 0 or record["failed"] != 4
                or record["errors"] != 0 or record["skipped"] != 0
                or record["pytest_returncode"] != 1):
            raise RewardBridgeError("negative result does not match the complete pristine contract")
    elif (record["phase"] != "reference"
          or record["passed"] != 4 or record["failed"] != 0
          or record["errors"] != 0 or record["skipped"] != 0
          or record["pytest_returncode"] != 0):
        raise RewardBridgeError("positive result does not match complete pytest execution")
    for field in (
        "junit_sha256", "stdout_sha256", "stderr_sha256",
        "adapter_result_sha256", "reward_file_sha256",
    ):
        _require_sha(record[field], field)
    return record


def reconcile_reward_bridge_files(
    record: Any, *, adapter_result_raw: bytes, reward_file_raw: bytes,
    junit_raw: bytes | None = None, stdout_raw: bytes | None = None,
    stderr_raw: bytes | None = None, pytest_returncode_raw: bytes | None = None,
    expected_test_sha256: str = FROZEN_TEST_SHA256,
    expected_case_id_sha256: Sequence[str] = tuple(sorted(FROZEN_CASE_ID_SHA256)),
    expected_count: int = 4,
) -> dict[str, Any]:
    """Check the persisted bridge against the original adapter/reward bytes."""
    checked = validate_reward_bridge_record(
        record, expected_test_sha256=expected_test_sha256,
        expected_case_id_sha256=expected_case_id_sha256,
        expected_count=expected_count,
    )
    if sha256_bytes(adapter_result_raw) != checked["adapter_result_sha256"]:
        raise RewardBridgeError("bridge adapter-result SHA does not match original bytes")
    if sha256_bytes(reward_file_raw) != checked["reward_file_sha256"]:
        raise RewardBridgeError("bridge reward-file SHA does not match original bytes")
    if reward_file_raw != checked["raw_reward"].encode("ascii") + b"\n":
        raise RewardBridgeError("bridge raw reward does not match original reward-file bytes")
    optional_evidence = (junit_raw, stdout_raw, stderr_raw, pytest_returncode_raw)
    if any(value is not None for value in optional_evidence):
        if any(value is None for value in optional_evidence):
            raise RewardBridgeError("bridge reconciliation requires the complete pytest evidence set")
        recomputed = normalize_adapter_evidence(
            adapter_result_raw=adapter_result_raw,
            reward_file_raw=reward_file_raw,
            junit_raw=junit_raw,  # type: ignore[arg-type]
            stdout_raw=stdout_raw,  # type: ignore[arg-type]
            stderr_raw=stderr_raw,  # type: ignore[arg-type]
            pytest_returncode_raw=pytest_returncode_raw,  # type: ignore[arg-type]
            expected_test_sha256=expected_test_sha256,
            expected_case_id_sha256=expected_case_id_sha256,
            expected_count=expected_count,
        )
        if recomputed != checked:
            raise RewardBridgeError("normalized bridge differs from revalidated original pytest evidence")
        return recomputed
    return checked


def receipt_verifier_fields(
    record: Any, *, reward_bridge_sha256: str,
    expected_test_sha256: str = FROZEN_TEST_SHA256,
    expected_case_id_sha256: Sequence[str] = tuple(sorted(FROZEN_CASE_ID_SHA256)),
    expected_count: int = 4,
) -> dict[str, Any]:
    """Build the exact numeric/raw/hash projection shared by Task153 receipts."""
    checked = validate_reward_bridge_record(
        record, expected_test_sha256=expected_test_sha256,
        expected_case_id_sha256=expected_case_id_sha256,
        expected_count=expected_count,
    )
    _require_sha(reward_bridge_sha256, "reward bridge SHA256")
    return {
        "status": checked["status"],
        "phase": checked["phase"],
        "reward": checked["normalized_reward"],
        "raw_reward": checked["raw_reward"],
        "reward_written": checked["reward_written"],
        "test_sha256": checked["test_sha256"],
        "test_count": checked["test_count"],
        "passed": checked["passed"],
        "failed": checked["failed"],
        "errors": checked["errors"],
        "skipped": checked["skipped"],
        "pytest_returncode": checked["pytest_returncode"],
        "junit_sha256": checked["junit_sha256"],
        "stdout_sha256": checked["stdout_sha256"],
        "stderr_sha256": checked["stderr_sha256"],
        "adapter_result_sha256": checked["adapter_result_sha256"],
        "reward_file_sha256": checked["reward_file_sha256"],
        "reward_bridge_sha256": reward_bridge_sha256,
    }


def canonical_bridge_bytes(
    record: Any, *, expected_test_sha256: str = FROZEN_TEST_SHA256,
    expected_case_id_sha256: Sequence[str] = tuple(sorted(FROZEN_CASE_ID_SHA256)),
    expected_count: int = 4,
) -> bytes:
    checked = validate_reward_bridge_record(
        record, expected_test_sha256=expected_test_sha256,
        expected_case_id_sha256=expected_case_id_sha256,
        expected_count=expected_count,
    )
    return json.dumps(checked, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8") + b"\n"


__all__ = [
    "BRIDGE_SCHEMA", "RewardBridgeError", "canonical_bridge_bytes",
    "normalize_adapter_evidence", "receipt_verifier_fields",
    "reconcile_reward_bridge_files", "sha256_bytes",
    "validate_reward_bridge_record", "validate_reward_projection",
]
