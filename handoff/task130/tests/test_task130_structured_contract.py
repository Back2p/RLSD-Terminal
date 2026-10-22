from __future__ import annotations

import html
import hashlib
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "handoff/task130/runtime"
sys.path.insert(0, str(RUNTIME))

import task130_verifier_contract as contract


def case_id(name: str) -> str:
    return contract.sha256_text(f"test_case::{name}")


SYNTHETIC_IDS = [case_id(f"test_case_{index}") for index in range(4)]


def junit(cases: str, *, tests: int = 4, failures: int = 0, errors: int = 0,
          skipped: int = 0) -> str:
    return (
        f'<testsuites tests="{tests}" failures="{failures}" errors="{errors}" skipped="{skipped}">'
        f'<testsuite name="pytest" tests="{tests}" failures="{failures}" errors="{errors}" skipped="{skipped}">'
        f'{cases}</testsuite></testsuites>'
    )


def passed_cases(count: int = 4, *, start: int = 0) -> str:
    return "".join(
        f'<testcase classname="test_case" name="test_case_{index}" time="0.001" />'
        for index in range(start, start + count)
    )


def assertion_failure_case(index: int) -> str:
    return (
        f'<testcase classname="test_case" name="test_case_{index}" time="0.001">'
        '<failure type="AssertionError" message="synthetic expected failure">'
        'AssertionError: synthetic expected failure</failure></testcase>'
    )


def missing_output_case(index: int, target: str) -> str:
    message = f"FileNotFoundError: [Errno 2] No such file or directory: {target!r}"
    return (
        f'<testcase classname="test_case" name="test_case_{index}" time="0.001">'
        f'<failure type="FileNotFoundError" message="{html.escape(message, quote=True)}">'
        f'{html.escape(message)}</failure></testcase>'
    )


def summary(body: str) -> str:
    return f"============================== {body} ==============================\n"


class Task130StructuredVerifierContractTests(unittest.TestCase):
    def classify(self, xml: str | None, rc: int, stdout: str, *, phase: str = "pristine",
                 ids: list[str] | None = None, allowlist: dict[str, str] | None = None):
        return contract.classify_result(
            junit_xml=xml, returncode=rc, stdout=stdout, phase=phase,
            expected_case_id_sha256=SYNTHETIC_IDS if ids is None else ids,
            negative_absence_allowlist=allowlist, expected_count=4,
        )

    def test_four_passes_produce_positive_reward_and_warnings_are_ignored(self):
        result = self.classify(
            junit(passed_cases()), 0,
            summary("4 passed, 2 warnings in 0.08s"), phase="reference",
        )
        self.assertEqual((result["status"], result["reward"]), ("VALID_POSITIVE", "1"))
        self.assertEqual(result["console"]["warnings"], 2)

    def test_four_assertion_failures_produce_pristine_negative_reward(self):
        xml = junit("".join(assertion_failure_case(i) for i in range(4)), failures=4)
        result = self.classify(xml, 1, summary("4 failed in 0.08s"))
        self.assertEqual((result["status"], result["reward"]), ("VALID_NEGATIVE", "0"))

    def test_audited_missing_outputs_and_assertions_produce_pristine_negative_reward(self):
        paths = {
            2: "/home/user/synthetic-output-a.txt",
            3: "/home/user/synthetic-output-b.txt",
        }
        cases = assertion_failure_case(0) + assertion_failure_case(1)
        cases += missing_output_case(2, paths[2]) + missing_output_case(3, paths[3])
        allowlist = {
            SYNTHETIC_IDS[index]: hashlib.sha256(path.encode()).hexdigest()
            for index, path in paths.items()
        }
        result = self.classify(
            junit(cases, failures=4), 1, summary("4 failed in 0.08s"), allowlist=allowlist,
        )
        self.assertEqual((result["status"], result["reward"]), ("VALID_NEGATIVE", "0"))
        self.assertNotIn(paths[2], repr(result))
        self.assertNotIn(paths[3], repr(result))

    def test_unapproved_file_absence_is_invalid(self):
        path = "/home/user/unapproved-input.txt"
        cases = missing_output_case(0, path) + "".join(assertion_failure_case(i) for i in range(1, 4))
        result = self.classify(junit(cases, failures=4), 1, summary("4 failed in 0.08s"))
        self.assertEqual(result["status"], "INVALID_EXIT_OR_MIXED_RESULT")
        self.assertIsNone(result["reward"])

    def test_wrong_allowed_path_or_wrong_testcase_cannot_be_scored(self):
        approved = "/home/user/expected-output.txt"
        observed = "/home/user/different-output.txt"
        cases = missing_output_case(2, observed) + assertion_failure_case(0)
        cases += assertion_failure_case(1) + assertion_failure_case(3)
        policy = {SYNTHETIC_IDS[2]: hashlib.sha256(approved.encode()).hexdigest()}
        result = self.classify(junit(cases, failures=4), 1, summary("4 failed in 0.08s"), allowlist=policy)
        self.assertEqual(result["status"], "INVALID_EXIT_OR_MIXED_RESULT")

    def test_missing_output_exception_is_never_a_reference_negative(self):
        path = "/home/user/synthetic-output.txt"
        cases = missing_output_case(2, path) + assertion_failure_case(0)
        cases += assertion_failure_case(1) + assertion_failure_case(3)
        policy = {SYNTHETIC_IDS[2]: hashlib.sha256(path.encode()).hexdigest()}
        result = self.classify(
            junit(cases, failures=4), 1, summary("4 failed in 0.08s"),
            phase="reference", allowlist={},
        )
        self.assertEqual(result["status"], "INVALID_EXIT_OR_MIXED_RESULT")
        self.assertIsNone(result["reward"])

    def test_execution_errors_never_get_reward(self):
        cases = (
            '<testcase classname="test_case" name="test_case_0">'
            '<error type="FileNotFoundError" message="fixture setup failed" /></testcase>'
            + passed_cases(3, start=1)
        )
        result = self.classify(
            junit(cases, errors=1), 1,
            summary("3 passed, 1 error in 0.08s"),
        )
        self.assertEqual(result["status"], "INVALID_EXECUTION_ERROR")
        self.assertIsNone(result["reward"])

    def test_collection_or_import_error_never_gets_reward(self):
        xml = junit(
            '<testcase classname="test_case" name="test_case.py">'
            '<error type="ImportError" message="collection failed" /></testcase>',
            tests=1, errors=1,
        )
        result = self.classify(
            xml, 2, summary("2 warnings, 1 error in 0.01s"), ids=[case_id("test_case.py")],
        )
        self.assertEqual(result["status"], "INVALID_EXECUTION_ERROR")
        self.assertIsNone(result["reward"])

    def test_incomplete_identity_without_error_is_never_scored(self):
        xml = junit('<testcase classname="" name="test_case_0" />', tests=1)
        result = self.classify(xml, 0, summary("1 passed in 0.01s"), ids=[case_id("test_case_0")])
        self.assertEqual(result["status"], "INVALID_TEST_IDENTITY")
        self.assertIsNone(result["reward"])

    def test_three_cases_are_invalid_even_when_all_pass(self):
        result = self.classify(
            junit(passed_cases(3), tests=3), 0, summary("3 passed in 0.08s"), ids=SYNTHETIC_IDS[:3],
        )
        self.assertEqual(result["status"], "INVALID_TEST_COUNT")
        self.assertIsNone(result["reward"])

    def test_missing_or_corrupt_xml_is_invalid(self):
        missing = self.classify(None, 0, "", phase="reference")
        corrupt = self.classify("<testsuites>", 0, "", phase="reference")
        self.assertEqual(missing["status"], "INVALID_XML_MISSING")
        self.assertEqual(corrupt["status"], "INVALID_XML")

    def test_xml_counters_must_match_case_elements(self):
        with self.assertRaises(contract.VerifierContractError):
            contract.parse_junit_xml(junit(passed_cases(), failures=1))

    def test_console_and_junit_must_agree(self):
        result = self.classify(
            junit(passed_cases()), 0,
            summary("4 passed in 0.08s") + summary("4 failed in 0.08s"), phase="reference",
        )
        self.assertEqual(result["status"], "INVALID_CONSOLE_SUMMARY")
        self.assertIsNone(result["reward"])

    def test_exit_code_must_match_xml_and_console(self):
        result = self.classify(
            junit(passed_cases()), 1, summary("4 passed in 0.08s"), phase="reference",
        )
        self.assertEqual(result["status"], "INVALID_EXIT_OR_MIXED_RESULT")
        self.assertIsNone(result["reward"])

    def test_testcase_identity_must_match_frozen_set(self):
        wrong_ids = [case_id(f"other_{index}") for index in range(4)]
        result = self.classify(junit(passed_cases()), 0, summary("4 passed in 0.08s"), ids=wrong_ids)
        self.assertEqual(result["status"], "INVALID_TEST_IDENTITY")
        self.assertIsNone(result["reward"])

    def test_frozen_task_case_identity_contract_has_four_unique_hashes(self):
        self.assertEqual(len(contract.FROZEN_CASE_ID_SHA256), 4)
        self.assertEqual(len(set(contract.FROZEN_CASE_ID_SHA256)), 4)
        self.assertEqual(set(contract.FROZEN_NEGATIVE_ABSENCE_ALLOWLIST),
                         set(contract.FROZEN_CASE_ID_SHA256) & set(contract.FROZEN_NEGATIVE_ABSENCE_ALLOWLIST))

    def test_duplicate_testcase_identities_reject(self):
        duplicate = passed_cases(2).replace('name="test_case_1"', 'name="test_case_0"')
        with self.assertRaises(contract.VerifierContractError):
            contract.parse_junit_xml(junit(duplicate, tests=2))


if __name__ == "__main__":
    unittest.main(verbosity=2)
