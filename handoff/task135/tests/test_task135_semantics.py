from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "handoff/task135/runtime"))

from task135_semantics import (  # noqa: E402
    Task135PolicyError,
    classify_pristine,
    classify_reference,
    validate_reset_snapshots,
    validate_static_policy,
)


POLICY_PATH = ROOT / "handoff/task135/config/TASK135_INDEX135_FROZEN_POLICY.json"
EVIDENCE_PATH = ROOT / "handoff/task135/config/TASK135_STATIC_COVERAGE_EVIDENCE.json"
POLICY = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
EVIDENCE = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
CASES = {item["case_id_sha256"]: item for item in POLICY["verifier"]["cases"]}


def _pristine_results(directory_state: str) -> dict[str, dict[str, object]]:
    results: dict[str, dict[str, object]] = {}
    for case_id, case in CASES.items():
        expected = case["pristine_expectation"]["mode"]
        if expected == "CONDITIONAL_ON_INITIAL_STATE":
            branch = next(
                item for item in case["pristine_expectation"]["branches"]
                if item["condition"]["policy_directory_state"] == directory_state
            )
            expected = branch["outcome"]
        if expected == "TASK_NEGATIVE":
            mode = case["allowed_failure_modes"][0]
            results[case_id] = {
                "outcome": "FAIL",
                "exception_type": mode["exception_type"],
                "line": mode["line"],
                "assertion_sha256": mode["assertion_sha256"],
                "trigger_path_sha256": mode["trigger_path_sha256"],
            }
        else:
            results[case_id] = {"outcome": "PASS"}
    return results


def _initial_state(directory_state: str = "ABSENT") -> dict[str, object]:
    return {
        "initial_state_suite_passed": True,
        "required_inputs_present": True,
        "all_reference_files_absent": True,
        "matching_process_absent": True,
        "policy_directory_state": directory_state,
        "policy_directory_target_artifacts_absent": True,
    }


class StaticPolicyTests(unittest.TestCase):
    def test_complete_frozen_source_and_provenance_contract(self) -> None:
        result = validate_static_policy(POLICY, EVIDENCE)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["case_count"], 5)
        self.assertEqual(result["direct_output_read_case_path_pairs"], 3)
        self.assertFalse(result["file_not_found_error_allowed"])

    def test_missing_verifier_path_binding_is_rejected(self) -> None:
        policy = copy.deepcopy(POLICY)
        policy["verifier"]["cases"][0]["file_accesses"].pop()
        with self.assertRaises(Task135PolicyError):
            validate_static_policy(policy, EVIDENCE)

    def test_unreviewed_dynamic_path_is_rejected(self) -> None:
        policy = copy.deepcopy(POLICY)
        policy["verifier"]["cases"][0]["file_accesses"].append(
            {"line": 160, "operation": "dynamic:Path.open", "path_sha256": "a" * 64}
        )
        with self.assertRaises(Task135PolicyError):
            validate_static_policy(policy, EVIDENCE)

    def test_unproven_preexisting_input_cannot_enter_negative_allowlist(self) -> None:
        policy = copy.deepcopy(POLICY)
        policy["verifier"]["cases"][0]["preexisting_input_path_sha256"] = ["b" * 64]
        with self.assertRaises(Task135PolicyError):
            validate_static_policy(policy, EVIDENCE)

    def test_missing_frozen_case_identity_is_rejected(self) -> None:
        policy = copy.deepcopy(POLICY)
        policy["verifier"]["cases"].pop()
        policy["verifier"]["expected_case_count"] = 4
        with self.assertRaises(Task135PolicyError):
            validate_static_policy(policy, EVIDENCE)

    def test_assertion_site_cannot_be_rebound_to_another_line(self) -> None:
        policy = copy.deepcopy(POLICY)
        policy["verifier"]["cases"][0]["allowed_failure_modes"][0]["line"] = 103
        with self.assertRaises(Task135PolicyError):
            validate_static_policy(policy, EVIDENCE)

    def test_frozen_source_tree_mismatch_is_rejected(self) -> None:
        evidence = copy.deepcopy(EVIDENCE)
        evidence["source_tree_match"] = False
        with self.assertRaises(Task135PolicyError):
            validate_static_policy(POLICY, evidence)


class SyntheticPristineTests(unittest.TestCase):
    def test_absent_output_files_are_negative_at_exact_assertions(self) -> None:
        result = classify_pristine(
            POLICY, _initial_state("ABSENT"), _pristine_results("ABSENT"), returncode=1
        )
        self.assertEqual(result["status"], "VALID_NEGATIVE")
        self.assertEqual(result["reward"], 0)
        self.assertEqual(len(result["failed_case_ids"]), 4)

    def test_existing_directory_without_task_artifacts_is_allowed(self) -> None:
        result = classify_pristine(
            POLICY,
            _initial_state("PRESENT_WITHOUT_REFERENCE_ARTIFACTS"),
            _pristine_results("PRESENT_WITHOUT_REFERENCE_ARTIFACTS"),
            returncode=1,
        )
        self.assertEqual(result["reward"], 0)
        directory_case = next(
            case_id for case_id, case in CASES.items()
            if case["pristine_expectation"]["mode"] == "CONDITIONAL_ON_INITIAL_STATE"
        )
        self.assertIn(directory_case, result["passed_case_ids"])

    def test_directory_absence_is_a_negative_but_not_an_environment_error(self) -> None:
        results = _pristine_results("ABSENT")
        outcome = classify_pristine(POLICY, _initial_state("ABSENT"), results, returncode=1)
        directory_case = next(
            case_id for case_id, case in CASES.items()
            if case["pristine_expectation"]["mode"] == "CONDITIONAL_ON_INITIAL_STATE"
        )
        self.assertIn(directory_case, outcome["failed_case_ids"])

    def test_required_input_missing_is_invalid_not_reward_zero(self) -> None:
        state = _initial_state()
        state["required_inputs_present"] = False
        with self.assertRaises(Task135PolicyError):
            classify_pristine(POLICY, state, _pristine_results("ABSENT"), returncode=1)

    def test_directory_containing_task_output_is_invalid(self) -> None:
        state = _initial_state("PRESENT_WITH_REFERENCE_ARTIFACTS")
        state["policy_directory_target_artifacts_absent"] = False
        with self.assertRaises(Task135PolicyError):
            classify_pristine(POLICY, state, _pristine_results("ABSENT"), returncode=1)

    def test_file_not_found_error_is_never_a_pristine_negative(self) -> None:
        results = _pristine_results("ABSENT")
        case_id = next(
            case_id for case_id, case in CASES.items()
            if case["pristine_expectation"]["mode"] == "TASK_NEGATIVE"
        )
        results[case_id]["exception_type"] = "FileNotFoundError"
        with self.assertRaises(Task135PolicyError):
            classify_pristine(POLICY, _initial_state(), results, returncode=1)

    def test_fixture_collection_error_or_skip_is_invalid(self) -> None:
        with self.assertRaises(Task135PolicyError):
            classify_pristine(POLICY, _initial_state(), _pristine_results("ABSENT"), returncode=1, errors=1)
        with self.assertRaises(Task135PolicyError):
            classify_pristine(POLICY, _initial_state(), _pristine_results("ABSENT"), returncode=1, skipped=1)

    def test_pytest_returncode_must_match_actual_cases(self) -> None:
        with self.assertRaises(Task135PolicyError):
            classify_pristine(POLICY, _initial_state(), _pristine_results("ABSENT"), returncode=0)


class SyntheticReferenceAndResetTests(unittest.TestCase):
    def test_reference_gets_reward_only_when_all_five_cases_pass(self) -> None:
        results = {case_id: {"outcome": "PASS"} for case_id in CASES}
        state = {
            "initial_state_suite_passed": True,
            "required_inputs_present": True,
            "all_reference_files_absent": True,
            "matches_pristine_snapshot": True,
            "matching_process_absent": True,
        }
        result = classify_reference(POLICY, results, returncode=0, initial_state=state)
        self.assertEqual((result["status"], result["reward"]), ("VALID_POSITIVE", 1))

    def test_reference_failure_or_missing_state_never_gets_reward(self) -> None:
        results = {case_id: {"outcome": "PASS"} for case_id in CASES}
        state = {
            "initial_state_suite_passed": True,
            "matches_pristine_snapshot": True,
            "matching_process_absent": True,
        }
        results[next(iter(results))] = {"outcome": "FAIL", "exception_type": "AssertionError", "line": 98,
                                       "assertion_sha256": "6fc9afe7b1985d3e11a70f4808a7dda7041cd79f41ba978d55f17c771949e9bf",
                                       "trigger_path_sha256": "94bc878f401a8759643a6a3947592d6f63d821022784ea607d8e6415af000cf1"}
        with self.assertRaises(Task135PolicyError):
            classify_reference(POLICY, results, returncode=1, initial_state=state)
        with self.assertRaises(Task135PolicyError):
            classify_reference(POLICY, {case_id: {"outcome": "PASS"} for case_id in CASES}, returncode=0)

    def test_reference_collection_error_or_skip_is_invalid(self) -> None:
        results = {case_id: {"outcome": "PASS"} for case_id in CASES}
        state = {"initial_state_suite_passed": True, "required_inputs_present": True,
                 "all_reference_files_absent": True, "matches_pristine_snapshot": True,
                 "matching_process_absent": True}
        with self.assertRaises(Task135PolicyError):
            classify_reference(POLICY, results, returncode=0, errors=1, initial_state=state)
        with self.assertRaises(Task135PolicyError):
            classify_reference(POLICY, results, returncode=0, skipped=1, initial_state=state)

    def test_two_reset_snapshots_must_match_pristine(self) -> None:
        a = {"normalized_snapshot_sha256": "a" * 64}
        b = {"normalized_snapshot_sha256": "a" * 64}
        c = {"normalized_snapshot_sha256": "a" * 64}
        self.assertEqual(validate_reset_snapshots(a, b, c)["status"], "RESET_MATCH")
        with self.assertRaises(Task135PolicyError):
            validate_reset_snapshots(a, b, {"normalized_snapshot_sha256": "b" * 64})


if __name__ == "__main__":
    unittest.main(verbosity=2)
