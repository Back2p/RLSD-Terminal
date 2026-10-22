"""Versioned, fail-closed static semantics contract for Task135/index135.

This module does not run the frozen verifier or reference solution. It validates
redacted source-audit evidence and exercises the future result contract with
synthetic records only.
"""

from __future__ import annotations

import re
from typing import Any, Mapping


SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
POLICY_SCHEMA = "TASK135_INDEX135_SEMANTIC_POLICY_V1"
EVIDENCE_SCHEMA = "TASK135_STATIC_COVERAGE_EVIDENCE_V1"


class Task135PolicyError(ValueError):
    """Raised when frozen semantics or result evidence is incomplete."""


def _sha(value: Any, label: str) -> str:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise Task135PolicyError(f"{label} must be a lowercase SHA256")
    return value


def _case_map(items: Any, label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(items, list):
        raise Task135PolicyError(f"{label} must be a list")
    result: dict[str, dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict):
            raise Task135PolicyError(f"{label} contains a non-object entry")
        case_id = _sha(item.get("case_id_sha256"), f"{label} case id")
        if case_id in result:
            raise Task135PolicyError(f"{label} contains a duplicate case id")
        result[case_id] = item
    return result


def _access_key(item: Mapping[str, Any]) -> tuple[int, str, str]:
    line = item.get("line")
    operation = item.get("operation")
    path_sha = item.get("path_sha256")
    if type(line) is not int or line < 1 or not isinstance(operation, str):
        raise Task135PolicyError("file access lacks a valid source location or operation")
    if operation not in {"exists", "is_file", "is_dir", "stat", "lstat", "open", "read_text", "read_bytes", "iterdir"}:
        raise Task135PolicyError("unrecognized or dynamic filesystem operation")
    return line, operation, _sha(path_sha, "file access path")


def validate_static_policy(policy: Mapping[str, Any], evidence: Mapping[str, Any]) -> dict[str, Any]:
    """Check that the policy exactly covers the independently audited source."""
    if policy.get("schema") != POLICY_SCHEMA or evidence.get("schema") != EVIDENCE_SCHEMA:
        raise Task135PolicyError("policy/evidence schema mismatch")
    if policy.get("task_id") != "task_000000_77c55706" or policy.get("ordered_index") != 135:
        raise Task135PolicyError("policy is not bound to frozen index135")
    if evidence.get("task_id") != policy.get("task_id"):
        raise Task135PolicyError("policy and source evidence task identities differ")
    if policy.get("source_tree_sha256") != evidence.get("source_tree_sha256"):
        raise Task135PolicyError("policy source-tree identity differs from the source audit")
    if evidence.get("source_tree_match") is not True:
        raise Task135PolicyError("frozen source tree did not match its manifest")
    if policy.get("source_tree_file_count") != evidence.get("source_tree_file_count"):
        raise Task135PolicyError("frozen source-tree file count differs")
    if policy.get("source_tree_bytes") != evidence.get("source_tree_bytes"):
        raise Task135PolicyError("frozen source-tree byte count differs")

    provenance = policy.get("provenance")
    if not isinstance(provenance, dict) or provenance != evidence.get("provenance"):
        raise Task135PolicyError("Task122/123/134 provenance bindings differ or are missing")
    for label, digest in provenance.get("artifact_sha256", {}).items():
        _sha(digest, f"{label} provenance")
    if provenance.get("task134_code_commit") != "116ff5a8b21701fce069ada628937ed434736b45":
        raise Task135PolicyError("Task134 static analyzer commit differs from the reviewed baseline")
    if provenance.get("task122_index135_source_tree_sha256") != policy.get("source_tree_sha256"):
        raise Task135PolicyError("Task122 candidate tree identity differs from Task135 frozen source")
    if provenance.get("task123_index135_source_tree_sha256") != policy.get("source_tree_sha256"):
        raise Task135PolicyError("Task123 observed tree identity differs from Task135 frozen source")

    for section in ("source_files",):
        if not isinstance(policy.get(section), dict) or policy[section] != evidence.get(section):
            raise Task135PolicyError(f"{section} do not match the frozen source audit")
    verifier = policy.get("verifier")
    audited_verifier = evidence.get("verifier")
    if not isinstance(verifier, dict) or not isinstance(audited_verifier, dict):
        raise Task135PolicyError("verifier identity/evidence is missing")
    for key in ("sha256", "expected_case_count"):
        if verifier.get(key) != audited_verifier.get(key):
            raise Task135PolicyError("verifier identity/count differs from the source audit")
    cases = _case_map(verifier.get("cases"), "policy verifier cases")
    audited_cases = _case_map(audited_verifier.get("cases"), "audited verifier cases")
    if len(cases) != 5 or set(cases) != set(audited_cases):
        raise Task135PolicyError("policy must enumerate exactly the five frozen verifier cases")

    ref = policy.get("reference")
    audited_ref = evidence.get("reference")
    if not isinstance(ref, dict) or not isinstance(audited_ref, dict):
        raise Task135PolicyError("reference source evidence is missing")
    if ref.get("sha256") != audited_ref.get("sha256"):
        raise Task135PolicyError("reference source identity differs from the source audit")
    if audited_ref.get("syntax_check") != "PASS_BASH_N_ONLY":
        raise Task135PolicyError("reference syntax-only check is absent or failed")
    if audited_ref.get("dynamic_file_writes") != []:
        raise Task135PolicyError("reference contains an unresolved/dynamic file write")
    expected_outputs = audited_ref.get("created_file_path_sha256")
    expected_dirs = audited_ref.get("created_directory_path_sha256")
    if not isinstance(expected_outputs, list) or not isinstance(expected_dirs, list):
        raise Task135PolicyError("reference output inventory is incomplete")
    for path_sha in [*expected_outputs, *expected_dirs]:
        _sha(path_sha, "Reference output path")
    if len(expected_outputs) != len(set(expected_outputs)) or len(expected_dirs) != len(set(expected_dirs)):
        raise Task135PolicyError("Reference output inventory contains duplicate identities")
    if set(ref.get("created_file_path_sha256", [])) != set(expected_outputs):
        raise Task135PolicyError("policy file-output inventory differs from static reference writes")
    if set(ref.get("created_directory_path_sha256", [])) != set(expected_dirs):
        raise Task135PolicyError("policy directory-output inventory differs from static reference writes")
    auxiliary_paths = ref.get("auxiliary_write_path_sha256")
    audited_auxiliary_paths = audited_ref.get("auxiliary_write_path_sha256")
    if not isinstance(auxiliary_paths, list) or auxiliary_paths != audited_auxiliary_paths:
        raise Task135PolicyError("reference auxiliary write inventory is missing or misbound")
    for path_sha in auxiliary_paths:
        _sha(path_sha, "Reference auxiliary write path")
    if set(auxiliary_paths) & (set(expected_outputs) | set(expected_dirs)):
        raise Task135PolicyError("auxiliary writes overlap task verifier outputs")
    if ref.get("auxiliary_write_notes") != audited_ref.get("auxiliary_write_notes"):
        raise Task135PolicyError("reference auxiliary write context was not carried into the policy")
    if any(item.get("verifier_reads") is not False for item in ref["auxiliary_write_notes"]):
        raise Task135PolicyError("auxiliary side effects cannot be treated as verifier evidence")
    if ref.get("runtime_success_claim") is not False or audited_ref.get("runtime_success_claim") is not False:
        raise Task135PolicyError("static analysis cannot claim that Reference executed successfully")

    observed_direct_output_reads: set[tuple[str, str]] = set()
    for case_id, case in cases.items():
        audited = audited_cases[case_id]
        if case.get("source_span_sha256") != audited.get("source_span_sha256"):
            raise Task135PolicyError("testcase source span differs from frozen AST audit")
        actual_accesses = sorted(_access_key(x) for x in audited.get("file_accesses", []))
        declared_accesses = sorted(_access_key(x) for x in case.get("file_accesses", []))
        if actual_accesses != declared_accesses:
            raise Task135PolicyError("file access inventory is missing, extra, or misbound")
        actual_assertions = {
            (item.get("line"), _sha(item.get("sha256"), "audited assertion"))
            for item in audited.get("assertion_sites", [])
            if isinstance(item, dict) and type(item.get("line")) is int
        }
        if not actual_assertions:
            raise Task135PolicyError("source-bound assertion-site inventory is missing")
        declared_assertions = {
            (item.get("line"), _sha(item.get("sha256"), "declared assertion"))
            for item in case.get("assertion_sites", [])
            if isinstance(item, dict) and type(item.get("line")) is int
        }
        if declared_assertions != actual_assertions:
            raise Task135PolicyError("policy does not enumerate the complete frozen assertion inventory")
        if case.get("preexisting_input_path_sha256") != []:
            raise Task135PolicyError("a task output or unproven path was declared as a preexisting input")
        output_paths = case.get("task_output_path_sha256")
        if not isinstance(output_paths, list) or len(output_paths) != len(set(output_paths)):
            raise Task135PolicyError("task-output paths must be a unique explicit list")
        if not set(output_paths).issubset(set(expected_outputs) | set(expected_dirs)):
            raise Task135PolicyError("testcase output path is not created by the frozen reference")
        observed_paths = {x[2] for x in actual_accesses}
        if set(output_paths) != observed_paths:
            raise Task135PolicyError("all observed paths must be classified exactly once")
        for line, operation, path_sha in actual_accesses:
            if operation in {"open", "read_text", "read_bytes"}:
                if path_sha not in expected_outputs:
                    raise Task135PolicyError("content read is not a statically produced output")
                observed_direct_output_reads.add((case_id, path_sha))

        expectation = case.get("pristine_expectation")
        if not isinstance(expectation, dict):
            raise Task135PolicyError("every testcase needs a frozen Pristine expectation")
        modes = case.get("allowed_failure_modes")
        if not isinstance(modes, list):
            raise Task135PolicyError("allowed failure modes must be explicit")
        for mode in modes:
            if not isinstance(mode, dict) or mode.get("exception_type") != "AssertionError":
                raise Task135PolicyError("only source-bound AssertionError is allowed for Pristine")
            site = _sha(mode.get("assertion_sha256"), "allowed assertion source")
            line = mode.get("line")
            if type(line) is not int or line < 1:
                raise Task135PolicyError("allowed assertion must be bound to a source line")
            if (line, site) not in actual_assertions:
                raise Task135PolicyError("allowed assertion is not present in the frozen testcase")
            trigger = mode.get("trigger_path_sha256")
            if trigger is None or trigger not in set(output_paths):
                raise Task135PolicyError("assertion trigger path is outside the testcase outputs")
        if expectation.get("mode") == "TASK_NEGATIVE":
            if not modes:
                raise Task135PolicyError("negative testcase has no source-bound failure mode")
        elif expectation.get("mode") == "PASS":
            if modes:
                raise Task135PolicyError("passing Pristine testcase may not allow failures")
        elif expectation.get("mode") == "CONDITIONAL_ON_INITIAL_STATE":
            branches = expectation.get("branches")
            if not isinstance(branches, list) or len(branches) != 2:
                raise Task135PolicyError("conditional testcase must enumerate both valid initial states")
            outcomes = {branch.get("outcome") for branch in branches if isinstance(branch, dict)}
            if outcomes != {"PASS", "TASK_NEGATIVE"} or not modes:
                raise Task135PolicyError("conditional outcomes/failure binding are incomplete")
            branch_map = {
                branch.get("condition", {}).get("policy_directory_state"): branch.get("outcome")
                for branch in branches if isinstance(branch, dict)
            }
            if branch_map != {"ABSENT": "TASK_NEGATIVE", "PRESENT_WITHOUT_REFERENCE_ARTIFACTS": "PASS"}:
                raise Task135PolicyError("conditional directory branches differ from frozen source semantics")
            if expectation.get("other_states") != "INVALID":
                raise Task135PolicyError("unlisted initial states must fail closed")
        else:
            raise Task135PolicyError("unsupported Pristine expectation mode")

    expected_reads = set(evidence.get("reference", {}).get("direct_output_read_case_path_pairs", []))
    actual_reads = {f"{case}:{path}" for case, path in observed_direct_output_reads}
    if actual_reads != expected_reads or len(actual_reads) != 3:
        raise Task135PolicyError("direct output reads are not fully and exactly covered")

    non_file = evidence.get("reviewed_non_file_observations")
    declared_non_file = policy.get("reviewed_non_file_observations")
    if not isinstance(non_file, list) or not isinstance(declared_non_file, list):
        raise Task135PolicyError("non-file source observations need explicit review")
    if non_file != declared_non_file:
        raise Task135PolicyError("process/directory observations differ from reviewed evidence")
    if any(not isinstance(item.get("resolution"), str) or not item["resolution"] for item in non_file):
        raise Task135PolicyError("a non-file analyzer warning lacks an explicit resolution")

    initial = policy.get("initial_state")
    audited_initial = evidence.get("initial_state")
    if not isinstance(initial, dict) or not isinstance(audited_initial, dict):
        raise Task135PolicyError("initial-state source contract is missing")
    if initial.get("sha256") != audited_initial.get("sha256"):
        raise Task135PolicyError("initial-state source identity differs from the audit")
    initial_cases = _case_map(initial.get("cases"), "policy initial-state cases")
    audited_initial_cases = _case_map(audited_initial.get("cases"), "audited initial-state cases")
    if len(initial_cases) != 5 or set(initial_cases) != set(audited_initial_cases):
        raise Task135PolicyError("policy must enumerate all five frozen initial-state cases")
    for case_id, case in initial_cases.items():
        audited = audited_initial_cases[case_id]
        if case.get("source_span_sha256") != audited.get("source_span_sha256"):
            raise Task135PolicyError("initial-state case span differs from frozen AST evidence")
        if case.get("required_outcome") != "PASS":
            raise Task135PolicyError("initial-state cases must pass; they are not task-negative scoring cases")
        if case.get("file_accesses", []) != audited.get("file_accesses", []):
            raise Task135PolicyError("initial-state path observations differ from frozen source audit")
        actual_assertions = {
            (item.get("line"), _sha(item.get("sha256"), "initial-state assertion"))
            for item in audited.get("assertion_sites", [])
            if isinstance(item, dict) and type(item.get("line")) is int
        }
        declared_assertions = {
            (item.get("line"), _sha(item.get("sha256"), "declared initial-state assertion"))
            for item in case.get("assertion_sites", [])
            if isinstance(item, dict) and type(item.get("line")) is int
        }
        if not actual_assertions or actual_assertions != declared_assertions:
            raise Task135PolicyError("policy does not enumerate complete initial-state assertions")
    if set(initial.get("expected_absent_output_path_sha256", [])) != set(expected_outputs):
        raise Task135PolicyError("all reference-created files must be predeclared absent in pristine")
    if initial.get("policy_directory_path_sha256") not in expected_dirs:
        raise Task135PolicyError("conditional directory state is not tied to the reference output")
    if initial.get("policy_directory_valid_states") != [
            "ABSENT", "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"]:
        raise Task135PolicyError("directory initial-state alternatives differ from frozen source")
    initial_file_checks = {
        item["path_sha256"]
        for case in initial_cases.values()
        for item in case.get("file_accesses", [])
        if item.get("operation") == "exists" and item.get("path_sha256") in set(expected_outputs)
    }
    if initial_file_checks != set(expected_outputs):
        raise Task135PolicyError("initial-state suite does not check every Reference output for absence")
    directory_checks = [
        case for case in initial_cases.values()
        if any(item.get("operation") == "iterdir"
               and item.get("path_sha256") == initial.get("policy_directory_path_sha256")
               for item in case.get("file_accesses", []))
    ]
    if len(directory_checks) != 1 or set(directory_checks[0].get("checked_reference_output_path_sha256", [])) != set(expected_outputs):
        raise Task135PolicyError("initial directory enumeration does not cover the exact task outputs")
    if initial.get("process_state") != "NO_MATCHING_PROCESS_REQUIRED":
        raise Task135PolicyError("initial process-state precondition is missing")

    legacy = policy.get("legacy_policy_review")
    if not isinstance(legacy, dict) or legacy.get("sha256") != "d757ff561de4991194929feeb7b91041119f1863519b6c937261f0404275966f":
        raise Task135PolicyError("Task133 legacy policy identity was not frozen for comparison")
    expected_legacy_map = {
        "db5cf8e319fc635b4f6030de5952cdd857ea7c170d47884da746d32c85f1ac03": "6c7f82c3065debab217eacf302aa6e611cf7947e5a69e524fcf0bd4a9b18660d",
        "0b879d2d0f0a0e20c6f00be8266bde5d6b5c44122fdd7d07f0aaf664a4c78bcd": "94bc878f401a8759643a6a3947592d6f63d821022784ea607d8e6415af000cf1",
        "afd35f18ea6927770ab86076208ca48eed144d5ee8c86b08f7a2d615db4a735c": "0947f786662da21f668b5b33b31dd26fa4fee3caef27557f026fe99dd2a631bb"
    }
    if legacy.get("expected_missing_output_path_sha256") != expected_legacy_map:
        raise Task135PolicyError("Task133 three legacy testcase/path bindings changed")
    if legacy.get("review_disposition") != "PATH_BINDINGS_RETAINED; FILE_NOT_FOUND_ERROR_ALLOWANCE_REMOVED":
        raise Task135PolicyError("legacy exception policy was not narrowed as reviewed")

    source_analysis = evidence.get("source_analysis")
    if not isinstance(source_analysis, dict) or source_analysis.get("unresolved_after_manual_review") != 0:
        raise Task135PolicyError("static analyzer warnings remain unresolved")
    if source_analysis.get("reviewed_non_file_warning_count") != len(non_file):
        raise Task135PolicyError("non-file analyzer warning inventory is incomplete")
    if (source_analysis.get("task134_verifier_unresolved_warning_count") != 2
            or source_analysis.get("task134_initial_state_unresolved_warning_count") != 3
            or source_analysis.get("reference_shell_parser_warning_count") != 11):
        raise Task135PolicyError("the frozen static-analyzer warning counts changed")
    if audited_ref.get("shell_parser_warning_count") != 11 or audited_ref.get("shell_parser_warnings_reconciled") is not True:
        raise Task135PolicyError("reference shell path-flow parser warnings were not reconciled")
    manual_review = evidence.get("manual_review")
    if (not isinstance(manual_review, dict)
            or manual_review.get("task134_ast_false_positives_reconciled") is not True
            or manual_review.get("reference_shell_current_directory_flow_reviewed") is not True
            or manual_review.get("reference_dynamic_file_writes") is not False
            or manual_review.get("runtime_reference_success_verified") is not False
            or manual_review.get("raw_source_or_reference_content_in_this_evidence") is not False):
        raise Task135PolicyError("review boundary or no-runtime claim is incomplete")

    return {
        "status": "PASS",
        "case_count": len(cases),
        "direct_output_read_case_path_pairs": len(actual_reads),
        "reference_file_outputs": len(expected_outputs),
        "reference_directory_outputs": len(expected_dirs),
        "all_accesses_classified": True,
        "file_not_found_error_allowed": False,
    }


def _validate_suite_shape(case_results: Mapping[str, Mapping[str, Any]], policy: Mapping[str, Any],
                          *, returncode: int, errors: int, skipped: int) -> dict[str, dict[str, Any]]:
    cases = _case_map(policy["verifier"]["cases"], "policy verifier cases")
    if set(case_results) != set(cases):
        raise Task135PolicyError("result testcase identities are incomplete or contain extras")
    if type(errors) is not int or errors != 0 or type(skipped) is not int or skipped != 0:
        raise Task135PolicyError("Verifier execution errors/skips are INVALID, not scored")
    if type(returncode) is not int:
        raise Task135PolicyError("Verifier exit code is invalid")
    for case_id, result in case_results.items():
        if not isinstance(result, Mapping) or result.get("outcome") not in {"PASS", "FAIL"}:
            raise Task135PolicyError("each testcase needs one complete PASS/FAIL outcome")
        if result.get("outcome") == "FAIL":
            if result.get("exception_type") != "AssertionError":
                raise Task135PolicyError("undeclared exception type is INVALID")
            modes = policy["verifier"]["cases"]
            mode_entries = next((item.get("allowed_failure_modes") for item in modes
                                 if item.get("case_id_sha256") == case_id), None)
            if not isinstance(mode_entries, list):
                raise Task135PolicyError("failure case has no frozen source-bound failure modes")
            allowed = {(mode["line"], mode["assertion_sha256"], mode.get("trigger_path_sha256"))
                       for mode in mode_entries}
            actual = (result.get("line"), result.get("assertion_sha256"),
                      result.get("trigger_path_sha256"))
            if actual not in allowed:
                raise Task135PolicyError("failed assertion is not the exact predeclared source site")
    return cases


def classify_pristine(policy: Mapping[str, Any], initial_state: Mapping[str, Any],
                      case_results: Mapping[str, Mapping[str, Any]], *, returncode: int,
                      errors: int = 0, skipped: int = 0) -> dict[str, Any]:
    """Classify a synthetic/future Pristine suite using exact frozen branches."""
    cases = _validate_suite_shape(case_results, policy, returncode=returncode,
                                  errors=errors, skipped=skipped)
    if not isinstance(initial_state, Mapping):
        raise Task135PolicyError("Pristine initial-state evidence is missing")
    if initial_state.get("initial_state_suite_passed") is not True:
        raise Task135PolicyError("frozen initial-state precondition suite did not pass")
    if initial_state.get("required_inputs_present") is not True:
        raise Task135PolicyError("required task inputs are missing; this is INVALID, not reward 0")
    if initial_state.get("all_reference_files_absent") is not True:
        raise Task135PolicyError("required Reference outputs were not absent in Pristine")
    if initial_state.get("matching_process_absent") is not True:
        raise Task135PolicyError("Pristine process-state precondition failed")
    directory_state = initial_state.get("policy_directory_state")
    if directory_state not in {"ABSENT", "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"}:
        raise Task135PolicyError("Pristine policy directory is outside the frozen initial-state contract")
    if initial_state.get("policy_directory_target_artifacts_absent") is not True:
        raise Task135PolicyError("policy directory contains a Reference artifact; initial state is invalid")

    failed: set[str] = set()
    for case_id, case in cases.items():
        expectation = case["pristine_expectation"]
        mode = expectation["mode"]
        expected = "FAIL" if mode == "TASK_NEGATIVE" else "PASS"
        if mode == "CONDITIONAL_ON_INITIAL_STATE":
            branch = next((item for item in expectation["branches"]
                           if item["condition"]["policy_directory_state"] == directory_state), None)
            if branch is None:
                raise Task135PolicyError("no Pristine expectation matches the observed directory state")
            expected = "FAIL" if branch["outcome"] == "TASK_NEGATIVE" else "PASS"
        result = case_results[case_id]
        if result["outcome"] != expected:
            raise Task135PolicyError("observed Pristine case outcome differs from the frozen policy")
        if expected == "FAIL":
            failed.add(case_id)
    expected_returncode = 1 if failed else 0
    if returncode != expected_returncode:
        raise Task135PolicyError("pytest exit code disagrees with the complete Pristine case outcomes")
    if not failed:
        raise Task135PolicyError("Pristine contains no task-negative result and cannot receive reward 0")
    return {"status": "VALID_NEGATIVE", "reward": 0, "failed_case_ids": sorted(failed),
            "passed_case_ids": sorted(set(cases) - failed)}


def classify_reference(policy: Mapping[str, Any], case_results: Mapping[str, Mapping[str, Any]],
                       *, returncode: int, errors: int = 0, skipped: int = 0,
                       initial_state: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Return reward 1 only when every frozen testcase passes completely."""
    if not isinstance(initial_state, Mapping) or initial_state.get("initial_state_suite_passed") is not True:
        raise Task135PolicyError("Reference pre-action initial-state evidence is missing or invalid")
    if initial_state.get("matches_pristine_snapshot") is not True:
        raise Task135PolicyError("Reference pre-action state differs from the qualified Pristine state")
    if initial_state.get("required_inputs_present") is not True or initial_state.get("all_reference_files_absent") is not True:
        raise Task135PolicyError("Reference pre-action input/output state violates the frozen initial-state contract")
    if initial_state.get("matching_process_absent") is not True:
        raise Task135PolicyError("Reference pre-action process-state precondition failed")
    cases = _validate_suite_shape(case_results, policy, returncode=returncode,
                                  errors=errors, skipped=skipped)
    if returncode != 0 or any(result["outcome"] != "PASS" for result in case_results.values()):
        raise Task135PolicyError("Reference is VALID_POSITIVE only when every frozen case passes")
    return {"status": "VALID_POSITIVE", "reward": 1, "case_count": len(cases)}


def validate_reset_snapshots(pristine: Mapping[str, Any], reset_01: Mapping[str, Any],
                             reset_02: Mapping[str, Any]) -> dict[str, Any]:
    """Compare normalized snapshot identities; no task environment is launched here."""
    snapshots = (pristine, reset_01, reset_02)
    if any(not isinstance(item, Mapping) for item in snapshots):
        raise Task135PolicyError("all three normalized snapshot records are required")
    digests = [item.get("normalized_snapshot_sha256") for item in snapshots]
    for digest in digests:
        _sha(digest, "normalized snapshot")
    if len(set(digests)) != 1:
        raise Task135PolicyError("Reset normalized state differs from Pristine")
    return {"status": "RESET_MATCH", "snapshot_count": 3, "normalized_snapshot_sha256": digests[0]}
