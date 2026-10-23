"""Task148/149 source-bound pytest classification for Task144 policies.

The module consumes Task144's frozen testcase identities and access evidence.
It does not execute a task, Reference, Verifier, model, or container itself.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Mapping

try:  # The runtime bundle exposes this module directly at /task137.
    import task132_verifier_contract as base
except ModuleNotFoundError:  # Repository-side CPU tests import the package path.
    from handoff.task132.runtime import task132_verifier_contract as base

SCHEMA = "TASK148_VERIFIER_CALL_REPORT_V1"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
TASKS = {
    138: "task_000000_164fd07b",
    139: "task_000000_8113449f",
}

# Task144's frozen semantic policy and static access evidence intentionally
# describe different layers.  The policy names the role/operation relevant to
# reward semantics; the evidence names the source-level Python access.  Keep
# this crosswalk explicit and closed: new vocabulary must be reviewed rather
# than silently treated as equivalent.
_EVIDENCE_ROLES_BY_POLICY_ROLE = {
    "TASK_OUTPUT": frozenset({"TASK_OUTPUT", "TASK_OUTPUT_FILE", "TASK_OUTPUT_DIRECTORY"}),
    "PREEXISTING_INPUT_MODIFIED_BY_REFERENCE": frozenset({
        "PREEXISTING_INPUT_MODIFIED_BY_REFERENCE",
    }),
    "PREEXISTING_INPUT_DIRECTORY_ENUMERATION": frozenset({
        "PREEXISTING_INPUT_DIRECTORY",
        "PREEXISTING_INPUT_DIRECTORY_ENUMERATION",
    }),
}
_EVIDENCE_OPERATIONS_BY_POLICY_OPERATION = {
    "iterdir": frozenset({"iterdir"}),
    "stat": frozenset({"stat", "os.stat"}),
    "open": frozenset({"open", "open-read"}),
    "read_bytes": frozenset({
        "read_bytes",
        "read_bytes over frozen insertion-ordered truth map",
    }),
    "read_text": frozenset({"read_text"}),
}


def _policy_role_matches_evidence(policy_role: Any, evidence_role: Any) -> bool:
    if not isinstance(policy_role, str) or not isinstance(evidence_role, str):
        return False
    allowed = _EVIDENCE_ROLES_BY_POLICY_ROLE.get(policy_role)
    return allowed is not None and evidence_role in allowed


def _policy_operation_matches_evidence(policy_operation: Any,
                                       evidence_operation: Any) -> bool:
    if not isinstance(policy_operation, str) or not isinstance(evidence_operation, str):
        return False
    allowed = _EVIDENCE_OPERATIONS_BY_POLICY_OPERATION.get(policy_operation)
    return allowed is not None and evidence_operation in allowed


def _validate_crosswalk_vocabulary(cases: Any) -> None:
    if not isinstance(cases, list):
        raise Task148ContractError("frozen testcase inventory is malformed")
    for case in cases:
        if not isinstance(case, Mapping):
            raise Task148ContractError("frozen testcase record is malformed")
        failure = case.get("expected_failure")
        if failure is None:
            continue
        if not isinstance(failure, Mapping):
            raise Task148ContractError("frozen expected-failure record is malformed")
        role = failure.get("path_role")
        if not isinstance(role, str) or role not in _EVIDENCE_ROLES_BY_POLICY_ROLE:
            raise Task148ContractError("frozen policy uses an unreviewed path role")
        operation = failure.get("operation")
        if operation is not None and (
                not isinstance(operation, str)
                or operation not in _EVIDENCE_OPERATIONS_BY_POLICY_OPERATION):
            raise Task148ContractError("frozen policy uses an unreviewed path operation")


class Task148ContractError(ValueError):
    pass


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def case_key(function_id: str, ordinal: int | None) -> str:
    return f"{function_id}:{'none' if ordinal is None else ordinal}"


def build_case_map(policy: Mapping[str, Any]) -> dict[str, str]:
    verifier = policy.get("verifier")
    cases = verifier.get("cases") if isinstance(verifier, Mapping) else None
    if not isinstance(cases, list) or len(cases) != verifier.get("expanded_case_count"):
        raise Task148ContractError("frozen expanded testcase inventory is incomplete")
    result: dict[str, str] = {}
    seen_ids: set[str] = set()
    for case in cases:
        if not isinstance(case, Mapping):
            raise Task148ContractError("frozen testcase record is malformed")
        function_id = case.get("function_id_sha256")
        case_id = case.get("case_id_sha256")
        ordinal = case.get("parameter_ordinal")
        if (not isinstance(function_id, str) or not HEX64.fullmatch(function_id)
                or not isinstance(case_id, str) or not HEX64.fullmatch(case_id)
                or (ordinal is not None and type(ordinal) is not int)):
            raise Task148ContractError("frozen testcase identity fields are invalid")
        key = case_key(function_id, ordinal)
        if key in result or case_id in seen_ids:
            raise Task148ContractError("frozen testcase mapping is duplicated")
        result[key] = case_id
        seen_ids.add(case_id)
    return result


def validated_expanded_case_ids(policy: Mapping[str, Any],
                                source_audit: Mapping[str, Any]) -> list[str]:
    """Return per-case IDs only when the source-bound AST expansion agrees.

    A function-level AST inventory is not interchangeable with expanded
    pytest case identities: parametrized functions produce multiple cases.
    The caller obtains ``source_audit`` from Task144's frozen-source auditor.
    """
    verifier = policy.get("verifier")
    initial = policy.get("initial_state")
    if not isinstance(verifier, Mapping) or not isinstance(initial, Mapping):
        raise Task148ContractError("frozen verifier/initial-state contract is malformed")
    case_map = build_case_map(policy)
    cases = verifier.get("cases")
    expected_cases = verifier.get("expanded_case_count")
    expected_initial = initial.get("expanded_case_count")
    if (source_audit.get("status") != "SOURCE_IDENTITY_AND_TESTCASE_BINDINGS_PASS"
            or source_audit.get("source_tree_sha256") != policy.get("source_tree_sha256")
            or source_audit.get("expanded_verifier_cases") != expected_cases
            or source_audit.get("verifier_test_functions") != verifier.get("test_function_count")
            or source_audit.get("expanded_initial_state_cases") != expected_initial
            or source_audit.get("initial_state_test_functions") != initial.get("test_function_count")
            or len(case_map) != expected_cases
            or not isinstance(cases, list)):
        raise Task148ContractError("source-audited expanded testcase inventory is inconsistent")
    return sorted(case_map.values())


def _parse_call_reports(raw: str | None) -> dict[str, dict[str, Any]]:
    if raw is None:
        raise Task148ContractError("pytest call reports are missing")
    rows: dict[str, dict[str, Any]] = {}
    for line in raw.splitlines():
        if not line:
            raise Task148ContractError("pytest call report contains an empty line")
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise Task148ContractError("pytest call report is malformed JSON") from exc
        if not isinstance(item, dict) or item.get("schema") != SCHEMA:
            raise Task148ContractError("pytest call report schema mismatch")
        policy_id = item.get("policy_case_id_sha256")
        junit_id = item.get("junit_case_id_sha256")
        identity = item.get("case_identity")
        if (not isinstance(policy_id, str) or not HEX64.fullmatch(policy_id)
                or policy_id in rows or not isinstance(junit_id, str)
                or not HEX64.fullmatch(junit_id)
                or not isinstance(identity, str) or sha256_text(identity) != junit_id
                or item.get("when") != "call"
                or item.get("outcome") not in {"passed", "failed"}):
            raise Task148ContractError("pytest call report identity or outcome is invalid")
        frames = item.get("source_frames")
        if not isinstance(frames, list):
            raise Task148ContractError("pytest traceback frames are malformed")
        if item["outcome"] == "passed":
            if item.get("exception_type") is not None or frames or item.get("exception_path_sha256") is not None:
                raise Task148ContractError("passing call report contains exception fields")
        elif (not isinstance(item.get("exception_type"), str) or not item["exception_type"]
              or not frames):
            raise Task148ContractError("failed call report lacks exception evidence")
        rows[policy_id] = item
    return rows


def _expected_outcome(case: Mapping[str, Any], directory_state: str | None,
                      path_state: Mapping[str, Any] | None) -> str:
    mode = case.get("pristine_expected")
    if mode in {"PASS", "TASK_NEGATIVE"}:
        return str(mode)
    if mode != "CONDITIONAL":
        raise Task148ContractError("unknown frozen Pristine expectation")
    condition = case.get("condition")
    if (not isinstance(condition, Mapping)
            or condition.get("id") != "PRISTINE_DIRECTORY_CONTAINS_ONLY_FROZEN_INPUT_CSV"
            or condition.get("invalid_if_unexpected_csv_present") is not True
            or path_state is None or path_state.get("status") != "PASS"
            or directory_state != "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"):
        raise Task148ContractError("conditional directory state is not proven")
    if (path_state.get("source_input_present") is not True
            or path_state.get("declared_output_absent") is not True
            or path_state.get("unexpected_csv_present") is not False):
        raise Task148ContractError("conditional directory inventory violates frozen initial state")
    line = condition.get("only_allowed_task_negative_site")
    failure = case.get("expected_failure")
    if not isinstance(failure, Mapping) or failure.get("line") != line:
        raise Task148ContractError("conditional failure site differs from frozen policy")
    return "TASK_NEGATIVE"


def _source_failure_matches(case: Mapping[str, Any], record: Mapping[str, Any],
                            junit_failure: Mapping[str, Any], source_path: Path,
                            expected_function: str, evidence_case: Mapping[str, Any]) -> bool:
    failure = case.get("expected_failure")
    if not isinstance(failure, Mapping):
        return False
    line = failure.get("line")
    if type(line) is not int:
        return False
    frames = record.get("source_frames")
    matching = [frame for frame in frames if isinstance(frame, Mapping)
                and frame.get("filename") == "/tests/test_final_state.py"
                and frame.get("lineno") == line
                and frame.get("function") == expected_function]
    if record.get("outcome") != "failed" or len(matching) != 1:
        return False
    if record.get("exception_type") != failure.get("exception_type"):
        return False
    if junit_failure.get("exception_type") != failure.get("exception_type"):
        return False
    sites = evidence_case.get("sites")
    if not isinstance(sites, list):
        return False
    matching_sites = [site for site in sites if isinstance(site, Mapping)
                      and site.get("path_sha256") == failure.get("path_sha256")
                      and _policy_role_matches_evidence(
                          failure.get("path_role"), site.get("role"))]
    if failure.get("exception_type") == "AssertionError":
        if not matching_sites or failure.get("path_role") not in {
                "TASK_OUTPUT", "TASK_OUTPUT_FILE", "TASK_OUTPUT_DIRECTORY",
                "PREEXISTING_INPUT_MODIFIED_BY_REFERENCE",
                "PREEXISTING_INPUT_DIRECTORY_ENUMERATION"}:
            return False
        try:
            text = source_path.read_text(encoding="utf-8")
            tree = ast.parse(text, filename="test_final_state.py")
        except (OSError, SyntaxError, UnicodeDecodeError):
            return False
        function_nodes = [node for node in ast.walk(tree)
                          if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                          and node.name == expected_function]
        if len(function_nodes) != 1:
            return False
        asserts = [node for node in ast.walk(function_nodes[0])
                   if isinstance(node, ast.Assert) and node.lineno == line]
        segment = ast.get_source_segment(text, asserts[0]) if len(asserts) == 1 else None
        return segment is not None and sha256_text(segment) == failure.get("assertion_source_sha256")
    if failure.get("exception_type") == "FileNotFoundError":
        matching_sites = [site for site in matching_sites
                          if site.get("line") == line
                          and _policy_operation_matches_evidence(
                              failure.get("operation"), site.get("operation"))]
        if len(matching_sites) != 1 or failure.get("path_role") != "TASK_OUTPUT":
            return False
        site = matching_sites[0]
        source_lines = source_path.read_text(encoding="utf-8").splitlines()
        if (line < 1 or line > len(source_lines)
                or sha256_text(source_lines[line - 1]) != failure.get("site_sha256")):
            return False
        actual_path = record.get("exception_path_sha256")
        return (
            _policy_operation_matches_evidence(
                failure.get("operation"), site.get("operation"))
            and actual_path == failure.get("path_sha256")
            and junit_failure.get("target_path_sha256") == failure.get("path_sha256")
        )
    return False


def classify_result(*, policy: Mapping[str, Any], evidence: Mapping[str, Any],
                    junit_xml: str | None, stdout: str, returncode: int,
                    phase: str, call_report_jsonl: str | None,
                    source_path: Path, directory_state: str | None = None,
                    path_state: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Classify a complete pytest result against exact frozen source sites."""
    try:
        if phase not in {"pristine", "reference"} or junit_xml is None:
            raise Task148ContractError("unsupported phase or missing JUnit XML")
        junit = base.parse_junit_xml(junit_xml)
        console = base.parse_console_summary(stdout)
        calls = _parse_call_reports(call_report_jsonl)
        cases = policy["verifier"]["cases"]
        _validate_crosswalk_vocabulary(cases)
        access_rows = evidence["verifier_access_evidence"]
        case_ids = [case["case_id_sha256"] for case in cases]
        access_by_id = {row["case_id_sha256"]: row for row in access_rows}
        if (len(access_by_id) != len(access_rows)
                or len(case_ids) != len(set(case_ids)) or set(case_ids) != set(calls)
                or set(case_ids) != set(access_by_id)):
            raise Task148ContractError("pytest events do not cover exact frozen case and access inventories")
        junit_ids = [row["junit_case_id_sha256"] for row in calls.values()]
        if (len(junit_ids) != len(set(junit_ids))
                or sorted(junit_ids) != junit["case_id_sha256"]
                or not junit["identity_complete"]):
            raise Task148ContractError("JUnit and call-report testcase identities differ")
        if (junit["tests"] != policy["verifier"]["expanded_case_count"]
                or junit["unique_testcases"] != policy["verifier"]["expanded_case_count"]
                or console["passed"] != junit["passed"]
                or console["failed"] != junit["failures"]
                or console["errors"] != junit["errors"]
                or console["skipped"] != junit["skipped"]
                or junit["errors"] or junit["skipped"]
                or console["xfailed"] or console["xpassed"]
                or returncode not in {0, 1}):
            raise Task148ContractError("pytest/JUnit/console counters, skip, error, or exit code invalid")
        if source_path.is_symlink() or not source_path.is_file():
            raise Task148ContractError("frozen Verifier source is absent or symlinked")
        if hashlib.sha256(source_path.read_bytes()).hexdigest() != policy["verifier"]["source_sha256"]:
            raise Task148ContractError("runtime Verifier source SHA mismatch")

        failure_by_junit_id = {row["case_id_sha256"]: row for row in junit["failure_records"]}
        expected_failures: set[str] = set()
        function_names: dict[str, str] = {}
        for case in cases:
            function_name = next((name for name in _top_level_test_functions(source_path)
                                  if sha256_text(name) == case["function_id_sha256"]), None)
            if function_name is None:
                raise Task148ContractError("frozen testcase function hash is unresolved")
            function_names[case["case_id_sha256"]] = function_name
            record = calls[case["case_id_sha256"]]
            if (record.get("test_function") != function_name
                    or record.get("parameter_ordinal") != case.get("parameter_ordinal")):
                raise Task148ContractError("pytest call report function/parameter differs from frozen policy")
            if phase == "reference":
                if record.get("outcome") != "passed":
                    raise Task148ContractError("Reference must pass every frozen Verifier case")
                continue
            outcome = _expected_outcome(case, directory_state, path_state)
            if outcome == "PASS":
                if record.get("outcome") != "passed":
                    raise Task148ContractError("frozen Pristine PASS case did not pass")
                continue
            expected_failures.add(case["case_id_sha256"])
            junit_id = record["junit_case_id_sha256"]
            marker = failure_by_junit_id.get(junit_id)
            if marker is None or not _source_failure_matches(
                    case, record, marker, source_path, function_name,
                    access_by_id[case["case_id_sha256"]]):
                raise Task148ContractError("Pristine failure does not match its exact frozen source site")
        observed_failed_policy_ids = {
            policy_id for policy_id, record in calls.items() if record["outcome"] == "failed"
        }
        if phase == "reference":
            if (junit["passed"] != policy["verifier"]["expanded_case_count"]
                    or junit["failures"] or returncode != 0):
                raise Task148ContractError("Reference pytest result is not a complete all-pass")
            return {"status": "VALID_POSITIVE", "reward": "1", "junit": junit, "console": console}
        if (observed_failed_policy_ids != expected_failures
                or junit["failures"] != len(expected_failures)
                or returncode != (1 if expected_failures else 0)):
            raise Task148ContractError("Pristine outcomes differ from frozen per-case expectations")
        if not expected_failures:
            raise Task148ContractError(
                "Pristine has no expected task-negative cases; all-pass is not a valid negative control"
            )
        return {"status": "VALID_NEGATIVE", "reward": "0", "junit": junit,
                "console": console, "directory_state": directory_state,
                "per_case_outcomes": {key: ("FAILED_TASK_NEGATIVE" if key in expected_failures else "PASSED")
                                      for key in case_ids}}
    except (base.VerifierContractError, Task148ContractError, OSError, KeyError,
            TypeError, ValueError, SyntaxError) as exc:
        return {"status": "INVALID", "reward": None, "reason": str(exc)}


def _top_level_test_functions(source_path: Path) -> list[str]:
    tree = ast.parse(source_path.read_text(encoding="utf-8"), filename=source_path.name)
    return [node.name for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith("test_")]
