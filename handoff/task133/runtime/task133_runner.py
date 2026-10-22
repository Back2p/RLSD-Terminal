#!/usr/bin/env python3
"""Task133 config-driven cross-task Docker qualification runner.

The four-stage state machine is imported unchanged from Task131/Task130. This
module supplies per-task frozen identities, container construction, validation,
and one-shot records around that shared state machine.
"""

from __future__ import annotations

import argparse
import ast
import datetime as dt
from email.parser import BytesParser
from email.policy import default as email_policy_default
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import time
import uuid
from typing import Any, Callable
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[3]
STATE_ROOT = Path("/mnt/data/ywj/task133_cross_task_recovery_20261022")
SOURCE_ROOT = Path("/mnt/data/ywj/formal_v22_endless_scale_v22/source_batch_01")
TASK130_RUNTIME = REPO_ROOT / "handoff/task130/runtime"
sys.path.insert(0, str(TASK130_RUNTIME))
sys.path.insert(0, str(REPO_ROOT / "handoff/task132/runtime"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import task130_runner as core
import task132_verifier_contract as verifier_contract
from task133_contract import (
    Task133ContractError, classify_initial_state, classify_result, validate_config,
)


BASE_DIGEST = "sha256:0a9887931b0e38af2e3487ed39e29436b0535c4f3f52e57745baaf79d1898956"
BASE_REFERENCE = "docker.m.daocloud.io/library/ubuntu@sha256:0a9887931b0e38af2e3487ed39e29436b0535c4f3f52e57745baaf79d1898956"
TASK132_PYTEST_DEPS = Path(
    "/mnt/data/ywj/task132_f592bd63_20261022/preflight/attempt_03/pytest_deps"
)
PYTEST_COMPAT_LOCK = REPO_ROOT / "handoff/task133/dependencies/TASK133_PYTEST_COMPAT_LOCK.json"
PYTEST_COMPAT_WHEEL_DIR = REPO_ROOT / "handoff/task133/dependencies"
EXPECTED_PYTEST_TREE_SHA256 = "ffd37b63d7c5c12d84082d86a057eaab027046606ac688215870129c7e428443"
PYTEST_DISTRIBUTIONS = {
    "pytest": "8.4.1", "pluggy": "1.6.0", "iniconfig": "2.3.0",
    "packaging": "25.0", "pygments": "2.19.2",
}
PYTEST_COMPAT_DISTRIBUTIONS = {"exceptiongroup": "1.3.1", "typing-extensions": "4.15.0"}
RUNTIME_FILES = (
    "task133_contract.py", "task133_container_phase.py",
    "task133_verifier_adapter.py", "task133_assembly_probe.py",
    "task132_verifier_contract.py", "task133_pytest_compat_lock.json",
)
PHASE_SEQUENCE = core.PHASE_SEQUENCE
NORMALIZATION = "Excludes mtimes, container ID/hostname, and other ephemeral metadata."
DOCKER_LABEL_KEY = "org.rlsd.task133.task-id"
MIN_DOCKER_FREE = 40 * 1024**3
WARN_DOCKER_FREE = 44 * 1024**3
BUILD_GROWTH_STOP = int(2.25 * 1024**3)
MIN_DATA_FREE = 20 * 1024**3
MIN_HOST_MEMORY = 3 * 1024**3
PHASE_TIMEOUT = 600
PROBE_TIMEOUT = 120
BUILD_TIMEOUT = 1800


class GateError(core.GateError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def write_exclusive_json(path: Path, value: Any) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(canonical_bytes(value) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())


def write_exclusive_bytes(path: Path, data: bytes, mode: int = 0o600) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(path, mode)


def copy_exclusive(source: Path, target: Path, mode: int = 0o444) -> None:
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with source.open("rb") as src, target.open("xb") as dst:
        shutil.copyfileobj(src, dst)
        dst.flush()
        os.fsync(dst.fileno())
    os.chmod(target, mode)


def source_tree_sha256(root: Path) -> tuple[str, int, int]:
    if not root.is_dir():
        raise GateError("frozen task source tree is unavailable")
    digest = hashlib.sha256()
    files = 0
    total_bytes = 0
    for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
        if path.is_symlink():
            raise GateError("frozen source tree contains an unexpected symlink")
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
        files += 1
        total_bytes += size
    return digest.hexdigest(), files, total_bytes


def load_config(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GateError("Task133 frozen per-task config is unreadable") from exc
    try:
        validate_config(value)
    except Task133ContractError as exc:
        raise GateError("Task133 frozen per-task config failed schema validation") from exc
    if value.get("build", {}).get("base_image_id") != BASE_DIGEST:
        raise GateError("Task133 base image identity differs from the pinned digest")
    if value.get("build", {}).get("resolved_base") != BASE_REFERENCE:
        raise GateError("Task133 base image reference differs from the pinned digest")
    return value


def config_path_for_task(task_id: str) -> Path:
    matches = sorted((REPO_ROOT / "handoff/task133/config").glob("task133_*.json"))
    found = []
    for path in matches:
        try:
            if json.loads(path.read_text(encoding="utf-8")).get("task_id") == task_id:
                found.append(path)
        except (OSError, json.JSONDecodeError):
            continue
    if len(found) != 1:
        raise GateError("Task133 task id has no unique frozen config")
    return found[0]


def verify_source(config: dict[str, Any]) -> dict[str, Any]:
    root = Path(config["source"]["root"])
    observed_tree, file_count, total_bytes = source_tree_sha256(root)
    if observed_tree != config["source"]["tree_sha256"]:
        raise GateError("Task133 frozen source tree SHA256 mismatch")
    observed_files: dict[str, str] = {}
    for relative, expected in config["source"]["files"].items():
        path = root / relative
        if not path.is_file() or sha256_file(path) != expected:
            raise GateError(f"Task133 frozen source file identity mismatch: {relative}")
        observed_files[relative] = expected
    verifier_ids = derive_pytest_case_ids(root / config["verifier"]["path"])
    initial_ids = derive_pytest_case_ids(root / config["initial_state"]["path"])
    if (len(verifier_ids) != config["verifier"]["expected_case_count"]
            or verifier_ids != config["verifier"]["expected_case_id_sha256"]):
        raise GateError("Task133 verifier testcase identities differ from the frozen config")
    if (len(initial_ids) != config["initial_state"]["expected_case_count"]
            or initial_ids != config["initial_state"]["expected_case_id_sha256"]):
        raise GateError("Task133 initial-state testcase identities differ from the frozen config")
    policy = config["verifier"]["negative_semantics"]["expected_missing_output_path_sha256"]
    verify_negative_policy_static(
        root / config["verifier"]["path"], root / config["reference"]["path"], policy,
    )
    reference_scope = verify_reference_scope(root / config["reference"]["path"], config)
    return {
        "status": "PASS", "task_id": config["task_id"],
        "tree_sha256": observed_tree, "file_count": file_count,
        "total_source_bytes": total_bytes, "verified_file_sha256": observed_files,
        "verifier_case_count": len(verifier_ids), "verifier_case_id_sha256": verifier_ids,
        "initial_state_case_count": len(initial_ids), "initial_state_case_id_sha256": initial_ids,
        "negative_policy_static_validation": "PASS",
        "reference_scope": reference_scope,
    }


def derive_pytest_case_ids(path: Path) -> list[str]:
    """Derive stable JUnit classname::name hashes from source AST without collection."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
    found: list[str] = []

    def visit(node: ast.AST, classes: tuple[str, ...] = ()) -> None:
        body = getattr(node, "body", ())
        for item in body:
            if isinstance(item, ast.ClassDef):
                visit(item, classes + (item.name,))
            elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test_"):
                classname = path.stem + ("." + ".".join(classes) if classes else "")
                found.append(hashlib.sha256(f"{classname}::{item.name}".encode("utf-8")).hexdigest())

    visit(tree)
    return sorted(found)


def _eval_path_expr(node: ast.AST, values: dict[str, str]) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return values.get(node.id)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {
        "Path", "PurePath", "PurePosixPath",
    } and node.args:
        return _eval_path_expr(node.args[0], values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left = _eval_path_expr(node.left, values)
        right = _eval_path_expr(node.right, values)
        if left is not None and right is not None:
            return str(PurePosixPath(left) / right)
    return None


def _test_read_paths(test_file: Path) -> dict[str, set[str]]:
    tree = ast.parse(test_file.read_text(encoding="utf-8"), filename=test_file.name)
    values: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            value = _eval_path_expr(node.value, values)
            if value is not None:
                values[node.targets[0].id] = value
    helpers: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    tests: list[tuple[ast.FunctionDef | ast.AsyncFunctionDef, tuple[str, ...]]] = []

    def visit(node: ast.AST, classes: tuple[str, ...] = ()) -> None:
        for item in getattr(node, "body", ()):
            if isinstance(item, ast.ClassDef):
                visit(item, classes + (item.name,))
            elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if item.name.startswith("test_"):
                    tests.append((item, classes))
                else:
                    helpers[item.name] = item

    visit(tree)
    helper_reads = {
        name for name, function in helpers.items()
        if any(isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute)
               and item.func.attr in {"read_text", "read_bytes", "open"}
               for item in ast.walk(function))
    }
    result: dict[str, set[str]] = {}
    for function, classes in tests:
        classname = test_file.stem + ("." + ".".join(classes) if classes else "")
        case_id = hashlib.sha256(f"{classname}::{function.name}".encode("utf-8")).hexdigest()
        reads: set[str] = set()
        for item in ast.walk(function):
            if not isinstance(item, ast.Call):
                continue
            if isinstance(item.func, ast.Attribute) and item.func.attr in {"read_text", "read_bytes", "open"}:
                path = _eval_path_expr(item.func.value, values)
                if path is not None:
                    reads.add(hashlib.sha256(path.encode("utf-8")).hexdigest())
            elif isinstance(item.func, ast.Name) and item.func.id in helper_reads:
                for argument in item.args:
                    path = _eval_path_expr(argument, values)
                    if path is not None:
                        reads.add(hashlib.sha256(path.encode("utf-8")).hexdigest())
        result[case_id] = reads
    return result


def _reference_write_path_hashes(solution: Path) -> set[str]:
    text = solution.read_text(encoding="utf-8")
    cwd = "/home/user"
    written: set[str] = set()
    redirect = re.compile(r"(?<![<>])(?:>>|\d?>)\s*(?:'([^']+)'|\"([^\"]+)\"|([^\s;|&()]+))")
    cd_pattern = re.compile(r"\bcd\s+(/home/user(?:/[A-Za-z0-9_.-]+)*)")
    for line in text.splitlines():
        for match in redirect.finditer(line):
            token = next(value for value in match.groups() if value is not None)
            if token in {"/dev/null", "&1", "&2"} or token.startswith("$"):
                continue
            if token.startswith("/"):
                normalized = str(PurePosixPath(token))
            else:
                prefix = line[:match.start()]
                directories = list(cd_pattern.finditer(prefix))
                current = directories[-1].group(1) if directories else cwd
                normalized = str(PurePosixPath(current) / token)
            if normalized.startswith("/home/user/"):
                written.add(hashlib.sha256(normalized.encode("utf-8")).hexdigest())
    return written


def verify_negative_policy_static(test_file: Path, solution: Path, policy: dict[str, str]) -> None:
    if not policy:
        return
    reads = _test_read_paths(test_file)
    writes = _reference_write_path_hashes(solution)
    case_ids = set(derive_pytest_case_ids(test_file))
    for case_id, path_sha in policy.items():
        if case_id not in case_ids:
            raise GateError("negative policy references a testcase outside the frozen verifier")
        if path_sha not in reads.get(case_id, set()):
            raise GateError("negative policy path is not read by its frozen testcase")
        if path_sha not in writes:
            raise GateError("negative policy path is not produced by the frozen Reference")


def verify_reference_scope(solution: Path, config: dict[str, Any]) -> dict[str, Any]:
    if sha256_file(solution) != config["reference"]["sha256"]:
        raise GateError("Task133 frozen Reference SHA256 mismatch")
    text = solution.read_text(encoding="utf-8")
    forbidden = re.compile(
        r"(?i)(docker|curl|wget|ssh|sudo|nc\b|socket|systemctl|mount|reboot|shutdown|"
        r"https?://|/var/run|docker\.sock|/etc/|/root/|/mnt/|/tmp/)"
    )
    if forbidden.search(text):
        raise GateError("frozen Reference exceeds the reviewed container-local operation scope")
    if re.search(r"(?:^|[\s\"'])\.\.(?:/|\b)", text):
        raise GateError("frozen Reference contains an unbounded parent-directory traversal")
    path_pattern = re.compile(r"(?<![A-Za-z0-9_.-])/(?:[A-Za-z0-9_.-]+/?)+")
    outside_paths = []
    for line in text.splitlines():
        for match in path_pattern.finditer(line):
            path = match.group(0)
            allowed_workspace = (
                path in {"/bin/bash", "/dev/null", "/home/user"}
                or path.startswith("/home/user/")
            )
            allowed_interpreter = path == "/usr/bin/env" and line[:match.start()].endswith("#!")
            if not (allowed_workspace or allowed_interpreter):
                outside_paths.append(path)
    if outside_paths:
        raise GateError("frozen Reference addresses a path outside its container workspace")
    writes = _reference_write_path_hashes(solution)
    if not writes:
        raise GateError("frozen Reference has no statically detected workspace output")
    return {
        "status": "PASS", "sha256": config["reference"]["sha256"],
        "mode_octal": config["reference"]["mode_octal"],
        "workspace_write_target_count": len(writes),
        "workspace_write_target_sha256": sorted(writes),
        "network": "none", "host_path_access": False, "docker_control": False,
        "privilege_escalation": False,
    }


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def task_suffix(config: dict[str, Any]) -> str:
    return f"index{config['ordered_index']}-{config['task_id'].rsplit('_', 1)[-1]}"


def task_state_root(config: dict[str, Any]) -> Path:
    return STATE_ROOT / "tasks" / task_suffix(config)


def task_run_root(config: dict[str, Any]) -> Path:
    return task_state_root(config) / "run"


def attempt_id(code_commit: str) -> str:
    return f"{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{code_commit[:10]}-{uuid.uuid4().hex[:8]}"


def docker_info() -> dict[str, Any]:
    root = Path(core.docker_output(["docker", "info", "--format", "{{.DockerRootDir}}"])).resolve()
    version = core.docker_output(["docker", "info", "--format", "{{.ServerVersion}}"])
    free = core.free_space_bytes(root)
    base = core.docker_output([
        "docker", "image", "inspect", BASE_REFERENCE, "--format",
        '{{.Id}}|{{.Os}}|{{.Architecture}}|{{.Size}}',
    ])
    parts = base.split("|")
    if len(parts) != 4 or parts[0] != BASE_DIGEST or parts[1:3] != ["linux", "amd64"]:
        raise GateError("pinned Ubuntu base image identity is unavailable or mismatched")
    active_count = len([item for item in core.docker_output(["docker", "ps", "-q"]).splitlines() if item])
    own = core.docker_output([
        "docker", "ps", "-aq", "--filter", f"label={DOCKER_LABEL_KEY}",
    ])
    if own:
        raise GateError("Task133-labelled Docker container exists before this attempt")
    return {
        "docker_root": str(root), "docker_server_version": version,
        "docker_root_free_bytes": free, "active_container_count_only": active_count,
        "task133_owned_container_count": 0,
        "base_image_reference": BASE_REFERENCE, "base_image_id": parts[0],
        "base_os": parts[1], "base_architecture": parts[2], "base_size_bytes": int(parts[3]),
    }


def verify_resource_gates(*, before_build: bool = False) -> dict[str, Any]:
    docker = docker_info()
    if docker["docker_root_free_bytes"] <= MIN_DOCKER_FREE:
        raise GateError("Docker root free space is at/below the 40 GiB hard floor")
    warning = before_build and docker["docker_root_free_bytes"] <= WARN_DOCKER_FREE
    if warning and docker["docker_root_free_bytes"] - BUILD_GROWTH_STOP <= MIN_DOCKER_FREE:
        raise GateError("Docker root headroom is insufficient for the 2.25 GiB build stop budget")
    data_free = core.free_space_bytes(Path("/mnt/data"))
    if data_free <= MIN_DATA_FREE:
        raise GateError("/mnt/data free space is below the Task133 safety floor")
    memory = core.available_memory_bytes()
    if memory <= MIN_HOST_MEMORY:
        raise GateError("host available memory is below the Task133 safety floor")
    return docker | {"mnt_data_free_bytes": data_free, "host_memory_available_bytes": memory,
                     "docker_44_gib_warning_triggered": warning,
                     "build_headroom_after_max_budget_bytes": docker["docker_root_free_bytes"] - BUILD_GROWTH_STOP}


def _remove_buildkit_cache_mounts(text: str) -> str:
    text = re.sub(r"--mount=type=cache,target=/var/cache/apt,sharing=locked\s*", "", text)
    text = re.sub(r"--mount=type=cache,target=/var/lib/apt,sharing=locked\s*", "", text)
    text = re.sub(r"--mount=type=cache,target=/root/\.cache/pip\s*", "", text)
    return text


def derive_build_recipe(config: dict[str, Any], source_root: Path) -> tuple[str, dict[str, Any]]:
    frozen_path = source_root / "environment/Dockerfile"
    text = frozen_path.read_text(encoding="utf-8")
    if text.count("FROM ubuntu:22.04") != 1:
        raise GateError("frozen Dockerfile does not have exactly one ubuntu:22.04 base declaration")
    if any(
        re.match(r"(?i)^(COPY|ADD)\s+", line.strip())
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ):
        raise GateError("Dockerfile-only Task133 build context cannot satisfy COPY/ADD instructions")
    # Dockerfile continuations are whitespace-equivalent for the supported
    # installation instruction. Flatten them before parsing or replacement.
    text = re.sub(r"\\\r?\n\s*", " ", text)
    text = text.replace("FROM ubuntu:22.04", f"FROM {BASE_REFERENCE}", 1)
    text = _remove_buildkit_cache_mounts(text)
    install_count = len(re.findall(r"(?i)\bpip3\s+install\b", text))
    pip_pattern = re.compile(r"(?i)\bpip3\s+install\b[^;&|\r\n]*")
    matches = list(pip_pattern.finditer(text))
    if install_count != 1 or len(matches) != 1:
        raise GateError("frozen Dockerfile does not have exactly one recognized pytest installation step")
    matched_text = matches[0].group(0)
    replacement_span = matched_text.rstrip()
    pip_tokens = shlex.split(matched_text)
    if len(pip_tokens) < 3 or pip_tokens[:2] != ["pip3", "install"]:
        raise GateError("pytest installation instruction is outside the approved pip3 form")
    pip_args = pip_tokens[2:]
    pip_packages = [token for token in pip_args if not token.startswith("-")]
    pip_options = [token for token in pip_args if token.startswith("-")]
    if (pip_packages not in (["pytest"], ["pytest==8.4.1"])
            or any(option != "--no-cache-dir" for option in pip_options)):
        raise GateError("removing the Dockerfile pytest step would also remove an unbound dependency")
    removed_pip_steps = [matched_text.strip()]
    # The pinned pytest wheel tree is mounted read-only at runtime, so the task
    # image must not download or install a second, unbound pytest distribution.
    text = text.replace(replacement_span, "true", 1)
    if "pip3 install" in text and "pytest" in text:
        raise GateError("derived Dockerfile still installs pytest during image build")
    label = (
        f'LABEL org.rlsd.task133.task-id="{config["task_id"]}"\n'
        f'LABEL org.rlsd.task133.source-tree-sha256="{config["source"]["tree_sha256"]}"\n'
        'LABEL org.rlsd.task133.recipe-contract="pinned-ubuntu22-offline-pytest-v1"\n'
    )
    insertion = f"FROM {BASE_REFERENCE}\n"
    text = text.replace(insertion, insertion + label, 1)
    recipe = {
        "schema": "TASK133_DERIVED_DOCKER_RECIPE_V1",
        "frozen_dockerfile_sha256": config["source"]["files"]["environment/Dockerfile"],
        "base_image": BASE_REFERENCE,
        "removed_buildkit_cache_mounts": config["task_id"] == "task_000000_77c55706",
        "pytest_install_steps_replaced": removed_pip_steps,
        "pytest_runtime": "read-only Task132 pinned dependency bundle, mounted at runtime",
        "derived_recipe_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "apt_packages": "frozen Dockerfile package list; actual apt resolutions recorded after build",
        "network": "network available to frozen apt dependencies during build only; runtime uses network=none",
    }
    return text, recipe


def build_image(config: dict[str, Any], attempt_root: Path, code_commit: str) -> dict[str, Any]:
    before = verify_resource_gates(before_build=True)
    source_root = Path(config["source"]["root"])
    recipe_text, recipe = derive_build_recipe(config, source_root)
    build_context = attempt_root / "build_context"
    build_context.mkdir(mode=0o700)
    dockerfile = build_context / "Dockerfile"
    write_exclusive_bytes(dockerfile, recipe_text.encode("utf-8"), 0o600)
    context_files = sorted(path.relative_to(build_context).as_posix() for path in build_context.rglob("*") if path.is_file())
    if context_files != ["Dockerfile"]:
        raise GateError("Task133 Docker build context contains files other than the derived Dockerfile")
    tag = f"rlsd-task133/{task_suffix(config)}:{recipe['derived_recipe_sha256'][:12]}"
    exists = subprocess.run(
        ["docker", "image", "inspect", tag], stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, check=False,
    )
    if exists.returncode not in {0, 1}:
        raise GateError("cannot establish that the Task133 image tag is unused")
    root = Path(before["docker_root"])
    if exists.returncode == 0:
        observed = core.docker_output([
            "docker", "image", "inspect", tag, "--format",
            '{{.Id}}|{{.Os}}|{{.Architecture}}|{{.Size}}|{{index .Config.Labels "org.rlsd.task133.task-id"}}|{{index .Config.Labels "org.rlsd.task133.recipe-sha256"}}|{{index .Config.Labels "org.rlsd.task133.source-tree-sha256"}}',
        ]).split("|")
        if (len(observed) != 7 or observed[1:3] != ["linux", "amd64"]
                or observed[4] != config["task_id"]
                or observed[5] != recipe["derived_recipe_sha256"]
                or observed[6] != config["source"]["tree_sha256"]):
            raise GateError("existing Task133 tag does not match this exact task source and recipe")
        return {
            "schema": "TASK133_DOCKER_BUILD_RECEIPT_V1",
            "status": "IMAGE_REUSED_SAME_TASK133_RECIPE", "task_id": config["task_id"],
            "code_commit": code_commit, "tag": tag, "image_id": observed[0],
            "os": observed[1], "architecture": observed[2], "size_bytes": int(observed[3]),
            "recipe": recipe, "recipe_file_sha256": sha256_file(dockerfile),
            "build_context_files": context_files, "image_reused": True,
            "docker_root_free_before_bytes": before["docker_root_free_bytes"],
            "docker_root_free_after_bytes": core.free_space_bytes(root),
            "docker_root_growth_bytes": 0,
            "build_log_sha256": None, "disk_log_sha256": None,
            "no_pull": True, "build_network": "not used for exact Task133 recipe reuse",
        }
    log_path = attempt_root / "docker-build.log"
    disk_path = attempt_root / "docker-build-disk.tsv"
    command = [
        "docker", "build", "--progress=plain", "--pull=false", "--network=default",
        "--tag", tag,
        "--label", f"{DOCKER_LABEL_KEY}={config['task_id']}",
        "--label", f"org.rlsd.task133.recipe-sha256={recipe['derived_recipe_sha256']}",
        "--label", f"org.rlsd.task133.source-tree-sha256={config['source']['tree_sha256']}",
        "--file", str(dockerfile), str(build_context),
    ]
    baseline_free = before["docker_root_free_bytes"]
    with log_path.open("xb") as log, disk_path.open("x", encoding="utf-8") as disk_log:
        disk_log.write("utc\tfree_bytes\tgrowth_bytes\tstate\n")
        disk_log.flush(); os.fsync(disk_log.fileno())
        child = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True, close_fds=True, env=core.minimal_env(),
        )
        started = time.monotonic()
        stop_reason = None
        try:
            while child.poll() is None:
                free = core.free_space_bytes(root)
                growth = baseline_free - free
                elapsed = time.monotonic() - started
                if free <= MIN_DOCKER_FREE:
                    stop_reason = "40-GiB hard floor"
                elif growth >= BUILD_GROWTH_STOP:
                    stop_reason = "2.25-GiB build growth stop"
                elif elapsed >= BUILD_TIMEOUT:
                    stop_reason = "build timeout"
                disk_log.write(f"{utc_now()}\t{free}\t{growth}\t{stop_reason or 'building'}\n")
                disk_log.flush()
                if stop_reason:
                    os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait(timeout=15)
                    break
                time.sleep(2)
        except BaseException:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait(timeout=10)
            raise
        returncode = child.wait()
        after_build = core.free_space_bytes(root)
        disk_log.write(f"{utc_now()}\t{after_build}\t{baseline_free-after_build}\tfinal:rc={returncode};stop={stop_reason or 'none'}\n")
        disk_log.flush(); os.fsync(disk_log.fileno()); log.flush(); os.fsync(log.fileno())
    if stop_reason:
        raise GateError(f"Task133 build stopped by resource gate: {stop_reason}")
    if returncode != 0:
        raise GateError("Task133 Docker build failed; inspect the controlled server-side build log")
    if baseline_free - after_build >= BUILD_GROWTH_STOP or after_build <= MIN_DOCKER_FREE:
        raise GateError("Task133 post-build Docker root resource gate failed")
    raw = core.docker_output([
        "docker", "image", "inspect", tag, "--format",
        '{{.Id}}|{{.Os}}|{{.Architecture}}|{{.Size}}|{{index .Config.Labels "org.rlsd.task133.task-id"}}|{{index .Config.Labels "org.rlsd.task133.recipe-sha256"}}|{{index .Config.Labels "org.rlsd.task133.source-tree-sha256"}}',
    ])
    parts = raw.split("|")
    if len(parts) != 7 or parts[1:3] != ["linux", "amd64"]:
        raise GateError("built Task133 image identity could not be verified")
    if (parts[4] != config["task_id"] or parts[5] != recipe["derived_recipe_sha256"]
            or parts[6] != config["source"]["tree_sha256"]):
        raise GateError("built image labels do not match the Task133 source/recipe")
    apt_log = log_path.read_text(encoding="utf-8", errors="replace")
    apt_versions = sorted(set(re.findall(r"(?m)^#?[0-9]+ [0-9.]+ (?:[0-9]+\.[0-9]+)?\s+([a-zA-Z0-9.+:-]+)=([^\s]+)", apt_log)))
    return {
        "schema": "TASK133_DOCKER_BUILD_RECEIPT_V1", "status": "IMAGE_BUILT",
        "task_id": config["task_id"], "code_commit": code_commit, "tag": tag, "image_id": parts[0],
        "os": parts[1], "architecture": parts[2], "size_bytes": int(parts[3]),
        "recipe": recipe, "recipe_file_sha256": sha256_file(dockerfile),
        "build_context_files": context_files, "docker_root_free_before_bytes": baseline_free,
        "docker_root_free_after_bytes": after_build,
        "docker_root_growth_bytes": baseline_free - after_build,
        "minimum_docker_root_free_bytes": min(
            int(line.split("\t")[1]) for line in disk_path.read_text(encoding="utf-8").splitlines()[1:]
            if len(line.split("\t")) >= 2 and line.split("\t")[1].isdigit()
        ),
        "image_reused": False,
        "build_log_sha256": sha256_file(log_path), "disk_log_sha256": sha256_file(disk_path),
        "apt_version_lines_observed": apt_versions,
        "apt_resolution_reproducibility": "actual apt results recorded; repository state is not globally pinned",
        "no_pull": True, "build_network": "default for frozen apt dependencies only",
    }


def verify_image(config: dict[str, Any], build: dict[str, Any]) -> dict[str, Any]:
    raw = core.docker_output([
        "docker", "image", "inspect", build["image_id"], "--format",
        '{{.Id}}|{{.Os}}|{{.Architecture}}|{{.Size}}|{{index .Config.Labels "org.rlsd.task133.task-id"}}|{{index .Config.Labels "org.rlsd.task133.recipe-sha256"}}|{{index .Config.Labels "org.rlsd.task133.source-tree-sha256"}}',
    ])
    parts = raw.split("|")
    expected = (build["image_id"], "linux", "amd64", config["task_id"],
                build["recipe"]["derived_recipe_sha256"], config["source"]["tree_sha256"])
    if len(parts) != 7 or (parts[0], parts[1], parts[2], parts[4], parts[5], parts[6]) != expected:
        raise GateError("Task133 Docker image identity/labels changed")
    return {"image_id": parts[0], "os": parts[1], "architecture": parts[2],
            "size_bytes": int(parts[3]), "task_id_label": parts[4],
            "recipe_sha256_label": parts[5], "source_tree_sha256_label": parts[6]}


def copy_tree_file(source: Path, target: Path, mode: int = 0o444) -> None:
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with source.open("rb") as source_stream, target.open("xb") as target_stream:
        shutil.copyfileobj(source_stream, target_stream)
        target_stream.flush()
        os.fsync(target_stream.fileno())
    os.chmod(target, mode)


def tree_manifest(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): sha256_file(path)
        for path in sorted(root.rglob("*")) if path.is_file()
    }


def manifest_text(files: dict[str, str]) -> str:
    return "".join(f"{digest}  {name}\n" for name, digest in sorted(files.items()))


def stage_task_bundle(config: dict[str, Any], attempt_root: Path) -> dict[str, Any]:
    source_root = Path(config["source"]["root"])
    bundle_root = attempt_root / "runtime_bundle"
    tests_root = attempt_root / "task_tests"
    reference_root = attempt_root / "reference_bundle"
    for path in (bundle_root, tests_root, reference_root):
        path.mkdir(mode=0o700)
    runtime_sources = {
        "task133_contract.py": Path(__file__).with_name("task133_contract.py"),
        "task133_container_phase.py": Path(__file__).with_name("task133_container_phase.py"),
        "task133_verifier_adapter.py": Path(__file__).with_name("task133_verifier_adapter.py"),
        "task133_assembly_probe.py": Path(__file__).with_name("task133_assembly_probe.py"),
        "task132_verifier_contract.py": REPO_ROOT / "handoff/task132/runtime/task132_verifier_contract.py",
        "task133_pytest_compat_lock.json": PYTEST_COMPAT_LOCK,
        "task_config.json": config_path_for_task(config["task_id"]),
        "test_initial_state.py": source_root / config["initial_state"]["path"],
    }
    for name, source in runtime_sources.items():
        copy_tree_file(source, bundle_root / name)
    compat = extract_pytest_compat_bundle(attempt_root)
    copy_tree_file(source_root / config["verifier"]["path"], tests_root / "test_final_state.py")
    copy_tree_file(source_root / config["reference"]["path"], reference_root / "solve.sh", 0o600)
    observed = {
        "runtime_files": tree_manifest(bundle_root),
        "test_files": tree_manifest(tests_root),
        "reference_files": tree_manifest(reference_root),
    }
    if observed["test_files"] != {"test_final_state.py": config["verifier"]["sha256"]}:
        raise GateError("staged Task133 frozen verifier file identity mismatch")
    if observed["reference_files"] != {"solve.sh": config["reference"]["sha256"]}:
        raise GateError("staged Task133 Reference file identity mismatch")
    if observed["runtime_files"].get("test_initial_state.py") != config["initial_state"]["sha256"]:
        raise GateError("staged Task133 initial-state test identity mismatch")
    manifest = manifest_text(observed["runtime_files"])
    manifest_path = bundle_root / "TASK133_RUNTIME_BUNDLE_SHA256SUMS.txt"
    write_exclusive_bytes(manifest_path, manifest.encode("ascii"), 0o444)
    observed["runtime_manifest_sha256"] = sha256_file(manifest_path)
    observed["runtime_bundle_tree_sha256"] = core.source_tree_sha256(bundle_root)
    observed["test_bundle_tree_sha256"] = core.source_tree_sha256(tests_root)
    observed["reference_bundle_tree_sha256"] = core.source_tree_sha256(reference_root)
    observed["runtime_files"] = tree_manifest(bundle_root)
    return {
        "schema": "TASK133_STAGED_INPUT_IDENTITY_V1",
        "paths": {"runtime": str(bundle_root), "tests": str(tests_root),
                  "reference": str(reference_root), "pytest_compat": compat["path"]},
        **observed,
        "pytest_compat_files": compat["files"],
        "pytest_compat_tree_sha256": compat["tree_sha256"],
        "pytest_compat_manifest_sha256": compat["manifest_sha256"],
        "pytest_compat_wheel_lock_sha256": compat["wheel_lock_sha256"],
        "pytest_compat_distributions": compat["distributions"],
    }


def verify_pytest_dependency_bundle() -> dict[str, Any]:
    manifest_path = TASK132_PYTEST_DEPS / "TASK132_PYTEST_DEPS.json"
    if not manifest_path.is_file():
        raise GateError("fixed Task132 pytest dependency bundle is absent")
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_dists = {name: version for name, version in PYTEST_DISTRIBUTIONS.items()}
    if payload.get("schema") != "TASK132_PYTEST_DEPS_V1" or payload.get("distributions") != expected_dists:
        raise GateError("fixed Task132 pytest dependency manifest differs from pinned versions")
    observed_files = sorted(
        path.relative_to(TASK132_PYTEST_DEPS).as_posix()
        for path in TASK132_PYTEST_DEPS.rglob("*") if path.is_file()
        and path.name != "TASK132_PYTEST_DEPS.json"
    )
    if payload.get("files") != observed_files or payload.get("file_count") != len(observed_files):
        raise GateError("fixed Task132 pytest dependency manifest file inventory mismatch")
    digest = core.source_tree_sha256(TASK132_PYTEST_DEPS)
    if digest != EXPECTED_PYTEST_TREE_SHA256:
        raise GateError("fixed Task132 pytest dependency tree SHA256 mismatch")
    compat_lock = read_pytest_compat_lock()
    return {
        "path": str(TASK132_PYTEST_DEPS), "tree_sha256": digest,
        "file_count": len(observed_files), "distributions": payload["distributions"],
        "source_python": payload.get("source_python"), "network_downloads": payload.get("network_downloads"),
        "compatibility_lock_sha256": sha256_file(PYTEST_COMPAT_LOCK),
        "compatibility_wheels": [
            {key: entry[key] for key in ("distribution", "version", "filename", "sha256", "size_bytes")}
            for entry in compat_lock["wheels"]
        ],
    }


def read_pytest_compat_lock() -> dict[str, Any]:
    if not PYTEST_COMPAT_LOCK.is_file():
        raise GateError("Task133 pinned pytest compatibility lock is absent")
    try:
        lock = json.loads(PYTEST_COMPAT_LOCK.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GateError("Task133 pytest compatibility lock is unreadable") from exc
    if (lock.get("schema") != "TASK133_PYTEST_COMPAT_WHEELS_V1"
            or lock.get("runtime_python") != "3.10.x"
            or lock.get("network_at_runtime") != "none"
            or not isinstance(lock.get("wheels"), list)):
        raise GateError("Task133 pytest compatibility lock contract mismatch")
    observed: dict[str, str] = {}
    for entry in lock["wheels"]:
        if not isinstance(entry, dict):
            raise GateError("Task133 pytest compatibility wheel entry is malformed")
        name = entry.get("distribution")
        if name in observed or name not in PYTEST_COMPAT_DISTRIBUTIONS:
            raise GateError("Task133 pytest compatibility wheel set is unexpected")
        if (entry.get("version") != PYTEST_COMPAT_DISTRIBUTIONS[name]
                or not str(entry.get("url", "")).startswith("https://files.pythonhosted.org/")
                or not re.fullmatch(r"[0-9a-f]{64}", str(entry.get("sha256", "")))):
            raise GateError("Task133 pytest compatibility wheel metadata is not pinned")
        wheel_path = PYTEST_COMPAT_WHEEL_DIR / entry["filename"]
        if (not wheel_path.is_file() or wheel_path.stat().st_size != entry.get("size_bytes")
                or sha256_file(wheel_path) != entry["sha256"]):
            raise GateError("Task133 pytest compatibility wheel identity mismatch")
        try:
            with zipfile.ZipFile(wheel_path) as archive:
                metadata_names = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
                if len(metadata_names) != 1:
                    raise GateError("Task133 wheel must contain one distribution metadata file")
                metadata = BytesParser(policy=email_policy_default).parsebytes(archive.read(metadata_names[0]))
        except (OSError, zipfile.BadZipFile, KeyError) as exc:
            raise GateError("Task133 pytest compatibility wheel is unreadable") from exc
        requirements = metadata.get_all("Requires-Dist") or []
        normalized_metadata_name = re.sub(r"[-_.]+", "-", metadata.get("Name", "")).lower()
        if (normalized_metadata_name != name.lower()
                or metadata.get("Version") != entry["version"]
                or requirements != entry.get("requires_dist", [])):
            raise GateError("Task133 wheel metadata differs from the frozen compatibility lock")
        observed[name] = entry["version"]
    if observed != PYTEST_COMPAT_DISTRIBUTIONS:
        raise GateError("Task133 pytest compatibility lock is missing a required wheel")
    return lock


def extract_pytest_compat_bundle(attempt_root: Path) -> dict[str, Any]:
    lock = read_pytest_compat_lock()
    compat_root = attempt_root / "pytest_compat"
    compat_root.mkdir(mode=0o700)
    for entry in lock["wheels"]:
        wheel_path = PYTEST_COMPAT_WHEEL_DIR / entry["filename"]
        with zipfile.ZipFile(wheel_path) as archive:
            for member in archive.infolist():
                member_path = PurePosixPath(member.filename)
                if (member_path.is_absolute() or ".." in member_path.parts
                        or "\\" in member.filename or not member_path.parts):
                    raise GateError("Task133 wheel contains an unsafe archive path")
                destination = compat_root.joinpath(*member_path.parts)
                if member.is_dir():
                    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
                    continue
                file_type = stat.S_IFMT(member.external_attr >> 16)
                if file_type not in {0, stat.S_IFREG}:
                    raise GateError("Task133 pure-Python wheel contains a non-regular file")
                destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with archive.open(member) as source, destination.open("xb") as target:
                    shutil.copyfileobj(source, target)
                    target.flush()
                    os.fsync(target.fileno())
                os.chmod(destination, 0o444)
    files = tree_manifest(compat_root)
    manifest_path = compat_root / "TASK133_PYTEST_COMPAT_SHA256SUMS.txt"
    write_exclusive_bytes(manifest_path, manifest_text(files).encode("ascii"), 0o444)
    files = tree_manifest(compat_root)
    for directory in sorted(
        (path for path in compat_root.rglob("*") if path.is_dir()),
        key=lambda path: len(path.parts), reverse=True,
    ):
        os.chmod(directory, 0o555)
    os.chmod(compat_root, 0o555)
    return {
        "path": str(compat_root), "files": files,
        "tree_sha256": core.source_tree_sha256(compat_root),
        "manifest_sha256": sha256_file(manifest_path),
        "wheel_lock_sha256": sha256_file(PYTEST_COMPAT_LOCK),
        "distributions": PYTEST_COMPAT_DISTRIBUTIONS.copy(),
    }


def container_mount_args(
    runtime: Path, tests: Path, deps: Path, compat: Path, evidence: Path, logs: Path,
    reference: Path | None = None,
) -> list[str]:
    for path in (runtime, tests, deps, compat, evidence, logs):
        if not path.exists():
            raise GateError("Task133 production Docker mount source is absent")
    args = [
        "--mount", f"type=bind,src={runtime.resolve()},dst=/task133,readonly",
        "--mount", f"type=bind,src={tests.resolve()},dst=/tests,readonly",
        "--mount", f"type=bind,src={deps.resolve()},dst=/task133-deps,readonly",
        "--mount", f"type=bind,src={compat.resolve()},dst=/task133-pytest-compat,readonly",
        "--mount", f"type=bind,src={evidence.resolve()},dst=/evidence",
        "--mount", f"type=bind,src={logs.resolve()},dst=/logs",
        "--workdir", "/home/user",
    ]
    if reference is not None:
        if not reference.is_dir():
            raise GateError("Task133 Reference bundle is missing")
        args.extend([
            "--mount", f"type=bind,src={reference.resolve()},dst=/task133-reference,readonly",
        ])
    return args


def container_command(
    *, config: dict[str, Any], image_id: str, runtime: Path, tests: Path,
    compat: Path, evidence: Path, logs: Path, phase: str, name: str, owner_label: str,
    reference: Path | None = None, probe: bool = False,
) -> list[str]:
    if phase not in {"probe", *PHASE_SEQUENCE}:
        raise GateError("unsupported Task133 Docker phase")
    args = [
        "docker", "run", "--rm", "--pull=never", "--name", name,
        "--label", f"{DOCKER_LABEL_KEY}={owner_label}",
        "--label", f"org.rlsd.task133.phase={phase}",
        "--label", f"org.rlsd.task133.task-id={config['task_id']}",
        "--cpus=1", "--memory=2g", "--pids-limit=256", "--network=none",
        "--cap-drop=ALL", "--cap-add=DAC_OVERRIDE",
        "--security-opt=no-new-privileges",
        "--env", "CUDA_VISIBLE_DEVICES=", "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--env", "PYTHONPATH=/task133-pytest-compat:/task133-deps:/task133", "--env", "PYTHONNOUSERSITE=1",
        "--env", "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1", "--env", "NO_COLOR=1",
    ]
    args.extend(container_mount_args(runtime, tests, TASK132_PYTEST_DEPS, compat, evidence, logs, reference))
    if probe:
        args.extend(["--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m"])
        entry, command = "/bin/bash", ["-lc", "exec python3 -S /task133/task133_assembly_probe.py"]
    else:
        entry, command = "/bin/bash", [f"/task133/task133_container_phase.py", phase]
        command = ["-c", f"exec python3 -S {shlex.quote('/task133/task133_container_phase.py')} {shlex.quote(phase)}"]
    return args + ["--entrypoint", entry, image_id] + command


def validate_docker_environment() -> dict[str, Any]:
    python_version = sys.version.split()[0]
    if python_version != "3.12.14":
        raise GateError("Task133 fixed server Python must be 3.12.14")
    deps = verify_pytest_dependency_bundle()
    resource = verify_resource_gates()
    try:
        from importlib import metadata
        host_dists = {name: metadata.version(name) for name in PYTEST_DISTRIBUTIONS}
    except Exception as exc:
        raise GateError("cannot inspect fixed host Python pytest distributions") from exc
    if host_dists != PYTEST_DISTRIBUTIONS:
        raise GateError("fixed server Python pytest versions differ from Task133 lock")
    return {"python_version": python_version, "host_pytest_distributions": host_dists,
            "pytest_dependency_bundle": deps, "resources": resource}


def run_fixed_server_regressions(attempt_root: Path) -> dict[str, Any]:
    suites = [
        REPO_ROOT / f"handoff/task{number}/tests" for number in range(126, 133)
    ]
    log_path = attempt_root / "fixed-server-regressions.log"
    returns: list[int] = []
    with log_path.open("xb") as log:
        for suite in suites:
            if not suite.is_dir():
                raise GateError(f"fixed-server regression suite is missing: task{suite.parent.parent.name}")
            result = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", str(suite), "-p", "test*.py", "-v"],
                cwd=REPO_ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                timeout=900, check=False, env=core.minimal_env(),
            )
            returns.append(result.returncode)
            if result.returncode:
                break
        log.flush(); os.fsync(log.fileno())
    if len(returns) != len(suites) or any(returns):
        raise GateError("Task133 fixed-server CPU regression failed; see controlled server log")
    return {
        "status": "PASS", "python_executable": sys.executable,
        "python_version": sys.version.split()[0], "suite_count": len(suites),
        "suite_paths": [path.relative_to(REPO_ROOT).as_posix() for path in suites],
        "returncodes": returns, "log_sha256": sha256_file(log_path),
    }


def host_runtime_identity() -> dict[str, Any]:
    files = {
        "task133_runner.py": Path(__file__),
        "task133_contract.py": Path(__file__).with_name("task133_contract.py"),
        "task133_container_phase.py": Path(__file__).with_name("task133_container_phase.py"),
        "task133_verifier_adapter.py": Path(__file__).with_name("task133_verifier_adapter.py"),
        "task133_assembly_probe.py": Path(__file__).with_name("task133_assembly_probe.py"),
        "task132_verifier_contract.py": REPO_ROOT / "handoff/task132/runtime/task132_verifier_contract.py",
        "task133_pytest_compat_lock.json": PYTEST_COMPAT_LOCK,
        "exceptiongroup-1.3.1-py3-none-any.whl": PYTEST_COMPAT_WHEEL_DIR / "exceptiongroup-1.3.1-py3-none-any.whl",
        "typing_extensions-4.15.0-py3-none-any.whl": PYTEST_COMPAT_WHEEL_DIR / "typing_extensions-4.15.0-py3-none-any.whl",
        "task130_runner.py": TASK130_RUNTIME / "task130_runner.py",
    }
    return {
        "files": {name: sha256_file(path) for name, path in sorted(files.items())},
        "identity_sha256": canonical_sha256({name: sha256_file(path) for name, path in sorted(files.items())}),
    }


def docker_name(config: dict[str, Any], owner_label: str, suffix: str) -> str:
    compact = re.sub(r"[^a-z0-9-]", "-", suffix.lower())
    name = f"task133-{task_suffix(config)}-{owner_label[-8:]}-{compact}"
    if len(name) > 127:
        raise GateError("Task133 container name exceeds Docker limit")
    existing = subprocess.run(
        ["docker", "ps", "-aq", "--filter", f"name=^{name}$"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        stdin=subprocess.DEVNULL, check=False,
    )
    if existing.returncode != 0:
        raise GateError("cannot verify Task133 container name is unused")
    if existing.stdout.strip():
        raise GateError("Task133 container name collision; refusing reuse")
    return name


def prepare_attempt(config_path: Path, code_commit: str) -> dict[str, Any]:
    core.verify_git_identity(REPO_ROOT, code_commit)
    config = load_config(config_path)
    source = verify_source(config)
    runtime = validate_docker_environment()
    state_root = task_state_root(config)
    run_root = task_run_root(config)
    if run_root.exists():
        raise GateError("Task133 formal run root already exists; refusing reuse")
    attempt = attempt_id(code_commit)
    attempt_root = state_root / "preflight" / attempt
    attempt_root.mkdir(mode=0o700, parents=True)
    regressions = run_fixed_server_regressions(attempt_root)
    build = build_image(config, attempt_root, code_commit)
    image = verify_image(config, build)
    staged = stage_task_bundle(config, attempt_root)
    core.verify_git_identity(REPO_ROOT, code_commit)
    config_sha = sha256_file(config_path)
    record = {
        "schema": "TASK133_PREFLIGHT_V1", "status": "TASK133_PREFLIGHT_PASS",
        "created_at_utc": utc_now(), "attempt_id": attempt,
        "task_id": config["task_id"], "task_index": config["ordered_index"],
        "task_role": config["task133_role"], "code_commit": code_commit,
        "config_path": str(config_path.resolve()), "config_sha256": config_sha,
        "task_source": source, "reference_scope": verify_reference_scope(
            Path(config["source"]["root"]) / config["reference"]["path"], config
        ),
        "fixed_server_regressions": regressions,
        "runtime_environment": runtime,
        "build": build, "image": image, "staged_inputs": staged,
        "host_runtime_identity": host_runtime_identity(),
        "formal_paths": {"run_root": str(run_root), "claim_absent": True,
                         "run_started_absent": True},
        "scope": {"claim_created": False, "run_started_created": False,
                  "task_tests_executed": False, "reference_executed": False,
                  "verifier_executed": False, "model": False, "gpu": False,
                  "official_evaluation": False},
        "research_boundary": config["leakage_boundary"],
    }
    path = attempt_root / "TASK133_PREFLIGHT.json"
    write_exclusive_json(path, record)
    record["receipt_path"] = str(path)
    record["receipt_sha256"] = sha256_file(path)
    return record


def validate_preflight(path: Path, code_commit: str) -> dict[str, Any]:
    if not path.is_file():
        raise GateError("Task133 preflight receipt is missing")
    record = json.loads(path.read_text(encoding="utf-8"))
    if (record.get("schema") != "TASK133_PREFLIGHT_V1"
            or record.get("status") != "TASK133_PREFLIGHT_PASS"
            or record.get("code_commit") != code_commit):
        raise GateError("Task133 preflight identity/status mismatch")
    core.verify_git_identity(REPO_ROOT, code_commit)
    config = load_config(Path(record["config_path"]))
    if sha256_file(Path(record["config_path"])) != record.get("config_sha256"):
        raise GateError("Task133 per-task config changed since preflight")
    if verify_source(config) != record.get("task_source"):
        raise GateError("Task133 frozen source tree changed since preflight")
    if host_runtime_identity() != record.get("host_runtime_identity"):
        raise GateError("Task133 host runtime identity changed since preflight")
    if verify_image(config, record["build"]) != record.get("image"):
        raise GateError("Task133 task image changed since preflight")
    if tree_manifest(Path(record["staged_inputs"]["paths"]["tests"])) != record["staged_inputs"]["test_files"]:
        raise GateError("Task133 staged test files changed since preflight")
    runtime_path = Path(record["staged_inputs"]["paths"]["runtime"])
    current_runtime = tree_manifest(runtime_path)
    if current_runtime != record["staged_inputs"]["runtime_files"]:
        raise GateError("Task133 staged runtime files changed since preflight")
    reference_path = Path(record["staged_inputs"]["paths"]["reference"])
    if tree_manifest(reference_path) != record["staged_inputs"]["reference_files"]:
        raise GateError("Task133 staged Reference changed since preflight")
    compat_path = Path(record["staged_inputs"]["paths"]["pytest_compat"])
    if (tree_manifest(compat_path) != record["staged_inputs"].get("pytest_compat_files")
            or core.source_tree_sha256(compat_path) != record["staged_inputs"].get("pytest_compat_tree_sha256")
            or sha256_file(compat_path / "TASK133_PYTEST_COMPAT_SHA256SUMS.txt")
            != record["staged_inputs"].get("pytest_compat_manifest_sha256")
            or record["staged_inputs"].get("pytest_compat_wheel_lock_sha256")
            != sha256_file(PYTEST_COMPAT_LOCK)):
        raise GateError("Task133 staged pytest compatibility overlay changed since preflight")
    return record | {"receipt_sha256": sha256_file(path), "config": config}


def run_probe(preflight_path: Path, code_commit: str) -> dict[str, Any]:
    preflight = validate_preflight(preflight_path, code_commit)
    config = preflight["config"]
    attempt_root = preflight_path.parent / "docker_probe"
    attempt_root.mkdir(mode=0o700)
    evidence, logs = attempt_root / "evidence", attempt_root / "logs"
    evidence.mkdir(mode=0o700); logs.mkdir(mode=0o700)
    owner_label = f"task133-{task_suffix(config)}-{preflight['attempt_id']}"
    name = docker_name(config, owner_label, "assembly-probe")
    paths = preflight["staged_inputs"]["paths"]
    command = container_command(
        config=config, image_id=preflight["image"]["image_id"],
        runtime=Path(paths["runtime"]), tests=Path(paths["tests"]),
        compat=Path(paths["pytest_compat"]),
        evidence=evidence, logs=logs, phase="probe", name=name,
        owner_label=owner_label, reference=Path(paths["reference"]), probe=True,
    )
    docker_root = Path(preflight["runtime_environment"]["resources"]["docker_root"])
    baseline = core.free_space_bytes(docker_root)
    if baseline <= WARN_DOCKER_FREE:
        raise GateError("Docker root is at/below the 44 GiB probe recheck floor")
    result = core.run_container_once(
        command, phase="probe", log_path=logs / "docker-probe.log", docker_root=docker_root,
        baseline_free=baseline, timeout_seconds=PROBE_TIMEOUT,
        disk_log_path=logs / "docker-probe-disk.tsv", container_name=name,
        owner_label_key=DOCKER_LABEL_KEY, owner_label_value=owner_label,
    )
    probe_output = None
    for line in reversed((logs / "docker-probe.log").read_text(encoding="utf-8", errors="replace").splitlines()):
        try:
            candidate = json.loads(line)
        except json.JSONDecodeError:
            continue
        if candidate.get("schema") == "TASK133_REAL_DOCKER_ASSEMBLY_PROBE_V1":
            probe_output = candidate
            break
    if (result["returncode"] != 0 or result["stop_reason"] is not None
            or not isinstance(probe_output, dict) or probe_output.get("status") != "PASS"):
        raise GateError("Task133 actual Docker assembly probe failed")
    leftovers = core.docker_output(["docker", "ps", "-aq", "--filter", f"label={DOCKER_LABEL_KEY}={owner_label}"])
    if leftovers:
        raise GateError("Task133 assembly probe left an owned container")
    receipt = {
        "schema": "TASK133_REAL_DOCKER_PROBE_RECEIPT_V1",
        "status": "TASK133_DOCKER_ASSEMBLY_PROBE_PASS",
        "task_id": config["task_id"], "code_commit": code_commit,
        "preflight_sha256": preflight["receipt_sha256"],
        "host_runtime_identity": preflight["host_runtime_identity"],
        "staged_inputs": preflight["staged_inputs"], "image": preflight["image"],
        "container_name": name, "container_removed": True,
        "docker_result": result, "probe_output": probe_output,
        "claim_created": False, "run_started_created": False,
        "task_tests_collected": False, "task_tests_executed": False,
        "reference_executed": False, "verifier_executed": False,
        "reward_written": False, "model": False, "gpu": False, "network": "none",
    }
    path = attempt_root / "TASK133_DOCKER_PROBE.json"
    write_exclusive_json(path, receipt)
    return receipt | {"receipt_path": str(path), "receipt_sha256": sha256_file(path)}


def validate_probe(path: Path, preflight_path: Path, code_commit: str) -> dict[str, Any]:
    record = json.loads(path.read_text(encoding="utf-8"))
    preflight = validate_preflight(preflight_path, code_commit)
    if (record.get("schema") != "TASK133_REAL_DOCKER_PROBE_RECEIPT_V1"
            or record.get("status") != "TASK133_DOCKER_ASSEMBLY_PROBE_PASS"
            or record.get("code_commit") != code_commit
            or record.get("preflight_sha256") != preflight["receipt_sha256"]
            or record.get("host_runtime_identity") != preflight["host_runtime_identity"]
            or record.get("staged_inputs") != preflight["staged_inputs"]
            or record.get("image") != preflight["image"]):
        raise GateError("Task133 Docker probe is not bound to the current preflight/runtime")
    output = record.get("probe_output", {})
    expected_runtime = preflight["staged_inputs"]["runtime_files"]
    expected_inputs = {
        "test_final_state.py": preflight["config"]["verifier"]["sha256"],
        "test_initial_state.py": preflight["config"]["initial_state"]["sha256"],
        "solve.sh": preflight["config"]["reference"]["sha256"],
    }
    observed_inputs = {
        name: value.get("sha256") for name, value in output.get("frozen_input_sha256", {}).items()
    }
    if (output.get("task_tests_executed") is not False
            or output.get("reference_executed") is not False
            or output.get("verifier_executed") is not False
            or output.get("formal_claim_created") is not False
            or output.get("container_capabilities") != {
                "CapInh": "0000000000000000", "CapPrm": "0000000000000002",
                "CapEff": "0000000000000002", "CapBnd": "0000000000000002",
                "CapAmb": "0000000000000000", "NoNewPrivs": "1",
            }
            or output.get("runtime_file_sha256") != expected_runtime
            or output.get("runtime_manifest_sha256") != preflight["staged_inputs"]["runtime_manifest_sha256"]
            or output.get("pytest_compatibility_overlay", {}).get("files")
            != preflight["staged_inputs"].get("pytest_compat_files")
            or output.get("pytest_compatibility_overlay", {}).get("manifest_sha256")
            != preflight["staged_inputs"].get("pytest_compat_manifest_sha256")
            or output.get("pytest_compatibility_overlay", {}).get("distributions")
            != PYTEST_COMPAT_DISTRIBUTIONS
            or output.get("pytest_compatibility_overlay", {}).get("imports")
            != ["exceptiongroup", "typing_extensions"]
            or not str(output.get("container_python", "")).startswith(
                preflight["config"]["build"]["container_python_version_prefix"]
            )
            or output.get("pytest") != PYTEST_DISTRIBUTIONS["pytest"]
            or observed_inputs != expected_inputs
            or record.get("container_removed") is not True):
        raise GateError("Task133 Docker probe exceeded its read-only boundary")
    return record | {"receipt_sha256": sha256_file(path), "preflight": preflight}


def require_file(path: Path, description: str) -> None:
    if not path.is_file():
        raise GateError(f"Task133 phase evidence is missing: {description}")


def validate_verifier_evidence(
    config: dict[str, Any], evidence: Path, logs: Path, phase: str,
) -> dict[str, Any]:
    result_path = evidence / "verifier_adapter_result.json"
    xml_path = evidence / "verifier.junit.xml"
    stdout_path = evidence / "verifier.stdout.txt"
    stderr_path = evidence / "verifier.stderr.txt"
    rc_path = evidence / "pytest.returncode.txt"
    reward_path = logs / "verifier" / "reward.txt"
    adapter_stdout_path = evidence / "verifier_adapter.stdout.txt"
    adapter_stderr_path = evidence / "verifier_adapter.stderr.txt"
    adapter_rc_path = evidence / "verifier_script.returncode.txt"
    for path, label in (
        (result_path, "adapter result"), (xml_path, "JUnit XML"),
        (stdout_path, "pytest stdout"), (stderr_path, "pytest stderr"),
        (rc_path, "pytest exit code"), (reward_path, "reward"),
        (adapter_stdout_path, "adapter stdout"), (adapter_stderr_path, "adapter stderr"),
        (adapter_rc_path, "adapter process exit code"),
    ):
        require_file(path, label)
    receipt = json.loads(result_path.read_text(encoding="utf-8"))
    expected_status, expected_reward = (
        ("VALID_NEGATIVE", "0") if phase == "pristine"
        else ("VALID_POSITIVE", "1")
    )
    expected_mode = "synthetic-e2e" if config.get("synthetic_only") is True else "production"
    if (receipt.get("schema") != "TASK133_VERIFIER_ADAPTER_RESULT_V1"
            or receipt.get("mode") != expected_mode or receipt.get("task_id") != config["task_id"]
            or receipt.get("phase") != phase or receipt.get("test_sha256") != config["verifier"]["sha256"]):
        raise GateError("Task133 adapter receipt identity mismatch")
    if (receipt.get("status") != expected_status or receipt.get("reward") != expected_reward
            or receipt.get("reward_written") is not True or receipt.get("timed_out") is not False):
        raise GateError("Task133 adapter receipt does not authorize the expected phase outcome")
    if adapter_rc_path.read_text(encoding="ascii").strip() != "0":
        raise GateError("Task133 verifier adapter process did not exit successfully")
    adapter_output = json.loads(adapter_stdout_path.read_text(encoding="utf-8"))
    if adapter_output != {"status": expected_status, "reward": expected_reward}:
        raise GateError("Task133 verifier adapter stdout disagrees with its structured receipt")
    if (sha256_file(xml_path) != receipt.get("junit_sha256")
            or sha256_file(stdout_path) != receipt.get("stdout_sha256")
            or sha256_file(stderr_path) != receipt.get("stderr_sha256")):
        raise GateError("Task133 pytest output identity does not match adapter receipt")
    raw_rc = rc_path.read_text(encoding="ascii").strip()
    if not raw_rc.isdecimal() or int(raw_rc) != receipt.get("pytest_returncode"):
        raise GateError("Task133 pytest exit code differs from the adapter receipt")
    parsed = classify_result(
        config=config, junit_xml=xml_path.read_text(encoding="utf-8"),
        returncode=int(raw_rc), stdout=stdout_path.read_text(encoding="utf-8", errors="replace"),
        phase=phase,
    )
    if parsed != receipt.get("classification"):
        raise GateError("Task133 host-side JUnit revalidation differs from adapter classification")
    if (parsed.get("status") != expected_status or parsed.get("reward") != expected_reward
            or reward_path.read_text(encoding="ascii").strip() != expected_reward):
        raise GateError("Task133 structured Verifier/reward result is inconsistent")
    return {
        "status": expected_status, "reward": expected_reward,
        "test_count": parsed["junit"]["tests"],
        "case_id_sha256": parsed["junit"]["case_id_sha256"],
        "junit_sha256": sha256_file(xml_path),
        "stdout_sha256": sha256_file(stdout_path),
        "stderr_sha256": sha256_file(stderr_path),
        "adapter_receipt_sha256": sha256_file(result_path),
        "reward_sha256": sha256_file(reward_path),
        "pytest_returncode": int(raw_rc),
        "failure_exception_types": sorted({item["exception_type"] for item in parsed["junit"]["failure_records"]}),
    }


def validate_phase_evidence(
    config: dict[str, Any], phase: str, result: dict[str, Any],
) -> dict[str, Any]:
    if (result.get("phase") != phase or result.get("returncode") != 0
            or result.get("stop_reason") is not None):
        raise GateError(f"Task133 Docker phase execution failed: {phase}")
    evidence, logs = Path(result["evidence_dir"]), Path(result["logs_dir"])
    snapshot_path = evidence / "initial_snapshot.json"
    require_file(snapshot_path, "initial state snapshot")
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    if (not isinstance(snapshot, dict)
            or snapshot.get("snapshot_schema") != "TASK133_HOME_TREE_SNAPSHOT_V1"
            or snapshot.get("normalization") != NORMALIZATION):
        raise GateError(f"Task133 snapshot contract mismatch: {phase}")
    if phase in {"pristine", "reference"}:
        initial_stdout = evidence / "initial_state.stdout.txt"
        initial_stderr = evidence / "initial_state.stderr.txt"
        initial_junit = evidence / "initial_state.junit.xml"
        initial_rc = evidence / "initial_state.returncode.txt"
        initial_validation_path = evidence / "initial_state.validation.json"
        for path, label in ((initial_stdout, "initial-state stdout"),
                            (initial_stderr, "initial-state stderr"),
                            (initial_junit, "initial-state JUnit"),
                            (initial_rc, "initial-state return code"),
                            (initial_validation_path, "initial-state validation")):
            require_file(path, label)
        rc_text = initial_rc.read_text(encoding="ascii").strip()
        if rc_text != "0":
            raise GateError(f"Task133 initial-state tests did not pass: {phase}")
        initial_validation = classify_initial_state(
            config=config, junit_xml=initial_junit.read_text(encoding="utf-8"),
            returncode=int(rc_text), stdout=initial_stdout.read_text(encoding="utf-8", errors="replace"),
        )
        if (initial_validation.get("status") != "INITIAL_STATE_PASS"
                or json.loads(initial_validation_path.read_text(encoding="utf-8")) != initial_validation):
            raise GateError(f"Task133 frozen initial-state test evidence is invalid: {phase}")
    if phase == "pristine":
        require_file(evidence / "verifier_script.returncode.txt", "Pristine adapter process return code")
        if (evidence / "verifier_script.returncode.txt").read_text(encoding="ascii").strip() != "0":
            raise GateError("Task133 Pristine adapter did not finish normally")
        verifier = validate_verifier_evidence(config, evidence, logs, phase)
        return {"status": core.PHASE_VALIDATION_STATUS[phase], "verifier": verifier,
                "snapshot": snapshot, "snapshot_file_sha256": sha256_file(snapshot_path),
                "initial_state_case_count": config["initial_state"]["expected_case_count"]}
    if phase == "reference":
        action_rc = evidence / "action.returncode.txt"
        action_sha = evidence / "action.sha256.txt"
        action_mode = evidence / "action.mode.txt"
        action_stdout = evidence / "action.stdout.txt"
        action_stderr = evidence / "action.stderr.txt"
        for path, label in ((action_rc, "Reference return code"), (action_sha, "Reference SHA"),
                            (action_mode, "Reference mode"), (action_stdout, "Reference stdout"),
                            (action_stderr, "Reference stderr")):
            require_file(path, label)
        if (action_rc.read_text(encoding="ascii").strip() != "0"
                or action_sha.read_text(encoding="ascii").strip() != config["reference"]["sha256"]
                or action_mode.read_text(encoding="ascii").strip() != config["reference"]["mode_octal"]):
            raise GateError("Task133 frozen Reference evidence is invalid")
        if (evidence / "verifier_script.returncode.txt").read_text(encoding="ascii").strip() != "0":
            raise GateError("Task133 Reference Verifier adapter did not finish normally")
        verifier = validate_verifier_evidence(config, evidence, logs, phase)
        return {"status": core.PHASE_VALIDATION_STATUS[phase], "verifier": verifier,
                "snapshot": snapshot, "snapshot_file_sha256": sha256_file(snapshot_path),
                "initial_state_case_count": config["initial_state"]["expected_case_count"],
                "action_returncode": 0, "action_sha256": config["reference"]["sha256"],
                "action_mode_octal": config["reference"]["mode_octal"],
                "action_stdout_sha256": sha256_file(action_stdout),
                "action_stderr_sha256": sha256_file(action_stderr)}
    if phase.startswith("reset-"):
        return {"status": core.PHASE_VALIDATION_STATUS[phase], "snapshot": snapshot,
                "snapshot_file_sha256": sha256_file(snapshot_path)}
    raise GateError(f"unknown Task133 phase: {phase}")


def build_task133_summary(pipeline: dict[str, Any], metadata: dict[str, Any], *, synthetic: bool) -> dict[str, Any]:
    if pipeline.get("pipeline_status") != "ALL_FOUR_PHASES_VALIDATED":
        raise GateError("Task133 cannot summarize an incomplete four-phase pipeline")
    if pipeline.get("comparison_to_pristine") != {phase: True for phase in PHASE_SEQUENCE[1:]}:
        raise GateError("Task133 reset snapshots do not all match Pristine")
    prefix = "TASK133_SYNTHETIC_ENGINEERING_PASS" if synthetic else (
        "TASK133_CANARY_ENV_QUALIFIED" if metadata.get("ordered_index") == 149
        else "TASK133_PRIMARY_ENV_QUALIFIED"
    )
    summary = {
        "schema": "TASK133_SYNTHETIC_SUMMARY_V1" if synthetic else "TASK133_ENV_QUALIFICATION_SUMMARY_V1",
        "status": prefix, "synthetic_only": synthetic,
        "formal_claim_created": not synthetic,
        "run_started_created": not synthetic,
        **metadata,
        "phase_results": pipeline["phase_results"],
        "phase_sequence": list(PHASE_SEQUENCE),
        "reset": {"status": "RESET一致", "comparison_to_pristine": pipeline["comparison_to_pristine"],
                  "snapshot_sha256": pipeline["snapshot_sha256"], "independent_fresh_instances": 2},
    }
    validate_task133_summary(summary, synthetic=synthetic)
    return summary


def validate_task133_summary(summary: dict[str, Any], *, synthetic: bool) -> dict[str, Any]:
    expected_schema = "TASK133_SYNTHETIC_SUMMARY_V1" if synthetic else "TASK133_ENV_QUALIFICATION_SUMMARY_V1"
    expected_statuses = {"TASK133_SYNTHETIC_ENGINEERING_PASS"} if synthetic else {
        "TASK133_CANARY_ENV_QUALIFIED", "TASK133_PRIMARY_ENV_QUALIFIED",
    }
    if (summary.get("schema") != expected_schema or summary.get("status") not in expected_statuses
            or summary.get("synthetic_only") is not synthetic
            or summary.get("formal_claim_created") is not (not synthetic)
            or summary.get("run_started_created") is not (not synthetic)):
        raise GateError("Task133 summary namespace/claim boundary mismatch")
    if not synthetic:
        expected_task = {
            149: ("task_000000_d1b8653e", "ENGINEERING_CANARY", "ENGINEERING_CANARY",
                  "TASK133_CANARY_ENV_QUALIFIED"),
            135: ("task_000000_77c55706", "PRIMARY_ENV_CANDIDATE",
                  "ENV_QUALIFIED_MODEL_UNEVALUATED", "TASK133_PRIMARY_ENV_QUALIFIED"),
        }.get(summary.get("ordered_index"))
        expected_status = expected_task[3] if expected_task else None
        if (expected_task is None or summary.get("task_id") != expected_task[0]
                or summary.get("task_role") != expected_task[1]
                or summary.get("pool_status_after_qualification") != expected_task[2]):
            raise GateError("Task133 formal summary has an invalid task/role identity")
        if summary.get("status") != expected_status:
            raise GateError("Task133 formal summary role/status mismatch")
    results, reset = summary.get("phase_results"), summary.get("reset")
    if (not isinstance(results, dict) or set(results) != set(PHASE_SEQUENCE)
            or summary.get("phase_sequence") != list(PHASE_SEQUENCE)
            or not isinstance(reset, dict)
            or reset.get("comparison_to_pristine") != {phase: True for phase in PHASE_SEQUENCE[1:]}
            or reset.get("status") != "RESET一致" or reset.get("independent_fresh_instances") != 2):
        raise GateError("Task133 summary is missing phases or valid reset comparisons")
    for phase, status in core.PHASE_VALIDATION_STATUS.items():
        if results[phase].get("validation_status") != status:
            raise GateError(f"Task133 summary has invalid phase status: {phase}")
    expected = {"pristine": ("VALID_NEGATIVE", "0"), "reference": ("VALID_POSITIVE", "1")}
    for phase, (status, reward) in expected.items():
        verifier = results[phase].get("verifier")
        if not isinstance(verifier, dict) or (verifier.get("status"), verifier.get("reward")) != (status, reward):
            raise GateError(f"Task133 summary has invalid reward: {phase}")
    if any("verifier" in results[phase] for phase in PHASE_SEQUENCE[2:]):
        raise GateError("Task133 reset must not run a Verifier")
    hashes = reset.get("snapshot_sha256")
    if (not isinstance(hashes, dict) or set(hashes) != set(PHASE_SEQUENCE)
            or any(results[phase].get("normalized_snapshot_sha256") != hashes[phase]
                   for phase in PHASE_SEQUENCE)):
        raise GateError("Task133 snapshot hashes are inconsistent")
    return {"status": "PASS", "phase_count": 4, "synthetic_only": synthetic}


def persist_event_chain(path: Path, event: dict[str, Any], chain_state: dict[str, Any]) -> str:
    record = dict(event)
    record["task_namespace"] = "TASK133"
    record["sequence"] = chain_state["sequence"]
    record["previous_event_sha256"] = chain_state["previous"]
    record["at_utc"] = utc_now()
    digest = canonical_sha256(record)
    record["event_sha256"] = digest
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n")
        stream.flush(); os.fsync(stream.fileno())
    chain_state["previous"] = digest
    chain_state["sequence"] += 1
    return digest


def validate_event_chain(path: Path) -> dict[str, Any]:
    previous = "0" * 64
    count = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        observed = record.pop("event_sha256", None)
        if record.get("sequence") != count or record.get("previous_event_sha256") != previous:
            raise GateError("Task133 event chain sequence/link mismatch")
        if canonical_sha256(record) != observed:
            raise GateError("Task133 event chain hash mismatch")
        previous = observed
        count += 1
    if count == 0:
        raise GateError("Task133 event chain is empty")
    return {"status": "PASS", "event_count": count, "head_sha256": previous,
            "events_sha256": sha256_file(path)}


SYNTHETIC_REFERENCE = """#!/usr/bin/env bash
set -eu
printf 'alpha\\n' > /home/user/synthetic-a.txt
printf 'beta\\n' > /home/user/synthetic-b.txt
"""


def create_synthetic_e2e_config(attempt_root: Path) -> tuple[dict[str, Any], dict[str, Path]]:
    source_root = attempt_root / "synthetic_source"
    source_root.mkdir(mode=0o700)
    fixture_root = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
    test_file = source_root / "test_final_state.py"
    initial_file = source_root / "test_initial_state.py"
    solution = source_root / "solve.sh"
    copy_tree_file(fixture_root / "synthetic_verifier.py", test_file)
    copy_tree_file(fixture_root / "synthetic_initial_state.py", initial_file)
    write_exclusive_bytes(solution, SYNTHETIC_REFERENCE.encode("utf-8"), 0o600)
    verifier_ids = derive_pytest_case_ids(test_file)
    initial_ids = derive_pytest_case_ids(initial_file)
    fnf_cases = {
        hashlib.sha256("test_final_state::test_synthetic_expected_missing_a".encode()).hexdigest():
            hashlib.sha256("/home/user/synthetic-a.txt".encode()).hexdigest(),
        hashlib.sha256("test_final_state::test_synthetic_expected_missing_b".encode()).hexdigest():
            hashlib.sha256("/home/user/synthetic-b.txt".encode()).hexdigest(),
    }
    source_files = {path.name: sha256_file(path) for path in (test_file, initial_file, solution)}
    config: dict[str, Any] = {
        "schema": "TASK133_TASK_ENV_CONFIG_V1", "task_id": "synthetic-task133-four-phase",
        "synthetic_only": True, "formal_claim_created": False,
        "ordered_index": 0, "task133_role": "ENGINEERING_E2E_ONLY",
        "source": {"tree_sha256": core.source_tree_sha256(source_root), "files": source_files},
        "verifier": {"path": "test_final_state.py", "sha256": sha256_file(test_file),
                     "expected_case_count": len(verifier_ids), "expected_case_id_sha256": verifier_ids,
                     "negative_semantics": {"assertion_failure": "synthetic expected negative",
                                             "expected_missing_output_path_sha256": fnf_cases}},
        "initial_state": {"path": "test_initial_state.py", "sha256": sha256_file(initial_file),
                          "expected_case_count": len(initial_ids), "expected_case_id_sha256": initial_ids},
        "reference": {"sha256": sha256_file(solution), "mode_octal": "600"},
        "reset": {"normalization": NORMALIZATION, "fresh_instances": 2},
    }
    validate_config(config)
    return config, {"source": source_root, "test": test_file, "initial": initial_file, "solution": solution}


def stage_synthetic_bundle(
    config: dict[str, Any], files: dict[str, Path], attempt_root: Path,
    compat_source: Path,
) -> dict[str, Path]:
    runtime, tests, reference, compat = (attempt_root / name for name in (
        "synthetic_runtime", "synthetic_tests", "synthetic_reference", "synthetic_pytest_compat",
    ))
    runtime.mkdir(mode=0o700); tests.mkdir(mode=0o700); reference.mkdir(mode=0o700)
    compat.mkdir(mode=0o700)
    for name in ("task133_contract.py", "task133_container_phase.py", "task133_verifier_adapter.py",
                 "task133_assembly_probe.py"):
        copy_tree_file(Path(__file__).with_name(name), runtime / name)
    copy_tree_file(PYTEST_COMPAT_LOCK, runtime / "task133_pytest_compat_lock.json")
    copy_tree_file(REPO_ROOT / "handoff/task132/runtime/task132_verifier_contract.py",
                   runtime / "task132_verifier_contract.py")
    write_exclusive_bytes(runtime / "task_config.json", canonical_bytes(config) + b"\n")
    copy_tree_file(files["initial"], runtime / "test_initial_state.py")
    copy_tree_file(files["test"], tests / "test_final_state.py")
    copy_tree_file(files["solution"], reference / "solve.sh", 0o600)
    for source in sorted(compat_source.rglob("*")):
        if source.is_file():
            copy_tree_file(source, compat / source.relative_to(compat_source))
    if tree_manifest(compat) != tree_manifest(compat_source):
        raise GateError("synthetic Task133 pytest compatibility overlay differs from the frozen preflight bundle")
    filemap = tree_manifest(runtime)
    manifest_path = runtime / "TASK133_RUNTIME_BUNDLE_SHA256SUMS.txt"
    write_exclusive_bytes(manifest_path, manifest_text(filemap).encode("ascii"), 0o444)
    if tree_manifest(tests) != {"test_final_state.py": config["verifier"]["sha256"]}:
        raise GateError("synthetic Task133 verifier fixture identity mismatch")
    if tree_manifest(reference) != {"solve.sh": config["reference"]["sha256"]}:
        raise GateError("synthetic Task133 Reference fixture identity mismatch")
    return {"runtime": runtime, "tests": tests, "reference": reference, "pytest_compat": compat}


def _run_one_container_phase(
    *, config: dict[str, Any], image_id: str, paths: dict[str, Path], phase: str,
    stage: Path, owner_label: str, docker_root: Path, baseline_free: int,
    evidence_root: Path,
) -> dict[str, Any]:
    stage_dir, evidence, logs = core.create_phase_dirs(stage, phase)
    name = docker_name(config, owner_label, phase)
    command = container_command(
        config=config, image_id=image_id, runtime=paths["runtime"], tests=paths["tests"],
        compat=paths["pytest_compat"],
        evidence=evidence, logs=logs, phase=phase, name=name, owner_label=owner_label,
        reference=paths["reference"] if phase == "reference" else None,
    )
    disk_log = stage / "logs" / f"{phase}-docker-disk.tsv"
    result = core.run_container_once(
        command, phase=phase, log_path=stage / "logs" / f"{phase}.docker.log",
        docker_root=docker_root, baseline_free=baseline_free,
        timeout_seconds=PHASE_TIMEOUT, disk_log_path=disk_log,
        container_name=name, owner_label_key=DOCKER_LABEL_KEY, owner_label_value=owner_label,
    )
    result.update({"evidence_dir": str(evidence), "logs_dir": str(logs),
                   "argv_sha256": hashlib.sha256(canonical_bytes(command)).hexdigest()})
    return result


def execute_four_phase_pipeline(
    *, config: dict[str, Any], image_id: str, paths: dict[str, Path],
    pipeline_root: Path, owner_label: str, event_callback: Callable[[dict[str, Any]], None],
) -> tuple[dict[str, Any], dict[str, Any]]:
    pipeline_root.mkdir(mode=0o700, parents=True)
    (pipeline_root / "runs").mkdir(mode=0o700)
    (pipeline_root / "logs").mkdir(mode=0o700)
    docker_root = Path(core.docker_output(["docker", "info", "--format", "{{.DockerRootDir}}"])).resolve()
    baseline_free = core.free_space_bytes(docker_root)
    if baseline_free <= MIN_DOCKER_FREE:
        raise GateError("Docker root crossed the 40 GiB hard floor before phase execution")

    def prepare_phase(phase: str) -> dict[str, Any]:
        stage_dir, evidence_dir, logs_dir = core.create_phase_dirs(pipeline_root, phase)
        name = docker_name(config, owner_label, phase)
        command = container_command(
            config=config, image_id=image_id, runtime=paths["runtime"], tests=paths["tests"],
            compat=paths["pytest_compat"],
            evidence=evidence_dir, logs=logs_dir, phase=phase, name=name,
            owner_label=owner_label, reference=paths["reference"] if phase == "reference" else None,
        )
        return {"command": command, "name": name, "stage": stage_dir,
                "evidence": evidence_dir, "logs": logs_dir,
                "event_fields": {"task_id": config["task_id"], "image_id": image_id,
                                 "container_name": name,
                                 "network": "none", "gpu": False,
                                 "argv_sha256": hashlib.sha256(canonical_bytes(command)).hexdigest()}}

    def execute_phase(phase: str, context: dict[str, Any]) -> dict[str, Any]:
        result = core.run_container_once(
            context["command"], phase=phase,
            log_path=pipeline_root / "logs" / f"{phase}.docker.log",
            docker_root=docker_root, baseline_free=baseline_free,
            timeout_seconds=PHASE_TIMEOUT,
            disk_log_path=pipeline_root / "logs" / f"{phase}-docker-disk.tsv",
            container_name=context["name"], owner_label_key=DOCKER_LABEL_KEY,
            owner_label_value=owner_label,
        )
        result.update({"evidence_dir": str(context["evidence"]),
                       "logs_dir": str(context["logs"]),
                       "argv_sha256": hashlib.sha256(canonical_bytes(context["command"])).hexdigest()})
        return result

    def validate_phase(phase: str, result: dict[str, Any], _context: dict[str, Any]) -> dict[str, Any]:
        return validate_phase_evidence(config, phase, result)

    def persist_phase_result(phase: str, record: dict[str, Any]) -> None:
        receipt_root = pipeline_root / "phase_receipts"
        receipt_root.mkdir(mode=0o700, exist_ok=True)
        write_exclusive_json(receipt_root / f"{phase.upper().replace('-', '_')}.json", {
            "schema": "TASK133_SYNTHETIC_PHASE_RECEIPT_V1" if config.get("synthetic_only") else "TASK133_PHASE_RECEIPT_V1",
            "task_id": config["task_id"], "phase": phase,
            "image_id": image_id, "result": record,
        })

    pipeline = core.orchestrate_four_phases(
        prepare_phase=prepare_phase, execute_phase=execute_phase,
        validate_phase=validate_phase, emit_event=event_callback,
        persist_phase_result=persist_phase_result,
    )
    return pipeline, {"docker_root": str(docker_root), "docker_root_free_before_bytes": baseline_free,
                      "docker_root_free_after_bytes": core.free_space_bytes(docker_root)}


def run_synthetic_e2e(preflight_path: Path, probe_path: Path, code_commit: str) -> dict[str, Any]:
    preflight = validate_preflight(preflight_path, code_commit)
    probe = validate_probe(probe_path, preflight_path, code_commit)
    config = preflight["config"]
    attempt_root = preflight_path.parent / "synthetic_e2e"
    attempt_root.mkdir(mode=0o700)
    synthetic_config, synthetic_files = create_synthetic_e2e_config(attempt_root)
    paths = stage_synthetic_bundle(
        synthetic_config, synthetic_files, attempt_root,
        Path(preflight["staged_inputs"]["paths"]["pytest_compat"]),
    )
    owner_label = f"task133-e2e-{task_suffix(config)}-{preflight['attempt_id']}"
    events_path = attempt_root / "events.jsonl"
    events_path.open("xb").close()
    chain = {"sequence": 0, "previous": "0" * 64}

    def emit(event: dict[str, Any]) -> None:
        persist_event_chain(events_path, event | {"engineering_only": True}, chain)

    pipeline, resources = execute_four_phase_pipeline(
        config=synthetic_config, image_id=preflight["image"]["image_id"],
        paths=paths, pipeline_root=attempt_root / "pipeline",
        owner_label=owner_label, event_callback=emit,
    )
    metadata = {
        "task_id": synthetic_config["task_id"], "parent_task_id": config["task_id"],
        "parent_task_index": config["ordered_index"], "ordered_index": 0,
        "task_namespace": "TASK133_SYNTHETIC_ENGINEERING_ONLY",
        "code_commit": code_commit, "parent_preflight_sha256": preflight["receipt_sha256"],
        "parent_probe_sha256": probe["receipt_sha256"],
        "synthetic_verifier_sha256": synthetic_config["verifier"]["sha256"],
        "synthetic_reference_sha256": synthetic_config["reference"]["sha256"],
        "image_id": preflight["image"]["image_id"], "docker_resources": resources,
        "claim_created": False, "run_started_created": False,
        "frozen_task_tests_executed": False, "frozen_reference_executed": False,
        "official_verifier_reward": False, "model": False, "gpu": False,
    }
    summary = build_task133_summary(pipeline, metadata, synthetic=True)
    summary_path = attempt_root / "TASK133_SYNTHETIC_SUMMARY.json"
    write_exclusive_json(summary_path, summary)
    readback = json.loads(summary_path.read_text(encoding="utf-8"))
    validate_task133_summary(readback, synthetic=True)
    if readback != summary:
        raise GateError("Task133 synthetic summary failed readback equality")
    event_result = validate_event_chain(events_path)
    owned = core.docker_output(["docker", "ps", "-aq", "--filter", f"label={DOCKER_LABEL_KEY}={owner_label}"])
    if owned:
        raise GateError("Task133 synthetic E2E left an owned container")
    receipt = {
        "schema": "TASK133_FULL_PIPELINE_E2E_V1", "status": "TASK133_FULL_ORCHESTRATION_ENGINEERING_PASS",
        "code_commit": code_commit, "source_checkout": {"head": code_commit, "working_tree": "clean"},
        "host_runtime_identity": preflight["host_runtime_identity"],
        "preflight_sha256": preflight["receipt_sha256"], "probe_sha256": probe["receipt_sha256"],
        "pytest_dependency_identity": preflight["runtime_environment"]["pytest_dependency_bundle"],
        "pytest_compat_overlay_tree_sha256": preflight["staged_inputs"]["pytest_compat_tree_sha256"],
        "task_image": preflight["image"], "task_config_sha256": preflight["config_sha256"],
        "pipeline": {"phase_sequence": list(PHASE_SEQUENCE), "phase_started_count": 4,
                     "phase_validated_count": 4, "summary_revalidation": "PASS",
                     "summary_status": summary["status"],
                     "snapshot_comparisons": pipeline["comparison_to_pristine"],
                     "pristine_reward": pipeline["phase_results"]["pristine"]["verifier"]["reward"],
                     "reference_reward": pipeline["phase_results"]["reference"]["verifier"]["reward"]},
        "summary_sha256": sha256_file(summary_path), "event_chain": event_result,
        "claim_created": False, "run_started_created": False,
        "network": "none", "gpu": False, "image_built_or_pulled": False,
        "frozen_task_tests_executed": False, "frozen_reference_executed": False,
        "synthetic_tests_executed": True, "owned_container_count_after": 0,
    }
    receipt_path = attempt_root / "TASK133_FULL_PIPELINE_E2E.json"
    write_exclusive_json(receipt_path, receipt)
    return receipt | {"receipt_path": str(receipt_path), "receipt_sha256": sha256_file(receipt_path)}


def validate_e2e(path: Path, preflight_path: Path, probe_path: Path, code_commit: str) -> dict[str, Any]:
    record = json.loads(path.read_text(encoding="utf-8"))
    preflight = validate_preflight(preflight_path, code_commit)
    probe = validate_probe(probe_path, preflight_path, code_commit)
    expected_pipeline = {
        "phase_sequence": list(PHASE_SEQUENCE), "phase_started_count": 4,
        "phase_validated_count": 4, "summary_revalidation": "PASS",
        "summary_status": "TASK133_SYNTHETIC_ENGINEERING_PASS",
        "snapshot_comparisons": {phase: True for phase in PHASE_SEQUENCE[1:]},
        "pristine_reward": "0", "reference_reward": "1",
    }
    if (record.get("schema") != "TASK133_FULL_PIPELINE_E2E_V1"
            or record.get("status") != "TASK133_FULL_ORCHESTRATION_ENGINEERING_PASS"
            or record.get("code_commit") != code_commit
            or record.get("source_checkout") != {"head": code_commit, "working_tree": "clean"}
            or record.get("host_runtime_identity") != preflight["host_runtime_identity"]
            or record.get("preflight_sha256") != preflight["receipt_sha256"]
            or record.get("probe_sha256") != probe["receipt_sha256"]
            or record.get("task_config_sha256") != preflight["config_sha256"]
            or record.get("pytest_compat_overlay_tree_sha256")
            != preflight["staged_inputs"].get("pytest_compat_tree_sha256")
            or record.get("pipeline") != expected_pipeline):
        raise GateError("Task133 same-commit full Docker E2E receipt is invalid")
    for key in ("claim_created", "run_started_created", "frozen_task_tests_executed",
                "frozen_reference_executed", "gpu", "image_built_or_pulled"):
        if record.get(key) is not False:
            raise GateError("Task133 engineering E2E exceeded the no-Claim/no-frozen-task boundary")
    return record | {"receipt_sha256": sha256_file(path), "preflight": preflight, "probe": probe}


def verify_canary_for_primary(code_commit: str) -> dict[str, Any]:
    canary_config_path = config_path_for_task("task_000000_d1b8653e")
    canary_config = load_config(canary_config_path)
    canary_root = task_run_root(canary_config)
    summary_path = canary_root / "summary.json"
    final_path = canary_root / "TASK133_FINAL_CLAIM.json"
    claim_path = canary_root / "TASK133_ENV_QUALIFICATION_CLAIM.json"
    started_path = canary_root / "TASK133_RUN_STARTED.json"
    events_path = canary_root / "events.jsonl"
    if not all(path.is_file() for path in (summary_path, final_path, claim_path, started_path, events_path)):
        raise GateError("Task133 index135 is gated on a completed index149 Canary")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    final = json.loads(final_path.read_text(encoding="utf-8"))
    claim = json.loads(claim_path.read_text(encoding="utf-8"))
    started = json.loads(started_path.read_text(encoding="utf-8"))
    event_chain = validate_event_chain(events_path)
    validate_task133_summary(summary, synthetic=False)
    if (summary.get("status") != "TASK133_CANARY_ENV_QUALIFIED"
            or summary.get("ordered_index") != 149 or summary.get("code_commit") != code_commit
            or summary.get("task_id") != canary_config["task_id"]
            or summary.get("config_sha256") != sha256_file(canary_config_path)
            or final.get("status") != "TASK133_CANARY_ENV_QUALIFIED"
            or final.get("task_id") != canary_config["task_id"]
            or final.get("code_commit") != code_commit or final.get("closed") is not True
            or claim.get("schema") != "TASK133_ENV_QUALIFICATION_CLAIM_V1"
            or claim.get("task_id") != canary_config["task_id"]
            or claim.get("code_commit") != code_commit
            or claim.get("authorized_stages") != list(PHASE_SEQUENCE)
            or claim.get("retry_allowed") is not False or claim.get("resume_allowed") is not False
            or started.get("schema") != "TASK133_RUN_STARTED_V1"
            or started.get("task_id") != canary_config["task_id"]
            or started.get("code_commit") != code_commit
            or started.get("claim_sha256") != sha256_file(claim_path)
            or final.get("claim_sha256") != sha256_file(claim_path)
            or final.get("run_started_sha256") != sha256_file(started_path)
            or final.get("summary_sha256") != sha256_file(summary_path)
            or final.get("events_sha256") != event_chain["events_sha256"]
            or final.get("event_chain_head_sha256") != event_chain["head_sha256"]
            or final.get("failure_sha256") is not None):
        raise GateError("Task133 index149 did not qualify under the exact current code commit")
    return {"summary_sha256": sha256_file(summary_path),
            "final_claim_sha256": sha256_file(final_path),
            "claim_sha256": sha256_file(claim_path),
            "run_started_sha256": sha256_file(started_path),
            "event_chain_sha256": event_chain["events_sha256"],
            "status": final["status"], "code_commit": code_commit}


def append_event_checked(path: Path, event: dict[str, Any], chain: dict[str, Any]) -> str:
    return persist_event_chain(path, event, chain)


def launch_formal(
    *, preflight_path: Path, probe_path: Path, e2e_path: Path,
    code_commit: str,
) -> dict[str, Any]:
    core.verify_git_identity(REPO_ROOT, code_commit)
    e2e = validate_e2e(e2e_path, preflight_path, probe_path, code_commit)
    preflight = e2e["preflight"]
    config = preflight["config"]
    probe = e2e["probe"]
    if config["ordered_index"] == 135:
        canary = verify_canary_for_primary(code_commit)
    else:
        canary = None
    source_after = verify_source(config)
    if source_after != preflight["task_source"]:
        raise GateError("Task133 frozen source changed after engineering gates")
    if host_runtime_identity() != preflight["host_runtime_identity"]:
        raise GateError("Task133 runtime code changed after same-commit engineering gates")
    resource_snapshot = verify_resource_gates()
    if resource_snapshot["docker_root"] != preflight["runtime_environment"]["resources"]["docker_root"]:
        raise GateError("Docker daemon root changed after Task133 preflight")
    image = verify_image(config, preflight["build"])
    run_root = task_run_root(config)
    claim_name = "TASK133_ENV_QUALIFICATION_CLAIM.json"
    run_started_name = "TASK133_RUN_STARTED.json"
    claim_path, started_path = run_root / claim_name, run_root / run_started_name
    if run_root.exists() or claim_path.exists() or started_path.exists():
        raise GateError("Task133 formal run or one-shot Claim already exists; refusing reuse")
    owner_label = f"task133-{task_suffix(config)}-{preflight['attempt_id']}"
    for phase in PHASE_SEQUENCE:
        docker_name(config, owner_label, phase)
    # Claim creation is delayed until all source, resource, image, E2E, probe,
    # upstream Canary, and output-path checks above have passed.
    claim_id = f"task133-{config['ordered_index']}-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:12]}"
    attempt_paths = {key: Path(value) for key, value in preflight["staged_inputs"]["paths"].items()}
    active_phase = "claim_preparation"
    claim_created = False
    run_root.mkdir(mode=0o700, parents=True)
    for name in ("logs", "evidence", "runs"):
        (run_root / name).mkdir(mode=0o700)
    events_path = run_root / "events.jsonl"
    events_path.open("xb").close()
    chain = {"sequence": 0, "previous": "0" * 64}
    claim = {
        "schema": "TASK133_ENV_QUALIFICATION_CLAIM_V1", "claim_id": claim_id,
        "task_id": config["task_id"], "ordered_index": config["ordered_index"],
        "task_role": config["task133_role"], "status": "CLAIMED_ONE_SHOT",
        "authorized_stages": list(PHASE_SEQUENCE), "one_shot": True,
        "retry_allowed": False, "resume_allowed": False,
        "code_commit": code_commit, "config_sha256": preflight["config_sha256"],
        "source_tree_sha256": config["source"]["tree_sha256"],
        "source_file_sha256": config["source"]["files"],
        "docker_image_id": image["image_id"], "docker_recipe_sha256": preflight["build"]["recipe"]["derived_recipe_sha256"],
        "runtime_bundle_manifest_sha256": preflight["staged_inputs"]["runtime_manifest_sha256"],
        "pytest_dependency_tree_sha256": preflight["runtime_environment"]["pytest_dependency_bundle"]["tree_sha256"],
        "pytest_compat_overlay_tree_sha256": preflight["staged_inputs"]["pytest_compat_tree_sha256"],
        "host_runtime_identity_sha256": preflight["host_runtime_identity"]["identity_sha256"],
        "preflight_sha256": preflight["receipt_sha256"],
        "docker_probe_sha256": probe["receipt_sha256"],
        "engineering_e2e_sha256": e2e["receipt_sha256"],
        "unique_run_root": str(run_root),
        "authorization_source": "User-provided Task133 Supervisor decision in this conversation; no administrator identity is inferred.",
        "scope": {"docker_builds_during_formal_run": 0, "docker_pulls": 0,
                  "gpu": 0, "model": 0, "training": 0, "official_model_evaluation": 0,
                  "automatic_retries": 0},
    }
    try:
        write_exclusive_json(run_root / "PRECHECK.json", {
            "schema": "TASK133_FINAL_PRECHECK_V1", "checked_at_utc": utc_now(),
            "code_commit": code_commit, "claim_id": claim_id,
            "preflight_sha256": preflight["receipt_sha256"],
            "docker_probe_sha256": probe["receipt_sha256"],
            "engineering_e2e_sha256": e2e["receipt_sha256"],
            "resource_snapshot": resource_snapshot, "image": image,
            "task_source_sha256": source_after["tree_sha256"],
            "host_runtime_identity": preflight["host_runtime_identity"],
            "canary_prerequisite": canary,
            "formal_run_root_absent_before_claim": True,
        })
        write_exclusive_json(claim_path, claim)
        claim_created = True
        write_exclusive_json(started_path, {
            "schema": "TASK133_RUN_STARTED_V1", "started_at_utc": utc_now(),
            "claim_id": claim_id, "task_id": config["task_id"],
            "ordered_index": config["ordered_index"], "code_commit": code_commit,
            "run_root": str(run_root), "claim_sha256": sha256_file(claim_path),
            "source_tree_sha256": config["source"]["tree_sha256"],
            "image_id": image["image_id"],
            "engineering_e2e_sha256": e2e["receipt_sha256"],
            "docker_probe_sha256": probe["receipt_sha256"],
            "execution_budget": {"pristine": 1, "reference": 1, "reset-01": 1,
                                  "reset-02": 1, "gpu": 0, "model": 0,
                                  "retries": 0, "resume": 0},
        })
        append_event_checked(events_path, {
            "event": "run_started", "claim_id": claim_id,
            "task_id": config["task_id"], "code_commit": code_commit,
            "claim_sha256": sha256_file(claim_path),
            "precheck_sha256": sha256_file(run_root / "PRECHECK.json"),
        }, chain)

        def prepare_phase(phase: str) -> dict[str, Any]:
            nonlocal active_phase
            active_phase = phase
            stage, evidence, logs = core.create_phase_dirs(run_root, phase)
            name = docker_name(config, owner_label, phase)
            command = container_command(
                config=config, image_id=image["image_id"],
                runtime=attempt_paths["runtime"], tests=attempt_paths["tests"],
                compat=attempt_paths["pytest_compat"],
                evidence=evidence, logs=logs, phase=phase, name=name,
                owner_label=owner_label,
                reference=attempt_paths["reference"] if phase == "reference" else None,
            )
            return {"stage": stage, "evidence": evidence, "logs": logs,
                    "command": command, "name": name,
                    "event_fields": {"task_id": config["task_id"], "claim_id": claim_id,
                                     "container_name": name, "image_id": image["image_id"],
                                     "network": "none", "gpu": False,
                                     "argv_sha256": hashlib.sha256(canonical_bytes(command)).hexdigest()}}

        def execute_phase(phase: str, context: dict[str, Any]) -> dict[str, Any]:
            result = core.run_container_once(
                context["command"], phase=phase,
                log_path=run_root / "logs" / f"{phase}.docker.log",
                docker_root=Path(resource_snapshot["docker_root"]),
                baseline_free=core.free_space_bytes(Path(resource_snapshot["docker_root"])),
                timeout_seconds=PHASE_TIMEOUT,
                disk_log_path=run_root / "logs" / f"{phase}-docker-disk.tsv",
                container_name=context["name"], owner_label_key=DOCKER_LABEL_KEY,
                owner_label_value=owner_label,
            )
            result.update({"evidence_dir": str(context["evidence"]),
                           "logs_dir": str(context["logs"]),
                           "argv_sha256": hashlib.sha256(canonical_bytes(context["command"])).hexdigest()})
            return result

        def validate_phase(phase: str, result: dict[str, Any], _context: dict[str, Any]) -> dict[str, Any]:
            return validate_phase_evidence(config, phase, result)

        def emit(event: dict[str, Any]) -> None:
            append_event_checked(events_path, event | {"claim_id": claim_id,
                                                       "task_id": config["task_id"]}, chain)

        def persist_phase_result(phase: str, record: dict[str, Any]) -> None:
            write_exclusive_json(run_root / "evidence" / f"TASK133_{phase.upper().replace('-', '_')}_RESULT.json", {
                "schema": "TASK133_PHASE_RESULT_V1", "task_id": config["task_id"],
                "claim_id": claim_id, "phase": phase, "code_commit": code_commit,
                "task_source_tree_sha256": config["source"]["tree_sha256"],
                "runtime_bundle_manifest_sha256": preflight["staged_inputs"]["runtime_manifest_sha256"],
                "docker_image_id": image["image_id"], "result": record,
            })

        pipeline = core.orchestrate_four_phases(
            prepare_phase=prepare_phase, execute_phase=execute_phase,
            validate_phase=validate_phase, emit_event=emit,
            persist_phase_result=persist_phase_result,
        )
        active_phase = "final_validation"
        if verify_source(config) != source_after:
            raise GateError("frozen Task133 source changed during formal qualification")
        owned = core.docker_output(["docker", "ps", "-aq", "--filter", f"label={DOCKER_LABEL_KEY}={owner_label}"])
        if owned:
            raise GateError("Task133 formal qualification left an owned Docker container")
        event_status = validate_event_chain(events_path)
        final_resource = verify_resource_gates()
        metadata = {
            "task_id": config["task_id"], "ordered_index": config["ordered_index"],
            "task_namespace": "TASK133", "task_role": config["task133_role"],
            "pool_status_after_qualification": config["pool_status_after_qualification"],
            "prior_role": config["prior_role"],
            "leakage_boundary": config["leakage_boundary"],
            "claim_id": claim_id, "code_commit": code_commit,
            "source_tree_sha256": config["source"]["tree_sha256"],
            "config_sha256": preflight["config_sha256"],
            "claim_sha256": sha256_file(claim_path),
            "run_started_sha256": sha256_file(started_path),
            "preflight_sha256": preflight["receipt_sha256"],
            "docker_probe_sha256": probe["receipt_sha256"],
            "engineering_e2e_sha256": e2e["receipt_sha256"],
            "runtime_bundle_manifest_sha256": preflight["staged_inputs"]["runtime_manifest_sha256"],
            "pytest_dependency_tree_sha256": preflight["runtime_environment"]["pytest_dependency_bundle"]["tree_sha256"],
            "pytest_compat_overlay_tree_sha256": preflight["staged_inputs"]["pytest_compat_tree_sha256"],
            "docker_image_id": image["image_id"], "docker_recipe_sha256": preflight["build"]["recipe"]["derived_recipe_sha256"],
            "docker_root_free_before_bytes": resource_snapshot["docker_root_free_bytes"],
            "docker_root_free_after_bytes": final_resource["docker_root_free_bytes"],
            "task133_owned_container_count_after": 0,
        "event_chain_before_summary": event_status, "canary_prerequisite": canary,
            "completed_at_utc": utc_now(), "model": False, "gpu": False,
            "training": False, "official_model_evaluation": False,
        }
        summary = build_task133_summary(pipeline, metadata, synthetic=False)
        summary_path = run_root / "summary.json"
        write_exclusive_json(summary_path, summary)
        readback = json.loads(summary_path.read_text(encoding="utf-8"))
        validate_task133_summary(readback, synthetic=False)
        if readback != summary:
            raise GateError("Task133 formal summary failed readback equality")
        append_event_checked(events_path, {
            "event": "run_completed", "claim_id": claim_id,
            "status": readback["status"], "summary_sha256": sha256_file(summary_path),
        }, chain)
        event_status = validate_event_chain(events_path)
        final_claim = {
            "schema": "TASK133_FINAL_CLAIM_V1", "claim_id": claim_id,
            "task_id": config["task_id"], "status": readback["status"],
            "closed": True, "code_commit": code_commit,
            "claim_sha256": sha256_file(claim_path),
            "run_started_sha256": sha256_file(started_path),
            "summary_sha256": sha256_file(summary_path),
            "events_sha256": event_status["events_sha256"],
            "event_chain_head_sha256": event_status["head_sha256"],
            "one_shot_rule": "No retry, resume, replacement claim, or phase replay.",
        }
        write_exclusive_json(run_root / "TASK133_FINAL_CLAIM.json", final_claim)
        return readback | {"summary_sha256": sha256_file(summary_path),
                           "final_claim": final_claim, "run_root": str(run_root)}
    except BaseException as exc:
        claim_created = claim_created or claim_path.is_file()
        failure_path = run_root / "TASK133_FAILURE.json"
        failure = {
            "schema": "TASK133_FAILURE_V1", "failed_at_utc": utc_now(),
            "task_id": config["task_id"], "claim_id": claim_id if claim_created else None,
            "stage": active_phase, "exception_type": type(exc).__name__,
            "reason": str(exc)[:800], "claim_created": claim_created,
            "run_started_created": started_path.is_file(),
            "one_shot_rule": "No retry, resume, replacement claim, or phase replay.",
        }
        try:
            if not failure_path.exists():
                write_exclusive_json(failure_path, failure)
            if events_path.is_file():
                append_event_checked(events_path, {
                    "event": "run_failed", "claim_id": claim_id if claim_created else None,
                    "stage": active_phase, "exception_type": type(exc).__name__,
                }, chain)
        except Exception:
            pass
        try:
            final_path = run_root / "TASK133_FINAL_CLAIM.json"
            if not final_path.exists():
                write_exclusive_json(final_path, {
                    "schema": "TASK133_FINAL_CLAIM_V1", "claim_id": claim_id if claim_created else None,
                    "task_id": config["task_id"],
                    "status": "FAILED / ONE_SHOT_CONSUMED" if claim_created else "PRECLAIM_BLOCKED",
                    "closed": True, "code_commit": code_commit,
                    "claim_sha256": sha256_file(claim_path) if claim_path.is_file() else None,
                    "failure_sha256": sha256_file(failure_path) if failure_path.is_file() else None,
                    "events_sha256": sha256_file(events_path) if events_path.is_file() else None,
                    "one_shot_rule": "No retry, resume, replacement claim, or phase replay.",
                })
        except Exception:
            pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description="Task133 cross-task Docker environment qualification")
    parser.add_argument("--mode", choices=("prepare", "probe", "e2e", "launch"), required=True)
    parser.add_argument("--task-index", type=int, choices=(149, 135), required=True)
    parser.add_argument("--code-commit", required=True)
    parser.add_argument("--preflight-record", type=Path)
    parser.add_argument("--probe-record", type=Path)
    parser.add_argument("--e2e-record", type=Path)
    args = parser.parse_args()
    try:
        core.verify_git_identity(REPO_ROOT, args.code_commit)
        if args.mode == "prepare":
            if args.task_index is None:
                raise GateError("prepare mode requires --task-index")
            config_path = REPO_ROOT / "handoff/task133/config" / (
                "task133_task149.json" if args.task_index == 149 else "task133_task135.json"
            )
            config = load_config(config_path)
            if args.task_index == 135:
                verify_canary_for_primary(args.code_commit)
            result = prepare_attempt(config_path, args.code_commit)
        elif args.mode == "probe":
            if args.preflight_record is None:
                raise GateError("probe mode requires --preflight-record")
            result = run_probe(args.preflight_record, args.code_commit)
        elif args.mode == "e2e":
            if args.preflight_record is None or args.probe_record is None:
                raise GateError("e2e mode requires the same-commit preflight and Docker probe receipts")
            result = run_synthetic_e2e(args.preflight_record, args.probe_record, args.code_commit)
        else:
            if any(path is None for path in (args.preflight_record, args.probe_record, args.e2e_record)):
                raise GateError("launch requires same-commit preflight, Docker probe, and full E2E receipts")
            result = launch_formal(
                preflight_path=args.preflight_record, probe_path=args.probe_record,
                e2e_path=args.e2e_record, code_commit=args.code_commit,
            )
        print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:
        claim_exists = False
        if args.task_index in {149, 135}:
            candidate = task_run_root(load_config(
                REPO_ROOT / "handoff/task133/config" / ("task133_task149.json" if args.task_index == 149 else "task133_task135.json")
            ))
            claim_exists = (candidate / "TASK133_ENV_QUALIFICATION_CLAIM.json").is_file()
        status = "FAILED / ONE_SHOT_CONSUMED" if args.mode == "launch" and claim_exists else "PRECLAIM_BLOCKED"
        print(json.dumps({"status": status, "mode": args.mode,
                          "exception_type": type(exc).__name__, "reason": str(exc)[:800]}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
