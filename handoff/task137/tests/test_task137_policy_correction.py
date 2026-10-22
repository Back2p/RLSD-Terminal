from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "handoff/task135/runtime"))
sys.path.insert(0, str(REPO_ROOT / "handoff/task137/runtime"))

from task137_policy_contract import Task137PolicyError, validate_v2_lineage
from task137_policy import (reconcile_reviewed_legacy_warnings,
                            source_span_digest_status,
                            validate_reconciled_static_coverage)
from task137_source_hash_recheck import AuditError, audit_python_source, sha256_text


TASK137 = REPO_ROOT / "handoff/task137"
V1_POLICY = REPO_ROOT / "handoff/task135/config/TASK135_INDEX135_FROZEN_POLICY.json"
V1_EVIDENCE = REPO_ROOT / "handoff/task135/config/TASK135_STATIC_COVERAGE_EVIDENCE.json"
V2_POLICY = TASK137 / "config/TASK137_INDEX135_SEMANTIC_POLICY_V2.json"
V2_EVIDENCE = TASK137 / "config/TASK137_STATIC_COVERAGE_EVIDENCE_V2.json"
RECHECK = TASK137 / "TASK137_SOURCE_HASH_RECHECK.json"
CHECKER = TASK137 / "runtime/task137_source_hash_recheck.py"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Task137PolicyCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.inputs = {
            "policy_v1": load(V1_POLICY),
            "evidence_v1": load(V1_EVIDENCE),
            "policy_v2": load(V2_POLICY),
            "evidence_v2": load(V2_EVIDENCE),
            "source_recheck": load(RECHECK),
            "policy_v1_sha256": file_sha(V1_POLICY),
            "evidence_v1_sha256": file_sha(V1_EVIDENCE),
            "source_recheck_sha256": file_sha(RECHECK),
            "source_recheck_code_sha256": file_sha(CHECKER),
        }

    def test_v1_to_v2_lineage_and_source_recheck_pass(self):
        result = validate_v2_lineage(**self.inputs)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["verifier_case_count"], 5)
        self.assertEqual(result["initial_state_case_count"], 5)
        self.assertFalse(result["semantics_changed"])
        self.assertFalse(result["fnf_allowed"])

    def test_matching_ast_span_digest_is_accepted_without_fallback(self):
        digest = "a" * 64
        self.assertEqual(
            source_span_digest_status(
                expected=digest, observed=digest, source_sha_verified=True,
                runtime_python=(3, 12), allow_python310_ast_dump_variance=False,
            ),
            "AST_SPAN_HASH_MATCH",
        )

    def test_python310_ast_dump_difference_requires_exact_file_sha_and_explicit_mode(self):
        result = source_span_digest_status(
            expected="a" * 64, observed="b" * 64, source_sha_verified=True,
            runtime_python=(3, 10), allow_python310_ast_dump_variance=True,
        )
        self.assertEqual(result, "EXACT_SOURCE_SHA_AND_FINE_GRAINED_BINDINGS")

    def test_python310_ast_dump_difference_rejects_without_exact_file_sha(self):
        with self.assertRaises(Task137PolicyError):
            source_span_digest_status(
                expected="a" * 64, observed="b" * 64, source_sha_verified=False,
                runtime_python=(3, 10), allow_python310_ast_dump_variance=True,
            )

    def test_python310_ast_dump_difference_rejects_outside_pinned_runtime(self):
        with self.assertRaises(Task137PolicyError):
            source_span_digest_status(
                expected="a" * 64, observed="b" * 64, source_sha_verified=True,
                runtime_python=(3, 11), allow_python310_ast_dump_variance=True,
            )

    def test_python310_ast_dump_difference_rejects_without_explicit_mode(self):
        with self.assertRaises(Task137PolicyError):
            source_span_digest_status(
                expected="a" * 64, observed="b" * 64, source_sha_verified=True,
                runtime_python=(3, 10), allow_python310_ast_dump_variance=False,
            )

    def test_task135_v1_remains_byte_identical_and_old_hash_is_only_in_corrigendum(self):
        self.assertEqual(file_sha(V1_POLICY), "9c37b41aacac182c962523d2adca7bb2fded14747339d2d1d400ad62605f5c03")
        self.assertEqual(file_sha(V1_EVIDENCE), "817b6f2b7e3d09d48c64c8b696d8ea9cef8f6ecc6d5dd0e227c199f6337c4b8a")
        for key in ("policy_v2", "evidence_v2"):
            payload = copy.deepcopy(self.inputs[key])
            corrigendum = payload.pop("corrigendum")
            encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True)
            self.assertNotIn(corrigendum["old_path_sha256"], encoded)
            self.assertEqual(corrigendum["semantic_change"], False)

    def test_unrelated_pristine_rule_change_is_rejected(self):
        self.inputs["policy_v2"]["verifier"]["cases"][0]["pristine_expectation"]["mode"] = "PASS"
        with self.assertRaises(Task137PolicyError):
            validate_v2_lineage(**self.inputs)

    def test_new_file_not_found_allowance_is_rejected(self):
        case = self.inputs["policy_v2"]["verifier"]["cases"][0]
        case["allowed_failure_modes"].append({"exception_type": "FileNotFoundError"})
        with self.assertRaises(Task137PolicyError):
            validate_v2_lineage(**self.inputs)

    def test_wrong_corrected_path_digest_is_rejected(self):
        self.inputs["policy_v2"]["corrigendum"]["corrected_path_sha256"] = "0" * 64
        with self.assertRaises(Task137PolicyError):
            validate_v2_lineage(**self.inputs)

    def test_extra_source_path_mismatch_is_rejected(self):
        self.inputs["source_recheck"]["verifier"]["differences_from_v1"].append(
            {"case_id_sha256": "1" * 64, "unexpected": True})
        with self.assertRaises(Task137PolicyError):
            validate_v2_lineage(**self.inputs)

    def test_corrected_target_must_match_verifier_initial_and_reference(self):
        self.inputs["source_recheck"]["source_derived_correct_digest_occurrences"][
            "reference_file_writes"] = 0
        with self.assertRaises(Task137PolicyError):
            validate_v2_lineage(**self.inputs)

    def test_incomplete_reference_output_inventory_is_rejected(self):
        self.inputs["source_recheck"]["reference"]["file_write_path_sha256"].pop()
        with self.assertRaises(Task137PolicyError):
            validate_v2_lineage(**self.inputs)

    def test_auxiliary_reference_inventory_is_not_misrepresented_as_reaudited(self):
        self.assertFalse(self.inputs["source_recheck"]["reference"]["all_redirects_classified"])
        self.assertEqual(
            self.inputs["source_recheck"]["reference_auxiliary_side_effects"]["status"],
            "RETAINED_FROM_TASK135_V1_EVIDENCE",
        )

    def _reviewed_warning_fixture(self):
        grouped = {"verifier": {}, "initial_state": {}}
        evidence = self.inputs["evidence_v1"]
        for item in evidence["reviewed_non_file_observations"]:
            warning = {
                "line": item["line"],
                "operation": item["analyzer_operation"],
                "expression_sha256": item["expression_sha256"],
            }
            grouped[item["source"]].setdefault(item["case_id_sha256"], []).append(warning)
        return {
            "unresolved_file_access_count": evidence["source_analysis"][
                "task134_verifier_unresolved_warning_count"],
            "cases": [
                {"case_id_sha256": case_id, "unresolved_file_accesses": warnings}
                for case_id, warnings in grouped["verifier"].items()
            ],
            "initial_state_path_inventory": {
                "unresolved_file_access_count": evidence["source_analysis"][
                    "task134_initial_state_unresolved_warning_count"],
                "cases": [
                    {"case_id_sha256": case_id, "unresolved_file_accesses": warnings}
                    for case_id, warnings in grouped["initial_state"].items()
                ]
            },
        }

    def test_exact_task135_reviewed_legacy_warnings_reconcile(self):
        result = reconcile_reviewed_legacy_warnings(
            self._reviewed_warning_fixture(), self.inputs["evidence_v1"])
        self.assertEqual(result, {"verifier": 2, "initial_state": 3, "reviewed_total": 5})

    def test_unreviewed_legacy_warning_is_rejected(self):
        audit = self._reviewed_warning_fixture()
        audit["cases"][0]["unresolved_file_accesses"].append({
            "line": 999,
            "operation": "read_text",
            "expression_sha256": "1" * 64,
        })
        with self.assertRaises(Task137PolicyError):
            reconcile_reviewed_legacy_warnings(audit, self.inputs["evidence_v1"])

    def test_reviewed_warning_becoming_filesystem_path_is_rejected(self):
        audit = self._reviewed_warning_fixture()
        audit["cases"][0]["unresolved_file_accesses"][0]["path_sha256"] = "2" * 64
        with self.assertRaises(Task137PolicyError):
            reconcile_reviewed_legacy_warnings(audit, self.inputs["evidence_v1"])

    def test_legacy_warning_aggregate_must_match_case_records(self):
        audit = self._reviewed_warning_fixture()
        audit["unresolved_file_access_count"] -= 1
        with self.assertRaises(Task137PolicyError):
            reconcile_reviewed_legacy_warnings(audit, self.inputs["evidence_v1"])

    def test_effective_coverage_requires_exact_review_and_independent_source_check(self):
        audit = self._reviewed_warning_fixture()
        audit["coverage_status"] = "STATIC_COVERAGE_UNRESOLVED"
        audit["unresolved_reference_writes"] = [{}] * 11
        warning_counts = reconcile_reviewed_legacy_warnings(audit, self.inputs["evidence_v1"])
        source_check = {
            "status": "PASS",
            "reference_independent_parser_status": "PASS",
            "reviewed_legacy_warning_counts": warning_counts,
            "inherited_line_parser_unresolved_count": 11,
        }
        result = validate_reconciled_static_coverage(audit, source_check, self.inputs["evidence_v1"])
        self.assertEqual(result["effective_status"], "STATIC_COVERAGE_COMPLETE_AFTER_EXACT_RECONCILIATION")
        self.assertEqual(result["raw_analyzer_status"], "STATIC_COVERAGE_UNRESOLVED")

    def test_effective_coverage_rejects_reference_warning_count_mismatch(self):
        audit = self._reviewed_warning_fixture()
        audit["coverage_status"] = "STATIC_COVERAGE_UNRESOLVED"
        audit["unresolved_reference_writes"] = [{}] * 10
        source_check = {
            "status": "PASS",
            "reference_independent_parser_status": "PASS",
            "reviewed_legacy_warning_counts": {"verifier": 2, "initial_state": 3, "reviewed_total": 5},
            "inherited_line_parser_unresolved_count": 10,
        }
        with self.assertRaises(Task137PolicyError):
            validate_reconciled_static_coverage(audit, source_check, self.inputs["evidence_v1"])

    def test_dynamic_source_path_is_rejected_by_independent_checker(self):
        source = (
            "import os\nfrom pathlib import Path\n"
            "def test_dynamic():\n"
            "    target = Path(os.environ['TASK137_DYNAMIC_PATH'])\n"
            "    assert target.exists()\n"
        )
        case_id = sha256_text("test_final_state::test_dynamic")
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "test_final_state.py"
            path.write_text(source, encoding="utf-8")
            with self.assertRaises(AuditError):
                audit_python_source(path, [{"case_id_sha256": case_id}], cwd="/home/user")

    def test_source_checker_identity_mismatch_is_rejected(self):
        self.inputs["source_recheck_code_sha256"] = "0" * 64
        with self.assertRaises(Task137PolicyError):
            validate_v2_lineage(**self.inputs)

    def test_reference_identity_and_testcase_inventories_remain_frozen(self):
        original = self.inputs["policy_v1"]
        corrected = self.inputs["policy_v2"]
        self.assertEqual(original["reference"]["sha256"], corrected["reference"]["sha256"])
        self.assertEqual(
            {item["case_id_sha256"] for item in original["verifier"]["cases"]},
            {item["case_id_sha256"] for item in corrected["verifier"]["cases"]},
        )
        self.assertEqual(
            {item["case_id_sha256"] for item in original["initial_state"]["cases"]},
            {item["case_id_sha256"] for item in corrected["initial_state"]["cases"]},
        )


if __name__ == "__main__":
    unittest.main()
