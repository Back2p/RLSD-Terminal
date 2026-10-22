"""Conservative static coverage audit for per-test Pristine semantics.

Only hashes and structural facts leave the controlled server. Unknown or
dynamic file access/write behavior is reported as unresolved and blocks a
formal run; this module never decides task reward from a source guess alone.
"""

from __future__ import annotations

import ast
import hashlib
import re
import shlex
from pathlib import Path, PurePosixPath
from typing import Any


FILE_ACCESS_METHODS = {
    "exists", "is_file", "is_dir", "stat", "lstat", "read_text", "read_bytes",
    "open", "iterdir", "glob", "rglob", "resolve",
}
ENUMERATING_METHODS = {"iterdir", "glob", "rglob"}
MUTATING_METHODS = {"write_text", "write_bytes", "mkdir", "touch", "unlink", "rename", "replace", "chmod"}
WRITE_COMMANDS = {"mkdir", "touch", "tee", "cp", "mv", "install", "printf", "echo", "cat"}
SAFE_COMMANDS = {"set", "cd", "umask", "export", "true"}
REDIRECT = re.compile(r"(?<![<>])(?:>>|\d?>)\s*(?:'([^']+)'|\"([^\"]+)\"|([^\s;|&()]+))")


class SemanticAuditError(ValueError):
    pass


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _path_expr(node: ast.AST, values: dict[str, str], home: str = "/home/user") -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return values.get(node.id)
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id in {"Path", "PurePath", "PurePosixPath"}:
            value = _path_expr(node.args[0], values, home) if node.args else None
            if value is not None and not PurePosixPath(value).is_absolute():
                return str(PurePosixPath(home) / value)
            return value
        if (isinstance(node.func, ast.Attribute)
                and node.func.attr in {"Path", "PurePath", "PurePosixPath"}
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "pathlib"):
            value = _path_expr(node.args[0], values, home) if node.args else None
            if value is not None and not PurePosixPath(value).is_absolute():
                return str(PurePosixPath(home) / value)
            return value
        if (isinstance(node.func, ast.Attribute) and node.func.attr == "home"
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "Path"
                and not node.args and not node.keywords):
            return home
        return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left, right = _path_expr(node.left, values, home), _path_expr(node.right, values, home)
        return str(PurePosixPath(left) / right) if left is not None and right is not None else None
    if isinstance(node, ast.JoinedStr):
        return None
    return None


def _normalized_task_path(path: str) -> str:
    candidate = PurePosixPath(path)
    return str(candidate if candidate.is_absolute() else PurePosixPath("/home/user") / candidate)


def _has_unclassified_path_argument(call: ast.Call, values: dict[str, str]) -> bool:
    function = call.func
    name = function.id if isinstance(function, ast.Name) else (
        function.attr if isinstance(function, ast.Attribute) else "")
    # String predicates consume text, not filesystem paths.  A literal such
    # as ``"home ="`` must not be reinterpreted as a relative path merely
    # because it is passed to startswith().
    if isinstance(function, ast.Attribute) and function.attr in {
            "casefold", "endswith", "lower", "replace", "split", "splitlines",
            "startswith", "strip", "upper"}:
        return False
    if name in {"Path", "PurePath", "PurePosixPath", "str", "repr", "fspath"}:
        return False
    if (isinstance(function, ast.Attribute) and function.attr in {
            "joinpath", "with_name", "with_suffix", "relative_to", "is_relative_to",
            "as_posix", "as_uri", "assertEqual", "assertNotEqual", "assertIn",
            "assertNotIn", "assertTrue", "assertFalse", "assertIsNone", "assertIsNotNone"}):
        return False
    if (isinstance(function, ast.Attribute) and function.attr == "join"
            and isinstance(function.value, ast.Attribute)
            and function.value.attr == "path"):
        return False
    expressions = [*call.args, *(keyword.value for keyword in call.keywords)]
    return any(
        (resolved := _path_expr(expression, values)) is not None
        and _normalized_task_path(resolved).startswith("/home/user/")
        for expression in expressions
    )


def _module_path_values(tree: ast.Module) -> dict[str, str]:
    values: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            value = _path_expr(node.value, values) if node.value is not None else None
            if value is not None:
                for target in targets:
                    if isinstance(target, ast.Name):
                        values[target.id] = value
    return values


def _open_mode(call: ast.Call, *, method_call: bool) -> str:
    """Classify open() as read, write, or unknown without evaluating code."""
    positional_index = 0 if method_call else 1
    positional = call.args[positional_index] if len(call.args) > positional_index else None
    mode_keywords = [keyword.value for keyword in call.keywords if keyword.arg == "mode"]
    if len(mode_keywords) > 1 or (positional is not None and mode_keywords):
        return "unknown"
    expression = mode_keywords[0] if mode_keywords else positional
    if expression is None:
        return "read"
    if not isinstance(expression, ast.Constant) or not isinstance(expression.value, str):
        return "unknown"
    mode = expression.value
    if any(flag in mode for flag in "wax+"):
        return "write"
    return "read" if mode in {"r", "rt", "rb"} else "unknown"


def _open_target(call: ast.Call) -> ast.AST | None:
    file_keywords = [keyword.value for keyword in call.keywords if keyword.arg == "file"]
    if len(file_keywords) > 1 or (call.args and file_keywords):
        return None
    if call.args:
        return call.args[0]
    return file_keywords[0] if file_keywords else None


def _test_functions(tree: ast.Module, filename: str) -> list[tuple[ast.FunctionDef | ast.AsyncFunctionDef, tuple[str, ...], str]]:
    found: list[tuple[ast.FunctionDef | ast.AsyncFunctionDef, tuple[str, ...], str]] = []

    def visit(node: ast.AST, classes: tuple[str, ...] = ()) -> None:
        for item in getattr(node, "body", ()):
            if isinstance(item, ast.ClassDef):
                visit(item, classes + (item.name,))
            elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if item.name.startswith("test_"):
                    classname = Path(filename).stem + ("." + ".".join(classes) if classes else "")
                    nodeid = f"{classname}::{item.name}"
                    found.append((item, classes, sha256_text(nodeid)))
                elif isinstance(node, ast.Module):
                    continue
    visit(tree)
    return sorted(found, key=lambda row: row[2])


def _is_pytest_fixture(function: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[bool, bool]:
    """Return (is_fixture, autouse) using only literal decorator metadata."""
    for decorator in function.decorator_list:
        if isinstance(decorator, ast.Call):
            func = decorator.func
            is_fixture = (
                isinstance(func, ast.Attribute) and func.attr == "fixture"
                and isinstance(func.value, ast.Name) and func.value.id == "pytest"
            ) or (isinstance(func, ast.Name) and func.id == "fixture")
            if is_fixture:
                autouse = any(keyword.arg == "autouse" and isinstance(keyword.value, ast.Constant)
                              and keyword.value.value is True for keyword in decorator.keywords)
                dynamic_params = any(keyword.arg == "params" for keyword in decorator.keywords)
                if dynamic_params:
                    raise SemanticAuditError("pytest fixture parameter expansion is not statically enumerable")
                return True, autouse
        elif isinstance(decorator, ast.Attribute) and decorator.attr == "fixture":
            return True, False
    return False, False


def _executed_nodes(function: ast.FunctionDef | ast.AsyncFunctionDef):
    """Walk a function body but do not count code inside uncalled nested definitions."""
    pending = list(reversed(function.body))
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        yield node
        pending.extend(reversed(list(ast.iter_child_nodes(node))))


def _path_calls_outside_functions(tree: ast.Module) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Capture module-scope file operations; collection-time state is shared by every testcase."""
    shared_accesses: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    values = _module_path_values(tree)
    for statement in tree.body:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for node in ast.walk(statement):
            if not isinstance(node, ast.Call):
                continue
            expression = None
            operation = None
            if (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Attribute)
                    and isinstance(node.func.value.value, ast.Name)
                    and node.func.value.value.id == "os" and node.func.value.attr == "path"
                    and node.func.attr in {"exists", "isfile", "isdir", "lexists", "getsize"}
                    and node.args):
                operation, expression = f"os.path.{node.func.attr}", node.args[0]
            elif isinstance(node.func, ast.Attribute) and node.func.attr in FILE_ACCESS_METHODS:
                if node.func.attr == "open":
                    mode_status = _open_mode(node, method_call=True)
                    if mode_status != "read":
                        unresolved.append({
                            "line": node.lineno,
                            "operation": "mutation:Path.open" if mode_status == "write" else "dynamic:Path.open-mode",
                            "expression_sha256": sha256_text(ast.dump(node, include_attributes=False)),
                        })
                        continue
                operation, expression = node.func.attr, node.func.value
            elif isinstance(node.func, ast.Name) and node.func.id == "open":
                expression = _open_target(node)
                mode_status = _open_mode(node, method_call=False)
                if expression is None or mode_status != "read":
                    unresolved.append({
                        "line": node.lineno,
                        "operation": ("dynamic:open-target" if expression is None else
                                      "mutation:open" if mode_status == "write" else "dynamic:open-mode"),
                        "expression_sha256": sha256_text(ast.dump(node, include_attributes=False)),
                    })
                    continue
                operation = "open"
            if operation is None:
                if _has_unclassified_path_argument(node, values):
                    unresolved.append({"line": node.lineno, "operation": "unclassified-path-call",
                                       "expression_sha256": sha256_text(ast.dump(node, include_attributes=False))})
                continue
            if operation in ENUMERATING_METHODS:
                unresolved.append({"line": node.lineno, "operation": f"enumeration:{operation}",
                                   "expression_sha256": sha256_text(ast.dump(expression, include_attributes=False))})
                continue
            resolved = _path_expr(expression, values) if expression is not None else None
            if resolved is None:
                unresolved.append({"line": node.lineno, "operation": f"module:{operation}",
                                   "expression_sha256": sha256_text(ast.dump(expression, include_attributes=False))})
            else:
                shared_accesses.append({"line": node.lineno, "operation": f"module:{operation}",
                                        "path_sha256": sha256_text(_normalized_task_path(resolved))})
    return shared_accesses, unresolved


def _resolve_function_accesses(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    module_values: dict[str, str],
    helpers: dict[str, ast.FunctionDef | ast.AsyncFunctionDef],
    call_values: dict[str, str] | None = None,
    stack: tuple[str, ...] = (),
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    values = dict(module_values)
    values.update(call_values or {})
    for node in function.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            value = _path_expr(node.value, values) if node.value is not None else None
            if value is not None:
                for target in targets:
                    if isinstance(target, ast.Name):
                        values[target.id] = value

    accesses: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    for node in _executed_nodes(function):
        if not isinstance(node, ast.Call):
            continue
        operation = None
        expr: ast.AST | None = None
        if (isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Attribute)
                and node.func.value.attr == "path"
                and isinstance(node.func.value.value, ast.Name)
                and node.func.value.value.id == "os"
                and node.func.attr in {"exists", "isfile", "isdir", "lexists", "getsize"}
                and node.args):
            operation, expr = f"os.path.{node.func.attr}", node.args[0]
        elif (isinstance(node.func, ast.Attribute)
              and isinstance(node.func.value, ast.Name)
              and node.func.value.id == "os" and node.func.attr == "access"):
            # os.access is a task-state observation.  Accept only a statically
            # enumerable permission mask; dynamic flags remain unresolved.
            if (len(node.args) != 2 or node.keywords
                    or not _static_access_mode(node.args[1])):
                unresolved.append({"line": node.lineno, "operation": "dynamic:os.access-mode",
                                   "expression_sha256": sha256_text(ast.dump(node, include_attributes=False))})
                continue
            operation, expr = "os.access", node.args[0]
        elif (isinstance(node.func, ast.Attribute) and node.func.attr in MUTATING_METHODS):
            resolved = _path_expr(node.func.value, values)
            unresolved.append({"line": node.lineno, "operation": f"mutation:{node.func.attr}",
                               "path_sha256": sha256_text(_normalized_task_path(resolved)) if resolved else None,
                               "expression_sha256": sha256_text(ast.dump(node.func.value, include_attributes=False))})
        elif isinstance(node.func, ast.Attribute) and node.func.attr in FILE_ACCESS_METHODS:
            if node.func.attr == "open":
                mode_status = _open_mode(node, method_call=True)
                if mode_status != "read":
                    unresolved.append({"line": node.lineno,
                                       "operation": "mutation:Path.open" if mode_status == "write" else "dynamic:Path.open-mode",
                                       "expression_sha256": sha256_text(ast.dump(node, include_attributes=False))})
                    continue
            operation, expr = node.func.attr, node.func.value
        elif isinstance(node.func, ast.Name) and node.func.id == "open":
            expr = _open_target(node)
            mode_status = _open_mode(node, method_call=False)
            if expr is None or mode_status != "read":
                unresolved.append({"line": node.lineno,
                                   "operation": ("dynamic:open-target" if expr is None else
                                                 "mutation:open" if mode_status == "write" else "dynamic:open-mode"),
                                   "path_sha256": None,
                                   "expression_sha256": sha256_text(ast.dump(node, include_attributes=False))})
                continue
            operation = "open"
        elif (isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
              and node.func.value.id in {"os", "subprocess"}
              and node.func.attr in {"open", "remove", "unlink", "rename", "replace", "mkdir", "makedirs",
                                     "listdir", "scandir", "system", "popen", "walk", "stat", "lstat",
                                     "run", "Popen"}):
            unresolved.append({"line": node.lineno, "operation": f"dynamic:{node.func.value.id}.{node.func.attr}",
                               "expression_sha256": sha256_text(ast.dump(node, include_attributes=False))})
        elif isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec", "__import__", "compile"}:
            unresolved.append({"line": node.lineno, "operation": f"dynamic:{node.func.id}",
                               "expression_sha256": sha256_text(ast.dump(node, include_attributes=False))})
        if operation is not None and expr is not None:
            resolved = _path_expr(expr, values)
            if operation in ENUMERATING_METHODS:
                unresolved.append({"line": node.lineno, "operation": f"enumeration:{operation}",
                                   "expression_sha256": sha256_text(ast.dump(expr, include_attributes=False))})
            elif resolved is None:
                unresolved.append({"line": node.lineno, "operation": operation,
                                   "expression_sha256": sha256_text(ast.dump(expr, include_attributes=False))})
            else:
                accesses.append({"line": node.lineno, "operation": operation,
                                 "path_sha256": sha256_text(_normalized_task_path(resolved))})
        helper_name = None
        method_call = False
        if isinstance(node.func, ast.Name) and node.func.id in helpers:
            helper_name = node.func.id
        elif isinstance(node.func, ast.Attribute) and node.func.attr in helpers:
            helper_name, method_call = node.func.attr, True
        if helper_name is not None and helper_name not in stack:
            helper = helpers[helper_name]
            bound: dict[str, str] = {}
            positional = [*helper.args.posonlyargs, *helper.args.args]
            if method_call and positional and positional[0].arg in {"self", "cls"}:
                positional = positional[1:]
            for parameter, argument in zip(positional, node.args):
                resolved = _path_expr(argument, values)
                if resolved is not None:
                    bound[parameter.arg] = resolved
            parameters_by_name = {parameter.arg: parameter for parameter in positional}
            for keyword in node.keywords:
                if keyword.arg in parameters_by_name:
                    resolved = _path_expr(keyword.value, values)
                    if resolved is not None:
                        bound[keyword.arg] = resolved
            nested_accesses, nested_unresolved = _resolve_function_accesses(
                helper, module_values, helpers, bound, stack + (helper_name,)
            )
            accesses.extend(nested_accesses)
            unresolved.extend(nested_unresolved)
        elif operation is None and helper_name is None and _has_unclassified_path_argument(node, values):
            unresolved.append({"line": node.lineno, "operation": "unclassified-path-call",
                               "expression_sha256": sha256_text(ast.dump(node, include_attributes=False))})
    accesses.sort(key=lambda item: (item["line"], item["operation"], item["path_sha256"]))
    unresolved.sort(key=lambda item: (item["line"], item["operation"]))
    return accesses, unresolved


def _shell_path(token: str, cwd: str) -> str | None:
    if not token or any(mark in token for mark in ("$", "`", "*", "?", "[", "]")):
        return None
    path = PurePosixPath(token)
    resolved = path if path.is_absolute() else PurePosixPath(cwd) / path
    normalized = str(resolved)
    return normalized if normalized.startswith("/home/user/") else None


def _static_access_mode(node: ast.AST) -> bool:
    """Accept a literal os access-flag expression, rejecting computed masks."""
    if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
            and node.value.id == "os" and node.attr in {"F_OK", "R_OK", "W_OK", "X_OK"}):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _static_access_mode(node.left) and _static_access_mode(node.right)
    return False


def audit_reference_writes(solution_file: Path) -> dict[str, Any]:
    text = solution_file.read_text(encoding="utf-8")
    cwd = "/home/user"
    writes: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    for line_number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("#!"):
            continue
        cd = re.fullmatch(r"cd\s+(/home/user(?:/[A-Za-z0-9_.-]+)*)", line)
        if cd:
            cwd = cd.group(1)
            continue
        if line in {"set -e", "set -eu", "set -euo pipefail", "true"}:
            continue
        redirect_paths: list[str] = []
        for match in REDIRECT.finditer(line):
            token = next(group for group in match.groups() if group is not None)
            if token in {"/dev/null", "&1", "&2", "-"}:
                continue
            path = _shell_path(token, cwd)
            if path is None:
                unresolved.append({"line": line_number, "operation": "redirection",
                                   "expression_sha256": sha256_text(token)})
            else:
                redirect_paths.append(path)
                writes.append({"line": line_number, "kind": "file", "path_sha256": sha256_text(path)})
        without_redirects = REDIRECT.sub("", line).strip()
        try:
            lexer = shlex.shlex(without_redirects, posix=True, punctuation_chars=";&|")
            lexer.whitespace_split = True
            tokens = list(lexer)
        except ValueError:
            unresolved.append({"line": line_number, "operation": "shell-parse",
                               "expression_sha256": sha256_text(without_redirects)})
            continue
        commands: list[list[str]] = []
        current: list[str] = []
        for token in tokens:
            if token in {";", "&&", "||", "|"}:
                if current:
                    commands.append(current)
                current = []
            else:
                current.append(token)
        if current:
            commands.append(current)
        for command in commands:
            if not command:
                continue
            executable = Path(command[0]).name
            if executable in SAFE_COMMANDS:
                continue
            if executable == "mkdir":
                if "-p" not in command[1:]:
                    unresolved.append({"line": line_number, "operation": "mkdir-without-p",
                                       "expression_sha256": sha256_text(" ".join(command))})
                    continue
                for token in command[1:]:
                    if token == "-p":
                        continue
                    path = _shell_path(token, cwd)
                    if path is None:
                        unresolved.append({"line": line_number, "operation": "mkdir-path",
                                           "expression_sha256": sha256_text(token)})
                    else:
                        writes.append({"line": line_number, "kind": "directory", "path_sha256": sha256_text(path)})
                continue
            if executable in {"python", "python3"}:
                if len(command) == 4 and command[1:3] == ["-m", "venv"]:
                    target = _shell_path(command[3], cwd)
                    if target is None:
                        unresolved.append({"line": line_number, "operation": "python-venv-target",
                                           "expression_sha256": sha256_text(command[3])})
                        continue
                    # These are the concrete artefacts inspected by the frozen
                    # verifier for ``python3 -m venv TARGET``.  This is not a
                    # claim that every implementation-specific venv file is
                    # enumerated.
                    writes.extend([
                        {"line": line_number, "kind": "directory",
                         "path_sha256": sha256_text(target)},
                        {"line": line_number, "kind": "directory",
                         "path_sha256": sha256_text(str(PurePosixPath(target) / "bin"))},
                        {"line": line_number, "kind": "file",
                         "path_sha256": sha256_text(str(PurePosixPath(target) / "bin" / "activate"))},
                        {"line": line_number, "kind": "file",
                         "path_sha256": sha256_text(str(PurePosixPath(target) / "pyvenv.cfg"))},
                        {"line": line_number, "kind": "file",
                         "path_sha256": sha256_text(str(PurePosixPath(target) / "bin" / "python"))},
                    ])
                    continue
                unresolved.append({"line": line_number, "operation": "unrecognized-python-command",
                                   "expression_sha256": sha256_text(" ".join(command))})
                continue
            if executable in {"printf", "echo", "cat"}:
                if redirect_paths:
                    continue
                # Read-only output to the console is not a task-state mutation.
                continue
            if executable in {"touch", "tee", "install", "cp", "mv"}:
                path_tokens = command[1:]
                if executable in {"cp", "mv", "install"} and path_tokens:
                    path_tokens = path_tokens[-1:]
                if not path_tokens:
                    unresolved.append({"line": line_number, "operation": executable,
                                       "expression_sha256": sha256_text(" ".join(command))})
                for token in path_tokens:
                    path = _shell_path(token, cwd)
                    if path is None:
                        unresolved.append({"line": line_number, "operation": f"{executable}-path",
                                           "expression_sha256": sha256_text(token)})
                    else:
                        writes.append({"line": line_number, "kind": "file", "path_sha256": sha256_text(path)})
                continue
            unresolved.append({"line": line_number, "operation": "unrecognized-command",
                               "expression_sha256": sha256_text(executable)})
    return {"writes": sorted(writes, key=lambda item: (item["line"], item["kind"], item["path_sha256"])),
            "unresolved": unresolved}


def _audit_python_path_inventory(path: Path) -> dict[str, Any]:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=path.name)
    module_values = _module_path_values(tree)
    functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name in functions:
                raise SemanticAuditError("duplicate helper names prevent complete static call resolution")
            functions[node.name] = node
    cases = []
    for function, _classes, case_hash in _test_functions(tree, path.name):
        accesses, unresolved = _resolve_function_accesses(function, module_values, functions)
        cases.append({"case_id_sha256": case_hash,
                      "observed_path_sha256": sorted({item["path_sha256"] for item in accesses}),
                      "unresolved_file_accesses": unresolved})
    return {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "case_count": len(cases),
        "case_id_sha256": [item["case_id_sha256"] for item in cases],
        "observed_path_sha256": sorted({p for case in cases for p in case["observed_path_sha256"]}),
        "unresolved_file_access_count": sum(len(item["unresolved_file_accesses"]) for item in cases),
        "cases": cases,
    }


def access_site_inventory(test_file: Path) -> dict[str, list[dict[str, Any]]]:
    """Bind each audited path observation to its exact function and call AST.

    This is separate from the legacy audit payload so existing frozen policy
    hashes and Task137 lineage remain unchanged. Callers use it only when
    creating a new versioned policy that needs precise exception-site identity.
    """
    tree = ast.parse(test_file.read_text(encoding="utf-8"), filename=test_file.name)
    module_values = _module_path_values(tree)
    functions = [node for node in ast.walk(tree)
                 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    helpers = {node.name: node for node in functions}
    cases: dict[str, list[dict[str, Any]]] = {}
    for test_function, _classes, case_id in _test_functions(tree, test_file.name):
        accesses, unresolved = _resolve_function_accesses(test_function, module_values, helpers)
        if unresolved:
            raise SemanticAuditError("cannot bind an unresolved testcase access to a source call")
        sites: list[dict[str, Any]] = []
        for access in accesses:
            matches: list[tuple[ast.FunctionDef | ast.AsyncFunctionDef, ast.Call]] = []
            for owner in functions:
                if not owner.lineno <= access["line"] <= owner.end_lineno:
                    continue
                values = dict(module_values)
                for statement in owner.body:
                    if isinstance(statement, (ast.Assign, ast.AnnAssign)):
                        targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
                        value = _path_expr(statement.value, values) if statement.value is not None else None
                        if value is not None:
                            for target in targets:
                                if isinstance(target, ast.Name):
                                    values[target.id] = value
                for node in _executed_nodes(owner):
                    if not isinstance(node, ast.Call) or node.lineno != access["line"]:
                        continue
                    operation = None
                    expression: ast.AST | None = None
                    if (isinstance(node.func, ast.Attribute)
                            and isinstance(node.func.value, ast.Attribute)
                            and isinstance(node.func.value.value, ast.Name)
                            and node.func.value.value.id == "os"
                            and node.func.value.attr == "path"
                            and node.func.attr in {"exists", "isfile", "isdir", "lexists", "getsize"}
                            and node.args):
                        operation, expression = f"os.path.{node.func.attr}", node.args[0]
                    elif (isinstance(node.func, ast.Attribute)
                          and isinstance(node.func.value, ast.Name)
                          and node.func.value.id == "os" and node.func.attr == "access"
                          and len(node.args) == 2 and _static_access_mode(node.args[1])):
                        operation, expression = "os.access", node.args[0]
                    elif isinstance(node.func, ast.Attribute) and node.func.attr in FILE_ACCESS_METHODS:
                        operation, expression = node.func.attr, node.func.value
                    elif isinstance(node.func, ast.Name) and node.func.id == "open":
                        operation, expression = "open", _open_target(node)
                    if operation != access["operation"] or expression is None:
                        continue
                    # The recursive resolver has already bound this access to
                    # a literal path, including helper arguments. Here we bind
                    # its source call node without trying to re-evaluate that
                    # interprocedural path a second time.
                    matches.append((owner, node))
            if len(matches) != 1:
                raise SemanticAuditError(
                    "a path observation has no unique source-call identity: "
                    f"line={access['line']} operation={access['operation']} matches={len(matches)}"
                )
            owner, call = matches[0]
            sites.append({
                "line": access["line"], "operation": access["operation"],
                "path_sha256": access["path_sha256"], "function": owner.name,
                "call_sha256": sha256_text(ast.dump(call, include_attributes=False)),
            })
        cases[case_id] = sorted(sites, key=lambda item: (
            item["line"], item["operation"], item["path_sha256"], item["function"],
        ))
    return cases


def audit_test_semantics(test_file: Path, solution_file: Path | None,
                         initial_state_file: Path | None = None) -> dict[str, Any]:
    source = test_file.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=test_file.name)
    module_values = _module_path_values(tree)
    functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    fixtures: dict[str, tuple[ast.FunctionDef | ast.AsyncFunctionDef, bool]] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name in functions:
                raise SemanticAuditError("duplicate helper names prevent complete static call resolution")
            functions[node.name] = node
            is_fixture, autouse = _is_pytest_fixture(node)
            if is_fixture:
                fixtures[node.name] = (node, autouse)
    shared_accesses, shared_unresolved = _path_calls_outside_functions(tree)
    if any(isinstance(node, ast.FunctionDef) and node.name == "pytest_generate_tests" for node in tree.body):
        shared_unresolved.append({"line": 1, "operation": "dynamic-test-generation",
                                  "expression_sha256": sha256_text("pytest_generate_tests")})
    cases = []
    for function, classes, case_hash in _test_functions(tree, test_file.name):
        accesses, unresolved = _resolve_function_accesses(function, module_values, functions)
        accesses.extend(shared_accesses)
        unresolved.extend(shared_unresolved)
        parameterized = any(
            isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
            and isinstance(decorator.func.value, ast.Attribute)
            and isinstance(decorator.func.value.value, ast.Name)
            and decorator.func.value.value.id == "pytest"
            and decorator.func.value.attr == "mark" and decorator.func.attr == "parametrize"
            for decorator in function.decorator_list
        )
        if parameterized:
            unresolved.append({"line": function.lineno, "operation": "parameterized-test-id-expansion",
                               "expression_sha256": sha256_text(ast.dump(function.decorator_list[0], include_attributes=False))})
        fixture_names = {arg.arg for arg in [*function.args.posonlyargs, *function.args.args,
                                              *function.args.kwonlyargs] if arg.arg in fixtures}
        fixture_names.update(name for name, (_fixture, autouse) in fixtures.items() if autouse)
        pending = list(fixture_names)
        visited: set[str] = set()
        while pending:
            name = pending.pop()
            if name in visited:
                continue
            visited.add(name)
            fixture, _autouse = fixtures[name]
            fixture_accesses, fixture_unresolved = _resolve_function_accesses(fixture, module_values, functions)
            accesses.extend(fixture_accesses)
            unresolved.extend(fixture_unresolved)
            dependencies = [arg.arg for arg in [*fixture.args.posonlyargs, *fixture.args.args,
                                                 *fixture.args.kwonlyargs] if arg.arg in fixtures]
            pending.extend(dependencies)
        for setup_name in ("setup_module", "setup_function", "setup_class", "setup_method"):
            setup = functions.get(setup_name)
            if setup is not None:
                setup_accesses, setup_unresolved = _resolve_function_accesses(setup, module_values, functions)
                accesses.extend(setup_accesses)
                unresolved.extend(setup_unresolved)
        accesses = list({(item["line"], item["operation"], item["path_sha256"]): item for item in accesses}.values())
        unresolved = list({(item.get("line"), item.get("operation"), item.get("expression_sha256")): item
                           for item in unresolved}.values())
        assertions = [node for node in _executed_nodes(function) if isinstance(node, ast.Assert)]
        cases.append({
            "case_id_sha256": case_hash,
            "source_span_sha256": sha256_text(ast.dump(function, include_attributes=False)),
            "assertion_count": len(assertions),
            "assertion_source_sha256": sorted(sha256_text(ast.dump(node, include_attributes=False)) for node in assertions),
            "file_accesses": accesses,
            "observed_path_sha256": sorted({item["path_sha256"] for item in accesses}),
            "unresolved_file_accesses": unresolved,
        })
    write_report = audit_reference_writes(solution_file) if solution_file is not None else None
    produced_paths = (sorted({item["path_sha256"] for item in write_report["writes"]})
                      if write_report is not None else [])
    unresolved = [item for case in cases for item in case["unresolved_file_accesses"]]
    unresolved_reference = write_report["unresolved"] if write_report is not None else None
    reference_complete = write_report is not None
    return {
        "schema": "TASK137_STATIC_SEMANTIC_AUDIT_V1",
        "verifier_sha256": hashlib.sha256(test_file.read_bytes()).hexdigest(),
        "reference_sha256": (hashlib.sha256(solution_file.read_bytes()).hexdigest()
                             if solution_file is not None else None),
        "reference_audit_status": "COMPLETE" if reference_complete else "NOT_MOUNTED_BY_DESIGN",
        "case_count": len(cases),
        "case_id_sha256": [item["case_id_sha256"] for item in cases],
        "cases": cases,
        "reference_writes": write_report["writes"] if write_report is not None else None,
        "reference_output_path_sha256": produced_paths,
        "unresolved_reference_writes": unresolved_reference,
        "unresolved_file_access_count": len(unresolved),
        "coverage_status": (
            "STATIC_COVERAGE_COMPLETE" if reference_complete and not unresolved and not unresolved_reference else
            "STATIC_VERIFIER_ACCESS_COMPLETE_REFERENCE_NOT_MOUNTED"
            if not reference_complete and not unresolved else
            "STATIC_COVERAGE_UNRESOLVED"
        ),
        "initial_state_path_inventory": (
            _audit_python_path_inventory(initial_state_file) if initial_state_file else None
        ),
    }


def validate_policy_coverage(audit: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    if audit.get("coverage_status") != "STATIC_COVERAGE_COMPLETE":
        raise SemanticAuditError("static file-access/write coverage is incomplete")
    cases = audit.get("cases")
    declared = policy.get("cases") if isinstance(policy, dict) else None
    if not isinstance(cases, list) or not isinstance(declared, list):
        raise SemanticAuditError("semantic policy must enumerate all cases")
    actual_ids = [case.get("case_id_sha256") for case in cases]
    declared_ids = [item.get("case_id_sha256") for item in declared if isinstance(item, dict)]
    if len(declared_ids) != len(set(declared_ids)) or set(actual_ids) != set(declared_ids):
        raise SemanticAuditError("semantic policy case coverage is incomplete or contains extras")
    outputs = set(audit.get("reference_output_path_sha256", []))
    by_id = {case["case_id_sha256"]: case for case in cases}
    for entry in declared:
        case_id = entry["case_id_sha256"]
        observed = set(by_id[case_id]["observed_path_sha256"])
        output_paths = entry.get("task_output_path_sha256")
        input_paths = entry.get("preexisting_input_path_sha256")
        if (not isinstance(output_paths, list) or len(output_paths) != len(set(output_paths))
                or not isinstance(input_paths, list) or len(input_paths) != len(set(input_paths))
                or set(output_paths) & set(input_paths)
                or set(output_paths) | set(input_paths) != observed
                or not set(output_paths).issubset(outputs)):
            raise SemanticAuditError("per-case output/input path coverage does not exactly match source audit")
        initial = audit.get("initial_state_path_inventory")
        if input_paths and (not isinstance(initial, dict)
                            or initial.get("unresolved_file_access_count") != 0
                            or not set(input_paths).issubset(set(initial.get("observed_path_sha256", [])))):
            raise SemanticAuditError("preexisting input is not covered by the initial-state source audit")
        if entry.get("pristine_expected") not in {"TASK_NEGATIVE", "PASS"}:
            raise SemanticAuditError("each testcase must declare its frozen Pristine outcome")
        modes = entry.get("allowed_failure_modes")
        if not isinstance(modes, list):
            raise SemanticAuditError("each testcase must declare allowed failure semantics")
        if any(not isinstance(mode, dict) for mode in modes):
            raise SemanticAuditError("failure policy entry must be an object")
        allowed_types = {mode.get("exception_type") for mode in modes}
        if len(allowed_types) != len(modes) or not allowed_types.issubset({"AssertionError", "FileNotFoundError"}):
            raise SemanticAuditError("failure policy contains an unsupported or ambiguous exception type")
        if entry["pristine_expected"] == "PASS":
            if modes:
                raise SemanticAuditError("a Pristine-pass testcase cannot declare expected failures")
            continue
        if not modes:
            raise SemanticAuditError("a Pristine-negative testcase must declare allowed failure semantics")
        if "AssertionError" in allowed_types and by_id[case_id].get("assertion_count", 0) < 1:
            raise SemanticAuditError("AssertionError is not grounded in a frozen testcase assertion")
        for mode in modes:
            if mode["exception_type"] == "FileNotFoundError":
                path_sha = mode.get("target_path_sha256")
                if not isinstance(path_sha, str) or path_sha not in set(output_paths) or path_sha not in outputs:
                    raise SemanticAuditError("missing-file exception is not tied to an audited task output")
                read_ops = {item.get("operation") for item in by_id[case_id].get("file_accesses", [])
                            if item.get("path_sha256") == path_sha}
                if not read_ops.intersection({"open", "read_text", "read_bytes"}):
                    raise SemanticAuditError("missing-file exception is not tied to a concrete read operation")
    return {"status": "PASS", "case_count": len(cases), "complete_case_coverage": True,
            "complete_output_path_coverage": True, "unresolved_accesses": 0}


def validate_missing_output_failure_coverage(
    audit: dict[str, Any], expected_missing_by_case: dict[str, str | list[str]],
) -> dict[str, Any]:
    """Require exact per-case coverage for direct reads of Reference-produced outputs.

    This is deliberately conservative: a caller cannot silently omit one output
    from an older single-path map or add a guessed path. If source control-flow
    proves a read is guarded and cannot raise on a pristine tree, that exception
    needs a separately reviewed contract rather than being inferred here.
    """
    if not isinstance(expected_missing_by_case, dict):
        raise SemanticAuditError("missing-output policy must map testcase IDs to path hashes")
    cases = audit.get("cases")
    outputs = set(audit.get("reference_output_path_sha256", []))
    if not isinstance(cases, list):
        raise SemanticAuditError("semantic audit has no complete testcase inventory")
    by_id = {case.get("case_id_sha256"): case for case in cases if isinstance(case, dict)}
    if len(by_id) != len(cases) or set(expected_missing_by_case) - set(by_id):
        raise SemanticAuditError("missing-output policy contains an unknown testcase")
    normalized: dict[str, set[str]] = {}
    for case_id, configured in expected_missing_by_case.items():
        values = [configured] if isinstance(configured, str) else configured
        if (not isinstance(values, list) or not values
                or any(not isinstance(value, str) for value in values)
                or len(values) != len(set(values))):
            raise SemanticAuditError("each missing-output policy must contain unique path hashes")
        normalized[case_id] = set(values)
    for case_id, case in by_id.items():
        direct_output_reads = {
            access.get("path_sha256")
            for access in case.get("file_accesses", [])
            if access.get("operation") in {"open", "read_text", "read_bytes"}
            and access.get("path_sha256") in outputs
        }
        configured = normalized.get(case_id, set())
        if configured != direct_output_reads:
            raise SemanticAuditError(
                "missing-output policy does not exactly cover direct reads of Reference outputs"
            )
        if not configured.issubset(set(case.get("observed_path_sha256", []))):
            raise SemanticAuditError("missing-output path is absent from the testcase source audit")
    return {"status": "PASS", "complete_case_output_read_coverage": True,
            "case_count": len(cases),
            "direct_output_read_count": sum(len(values) for values in normalized.values())}
