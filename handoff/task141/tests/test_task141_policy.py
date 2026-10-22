from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[3]
for relative in ("handoff/task130/runtime", "handoff/task132/runtime",
                 "handoff/task135/runtime", "handoff/task137/runtime",
                 "handoff/task141/runtime"):
    candidate = str(REPO_ROOT / relative)
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

import task137_contract
import task137_runner
from task137_policy import runtime_path_bindings, source_span_digest_status
import task141_policy


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_sha(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def make_policy_fixture():
    functions = task141_policy.EXPECTED_CASES
    output_files = [digest(f"output-file-{index}") for index in range(4)]
    output_dirs = [digest(f"output-dir-{index}") for index in range(2)]
    required_dir = digest("pre-existing-docs-directory")
    outputs = sorted(output_files + output_dirs)
    case_ids = {name: digest(f"case:{name}") for name in functions}
    cases = []
    assertion_index = 0
    fnf_paths = iter((output_files[0], output_files[1]))

    for name, (kind, line, operation) in functions.items():
        if kind == "PASS":
            path_sha = required_dir
            access_function = name
            failure_modes = []
            assertion_sites = []
        elif kind == "ASSERTION":
            path_sha = output_files[assertion_index]
            assertion_index += 1
            access_function = name
            assertion_sha = digest(f"assert:{name}:{line}")
            assertion_sites = [{"line": line, "sha256": assertion_sha}]
            failure_modes = [{
                "exception_type": "AssertionError", "line": line,
                "assertion_sha256": assertion_sha,
                "trigger_path_sha256": path_sha,
                "access_operation": operation,
                "access_function": access_function,
                "access_call_sha256": digest(f"call:{name}:{line}"),
            }]
        else:
            path_sha = next(fnf_paths)
            access_function = "read_bytes" if kind == "MISSING_OUTPUT_HELPER_READ" else name
            frame_function = "read_bytes" if kind == "MISSING_OUTPUT_HELPER_READ" else name
            assertion_sites = []
            failure_modes = [{
                "exception_type": "FileNotFoundError", "frame_line": line,
                "frame_function": frame_function,
                "access_operation": operation,
                "access_function": access_function,
                "access_call_sha256": digest(f"call:{name}:{line}"),
                "trigger_path_sha256": path_sha,
            }]
        call_sha = digest(f"call:{name}:{line}")
        cases.append({
            "case_id_sha256": case_ids[name], "test_function": name,
            "source_span_sha256": digest(f"source-span:{name}"),
            "assertion_sites": assertion_sites,
            "file_accesses": [{"line": line, "operation": operation,
                               "path_sha256": path_sha,
                               "function": access_function, "call_sha256": call_sha}],
            "task_output_path_sha256": outputs,
            "pristine_expectation": "PASS" if kind == "PASS" else "TASK_NEGATIVE",
            "allowed_failure_modes": failure_modes,
        })

    initial_ids = [digest(f"initial-case-{index}") for index in range(4)]
    policy = {
        "schema": task141_policy.SCHEMA,
        "task": {"task_id": task141_policy.TASK_ID,
                 "ordered_index": task141_policy.ORDERED_INDEX,
                 "original_role": "PRIMARY",
                 "source_tree_sha256": digest("source-tree"),
                 "task122_manifest_sha256": digest("task122-manifest")},
        "verifier": {"sha256": digest("verifier"), "case_count": 7,
                     "case_id_sha256": sorted(case_ids.values()), "cases": cases},
        "initial_state": {"sha256": digest("initial-state"), "case_count": 4,
                          "case_id_sha256": sorted(initial_ids),
                          "cases": [{"case_id_sha256": item, "assertion_sites": [],
                                     "file_accesses": []} for item in initial_ids],
                          "required_present_directory_path_sha256": [required_dir],
                          "policy_directory_path_sha256": required_dir,
                          "policy_directory_valid_states": ["PRESENT_WITHOUT_REFERENCE_ARTIFACTS"],
                          "expected_absent_file_path_sha256": sorted(output_files),
                          "expected_absent_directory_path_sha256": sorted(output_dirs)},
        "reference": {"sha256": digest("reference"),
                      "created_file_path_sha256": sorted(output_files),
                      "created_directory_path_sha256": sorted(output_dirs)},
    }
    evidence = {
        "schema": "TASK141_INDEX133_STATIC_COVERAGE_EVIDENCE_V1",
        "coverage_status": "STATIC_COVERAGE_COMPLETE",
        "source_tree_sha256": policy["task"]["source_tree_sha256"],
        "verifier_sha256": policy["verifier"]["sha256"],
        "initial_state_sha256": policy["initial_state"]["sha256"],
        "reference_sha256": policy["reference"]["sha256"],
        "case_ids_sha256": sorted(case_ids.values()),
        "initial_case_ids_sha256": sorted(initial_ids),
        "verifier_case_count": 7,
        "initial_state_case_count": 4,
        "verifier_access_site_count": sum(len(case["file_accesses"]) for case in cases),
        "initial_state_access_site_count": 0,
        "reference_created_file_path_sha256": sorted(output_files),
        "reference_created_directory_path_sha256": sorted(output_dirs),
        "policy_directory_path_sha256": required_dir,
        "unresolved_verifier_access_count": 0,
        "unresolved_reference_write_count": 0,
    }
    evidence["policy_sha256"] = canonical_sha(policy)
    config = {
        "schema": "TASK141_TASK_ENV_CONFIG_V1", "execution_namespace": "TASK141",
        "task_id": task141_policy.TASK_ID, "ordered_index": 133,
        "task_role": "PRIMARY_CANDIDATE",
        "source": {"tree_sha256": policy["task"]["source_tree_sha256"],
                   "task122_manifest_sha256": policy["task"]["task122_manifest_sha256"]},
        "verifier": {"sha256": policy["verifier"]["sha256"],
                     "expected_case_count": 7,
                     "expected_case_id_sha256": sorted(case_ids.values())},
        "initial_state": {"sha256": policy["initial_state"]["sha256"],
                          "expected_case_count": 4,
                          "expected_case_id_sha256": sorted(initial_ids)},
        "reference": {"sha256": policy["reference"]["sha256"]},
        "semantic_audit": {},
    }
    config["semantic_audit"] = {
        "policy": policy, "policy_evidence": evidence,
        "policy_sha256": canonical_sha(policy),
        "evidence_sha256": canonical_sha(evidence),
    }
    return policy, evidence, config


class Task141PolicyStructureTests(unittest.TestCase):
    def test_preflight_summary_uses_task141_native_coverage_contract(self):
        config = {"semantic_audit": {"audit": {
            "coverage_status": "STATIC_COVERAGE_COMPLETE"}}}
        self.assertEqual(task137_runner._preflight_coverage_status(config, "TASK141"),
                         "STATIC_COVERAGE_COMPLETE")
        config["semantic_audit"]["audit"]["coverage_status"] = "STATIC_COVERAGE_INCOMPLETE"
        with self.assertRaises(task137_runner.GateError):
            task137_runner._preflight_coverage_status(config, "TASK141")

    def test_preflight_summary_keeps_reconciled_coverage_for_prior_namespaces(self):
        config = {"semantic_audit": {"audit": {
            "coverage_status": "STATIC_COVERAGE_COMPLETE",
            "coverage_reconciliation": {"effective_status": "RECONCILED"}}}}
        self.assertEqual(task137_runner._preflight_coverage_status(config, "TASK140"),
                         "RECONCILED")

    def test_task141_entrypoint_is_namespaced_and_exposes_gated_workflow(self):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
               "HOME": tempfile.gettempdir(),
               "PYTHONPATH": os.pathsep.join(str(REPO_ROOT / path) for path in (
                   "handoff/task130/runtime", "handoff/task132/runtime",
                   "handoff/task135/runtime", "handoff/task137/runtime",
                   "handoff/task141/runtime"))}
        result = subprocess.run(
            [sys.executable, str(REPO_ROOT / "handoff/task141/runtime/task141_runner.py"), "--help"],
            env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("preflight", result.stdout)
        self.assertIn("e2e", result.stdout)
        self.assertIn("launch", result.stdout)
        self.assertNotIn("replay", result.stdout)

    def test_formal_task141_config_accepts_source_bound_docs_pass_case(self):
        policy, evidence, config = make_policy_fixture()
        task141_policy.validate_policy_structure(policy, evidence, config)

    def test_docs_pass_case_must_bind_a_required_initial_directory(self):
        policy, evidence, config = make_policy_fixture()
        passing = next(case for case in policy["verifier"]["cases"]
                       if case["test_function"] == "test_docs_directory_still_exists")
        output_path = policy["reference"]["created_file_path_sha256"][0]
        passing["file_accesses"][0]["path_sha256"] = output_path
        policy["verifier"]["cases"] = policy["verifier"]["cases"]
        evidence["policy_sha256"] = canonical_sha(policy)
        config["semantic_audit"]["policy_sha256"] = canonical_sha(policy)
        config["semantic_audit"]["evidence_sha256"] = canonical_sha(evidence)
        with self.assertRaises(task141_policy.Task141PolicyError):
            task141_policy.validate_policy_structure(policy, evidence, config)

    def test_runtime_bindings_include_reference_outputs_and_required_initial_directory(self):
        files = ["/home/user/result-a", "/home/user/result-b"]
        dirs = ["/home/user/work-a"]
        initial_dir = "/home/user/docs"
        policy = {
            "schema": task141_policy.SCHEMA,
            "verifier": {},
            "initial_state": {
                "required_present_directory_path_sha256": [digest(initial_dir)],
                "policy_directory_path_sha256": digest(initial_dir),
            },
            "reference": {
                "created_file_path_sha256": sorted(digest(path) for path in files),
                "created_directory_path_sha256": sorted(digest(path) for path in dirs),
            },
        }
        source = "from pathlib import Path\n" + "\n".join(
            f"P{index} = Path({path!r})" for index, path in enumerate(files + dirs + [initial_dir]))
        with tempfile.TemporaryDirectory() as temp:
            verifier = Path(temp) / "test_final_state.py"
            verifier.write_text(source + "\ndef test_paths():\n    assert P0.exists()\n", encoding="utf-8")
            bindings = runtime_path_bindings(verifier, policy)
        self.assertEqual(set(bindings), set(policy["reference"]["created_file_path_sha256"]
                                         + policy["reference"]["created_directory_path_sha256"]
                                         + policy["initial_state"]["required_present_directory_path_sha256"]))
        self.assertEqual(set(bindings.values()), set(files + dirs + [initial_dir]))

    def test_missing_output_allowance_is_exactly_bound(self):
        policy, evidence, config = make_policy_fixture()
        case = next(case for case in policy["verifier"]["cases"]
                    if case["test_function"] == "test_pyvenv_cfg_looks_sane")
        mode = case["allowed_failure_modes"][0]
        record = {
            "when": "call", "outcome": "failed", "test_function": case["test_function"],
            "case_identity": f"tests/test_final_state.py::{case['test_function']}",
            "exception_type": "FileNotFoundError",
            "source_frames": [{"filename": "/tests/test_final_state.py",
                               "lineno": mode["frame_line"],
                               "function": mode["frame_function"]}],
        }
        self.assertTrue(task137_contract._failure_matches(
            record=record, case=case, assertion_hashes={},
            test_source_path="/tests/test_final_state.py",
            expected_function=case["test_function"]))
        bad = copy.deepcopy(case)
        bad["allowed_failure_modes"][0]["trigger_path_sha256"] = digest("necessary-input")
        self.assertFalse(task137_contract._failure_matches(
            record=record, case=bad, assertion_hashes={},
            test_source_path="/tests/test_final_state.py",
            expected_function=case["test_function"]))
        record["source_frames"][0]["lineno"] += 1
        self.assertFalse(task137_contract._failure_matches(
            record=record, case=case, assertion_hashes={},
            test_source_path="/tests/test_final_state.py",
            expected_function=case["test_function"]))

    def test_unexpected_exception_and_incomplete_case_identity_reject(self):
        policy, evidence, config = make_policy_fixture()
        malformed = copy.deepcopy(policy)
        malformed["verifier"]["cases"].pop()
        evidence["policy_sha256"] = canonical_sha(malformed)
        config["semantic_audit"]["policy_sha256"] = canonical_sha(malformed)
        config["semantic_audit"]["evidence_sha256"] = canonical_sha(evidence)
        with self.assertRaises(task141_policy.Task141PolicyError):
            task141_policy.validate_policy_structure(malformed, evidence, config)

    def test_evidence_hash_mismatch_rejects(self):
        policy, evidence, config = make_policy_fixture()
        evidence["coverage_status"] = "STATIC_COVERAGE_INCOMPLETE"
        config["semantic_audit"]["evidence_sha256"] = canonical_sha(evidence)
        with self.assertRaises(task141_policy.Task141PolicyError):
            task141_policy.validate_policy_structure(policy, evidence, config)

    def test_python310_ast_span_variance_requires_exact_source_sha_and_fine_grained_binding(self):
        expected, observed = digest("python312-ast"), digest("python310-ast")
        accepted = source_span_digest_status(
            expected=expected, observed=observed, source_sha_verified=True,
            runtime_python=(3, 10), allow_python310_ast_dump_variance=True,
        )
        self.assertEqual(accepted, "EXACT_SOURCE_SHA_AND_FINE_GRAINED_BINDINGS")
        with self.assertRaises(ValueError):
            source_span_digest_status(
                expected=expected, observed=observed, source_sha_verified=False,
                runtime_python=(3, 10), allow_python310_ast_dump_variance=True,
            )
        with self.assertRaises(ValueError):
            source_span_digest_status(
                expected=expected, observed=observed, source_sha_verified=True,
                runtime_python=(3, 12), allow_python310_ast_dump_variance=False,
            )

    def test_policy_runtime_version_guard_has_runtime_metadata(self):
        self.assertEqual(tuple(task141_policy.sys.version_info[:2]), sys.version_info[:2])

    def test_formal_task141_uses_frozen_image_compatible_minimal_identity(self):
        _, _, config = make_policy_fixture()
        config.update({
            "container_identity": {
                "uid": 0, "gid": 0, "home": "/home/user", "capabilities": ["DAC_OVERRIDE"],
                "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2",
                                     "CapInh": "0x0", "CapBnd": "0x2"},
                "privilege_mode": "container-root-single-capability",
            },
            "build": {"platform": "linux/amd64", "container_python_version_prefix": "3.10.",
                      "required_debian_packages": ["python3"]},
            "reset": {"fresh_instances": 2},
            "runtime_path_bindings": {
                digest("output-file-0"): "/home/user/a",
                digest("output-file-1"): "/home/user/b",
                digest("output-file-2"): "/home/user/c",
                digest("output-file-3"): "/home/user/d",
                digest("output-dir-0"): "/home/user/e",
                digest("output-dir-1"): "/home/user/f",
                digest("pre-existing-docs-directory"): "/home/user/docs",
            },
        })
        task137_contract.validate_config(config)

    def test_formal_task141_config_rejects_nonwritable_nonroot_identity(self):
        _, _, config = make_policy_fixture()
        config.update({
            "container_identity": {
                "uid": 1002, "gid": 1002, "home": "/home/user", "capabilities": [],
                "capability_masks": {"CapEff": "0x0", "CapPrm": "0x0",
                                     "CapInh": "0x0", "CapBnd": "0x0"},
                "privilege_mode": "non-root-no-capabilities",
            },
            "build": {"platform": "linux/amd64", "container_python_version_prefix": "3.10.",
                      "required_debian_packages": ["python3"]},
            "reset": {"fresh_instances": 2},
            "runtime_path_bindings": {
                digest("output-file-0"): "/home/user/a",
                digest("output-file-1"): "/home/user/b",
                digest("output-file-2"): "/home/user/c",
                digest("output-file-3"): "/home/user/d",
                digest("output-dir-0"): "/home/user/e",
                digest("output-dir-1"): "/home/user/f",
                digest("pre-existing-docs-directory"): "/home/user/docs",
            },
        })
        with self.assertRaises(task137_contract.Task137ContractError):
            task137_contract.validate_config(config)


if __name__ == "__main__":
    unittest.main()
