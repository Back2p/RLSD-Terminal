from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from task137_contract import (Task137ContractError, _expected_pristine,
                              classify_result, validate_config)
from task137_policy import testcase_function_inventory
import task137_runner as runner


REPO_ROOT = Path(__file__).resolve().parents[3]
FROZEN_POLICY = REPO_ROOT / "handoff/task137/config/TASK137_INDEX135_SEMANTIC_POLICY_V2.json"
FROZEN_POLICY_SHA256 = "a9a83ecbbd2c77a8ea8726be22dfc90519bf70d13c9d887ae8ca7e760246d54f"
FRAME_PATH = "/tests/test_final_state.py"
VALID_DIRECTORY_STATES = ("ABSENT", "PRESENT_WITHOUT_REFERENCE_ARTIFACTS")
IDENTITY = {
    "uid": 0,
    "gid": 0,
    "home": "/home/user",
    "capabilities": ["DAC_OVERRIDE"],
    "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2", "CapInh": "0x0", "CapBnd": "0x2"},
    "privilege_mode": "container-root-single-capability",
}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Task139FrozenPolicySchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = FROZEN_POLICY.read_bytes()
        if hashlib.sha256(raw).hexdigest() != FROZEN_POLICY_SHA256:
            raise AssertionError("frozen Task137 V2 policy SHA256 mismatch")
        cls.policy = json.loads(raw)

    def test_full_frozen_policy_is_consumed_by_production_expectation_reader(self):
        cases = self.policy["verifier"]["cases"]
        self.assertEqual(len(cases), 5)
        seen = set()
        for case in cases:
            expectation = case["pristine_expectation"]
            mode = expectation["mode"]
            if mode in {"TASK_NEGATIVE", "PASS"}:
                for state in VALID_DIRECTORY_STATES:
                    self.assertEqual(_expected_pristine(case, state), mode)
            elif mode == "CONDITIONAL_ON_INITIAL_STATE":
                branches = {item["condition"]["policy_directory_state"]: item["outcome"]
                            for item in expectation["branches"]}
                self.assertEqual(set(branches), set(VALID_DIRECTORY_STATES))
                for state, outcome in branches.items():
                    self.assertEqual(_expected_pristine(case, state), outcome)
            else:
                self.fail(f"unexpected frozen policy mode: {mode!r}")
            seen.add(case["case_id_sha256"])
        self.assertEqual(len(seen), 5)

    def test_fixed_mapping_requires_a_nonempty_basis(self):
        for expectation in (
            {"mode": "TASK_NEGATIVE"},
            {"mode": "PASS", "basis": "   "},
        ):
            with self.subTest(expectation=expectation), self.assertRaises(Task137ContractError):
                _expected_pristine({"pristine_expectation": expectation}, "ABSENT")

    def test_fixed_mapping_rejects_conflicting_or_unrecognized_fields(self):
        for expectation in (
            {"mode": "TASK_NEGATIVE", "basis": "fixed", "branches": []},
            {"mode": "PASS", "basis": "fixed", "other_states": "PASS"},
            {"mode": ["TASK_NEGATIVE"], "basis": "fixed"},
            {"mode": "UNKNOWN", "basis": "fixed"},
        ):
            with self.subTest(expectation=expectation), self.assertRaises(Task137ContractError):
                _expected_pristine({"pristine_expectation": expectation}, "ABSENT")

    def test_conditional_policy_requires_complete_nonconflicting_branches(self):
        valid = {
            "mode": "CONDITIONAL_ON_INITIAL_STATE",
            "branches": [
                {"condition": {"policy_directory_state": "ABSENT"}, "outcome": "TASK_NEGATIVE"},
                {"condition": {"policy_directory_state": "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"},
                 "outcome": "PASS"},
            ],
            "other_states": "INVALID",
        }
        case = {"pristine_expectation": valid}
        self.assertEqual(_expected_pristine(case, "ABSENT"), "TASK_NEGATIVE")
        self.assertEqual(_expected_pristine(case, "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"), "PASS")
        with self.assertRaises(Task137ContractError):
            _expected_pristine(case, "SYMLINK")

        invalid = [
            {"mode": "CONDITIONAL_ON_INITIAL_STATE", "branches": []},
            {"mode": "CONDITIONAL_ON_INITIAL_STATE", "branches": [
                {"condition": {"policy_directory_state": "ABSENT"}, "outcome": "PASS"},
                {"condition": {"policy_directory_state": "ABSENT"}, "outcome": "TASK_NEGATIVE"},
            ]},
            {"mode": "CONDITIONAL_ON_INITIAL_STATE", "branches": [
                {"condition": {"policy_directory_state": "ABSENT"}, "outcome": "PASS"},
                {"condition": {"policy_directory_state": "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"},
                 "outcome": "INVALID"},
            ]},
            {"mode": "CONDITIONAL_ON_INITIAL_STATE", "branches": valid["branches"],
             "other_states": "TASK_NEGATIVE"},
        ]
        for expectation in invalid:
            with self.subTest(expectation=expectation), self.assertRaises(Task137ContractError):
                _expected_pristine({"pristine_expectation": expectation}, "ABSENT")

    def test_legacy_string_contract_remains_supported(self):
        self.assertEqual(_expected_pristine({"pristine_expectation": "TASK_NEGATIVE"}, "ABSENT"),
                         "TASK_NEGATIVE")
        self.assertEqual(_expected_pristine({"pristine_expectation": "PASS"}, "UNUSED_FOR_FIXED"),
                         "PASS")


class Task139ProductionClassifierSyntheticTests(unittest.TestCase):
    def test_classifier_accepts_v2_fixed_objects_in_a_complete_synthetic_suite(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "fixture").mkdir()
            config, sources = runner._synthetic_config(root / "fixture", {"container_identity": IDENTITY})
            cases = config["semantic_audit"]["policy"]["verifier_cases"]
            for case in cases:
                expectation = case["pristine_expectation"]
                if isinstance(expectation, str):
                    case["pristine_expectation"] = {
                        "mode": expectation,
                        "basis": "Task139 synthetic V2 schema compatibility case",
                    }
                elif expectation.get("mode") == "CONDITIONAL_ON_INITIAL_STATE":
                    expectation["other_states"] = "INVALID"

            validate_config(config)
            verifier_path = sources["verifier"]
            functions = testcase_function_inventory(verifier_path)
            policy_cases = {item["test_function"]: item for item in cases}
            rows = []
            records = []
            for case_id in config["verifier"]["expected_case_id_sha256"]:
                function = functions[case_id]
                case = policy_cases[function]
                outcome = _expected_pristine(case, "ABSENT")
                identity = f"test_final_state::{function}"
                if outcome == "TASK_NEGATIVE":
                    mode = case["allowed_failure_modes"][0]
                    rows.append((function, "<failure type=\"AssertionError\" message=\"synthetic\" />"))
                    exception = "AssertionError"
                    frames = [{"filename": FRAME_PATH, "lineno": mode["line"], "function": function}]
                else:
                    rows.append((function, ""))
                    exception, frames = None, []
                records.append({
                    "schema": "TASK137_PYTEST_CALL_REPORT_V1",
                    "case_id_sha256": _sha(identity),
                    "case_identity": identity,
                    "test_function": function,
                    "when": "call",
                    "outcome": "failed" if outcome == "TASK_NEGATIVE" else "passed",
                    "exception_type": exception,
                    "source_frames": frames,
                })

            xml_cases = "".join(
                f'<testcase classname="test_final_state" name="{function}">{body}</testcase>'
                for function, body in rows
            )
            xml = (f'<testsuite tests="5" failures="4" errors="0" skipped="0">'
                   f'{xml_cases}</testsuite>')
            stdout = "========================== 1 passed, 4 failed in 0.01s ==========================\n"
            call_report = "".join(json.dumps(record, sort_keys=True) + "\n" for record in records)
            path_state = {
                "status": "PASS",
                "directory_state": "ABSENT",
                "output_states": {
                    digest: "ABSENT" for digest in
                    config["semantic_audit"]["policy"]["reference"]["created_file_path_sha256"]
                },
            }
            result = classify_result(
                config=config,
                junit_xml=xml,
                returncode=1,
                stdout=stdout,
                phase="pristine",
                call_report_jsonl=call_report,
                path_state=path_state,
                directory_state="ABSENT",
                verifier_source_path=str(verifier_path),
                source_frame_path=FRAME_PATH,
            )
            self.assertEqual((result["status"], result["reward"]), ("VALID_NEGATIVE", "0"))
            self.assertEqual(result["junit"]["tests"], 5)
            self.assertEqual(result["junit"]["failures"], 4)
            self.assertEqual(result["junit"]["errors"], 0)
            self.assertEqual(len(result["per_case_outcomes"]), 5)


class Task139EngineeringScopeTests(unittest.TestCase):
    def test_reused_task138_image_is_identity_checked_without_build_or_pull(self):
        config = {
            "task_id": "task_000000_77c55706",
            "source": {"tree_sha256": "4db9fb21c31d850314d14ecc26ecc7e690cca17ae3707998d08b4f245179fb7a"},
        }
        build = {
            "schema": "TASK139_REUSED_TASK138_IMAGE_V1",
            "status": "REUSED_EXISTING_IMAGE_NO_BUILD_NO_PULL",
            "image_id": "sha256:a16268c822dc52d33d3a2cab71b7b703f8276264c7bdeec5eebfa27695fc9645",
            "source_preflight_sha256": "c89d0ca5937b45687a1ad9b776413701d216f1b6caf3bf73d5a38d14277db350",
            "source_tree_sha256": config["source"]["tree_sha256"],
            "no_build": True,
            "no_pull": True,
            "recipe": {"derived_recipe_sha256": "d07718a34e883d047a47a1cc4279f178f63a5d8a5b9ca316c407924dbff7eebd"},
        }
        inspected = "|".join((
            build["image_id"], "linux", "amd64", "46331912", config["task_id"],
            build["recipe"]["derived_recipe_sha256"], config["source"]["tree_sha256"],
            "42ec5c85ef8c46b133f03d5939e4a5e38dc5c595",
        ))
        with patch.object(runner, "RUN_NAMESPACE", "TASK139"):
            with patch.object(runner.core, "docker_output", return_value=inspected) as docker_output:
                result = runner.verify_task139_reused_image(config, build)
        self.assertTrue(result["reuse_only"])
        self.assertEqual(result["image_id"], build["image_id"])
        argv = docker_output.call_args.args[0]
        self.assertEqual(argv[:3], ["docker", "image", "inspect"])
        self.assertNotIn("build", argv)
        self.assertNotIn("pull", argv)

    def test_task139_entrypoint_has_no_formal_launch_command(self):
        script = REPO_ROOT / "handoff/task139/runtime/task139_runner.py"
        result = subprocess.run(
            [sys.executable, str(script), "launch"],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("invalid choice", result.stderr)


if __name__ == "__main__":
    unittest.main()
