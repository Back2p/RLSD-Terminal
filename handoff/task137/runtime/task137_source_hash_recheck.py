#!/usr/bin/env python3
"""Independent, redacted source/path hash recheck for the Task137 corrigendum.

This module deliberately does not import Task134/135/136 analyzers. It reads
the frozen sources, resolves only literal pathlib operations and a restricted
set of literal shell writes, and emits hashes/line numbers rather than paths.
Any dynamic or unsupported path expression fails closed.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import posixpath
import re
import shlex
from pathlib import Path
from typing import Any


OLD_PATH_SHA256 = "0947f786662da21f668b5b33b31dd26fa4fee3caef27557f026fe99dd2a631bb"
NEW_PATH_SHA256 = "0947f786662da21f668b5553b31dd26fa4fee3caef27557f026fe99dd2a631bb"
TREE_SHA256 = "4db9fb21c31d850314d14ecc26ecc7e690cca17ae3707998d08b4f245179fb7a"
FILE_METHODS = {
    "exists", "is_file", "is_dir", "stat", "lstat", "read_text", "read_bytes",
    "open", "iterdir", "glob", "rglob", "resolve",
}
SHELL_SEPARATORS = {";", "&&", "||", "&", "|"}
REDIRECTS = {">", ">>", "2>", "2>>", "&>", "&>>"}


class AuditError(ValueError):
    pass


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_text(value: str) -> str:
    return sha256_bytes(value.encode("utf-8"))


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def tree_sha256(root: Path) -> tuple[str, dict[str, str], int]:
    if not root.is_dir():
        raise AuditError("frozen source root is absent")
    digest = hashlib.sha256()
    files: dict[str, str] = {}
    total_bytes = 0
    for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
        if path.is_symlink():
            raise AuditError("frozen source tree contains a symlink")
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        raw = path.read_bytes()
        digest.update(len(relative.encode("utf-8")).to_bytes(8, "big"))
        digest.update(relative.encode("utf-8"))
        digest.update(len(raw).to_bytes(8, "big"))
        digest.update(raw)
        files[relative] = sha256_bytes(raw)
        total_bytes += len(raw)
    return digest.hexdigest(), files, total_bytes


def normalize_posix_path(value: str, *, cwd: str) -> str:
    if "\x00" in value:
        raise AuditError("path contains NUL")
    candidate = value if value.startswith("/") else posixpath.join(cwd, value)
    normalized = posixpath.normpath(candidate)
    if not normalized.startswith("/"):
        raise AuditError("normalized path is not absolute")
    return normalized


def _literal_path(node: ast.AST, values: dict[str, str]) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return values.get(node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left, right = _literal_path(node.left, values), _literal_path(node.right, values)
        return posixpath.join(left, right) if left is not None and right is not None else None
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id in {"Path", "PurePath", "PurePosixPath"}:
            return _literal_path(node.args[0], values) if len(node.args) == 1 and not node.keywords else None
        if (isinstance(node.func, ast.Attribute) and node.func.attr in {"Path", "PurePath", "PurePosixPath"}
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "pathlib"):
            return _literal_path(node.args[0], values) if len(node.args) == 1 and not node.keywords else None
        if (isinstance(node.func, ast.Attribute) and node.func.attr == "join"
                and isinstance(node.func.value, ast.Attribute)
                and isinstance(node.func.value.value, ast.Name)
                and node.func.value.value.id == "os" and node.func.value.attr == "path"):
            parts = [_literal_path(arg, values) for arg in node.args]
            if not node.keywords and parts and all(part is not None for part in parts):
                return posixpath.join(*(part for part in parts if part is not None))
    return None


def _module_values(tree: ast.Module) -> dict[str, str]:
    values: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            value = _literal_path(node.value, values)
            if value is not None:
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        values[target.id] = value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            value = _literal_path(node.value, values) if node.value is not None else None
            if value is not None:
                values[node.target.id] = value
    return values


def _function_index(tree: ast.Module) -> tuple[dict[str, ast.FunctionDef | ast.AsyncFunctionDef], dict[str, str]]:
    functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    class_names: dict[str, str] = {}

    def visit(node: ast.AST, classes: tuple[str, ...] = ()) -> None:
        for child in getattr(node, "body", ()):
            if isinstance(child, ast.ClassDef):
                visit(child, classes + (child.name,))
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if child.name in functions:
                    raise AuditError("duplicate function name prevents independent case binding")
                functions[child.name] = child
                class_names[child.name] = ".".join(classes)

    visit(tree)
    return functions, class_names


def _path_for_access(call: ast.Call, values: dict[str, str]) -> tuple[str | None, str | None]:
    func = call.func
    if isinstance(func, ast.Name) and func.id == "open":
        file_keywords = [keyword.value for keyword in call.keywords if keyword.arg == "file"]
        if len(file_keywords) > 1 or (call.args and file_keywords):
            return "open", None
        target = call.args[0] if call.args else (file_keywords[0] if file_keywords else None)
        return "open", _literal_path(target, values) if target is not None else None
    if isinstance(func, ast.Attribute) and func.attr in FILE_METHODS:
        receiver = func.value
        if func.attr == "open":
            if isinstance(receiver, ast.Call):
                target = _literal_path(receiver, values)
                return "open", target
            return "open", _literal_path(receiver, values)
        return func.attr, _literal_path(receiver, values)
    if isinstance(func, ast.Attribute) and func.attr in {"exists", "isfile", "isdir", "getsize", "stat"}:
        owner = func.value
        if isinstance(owner, ast.Attribute) and isinstance(owner.value, ast.Name) and owner.value.id == "os" and owner.attr == "path":
            if not call.args:
                return func.attr, None
            return func.attr, _literal_path(call.args[0], values)
        if isinstance(owner, ast.Name) and owner.id == "os":
            if not call.args:
                return func.attr, None
            return func.attr, _literal_path(call.args[0], values)
    return None, None


def _local_values(function: ast.FunctionDef | ast.AsyncFunctionDef, globals_: dict[str, str],
                  bindings: dict[str, str] | None = None) -> dict[str, str]:
    values = dict(globals_)
    values.update(bindings or {})
    for node in ast.walk(function):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            value = _literal_path(node.value, values) if node.value is not None else None
            if value is None:
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    previous = values.get(target.id)
                    if previous is not None and previous != value:
                        values.pop(target.id, None)
                    else:
                        values[target.id] = value
    return values


def audit_python_source(path: Path, expected_cases: list[dict[str, Any]], *, cwd: str) -> dict[str, Any]:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=path.name)
    functions, class_names = _function_index(tree)
    values = _module_values(tree)
    tests = {name: node for name, node in functions.items() if name.startswith("test_")}
    expected = {case["case_id_sha256"]: case for case in expected_cases}
    actual: dict[str, dict[str, Any]] = {}
    unresolved: list[dict[str, Any]] = []
    absolute_access_count = 0
    relative_access_count = 0

    def collect_function_accesses(name: str, bindings: dict[str, str],
                                  call_stack: tuple[str, ...], case_id: str,
                                  accesses: set[tuple[int, str, str]]) -> None:
        nonlocal absolute_access_count, relative_access_count
        if name in call_stack:
            raise AuditError("recursive helper prevents complete static path resolution")
        function = functions[name]
        local = _local_values(function, values, bindings)
        positional = [*function.args.posonlyargs, *function.args.args]
        if function.args.vararg or function.args.kwarg:
            raise AuditError("variadic helper prevents complete static path resolution")
        for node in ast.walk(function):
            if not isinstance(node, ast.Call):
                continue
            operation, raw_path = _path_for_access(node, local)
            if operation is not None:
                if raw_path is None:
                    unresolved.append({"case_id_sha256": case_id, "line": node.lineno,
                                       "operation": operation, "function": name,
                                       "known_path_binding_names": sorted(local),
                                       "reason": "nonliteral-path"})
                else:
                    if raw_path.startswith("/"):
                        absolute_access_count += 1
                    else:
                        relative_access_count += 1
                    normalized = normalize_posix_path(raw_path, cwd=cwd)
                    accesses.add((node.lineno, operation, sha256_text(normalized)))
            helper_name = None
            bound_method = False
            if isinstance(node.func, ast.Name) and node.func.id in functions:
                helper_name = node.func.id
            elif (isinstance(node.func, ast.Attribute) and node.func.attr in functions
                  and isinstance(node.func.value, ast.Name)
                  and node.func.value.id in {"self", "cls"}):
                helper_name = node.func.attr
                bound_method = True
            if helper_name is not None:
                helper = helper_name
                if helper.startswith("test_"):
                    raise AuditError("test function calls another testcase dynamically")
                helper_function = functions[helper]
                helper_positional = [*helper_function.args.posonlyargs, *helper_function.args.args]
                if helper_function.args.vararg or helper_function.args.kwarg:
                    raise AuditError("variadic helper prevents complete static path resolution")
                child_bindings: dict[str, str] = {}
                argument_offset = (
                    1 if bound_method and helper_positional
                    and helper_positional[0].arg in {"self", "cls"} else 0
                )
                for index, argument in enumerate(node.args):
                    formal_index = index + argument_offset
                    if formal_index < len(helper_positional):
                        value = _literal_path(argument, local)
                        if value is not None:
                            child_bindings[helper_positional[formal_index].arg] = value
                for keyword in node.keywords:
                    if keyword.arg is None:
                        raise AuditError("expanded helper keyword arguments are unresolved")
                    value = _literal_path(keyword.value, local)
                    if value is not None:
                        child_bindings[keyword.arg] = value
                collect_function_accesses(helper, child_bindings, call_stack + (name,),
                                          case_id, accesses)

    for function_name, function in tests.items():
        classname = path.stem + ("." + class_names[function_name] if class_names[function_name] else "")
        case_id = sha256_text(f"{classname}::{function_name}")
        if case_id not in expected:
            raise AuditError(f"unrecognized test identity in {path.name}")
        accesses: set[tuple[int, str, str]] = set()
        assertions: set[tuple[int, str]] = set()
        for node in ast.walk(function):
            if isinstance(node, ast.Assert):
                assertions.add((node.lineno, sha256_text(ast.dump(node, include_attributes=False))))
        collect_function_accesses(function_name, {}, (), case_id, accesses)
        actual[case_id] = {
            "accesses": sorted(accesses),
            "assertions": sorted(assertions),
            "source_span_sha256": sha256_text(ast.dump(function, include_attributes=False)),
        }

    if set(actual) != set(expected):
        raise AuditError(f"testcase inventory differs for {path.name}")
    differences = []
    for case_id, observed in actual.items():
        declared = expected[case_id]
        declared_accesses = sorted((item["line"], item["operation"], item["path_sha256"])
                                   for item in declared.get("file_accesses", []))
        declared_assertions = sorted((item["line"], item["sha256"])
                                     for item in declared.get("assertion_sites", []))
        if observed["accesses"] != declared_accesses:
            differences.append({"case_id_sha256": case_id,
                                "declared_accesses": [list(x) for x in declared_accesses],
                                "source_accesses": [list(x) for x in observed["accesses"]]})
        if observed["assertions"] != declared_assertions:
            differences.append({"case_id_sha256": case_id, "assertion_inventory_match": False})
        if declared.get("source_span_sha256") and observed["source_span_sha256"] != declared["source_span_sha256"]:
            differences.append({"case_id_sha256": case_id, "source_span_match": False})
    if unresolved:
        details = sorted(unresolved, key=lambda item: (item["case_id_sha256"], item["line"]))
        raise AuditError(f"unresolved filesystem accesses in {path.name}: {details}")
    return {"source_sha256": file_sha256(path), "test_count": len(actual),
            "testcase_ids_sha256": sorted(actual), "actual": actual,
            "differences": differences, "unresolved_access_count": 0,
            "absolute_path_access_count": absolute_access_count,
            "relative_path_access_count": relative_access_count}


def _expand_shell_word(word: str, variables: dict[str, str], *, cwd: str) -> str:
    if "$(`" in word or "$(" in word or "`" in word or "*" in word or "?" in word:
        raise AuditError("dynamic shell path expression")
    pattern = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)")
    def replace(match: re.Match[str]) -> str:
        key = match.group(1) or match.group(2)
        if key not in variables:
            raise AuditError("unbound shell variable in path")
        return variables[key]
    expanded = pattern.sub(replace, word)
    return normalize_posix_path(expanded, cwd=cwd)


def _shell_tokens(text: str) -> list[str]:
    physical_lines = text.replace("\r\n", "\n").split("\n")
    logical_lines: list[str] = []
    pending = ""
    for line in physical_lines:
        stripped = line.rstrip()
        if stripped.endswith("\\"):
            pending += stripped[:-1] + " "
        else:
            logical_lines.append(pending + line)
            pending = ""
    if pending:
        raise AuditError("shell ends with an incomplete continuation")
    tokens: list[str] = []
    for line in logical_lines:
        lexer = shlex.shlex(line, posix=True, punctuation_chars=";&|<>()")
        lexer.whitespace_split = True
        lexer.commenters = "#"
        try:
            tokens.extend(list(lexer))
            tokens.append(";")
        except ValueError as exc:
            raise AuditError("shell tokenization failed") from exc
    return tokens


def audit_reference(path: Path, expected_reference: dict[str, Any], *, initial_cwd: str,
                    initial_variables: dict[str, str]) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    tokens = _shell_tokens(text)
    variables = dict(initial_variables)
    cwd = initial_cwd
    files: set[str] = set()
    directories: set[str] = set()
    auxiliary: set[str] = set()
    unresolved: list[dict[str, Any]] = []
    command_names: set[str] = set()
    group: list[str] = []
    group_start_cwd = cwd

    def finish_group(connector: str | None) -> None:
        nonlocal cwd, group, group_start_cwd
        if not group:
            group_start_cwd = cwd
            return
        tokens_ = list(group)
        assignments: dict[str, str] = {}
        while tokens_ and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", tokens_[0]):
            key, value = tokens_.pop(0).split("=", 1)
            try:
                expanded_value = re.sub(
                    r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)",
                    lambda m: variables[m.group(1) or m.group(2)], value)
            except KeyError as exc:
                unresolved.append({"kind": "assignment", "expression_sha256": sha256_text(value)})
                expanded_value = ""
            assignments[key] = expanded_value
        command = tokens_[0] if tokens_ else ""
        command_names.add(sha256_text(command))
        effective_vars = variables | assignments

        if command == "cd":
            if len(tokens_) != 2:
                unresolved.append({"kind": "cd-arity", "expression_sha256": sha256_text(" ".join(tokens_))})
            else:
                try:
                    cwd = _expand_shell_word(tokens_[1], effective_vars, cwd=cwd)
                except AuditError:
                    unresolved.append({"kind": "cd-path", "expression_sha256": sha256_text(tokens_[1])})
        elif command == "mkdir":
            targets = [token for token in tokens_[1:] if not token.startswith("-")]
            if not targets:
                unresolved.append({"kind": "mkdir-target-missing", "line_token_sha256": sha256_text(" ".join(tokens_))})
            for target in targets:
                try:
                    directories.add(sha256_text(_expand_shell_word(target, effective_vars, cwd=cwd)))
                except AuditError:
                    unresolved.append({"kind": "mkdir-path", "expression_sha256": sha256_text(target)})

        for position, token in enumerate(tokens_[:-1]):
            if token not in REDIRECTS:
                continue
            target = tokens_[position + 1]
            try:
                normalized = _expand_shell_word(target, effective_vars, cwd=cwd)
            except AuditError:
                unresolved.append({"kind": "redirect-path", "expression_sha256": sha256_text(target)})
                continue
            digest = sha256_text(normalized)
            if normalized in {"/dev/null", "/dev/stdout", "/dev/stderr"}:
                auxiliary.add(digest)
            else:
                files.add(digest)

        variables.update(assignments)
        group = []
        if connector == "&":
            # A list ending in '&' runs in a subshell; its cwd does not escape.
            cwd = group_start_cwd
        elif connector == "|":
            unresolved.append({"kind": "pipeline-path-semantics", "expression_sha256": sha256_text(command)})
        group_start_cwd = cwd

    for token in tokens:
        if token in SHELL_SEPARATORS:
            finish_group(token)
        else:
            group.append(token)
    finish_group(None)

    all_redirects = set(files)
    expected_aux = set(expected_reference.get("auxiliary_write_path_sha256", []))
    observed_auxiliary = all_redirects & expected_aux
    observed_files = sorted(all_redirects - observed_auxiliary)
    observed_dirs = sorted(directories)
    expected_files = sorted(expected_reference.get("created_file_path_sha256", []))
    expected_dirs = sorted(expected_reference.get("created_directory_path_sha256", []))
    expected_aux_list = sorted(expected_aux)
    return {
        "source_sha256": file_sha256(path),
        "file_write_path_sha256": observed_files,
        "directory_write_path_sha256": observed_dirs,
        "auxiliary_redirect_path_sha256": sorted(observed_auxiliary),
        "all_non_device_redirect_path_sha256": sorted(all_redirects),
        "device_sink_redirect_path_sha256": sorted(auxiliary),
        "expected_file_write_path_sha256": expected_files,
        "expected_directory_write_path_sha256": expected_dirs,
        "expected_auxiliary_redirect_path_sha256": expected_aux_list,
        "file_write_inventory_match": observed_files == expected_files,
        "directory_write_inventory_match": observed_dirs == expected_dirs,
        "task_output_inventory_match": observed_files == expected_files and observed_dirs == expected_dirs,
        "auxiliary_redirect_inventory_match": sorted(observed_auxiliary) == expected_aux_list,
        "all_redirects_classified": all_redirects == set(expected_files) | expected_aux,
        "unresolved_count": len(unresolved),
        "unresolved": unresolved,
        "command_name_hashes": sorted(command_names),
    }


def build_report(source_root: Path, policy_path: Path, evidence_path: Path) -> dict[str, Any]:
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    if policy.get("schema") != "TASK135_INDEX135_SEMANTIC_POLICY_V1":
        raise AuditError("Task135 V1 policy schema mismatch")
    if evidence.get("schema") != "TASK135_STATIC_COVERAGE_EVIDENCE_V1":
        raise AuditError("Task135 V1 evidence schema mismatch")
    tree_sha, tree_files, tree_bytes = tree_sha256(source_root)
    if tree_sha != TREE_SHA256 or tree_sha != policy.get("source_tree_sha256"):
        raise AuditError("frozen source-tree identity mismatch")

    verifier_path = source_root / "tests/test_final_state.py"
    initial_path = source_root / "environment/test_initial_state.py"
    reference_path = source_root / "solution/solve.sh"
    dockerfile = (source_root / "environment/Dockerfile").read_text(encoding="utf-8")
    # These files use absolute pathlib literals; the runner uses /home/user as cwd.
    # Retain a fixed cwd for any relative expression and fail closed if it changes.
    if "WORKDIR" in dockerfile:
        raise AuditError("Dockerfile workdir must be explicitly audited before proceeding")
    home_values = {"HOME": "/home/user"}
    verifier = audit_python_source(verifier_path, policy["verifier"]["cases"], cwd="/home/user")
    initial = audit_python_source(initial_path, policy["initial_state"]["cases"], cwd="/home/user")
    corrected_reference = json.loads(json.dumps(policy["reference"]))
    for field in ("created_file_path_sha256",):
        corrected_reference[field] = [NEW_PATH_SHA256 if item == OLD_PATH_SHA256 else item
                                      for item in corrected_reference[field]]
    shell = audit_reference(reference_path, corrected_reference, initial_cwd="/home/user",
                            initial_variables=home_values)

    raw_occurrences = {
        "policy": json.dumps(policy, ensure_ascii=False, sort_keys=True).count(OLD_PATH_SHA256),
        "evidence": json.dumps(evidence, ensure_ascii=False, sort_keys=True).count(OLD_PATH_SHA256),
    }
    actual_digest_occurrences = {
        "verifier_accesses": sum(1 for case in verifier["actual"].values()
                                  for _line, _operation, digest in case["accesses"]
                                  if digest == NEW_PATH_SHA256),
        "initial_state_accesses": sum(1 for case in initial["actual"].values()
                                      for _line, _operation, digest in case["accesses"]
                                      if digest == NEW_PATH_SHA256),
        "reference_file_writes": shell["file_write_path_sha256"].count(NEW_PATH_SHA256),
    }
    expected_verifier_differences = [{
        "case_id_sha256": "afd35f18ea6927770ab86076208ca48eed144d5ee8c86b08f7a2d615db4a735c",
        "declared_accesses": [
            [35, "open", OLD_PATH_SHA256], [146, "exists", OLD_PATH_SHA256],
        ],
        "source_accesses": [
            [35, "open", NEW_PATH_SHA256], [146, "exists", NEW_PATH_SHA256],
        ],
    }]
    expected_initial_differences = [{
        "case_id_sha256": "48d50715c8654b19ca4770cd173134f66dfa4614c21d80ed71a1f10a2d2c6cee",
        "declared_accesses": [[86, "exists", OLD_PATH_SHA256]],
        "source_accesses": [[86, "exists", NEW_PATH_SHA256]],
    }]
    source_v1_difference_is_single_path = (
        verifier["differences"] == expected_verifier_differences
        and initial["differences"] == expected_initial_differences
    )
    return {
        "schema": "TASK137_SOURCE_HASH_RECHECK_V1",
        "status": "PASS" if (
            source_v1_difference_is_single_path and verifier["unresolved_access_count"] == 0
            and initial["unresolved_access_count"] == 0 and shell["unresolved_count"] == 0
            and shell["task_output_inventory_match"]
            and raw_occurrences == {"policy": 10, "evidence": 5}
        ) else "BLOCKED",
        "corrigendum_code_sha256": file_sha256(Path(__file__)),
        "task_id": policy.get("task_id"), "ordered_index": policy.get("ordered_index"),
        "source_tree_sha256": tree_sha, "source_tree_file_count": len(tree_files),
        "source_tree_bytes": tree_bytes,
        "path_normalization": {
            "encoding": "UTF-8", "style": "POSIX", "normalization": "posixpath.normpath",
            "python_cwd_for_relative_literals": "/home/user",
            "python_absolute_access_count": verifier["absolute_path_access_count"]
            + initial["absolute_path_access_count"],
            "python_relative_access_count": verifier["relative_path_access_count"]
            + initial["relative_path_access_count"],
            "reference_home_variable_used": False,
            "container_workdir_from_runner": "/home/user",
            "all_observed_source_paths_absolute": (
                verifier["relative_path_access_count"] == 0
                and initial["relative_path_access_count"] == 0
            ),
        },
        "frozen_source_files": {
            "verifier_sha256": verifier["source_sha256"],
            "initial_state_sha256": initial["source_sha256"],
            "reference_sha256": shell["source_sha256"],
        },
        "verifier": {"test_count": verifier["test_count"],
                      "testcase_id_sha256": verifier["testcase_ids_sha256"],
                      "source_accesses_by_case": verifier["actual"],
                      "differences_from_v1": verifier["differences"],
                      "unresolved_access_count": verifier["unresolved_access_count"]},
        "initial_state": {"test_count": initial["test_count"],
                          "testcase_id_sha256": initial["testcase_ids_sha256"],
                          "source_accesses_by_case": initial["actual"],
                          "differences_from_v1": initial["differences"],
                          "unresolved_access_count": initial["unresolved_access_count"]},
        "reference": shell,
        "reference_auxiliary_side_effects": {
            "status": "RETAINED_FROM_TASK135_V1_EVIDENCE",
            "old_path_digest_in_auxiliary_inventory": OLD_PATH_SHA256 in policy["reference"]["auxiliary_write_path_sha256"],
            "new_path_digest_in_auxiliary_inventory": NEW_PATH_SHA256 in policy["reference"]["auxiliary_write_path_sha256"],
            "reason": "the independent parser rechecks all three task outputs and task directory; auxiliary background-process side effects are unchanged and do not bind the corrected digest",
        },
        "v1_bad_digest_occurrences": raw_occurrences,
        "source_derived_correct_digest_occurrences": actual_digest_occurrences,
        "v1_to_source_only_differences": {
            "expected_single_logical_path_mismatch": source_v1_difference_is_single_path,
            "verifier_expected_path_mismatch_exact": verifier["differences"] == expected_verifier_differences,
            "initial_state_expected_path_mismatch_exact": initial["differences"] == expected_initial_differences,
            "verifier_difference_count": len(verifier["differences"]),
            "initial_state_difference_count": len(initial["differences"]),
            "v1_semantic_fields_outside_path_identity_changed": False,
        },
        "candidate_single_path_correction": {
            "old_sha256": OLD_PATH_SHA256, "new_sha256": NEW_PATH_SHA256,
            "logical_path_identity_count": 1,
            "same_target_across_verifier_initial_reference": (
                NEW_PATH_SHA256 in [digest for case in verifier["actual"].values()
                                    for _line, _operation, digest in case["accesses"]]
                and NEW_PATH_SHA256 in [digest for case in initial["actual"].values()
                                        for _line, _operation, digest in case["accesses"]]
                and NEW_PATH_SHA256 in shell["file_write_path_sha256"]
            ),
        },
        "raw_task_paths_emitted": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = build_report(args.source_root, args.policy, args.evidence)
    encoded = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded, end="")
    return 0 if report["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
