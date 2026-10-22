from __future__ import annotations

from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "handoff/task128/runtime"
sys.path.insert(0, str(RUNTIME))

import task128_runner as runner
import task128_verifier_contract as contract
import task128_verifier_adapter as adapter


class Task128VerifierContractTests(unittest.TestCase):
    def test_pristine_accepts_four_failures_with_warnings(self):
        value = contract.parse_pytest_summary(
            "================ 4 failed, 2 warnings in 0.09s ================\n",
            expected_count=4,
            expected_kind="failed",
        )
        self.assertEqual(value["count"], 4)
        self.assertEqual(value["warnings"], 2)
        self.assertEqual(contract.validate_reward("0\n", expected="0"), "0")

    def test_reference_accepts_four_passes_with_warning(self):
        value = contract.parse_pytest_summary(
            "================ 4 passed, 1 warning in 0.09s ================\n",
            expected_count=4,
            expected_kind="passed",
        )
        self.assertEqual(value["warnings"], 1)
        self.assertEqual(contract.validate_reward("1\n", expected="1"), "1")

    def test_collection_error_cannot_masquerade_as_expected_negative(self):
        with self.assertRaises(contract.VerifierContractError):
            contract.parse_pytest_summary(
                "================ 4 errors in 0.09s ================\n",
                expected_count=4,
                expected_kind="failed",
            )

    def test_wrong_count_or_reward_is_rejected(self):
        with self.assertRaises(contract.VerifierContractError):
            contract.parse_pytest_summary(
                "================ 3 failed in 0.09s ================\n",
                expected_count=4,
                expected_kind="failed",
            )
        with self.assertRaises(contract.VerifierContractError):
            contract.validate_reward("0", expected="1")

    def test_adapter_classifies_only_all_pass_or_all_fail(self):
        passed, reward = adapter.classify_pytest_result(
            0, "================ 4 passed in 0.09s ================\n"
        )
        self.assertEqual((passed["count"], reward), (4, "1"))
        failed, reward = adapter.classify_pytest_result(
            1, "================ 4 failed, 2 warnings in 0.09s ================\n"
        )
        self.assertEqual((failed["count"], reward), (4, "0"))
        with self.assertRaises(contract.VerifierContractError):
            adapter.classify_pytest_result(
                2, "================ 4 errors in 0.09s ================\n"
            )
        with self.assertRaises(contract.VerifierContractError):
            adapter.classify_pytest_result(
                1, "================ 3 failed, 1 error in 0.09s ================\n"
            )

    def test_preflight_code_commits_to_expected_image_and_source(self):
        self.assertEqual(runner.IMAGE_ID, "sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334")
        self.assertEqual(runner.FROZEN_TREE_SHA256, "354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245")


if __name__ == "__main__":
    unittest.main(verbosity=2)
