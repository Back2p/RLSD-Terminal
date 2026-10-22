from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from task137_contract import (Task137ContractError, classify_result,
                              pytest_trace_lineno_to_source_line, validate_config)
from task137_policy import testcase_function_inventory
import task137_runner as runner


IDENTITY = {
    "uid": 0, "gid": 0, "home": "/home/user",
    "capabilities": ["DAC_OVERRIDE"],
    "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2", "CapInh": "0x0", "CapBnd": "0x2"},
    "privilege_mode": "container-root-single-capability",
}
FRAME_PATH = "/tests/test_final_state.py"


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class Task137ContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "fixture").mkdir()
        self.config, self.sources = runner._synthetic_config(
            self.root / "fixture", {"container_identity": IDENTITY})
        self.verifier = self.sources["verifier"]
        self.functions = testcase_function_inventory(self.verifier)
        self.cases = {item["test_function"]: item
                      for item in self.config["semantic_audit"]["policy"]["verifier_cases"]}

    def test_pytest_trace_line_is_converted_to_one_based_source_line(self):
        self.assertEqual(pytest_trace_lineno_to_source_line(0), 1)
        self.assertEqual(pytest_trace_lineno_to_source_line(8), 9)

    def test_invalid_pytest_trace_line_is_rejected(self):
        for value in (-1, True, 1.5):
            with self.subTest(value=value), self.assertRaises(Task137ContractError):
                pytest_trace_lineno_to_source_line(value)

    def _make_result(self, *, phase="pristine", directory_state="ABSENT",
                     outcomes=None, line_overrides=None, exception_overrides=None,
                     frame_path=FRAME_PATH, path_state_override=None,
                     junit_error_case=None, console_override=None,
                     returncode_override=None, warnings=0,
                     call_report_override="__auto__"):
        outcomes = dict(outcomes or {})
        line_overrides = dict(line_overrides or {})
        exception_overrides = dict(exception_overrides or {})
        if phase == "reference":
            for function in self.functions.values():
                outcomes.setdefault(function, "passed")
            expected_returncode = 0
        else:
            expected_returncode = 1
            for function, case in self.cases.items():
                expectation = case["pristine_expectation"]
                negative = expectation == "TASK_NEGATIVE"
                if isinstance(expectation, dict):
                    branches = expectation["branches"]
                    selected = next(branch for branch in branches
                                    if branch["condition"]["policy_directory_state"] == directory_state)
                    negative = selected["outcome"] == "TASK_NEGATIVE"
                outcomes.setdefault(function, "failed" if negative else "passed")

        rows = []
        records = []
        for case_id in self.config["verifier"]["expected_case_id_sha256"]:
            function = self.functions[case_id]
            outcome = outcomes[function]
            if function == junit_error_case:
                rows.append((function, "error", "RuntimeError"))
                continue
            if outcome == "failed":
                case = self.cases[function]
                mode = case["allowed_failure_modes"][0]
                line = line_overrides.get(function, mode["line"])
                exception = exception_overrides.get(function, "AssertionError")
                rows.append((function, "failure", exception))
                frames = [{"filename": frame_path, "lineno": line, "function": function}]
            else:
                rows.append((function, None, None))
                exception, frames = None, []
            identity = f"test_final_state::{function}"
            records.append({
                "schema": "TASK137_PYTEST_CALL_REPORT_V1",
                "case_id_sha256": _sha(identity), "case_identity": identity,
                "test_function": function, "when": "call", "outcome": outcome,
                "exception_type": exception, "source_frames": frames,
            })

        failures = sum(kind == "failure" for _, kind, _ in rows)
        errors = sum(kind == "error" for _, kind, _ in rows)
        passed = len(rows) - failures - errors
        xml_cases = []
        for function, kind, exception in rows:
            xml_cases.append(
                f'<testcase classname="test_final_state" name="{function}">'
                + (f'<{kind} type="{exception}" message="synthetic {exception}" />' if kind else "")
                + "</testcase>")
        xml = (f'<testsuite tests="{len(rows)}" failures="{failures}" errors="{errors}" skipped="0">'
               + "".join(xml_cases) + "</testsuite>")
        summary_items = []
        for count, label in ((passed, "passed"), (failures, "failed"), (errors, "errors")):
            if count:
                summary_items.append(f"{count} {label}")
        if warnings:
            summary_items.append(f"{warnings} warnings")
        stdout = "========================== " + ", ".join(summary_items) + " in 0.01s ==========================\n"
        if console_override is not None:
            stdout = console_override
        path_state = path_state_override or {
            "status": "PASS", "directory_state": directory_state,
            "output_states": {digest: "ABSENT" for digest in
                              self.config["semantic_audit"]["policy"]["reference"]["created_file_path_sha256"]},
        }
        call_report = "".join(json.dumps(record, sort_keys=True) + "\n" for record in records)
        if call_report_override != "__auto__":
            call_report = call_report_override
        return classify_result(
            config=self.config, junit_xml=xml, returncode=(
                expected_returncode if returncode_override is None else returncode_override),
            stdout=stdout, phase=phase,
            call_report_jsonl=call_report,
            path_state=path_state if phase == "pristine" else None,
            directory_state=directory_state if phase == "pristine" else None,
            verifier_source_path=str(self.verifier), source_frame_path=FRAME_PATH,
        )

    def test_policy_is_task137_synthetic_and_complete(self):
        validate_config(self.config)
        cases = self.config["semantic_audit"]["policy"]["verifier_cases"]
        self.assertEqual(len(cases), 5)
        self.assertEqual({case["test_function"] for case in cases}, set(self.functions.values()))
        self.assertEqual(self.config["formal_claim_created"], False)
        self.assertTrue(self.config["task_id"].startswith("synthetic-"))

    def test_pristine_absent_directory_requires_three_output_and_directory_assertions(self):
        result = self._make_result(directory_state="ABSENT")
        self.assertEqual((result["status"], result["reward"]), ("VALID_NEGATIVE", "0"))
        self.assertEqual(len(result["per_case_outcomes"]), 5)
        self.assertEqual(sum(value == "FAILED_TASK_NEGATIVE"
                             for value in result["per_case_outcomes"].values()), 4)

    def test_pristine_existing_directory_without_artifacts_has_conditional_pass(self):
        result = self._make_result(directory_state="PRESENT_WITHOUT_REFERENCE_ARTIFACTS")
        self.assertEqual((result["status"], result["reward"]), ("VALID_NEGATIVE", "0"))
        directory_case = next(case["case_id_sha256"] for case in
                              self.config["semantic_audit"]["policy"]["verifier_cases"]
                              if case["test_function"] == "test_directory_conditional")
        self.assertEqual(result["per_case_outcomes"][directory_case], "PASSED")

    def test_reference_is_valid_only_when_every_case_passes(self):
        result = self._make_result(phase="reference")
        self.assertEqual((result["status"], result["reward"]), ("VALID_POSITIVE", "1"))
        outcomes = {function: "passed" for function in self.functions.values()}
        outcomes["test_output_1"] = "failed"
        self.assertNotEqual(self._make_result(phase="reference", outcomes=outcomes)["reward"], "1")

    def test_wrong_assertion_line_is_rejected(self):
        result = self._make_result(line_overrides={"test_output_1": 999})
        self.assertEqual(result["status"], "INVALID_UNEXPECTED_FAILURE_SEMANTICS")
        self.assertIsNone(result["reward"])

    def test_wrong_source_frame_path_is_rejected(self):
        result = self._make_result(frame_path="/tmp/forged_test_final_state.py")
        self.assertEqual(result["status"], "INVALID_UNEXPECTED_FAILURE_SEMANTICS")

    def test_unexpected_exception_is_rejected(self):
        result = self._make_result(exception_overrides={"test_output_1": "FileNotFoundError"})
        self.assertNotEqual(result["reward"], "0")

    def test_directory_failure_path_cannot_be_rebound_to_another_output(self):
        case = self.cases["test_directory_conditional"]
        original = case["allowed_failure_modes"][0]["trigger_path_sha256"]
        other = self.config["semantic_audit"]["policy"]["reference"]["created_file_path_sha256"][0]
        self.assertNotEqual(other, original)
        case["allowed_failure_modes"][0]["trigger_path_sha256"] = other
        result = self._make_result(directory_state="ABSENT")
        self.assertEqual(result["status"], "INVALID_UNEXPECTED_FAILURE_SEMANTICS")

    def test_pristine_path_state_rejects_present_output_or_unknown_directory(self):
        present = {"status": "PASS", "directory_state": "ABSENT",
                   "output_states": {digest: "PRESENT" for digest in
                                     self.config["semantic_audit"]["policy"]["reference"]["created_file_path_sha256"]}}
        self.assertEqual(self._make_result(path_state_override=present)["status"],
                         "INVALID_INITIAL_PATH_STATE")
        invalid = {"status": "PASS", "directory_state": "SYMLINK",
                   "output_states": {digest: "ABSENT" for digest in
                                     self.config["semantic_audit"]["policy"]["reference"]["created_file_path_sha256"]}}
        self.assertEqual(self._make_result(path_state_override=invalid)["status"],
                         "INVALID_INITIAL_PATH_STATE")

    def test_console_junit_returncode_and_warning_contract(self):
        self.assertEqual(self._make_result(warnings=2)["reward"], "0")
        mismatch = self._make_result(console_override="========================== 5 passed in 0.01s ==========================\n")
        self.assertEqual(mismatch["status"], "INVALID_RESULT_MISMATCH")
        bad_rc = self._make_result(returncode_override=0)
        self.assertEqual(bad_rc["status"], "INVALID_PRISTINE_CASE_OUTCOME")

    def test_fixture_or_collection_error_is_invalid(self):
        result = self._make_result(junit_error_case="test_process_state_contract")
        self.assertIsNone(result["reward"])
        self.assertTrue(result["status"].startswith("INVALID_"))

    def test_changed_verifier_source_is_rejected_even_if_reports_match(self):
        self.verifier.write_text(self.verifier.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
        result = self._make_result()
        self.assertEqual(result["status"], "INVALID_VERIFIER_SOURCE")

    def test_missing_call_report_is_invalid(self):
        result = self._make_result(call_report_override=None)
        self.assertIsNone(result["reward"])
        self.assertEqual(result["status"], "INVALID_STRUCTURED_RESULT")


if __name__ == "__main__":
    unittest.main()
