from __future__ import annotations

import unittest

from task126_verifier_contract import (
    VerifierContractError,
    parse_pytest_summary,
    validate_reward,
)


class VerifierContractTests(unittest.TestCase):
    def test_pristine_four_failures_with_warnings(self):
        result = parse_pytest_summary(
            "noise\n================ 4 failed, 2 warnings in 0.09s ================\n",
            expected_count=4,
            expected_kind="failed",
        )
        self.assertEqual(result["warnings"], 2)
        self.assertEqual(validate_reward("0\n", expected="0"), "0")

    def test_pristine_four_failures_without_warnings(self):
        result = parse_pytest_summary(
            "================ 4 failed in 0.09s ================\n",
            expected_count=4,
            expected_kind="failed",
        )
        self.assertEqual(result["count"], 4)

    def test_reference_four_passes_with_singular_warning(self):
        result = parse_pytest_summary(
            "================ 4 passed, 1 warning in 0.09s ================\n",
            expected_count=4,
            expected_kind="passed",
        )
        self.assertEqual(result["warnings"], 1)
        self.assertEqual(validate_reward("1\n", expected="1"), "1")

    def test_reference_four_passes_without_warnings(self):
        result = parse_pytest_summary(
            "================ 4 passed in 0.09s ================\n",
            expected_count=4,
            expected_kind="passed",
        )
        self.assertEqual(result["kind"], "passed")

    def test_wrong_control_outcome_is_rejected(self):
        with self.assertRaises(VerifierContractError):
            parse_pytest_summary(
                "================ 4 failed, 2 warnings in 0.09s ================\n",
                expected_count=4,
                expected_kind="passed",
            )

    def test_mixed_result_classes_are_rejected(self):
        with self.assertRaises(VerifierContractError):
            parse_pytest_summary(
                "================ 3 passed, 1 failed in 0.09s ================\n",
                expected_count=4,
                expected_kind="passed",
            )

    def test_wrong_count_is_rejected(self):
        with self.assertRaises(VerifierContractError):
            parse_pytest_summary(
                "================ 3 failed, 2 warnings in 0.09s ================\n",
                expected_count=4,
                expected_kind="failed",
            )

    def test_multiple_summaries_are_rejected(self):
        text = (
            "================ 4 failed in 0.09s ================\n"
            "================ 4 failed in 0.09s ================\n"
        )
        with self.assertRaises(VerifierContractError):
            parse_pytest_summary(text, expected_count=4, expected_kind="failed")

    def test_extra_pytest_status_is_rejected(self):
        with self.assertRaises(VerifierContractError):
            parse_pytest_summary(
                "================ 4 passed, 1 skipped in 0.09s ================\n",
                expected_count=4,
                expected_kind="passed",
            )

    def test_reward_mismatch_is_rejected(self):
        for observed, expected in (("1", "0"), ("0", "1"), ("", "1"), ("2", "1")):
            with self.subTest(observed=observed, expected=expected):
                with self.assertRaises(VerifierContractError):
                    validate_reward(observed, expected=expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
