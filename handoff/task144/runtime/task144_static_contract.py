"""Static-only integrity checks for Task144's frozen PRIMARY contracts.

This module never executes a frozen verifier, initial-state test, or reference
script. Source-tree auditing is read-only and emits identities/counts only.
"""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path, PurePosixPath
from typing import Any


SCHEMA = "TASK144_STATIC_POLICY_BUNDLE_V1"
EXPECTED_MANIFEST_SHA256 = "8f383867b3ed9d9e567ab74eda3b7ca36dcd17c59f3cec73dcfbef919e5770a4"
EXPECTED_INDICES = (137, 138, 139)
TASK_IDS = {
    137: "task_000000_bd9b4fcf",
    138: "task_000000_164fd07b",
    139: "task_000000_8113449f",
}


class Task144ContractError(ValueError):
    """Raised when a static policy is not bound to the frozen candidate."""


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def canonical_sha256(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256_bytes(raw.encode("utf-8"))


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise Task144ContractError("Task144 JSON input is unreadable") from exc
    if not isinstance(value, dict):
        raise Task144ContractError("Task144 JSON root must be an object")
    return value


def _candidate_index(manifest: dict[str, Any]) -> dict[int, dict[str, Any]]:
    candidates = manifest.get("candidates")
    if not isinstance(candidates, list):
        raise Task144ContractError("frozen Task122 candidates are missing")
    result = {}
    for row in candidates:
        if isinstance(row, dict) and type(row.get("ordered_index")) is int:
            result[row["ordered_index"]] = row
    return result


def validate_bundle(repo_root: Path) -> dict[str, Any]:
    """Validate policy/evidence linkage and frozen Task122 identities."""
    manifest_path = repo_root / "handoff/task122/TASK122_FROZEN_EVAL_MANIFEST.json"
    if not manifest_path.is_file() or sha256_file(manifest_path) != EXPECTED_MANIFEST_SHA256:
        raise Task144ContractError("Task122 manifest identity mismatch")
    manifest = _read_json(manifest_path)
    candidates = _candidate_index(manifest)
    readiness_path = repo_root / "handoff/task144/TASK144_PRIMARY_READINESS.json"
    readiness = _read_json(readiness_path)
    if readiness.get("schema") != SCHEMA:
        raise Task144ContractError("Task144 readiness schema mismatch")
    if readiness.get("task122_manifest_sha256") != EXPECTED_MANIFEST_SHA256:
        raise Task144ContractError("readiness is not bound to the frozen manifest")
    rows = readiness.get("tasks")
    if not isinstance(rows, list) or tuple(row.get("ordered_index") for row in rows if isinstance(row, dict)) != EXPECTED_INDICES:
        raise Task144ContractError("readiness task order must remain 137, 138, 139")

    accepted_modes = {"PASS", "TASK_NEGATIVE", "CONDITIONAL", "INVALID_ENVIRONMENT"}
    verified = []
    for row in rows:
        index = row["ordered_index"]
        if row.get("task_id") != TASK_IDS[index] or index not in candidates:
            raise Task144ContractError("Task144 candidate identity mismatch")
        frozen = candidates[index]
        source = frozen.get("environment_source", {})
        if frozen.get("prior_preassigned_role") != "PRIMARY":
            raise Task144ContractError("candidate is not a frozen PRIMARY")
        if source.get("source_tree_sha256_expected") != row.get("source_tree_sha256"):
            raise Task144ContractError("policy source-tree digest differs from Task122")
        policy_path = repo_root / row["policy_path"]
        evidence_path = repo_root / row["evidence_path"]
        if sha256_file(policy_path) != row.get("policy_sha256"):
            raise Task144ContractError("static policy SHA256 mismatch")
        if sha256_file(evidence_path) != row.get("evidence_sha256"):
            raise Task144ContractError("static evidence SHA256 mismatch")
        policy = _read_json(policy_path)
        evidence = _read_json(evidence_path)
        if policy.get("schema") != "TASK144_PRIMARY_SEMANTIC_POLICY_V1":
            raise Task144ContractError("per-task policy schema mismatch")
        if evidence.get("schema") != "TASK144_PRIMARY_STATIC_EVIDENCE_V1":
            raise Task144ContractError("per-task evidence schema mismatch")
        if policy.get("ordered_index") != index or evidence.get("ordered_index") != index:
            raise Task144ContractError("policy/evidence index mismatch")
        if policy.get("task_id") != row["task_id"] or evidence.get("task_id") != row["task_id"]:
            raise Task144ContractError("policy/evidence task identity mismatch")
        if policy.get("source_tree_sha256") != row["source_tree_sha256"] or evidence.get("source_tree_sha256") != row["source_tree_sha256"]:
            raise Task144ContractError("policy/evidence source-tree mismatch")
        if policy.get("evidence_sha256") != row["evidence_sha256"]:
            raise Task144ContractError("policy does not bind its companion evidence")

        verifier = policy.get("verifier")
        initial = policy.get("initial_state")
        if not isinstance(verifier, dict) or not isinstance(initial, dict):
            raise Task144ContractError("policy verifier/initial-state contracts are absent")
        cases = verifier.get("cases")
        if not isinstance(cases, list) or len(cases) != verifier.get("expanded_case_count"):
            raise Task144ContractError("expanded verifier testcase count mismatch")
        case_ids = [case.get("case_id_sha256") for case in cases if isinstance(case, dict)]
        if len(case_ids) != len(cases) or len(set(case_ids)) != len(cases):
            raise Task144ContractError("testcase identities are missing or duplicated")
        functions = {case.get("function_id_sha256") for case in cases}
        if len(functions) != verifier.get("test_function_count"):
            raise Task144ContractError("function and expanded testcase inventories disagree")
        if any(case.get("pristine_expected") not in accepted_modes for case in cases):
            raise Task144ContractError("unknown Pristine expectation mode")
        access_rows = evidence.get("verifier_access_evidence")
        if not isinstance(access_rows, list):
            raise Task144ContractError("verifier access evidence is missing")
        access_ids = [item.get("case_id_sha256") for item in access_rows if isinstance(item, dict)]
        if len(access_ids) != len(access_rows) or len(set(access_ids)) != len(access_ids):
            raise Task144ContractError("verifier access evidence identities are missing or duplicated")
        if set(access_ids) != set(case_ids):
            raise Task144ContractError("verifier access evidence does not cover the exact testcase set")
        access_by_case = {item["case_id_sha256"]: item for item in access_rows}
        for case in cases:
            failure = case.get("expected_failure")
            if failure is None:
                if case["pristine_expected"] == "TASK_NEGATIVE":
                    raise Task144ContractError("negative case is missing precise failure evidence")
                continue
            case_access = access_by_case[case["case_id_sha256"]].get("sites")
            if not isinstance(case_access, list) or not case_access:
                raise Task144ContractError("expected failure has no source access evidence")
            bound_path_sites = [
                site for site in case_access
                if site.get("path_sha256") == failure.get("path_sha256")
            ]
            if not bound_path_sites:
                raise Task144ContractError("expected failure path is absent from testcase access evidence")
            if failure.get("exception_type") == "FileNotFoundError":
                if failure.get("path_role") != "TASK_OUTPUT" or failure.get("path_sha256") not in evidence.get("reference", {}).get("output_path_sha256", []):
                    raise Task144ContractError("FileNotFoundError is not bound to an approved output")
                if not failure.get("site_sha256") or type(failure.get("line")) is not int:
                    raise Task144ContractError("FileNotFoundError site binding is incomplete")
                if not any(site.get("line") == failure["line"] for site in bound_path_sites):
                    # A direct read may be recorded at the exact source line, or its
                    # verifier evidence may bind an equivalent operation/path site.
                    raise Task144ContractError("FileNotFoundError line/path pair is not in access evidence")
            elif failure.get("exception_type") == "AssertionError":
                if not failure.get("assertion_source_sha256") or type(failure.get("line")) is not int:
                    raise Task144ContractError("AssertionError site binding is incomplete")
            else:
                raise Task144ContractError("unapproved Pristine exception type")
        if len(initial.get("test_function_id_sha256s", [])) != initial.get("test_function_count"):
            raise Task144ContractError("initial-state test inventory is incomplete")
        if initial.get("all_expected_to_pass") is not True:
            raise Task144ContractError("initial-state suite must be a precondition, not a reward source")
        verified.append({
            "ordered_index": index,
            "test_function_count": verifier["test_function_count"],
            "expanded_case_count": verifier["expanded_case_count"],
            "allowed_fnf_cases": sum(
                case.get("expected_failure", {}).get("exception_type") == "FileNotFoundError"
                for case in cases
            ),
            "static_semantics_status": policy.get("static_semantics_status"),
            "preclaim_status": policy.get("preclaim_status"),
        })
    return {
        "schema": "TASK144_STATIC_BUNDLE_VALIDATION_V1",
        "status": "PASS",
        "task122_manifest_sha256": EXPECTED_MANIFEST_SHA256,
        "verified_tasks": verified,
    }


def _normalize_path(value: str) -> str:
    candidate = PurePosixPath(value)
    return str(candidate if candidate.is_absolute() else PurePosixPath("/home/user") / candidate)


def _path_value(node: ast.AST, values: dict[str, str]) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return values.get(node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left, right = _path_value(node.left, values), _path_value(node.right, values)
        return str(PurePosixPath(left) / right) if left and right else None
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Name) and func.id in {"Path", "PurePath", "PurePosixPath"} and node.args:
            return _path_value(node.args[0], values)
        if (isinstance(func, ast.Attribute) and func.attr == "join"
                and isinstance(func.value, ast.Attribute) and func.value.attr == "path"):
            parts = [_path_value(arg, values) for arg in node.args]
            if parts and all(part is not None for part in parts):
                return str(PurePosixPath(parts[0]).joinpath(*parts[1:]))
    return None


def _module_paths(tree: ast.Module) -> dict[str, str]:
    values: dict[str, str] = {}
    for statement in tree.body:
        if not isinstance(statement, (ast.Assign, ast.AnnAssign)) or statement.value is None:
            continue
        value = _path_value(statement.value, values)
        targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
        if value is not None:
            for target in targets:
                if isinstance(target, ast.Name):
                    values[target.id] = value
    return values


def _tree_identity(root: Path) -> tuple[str, int, int]:
    if not root.is_dir():
        raise Task144ContractError("frozen source tree is not present")
    digest = hashlib.sha256()
    file_count = 0
    total_bytes = 0
    for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
        if path.is_symlink():
            raise Task144ContractError("frozen source tree contains a symlink")
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix().encode("utf-8")
        size = path.stat().st_size
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(size.to_bytes(8, "big"))
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        file_count += 1
        total_bytes += size
    return digest.hexdigest(), file_count, total_bytes


def _expanded_test_count(function: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    count = 1
    for decorator in function.decorator_list:
        if not (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
                and decorator.func.attr == "parametrize"):
            continue
        if len(decorator.args) < 2 or not isinstance(decorator.args[1], (ast.List, ast.Tuple)):
            raise Task144ContractError("dynamic initial-state parameterization is unresolved")
        count *= len(decorator.args[1].elts)
    return count


def audit_frozen_source_tree(policy: dict[str, Any], evidence: dict[str, Any], source_root: Path) -> dict[str, Any]:
    """Recompute frozen identities and testcase/function AST bindings, read-only."""
    tree_sha, file_count, total_bytes = _tree_identity(source_root)
    if tree_sha != policy["source_tree_sha256"]:
        raise Task144ContractError("frozen source-tree SHA256 mismatch")
    file_roles = evidence["source_files"]
    role_paths = {
        "verifier": source_root / "tests/test_final_state.py",
        "initial_state": source_root / "environment/test_initial_state.py",
        "reference": source_root / "solution/solve.sh",
        "dockerfile": source_root / "environment/Dockerfile",
    }
    for role, path in role_paths.items():
        if sha256_file(path) != file_roles[role]["sha256"]:
            raise Task144ContractError(f"frozen {role} file SHA256 mismatch")

    verifier_path = role_paths["verifier"]
    raw = verifier_path.read_bytes()
    text = raw.decode("utf-8")
    tree = ast.parse(text, filename="tests/test_final_state.py")
    functions = {
        node.name: node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")
    }
    cases = policy["verifier"]["cases"]
    if len(functions) != policy["verifier"]["test_function_count"]:
        raise Task144ContractError("frozen verifier function count changed")
    function_ids = {sha256_bytes(name.encode("utf-8")): name for name in functions}
    if set(function_ids) != {case["function_id_sha256"] for case in cases}:
        raise Task144ContractError("frozen verifier function inventory changed")
    values = _module_paths(tree)
    checked_cases = 0
    for function_id, function_name in function_ids.items():
        function = functions[function_name]
        source_span = ast.get_source_segment(text, function)
        span_sha = sha256_bytes(source_span.encode("utf-8")) if source_span is not None else None
        function_cases = [case for case in cases if case["function_id_sha256"] == function_id]
        if any(case["function_source_sha256"] != span_sha for case in function_cases):
            raise Task144ContractError("frozen verifier function source-span SHA256 mismatch")
        parameterized = []
        for decorator in function.decorator_list:
            if (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
                    and decorator.func.attr == "parametrize" and len(decorator.args) > 1):
                arg = decorator.args[1]
                if isinstance(arg, (ast.List, ast.Tuple)):
                    for ordinal, element in enumerate(arg.elts):
                        elements = element.elts if isinstance(element, (ast.Tuple, ast.List)) else [element]
                        parameterized.append((ordinal, sha256_bytes(ast.dump(element, include_attributes=False).encode()), elements))
        if parameterized:
            if len(parameterized) != len(function_cases):
                raise Task144ContractError("pytest parameter expansion count mismatch")
            for ordinal, parameter_sha, elements in parameterized:
                case = next((item for item in function_cases if item["parameter_ordinal"] == ordinal), None)
                if case is None:
                    raise Task144ContractError("pytest parameter ordinal missing from policy")
                case_seed = f"TASK144-CASE-V1|{policy['ordered_index']}|{sha256_bytes(raw)}|{function_name}|{ordinal}|{parameter_sha}"
                if sha256_bytes(case_seed.encode()) != case["case_id_sha256"]:
                    raise Task144ContractError("parameterized testcase identity mismatch")
                if case.get("parameter_path_sha256"):
                    path_value = _path_value(elements[0], values) if elements else None
                    actual = sha256_bytes(_normalize_path(path_value).encode()) if path_value else None
                    if actual != case["parameter_path_sha256"]:
                        raise Task144ContractError("parameter target path identity mismatch")
                checked_cases += 1
        else:
            if len(function_cases) != 1 or function_cases[0]["parameter_ordinal"] is not None:
                raise Task144ContractError("non-parameterized testcase inventory mismatch")
            case = function_cases[0]
            case_seed = f"TASK144-CASE-V1|{policy['ordered_index']}|{sha256_bytes(raw)}|{function_name}|0|NO_PARAM"
            if sha256_bytes(case_seed.encode()) != case["case_id_sha256"]:
                raise Task144ContractError("testcase identity mismatch")
            checked_cases += 1
        for case in function_cases:
            failure = case.get("expected_failure")
            if not failure:
                continue
            if failure["exception_type"] == "AssertionError":
                matches = [node for node in ast.walk(function) if isinstance(node, ast.Assert) and node.lineno == failure["line"]]
                source_segment = ast.get_source_segment(text, matches[0]) if len(matches) == 1 else None
                if source_segment is None or sha256_bytes(source_segment.encode("utf-8")) != failure["assertion_source_sha256"]:
                    raise Task144ContractError("frozen AssertionError source binding mismatch")
            else:
                line = verifier_path.read_text(encoding="utf-8").splitlines()[failure["line"] - 1]
                if sha256_bytes(line.encode("utf-8")) != failure["site_sha256"]:
                    raise Task144ContractError("frozen exception site source binding mismatch")
                call_paths = []
                for node in ast.walk(function):
                    if not isinstance(node, ast.Call) or node.lineno != failure["line"]:
                        continue
                    if (isinstance(node.func, ast.Attribute) and node.func.attr == "stat"
                            and isinstance(node.func.value, ast.Name) and node.func.value.id == "os"
                            and node.args):
                        call_paths.append(_path_value(node.args[0], values))
                    elif isinstance(node.func, ast.Attribute) and node.func.attr in {"read_bytes", "read_text", "stat", "iterdir", "open"}:
                        call_paths.append(_path_value(node.func.value, values))
                    elif isinstance(node.func, ast.Name) and node.func.id == "open" and node.args:
                        call_paths.append(_path_value(node.args[0], values))
                resolved_hashes = {
                    sha256_bytes(_normalize_path(value).encode("utf-8"))
                    for value in call_paths if value is not None
                }
                if resolved_hashes and failure["path_sha256"] not in resolved_hashes:
                    raise Task144ContractError("FileNotFoundError path differs from frozen source expression")
                if not resolved_hashes and not failure.get("deterministic_first_missing_path"):
                    raise Task144ContractError("FileNotFoundError path cannot be statically resolved")

    initial_text = role_paths["initial_state"].read_text(encoding="utf-8")
    initial_tree = ast.parse(initial_text, filename="environment/test_initial_state.py")
    initial_functions = [node for node in initial_tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
    if len(initial_functions) != policy["initial_state"]["test_function_count"]:
        raise Task144ContractError("frozen initial-state test function count mismatch")
    initial_cases = sum(_expanded_test_count(node) for node in initial_functions)
    if initial_cases != policy["initial_state"]["expanded_case_count"]:
        raise Task144ContractError("frozen initial-state parameter expansion count mismatch")
    expected_initial = set(policy["initial_state"]["test_function_id_sha256s"])
    observed_initial = {sha256_bytes(node.name.encode("utf-8")) for node in initial_functions}
    if observed_initial != expected_initial:
        raise Task144ContractError("frozen initial-state function inventory mismatch")

    return {
        "status": "SOURCE_IDENTITY_AND_TESTCASE_BINDINGS_PASS",
        "ordered_index": policy["ordered_index"],
        "source_tree_sha256": tree_sha,
        "file_count": file_count,
        "total_bytes": total_bytes,
        "verifier_test_functions": len(functions),
        "expanded_verifier_cases": checked_cases,
        "initial_state_test_functions": len(initial_functions),
        "expanded_initial_state_cases": initial_cases,
        "tests_executed": False,
        "reference_executed": False,
    }
