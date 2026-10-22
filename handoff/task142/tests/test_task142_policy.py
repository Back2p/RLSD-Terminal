from __future__ import annotations

import copy
import json
from pathlib import Path
import tempfile
import unittest

import task142_policy


REPO_ROOT = Path(__file__).resolve().parents[3]
MANIFEST = REPO_ROOT / "handoff/task122/TASK122_FROZEN_EVAL_MANIFEST.json"


def _frozen_source_root() -> tuple[Path, str]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    matches = []

    def walk(value):
        if isinstance(value, dict):
            if value.get("ordered_index") == 136 and value.get("task_id") == task142_policy.TASK_ID:
                matches.append(value)
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(manifest)
    if len(matches) != 1:
        raise AssertionError("Task122 must contain exactly one frozen index136 record")
    frozen = matches[0]
    return (Path(frozen["environment_source"]["source_tree_root"]),
            frozen["environment_source"]["source_tree_sha256_expected"])


class Task142PolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source_root, source_sha = _frozen_source_root()
        cls.manifest_sha = task142_policy.sha256_file(MANIFEST)
        cls.policy, cls.evidence = task142_policy.build_policy(
            source_root=cls.source_root,
            task122_manifest_sha256=cls.manifest_sha,
            source_tree_sha256=source_sha,
        )
        cls.config = {"source": {"tree_sha256": source_sha,
                                 "task122_manifest_sha256": cls.manifest_sha}}
        task142_policy.validate_policy_structure(cls.policy, cls.evidence, cls.config)

    def test_policy_is_bound_to_frozen_task122_sources(self):
        self.assertEqual(self.policy["task"]["ordered_index"], 136)
        self.assertEqual(self.policy["task"]["original_role"], "PRIMARY")
        self.assertEqual(self.policy["verifier"]["case_count"], 3)
        self.assertEqual(self.policy["initial_state"]["case_count"], 5)
        self.assertEqual(self.evidence["coverage_status"], "STATIC_COVERAGE_COMPLETE")
        self.assertEqual(self.evidence["unresolved_verifier_access_count"], 0)
        self.assertEqual(self.evidence["unresolved_initial_state_access_count"], 0)
        self.assertEqual(self.evidence["unresolved_reference_operation_count"], 0)

    def test_pytest_parameterized_initial_cases_are_expanded(self):
        cases = self.policy["initial_state"]["cases"]
        self.assertEqual(len(cases), 5)
        self.assertEqual(sum(case["test_function"].startswith("test_file_contents[")
                             for case in cases), 2)
        secure = [case for case in cases
                  if case["test_function"] == "test_secure_backups_directory_exists_and_writable"]
        self.assertEqual(len(secure), 1)
        self.assertEqual(len(secure[0]["file_accesses"]), 2)

    def test_reference_contract_binds_expected_artifact_changes(self):
        reference = self.policy["reference"]
        self.assertEqual(reference["status"], "STATIC_SCOPE_VERIFIED")
        self.assertEqual(len(reference["created_file_path_sha256"]), 1)
        self.assertEqual(len(reference["modified_file_path_sha256"]), 1)
        self.assertEqual(reference["created_directory_path_sha256"], [])
        self.assertEqual(reference["printf_format_sha256"],
                         task142_policy.REFERENCE_PRINTF_FORMAT_SHA256)
        self.assertEqual(reference["unknown_command_count"], 0)

    def test_reference_source_mutation_is_rejected(self):
        frozen = (self.source_root / "solution/solve.sh").read_bytes()
        with tempfile.TemporaryDirectory(prefix="task142-reference-identity-") as temp:
            candidate = Path(temp) / "solve.sh"
            candidate.write_bytes(frozen + b"\n")
            with self.assertRaises(task142_policy.Task142PolicyError):
                task142_policy._audit_reference(candidate)

    def test_runtime_path_bindings_are_exact_and_policy_has_no_raw_paths(self):
        bindings = task142_policy.runtime_path_bindings(
            self.source_root / "tests/test_final_state.py",
            self.source_root / "environment/test_initial_state.py",
            self.policy,
        )
        expected = (self.policy["reference"]["created_file_path_sha256"]
                    + self.policy["reference"]["modified_file_path_sha256"]
                    + self.policy["initial_state"]["required_present_directory_path_sha256"]
                    + self.policy["initial_state"]["required_present_file_path_sha256"])
        self.assertEqual(set(bindings), set(expected))
        self.assertTrue(all(path.startswith("/home/user/") for path in bindings.values()))
        serialized = json.dumps(self.policy, sort_keys=True)
        self.assertTrue(all(path not in serialized for path in bindings.values()))

    def test_unexpected_exception_allowance_is_rejected(self):
        changed = copy.deepcopy(self.policy)
        changed["verifier"]["cases"][0]["allowed_failure_modes"].append(
            {"exception_type": "PermissionError", "line": 1})
        with self.assertRaises(task142_policy.Task142PolicyError):
            task142_policy.validate_policy_structure(changed, self.evidence, self.config)

    def test_pristine_path_state_requires_exact_files_and_absent_archive(self):
        initial = self.policy["initial_state"]
        files = {}
        for path_hash in initial["required_present_file_path_sha256"]:
            if path_hash == task142_policy.PATH_SHA256["backup_log"]:
                files[path_hash] = {"status": "PRESENT", "size_bytes": 0,
                                    "sha256": task142_policy.sha256_bytes(b""), "empty": True}
            else:
                expected = initial["input_content_sha256"][path_hash]
                size = initial["input_content_size_bytes"][path_hash]
                files[path_hash] = {"status": "PRESENT", "size_bytes": size,
                                    "sha256": expected, "empty": False}
        good = {
            "status": "PASS", "directory_state": "PRESENT_WITHOUT_REFERENCE_ARTIFACTS",
            "output_states": {task142_policy.PATH_SHA256["archive"]: "ABSENT"},
            "required_directory_states": {
                key: "PRESENT" for key in initial["required_present_directory_path_sha256"]},
            "required_file_states": files,
            "input_contents_match": True, "required_empty_files_valid": True,
        }
        self.assertTrue(task142_policy.validate_path_state(good, self.policy))
        bad = copy.deepcopy(good)
        bad["output_states"][task142_policy.PATH_SHA256["archive"]] = "PRESENT"
        self.assertFalse(task142_policy.validate_path_state(bad, self.policy))


if __name__ == "__main__":
    unittest.main()
