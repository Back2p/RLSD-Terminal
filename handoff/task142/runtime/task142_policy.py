"""Strict, source-derived semantic contract for Task122 index136.

The builder never imports or executes the frozen tests or Reference. It parses
their bytes, binds the exact pytest identities and source sites, and rejects
any difference from the reviewed Task142 source contract.
"""

from __future__ import annotations

import ast
import hashlib
import json
import posixpath
import re
import shlex
from pathlib import Path
from typing import Any, Mapping


SCHEMA = "TASK142_INDEX136_SEMANTIC_POLICY_V1"
EVIDENCE_SCHEMA = "TASK142_INDEX136_STATIC_COVERAGE_EVIDENCE_V1"
TASK_ID = "task_000000_edfab650"
INDEX = 136
SOURCE_TREE_SHA256 = "51571584ee99d669ab38efe07c28c3c1f5a33c3b4204ddccb38cbce520c9efca"
VERIFIER_SHA256 = "7bec989ffd2726a11221b0350078522cb9aaac12969f365ce9aa0e85f0671e9d"
INITIAL_SHA256 = "7b73379998c11879343d4abd607c225d11b6ac59f470c6279676382f5d4ce268"
REFERENCE_SHA256 = "4bca6445b21a08526a454be911203b13f23fd0279e012088fe6ab7673631d7c5"
DOCKERFILE_SHA256 = "2d550d0a743bfd070fb1c51c6c6911c04ec923d59c24e3916289e0617d1c1487"
REFERENCE_PRINTF_FORMAT_SHA256 = "996523bb3223576d72d3205b87494a924f9ce9b2acbc9acb4c2ad13d49e58c2d"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

PATH_SHA256 = {
    "important_data_dir": "7e87046188d97870b5b7e58e6a21345fd9492228c4999f79f3bac63def1ddc12",
    "secure_backups_dir": "606ec910250120e826bcb43455e71bce696e18e10bcb23d96ad88b75e639544c",
    "archive": "272c5a85249eec0a148ecc07fcb575670d893d384b2cb1469ba51e36c9313c3b",
    "backup_log": "f03a9405c48572be49fc46812fbd038c0c41e499313c2224e298928ae70d3fe7",
    "input_file_1": "8ae013c39e14b80712641b094372b57d3436232d043133e5ce2ba1c7182ac5fc",
    "input_file_2": "5e1b8ca88fd8f86f649e058329aac15dba1c996eb8324356a95285427d90428d",
}

VERIFIER_CASES = {
    "test_archive_exists_and_permissions": {
        "case_id_sha256": "c224e9a7dea6bbc63ebbb483c5c65c8911d7613feece7d45b7c488c33de80ee6",
        "pristine_expectation": {"mode": "TASK_NEGATIVE", "basis": "archive output absent at exact existence assertion"},
        "task_outputs": [PATH_SHA256["archive"]],
        "allowed_failure": {"exception_type": "AssertionError", "line": 68,
                            "assertion_sha256": "2ed300a54d9c19768c4be84e44a1ccefbc7cc7b201d772df64ce8b7379af8ecf",
                            "trigger_path_sha256": PATH_SHA256["archive"], "access_line": 68,
                            "access_operation": "isfile",
                            "access_function": "test_archive_exists_and_permissions",
                            "access_call_sha256": "1b8fcec168cbcbeda68efe77e7b0936e02728566d2ba2a60e13288663440b3a2"},
        "accesses": [(68, "isfile", PATH_SHA256["archive"], "test_archive_exists_and_permissions",
                       "1b8fcec168cbcbeda68efe77e7b0936e02728566d2ba2a60e13288663440b3a2"),
                     (73, "helper:_file_mode", PATH_SHA256["archive"], "test_archive_exists_and_permissions",
                      "8c3d623b71eac327ae283d6efddd9e5f4907feb7f74c92bef55fcdb51f6ff72c"),
                     (42, "stat", PATH_SHA256["archive"], "_file_mode",
                      "87ce6c3c54ae64d7285eaaf35f8cb22f2b813fa4d0b25dd66fddd5c77d33afc0")],
    },
    "test_archive_contents_exact": {
        "case_id_sha256": "0c3a8f33c903a91a4615507e86763dd9f5d79604cab8cb7bb6712724e3715a7a",
        "pristine_expectation": {"mode": "TASK_NEGATIVE", "basis": "archive output absent at exact tar open"},
        "task_outputs": [PATH_SHA256["archive"]],
        "allowed_failure": {"exception_type": "FileNotFoundError", "frame_line": 88,
                            "frame_function": "test_archive_contents_exact", "access_line": 88,
                            "access_operation": "tarfile.open",
                            "access_function": "test_archive_contents_exact",
                            "access_call_sha256": "dec1a0c693d1aa443c768e54a67231fac829639f75ecbd7dbe38053bcf33bbee",
                            "trigger_path_sha256": PATH_SHA256["archive"]},
        "accesses": [(88, "tarfile.open", PATH_SHA256["archive"], "test_archive_contents_exact",
                       "dec1a0c693d1aa443c768e54a67231fac829639f75ecbd7dbe38053bcf33bbee")],
    },
    "test_backup_log_last_line_format_and_values": {
        "case_id_sha256": "7ee891b369d04adc1d8b331e1513dfc588cf365eb5f12945f4eebcd707fd03d9",
        "pristine_expectation": {"mode": "TASK_NEGATIVE", "basis": "precreated backup log is empty at exact non-empty assertion"},
        "task_outputs": sorted([PATH_SHA256["archive"], PATH_SHA256["backup_log"]]),
        "allowed_failure": {"exception_type": "AssertionError", "line": 117,
                            "assertion_sha256": "b3f1d617740449c7746049d5394f503d186f93dd26cc17139e0f3148b882cfd9",
                            "trigger_path_sha256": PATH_SHA256["backup_log"], "access_line": 114,
                            "access_operation": "open",
                            "access_function": "test_backup_log_last_line_format_and_values",
                            "access_call_sha256": "3c1bc8ab7416762518f186ba96dc182d7d66bb7a01ac99354131b55e3f73b979"},
        "accesses": [(110, "isfile", PATH_SHA256["backup_log"], "test_backup_log_last_line_format_and_values",
                       "34529d2635fa42cd86580ec7f626267df0023b58904cf3d573c2232d26e5beda"),
                     (114, "open", PATH_SHA256["backup_log"], "test_backup_log_last_line_format_and_values",
                      "3c1bc8ab7416762518f186ba96dc182d7d66bb7a01ac99354131b55e3f73b979"),
                     (157, "getsize", PATH_SHA256["archive"], "test_backup_log_last_line_format_and_values",
                      "c84747a912d654df03f9685a83bc5aa3894e9de15b1d4bb50454182fdf1da146")],
    },
}

INITIAL_CASES = {
    "test_important_data_directory_exists": "ba20a70989adc41bb2922ce1d34e04d72057c7cc5230b5e92e1b7c38eca47da6",
    "test_important_data_contains_exact_files": "7c2c31e94b48c2d245dc52ea08a441652a68264fe97d118c438b40ab73b36502",
    "test_file_contents[file1.txt-Alpha\\n]": "fe7536271fed3457d4e3a167ff41893bf83afb720e2d3d1418c240bfc9494c07",
    "test_file_contents[file2.txt-Beta\\n]": "d3fe209baad2b4d56f99cc7c8a0cf75e7a45cde15be7d00693bd00444fdeb4c8",
    "test_secure_backups_directory_exists_and_writable": "18e97e8568bede5e1ee07ac7bf5a15fb27ec22590072357099c769bec7311b16",
}


class Task142PolicyError(ValueError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _sha_text(value: str) -> str:
    return sha256_bytes(value.encode("utf-8"))


def _call_sha(node: ast.AST) -> str:
    return _sha_text(ast.dump(node, include_attributes=False))


def _module_constants(tree: ast.Module) -> dict[str, Any]:
    values: dict[str, Any] = {}
    pending = list(tree.body)
    for _ in range(len(pending) + 1):
        changed = False
        for node in pending:
            if not isinstance(node, ast.Assign) or len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                continue
            try:
                value = _constant(node.value, values)
            except Task142PolicyError:
                value = _path_expr(node.value, values)
            if value is not None and values.get(node.targets[0].id) != value:
                values[node.targets[0].id] = value
                changed = True
        if not changed:
            break
    return values


def _constant(node: ast.AST, values: Mapping[str, Any]) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name) and node.id in values:
        return values[node.id]
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        items = [_constant(item, values) for item in node.elts]
        return tuple(items) if isinstance(node, ast.Tuple) else (items if isinstance(node, ast.List) else set(items))
    if isinstance(node, ast.Dict):
        return {_constant(k, values): _constant(v, values) for k, v in zip(node.keys, node.values)}
    raise Task142PolicyError("source expression is not a bounded literal")


def _path_expr(node: ast.AST, values: Mapping[str, Any]) -> str | None:
    try:
        value = _constant(node, values)
        return value if isinstance(value, str) else None
    except Task142PolicyError:
        pass
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "join" and isinstance(node.func.value, ast.Attribute)
            and node.func.value.attr == "path" and isinstance(node.func.value.value, ast.Name)
            and node.func.value.value.id == "os" and not node.keywords):
        parts = [_path_expr(item, values) for item in node.args]
        if parts and all(item is not None for item in parts):
            return posixpath.normpath(posixpath.join(*[item for item in parts if item is not None]))
    return None


def _path_sha(path: str) -> str:
    normalized = posixpath.normpath(path if path.startswith("/") else posixpath.join("/home/user", path))
    return _sha_text(normalized)


def _functions(tree: ast.Module) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    found: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            if node.name in found:
                raise Task142PolicyError("duplicate frozen test function name")
            found[node.name] = node
    if not found:
        raise Task142PolicyError("frozen source has no top-level pytest tests")
    return found


def _all_functions(tree: ast.Module) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    """Return top-level functions, including helpers, without weakening test inventory."""
    return {node.name: node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _assertions(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[dict[str, Any]]:
    result = []
    pending = list(function.body)
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(node, ast.Assert):
            result.append({"line": node.lineno, "sha256": _call_sha(node)})
        pending.extend(ast.iter_child_nodes(node))
    return sorted(result, key=lambda item: item["line"])


def _call_node(tree: ast.Module, line: int, *, function_name: str,
               final_name: str) -> ast.Call:
    function = _functions(tree).get(function_name)
    if function is None:
        raise Task142PolicyError("expected frozen testcase function is absent")
    nodes = [node for node in ast.walk(function) if isinstance(node, ast.Call)
             and node.lineno == line
             and ((isinstance(node.func, ast.Attribute) and node.func.attr == final_name)
                  or (isinstance(node.func, ast.Name) and node.func.id == final_name))]
    if len(nodes) != 1:
        raise Task142PolicyError("expected source call is not unique at the frozen line")
    return nodes[0]


def _case_id(filename: str, function: str) -> str:
    return _sha_text(f"{Path(filename).stem}::{function}")


def _initial_case_id_map(tree: ast.Module) -> dict[str, str]:
    functions = _functions(tree)
    expected = set(INITIAL_CASES)
    result: dict[str, str] = {}
    for name, function in functions.items():
        param_decorators = [decorator for decorator in function.decorator_list
                            if isinstance(decorator, ast.Call)
                            and isinstance(decorator.func, ast.Attribute)
                            and decorator.func.attr == "parametrize"
                            and isinstance(decorator.func.value, ast.Attribute)
                            and decorator.func.value.attr == "mark"
                            and isinstance(decorator.func.value.value, ast.Name)
                            and decorator.func.value.value.id == "pytest"]
        if not param_decorators:
            identity = f"test_initial_state::{name}"
            result[identity.rsplit("::", 1)[-1]] = _sha_text(identity)
            continue
        if len(param_decorators) != 1 or name != "test_file_contents":
            raise Task142PolicyError("unreviewed parameterized initial-state test")
        decorator = param_decorators[0]
        if len(decorator.args) != 2 or decorator.keywords:
            raise Task142PolicyError("parameterized initial-state decorator shape changed")
        try:
            argnames = _constant(decorator.args[0], _module_constants(tree))
            raw_parameters = decorator.args[1]
            if not isinstance(argnames, str) or not isinstance(raw_parameters, (ast.List, ast.Tuple)):
                raise Task142PolicyError("parameter values are not statically enumerable")
            values = _module_constants(tree)
            parameter_rows = [_constant(row, values) for row in raw_parameters.elts]
        except (TypeError, ValueError, Task142PolicyError) as exc:
            raise Task142PolicyError("parameterized initial-state values are not frozen literals") from exc
        try:
            from _pytest.mark.structures import ParameterSet
            from _pytest.python import IdMaker
            parameter_sets = [ParameterSet.param(*row) for row in parameter_rows]
            ids = IdMaker(argnames=[item.strip() for item in argnames.split(",")],
                          parametersets=parameter_sets, idfn=None, ids=None, config=None,
                          nodeid="test_initial_state.py::test_file_contents",
                          func_name="test_file_contents").make_unique_parameterset_ids()
        except Exception as exc:
            raise Task142PolicyError("pinned pytest cannot derive parameterized testcase identities") from exc
        if len(ids) != len(parameter_rows):
            raise Task142PolicyError("pytest parameter identity count differs from frozen values")
        for item_id in ids:
            identity = f"test_initial_state::{name}[{item_id}]"
            result[identity.rsplit("::", 1)[-1]] = _sha_text(identity)
    if set(result) != expected or len(result) != len(expected):
        raise Task142PolicyError("frozen initial-state testcase identities differ from Task142 policy")
    return result


def _site(tree: ast.Module, values: Mapping[str, Any], *, function: str,
          line: int, method: str, path_expr: ast.AST | None = None,
          path_override: str | None = None, operation: str | None = None) -> dict[str, Any]:
    node = _call_node(tree, line, function_name=function, final_name=method)
    if path_override is not None:
        resolved = path_override
    elif path_expr is not None:
        resolved = _path_expr(path_expr, values)
    else:
        if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Attribute) and node.func.value.attr == "path":
            path_node = node.args[0] if node.args else None
        elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "os":
            path_node = node.args[0] if node.args else None
        elif isinstance(node.func, ast.Name) and node.func.id == "open":
            path_node = node.args[0] if node.args else None
        elif method == "open" and isinstance(node.func, ast.Attribute):
            path_node = node.func.value
        else:
            path_node = node.func.value if isinstance(node.func, ast.Attribute) else None
        resolved = _path_expr(path_node, values) if path_node is not None else None
    if resolved is None:
        raise Task142PolicyError("frozen file access path is not statically resolvable")
    normalized_digest = _path_sha(resolved)
    expected = {value for value in PATH_SHA256.values()}
    if normalized_digest not in expected:
        raise Task142PolicyError("frozen source resolves to an unapproved logical path")
    return {"line": line, "operation": operation or method,
            "function": function, "path_sha256": normalized_digest,
            "call_sha256": _call_sha(node)}


def _verifier_policy(path: Path) -> dict[str, Any]:
    if sha256_file(path) != VERIFIER_SHA256:
        raise Task142PolicyError("frozen Verifier bytes differ from Task122 identity")
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
    constants = _module_constants(tree)
    expected_functions = set(VERIFIER_CASES)
    functions = _functions(tree)
    if set(functions) != expected_functions:
        raise Task142PolicyError("frozen Verifier testcase function inventory changed")
    observed_paths = {
        "important_data_dir": _path_sha(constants.get("IMPORTANT_DIR", "")),
        "secure_backups_dir": _path_sha(constants.get("SECURE_BACKUPS_DIR", "")),
        "archive": _path_sha(constants.get("ARCHIVE_PATH", "")),
        "backup_log": _path_sha(constants.get("LOG_PATH", "")),
    }
    if any(observed_paths[key] != PATH_SHA256[key] for key in observed_paths):
        raise Task142PolicyError("frozen Verifier path constants differ from the reviewed logical targets")

    cases = []
    for function_name in sorted(expected_functions):
        spec = VERIFIER_CASES[function_name]
        case_accesses = []
        for line, method, path_sha, owner, call_sha in spec["accesses"]:
            if function_name == "test_archive_contents_exact" and line == 88:
                node = _call_node(tree, line, function_name=function_name, final_name="open")
                observed_call_sha = _call_sha(node)
                path_node = node.args[0] if node.args else None
                resolved = _path_expr(path_node, constants) if path_node is not None else None
                observed_path = _path_sha(resolved) if resolved else None
            elif owner == "_file_mode":
                helper = _all_functions(tree).get("_file_mode")
                calls = [node for node in ast.walk(helper) if isinstance(node, ast.Call)
                         and node.lineno == line and isinstance(node.func, ast.Attribute)
                         and node.func.attr == method] if helper else []
                observed_call_sha = _call_sha(calls[0]) if len(calls) == 1 else None
                observed_path = PATH_SHA256["archive"] if function_name == "test_archive_exists_and_permissions" else None
            elif method == "helper:_file_mode":
                node = _call_node(tree, line, function_name=function_name, final_name="_file_mode")
                observed_call_sha = _call_sha(node)
                observed_path = _path_sha(_path_expr(node.args[0], constants) or "")
            else:
                node = _call_node(tree, line, function_name=function_name, final_name=method)
                observed_call_sha = _call_sha(node)
                observed = _site(tree, constants, function=function_name, line=line,
                                 method=method, operation=method)
                observed_path = observed["path_sha256"]
            if observed_call_sha != call_sha or observed_path != path_sha:
                raise Task142PolicyError("Verifier file access differs from the frozen source-bound policy")
            case_accesses.append({"line": line, "operation": method, "path_sha256": path_sha,
                                  "function": owner, "call_sha256": call_sha})
        actual_assertions = _assertions(functions[function_name])
        allowed = dict(spec["allowed_failure"])
        assertion_line = allowed.get("line")
        if assertion_line is not None:
            matches = [item for item in actual_assertions if item["line"] == assertion_line]
            if len(matches) != 1 or matches[0]["sha256"] != allowed.get("assertion_sha256"):
                raise Task142PolicyError("allowed AssertionError is not bound to its exact frozen assert node")
        elif allowed.get("exception_type") == "FileNotFoundError":
            call = _call_node(tree, allowed["frame_line"], function_name=function_name, final_name="open")
            if (_call_sha(call) != allowed.get("access_call_sha256")
                    or _path_sha(_path_expr(call.args[0], constants) or "") != allowed.get("trigger_path_sha256")):
                raise Task142PolicyError("allowed missing-output read differs from its frozen call")
        cases.append({
            "case_id_sha256": spec["case_id_sha256"], "test_function": function_name,
            "assertion_sites": actual_assertions, "file_accesses": case_accesses,
            "task_output_path_sha256": spec["task_outputs"],
            "pristine_expectation": dict(spec["pristine_expectation"]),
            "allowed_failure_modes": [allowed],
        })
    if len(cases) != 3:
        raise Task142PolicyError("frozen Verifier case count differs from the reviewed contract")
    return {"sha256": VERIFIER_SHA256,
            "case_id_sha256": sorted(spec["case_id_sha256"] for spec in VERIFIER_CASES.values()),
            "case_count": len(cases), "cases": cases}


def _initial_policy(path: Path) -> dict[str, Any]:
    if sha256_file(path) != INITIAL_SHA256:
        raise Task142PolicyError("frozen initial-state bytes differ from Task122 identity")
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
    constants = _module_constants(tree)
    ids = _initial_case_id_map(tree)
    functions = _functions(tree)
    if set(functions) != {"test_important_data_directory_exists",
                          "test_important_data_contains_exact_files",
                          "test_file_contents",
                          "test_secure_backups_directory_exists_and_writable"}:
        raise Task142PolicyError("frozen initial-state function inventory changed")
    initial_cases_by_function: dict[str, dict[str, Any]] = {}
    for function, line, method, path_sha in (
        ("test_important_data_directory_exists", 31, "isdir", PATH_SHA256["important_data_dir"]),
        ("test_important_data_contains_exact_files", 44, "listdir", PATH_SHA256["important_data_dir"]),
        ("test_secure_backups_directory_exists_and_writable", 83, "isdir", PATH_SHA256["secure_backups_dir"]),
        ("test_secure_backups_directory_exists_and_writable", 88, "access", PATH_SHA256["secure_backups_dir"]),
    ):
        if function == "test_secure_backups_directory_exists_and_writable" and line == 88:
            node = _call_node(tree, line, function_name=function, final_name="access")
            observed_path = _path_sha(_path_expr(node.args[0], constants) or "")
        else:
            node = _call_node(tree, line, function_name=function, final_name=method)
            site = _site(tree, constants, function=function, line=line, method=method)
            observed_path = site["path_sha256"]
        if observed_path != path_sha:
            raise Task142PolicyError("initial-state directory access differs from the frozen policy")
        case = initial_cases_by_function.setdefault(function, {
            "case_id_sha256": ids[function], "test_function": function,
            "assertion_sites": _assertions(functions[function]), "file_accesses": [],
        })
        case["file_accesses"].append({"line": line, "operation": method,
                                      "path_sha256": path_sha, "function": function,
                                      "call_sha256": _call_sha(node)})
    result_cases = list(initial_cases_by_function.values())
    file_function = functions["test_file_contents"]
    call_helper = _call_node(tree, 64, function_name="test_file_contents", final_name="_is_regular_file")
    open_call = _call_node(tree, 69, function_name="test_file_contents", final_name="open")
    helper = _all_functions(tree)["_is_regular_file"]
    helper_calls = [node for node in ast.walk(helper) if isinstance(node, ast.Call)
                    and node.lineno == 26 and isinstance(node.func, ast.Attribute)
                    and node.func.attr in {"isfile", "stat"}]
    helper_call_hashes = {node.func.attr: _call_sha(node) for node in helper_calls}
    if len(helper_calls) != 2 or _call_sha(call_helper) != "0769d73915986d069821805dd125ef2a30a0effdafa8cdd53bc21057aa7519ca" or _call_sha(open_call) != "a7d97ecc0d61a062cb21fabd0b5d774bdcb0a7f2881091df6a2a559b1511a930":
        raise Task142PolicyError("parameterized input read call sites changed")
    if helper_call_hashes != {
            "isfile": "318427dff3acf20ed763caa54cfb2a69f293edc0a70168ae8e764f1ca8793ab8",
            "stat": "87ce6c3c54ae64d7285eaaf35f8cb22f2b813fa4d0b25dd66fddd5c77d33afc0",
    }:
        raise Task142PolicyError("parameterized input helper access call identities changed")
    for display_id, case_id, file_key in (
        ("test_file_contents[file1.txt-Alpha\\n]", INITIAL_CASES["test_file_contents[file1.txt-Alpha\\n]"], "input_file_1"),
        ("test_file_contents[file2.txt-Beta\\n]", INITIAL_CASES["test_file_contents[file2.txt-Beta\\n]"], "input_file_2"),
    ):
        path_sha = PATH_SHA256[file_key]
        accesses = [
            {"line": 26, "operation": "isfile", "path_sha256": path_sha,
             "function": "_is_regular_file", "call_sha256": "318427dff3acf20ed763caa54cfb2a69f293edc0a70168ae8e764f1ca8793ab8"},
            {"line": 26, "operation": "stat", "path_sha256": path_sha,
             "function": "_is_regular_file", "call_sha256": "87ce6c3c54ae64d7285eaaf35f8cb22f2b813fa4d0b25dd66fddd5c77d33afc0"},
            {"line": 69, "operation": "open", "path_sha256": path_sha,
             "function": "test_file_contents", "call_sha256": _call_sha(open_call)},
        ]
        result_cases.append({"case_id_sha256": case_id,
                             "test_function": f"test_file_contents[{display_id.rsplit('[',1)[-1]}",
                             "assertion_sites": _assertions(file_function), "file_accesses": accesses})
    ordered_cases = sorted(result_cases, key=lambda item: item["case_id_sha256"])
    expected_ids = sorted(INITIAL_CASES.values())
    if [item["case_id_sha256"] for item in ordered_cases] != expected_ids:
        raise Task142PolicyError("expanded pytest initial-state case identities differ")
    return {"sha256": INITIAL_SHA256, "case_id_sha256": expected_ids,
            "case_count": len(ordered_cases), "cases": ordered_cases,
            "required_present_directory_path_sha256": sorted([
                PATH_SHA256["important_data_dir"], PATH_SHA256["secure_backups_dir"]]),
            "required_present_file_path_sha256": sorted([
                PATH_SHA256["input_file_1"], PATH_SHA256["input_file_2"], PATH_SHA256["backup_log"]]),
            "required_empty_file_path_sha256": [PATH_SHA256["backup_log"]],
            "expected_absent_output_path_sha256": [PATH_SHA256["archive"]],
            "input_content_sha256": {
                PATH_SHA256["input_file_1"]: _sha_text("Alpha\n"),
                PATH_SHA256["input_file_2"]: _sha_text("Beta\n"),
            },
            "input_content_size_bytes": {
                PATH_SHA256["input_file_1"]: len("Alpha\n".encode("utf-8")),
                PATH_SHA256["input_file_2"]: len("Beta\n".encode("utf-8")),
            },
            "policy_directory_path_sha256": PATH_SHA256["secure_backups_dir"],
            "policy_directory_valid_states": ["PRESENT_WITHOUT_REFERENCE_ARTIFACTS"]}


def _audit_reference(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {"sha256": REFERENCE_SHA256,
                "status": "HOST_PREVALIDATED_READ_ONLY_MOUNT_REQUIRED_FOR_EXECUTION",
                "created_file_path_sha256": [PATH_SHA256["archive"]],
                "modified_file_path_sha256": [PATH_SHA256["backup_log"]],
                "created_directory_path_sha256": [],
                "printf_format_sha256": REFERENCE_PRINTF_FORMAT_SHA256,
                "scope_contract": "exact frozen source SHA; tar archive, chmod archive, append backup log; date/stat substitutions are read-only"}
    if sha256_file(path) != REFERENCE_SHA256:
        raise Task142PolicyError("frozen Reference bytes differ from Task122 identity")
    lines = path.read_text(encoding="utf-8").splitlines()
    if len(lines) != 5 or lines[:3] != ["#!/bin/bash", "set -e", "cd /home/user"]:
        raise Task142PolicyError("Reference wrapper structure differs from the reviewed shell contract")
    try:
        tokens = shlex.split(lines[4], posix=True)
    except ValueError as exc:
        raise Task142PolicyError("Reference command line cannot be tokenized") from exc
    if len(tokens) != 17 or tokens[0:2] != ["tar", "-czf"] or tokens[3:6] != ["-C", "/home/user/important_data", "."]:
        raise Task142PolicyError("Reference command sequence is outside the reviewed static grammar")
    archive, archive_2, archive_stat, log_path = tokens[2], tokens[9], tokens[14].removeprefix("$(stat -c%s ").removesuffix(")"), tokens[16]
    format_sha256 = sha256_bytes(tokens[12].encode("utf-8"))
    archive_name = posixpath.basename(archive)
    if (tokens[6:9] != ["&&", "chmod", "600"] or tokens[10:12] != ["&&", "printf"]
            or format_sha256 != REFERENCE_PRINTF_FORMAT_SHA256
            or tokens[12].count("%s") != 2 or not tokens[12].endswith("\\n")
            or archive_name not in tokens[12]
            or tokens[13] != "$(date '+%F %T')" or tokens[15] != ">>"
            or archive != archive_2 or archive != archive_stat
            or _path_sha(archive) != PATH_SHA256["archive"]
            or _path_sha(log_path) != PATH_SHA256["backup_log"]):
        raise Task142PolicyError("Reference writes or command substitutions differ from the frozen contract")
    return {"sha256": REFERENCE_SHA256, "status": "STATIC_SCOPE_VERIFIED",
            "created_file_path_sha256": [PATH_SHA256["archive"]],
            "modified_file_path_sha256": [PATH_SHA256["backup_log"]],
            "created_directory_path_sha256": [],
            "printf_format_sha256": format_sha256,
            "commands": ["tar-create-archive", "chmod-archive-0600", "append-backup-log"],
            "read_only_substitutions": ["date", "stat-archive-size"],
            "unknown_command_count": 0}


def build_policy(*, source_root: Path, task122_manifest_sha256: str,
                 source_tree_sha256: str) -> tuple[dict[str, Any], dict[str, Any]]:
    if (source_tree_sha256 != SOURCE_TREE_SHA256 or not SHA256_RE.fullmatch(task122_manifest_sha256)
            or not source_root.is_dir()):
        raise Task142PolicyError("Task122 source identity or manifest identity is invalid")
    verifier_path = source_root / "tests/test_final_state.py"
    initial_path = source_root / "environment/test_initial_state.py"
    reference_path = source_root / "solution/solve.sh"
    dockerfile_path = source_root / "environment/Dockerfile"
    verifier = _verifier_policy(verifier_path)
    initial = _initial_policy(initial_path)
    reference = _audit_reference(reference_path)
    if sha256_file(dockerfile_path) != DOCKERFILE_SHA256:
        raise Task142PolicyError("frozen Dockerfile bytes differ from Task122 identity")
    docker_text = dockerfile_path.read_text(encoding="utf-8")
    if ("FROM ubuntu:22.04" not in docker_text
            or "touch /home/user/secure_backups/backup.log" not in docker_text
            or "chmod 666 /home/user/secure_backups/backup.log" not in docker_text):
        raise Task142PolicyError("Dockerfile does not establish the reviewed input/log initial state")
    policy = {
        "schema": SCHEMA,
        "task": {"task_id": TASK_ID, "ordered_index": INDEX,
                 "original_role": "PRIMARY", "source_tree_sha256": source_tree_sha256,
                 "task122_manifest_sha256": task122_manifest_sha256},
        "verifier": verifier,
        "initial_state": initial,
        "reference": reference,
        "runtime_semantics": {
            "pristine": "three exact task-output failures; archive missing at tar.open is the sole FileNotFoundError allowance; precreated empty log fails only its bound non-empty assertion; all other cases pass",
            "reference": "all three frozen Verifier cases pass with no skips/errors",
            "unlisted_exceptions": "INVALID",
            "reset": "normalized task-home snapshot must match the verified Pristine snapshot",
        },
    }
    evidence = {
        "schema": EVIDENCE_SCHEMA,
        "coverage_status": "STATIC_COVERAGE_COMPLETE",
        "source_tree_sha256": source_tree_sha256,
        "task122_manifest_sha256": task122_manifest_sha256,
        "verifier_sha256": VERIFIER_SHA256,
        "initial_state_sha256": INITIAL_SHA256,
        "reference_sha256": REFERENCE_SHA256,
        "dockerfile_sha256": DOCKERFILE_SHA256,
        "verifier_case_count": verifier["case_count"],
        "initial_state_case_count": initial["case_count"],
        "verifier_case_id_sha256": verifier["case_id_sha256"],
        "initial_state_case_id_sha256": initial["case_id_sha256"],
        "verifier_access_site_count": sum(len(case["file_accesses"]) for case in verifier["cases"]),
        "initial_state_access_site_count": sum(len(case["file_accesses"]) for case in initial["cases"]),
        "unresolved_verifier_access_count": 0,
        "unresolved_initial_state_access_count": 0,
        "unresolved_reference_operation_count": 0 if reference["status"] == "STATIC_SCOPE_VERIFIED" else None,
        "path_hash_inventory": dict(sorted(PATH_SHA256.items())),
        "reference_scope_status": reference["status"],
        "reference_created_file_path_sha256": reference["created_file_path_sha256"],
        "reference_modified_file_path_sha256": reference["modified_file_path_sha256"],
    }
    evidence["policy_sha256"] = sha256_bytes(canonical(policy))
    policy["evidence_sha256"] = sha256_bytes(canonical(evidence))
    return policy, evidence


def validate_policy_structure(policy: Mapping[str, Any], evidence: Mapping[str, Any],
                              config: Mapping[str, Any]) -> None:
    if policy.get("schema") != SCHEMA or evidence.get("schema") != EVIDENCE_SCHEMA:
        raise Task142PolicyError("Task142 semantic policy schema mismatch")
    task = policy.get("task")
    if (not isinstance(task, Mapping) or task.get("task_id") != TASK_ID
            or task.get("ordered_index") != INDEX or task.get("original_role") != "PRIMARY"
            or task.get("source_tree_sha256") != config.get("source", {}).get("tree_sha256")
            or task.get("task122_manifest_sha256") != config.get("source", {}).get("task122_manifest_sha256")):
        raise Task142PolicyError("Task142 policy identity differs from its frozen config")
    verifier, initial, reference = (policy.get("verifier"), policy.get("initial_state"), policy.get("reference"))
    if not all(isinstance(item, Mapping) for item in (verifier, initial, reference)):
        raise Task142PolicyError("Task142 policy sections are incomplete")
    if (verifier.get("sha256") != VERIFIER_SHA256 or verifier.get("case_count") != 3
            or initial.get("sha256") != INITIAL_SHA256 or initial.get("case_count") != 5
            or reference.get("sha256") != REFERENCE_SHA256
            or reference.get("created_file_path_sha256") != [PATH_SHA256["archive"]]
            or reference.get("modified_file_path_sha256") != [PATH_SHA256["backup_log"]]
            or reference.get("created_directory_path_sha256") != []):
        raise Task142PolicyError("Task142 source inventories differ from frozen task contract")
    verifier_cases = verifier.get("cases")
    if (not isinstance(verifier_cases, list) or len(verifier_cases) != 3
            or {item.get("case_id_sha256") for item in verifier_cases} !=
            {item["case_id_sha256"] for item in VERIFIER_CASES.values()}):
        raise Task142PolicyError("Task142 Verifier testcase set is incomplete")
    for case in verifier_cases:
        function = case.get("test_function")
        spec = VERIFIER_CASES.get(function)
        if (spec is None or case.get("case_id_sha256") != spec["case_id_sha256"]
                or case.get("pristine_expectation") != spec["pristine_expectation"]
                or case.get("allowed_failure_modes") != [spec["allowed_failure"]]
                or case.get("task_output_path_sha256") != spec["task_outputs"]
                or not isinstance(case.get("assertion_sites"), list)
                or not isinstance(case.get("file_accesses"), list)):
            raise Task142PolicyError("Task142 testcase failure contract is not exact-source bound")
        expected_accesses = [
            {"line": line, "operation": op, "path_sha256": path_sha,
             "function": owner, "call_sha256": call_sha}
            for line, op, path_sha, owner, call_sha in spec["accesses"]
        ]
        if case.get("file_accesses") != expected_accesses:
            raise Task142PolicyError("Task142 testcase access inventory differs from reviewed source")
    initial_ids = initial.get("case_id_sha256")
    if (not isinstance(initial.get("cases"), list) or len(initial["cases"]) != 5
            or sorted(initial_ids or []) != sorted(INITIAL_CASES.values())
            or initial.get("required_present_directory_path_sha256") != sorted([
                PATH_SHA256["important_data_dir"], PATH_SHA256["secure_backups_dir"]])
            or initial.get("required_present_file_path_sha256") != sorted([
                PATH_SHA256["input_file_1"], PATH_SHA256["input_file_2"], PATH_SHA256["backup_log"]])
            or initial.get("required_empty_file_path_sha256") != [PATH_SHA256["backup_log"]]
            or initial.get("expected_absent_output_path_sha256") != [PATH_SHA256["archive"]]
            or initial.get("input_content_size_bytes") != {
                PATH_SHA256["input_file_1"]: len("Alpha\n".encode("utf-8")),
                PATH_SHA256["input_file_2"]: len("Beta\n".encode("utf-8")),
            }):
        raise Task142PolicyError("Task142 initial-state path contract is incomplete")
    if (evidence.get("coverage_status") != "STATIC_COVERAGE_COMPLETE"
            or evidence.get("source_tree_sha256") != task.get("source_tree_sha256")
            or evidence.get("verifier_sha256") != VERIFIER_SHA256
            or evidence.get("initial_state_sha256") != INITIAL_SHA256
            or evidence.get("reference_sha256") != REFERENCE_SHA256
            or evidence.get("unresolved_verifier_access_count") != 0
            or evidence.get("unresolved_initial_state_access_count") != 0
            or evidence.get("policy_sha256") != sha256_bytes(canonical({k: v for k, v in policy.items() if k != "evidence_sha256"}))
            or policy.get("evidence_sha256") != sha256_bytes(canonical(evidence))):
        raise Task142PolicyError("Task142 evidence lineage or static coverage is invalid")


def runtime_path_bindings(verifier_path: Path, initial_path: Path,
                          policy: Mapping[str, Any]) -> dict[str, str]:
    """Resolve only source-bound path hashes; return paths only to the private runtime config."""
    roots: dict[str, str] = {}
    verifier_tree = ast.parse(verifier_path.read_text(encoding="utf-8"))
    verifier_constants = _module_constants(verifier_tree)
    initial_tree = ast.parse(initial_path.read_text(encoding="utf-8"))
    initial_constants = _module_constants(initial_tree)
    for key in ("IMPORTANT_DIR", "SECURE_BACKUPS_DIR", "ARCHIVE_PATH", "LOG_PATH"):
        path = verifier_constants.get(key)
        if isinstance(path, str):
            roots[_path_sha(path)] = path
    initial_functions = _functions(initial_tree)
    content_function = initial_functions["test_file_contents"]
    decorator = next(item for item in content_function.decorator_list
                     if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute)
                     and item.func.attr == "parametrize")
    rows = decorator.args[1]
    for row in rows.elts:
        values = [_constant(item, initial_constants) for item in row.elts]
        path = posixpath.join(initial_constants["IMPORTANT_DIR"], values[0])
        roots[_path_sha(path)] = path
    allowed = set(policy["reference"]["created_file_path_sha256"]
                  + policy["reference"]["modified_file_path_sha256"]
                  + policy["initial_state"]["required_present_directory_path_sha256"]
                  + policy["initial_state"]["required_present_file_path_sha256"])
    if set(roots) != allowed or any(not path.startswith("/home/user/") for path in roots.values()):
        raise Task142PolicyError("runtime path binding inventory differs from the frozen policy")
    return dict(sorted(roots.items()))


def validate_runtime_sources(policy: Mapping[str, Any], evidence: Mapping[str, Any],
                             config: Mapping[str, Any], verifier_path: Path,
                             initial_path: Path, reference_path: Path | None,
                             phase: str) -> dict[str, Any]:
    if phase not in {"pristine", "reference"}:
        raise Task142PolicyError("unsupported Task142 runtime source-validation phase")
    if (phase == "pristine" and reference_path is not None) or (phase == "reference" and reference_path is None):
        raise Task142PolicyError("Task142 Reference visibility violates phase contract")
    if (sha256_file(verifier_path) != VERIFIER_SHA256
            or sha256_file(initial_path) != INITIAL_SHA256
            or sha256_file(verifier_path) != config.get("verifier", {}).get("sha256")
            or sha256_file(initial_path) != config.get("initial_state", {}).get("sha256")):
        raise Task142PolicyError("Task142 mounted frozen source identity mismatch")
    validate_policy_structure(policy, evidence, config)
    verifier = _verifier_policy(verifier_path)
    initial = _initial_policy(initial_path)
    if (verifier != {key: policy["verifier"][key] for key in verifier}
            or initial != {key: policy["initial_state"][key] for key in initial}):
        raise Task142PolicyError("mounted Task142 verifier/initial source differs from policy inventory")
    if reference_path is not None:
        observed = _audit_reference(reference_path)
        if observed["status"] != "STATIC_SCOPE_VERIFIED" or observed != policy["reference"]:
            raise Task142PolicyError("mounted Task142 Reference differs from its frozen static scope")
    bindings = runtime_path_bindings(verifier_path, initial_path, policy)
    if bindings != dict(config.get("runtime_path_bindings", {})):
        raise Task142PolicyError("Task142 runtime path bindings differ from frozen source")
    return {"status": "PASS", "phase": phase, "verifier_sha256": VERIFIER_SHA256,
            "initial_state_sha256": INITIAL_SHA256,
            "reference_source_read": reference_path is not None,
            "verifier_case_count": 3, "initial_state_case_count": 5,
            "runtime_path_binding_count": len(bindings)}


def observe_pristine_path_state(config: Mapping[str, Any]) -> dict[str, Any]:
    policy = config["semantic_audit"]["policy"]
    bindings = config["runtime_path_bindings"]
    initial = policy["initial_state"]
    expected_outputs = set(initial["expected_absent_output_path_sha256"])
    output_states: dict[str, str] = {}
    for digest in expected_outputs:
        path = Path(bindings[digest])
        output_states[digest] = "PRESENT" if path.exists() else "ABSENT"
    required_dirs = {}
    for digest in initial["required_present_directory_path_sha256"]:
        path = Path(bindings[digest])
        required_dirs[digest] = "PRESENT" if path.is_dir() and not path.is_symlink() else "INVALID"
    files = {}
    for digest in initial["required_present_file_path_sha256"]:
        path = Path(bindings[digest])
        if not path.is_file() or path.is_symlink():
            files[digest] = {"status": "MISSING_OR_INVALID"}
        else:
            raw = path.read_bytes()
            files[digest] = {"status": "PRESENT", "size_bytes": len(raw),
                             "sha256": sha256_bytes(raw),
                             "empty": len(raw) == 0}
    expected_contents = initial["input_content_sha256"]
    input_contents_valid = all(files.get(digest, {}).get("sha256") == expected
                               for digest, expected in expected_contents.items())
    empty_files_valid = all(files.get(digest, {}).get("empty") is True
                            for digest in initial["required_empty_file_path_sha256"])
    valid = (all(value == "ABSENT" for value in output_states.values())
             and all(value == "PRESENT" for value in required_dirs.values())
             and all(item.get("status") == "PRESENT" for item in files.values())
             and input_contents_valid and empty_files_valid)
    return {"status": "PASS" if valid else "INVALID",
            "directory_state": "PRESENT_WITHOUT_REFERENCE_ARTIFACTS" if valid else "INVALID",
            "output_states": output_states,
            "required_directory_states": required_dirs,
            "required_file_states": files,
            "input_contents_match": input_contents_valid,
            "required_empty_files_valid": empty_files_valid}


def validate_path_state(path_state: Mapping[str, Any], policy: Mapping[str, Any]) -> bool:
    """Validate a persisted Task142 path-state receipt without trusting labels."""
    initial = policy.get("initial_state", {})
    expected_outputs = set(initial.get("expected_absent_output_path_sha256", []))
    expected_dirs = set(initial.get("required_present_directory_path_sha256", []))
    expected_files = set(initial.get("required_present_file_path_sha256", []))
    output_states = path_state.get("output_states")
    dirs = path_state.get("required_directory_states")
    files = path_state.get("required_file_states")
    if (path_state.get("status") != "PASS"
            or path_state.get("directory_state") != "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"
            or not isinstance(output_states, Mapping) or set(output_states) != expected_outputs
            or any(value != "ABSENT" for value in output_states.values())
            or not isinstance(dirs, Mapping) or set(dirs) != expected_dirs
            or any(value != "PRESENT" for value in dirs.values())
            or not isinstance(files, Mapping) or set(files) != expected_files
            or path_state.get("input_contents_match") is not True
            or path_state.get("required_empty_files_valid") is not True):
        return False
    for file_hash, state in files.items():
        if not isinstance(state, Mapping) or state.get("status") != "PRESENT":
            return False
        if file_hash == PATH_SHA256["backup_log"]:
            if state.get("size_bytes") != 0 or state.get("empty") is not True:
                return False
        elif (state.get("sha256") != initial.get("input_content_sha256", {}).get(file_hash)
              or type(state.get("size_bytes")) is not int
              or state.get("size_bytes") != initial.get("input_content_size_bytes", {}).get(file_hash)
              or state.get("empty") is not False):
            return False
    return True
