from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest import mock

from handoff.task148.runtime import task148_contract as contract


def sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def make_case(source: str, *, failure_kind: str = "AssertionError",
              failure_path_role: str = "TASK_OUTPUT",
              evidence_role: str | None = None,
              failure_operation: str | None = None,
              evidence_operation: str | None = None):
    temp = tempfile.TemporaryDirectory(prefix="task148-contract-")
    source_path = Path(temp.name) / "test_final_state.py"
    source_path.write_text(source, encoding="utf-8")
    source_sha = hashlib.sha256(source_path.read_bytes()).hexdigest()
    function = "test_sample"
    function_sha = sha(function)
    case_id = sha("frozen-case-test-only")
    path = "/home/user/result.txt"
    path_sha = sha(path)
    if failure_kind == "AssertionError":
        line = next(index for index, text in enumerate(source.splitlines(), 1)
                    if text.strip().startswith("assert "))
        assertion = source.splitlines()[line - 1].strip()
        failure = {
            "exception_type": "AssertionError", "line": line,
            "assertion_source_sha256": sha(assertion), "path_sha256": path_sha,
            "path_role": failure_path_role,
        }
        access_site = {"line": line - 1, "operation": "exists",
                       "path_sha256": path_sha,
                       "role": evidence_role or "TASK_OUTPUT"}
        exception_type = "AssertionError"
        exception_path_sha = None
        failure_xml = '<failure type="AssertionError" message="assert False">assert False</failure>'
    else:
        line = next(index for index, text in enumerate(source.splitlines(), 1)
                    if "read_text" in text)
        source_line = source.splitlines()[line - 1]
        failure = {
            "exception_type": "FileNotFoundError", "line": line,
            "site_sha256": sha(source_line), "path_sha256": path_sha,
            "path_role": failure_path_role,
            "operation": failure_operation or "read_text",
        }
        access_site = {"line": line,
                       "operation": evidence_operation or failure_operation or "read_text",
                       "path_sha256": path_sha,
                       "role": evidence_role or "TASK_OUTPUT"}
        exception_type = "FileNotFoundError"
        exception_path_sha = path_sha
        failure_xml = ('<failure type="FileNotFoundError" '
                       'message="No such file or directory: \'/home/user/result.txt\'">'
                       'No such file or directory: \'/home/user/result.txt\'</failure>')

    identity = "test_final_state::test_sample"
    junit_id = sha(identity)
    policy = {
        "task_id": "task_000000_testfixture", "ordered_index": 999,
        "source_tree_sha256": sha("synthetic-source-tree"),
        "verifier": {
            "source_sha256": source_sha, "expanded_case_count": 1,
            "cases": [{"case_id_sha256": case_id,
                       "function_id_sha256": function_sha,
                       "parameter_ordinal": None,
                       "pristine_expected": "TASK_NEGATIVE",
                       "expected_failure": failure}],
        },
    }
    evidence = {"verifier_access_evidence": [
        {"case_id_sha256": case_id, "sites": [access_site]}
    ]}
    xml = (f'<testsuite tests="1" failures="1" errors="0" skipped="0">'
           f'<testcase classname="test_final_state" name="test_sample">'
           f'{failure_xml}</testcase></testsuite>')
    stdout = "==================== 1 failed in 0.01s ===================="
    call_report = json.dumps({
        "schema": contract.SCHEMA, "policy_case_id_sha256": case_id,
        "junit_case_id_sha256": junit_id, "case_identity": identity,
        "test_function": function, "when": "call", "outcome": "failed",
        "exception_type": exception_type, "exception_path_sha256": exception_path_sha,
        "source_frames": [{"filename": "/tests/test_final_state.py",
                           "lineno": line, "function": function}],
    })
    return temp, policy, evidence, source_path, xml, stdout, call_report, path_sha


class Task148ContractTests(unittest.TestCase):
    @staticmethod
    def _load_pytest_plugin():
        runtime = Path(__file__).resolve().parents[1] / "runtime"
        with mock.patch.object(sys, "path", [str(runtime), *sys.path]):
            return importlib.import_module("task148_pytest_plugin")

    def test_actual_frozen_task144_policies_expand_to_expected_case_counts(self):
        root = Path(__file__).resolve().parents[3]
        for index, count in ((138, 11), (139, 4)):
            policy_path = root / f"handoff/task144/config/index{index}_semantic_policy_v1.json"
            policy = json.loads(policy_path.read_text(encoding="utf-8"))
            mapping = contract.build_case_map(policy)
            self.assertEqual(len(mapping), count)
            self.assertEqual(len(set(mapping.values())), count)

    def test_expanded_case_ids_require_matching_source_audit_not_function_count(self):
        root = Path(__file__).resolve().parents[3]
        for index, expected in ((138, 11), (139, 4)):
            policy = json.loads((root / f"handoff/task144/config/index{index}_semantic_policy_v1.json")
                                .read_text(encoding="utf-8"))
            audit = {
                "status": "SOURCE_IDENTITY_AND_TESTCASE_BINDINGS_PASS",
                "source_tree_sha256": policy["source_tree_sha256"],
                "expanded_verifier_cases": expected,
                "verifier_test_functions": policy["verifier"]["test_function_count"],
                "expanded_initial_state_cases": policy["initial_state"]["expanded_case_count"],
                "initial_state_test_functions": policy["initial_state"]["test_function_count"],
            }
            ids = contract.validated_expanded_case_ids(policy, audit)
            self.assertEqual(len(ids), expected)
            self.assertEqual(len(set(ids)), expected)
            audit["expanded_verifier_cases"] = expected - 1
            with self.assertRaises(contract.Task148ContractError):
                contract.validated_expanded_case_ids(policy, audit)

    def test_real_pytest_plugin_maps_parameterized_calls_to_frozen_ordinal_ids(self):
        if importlib.util.find_spec("pytest") is None:
            self.skipTest("pytest is available only in the frozen server environment")
        root = Path(__file__).resolve().parents[3]
        function_id = contract.sha256_text("test_param")
        case_map = {contract.case_key(function_id, ordinal): contract.sha256_text(f"frozen:{ordinal}")
                    for ordinal in (0, 1)}
        # pytest identities use parameter values by default, while the frozen
        # policy lookup intentionally uses stable collection ordinals.
        expected = {
            "test_final_state::test_param[a]": case_map[contract.case_key(function_id, 0)],
            "test_final_state::test_param[b]": case_map[contract.case_key(function_id, 1)],
        }
        runtime = root / "handoff/task148/runtime"
        with tempfile.TemporaryDirectory(prefix="task148-pytest-hook-") as temp_name:
            temp = Path(temp_name)
            (temp / "test_final_state.py").write_text(
                "import pytest\n"
                "@pytest.mark.parametrize('value, other', [('a', 1), ('b', 2)], ids=['a', 'b'])\n"
                "def test_param(value, other):\n    assert (value, other) in {('a', 1), ('b', 2)}\n",
                encoding="utf-8")
            (temp / "case_map.json").write_text(
                json.dumps({"case_map": case_map}), encoding="utf-8")
            report = temp / "calls.jsonl"
            # The production adapter exclusively creates this file before
            # pytest starts; the hook intentionally refuses to create outputs.
            report.touch(mode=0o600, exist_ok=False)
            junit = temp / "results.xml"
            env = dict(os.environ)
            env.update({
                "TASK148_CASE_MAP_PATH": str(temp / "case_map.json"),
                "TASK148_CALL_REPORT_PATH": str(report),
                "PYTHONPATH": os.pathsep.join((str(runtime), str(root / "handoff/task132/runtime"))),
                "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
            })
            result = subprocess.run(
                [sys.executable, "-m", "pytest", str(temp / "test_final_state.py"),
                 "-p", "task148_pytest_plugin", "--junitxml", str(junit), "-q"],
                cwd=temp, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                text=True, timeout=60, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            calls = contract._parse_call_reports(report.read_text(encoding="utf-8"))
            self.assertEqual({row["case_identity"]: row["policy_case_id_sha256"]
                              for row in calls.values()}, expected)
            self.assertEqual({row["parameter_ordinal"] for row in calls.values()}, {0, 1})

    def test_plugin_uses_shared_row_index_for_multi_argument_parametrize(self):
        if importlib.util.find_spec("pytest") is None:
            self.skipTest("pytest is available only in the frozen server environment")
        plugin = self._load_pytest_plugin()

        item = SimpleNamespace(callspec=SimpleNamespace(
            indices={"value": 1, "other": 1}, _idlist=["row-1"]))
        self.assertEqual(plugin._parameter_ordinal(item), 1)

    def test_plugin_rejects_unrepresented_cartesian_parameter_axes(self):
        if importlib.util.find_spec("pytest") is None:
            self.skipTest("pytest is available only in the frozen server environment")
        plugin = self._load_pytest_plugin()

        item = SimpleNamespace(callspec=SimpleNamespace(
            indices={"left": 0, "right": 0}, _idlist=["left-0", "right-0"]))
        with self.assertRaisesRegex(RuntimeError, "stacked parameter sets"):
            plugin._parameter_ordinal(item)

    def test_runtime_bundle_preserves_exact_frozen_policy_and_evidence_sha(self):
        root = Path(__file__).resolve().parents[3]
        from handoff.task137.runtime import task137_runner

        for index in (138, 139):
            sources = (
                root / f"handoff/task144/config/index{index}_semantic_policy_v1.json",
                root / f"handoff/task144/evidence/index{index}_static_evidence_v1.json",
            )
            namespace = "TASK148" if index == 138 else "TASK149"
            with mock.patch.object(task137_runner, "RUN_NAMESPACE", namespace):
                source_map = task137_runner.runtime_source_paths()
            names = set(source_map)
            self.assertIn(f"TASK144_INDEX{index}_SEMANTIC_POLICY_V1.json", names)
            self.assertIn(f"TASK144_INDEX{index}_STATIC_COVERAGE_EVIDENCE_V1.json", names)
            self.assertNotIn("TASK144_STATIC_POLICY_V1.json", names)
            with tempfile.TemporaryDirectory(prefix="task148-raw-policy-") as temp_name:
                temp = Path(temp_name)
                target_names = (
                    f"TASK144_INDEX{index}_SEMANTIC_POLICY_V1.json",
                    f"TASK144_INDEX{index}_STATIC_COVERAGE_EVIDENCE_V1.json",
                )
                for source, target_name in zip(sources, target_names, strict=True):
                    target = temp / target_name
                    self.assertEqual(source_map[target_name], source)
                    shutil.copyfile(source_map[target_name], target)
                    self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),
                                     hashlib.sha256(target.read_bytes()).hexdigest())

    def test_exact_assertion_failure_is_a_valid_pristine_negative(self):
        temp, policy, evidence, source, xml, stdout, calls, _ = make_case(
            "from pathlib import Path\n\n"
            "def test_sample():\n"
            "    assert not Path('/home/user/result.txt').exists()\n"
        )
        with temp:
            result = contract.classify_result(
                policy=policy, evidence=evidence, junit_xml=xml, stdout=stdout,
                returncode=1, phase="pristine", call_report_jsonl=calls,
                source_path=source,
            )
        self.assertEqual((result["status"], result["reward"]), ("VALID_NEGATIVE", "0"))

    def test_all_pristine_cases_passing_is_not_a_valid_negative_control(self):
        temp, policy, evidence, source, _xml, _stdout, calls, _ = make_case(
            "from pathlib import Path\n\n"
            "def test_sample():\n"
            "    assert not Path('/home/user/result.txt').exists()\n"
        )
        with temp:
            case = policy["verifier"]["cases"][0]
            case["pristine_expected"] = "PASS"
            case.pop("expected_failure")
            junit_xml = (
                '<testsuite tests="1" failures="0" errors="0" skipped="0">'
                '<testcase classname="test_final_state" name="test_sample"/>'
                '</testsuite>'
            )
            stdout = "==================== 1 passed in 0.01s ===================="
            call = json.loads(calls)
            call.update({"outcome": "passed", "exception_type": None,
                         "exception_path_sha256": None, "source_frames": []})
            result = contract.classify_result(
                policy=policy, evidence=evidence, junit_xml=junit_xml,
                stdout=stdout, returncode=0, phase="pristine",
                call_report_jsonl=json.dumps(call), source_path=source,
            )
        self.assertEqual(result["status"], "INVALID")
        self.assertIsNone(result["reward"])
        self.assertIn("no expected task-negative", result["reason"])

    def test_crosswalk_rejects_unknown_equal_role_and_operation(self):
        self.assertFalse(contract._policy_role_matches_evidence("UNREVIEWED_ROLE", "UNREVIEWED_ROLE"))
        self.assertFalse(contract._policy_operation_matches_evidence(
            "UNREVIEWED_OPERATION", "UNREVIEWED_OPERATION"))

    def test_classifier_rejects_unknown_policy_vocabulary_even_when_evidence_matches(self):
        cases = (
            ("AssertionError", "path_role", "UNREVIEWED_ROLE", "UNREVIEWED_ROLE", None, None),
            ("FileNotFoundError", "operation", "UNREVIEWED_OPERATION",
             "TASK_OUTPUT", "UNREVIEWED_OPERATION", "UNREVIEWED_OPERATION"),
        )
        for failure_kind, field, policy_value, evidence_role, policy_op, evidence_op in cases:
            with self.subTest(field=field):
                temp, policy, evidence, source, xml, stdout, calls, _ = make_case(
                    "from pathlib import Path\n\n"
                    "def test_sample():\n"
                    + ("    assert not Path('/home/user/result.txt').exists()\n"
                       if failure_kind == "AssertionError"
                       else "    Path('/home/user/result.txt').read_text()\n"),
                    failure_kind=failure_kind,
                    evidence_role=evidence_role,
                    failure_operation=policy_op,
                    evidence_operation=evidence_op,
                )
                with temp:
                    failure = policy["verifier"]["cases"][0]["expected_failure"]
                    failure[field] = policy_value
                    result = contract.classify_result(
                        policy=policy, evidence=evidence, junit_xml=xml,
                        stdout=stdout, returncode=1, phase="pristine",
                        call_report_jsonl=calls, source_path=source,
                    )
                self.assertEqual(result["status"], "INVALID")
                self.assertIsNone(result["reward"])

    def test_exact_output_filenotfound_is_accepted_only_at_frozen_site_and_path(self):
        temp, policy, evidence, source, xml, stdout, calls, path_sha = make_case(
            "from pathlib import Path\n\n"
            "def test_sample():\n"
            "    Path('/home/user/result.txt').read_text()\n",
            failure_kind="FileNotFoundError",
        )
        with temp:
            accepted = contract.classify_result(
                policy=policy, evidence=evidence, junit_xml=xml, stdout=stdout,
                returncode=1, phase="pristine", call_report_jsonl=calls,
                source_path=source,
            )
            altered = json.loads(calls)
            altered["exception_path_sha256"] = sha("/home/user/other.txt")
            rejected = contract.classify_result(
                policy=policy, evidence=evidence, junit_xml=xml, stdout=stdout,
                returncode=1, phase="pristine",
                call_report_jsonl=json.dumps(altered), source_path=source,
            )
            bad_site = dict(policy["verifier"]["cases"][0])
            bad_site["expected_failure"] = dict(bad_site["expected_failure"],
                                                site_sha256=sha("unrelated source line"))
            bad_policy = dict(policy, verifier=dict(policy["verifier"], cases=[bad_site]))
            rejected_site = contract.classify_result(
                policy=bad_policy, evidence=evidence, junit_xml=xml, stdout=stdout,
                returncode=1, phase="pristine", call_report_jsonl=calls,
                source_path=source,
            )
        self.assertEqual(accepted["reward"], "0")
        self.assertEqual(rejected["status"], "INVALID")
        self.assertEqual(rejected_site["status"], "INVALID")
        self.assertEqual(path_sha, policy["verifier"]["cases"][0]["expected_failure"]["path_sha256"])

    def test_task144_policy_vocabulary_matches_only_declared_static_evidence_aliases(self):
        # Semantic policy names the task output; static evidence may refine it
        # to a file/directory and may use a source-operation label.
        temp, policy, evidence, source, xml, stdout, calls, _ = make_case(
            "from pathlib import Path\n\n"
            "def test_sample():\n"
            "    assert not Path('/home/user/result.txt').exists()\n",
            evidence_role="TASK_OUTPUT_FILE",
        )
        with temp:
            accepted_role = contract.classify_result(
                policy=policy, evidence=evidence, junit_xml=xml, stdout=stdout,
                returncode=1, phase="pristine", call_report_jsonl=calls,
                source_path=source,
            )
        self.assertEqual((accepted_role["status"], accepted_role["reward"]),
                         ("VALID_NEGATIVE", "0"))

        for policy_operation, source_operation in (
            ("stat", "os.stat"),
            ("open", "open-read"),
            ("read_bytes", "read_bytes over frozen insertion-ordered truth map"),
        ):
            temp, policy, evidence, source, xml, stdout, calls, _ = make_case(
                "from pathlib import Path\n\n"
                "def test_sample():\n"
                "    Path('/home/user/result.txt').read_text()\n",
                failure_kind="FileNotFoundError",
                failure_operation=policy_operation,
                evidence_operation=source_operation,
            )
            with temp:
                accepted = contract.classify_result(
                    policy=policy, evidence=evidence, junit_xml=xml, stdout=stdout,
                    returncode=1, phase="pristine", call_report_jsonl=calls,
                    source_path=source,
                )
            self.assertEqual((accepted["status"], accepted["reward"]),
                             ("VALID_NEGATIVE", "0"),
                             (policy_operation, source_operation))

        temp, policy, evidence, source, xml, stdout, calls, _ = make_case(
            "from pathlib import Path\n\n"
            "def test_sample():\n"
            "    Path('/home/user/result.txt').read_text()\n",
            failure_kind="FileNotFoundError",
            failure_operation="stat",
            evidence_operation="open-read",
        )
        with temp:
            rejected_operation = contract.classify_result(
                policy=policy, evidence=evidence, junit_xml=xml, stdout=stdout,
                returncode=1, phase="pristine", call_report_jsonl=calls,
                source_path=source,
            )
            altered = evidence["verifier_access_evidence"][0]["sites"][0]
            altered["role"] = "PREEXISTING_INPUT"
            rejected_role = contract.classify_result(
                policy=policy, evidence=evidence, junit_xml=xml, stdout=stdout,
                returncode=1, phase="pristine", call_report_jsonl=calls,
                source_path=source,
            )
        self.assertEqual(rejected_operation["status"], "INVALID")
        self.assertEqual(rejected_role["status"], "INVALID")

    def test_index139_directory_enumeration_role_alias_is_exact_and_branch_bound(self):
        temp, policy, evidence, source, xml, stdout, calls, _ = make_case(
            "from pathlib import Path\n\n"
            "def test_sample():\n"
            "    assert not Path('/home/user/result.txt').exists()\n",
            failure_path_role="PREEXISTING_INPUT_DIRECTORY_ENUMERATION",
            evidence_role="PREEXISTING_INPUT_DIRECTORY",
        )
        case = policy["verifier"]["cases"][0]
        case["pristine_expected"] = "CONDITIONAL"
        case["condition"] = {
            "id": "PRISTINE_DIRECTORY_CONTAINS_ONLY_FROZEN_INPUT_CSV",
            "invalid_if_unexpected_csv_present": True,
            "only_allowed_task_negative_site": case["expected_failure"]["line"],
        }
        path_state = {
            "status": "PASS",
            "directory_state": "PRESENT_WITHOUT_REFERENCE_ARTIFACTS",
            "source_input_present": True,
            "declared_output_absent": True,
            "unexpected_csv_present": False,
        }
        with temp:
            accepted = contract.classify_result(
                policy=policy, evidence=evidence, junit_xml=xml, stdout=stdout,
                returncode=1, phase="pristine", call_report_jsonl=calls,
                source_path=source, directory_state="PRESENT_WITHOUT_REFERENCE_ARTIFACTS",
                path_state=path_state,
            )
            rejected = contract.classify_result(
                policy=policy, evidence=evidence, junit_xml=xml, stdout=stdout,
                returncode=1, phase="pristine", call_report_jsonl=calls,
                source_path=source, directory_state="ABSENT", path_state=path_state,
            )
        self.assertEqual((accepted["status"], accepted["reward"]),
                         ("VALID_NEGATIVE", "0"))
        self.assertEqual(rejected["status"], "INVALID")

    def test_unexpected_call_site_and_result_count_are_rejected(self):
        temp, policy, evidence, source, xml, stdout, calls, _ = make_case(
            "from pathlib import Path\n\n"
            "def test_sample():\n"
            "    assert not Path('/home/user/result.txt').exists()\n"
        )
        with temp:
            altered = json.loads(calls)
            altered["source_frames"][0]["lineno"] += 1
            bad_call = contract.classify_result(
                policy=policy, evidence=evidence, junit_xml=xml, stdout=stdout,
                returncode=1, phase="pristine", call_report_jsonl=json.dumps(altered),
                source_path=source,
            )
            incomplete_xml = xml.replace('tests="1"', 'tests="2"')
            bad_count = contract.classify_result(
                policy=policy, evidence=evidence, junit_xml=incomplete_xml, stdout=stdout,
                returncode=1, phase="pristine", call_report_jsonl=calls,
                source_path=source,
            )
        self.assertEqual(bad_call["status"], "INVALID")
        self.assertEqual(bad_count["status"], "INVALID")

    def test_index139_conditional_directory_requires_exact_clean_branch(self):
        case = {
            "pristine_expected": "CONDITIONAL",
            "condition": {
                "id": "PRISTINE_DIRECTORY_CONTAINS_ONLY_FROZEN_INPUT_CSV",
                "invalid_if_unexpected_csv_present": True,
                "only_allowed_task_negative_site": 100,
            },
            "expected_failure": {"line": 100},
        }
        path_state = {
            "status": "PASS", "directory_state": "PRESENT_WITHOUT_REFERENCE_ARTIFACTS",
            "source_input_present": True, "declared_output_absent": True,
            "unexpected_csv_present": False,
        }
        self.assertEqual(contract._expected_outcome(
            case, "PRESENT_WITHOUT_REFERENCE_ARTIFACTS", path_state), "TASK_NEGATIVE")
        with self.assertRaises(contract.Task148ContractError):
            contract._expected_outcome(case, "ABSENT", path_state)

    def test_path_observer_accepts_runtime_config_and_checks_only_declared_outputs(self):
        from handoff.task148.runtime import task148_policy
        with tempfile.TemporaryDirectory(prefix="task148-path-state-") as temp_name:
            root = Path(temp_name)
            input_path = root / "input.txt"
            output_path = root / "result.txt"
            input_path.write_text("frozen input", encoding="utf-8")
            input_sha = sha(str(input_path))
            output_sha = sha(str(output_path))
            config = {
                "schema": "TASK148_TASK_ENV_CONFIG_V1", "ordered_index": 138,
                "semantic_audit": {
                    "policy": {"initial_state": {
                        "required_absent_task_output_path_sha256": [output_sha],
                        "required_preexisting_path_sha256": [input_sha],
                    }},
                    "evidence": {
                        "reference": {"output_path_sha256": [output_sha]},
                        "path_roles": {"preexisting_inputs": [input_sha]},
                    },
                },
                "runtime_path_bindings": {input_sha: str(input_path), output_sha: str(output_path)},
            }
            accepted = task148_policy.observe_output_state(config)
            self.assertEqual(accepted["status"], "PASS")
            self.assertEqual(accepted["directory_state"], "NOT_CONDITIONAL")
            output_path.write_text("unexpected", encoding="utf-8")
            rejected = task148_policy.observe_output_state(config)
            self.assertEqual(rejected["status"], "INVALID")


if __name__ == "__main__":
    unittest.main()
