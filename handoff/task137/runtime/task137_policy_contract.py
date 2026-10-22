"""Versioned V1-to-V2 semantic-policy correction contract for Task137."""

from __future__ import annotations

import copy
import hashlib
import json
import re
from typing import Any, Mapping

from task135_semantics import Task135PolicyError, validate_static_policy as validate_v1_policy


OLD_PATH_SHA256 = "0947f786662da21f668b5b33b31dd26fa4fee3caef27557f026fe99dd2a631bb"
NEW_PATH_SHA256 = "0947f786662da21f668b5553b31dd26fa4fee3caef27557f026fe99dd2a631bb"
V1_POLICY_SHA256 = "9c37b41aacac182c962523d2adca7bb2fded14747339d2d1d400ad62605f5c03"
V1_EVIDENCE_SHA256 = "817b6f2b7e3d09d48c64c8b696d8ea9cef8f6ecc6d5dd0e227c199f6337c4b8a"
SOURCE_TREE_SHA256 = "4db9fb21c31d850314d14ecc26ecc7e690cca17ae3707998d08b4f245179fb7a"
VERIFIER_SHA256 = "3d52ff12500f2b928efd07433dc85725b67f645a6609c40b2285a53a78537424"
INITIAL_STATE_SHA256 = "8dc6b1d9a2a680ff60a918b5b41a5dd7433e91d5db3ff385fd53468795a6cc70"
REFERENCE_SHA256 = "7caf15f46cd584ca3fac038b251d0125b4dfb3922a73877614fbe8573b28f56c"
VERIFIER_CASE_ID = "afd35f18ea6927770ab86076208ca48eed144d5ee8c86b08f7a2d615db4a735c"
INITIAL_CASE_ID = "48d50715c8654b19ca4770cd173134f66dfa4614c21d80ed71a1f10a2d2c6cee"
SOURCE_RECHECK_SCHEMA = "TASK137_SOURCE_HASH_RECHECK_V1"
POLICY_SCHEMA = "TASK137_INDEX135_SEMANTIC_POLICY_V2"
EVIDENCE_SCHEMA = "TASK137_STATIC_COVERAGE_EVIDENCE_V2"
CORRIGENDUM_SCHEMA = "TASK137_POLICY_CORRIGENDUM_V1"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class Task137PolicyError(ValueError):
    """Raised when the versioned source-bound policy cannot be trusted."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _deep_replace(value: Any, old: str, new: str) -> Any:
    if isinstance(value, dict):
        return {key: _deep_replace(child, old, new) for key, child in value.items()}
    if isinstance(value, list):
        return [_deep_replace(child, old, new) for child in value]
    if isinstance(value, str):
        return value.replace(old, new)
    return value


def _count(value: Any, token: str) -> int:
    if isinstance(value, dict):
        return sum(_count(child, token) for child in value.values())
    if isinstance(value, list):
        return sum(_count(child, token) for child in value)
    return value.count(token) if isinstance(value, str) else 0


def _expect_digest(value: Any, expected: str, label: str) -> None:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value) or value != expected:
        raise Task137PolicyError(f"{label} identity mismatch")


def _expected_source_difference(source_recheck: Mapping[str, Any]) -> None:
    verifier_expected = [{
        "case_id_sha256": VERIFIER_CASE_ID,
        "declared_accesses": [
            [35, "open", OLD_PATH_SHA256], [146, "exists", OLD_PATH_SHA256],
        ],
        "source_accesses": [
            [35, "open", NEW_PATH_SHA256], [146, "exists", NEW_PATH_SHA256],
        ],
    }]
    initial_expected = [{
        "case_id_sha256": INITIAL_CASE_ID,
        "declared_accesses": [[86, "exists", OLD_PATH_SHA256]],
        "source_accesses": [[86, "exists", NEW_PATH_SHA256]],
    }]
    if (source_recheck.get("schema") != SOURCE_RECHECK_SCHEMA
            or source_recheck.get("status") != "PASS"
            or source_recheck.get("source_tree_sha256") != SOURCE_TREE_SHA256
            or source_recheck.get("frozen_source_files") != {
                "verifier_sha256": VERIFIER_SHA256,
                "initial_state_sha256": INITIAL_STATE_SHA256,
                "reference_sha256": REFERENCE_SHA256,
            }
            or source_recheck.get("verifier", {}).get("differences_from_v1") != verifier_expected
            or source_recheck.get("initial_state", {}).get("differences_from_v1") != initial_expected
            or source_recheck.get("verifier", {}).get("unresolved_access_count") != 0
            or source_recheck.get("initial_state", {}).get("unresolved_access_count") != 0
            or source_recheck.get("reference", {}).get("unresolved_count") != 0
            or source_recheck.get("reference", {}).get("task_output_inventory_match") is not True
            or source_recheck.get("source_derived_correct_digest_occurrences") != {
                "verifier_accesses": 2,
                "initial_state_accesses": 1,
                "reference_file_writes": 1,
            }
            or source_recheck.get("candidate_single_path_correction", {}).get(
                "same_target_across_verifier_initial_reference") is not True
            or source_recheck.get("v1_bad_digest_occurrences") != {"policy": 10, "evidence": 5}
            or source_recheck.get("v1_to_source_only_differences", {}).get(
                "expected_single_logical_path_mismatch") is not True
            or source_recheck.get("v1_to_source_only_differences", {}).get(
                "verifier_expected_path_mismatch_exact") is not True
            or source_recheck.get("v1_to_source_only_differences", {}).get(
                "initial_state_expected_path_mismatch_exact") is not True):
        raise Task137PolicyError("independent source recheck does not prove the single declared path correction")


def validate_v2_lineage(
    *,
    policy_v1: Mapping[str, Any],
    evidence_v1: Mapping[str, Any],
    policy_v2: Mapping[str, Any],
    evidence_v2: Mapping[str, Any],
    source_recheck: Mapping[str, Any],
    policy_v1_sha256: str,
    evidence_v1_sha256: str,
    source_recheck_sha256: str,
    source_recheck_code_sha256: str,
) -> dict[str, Any]:
    """Verify source evidence, exact V1→V2 mechanical correction and lineage."""
    if policy_v1_sha256 != V1_POLICY_SHA256 or evidence_v1_sha256 != V1_EVIDENCE_SHA256:
        raise Task137PolicyError("immutable Task135 V1 file identity mismatch")
    try:
        validate_v1_policy(policy_v1, evidence_v1)
    except Task135PolicyError as exc:
        raise Task137PolicyError("Task135 V1 semantics no longer validate") from exc
    _expected_source_difference(source_recheck)
    if not SHA256_RE.fullmatch(source_recheck_sha256) or not SHA256_RE.fullmatch(source_recheck_code_sha256):
        raise Task137PolicyError("Task137 source-recheck code or evidence SHA is malformed")
    _expect_digest(source_recheck.get("corrigendum_code_sha256"), source_recheck_code_sha256,
                   "source recheck code")

    correction = {
        "schema": CORRIGENDUM_SCHEMA,
        "task135_v1_policy_sha256": V1_POLICY_SHA256,
        "task135_v1_evidence_sha256": V1_EVIDENCE_SHA256,
        "reason": "Independent source parsing found one logical absolute target path whose SHA256 binding was mistyped in Task135 V1; only its path identity is corrected.",
        "source_tree_sha256": SOURCE_TREE_SHA256,
        "verifier_sha256": VERIFIER_SHA256,
        "initial_state_sha256": INITIAL_STATE_SHA256,
        "reference_sha256": REFERENCE_SHA256,
        "testcase_id_sha256": VERIFIER_CASE_ID,
        "verifier_source_lines": [35, 146],
        "initial_state_source_line": 86,
        "old_path_sha256": OLD_PATH_SHA256,
        "corrected_path_sha256": NEW_PATH_SHA256,
        "independent_recheck_schema": SOURCE_RECHECK_SCHEMA,
        "independent_recheck_sha256": source_recheck_sha256,
        "independent_recheck_code_sha256": source_recheck_code_sha256,
        "normalization": source_recheck["path_normalization"],
        "semantic_change": False,
    }
    if policy_v2.get("schema") != POLICY_SCHEMA or evidence_v2.get("schema") != EVIDENCE_SCHEMA:
        raise Task137PolicyError("Task137 V2 schema mismatch")
    if policy_v2.get("corrigendum") != correction or evidence_v2.get("corrigendum") != correction:
        raise Task137PolicyError("V2 corrigendum metadata is missing or does not match the recheck")

    expected_policy = _deep_replace(dict(policy_v1), OLD_PATH_SHA256, NEW_PATH_SHA256)
    expected_policy["schema"] = POLICY_SCHEMA
    expected_policy["corrigendum"] = correction
    expected_evidence = _deep_replace(dict(evidence_v1), OLD_PATH_SHA256, NEW_PATH_SHA256)
    expected_evidence["schema"] = EVIDENCE_SCHEMA
    expected_evidence["corrigendum"] = correction
    if _canonical(dict(policy_v2)) != _canonical(expected_policy):
        raise Task137PolicyError("V2 policy differs beyond the declared source-path correction")
    if _canonical(dict(evidence_v2)) != _canonical(expected_evidence):
        raise Task137PolicyError("V2 evidence differs beyond the declared source-path correction")

    semantic_policy = copy.deepcopy(dict(policy_v2)); semantic_policy.pop("corrigendum")
    semantic_evidence = copy.deepcopy(dict(evidence_v2)); semantic_evidence.pop("corrigendum")
    if (_count(semantic_policy, OLD_PATH_SHA256) != 0
            or _count(semantic_evidence, OLD_PATH_SHA256) != 0
            or _count(semantic_policy, NEW_PATH_SHA256) != 10
            or _count(semantic_evidence, NEW_PATH_SHA256) != 5):
        raise Task137PolicyError("V2 semantic payload path-hash occurrence inventory is invalid")

    reference_source = source_recheck.get("reference", {})
    expected_reference_files = set(policy_v2["reference"].get("created_file_path_sha256", []))
    expected_reference_dirs = set(policy_v2["reference"].get("created_directory_path_sha256", []))
    if (not expected_reference_files or not expected_reference_dirs
            or set(reference_source.get("file_write_path_sha256", [])) != expected_reference_files
            or set(reference_source.get("directory_write_path_sha256", [])) != expected_reference_dirs
            or reference_source.get("file_write_inventory_match") is not True
            or reference_source.get("directory_write_inventory_match") is not True):
        raise Task137PolicyError("independent source recheck does not bind the complete Reference task-output inventory")

    verifier_cases_v1 = {item["case_id_sha256"]: item for item in policy_v1["verifier"]["cases"]}
    verifier_cases_v2 = {item["case_id_sha256"]: item for item in policy_v2["verifier"]["cases"]}
    initial_cases_v1 = {item["case_id_sha256"]: item for item in policy_v1["initial_state"]["cases"]}
    initial_cases_v2 = {item["case_id_sha256"]: item for item in policy_v2["initial_state"]["cases"]}
    if len(verifier_cases_v1) != 5 or set(verifier_cases_v1) != set(verifier_cases_v2):
        raise Task137PolicyError("V2 changed the five frozen Verifier testcase identities")
    if len(initial_cases_v1) != 5 or set(initial_cases_v1) != set(initial_cases_v2):
        raise Task137PolicyError("V2 changed the five frozen initial-state testcase identities")
    for case_id, case in verifier_cases_v1.items():
        corrected = verifier_cases_v2[case_id]
        expected = _deep_replace(case, OLD_PATH_SHA256, NEW_PATH_SHA256)
        if corrected != expected:
            raise Task137PolicyError("V2 changed Verifier assertions or Pristine semantics")
        if any(item.get("exception_type") == "FileNotFoundError"
               for item in corrected.get("allowed_failure_modes", [])):
            raise Task137PolicyError("FileNotFoundError must remain disallowed as a Pristine score")
    for case_id, case in initial_cases_v1.items():
        if initial_cases_v2[case_id] != _deep_replace(case, OLD_PATH_SHA256, NEW_PATH_SHA256):
            raise Task137PolicyError("V2 changed initial-state assertions or preconditions")
    if (policy_v2["reference"].get("sha256") != REFERENCE_SHA256
            or evidence_v2["reference"].get("sha256") != REFERENCE_SHA256):
        raise Task137PolicyError("frozen Reference identity changed in V2")
    if policy_v2["reference"] != _deep_replace(policy_v1["reference"], OLD_PATH_SHA256, NEW_PATH_SHA256):
        raise Task137PolicyError("Reference behavior/inventory changed beyond the path correction")
    return {
        "status": "PASS",
        "v1_policy_sha256": V1_POLICY_SHA256,
        "v1_evidence_sha256": V1_EVIDENCE_SHA256,
        "v2_schema": POLICY_SCHEMA,
        "corrected_digest": NEW_PATH_SHA256,
        "verifier_case_count": len(verifier_cases_v2),
        "initial_state_case_count": len(initial_cases_v2),
        "semantics_changed": False,
        "fnf_allowed": False,
    }
