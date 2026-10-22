"""Source-derived semantic contract for Task122 index133.

This module never runs a frozen test or Reference. It derives and checks a
strict allowlist from the frozen source AST and binds every accepted negative
to one exact testcase, source call, path digest, and (for assertions) AST node.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Mapping

import task137_semantics as semantics
from task137_policy import (assertion_inventory, source_span_digest_status,
                            testcase_function_inventory)


SCHEMA = "TASK141_INDEX133_SEMANTIC_POLICY_V1"
TASK_ID = "task_000000_b4502202"
ORDERED_INDEX = 133
EXPECTED_CASES = {
    "test_venv_contains_expected_subdirs_and_files": ("ASSERTION", 68, "is_dir"),
    "test_pyvenv_cfg_looks_sane": ("MISSING_OUTPUT_READ", 83, "read_text"),
    "test_docs_directory_still_exists": ("PASS", 48, "is_dir"),
    "test_permissions_reasonable": ("ASSERTION", 129, "os.access"),
    "test_status_file_exists": ("ASSERTION", 92, "is_file"),
    "test_status_file_has_exact_content": ("MISSING_OUTPUT_HELPER_READ", 39, "read_bytes"),
    "test_venv_directory_created": ("ASSERTION", 55, "is_dir"),
}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class Task141PolicyError(ValueError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _without_runtime_versioned_spans(value: Mapping[str, Any]) -> dict[str, Any]:
    """Drop only function-span AST hashes, which differ between Python 3.10/3.12.

    Frozen source bytes, testcase IDs, assertions, call sites, paths, and
    Reference writes remain compared exactly.
    """
    result = json.loads(json.dumps(value))
    for case in result.get("verifier", {}).get("cases", []):
        case.pop("source_span_sha256", None)
    return result


def validate_policy_structure(policy: Mapping[str, Any], evidence: Mapping[str, Any],
                              config: Mapping[str, Any]) -> None:
    """Check the frozen policy shape without weakening exact source binding."""
    task = policy.get("task")
    verifier = policy.get("verifier")
    initial = policy.get("initial_state")
    reference = policy.get("reference")
    semantic = config.get("semantic_audit", {})
    if (policy.get("schema") != SCHEMA or not isinstance(task, Mapping)
            or not isinstance(verifier, Mapping) or not isinstance(initial, Mapping)
            or not isinstance(reference, Mapping)):
        raise Task141PolicyError("Task141 policy schema or sections are malformed")
    if (task.get("task_id") != TASK_ID or task.get("ordered_index") != ORDERED_INDEX
            or task.get("original_role") != "PRIMARY"
            or task.get("source_tree_sha256") != config.get("source", {}).get("tree_sha256")
            or task.get("task122_manifest_sha256") != config.get("source", {}).get("task122_manifest_sha256")):
        raise Task141PolicyError("Task141 policy task/source identity differs from the frozen config")
    for label, section, expected in (
        ("Verifier", verifier, config.get("verifier", {})),
        ("initial-state", initial, config.get("initial_state", {})),
        ("Reference", reference, config.get("reference", {})),
    ):
        if section.get("sha256") != expected.get("sha256"):
            raise Task141PolicyError(f"Task141 {label} source identity differs from config")
    cases = verifier.get("cases")
    ids = verifier.get("case_id_sha256")
    if (verifier.get("case_count") != 7 or not isinstance(cases, list) or len(cases) != 7
            or any(not isinstance(item, Mapping) for item in cases)
            or not isinstance(ids, list) or len(ids) != 7
            or any(not isinstance(item, str) or not SHA256_RE.fullmatch(item) for item in ids)
            or len(set(ids)) != 7
            or sorted(item.get("case_id_sha256") for item in cases) != sorted(ids)
            or sorted(ids) != sorted(config["verifier"]["expected_case_id_sha256"])):
        raise Task141PolicyError("Task141 frozen Verifier case set is incomplete or duplicated")
    seen_functions: set[str] = set()
    output_files = reference.get("created_file_path_sha256")
    output_dirs = reference.get("created_directory_path_sha256")
    if (not isinstance(output_files, list) or len(output_files) != 4
            or any(not isinstance(item, str) or not SHA256_RE.fullmatch(item) for item in output_files)
            or len(set(output_files)) != 4 or not isinstance(output_dirs, list)
            or any(not isinstance(item, str) or not SHA256_RE.fullmatch(item) for item in output_dirs)
            or len(output_dirs) != 2 or len(set(output_dirs)) != 2):
        raise Task141PolicyError("Task141 Reference output inventory is incomplete")
    output_set = set(output_files + output_dirs)
    required_initial_dirs = set(initial.get("required_present_directory_path_sha256", []))
    if any(not isinstance(item, str) or len(item) != 64 for item in output_set | required_initial_dirs):
        raise Task141PolicyError("Task141 path identity inventory contains malformed digests")
    for case in cases:
        function = case.get("test_function")
        case_id = case.get("case_id_sha256")
        if function not in EXPECTED_CASES or function in seen_functions:
            raise Task141PolicyError("Task141 policy has an unknown or duplicate testcase function")
        seen_functions.add(function)
        if (case_id not in ids or not isinstance(case.get("source_span_sha256"), str)
                or not SHA256_RE.fullmatch(case["source_span_sha256"])
                or case.get("task_output_path_sha256") != sorted(output_set)
                or not isinstance(case.get("assertion_sites"), list)
                or not isinstance(case.get("file_accesses"), list)
                or not isinstance(case.get("allowed_failure_modes"), list)
                or any(not isinstance(site, Mapping) for site in case["file_accesses"])
                or any(not isinstance(site, Mapping) for site in case["assertion_sites"])
                or any(not isinstance(mode, Mapping) for mode in case["allowed_failure_modes"])):
            raise Task141PolicyError("Task141 testcase source binding is malformed")
        semantic_kind, line, operation = EXPECTED_CASES[function]
        expected_outcome = "PASS" if semantic_kind == "PASS" else "TASK_NEGATIVE"
        if case.get("pristine_expectation") != expected_outcome:
            raise Task141PolicyError("Task141 testcase Pristine expectation differs from frozen semantics")
        matches = [site for site in case["file_accesses"]
                   if site.get("line") == line and site.get("operation") == operation]
        if len(matches) != 1:
            raise Task141PolicyError("Task141 allowed testcase access is not uniquely bound")
        site = matches[0]
        expected_path_set = required_initial_dirs if semantic_kind == "PASS" else output_set
        if (site.get("path_sha256") not in expected_path_set
                or site.get("function") not in {function, "read_bytes"}
                or not isinstance(site.get("call_sha256"), str)
                or not SHA256_RE.fullmatch(site["call_sha256"])
                or site.get("operation") != operation
                or site.get("line") != line):
            raise Task141PolicyError("Task141 testcase access is not bound to its frozen initial/output path")
        modes = case["allowed_failure_modes"]
        if semantic_kind == "PASS":
            if modes or site.get("path_sha256") not in required_initial_dirs:
                raise Task141PolicyError("Task141 passing testcase unexpectedly allows failures")
            continue
        if len(modes) != 1:
            raise Task141PolicyError("Task141 negative testcase must allow exactly one failure site")
        mode = modes[0]
        if semantic_kind == "ASSERTION":
            assertion_sites = {item.get("line"): item.get("sha256")
                               for item in case["assertion_sites"]}
            if (mode.get("exception_type") != "AssertionError" or mode.get("line") != line
                    or mode.get("assertion_sha256") != assertion_sites.get(line)
                    or not isinstance(mode.get("assertion_sha256"), str)
                    or not SHA256_RE.fullmatch(mode["assertion_sha256"])
                    or mode.get("trigger_path_sha256") != site.get("path_sha256")
                    or mode.get("access_operation") != operation
                    or mode.get("access_function") != site.get("function")
                    or mode.get("access_call_sha256") != site.get("call_sha256")):
                raise Task141PolicyError("Task141 AssertionError allowance is not exact-source bound")
        else:
            if (mode.get("exception_type") != "FileNotFoundError"
                    or mode.get("frame_line") != line
                    or mode.get("frame_function") != (function if semantic_kind == "MISSING_OUTPUT_READ" else "read_bytes")
                    or mode.get("access_operation") != operation
                    or mode.get("access_function") != site.get("function")
                    or mode.get("access_call_sha256") != site.get("call_sha256")
                    or mode.get("trigger_path_sha256") != site.get("path_sha256")):
                raise Task141PolicyError("Task141 FileNotFoundError allowance is not exact-source bound")
    if seen_functions != set(EXPECTED_CASES):
        raise Task141PolicyError("Task141 policy omits a reviewed testcase")
    initial_cases = initial.get("cases")
    initial_ids = initial.get("case_id_sha256")
    if (initial.get("case_count") != 4 or not isinstance(initial_cases, list)
            or len(initial_cases) != 4 or not isinstance(initial_ids, list)
            or any(not isinstance(item, Mapping) for item in initial_cases)
            or any(not isinstance(item, str) or not SHA256_RE.fullmatch(item) for item in initial_ids)
            or len(initial_ids) != 4 or len(set(initial_ids)) != 4
            or sorted(item.get("case_id_sha256") for item in initial_cases) != sorted(initial_ids)
            or sorted(initial_ids) != sorted(config["initial_state"]["expected_case_id_sha256"])):
        raise Task141PolicyError("Task141 initial-state testcase set is incomplete")
    for case in initial_cases:
        if (not isinstance(case.get("assertion_sites"), list)
                or not isinstance(case.get("file_accesses"), list)
                or any(not isinstance(site, Mapping) for site in case["assertion_sites"])
                or any(not isinstance(site, Mapping) for site in case["file_accesses"])):
            raise Task141PolicyError("Task141 initial-state source inventory is malformed")
    absent_files = initial.get("expected_absent_file_path_sha256")
    absent_dirs = initial.get("expected_absent_directory_path_sha256")
    required_dirs = initial.get("required_present_directory_path_sha256")
    if (not isinstance(absent_files, list) or not isinstance(absent_dirs, list)
            or not isinstance(required_dirs, list)
            or any(not isinstance(item, str) or not SHA256_RE.fullmatch(item)
                   for item in absent_files + absent_dirs + required_dirs)
            or set(output_files) != set(absent_files)
            or set(output_dirs) != set(absent_dirs)
            or required_dirs != [initial.get("policy_directory_path_sha256")]
            or initial.get("policy_directory_path_sha256") not in required_dirs
            or initial.get("policy_directory_valid_states") != ["PRESENT_WITHOUT_REFERENCE_ARTIFACTS"]):
        raise Task141PolicyError("Task141 initial-state path contract is incomplete")
    expected_access_count = sum(len(case["file_accesses"]) for case in cases)
    expected_initial_access_count = sum(len(case["file_accesses"]) for case in initial_cases)
    if (semantic.get("policy_sha256") != hashlib.sha256(_canonical(policy)).hexdigest()
            or semantic.get("evidence_sha256") != hashlib.sha256(_canonical(evidence)).hexdigest()
            or evidence.get("policy_sha256") != semantic.get("policy_sha256")
            or evidence.get("coverage_status") != "STATIC_COVERAGE_COMPLETE"
            or evidence.get("source_tree_sha256") != task.get("source_tree_sha256")
            or evidence.get("verifier_sha256") != verifier.get("sha256")
            or evidence.get("initial_state_sha256") != initial.get("sha256")
            or evidence.get("reference_sha256") != reference.get("sha256")
            or evidence.get("case_ids_sha256") != sorted(ids)
            or evidence.get("initial_case_ids_sha256") != sorted(initial_ids)
            or evidence.get("verifier_case_count") != 7
            or evidence.get("initial_state_case_count") != 4
            or evidence.get("verifier_access_site_count") != expected_access_count
            or evidence.get("initial_state_access_site_count") != expected_initial_access_count
            or evidence.get("reference_created_file_path_sha256") != sorted(output_files)
            or evidence.get("reference_created_directory_path_sha256") != sorted(output_dirs)
            or evidence.get("policy_directory_path_sha256") != initial.get("policy_directory_path_sha256")
            or evidence.get("unresolved_verifier_access_count") != 0
            or evidence.get("unresolved_reference_write_count") != 0):
        raise Task141PolicyError("Task141 policy/evidence hashes or coverage status do not match")


def _site_index(path: Path) -> dict[str, list[dict[str, Any]]]:
    return semantics.access_site_inventory(path)


def build_policy(*, source_root: Path, task122_manifest_sha256: str,
                 source_tree_sha256: str) -> tuple[dict[str, Any], dict[str, Any]]:
    verifier = source_root / "tests/test_final_state.py"
    initial = source_root / "environment/test_initial_state.py"
    reference = source_root / "solution/solve.sh"
    return build_policy_from_files(
        verifier_path=verifier,
        initial_state_path=initial,
        reference_path=reference,
        task122_manifest_sha256=task122_manifest_sha256,
        source_tree_sha256=source_tree_sha256,
    )


def build_policy_from_files(*, verifier_path: Path, initial_state_path: Path,
                            reference_path: Path, task122_manifest_sha256: str,
                            source_tree_sha256: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Re-derive the policy from the three phase-appropriate mounted files.

    This is also used in a Reference container, where the frozen files are
    mounted at different paths rather than as the original source tree.
    """
    verifier = verifier_path
    initial = initial_state_path
    reference = reference_path
    if not all(path.is_file() for path in (verifier, initial, reference)):
        raise Task141PolicyError("frozen source omits a required static-audit input")

    audit = semantics.audit_test_semantics(verifier, reference, initial)
    if (audit.get("coverage_status") != "STATIC_COVERAGE_COMPLETE"
            or audit.get("unresolved_file_access_count") != 0
            or audit.get("unresolved_reference_writes") != []):
        raise Task141PolicyError("frozen source contains unresolved static file semantics")

    verifier_functions = testcase_function_inventory(verifier)
    initial_functions = testcase_function_inventory(initial)
    verifier_sites = _site_index(verifier)
    initial_sites = _site_index(initial)
    assertions = assertion_inventory(verifier)
    initial_assertions = assertion_inventory(initial)
    case_audits = {case["case_id_sha256"]: case for case in audit["cases"]}
    if (set(verifier_functions.values()) != set(EXPECTED_CASES)
            or set(verifier_functions) != set(verifier_sites)
            or set(verifier_functions) != set(case_audits)
            or len(initial_functions) != 4
            or set(initial_functions) != set(initial_sites)
            or set(initial_functions) != set(initial_assertions)):
        raise Task141PolicyError("frozen testcase inventory differs from the reviewed 7/4-case contract")

    output_files = sorted({item["path_sha256"] for item in audit["reference_writes"]
                           if item.get("kind") == "file"})
    output_dirs = sorted({item["path_sha256"] for item in audit["reference_writes"]
                          if item.get("kind") == "directory"})
    if len(output_files) != 4 or len(output_dirs) != 2:
        raise Task141PolicyError("Reference output inventory differs from the statically reviewed 4-file/2-directory set")

    cases: list[dict[str, Any]] = []
    for case_id in sorted(verifier_functions):
        function = verifier_functions[case_id]
        if function not in EXPECTED_CASES:
            raise Task141PolicyError("unclassified frozen Verifier testcase")
        semantic_kind, expected_line, expected_operation = EXPECTED_CASES[function]
        sites = verifier_sites[case_id]
        matching = [site for site in sites
                    if site["line"] == expected_line and site["operation"] == expected_operation]
        if len(matching) != 1:
            raise Task141PolicyError("reviewed testcase does not have one exact source access site")
        source_site = matching[0]
        observed_accesses = case_audits[case_id].get("file_accesses", [])
        normalized_accesses = []
        for access in observed_accesses:
            site_matches = [site for site in sites
                            if site["line"] == access["line"]
                            and site["operation"] == access["operation"]
                            and site["path_sha256"] == access["path_sha256"]]
            if len(site_matches) != 1:
                raise Task141PolicyError("an observed testcase path lacks a unique source-call binding")
            site = site_matches[0]
            normalized_accesses.append({
                "line": access["line"], "operation": access["operation"],
                "path_sha256": access["path_sha256"],
                "function": site["function"], "call_sha256": site["call_sha256"],
            })
        expected = "PASS" if semantic_kind == "PASS" else "TASK_NEGATIVE"
        allowed: list[dict[str, Any]] = []
        if semantic_kind == "ASSERTION":
            assertion_sha = assertions[case_id].get(expected_line)
            if (assertion_sha is None or source_site["path_sha256"] not in output_files + output_dirs):
                raise Task141PolicyError("negative assertion is not source-bound to a Reference output")
            allowed.append({
                "exception_type": "AssertionError", "line": expected_line,
                "assertion_sha256": assertion_sha,
                "trigger_path_sha256": source_site["path_sha256"],
                "access_operation": expected_operation,
                "access_function": source_site["function"],
                "access_call_sha256": source_site["call_sha256"],
            })
        elif semantic_kind == "MISSING_OUTPUT_READ":
            if (expected_operation != "read_text"
                    or source_site["path_sha256"] not in output_files):
                raise Task141PolicyError("direct missing-output read does not bind to a Reference file output")
            allowed.append({
                "exception_type": "FileNotFoundError",
                "frame_line": expected_line, "frame_function": function,
                "access_operation": expected_operation,
                "access_function": source_site["function"],
                "access_call_sha256": source_site["call_sha256"],
                "trigger_path_sha256": source_site["path_sha256"],
            })
        elif semantic_kind == "MISSING_OUTPUT_HELPER_READ":
            if (expected_operation != "read_bytes"
                    or source_site["function"] != "read_bytes"
                    or source_site["path_sha256"] not in output_files):
                raise Task141PolicyError("helper missing-output read does not bind to the reviewed Reference output")
            allowed.append({
                "exception_type": "FileNotFoundError",
                "frame_line": expected_line, "frame_function": "read_bytes",
                "access_operation": expected_operation,
                "access_function": source_site["function"],
                "access_call_sha256": source_site["call_sha256"],
                "trigger_path_sha256": source_site["path_sha256"],
            })
        elif semantic_kind != "PASS":
            raise Task141PolicyError("unknown frozen Pristine semantic category")

        cases.append({
            "case_id_sha256": case_id, "test_function": function,
            "source_span_sha256": case_audits[case_id]["source_span_sha256"],
            "assertion_sites": [{"line": line, "sha256": digest}
                                for line, digest in sorted(assertions[case_id].items())],
            "file_accesses": normalized_accesses,
            "task_output_path_sha256": sorted(set(output_files + output_dirs)),
            "pristine_expectation": expected,
            "allowed_failure_modes": allowed,
        })

    initial_case_list = []
    for case_id in sorted(initial_functions):
        function = initial_functions[case_id]
        initial_case_list.append({
            "case_id_sha256": case_id, "test_function": function,
            "assertion_sites": [{"line": line, "sha256": digest}
                                for line, digest in sorted(initial_assertions[case_id].items())],
            "file_accesses": [
                {"line": site["line"], "operation": site["operation"],
                 "path_sha256": site["path_sha256"], "function": site["function"],
                 "call_sha256": site["call_sha256"]}
                for site in initial_sites[case_id]
            ],
        })

    docs_dir_sha = next((site["path_sha256"] for sites in verifier_sites.values()
                         for site in sites if site["function"] == "test_docs_directory_still_exists"), None)
    if not docs_dir_sha:
        raise Task141PolicyError("required initial docs directory is not bound by the frozen Verifier")
    policy = {
        "schema": SCHEMA,
        "task": {"task_id": TASK_ID, "ordered_index": ORDERED_INDEX,
                 "original_role": "PRIMARY", "source_tree_sha256": source_tree_sha256,
                 "task122_manifest_sha256": task122_manifest_sha256},
        "verifier": {"path": "tests/test_final_state.py",
                     "sha256": audit["verifier_sha256"],
                     "case_count": len(cases),
                     "case_id_sha256": sorted(verifier_functions), "cases": cases},
        "initial_state": {"path": "environment/test_initial_state.py",
                          "sha256": audit["initial_state_path_inventory"]["sha256"],
                          "case_count": len(initial_case_list),
                          "case_id_sha256": sorted(initial_functions),
                          "cases": initial_case_list,
                          "policy_directory_path_sha256": docs_dir_sha,
                          "required_present_directory_path_sha256": [docs_dir_sha],
                          "policy_directory_valid_states": ["PRESENT_WITHOUT_REFERENCE_ARTIFACTS"],
                          "expected_absent_file_path_sha256": output_files,
                          "expected_absent_directory_path_sha256": output_dirs},
        "reference": {"path": "solution/solve.sh",
                      "sha256": audit["reference_sha256"],
                      "created_file_path_sha256": output_files,
                      "created_directory_path_sha256": output_dirs},
        "runtime_semantics": {
            "pristine_failure_contract": "exact testcase + source frame + AST/access call + absent Reference output",
            "file_not_found_error": "only the two statically bound missing-output reads are permitted",
            "unlisted_exception": "INVALID",
            "reference_success": "all frozen cases pass with no skip/error",
        },
    }
    evidence = {
        "schema": "TASK141_INDEX133_STATIC_COVERAGE_EVIDENCE_V1",
        "policy_sha256": hashlib.sha256(_canonical(policy)).hexdigest(),
        "source_tree_sha256": source_tree_sha256,
        "verifier_sha256": audit["verifier_sha256"],
        "initial_state_sha256": audit["initial_state_path_inventory"]["sha256"],
        "reference_sha256": audit["reference_sha256"],
        "coverage_status": audit["coverage_status"],
        "verifier_case_count": len(cases),
        "initial_state_case_count": len(initial_case_list),
        "verifier_access_site_count": sum(len(item["file_accesses"]) for item in cases),
        "initial_state_access_site_count": sum(len(item["file_accesses"]) for item in initial_case_list),
        "unresolved_verifier_access_count": audit["unresolved_file_access_count"],
        "unresolved_reference_write_count": len(audit["unresolved_reference_writes"]),
        "reference_created_file_count": len(output_files),
        "reference_created_directory_count": len(output_dirs),
        "case_ids_sha256": sorted(verifier_functions),
        "initial_case_ids_sha256": sorted(initial_functions),
        "reference_created_file_path_sha256": output_files,
        "reference_created_directory_path_sha256": output_dirs,
        "policy_directory_path_sha256": docs_dir_sha,
    }
    return policy, evidence


def validate_policy(policy: Mapping[str, Any], evidence: Mapping[str, Any], *,
                    expected_policy_sha256: str, expected_evidence_sha256: str,
                    verifier_path: Path, initial_state_path: Path,
                    reference_path: Path | None, phase: str,
                    config: Mapping[str, Any]) -> dict[str, Any]:
    if phase not in {"pristine", "reference"}:
        raise Task141PolicyError("unsupported source-validation phase")
    if ((phase == "pristine" and reference_path is not None)
            or (phase == "reference" and reference_path is None)):
        raise Task141PolicyError("Reference visibility violates the phase contract")
    if hashlib.sha256(_canonical(policy)).hexdigest() != expected_policy_sha256:
        raise Task141PolicyError("Task141 policy bytes differ from the bound digest")
    if hashlib.sha256(_canonical(evidence)).hexdigest() != expected_evidence_sha256:
        raise Task141PolicyError("Task141 evidence bytes differ from the bound digest")
    if sha256_file(verifier_path) != policy.get("verifier", {}).get("sha256"):
        raise Task141PolicyError("Task141 frozen Verifier source SHA mismatch")
    if sha256_file(initial_state_path) != policy.get("initial_state", {}).get("sha256"):
        raise Task141PolicyError("Task141 frozen initial-state source SHA mismatch")
    root = verifier_path.parent.parent
    if phase == "reference":
        if sha256_file(reference_path) != policy.get("reference", {}).get("sha256"):
            raise Task141PolicyError("Task141 frozen Reference source SHA mismatch")
        actual_policy, actual_evidence = build_policy_from_files(
            verifier_path=verifier_path,
            initial_state_path=initial_state_path,
            reference_path=reference_path,
            task122_manifest_sha256=policy["task"]["task122_manifest_sha256"],
            source_tree_sha256=policy["task"]["source_tree_sha256"],
        )
        actual_cases = {item["case_id_sha256"]: item
                        for item in actual_policy["verifier"]["cases"]}
        source_span_statuses = {}
        for case in policy["verifier"]["cases"]:
            observed_case = actual_cases.get(case["case_id_sha256"])
            if observed_case is None:
                raise Task141PolicyError("Task141 Reference testcase identity is absent")
            try:
                source_span_statuses[case["case_id_sha256"]] = source_span_digest_status(
                    expected=case.get("source_span_sha256"),
                    observed=observed_case.get("source_span_sha256"),
                    source_sha_verified=(sha256_file(verifier_path)
                                         == policy["verifier"]["sha256"]),
                    runtime_python=tuple(sys.version_info[:2]),
                    allow_python310_ast_dump_variance=(
                        tuple(sys.version_info[:2]) == (3, 10)
                        and config.get("build", {}).get(
                            "container_python_version_prefix") == "3.10."
                    ),
                )
            except (ValueError, TypeError) as exc:
                raise Task141PolicyError("Task141 Reference testcase source-span identity differs") from exc
        if (_without_runtime_versioned_spans(actual_policy)
                != _without_runtime_versioned_spans(policy)
                or actual_evidence.get("policy_sha256")
                != hashlib.sha256(_canonical(actual_policy)).hexdigest()):
            raise Task141PolicyError("Task141 full source-derived policy differs from the frozen policy")
        normalized_evidence = dict(actual_evidence)
        normalized_evidence["policy_sha256"] = evidence.get("policy_sha256")
        if normalized_evidence != evidence:
            raise Task141PolicyError("Task141 full static coverage evidence differs from the frozen evidence")
    else:
        audit = semantics.audit_test_semantics(verifier_path, None, initial_state_path)
        if audit.get("coverage_status") != "STATIC_VERIFIER_ACCESS_COMPLETE_REFERENCE_NOT_MOUNTED":
            raise Task141PolicyError("Task141 Pristine verifier access audit is incomplete")
        verifier_functions = testcase_function_inventory(verifier_path)
        initial_functions = testcase_function_inventory(initial_state_path)
        verifier_sites = _site_index(verifier_path)
        initial_sites = _site_index(initial_state_path)
        case_audits = {case["case_id_sha256"]: case for case in audit["cases"]}
        source_span_statuses: dict[str, str] = {}
        if (set(verifier_functions) != set(policy["verifier"]["case_id_sha256"])
                or set(initial_functions) != set(policy["initial_state"]["case_id_sha256"])):
            raise Task141PolicyError("Task141 mounted testcase identities differ from the frozen policy")
        for case in policy["verifier"]["cases"]:
            observed = case_audits.get(case["case_id_sha256"])
            if observed is None:
                raise Task141PolicyError("Task141 Pristine testcase source-span identity differs")
            try:
                source_span_status = source_span_digest_status(
                    expected=case.get("source_span_sha256"),
                    observed=observed.get("source_span_sha256"),
                    source_sha_verified=(sha256_file(verifier_path)
                                         == policy["verifier"]["sha256"]),
                    runtime_python=tuple(sys.version_info[:2]),
                    allow_python310_ast_dump_variance=(
                        tuple(sys.version_info[:2]) == (3, 10)
                        and config.get("build", {}).get(
                            "container_python_version_prefix") == "3.10."
                    ),
                )
            except (ValueError, TypeError) as exc:
                raise Task141PolicyError("Task141 Pristine testcase source-span identity differs") from exc
            expected_sites = [(item["line"], item["operation"], item["path_sha256"],
                               item["function"], item["call_sha256"])
                              for item in case["file_accesses"]]
            actual_sites = [
                (access["line"], access["operation"], access["path_sha256"],
                 site["function"], site["call_sha256"])
                for access in observed.get("file_accesses", [])
                for site in verifier_sites[case["case_id_sha256"]]
                if site["line"] == access["line"] and site["operation"] == access["operation"]
                and site["path_sha256"] == access["path_sha256"]
            ] if observed else []
            actual_assertions = assertion_inventory(verifier_path).get(case["case_id_sha256"], {})
            declared_assertions = {item["line"]: item["sha256"] for item in case["assertion_sites"]}
            if sorted(expected_sites) != sorted(actual_sites) or declared_assertions != actual_assertions:
                raise Task141PolicyError("Task141 Pristine testcase call/assertion identity differs")
            source_span_statuses[case["case_id_sha256"]] = source_span_status
        for case in policy["initial_state"]["cases"]:
            actual_assertions = assertion_inventory(initial_state_path).get(case["case_id_sha256"], {})
            declared_assertions = {item["line"]: item["sha256"] for item in case["assertion_sites"]}
            if declared_assertions != actual_assertions:
                raise Task141PolicyError("Task141 initial-state assertion identity differs")
        if (evidence.get("policy_sha256") != expected_policy_sha256
                or evidence.get("verifier_sha256") != policy["verifier"]["sha256"]
                or evidence.get("initial_state_sha256") != policy["initial_state"]["sha256"]
                or evidence.get("reference_sha256") != policy["reference"]["sha256"]
                or evidence.get("source_tree_sha256") != policy["task"]["source_tree_sha256"]
                or hashlib.sha256(_canonical(evidence)).hexdigest() != expected_evidence_sha256):
            raise Task141PolicyError("Task141 static evidence identity mismatch")
        cross_version_span_count = sum(
            value == "EXACT_SOURCE_SHA_AND_FINE_GRAINED_BINDINGS"
            for value in source_span_statuses.values())
    if phase == "reference":
        cross_version_span_count = sum(
            value == "EXACT_SOURCE_SHA_AND_FINE_GRAINED_BINDINGS"
            for value in source_span_statuses.values())
    return {"status": "PASS", "phase": phase,
            "reference_source_read": reference_path is not None,
            "verifier_case_count": policy["verifier"]["case_count"],
            "initial_state_case_count": policy["initial_state"]["case_count"],
            "cross_version_source_span_case_count": cross_version_span_count,
            "policy_sha256": expected_policy_sha256,
            "evidence_sha256": expected_evidence_sha256}


def observe_pristine_path_state(config: Mapping[str, Any]) -> dict[str, Any]:
    policy = config["semantic_audit"]["policy"]
    bindings = config["runtime_path_bindings"]
    output_files = policy["reference"]["created_file_path_sha256"]
    output_dirs = policy["reference"]["created_directory_path_sha256"]
    required_dirs = policy["initial_state"]["required_present_directory_path_sha256"]
    file_states = {}
    directory_states = {}
    for digest in output_files:
        path = Path(bindings[digest])
        file_states[digest] = "PRESENT" if os.path.lexists(path) else "ABSENT"
    for digest in output_dirs:
        path = Path(bindings[digest])
        if os.path.lexists(path) and (path.is_symlink() or not path.is_dir()):
            directory_states[digest] = "INVALID_OBJECT"
        else:
            directory_states[digest] = "PRESENT" if path.is_dir() else "ABSENT"
    required_states = {}
    for digest in required_dirs:
        path = Path(bindings[digest])
        required_states[digest] = "PRESENT" if path.is_dir() and not path.is_symlink() else "ABSENT_OR_INVALID"
    status = "PASS" if (
        all(value == "ABSENT" for value in file_states.values())
        and all(value == "ABSENT" for value in directory_states.values())
        and all(value == "PRESENT" for value in required_states.values())
    ) else "INVALID"
    return {"status": status, "directory_state": "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"
            if status == "PASS" else "INVALID_DIRECTORY_STATE",
            "output_states": file_states, "created_directory_states": directory_states,
            "required_directory_states": required_states}
