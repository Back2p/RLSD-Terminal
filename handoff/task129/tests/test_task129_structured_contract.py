from __future__ import annotations

import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "handoff/task129/runtime"
sys.path.insert(0, str(RUNTIME))

import task129_verifier_contract as contract


def junit(cases: str, *, tests: int = 4, failures: int = 0, errors: int = 0, skipped: int = 0) -> str:
    suite = (f'<testsuites tests="{tests}" failures="{failures}" errors="{errors}" skipped="{skipped}">'
             f'<testsuite name="pytest" tests="{tests}" failures="{failures}" errors="{errors}" skipped="{skipped}">'
             f'{cases}</testsuite></testsuites>')
    return suite


def passed_cases(count: int = 4) -> str:
    return "".join(f'<testcase classname="test_case" name="test_{i}" time="0.001" />' for i in range(count))


def failed_cases(count: int = 4, kind: str = "AssertionError") -> str:
    if kind == "AssertionError":
        marker = '<failure message="AssertionError: synthetic expected failure">E AssertionError: synthetic expected failure</failure>'
    else:
        marker = f'<failure type="{kind}" message="synthetic expected failure">{kind}: synthetic expected failure</failure>'
    return "".join(
        f'<testcase classname="test_case" name="test_{i}" time="0.001">{marker}</testcase>'
        for i in range(count)
    )


class Task129StructuredVerifierContractTests(unittest.TestCase):
    def test_four_passes_produce_positive_reward_and_warnings_are_ignored(self):
        result = contract.classify_result(
            junit_xml=junit(passed_cases()), returncode=0,
            stdout="============================== 4 passed, 2 warnings in 0.08s ==============================\n",
        )
        self.assertEqual((result["status"], result["reward"]), ("VALID_POSITIVE", "1"))
        self.assertEqual(result["console"]["warnings"], 2)

    def test_four_assertion_failures_produce_negative_reward(self):
        result = contract.classify_result(
            junit_xml=junit(failed_cases(), failures=4), returncode=1,
            stdout="============================== 4 failed in 0.08s ==============================\n",
        )
        self.assertEqual((result["status"], result["reward"]), ("VALID_NEGATIVE", "0"))

    def test_collection_or_import_error_never_gets_reward(self):
        xml = junit(
            '<testcase classname="test_case" name="test_case.py"><error type="ImportError" message="collection failed" /></testcase>',
            tests=1, errors=1,
        )
        result = contract.classify_result(
            junit_xml=xml, returncode=2,
            stdout="========================= 2 warnings, 1 error in 0.01s =========================\n",
        )
        self.assertEqual(result["status"], "INVALID_EXECUTION_ERROR")
        self.assertEqual(result["console"]["warnings"], 2)
        self.assertIsNone(result["reward"])

    def test_collection_error_with_empty_pytest_classname_is_execution_error(self):
        xml = junit(
            '<testcase classname="" name="test_case.py"><error type="SyntaxError" message="collection failed" /></testcase>',
            tests=1, errors=1,
        )
        result = contract.classify_result(
            junit_xml=xml, returncode=2,
            stdout="============================== 1 error in 0.01s ==============================\n",
        )
        self.assertEqual(result["status"], "INVALID_EXECUTION_ERROR")
        self.assertIsNone(result["reward"])

    def test_incomplete_identity_without_error_is_never_scored(self):
        xml = junit('<testcase classname="" name="test_0" />', tests=1)
        result = contract.classify_result(
            junit_xml=xml, returncode=0,
            stdout="============================== 1 passed in 0.01s ==============================\n",
        )
        self.assertEqual(result["status"], "INVALID_TEST_IDENTITY")
        self.assertIsNone(result["reward"])

    def test_non_assertion_failure_is_invalid(self):
        result = contract.classify_result(
            junit_xml=junit(failed_cases(kind="RuntimeError"), failures=4), returncode=1,
            stdout="============================== 4 failed in 0.08s ==============================\n",
        )
        self.assertEqual(result["status"], "INVALID_EXIT_OR_MIXED_RESULT")
        self.assertIsNone(result["reward"])

    def test_three_cases_are_invalid_even_when_all_pass(self):
        result = contract.classify_result(
            junit_xml=junit(passed_cases(3), tests=3), returncode=0,
            stdout="============================== 3 passed in 0.08s ==============================\n",
        )
        self.assertEqual(result["status"], "INVALID_TEST_COUNT")
        self.assertIsNone(result["reward"])

    def test_missing_or_corrupt_xml_is_invalid(self):
        missing = contract.classify_result(junit_xml=None, returncode=0, stdout="")
        corrupt = contract.classify_result(junit_xml="<testsuites>", returncode=0, stdout="")
        self.assertEqual(missing["status"], "INVALID_XML_MISSING")
        self.assertEqual(corrupt["status"], "INVALID_XML")

    def test_xml_counters_must_match_case_elements(self):
        with self.assertRaises(contract.VerifierContractError):
            contract.parse_junit_xml(junit(passed_cases(), failures=1))

    def test_console_and_junit_must_agree(self):
        result = contract.classify_result(
            junit_xml=junit(passed_cases()), returncode=0,
            stdout=("============================== 4 passed in 0.08s ==============================\n"
                    "============================== 4 failed in 0.08s ==============================\n"),
        )
        self.assertEqual(result["status"], "INVALID_CONSOLE_SUMMARY")
        self.assertIsNone(result["reward"])

    def test_exit_code_must_match_xml_and_console(self):
        result = contract.classify_result(
            junit_xml=junit(passed_cases()), returncode=1,
            stdout="============================== 4 passed in 0.08s ==============================\n",
        )
        self.assertEqual(result["status"], "INVALID_EXIT_OR_MIXED_RESULT")
        self.assertIsNone(result["reward"])

    def test_duplicate_testcase_identities_reject_and_incomplete_identity_is_flagged(self):
        duplicate = passed_cases(2).replace('name="test_1"', 'name="test_0"')
        with self.assertRaises(contract.VerifierContractError):
            contract.parse_junit_xml(junit(duplicate, tests=2))
        incomplete = junit('<testcase name="test_0" />', tests=1)
        self.assertFalse(contract.parse_junit_xml(incomplete)["identity_complete"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
