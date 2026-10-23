from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from handoff.task144.runtime.task144_static_contract import (
    EXPECTED_INDICES,
    TASK_IDS,
    Task144ContractError,
    audit_frozen_source_tree,
    sha256_file,
    validate_bundle,
)


REPO_ROOT = Path(__file__).resolve().parents[3]


class Task144PolicyBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = validate_bundle(REPO_ROOT)
        cls.readiness = json.loads(
            (REPO_ROOT / "handoff/task144/TASK144_PRIMARY_READINESS.json").read_text(encoding="utf-8")
        )

    def _policy(self, index: int) -> dict:
        row = next(item for item in self.readiness["tasks"] if item["ordered_index"] == index)
        return json.loads((REPO_ROOT / row["policy_path"]).read_text(encoding="utf-8"))

    def _evidence(self, index: int) -> dict:
        row = next(item for item in self.readiness["tasks"] if item["ordered_index"] == index)
        return json.loads((REPO_ROOT / row["evidence_path"]).read_text(encoding="utf-8"))

    def test_readiness_preserves_frozen_order_and_primary_ids(self):
        self.assertEqual(tuple(row["ordered_index"] for row in self.readiness["tasks"]), EXPECTED_INDICES)
        self.assertEqual(
            tuple(row["task_id"] for row in self.readiness["tasks"]),
            tuple(TASK_IDS[index] for index in EXPECTED_INDICES),
        )
        self.assertEqual(self.result["status"], "PASS")

    def test_every_allowed_fnf_is_bound_to_a_declared_reference_output(self):
        for index in EXPECTED_INDICES:
            policy, evidence = self._policy(index), self._evidence(index)
            output_paths = set(evidence["reference"]["output_path_sha256"])
            fnf = [
                case["expected_failure"]
                for case in policy["verifier"]["cases"]
                if case.get("expected_failure", {}).get("exception_type") == "FileNotFoundError"
            ]
            for failure in fnf:
                self.assertEqual(failure["path_role"], "TASK_OUTPUT")
                self.assertIn(failure["path_sha256"], output_paths)
                self.assertIsInstance(failure["line"], int)
                self.assertEqual(len(failure["site_sha256"]), 64)

    def test_parameterized_functions_expand_to_actual_case_counts(self):
        expected = {137: (5, 5), 138: (9, 11), 139: (4, 4)}
        for index, (functions, cases) in expected.items():
            policy = self._policy(index)
            self.assertEqual(policy["verifier"]["test_function_count"], functions)
            self.assertEqual(policy["verifier"]["expanded_case_count"], cases)
            ids = [row["case_id_sha256"] for row in policy["verifier"]["cases"]]
            self.assertEqual(len(ids), len(set(ids)))

    def test_initial_state_case_counts_are_explicit_and_source_verified(self):
        expected = {137: (4, 4), 138: (5, 5), 139: (2, 2)}
        for index, (functions, expanded) in expected.items():
            with self.subTest(index=index):
                initial = self._policy(index)["initial_state"]
                self.assertEqual(initial["test_function_count"], functions)
                self.assertEqual(initial["expanded_case_count"], expanded)

    def test_index137_reference_conflict_blocks_preclaim(self):
        policy, evidence = self._policy(137), self._evidence(137)
        self.assertEqual(policy["preclaim_status"], "STATIC_PRECLAIM_BLOCKED")
        self.assertEqual(evidence["reference"]["append_target_occurrences"], 2)
        self.assertFalse(evidence["reference"]["executed"])

    def test_index139_directory_enumeration_is_conditional_not_a_wide_negative(self):
        policy = self._policy(139)
        case = policy["verifier"]["cases"][-1]
        self.assertEqual(case["pristine_expected"], "CONDITIONAL")
        self.assertEqual(case["expected_failure"]["exception_type"], "AssertionError")
        self.assertTrue(case["condition"]["invalid_if_unexpected_csv_present"])

    def test_uid_requirements_are_not_inferred_from_task_identity(self):
        policy137 = self._policy(137)
        policy138 = self._policy(138)
        policy139 = self._policy(139)
        self.assertEqual(policy137["runtime_identity"]["verifier_uid_assertion"], "NONE_FOUND")
        self.assertEqual(policy138["runtime_identity"]["verifier_uid_assertion"], "NONE_FOUND")
        self.assertIn("USER user", policy139["runtime_identity"]["dockerfile_user_directive"])
        self.assertEqual(policy139["runtime_identity"]["future_runtime_uid_numeric"], "NOT_VERIFIED_WITHOUT_BUILD_OR_CONTAINER")

    def test_all_candidates_remain_static_only_and_not_environment_qualified(self):
        for index in EXPECTED_INDICES:
            policy, evidence = self._policy(index), self._evidence(index)
            self.assertFalse(evidence["analysis_boundary"]["verifier_executed"])
            self.assertFalse(evidence["analysis_boundary"]["reference_executed"])
            self.assertFalse(evidence["analysis_boundary"]["container_started"])
            self.assertNotEqual(policy["preclaim_status"], "ENV_QUALIFIED")

    def test_source_trees_match_if_frozen_source_root_is_supplied(self):
        source_root_value = os.environ.get("TASK144_SOURCE_ROOT")
        if not source_root_value:
            self.skipTest("set TASK144_SOURCE_ROOT to a local copy of the exact pinned source revision")
        source_root = Path(source_root_value)
        for index in EXPECTED_INDICES:
            policy, evidence = self._policy(index), self._evidence(index)
            task_root = source_root / TASK_IDS[index]
            result = audit_frozen_source_tree(policy, evidence, task_root)
            self.assertEqual(result["status"], "SOURCE_IDENTITY_AND_TESTCASE_BINDINGS_PASS")
            self.assertFalse(result["tests_executed"])
            self.assertFalse(result["reference_executed"])

    def test_source_mismatch_is_rejected_before_any_test_execution(self):
        policy, evidence = self._policy(137), self._evidence(137)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for relative in (
                "tests/test_final_state.py",
                "environment/test_initial_state.py",
                "solution/solve.sh",
                "environment/Dockerfile",
            ):
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("synthetic source mismatch\n", encoding="utf-8")
            with self.assertRaises(Task144ContractError):
                audit_frozen_source_tree(policy, evidence, root)


if __name__ == "__main__":
    unittest.main(verbosity=2)
