"""Task135 frozen-policy binding and runtime source verification for Task137."""

from __future__ import annotations

import ast
import hashlib
import os
from pathlib import Path
from typing import Any, Mapping

import task137_semantics as audit
import task137_source_hash_recheck as independent_source_audit
from task137_policy_contract import Task137PolicyError, validate_v2_lineage


class Task137PolicyError(ValueError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def assertion_inventory(path: Path) -> dict[str, dict[int, str]]:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=path.name)
    result: dict[str, dict[int, str]] = {}
    for function, _classes, case_id in audit._test_functions(tree, path.name):
        sites: dict[int, str] = {}
        for node in audit._executed_nodes(function):
            if isinstance(node, ast.Assert):
                line = int(node.lineno)
                if line in sites:
                    raise Task137PolicyError("multiple assertion nodes share one source line")
                sites[line] = sha256_text(ast.dump(node, include_attributes=False))
        if case_id in result:
            raise Task137PolicyError("duplicate pytest testcase identity in frozen source")
        result[case_id] = sites
    return result


def testcase_function_inventory(path: Path) -> dict[str, str]:
    """Map each frozen pytest testcase identity to its exact Python function."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
    result: dict[str, str] = {}
    for function, _classes, case_id in audit._test_functions(tree, path.name):
        if case_id in result:
            raise Task137PolicyError("duplicate pytest testcase identity in frozen source")
        result[case_id] = function.name
    return result


def _assertions_as_pairs(items: Any) -> set[tuple[int, str]]:
    if not isinstance(items, list):
        raise Task137PolicyError("frozen assertion inventory is not a list")
    pairs: set[tuple[int, str]] = set()
    for item in items:
        if not isinstance(item, dict) or type(item.get("line")) is not int:
            raise Task137PolicyError("frozen assertion site is malformed")
        digest = item.get("sha256")
        if not isinstance(digest, str) or len(digest) != 64:
            raise Task137PolicyError("frozen assertion hash is malformed")
        pair = (item["line"], digest)
        if pair in pairs:
            raise Task137PolicyError("frozen assertion site is duplicated")
        pairs.add(pair)
    return pairs


def runtime_path_bindings(test_file: Path, policy: Mapping[str, Any]) -> dict[str, str]:
    """Resolve only policy-listed paths using the frozen static analyzer."""
    verifier = policy.get("verifier", {})
    initial = policy.get("initial_state", {})
    reference = policy.get("reference", {})
    wanted = set(initial.get("expected_absent_output_path_sha256", []))
    wanted.add(initial.get("policy_directory_path_sha256"))
    wanted.update(reference.get("created_directory_path_sha256", []))
    if None in wanted or not wanted:
        raise Task137PolicyError("Task135 policy path inventory is incomplete")
    tree = ast.parse(test_file.read_text(encoding="utf-8"), filename=test_file.name)
    module_values = audit._module_path_values(tree)
    found: dict[str, set[str]] = {digest: set() for digest in wanted}
    for node in ast.walk(tree):
        resolved = audit._path_expr(node, module_values)
        if resolved is None:
            continue
        normalized = audit._normalized_task_path(resolved)
        digest = sha256_text(normalized)
        if digest in found:
            found[digest].add(normalized)
    bindings: dict[str, str] = {}
    for digest, candidates in found.items():
        if len(candidates) != 1:
            raise Task137PolicyError("a frozen task path cannot be uniquely resolved from source")
        bindings[digest] = next(iter(candidates))
    expected_files = set(reference.get("created_file_path_sha256", []))
    if not expected_files.issubset(bindings):
        raise Task137PolicyError("a reference-created file path is not bound")
    if bindings.get(initial.get("policy_directory_path_sha256")) is None:
        raise Task137PolicyError("the policy directory path is not bound")
    return bindings


def validate_task137_runtime_sources(
    *,
    policy_v1: Mapping[str, Any],
    evidence_v1: Mapping[str, Any],
    policy: Mapping[str, Any],
    evidence: Mapping[str, Any],
    source_recheck: Mapping[str, Any],
    policy_v1_sha256: str,
    evidence_v1_sha256: str,
    source_recheck_sha256: str,
    source_recheck_code_sha256: str,
    verifier_path: Path,
    initial_state_path: Path,
    reference_path: Path,
    declared_path_bindings: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Recheck Task135 V1 lineage, Task137 V2 and actual frozen source paths."""
    try:
        lineage = validate_v2_lineage(
            policy_v1=policy_v1, evidence_v1=evidence_v1,
            policy_v2=policy, evidence_v2=evidence, source_recheck=source_recheck,
            policy_v1_sha256=policy_v1_sha256, evidence_v1_sha256=evidence_v1_sha256,
            source_recheck_sha256=source_recheck_sha256,
            source_recheck_code_sha256=source_recheck_code_sha256,
        )
    except Task137PolicyError:
        raise

    if sha256_file(verifier_path) != policy["verifier"]["sha256"]:
        raise Task137PolicyError("frozen Verifier source SHA differs from Task137 V2 policy")
    if sha256_file(initial_state_path) != policy["initial_state"]["sha256"]:
        raise Task137PolicyError("frozen initial-state source SHA differs from Task137 V2 policy")
    if sha256_file(reference_path) != policy["reference"]["sha256"]:
        raise Task137PolicyError("frozen Reference source SHA differs from Task137 V2 policy")

    audit_result = audit.audit_test_semantics(verifier_path, reference_path, initial_state_path)
    declared_cases = {item["case_id_sha256"]: item for item in policy["verifier"]["cases"]}
    audited_cases = {item["case_id_sha256"]: item for item in audit_result["cases"]}
    if len(declared_cases) != 5 or set(declared_cases) != set(audited_cases):
        raise Task137PolicyError("raw frozen Verifier testcase inventory differs from policy")
    actual_sites = assertion_inventory(verifier_path)
    if set(actual_sites) != set(declared_cases):
        raise Task137PolicyError("AST assertion inventory does not match frozen testcase identities")
    for case_id, declared in declared_cases.items():
        observed = audited_cases[case_id]
        if observed.get("source_span_sha256") != declared.get("source_span_sha256"):
            raise Task137PolicyError("frozen testcase source span differs from policy")
        declared_accesses = sorted(
            (item.get("line"), item.get("operation"), item.get("path_sha256"))
            for item in declared.get("file_accesses", [])
        )
        observed_accesses = sorted(
            (item.get("line"), item.get("operation"), item.get("path_sha256"))
            for item in observed.get("file_accesses", [])
        )
        if observed_accesses != declared_accesses:
            raise Task137PolicyError("raw frozen testcase file accesses differ from policy")
        actual_pair = {(line, digest) for line, digest in actual_sites[case_id].items()}
        if actual_pair != _assertions_as_pairs(declared.get("assertion_sites")):
            raise Task137PolicyError("AST assertion line/hash inventory differs from Task137 V2 policy")

    initial_cases = {item["case_id_sha256"]: item for item in policy["initial_state"]["cases"]}
    initial_sites = assertion_inventory(initial_state_path)
    if len(initial_cases) != 5 or set(initial_cases) != set(initial_sites):
        raise Task137PolicyError("raw initial-state testcase inventory differs from policy")
    for case_id, declared in initial_cases.items():
        actual_pair = {(line, digest) for line, digest in initial_sites[case_id].items()}
        if actual_pair != _assertions_as_pairs(declared.get("assertion_sites")):
            raise Task137PolicyError("initial-state assertion line/hash differs from Task135 policy")

    if audit_result.get("unresolved_file_access_count") != 0:
        raise Task137PolicyError("raw frozen tests retain an unresolved filesystem access")

    # The inherited line-oriented shell analyzer cannot parse this frozen
    # Reference's compound commands. Do not treat its partial write inventory
    # as authoritative; re-parse the actual mounted script with the independent
    # Task137 source checker and require exact task-output and directory sets.
    reference_result = independent_source_audit.audit_reference(
        reference_path, dict(policy["reference"]), initial_cwd="/home/user",
        initial_variables={"HOME": "/home/user"},
    )
    expected_outputs = set(policy["reference"]["created_file_path_sha256"])
    expected_dirs = set(policy["reference"]["created_directory_path_sha256"])
    if (reference_result.get("source_sha256") != policy["reference"]["sha256"]
            or set(reference_result.get("file_write_path_sha256", [])) != expected_outputs
            or set(reference_result.get("directory_write_path_sha256", [])) != expected_dirs
            or reference_result.get("file_write_inventory_match") is not True
            or reference_result.get("directory_write_inventory_match") is not True
            or reference_result.get("task_output_inventory_match") is not True
            or reference_result.get("unresolved_count") != 0):
        raise Task137PolicyError("independent raw Reference task-output inventory differs from Task137 V2 policy")

    bindings = runtime_path_bindings(verifier_path, policy)
    if declared_path_bindings is not None and dict(declared_path_bindings) != bindings:
        raise Task137PolicyError("runtime path bindings differ from source-derived policy paths")
    return {
        "status": "PASS",
        "lineage": lineage,
        "policy_schema": policy["schema"],
        "verifier_sha256": sha256_file(verifier_path),
        "initial_state_sha256": sha256_file(initial_state_path),
        "reference_sha256": sha256_file(reference_path),
        "verifier_case_count": len(declared_cases),
        "initial_state_case_count": len(initial_cases),
        "assertion_site_count": sum(len(sites) for sites in actual_sites.values()),
        "reference_task_output_files": len(expected_outputs),
        "reference_task_output_directories": len(expected_dirs),
        "reference_independent_parser_status": "PASS",
        "inherited_line_parser_unresolved_count": len(audit_result.get("unresolved_reference_writes", [])),
        "runtime_path_binding_sha256": hashlib.sha256(
            str(sorted(bindings.items())).encode("utf-8")
        ).hexdigest(),
    }


def observe_pristine_path_state(config: Mapping[str, Any]) -> dict[str, Any]:
    """Read only the predeclared output paths and the conditional output directory."""
    policy = config["semantic_audit"]["policy"]
    bindings = config["runtime_path_bindings"]
    initial = policy["initial_state"]
    directory_sha = initial["policy_directory_path_sha256"]
    directory_raw = bindings.get(directory_sha)
    if not isinstance(directory_raw, str):
        raise Task137PolicyError("conditional output directory binding is absent")
    directory = Path(directory_raw)
    if not os.path.lexists(directory):
        directory_state = "ABSENT"
    elif directory.is_symlink() or not directory.is_dir():
        return {"status": "INVALID", "directory_state": "INVALID_DIRECTORY_OBJECT"}
    else:
        directory_state = "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"

    output_states: dict[str, str] = {}
    for digest in policy["reference"]["created_file_path_sha256"]:
        raw = bindings.get(digest)
        if not isinstance(raw, str):
            raise Task137PolicyError("a reference-created output binding is absent")
        path = Path(raw)
        if os.path.lexists(path):
            output_states[digest] = "PRESENT"
        else:
            output_states[digest] = "ABSENT"
    if any(value != "ABSENT" for value in output_states.values()):
        return {"status": "INVALID", "directory_state": directory_state,
                "output_states": output_states}
    return {"status": "PASS", "directory_state": directory_state,
            "output_states": output_states}


def validate_runtime_verifier_source(config: Mapping[str, Any], verifier_path: Path) -> dict[str, Any]:
    """Bind the mounted verifier bytes and all assertion locations to policy."""
    if config.get("synthetic_only") is True:
        if sha256_file(verifier_path) != config["verifier"]["sha256"]:
            raise Task137PolicyError("synthetic verifier SHA mismatch")
        actual = assertion_inventory(verifier_path)
        policy_cases = config["semantic_audit"]["policy"]["verifier_cases"]
        declared = {
            item["case_id_sha256"]: {
                site["line"]: site["sha256"] for site in item.get("assertion_sites", [])
            }
            for item in policy_cases
        }
        if actual != declared:
            raise Task137PolicyError("synthetic verifier assertion inventory differs")
        return {"status": "PASS", "case_count": len(actual)}

    policy = config["semantic_audit"]["policy"]
    semantic = config["semantic_audit"]
    validate_task137_runtime_sources(
        policy_v1=semantic["policy_v1"], evidence_v1=semantic["policy_evidence_v1"],
        policy=policy, evidence=semantic["policy_evidence"],
        source_recheck=semantic["source_recheck"],
        policy_v1_sha256=semantic["policy_v1_sha256"],
        evidence_v1_sha256=semantic["policy_evidence_v1_sha256"],
        source_recheck_sha256=semantic["source_recheck_sha256"],
        source_recheck_code_sha256=semantic["source_recheck_code_sha256"],
        verifier_path=verifier_path,
        initial_state_path=Path("/task137/test_initial_state.py"),
        reference_path=Path("/task137-reference/solve.sh"),
        declared_path_bindings=config["runtime_path_bindings"],
    )
    if sha256_file(verifier_path) != policy["verifier"]["sha256"]:
        raise Task137PolicyError("mounted Verifier SHA differs from Task135 policy")
    actual = assertion_inventory(verifier_path)
    declared = {
        item["case_id_sha256"]: {
            site["line"]: site["sha256"] for site in item.get("assertion_sites", [])
        }
        for item in policy["verifier"]["cases"]
    }
    if actual != declared:
        raise Task137PolicyError("mounted Verifier AST assertion inventory differs from policy")
    bindings = runtime_path_bindings(verifier_path, policy)
    if bindings != dict(config["runtime_path_bindings"]):
        raise Task137PolicyError("mounted Verifier path resolution differs from frozen bindings")
    return {"status": "PASS", "verifier_sha256": sha256_file(verifier_path),
            "case_count": len(actual),
            "assertion_site_count": sum(len(sites) for sites in actual.values())}
