from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from task134_contract import classify_result, validate_config
from task134_semantics import (
    SemanticAuditError, audit_test_semantics,
    validate_missing_output_failure_coverage, validate_policy_coverage,
)


VERIFIER = '''from pathlib import Path
ROOT = Path("/home/user")
OUT = ROOT / "artifact.txt"

def test_expected_assertion_negative():
    assert OUT.exists()

def test_expected_missing_output_negative():
    OUT.read_text()
'''
REFERENCE = '''#!/bin/bash
set -e
cd /home/user
printf 'ok\\n' > /home/user/artifact.txt
'''
OUT_SHA = hashlib.sha256(b"/home/user/artifact.txt").hexdigest()


def _write_pair(root: Path, verifier: str = VERIFIER, reference: str = REFERENCE):
    test_file = root / "test_final_state.py"
    solution = root / "solve.sh"
    test_file.write_text(verifier, encoding="utf-8")
    solution.write_text(reference, encoding="utf-8")
    return test_file, solution


def _config(root: Path):
    test_file, solution = _write_pair(root)
    audit = audit_test_semantics(test_file, solution)
    case_ids = audit["case_id_sha256"]
    cases = []
    assertion_case = hashlib.sha256(
        b"test_final_state::test_expected_assertion_negative"
    ).hexdigest()
    for case in audit["cases"]:
        if case["case_id_sha256"] == assertion_case:
            modes = [{"exception_type": "AssertionError"}]
        else:
            modes = [{"exception_type": "FileNotFoundError", "target_path_sha256": OUT_SHA}]
        cases.append({"case_id_sha256": case["case_id_sha256"],
                      "pristine_expected": "TASK_NEGATIVE",
                      "task_output_path_sha256": case["observed_path_sha256"],
                      "preexisting_input_path_sha256": [],
                      "allowed_failure_modes": modes})
    config = {
        "schema": "TASK134_TASK_ENV_CONFIG_V1",
        "task_id": "task_000000_6c29145d", "ordered_index": 150,
        "source": {"tree_sha256": "a" * 64},
        "build": {"platform": "linux/amd64", "container_python_version_prefix": "3.10.",
                  "required_debian_packages": ["python3-pip"]},
        "verifier": {"sha256": audit["verifier_sha256"],
                     "expected_case_count": audit["case_count"],
                     "expected_case_id_sha256": case_ids},
        "semantic_audit": {"audit": audit, "policy": {"cases": cases}},
        "initial_state": {"sha256": "b" * 64, "expected_case_count": 1,
                          "expected_case_id_sha256": ["c" * 64]},
        "reference": {"sha256": audit["reference_sha256"], "mode_octal": "644"},
        "container_identity": {"uid": 0, "gid": 0, "home": "/home/user",
                               "capabilities": ["DAC_OVERRIDE"],
                               "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2",
                                                    "CapInh": "0x0", "CapBnd": "0x2"},
                               "privilege_mode": "container-root-single-capability"},
        "reset": {"normalization": "fixture-defined", "fresh_instances": 2},
    }
    return config


def _junit(case_rows: list[tuple[str, str | None, str | None]]) -> str:
    failures = sum(kind == "failure" for _, kind, _ in case_rows)
    errors = sum(kind == "error" for _, kind, _ in case_rows)
    body = []
    for nodeid, kind, message in case_rows:
        name = nodeid.split("::", 1)[-1]
        body.append(f'<testcase classname="test_final_state" name="{name}">'
                    + (f'<{kind} type="{message.split(":", 1)[0]}" message="{message}" />' if kind else "")
                    + "</testcase>")
    return (f'<testsuite tests="{len(case_rows)}" failures="{failures}" errors="{errors}" skipped="0">'
            + "".join(body) + "</testsuite>")


def _summary(failed: int, passed: int, errors: int = 0, warnings: int = 0) -> str:
    pieces = []
    for count, label in ((passed, "passed"), (failed, "failed"), (errors, "errors"), (warnings, "warnings")):
        if count:
            pieces.append(f"{count} {label}")
    return "========================== " + ", ".join(pieces) + " in 0.01s ==========================\n"


class Task134SemanticCoverageTests(unittest.TestCase):
    def test_missing_output_policy_requires_complete_direct_read_coverage(self):
        with tempfile.TemporaryDirectory() as temporary:
            test_file, solution = _write_pair(Path(temporary))
            audit = audit_test_semantics(test_file, solution)
            read_case = next(case for case in audit["cases"]
                             if any(access["operation"] == "read_text"
                                    for access in case["file_accesses"]))
            mapping = {read_case["case_id_sha256"]: OUT_SHA}
            result = validate_missing_output_failure_coverage(audit, mapping)
            self.assertTrue(result["complete_case_output_read_coverage"])
            with self.assertRaisesRegex(SemanticAuditError, "exactly cover"):
                validate_missing_output_failure_coverage(audit, {})

    def test_missing_output_policy_supports_multiple_outputs_per_case(self):
        with tempfile.TemporaryDirectory() as temporary:
            test_file, solution = _write_pair(
                Path(temporary),
                "from pathlib import Path\n\n"
                "def test_reads_both_outputs():\n"
                "    Path('/home/user/first.txt').read_text()\n"
                "    Path('/home/user/second.txt').read_bytes()\n",
                "#!/bin/bash\nset -e\n"
                "touch /home/user/first.txt /home/user/second.txt\n",
            )
            audit = audit_test_semantics(test_file, solution)
            case = audit["cases"][0]
            outputs = set(case["observed_path_sha256"])
            self.assertEqual(len(outputs), 2)
            result = validate_missing_output_failure_coverage(
                audit, {case["case_id_sha256"]: sorted(outputs)}
            )
            self.assertEqual(result["direct_output_read_count"], 2)
            with self.assertRaisesRegex(SemanticAuditError, "exactly cover"):
                validate_missing_output_failure_coverage(
                    audit, {case["case_id_sha256"]: sorted(outputs)[:1]}
                )

    def test_every_frozen_case_requires_a_policy_entry(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = _config(Path(temporary))
            validate_config(config)
            config["semantic_audit"]["policy"]["cases"].pop()
            with self.assertRaisesRegex(ValueError, "coverage is incomplete"):
                validate_config(config)

    def test_every_accessed_path_must_be_covered(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = _config(Path(temporary))
            config["semantic_audit"]["policy"]["cases"][0]["task_output_path_sha256"] = []
            with self.assertRaisesRegex(ValueError, "exactly match"):
                validate_config(config)

    def test_container_identity_rejects_bool_ids_and_capability_drift(self):
        for field, value in (("uid", False), ("gid", False)):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as temporary:
                config = _config(Path(temporary))
                config["container_identity"][field] = value
                with self.assertRaisesRegex(ValueError, "container identity"):
                    validate_config(config)
        with tempfile.TemporaryDirectory() as temporary:
            config = _config(Path(temporary))
            config["container_identity"]["capability_masks"]["CapEff"] = "0x3"
            with self.assertRaisesRegex(ValueError, "container identity"):
                validate_config(config)

    def test_dynamic_path_read_is_unresolved_and_blocks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            dynamic = VERIFIER.replace('OUT.read_text()', 'Path("/home/user").joinpath(__import__("os").environ["OUT"]).read_text()')
            test_file, solution = _write_pair(root, dynamic)
            audit = audit_test_semantics(test_file, solution)
            self.assertEqual(audit["coverage_status"], "STATIC_COVERAGE_UNRESOLVED")
            with self.assertRaisesRegex(SemanticAuditError, "coverage is incomplete"):
                validate_policy_coverage(audit, {"cases": []})

    def test_unrecognized_reference_mutation_is_unresolved(self):
        with tempfile.TemporaryDirectory() as temporary:
            test_file, solution = _write_pair(Path(temporary), reference="python3 -c 'write_task_output()'\n")
            audit = audit_test_semantics(test_file, solution)
            self.assertEqual(audit["coverage_status"], "STATIC_COVERAGE_UNRESOLVED")

    def test_os_path_exists_is_resolved_to_the_exact_reference_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            test_file, solution = _write_pair(
                root,
                "import os\n\n"
                "def test_output():\n"
                "    assert os.path.exists('/home/user/artifact.txt')\n",
            )
            audit = audit_test_semantics(test_file, solution)
            self.assertEqual(audit["coverage_status"], "STATIC_COVERAGE_COMPLETE")
            self.assertEqual(audit["cases"][0]["observed_path_sha256"], [OUT_SHA])

    def test_fixture_reads_are_included_and_dynamic_fixture_paths_block(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fixture_source = (
                "from pathlib import Path\nimport pytest\n\n"
                "@pytest.fixture(autouse=True)\n"
                "def read_output():\n"
                "    Path('/home/user/artifact.txt').read_text()\n\n"
                "def test_output():\n"
                "    assert True\n"
            )
            test_file, solution = _write_pair(root, fixture_source)
            audit = audit_test_semantics(test_file, solution)
            self.assertEqual(audit["coverage_status"], "STATIC_COVERAGE_COMPLETE")
            self.assertIn(OUT_SHA, audit["cases"][0]["observed_path_sha256"])

            dynamic_source = fixture_source.replace(
                "Path('/home/user/artifact.txt')", "Path(tmp_path / 'artifact.txt')"
            ).replace("def read_output():", "def read_output(tmp_path):")
            test_file.write_text(dynamic_source, encoding="utf-8")
            dynamic_audit = audit_test_semantics(test_file, solution)
            self.assertEqual(dynamic_audit["coverage_status"], "STATIC_COVERAGE_UNRESOLVED")

    def test_testcase_mutations_are_not_silently_classified_as_reads(self):
        with tempfile.TemporaryDirectory() as temporary:
            test_file, solution = _write_pair(
                Path(temporary),
                "from pathlib import Path\n\n"
                "def test_writes_task_state():\n"
                "    Path('/home/user/artifact.txt').write_text('made')\n",
            )
            audit = audit_test_semantics(test_file, solution)
            self.assertEqual(audit["coverage_status"], "STATIC_COVERAGE_UNRESOLVED")

    def test_path_open_write_mode_is_not_misclassified_as_read(self):
        with tempfile.TemporaryDirectory() as temporary:
            test_file, solution = _write_pair(
                Path(temporary),
                "from pathlib import Path\n\n"
                "def test_mutates_state():\n"
                "    Path('/home/user/artifact.txt').open('w').write('changed')\n",
            )
            audit = audit_test_semantics(test_file, solution)
            self.assertEqual(audit["coverage_status"], "STATIC_COVERAGE_UNRESOLVED")
            self.assertTrue(any(item["operation"] == "mutation:Path.open"
                                for item in audit["cases"][0]["unresolved_file_accesses"]))

    def test_path_open_dynamic_mode_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            test_file, solution = _write_pair(
                Path(temporary),
                "from pathlib import Path\nMODE = get_mode()\n\n"
                "def test_dynamic_open():\n"
                "    Path('/home/user/artifact.txt').open(MODE).read()\n",
            )
            audit = audit_test_semantics(test_file, solution)
            self.assertEqual(audit["coverage_status"], "STATIC_COVERAGE_UNRESOLVED")
            self.assertTrue(any(item["operation"] == "dynamic:Path.open-mode"
                                for item in audit["cases"][0]["unresolved_file_accesses"]))

    def test_builtin_open_keyword_write_mode_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            test_file, solution = _write_pair(
                Path(temporary),
                "def test_mutates_state():\n"
                "    open('/home/user/artifact.txt', mode='w').write('changed')\n",
            )
            audit = audit_test_semantics(test_file, solution)
            self.assertEqual(audit["coverage_status"], "STATIC_COVERAGE_UNRESOLVED")
            self.assertTrue(any(item["operation"] == "mutation:open"
                                for item in audit["cases"][0]["unresolved_file_accesses"]))

    def test_builtin_open_dynamic_mode_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            test_file, solution = _write_pair(
                Path(temporary),
                "MODE = compute_mode()\n\n"
                "def test_dynamic_open():\n"
                "    open('/home/user/artifact.txt', MODE).read()\n",
            )
            audit = audit_test_semantics(test_file, solution)
            self.assertEqual(audit["coverage_status"], "STATIC_COVERAGE_UNRESOLVED")
            self.assertTrue(any(item["operation"] == "dynamic:open-mode"
                                for item in audit["cases"][0]["unresolved_file_accesses"]))

    def test_builtin_open_keyword_target_is_included(self):
        with tempfile.TemporaryDirectory() as temporary:
            test_file, solution = _write_pair(
                Path(temporary),
                "from pathlib import Path\n\n"
                "def test_keyword_target():\n"
                "    open(file=Path('/home/user/artifact.txt'), mode='r').read()\n",
            )
            audit = audit_test_semantics(test_file, solution)
            self.assertEqual(audit["coverage_status"], "STATIC_COVERAGE_COMPLETE")
            self.assertEqual(audit["cases"][0]["observed_path_sha256"], [OUT_SHA])

    def test_method_helper_file_reads_are_included(self):
        with tempfile.TemporaryDirectory() as temporary:
            test_file, solution = _write_pair(
                Path(temporary),
                "from pathlib import Path\n\n"
                "class TestTask:\n"
                "    def helper(self):\n"
                "        return Path('/home/user/artifact.txt').read_text()\n"
                "    def test_uses_helper(self):\n"
                "        assert self.helper() == 'ok'\n",
            )
            audit = audit_test_semantics(test_file, solution)
            self.assertEqual(audit["coverage_status"], "STATIC_COVERAGE_COMPLETE")
            self.assertEqual(audit["cases"][0]["observed_path_sha256"], [OUT_SHA])

    def test_relative_path_is_resolved_against_task_home(self):
        with tempfile.TemporaryDirectory() as temporary:
            test_file, solution = _write_pair(
                Path(temporary),
                "from pathlib import Path\n\n"
                "def test_relative_output():\n"
                "    Path('artifact.txt').read_text()\n",
            )
            audit = audit_test_semantics(test_file, solution)
            self.assertEqual(audit["coverage_status"], "STATIC_COVERAGE_COMPLETE")
            self.assertEqual(audit["cases"][0]["observed_path_sha256"], [OUT_SHA])

    def test_unknown_call_receiving_task_path_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            test_file, solution = _write_pair(
                Path(temporary),
                "from pathlib import Path\n\n"
                "def test_unknown_reader():\n"
                "    custom_api.read_task_file(Path('/home/user/artifact.txt'))\n",
            )
            audit = audit_test_semantics(test_file, solution)
            self.assertEqual(audit["coverage_status"], "STATIC_COVERAGE_UNRESOLVED")
            self.assertTrue(any(item["operation"] == "unclassified-path-call"
                                for item in audit["cases"][0]["unresolved_file_accesses"]))


class Task134ResultContractTests(unittest.TestCase):
    def test_mixed_assertion_and_exact_output_absence_are_valid_negative(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = _config(Path(temporary))
            validate_config(config)
            xml = _junit([
                ("test_final_state::test_expected_assertion_negative", "failure", "AssertionError: missing output"),
                ("test_final_state::test_expected_missing_output_negative", "failure",
                 "FileNotFoundError: [Errno 2] No such file or directory: '/home/user/artifact.txt'"),
            ])
            result = classify_result(config=config, junit_xml=xml, returncode=1,
                                     stdout=_summary(2, 0, warnings=1), phase="pristine")
            self.assertEqual(result["status"], "VALID_NEGATIVE")
            self.assertEqual(result["reward"], "0")

    def test_wrong_missing_path_is_invalid(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = _config(Path(temporary))
            xml = _junit([
                ("test_final_state::test_expected_assertion_negative", "failure", "AssertionError: missing"),
                ("test_final_state::test_expected_missing_output_negative", "failure",
                 "FileNotFoundError: [Errno 2] No such file or directory: '/home/user/input.txt'"),
            ])
            result = classify_result(config=config, junit_xml=xml, returncode=1,
                                     stdout=_summary(2, 0), phase="pristine")
            self.assertEqual(result["status"], "INVALID_UNEXPECTED_FAILURE_SEMANTICS")
            self.assertIsNone(result["reward"])

    def test_all_positive_reference_is_valid(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = _config(Path(temporary))
            xml = _junit([
                ("test_final_state::test_expected_assertion_negative", None, None),
                ("test_final_state::test_expected_missing_output_negative", None, None),
            ])
            result = classify_result(config=config, junit_xml=xml, returncode=0,
                                     stdout=_summary(0, 2), phase="reference")
            self.assertEqual((result["status"], result["reward"]), ("VALID_POSITIVE", "1"))

    def test_mixed_pristine_pass_and_predeclared_negative_is_valid(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            test_source = '''from pathlib import Path
ROOT = Path("/home/user")
OUT = ROOT / "artifact.txt"
INPUT = ROOT / "input.txt"
def test_reference_output():
    assert OUT.exists()
def test_frozen_input():
    assert INPUT.read_text() == "input"
'''
            initial_source = '''from pathlib import Path
INPUT = Path("/home/user/input.txt")
def test_input_exists():
    assert INPUT.read_text() == "input"
'''
            solution_source = REFERENCE + "printf 'input\\n' > /home/user/input.txt\n"
            test_file, solution = _write_pair(root, test_source, solution_source)
            initial_file = root / "test_initial_state.py"
            initial_file.write_text(initial_source, encoding="utf-8")
            audit = audit_test_semantics(test_file, solution, initial_file)
            output_case = hashlib.sha256(b"test_final_state::test_reference_output").hexdigest()
            input_case = hashlib.sha256(b"test_final_state::test_frozen_input").hexdigest()
            config = {
                "schema": "TASK134_TASK_ENV_CONFIG_V1",
                "task_id": "synthetic-task134-four-phase", "ordered_index": 0,
                "synthetic_only": True, "formal_claim_created": False,
                "source": {"tree_sha256": "a" * 64},
                "build": {"platform": "linux/amd64", "container_python_version_prefix": "3.10.",
                          "required_debian_packages": ["python3"]},
                "verifier": {"sha256": audit["verifier_sha256"], "expected_case_count": 2,
                             "expected_case_id_sha256": audit["case_id_sha256"]},
                "semantic_audit": {"audit": audit, "policy": {"cases": [
                    {"case_id_sha256": output_case, "task_output_path_sha256": [OUT_SHA],
                     "preexisting_input_path_sha256": [], "pristine_expected": "TASK_NEGATIVE",
                     "allowed_failure_modes": [{"exception_type": "AssertionError"}]},
                    {"case_id_sha256": input_case,
                     "task_output_path_sha256": [], "preexisting_input_path_sha256": [
                         hashlib.sha256(b"/home/user/input.txt").hexdigest()],
                     "pristine_expected": "PASS", "allowed_failure_modes": []},
                ]}},
                "initial_state": {"sha256": hashlib.sha256(initial_file.read_bytes()).hexdigest(),
                                  "expected_case_count": 1, "expected_case_id_sha256": [
                                      hashlib.sha256(b"test_initial_state::test_input_exists").hexdigest()]},
                "reference": {"sha256": audit["reference_sha256"], "mode_octal": "644"},
                "container_identity": {"uid": 0, "gid": 0, "home": "/home/user",
                                       "capabilities": ["DAC_OVERRIDE"],
                                       "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2",
                                                            "CapInh": "0x0", "CapBnd": "0x2"},
                                       "privilege_mode": "container-root-single-capability"},
                "reset": {"normalization": "fixture-defined", "fresh_instances": 2},
            }
            validate_config(config)
            xml = _junit([
                ("test_final_state::test_reference_output", "failure", "AssertionError: output absent"),
                ("test_final_state::test_frozen_input", None, None),
            ])
            result = classify_result(config=config, junit_xml=xml, returncode=1,
                                     stdout=_summary(1, 1), phase="pristine")
            self.assertEqual((result["status"], result["reward"]), ("VALID_NEGATIVE", "0"))

    def test_unexpected_case_failure_is_not_reward_zero(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = _config(Path(temporary))
            config["semantic_audit"]["policy"]["cases"][0]["pristine_expected"] = "PASS"
            config["semantic_audit"]["policy"]["cases"][0]["allowed_failure_modes"] = []
            xml = _junit([
                ("test_final_state::test_expected_assertion_negative", "failure", "AssertionError: unexpected"),
                ("test_final_state::test_expected_missing_output_negative", "failure",
                 "FileNotFoundError: [Errno 2] No such file or directory: '/home/user/artifact.txt'"),
            ])
            result = classify_result(config=config, junit_xml=xml, returncode=1,
                                     stdout=_summary(2, 0), phase="pristine")
            self.assertTrue(result["status"].startswith("INVALID"))
            self.assertIsNone(result["reward"])

    def test_junit_error_and_console_mismatch_are_invalid(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = _config(Path(temporary))
            xml = _junit([
                ("test_final_state::test_expected_assertion_negative", "error", "RuntimeError: fixture"),
                ("test_final_state::test_expected_missing_output_negative", None, None),
            ])
            result = classify_result(config=config, junit_xml=xml, returncode=1,
                                     stdout=_summary(0, 1, errors=1), phase="pristine")
            self.assertEqual(result["status"], "INVALID_EXECUTION_ERROR_OR_SKIP")
            self.assertIsNone(result["reward"])

            mismatch = classify_result(config=config, junit_xml=xml, returncode=1,
                                       stdout=_summary(0, 2), phase="pristine")
            self.assertEqual(mismatch["status"], "INVALID_RESULT_MISMATCH")

    def test_incomplete_test_inventory_is_invalid(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = _config(Path(temporary))
            xml = _junit([("test_final_state::test_expected_assertion_negative", "failure", "AssertionError: missing")])
            result = classify_result(config=config, junit_xml=xml, returncode=1,
                                     stdout=_summary(1, 0), phase="pristine")
            self.assertEqual(result["status"], "INVALID_TEST_IDENTITY_OR_COUNT")

    def test_missing_junit_never_writes_reward(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = _config(Path(temporary))
            result = classify_result(config=config, junit_xml=None, returncode=1,
                                     stdout="", phase="pristine")
            self.assertEqual(result["status"], "INVALID_XML_MISSING")
            self.assertIsNone(result["reward"])


if __name__ == "__main__":
    unittest.main()
