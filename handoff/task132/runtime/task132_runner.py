#!/usr/bin/env python3
"""Task132 one-shot environment qualification using Task131's shared core."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import posixpath
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
TASK130_RUNTIME = REPO_ROOT / "handoff/task130/runtime"
sys.path.insert(0, str(TASK130_RUNTIME))
import task130_runner as core


TASK_ID = "task_000000_f592bd63"
TASK_INDEX = 134
TASK132_ROOT = Path("/mnt/data/ywj/task132_f592bd63_20261022")
RUN_ROOT = TASK132_ROOT / "run"
PREFLIGHT_ROOT = TASK132_ROOT / "preflight"
TASK_SOURCE = core.TASK_SOURCE
TASK125_ROOT = core.TASK125_ROOT
TASK130_ROOT = core.TASK130_ROOT
IMAGE_ID = core.IMAGE_ID
IMAGE_TAG = core.IMAGE_TAG
FROZEN_TREE_SHA256 = "354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245"
SOLUTION_SHA256 = core.SOLUTION_SHA256
TASK132_LABEL = "task132-f592bd63-20261022"
TASK132_LABEL_KEY = "org.rlsd.task132"
PHASE_SEQUENCE = core.PHASE_SEQUENCE
PHASE_VALIDATION_STATUS = core.PHASE_VALIDATION_STATUS
TASK132_CLAIM_NAME = "TASK132_QUALIFICATION_CLAIM.json"
TASK132_RUN_STARTED_NAME = "TASK132_RUN_STARTED.json"
RUNTIME_MANIFEST_NAME = "TASK132_RUNTIME_BUNDLE_SHA256SUMS.txt"
RUNTIME_REQUIRED = {
    "run_pristine.sh", "run_reference.sh", "run_reset.sh",
    "task132_snapshot_initial_state.py", "task132_verifier_contract.py",
    "task132_assembly_probe.py", "task132_verifier_adapter.py",
}
SYNTHETIC_PHASE_NAME = "task132_synthetic_phase.sh"
MIN_DOCKER_FREE_BYTES = core.MIN_DOCKER_FREE_BYTES
WARNING_DOCKER_FREE_BYTES = core.WARNING_DOCKER_FREE_BYTES
GROWTH_STOP_BYTES = core.GROWTH_STOP_BYTES
PHASE_TIMEOUT_SECONDS = core.PHASE_TIMEOUT_SECONDS
PROBE_TIMEOUT_SECONDS = core.PROBE_TIMEOUT_SECONDS
SYNTHETIC_SOLUTION = """#!/usr/bin/env bash
set -eu
printf 'synthetic-a\\n' > /home/user/task132-output-a.txt
printf 'synthetic-b\\n' > /home/user/task132-output-b.txt
printf '%s\\n' 'synthetic reference action complete'
"""
INITIAL_TESTS = """\
def test_initial_path_is_rooted():
    from pathlib import Path
    assert Path('/home/user').is_dir()

def test_logs_directory_is_present():
    from pathlib import Path
    assert Path('/home/user/logs').is_dir()

def test_synthetic_runtime_is_python():
    import sys
    assert sys.version_info.major == 3
"""
PRISTINE_TESTS = """\
from pathlib import Path

def test_case_0():
    assert False, 'synthetic expected negative'

def test_case_1():
    assert False, 'synthetic expected negative'

def test_case_2():
    Path('/home/user/task132-output-a.txt').read_text()

def test_case_3():
    Path('/home/user/task132-output-b.txt').read_text()
"""
REFERENCE_TESTS = """\
from pathlib import Path

def test_case_0():
    assert Path('/home/user/task132-output-a.txt').read_text() == 'synthetic-a\\n'

def test_case_1():
    assert Path('/home/user/task132-output-b.txt').read_text() == 'synthetic-b\\n'

def test_case_2():
    assert Path('/home/user/task132-output-a.txt').is_file()

def test_case_3():
    assert Path('/home/user/task132-output-b.txt').is_file()
"""
NORMALIZATION = "Excludes mtimes, container ID/hostname, and other ephemeral metadata."


class GateError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    return core.sha256_file(path)


def write_exclusive_json(path: Path, value: Any) -> None:
    core.write_exclusive_json(path, value)


def canonical_sha256(value: Any) -> str:
    return core.canonical_sha256(value)


def ensure_project_root(source_commit: str) -> None:
    if not TASK132_ROOT.parent.is_dir() or not os.access(TASK132_ROOT.parent, os.W_OK):
        raise GateError("Task132 parent path is unavailable or not writable")
    marker = TASK132_ROOT / "TASK132_PROJECT.json"
    if not TASK132_ROOT.exists():
        TASK132_ROOT.mkdir(mode=0o700)
        write_exclusive_json(marker, {
            "schema": "TASK132_PROJECT_V1", "task_id": TASK_ID,
            "created_at_utc": core.utc_now(), "first_preflight_commit": source_commit,
        })
    if not marker.is_file():
        raise GateError("Task132 state root exists without its identity marker")
    try:
        observed = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GateError("Task132 state-root marker is invalid") from exc
    if observed.get("schema") != "TASK132_PROJECT_V1" or observed.get("task_id") != TASK_ID:
        raise GateError("Task132 state-root identity mismatch")
    if RUN_ROOT.exists():
        raise GateError("Task132 run root already exists; one-shot path cannot be reused")


def tree_identity(root: Path) -> dict[str, Any]:
    if not root.is_dir():
        raise GateError(f"immutable historical root is missing: {root.name}")
    files: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise GateError(f"immutable historical tree contains an unexpected symlink: {path.name}")
        if not path.is_file():
            continue
        files.append({
            "path": path.relative_to(root).as_posix(),
            "size_bytes": path.stat().st_size,
            "mode_octal": format(path.stat().st_mode & 0o777, "03o"),
            "sha256": sha256_file(path),
        })
    return {"file_count": len(files), "tree_sha256": canonical_sha256(files)}


def verify_task130_immutable() -> dict[str, Any]:
    return tree_identity(TASK130_ROOT)


def parse_runtime_manifest(bundle_dir: Path) -> dict[str, str]:
    manifest = bundle_dir / RUNTIME_MANIFEST_NAME
    if not manifest.is_file():
        raise GateError("Task132 runtime manifest is missing")
    entries: dict[str, str] = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        parts = line.split("  ", 1)
        if len(parts) != 2 or parts[1] in entries:
            raise GateError("Task132 runtime manifest is malformed")
        digest, name = parts
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise GateError("Task132 runtime manifest contains an invalid digest")
        entries[name] = digest
    if set(entries) != RUNTIME_REQUIRED:
        raise GateError("Task132 runtime manifest file set differs from contract")
    for name, digest in entries.items():
        path = bundle_dir / name
        if not path.is_file() or sha256_file(path) != digest:
            raise GateError(f"Task132 runtime file identity mismatch: {name}")
    return entries


def runtime_tree_identity(bundle_dir: Path) -> dict[str, Any]:
    manifest = parse_runtime_manifest(bundle_dir)
    return {
        "runtime_files_sha256": manifest,
        "runtime_manifest_sha256": sha256_file(bundle_dir / RUNTIME_MANIFEST_NAME),
        "runtime_tree_sha256": canonical_sha256(manifest),
        "synthetic_phase_sha256": sha256_file(bundle_dir / SYNTHETIC_PHASE_NAME),
    }


def load_contract(bundle_dir: Path):
    contract_path = bundle_dir / "task132_verifier_contract.py"
    spec = importlib.util.spec_from_file_location("task132_runtime_verifier_contract", contract_path)
    if spec is None or spec.loader is None:
        raise GateError("cannot import Task132 verifier contract")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def host_runtime_identity(repo_root: Path) -> dict[str, str]:
    paths: dict[str, Path] = {
        "task132_runner.py": repo_root / "handoff/task132/runtime/task132_runner.py",
        "task132_full_pipeline_e2e.py": repo_root / "handoff/task132/task132_full_pipeline_e2e.py",
        "task132_test_sources.py": repo_root / "handoff/task132/tests/test_task132_qualification.py",
        "task130_shared_core.py": repo_root / "handoff/task130/runtime/task130_runner.py",
        "task131_synthetic_phase_source.sh": repo_root / "handoff/task130/runtime/task131_synthetic_phase.sh",
        "task126_runner.py": repo_root / "handoff/task126/runtime/task126_runner.py",
        "task126_verifier_contract.py": repo_root / "handoff/task126/runtime/task126_verifier_contract.py",
    }
    runtime_dir = repo_root / "handoff/task132/runtime"
    for name in sorted(RUNTIME_REQUIRED | {SYNTHETIC_PHASE_NAME}):
        paths[f"task132_runtime/{name}"] = runtime_dir / name
    paths[f"task132_runtime/{RUNTIME_MANIFEST_NAME}"] = runtime_dir / RUNTIME_MANIFEST_NAME
    for suite in ("task126", "task127", "task128", "task129", "task130", "task131", "task132"):
        tests_root = repo_root / f"handoff/{suite}/tests"
        for path in sorted(tests_root.rglob("test*.py")) if tests_root.is_dir() else ():
            paths[f"{suite}/tests/{path.relative_to(tests_root).as_posix()}"] = path
    for name, path in paths.items():
        if not path.is_file():
            raise GateError(f"Task132 host runtime dependency is missing: {name}")
    return {name: sha256_file(path) for name, path in sorted(paths.items())}


def task132_test_suite(repo_root: Path, log_path: Path) -> dict[str, Any]:
    result = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s",
         str(repo_root / "handoff/task132/tests"), "-p", "test*.py", "-v"],
        cwd=repo_root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, timeout=600, env=core.minimal_env(), check=False,
    )
    with log_path.open("x", encoding="utf-8") as stream:
        stream.write(result.stdout)
        stream.flush()
        os.fsync(stream.fileno())
    return {
        "status": "PASS" if result.returncode == 0 else "FAIL",
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "returncode": result.returncode,
        "log_path": str(log_path),
        "log_sha256": sha256_file(log_path),
    }


def fixed_cpu_regressions(repo_root: Path, attempt: Path) -> dict[str, Any]:
    legacy = core.run_cpu_tests(repo_root, attempt / "task126-131-cpu-tests.log")
    current = task132_test_suite(repo_root, attempt / "task132-cpu-tests.log")
    return {
        "status": "PASS" if legacy["status"] == current["status"] == "PASS" else "FAIL",
        "legacy_task126_131": legacy,
        "task132": current,
    }


def verify_task132_containers_absent() -> dict[str, Any]:
    labelled = core.docker_output([
        "docker", "ps", "-aq", "--filter", f"label={TASK132_LABEL_KEY}={TASK132_LABEL}"
    ])
    collisions = []
    names = [
        "task132-f592bd63-assembly-probe", "task132-f592bd63-pristine",
        "task132-f592bd63-reference", "task132-f592bd63-reset-01",
        "task132-f592bd63-reset-02", "task132-e2e-pristine",
        "task132-e2e-reference", "task132-e2e-reset-01", "task132-e2e-reset-02",
    ]
    for name in names:
        if core.docker_output(["docker", "ps", "-aq", "--filter", f"name=^{name}$"]):
            collisions.append(name)
    if labelled or collisions:
        raise GateError("Task132 Docker label or container-name collision exists")
    return {"labelled_container_count": 0, "checked_name_count": len(names)}


def reference_path_is_confined(path: str) -> bool:
    normalized = posixpath.normpath(path)
    return (
        normalized in {"/bin/bash", "/home/user"}
        or normalized.startswith("/home/user/")
    )


def verify_reference_scope(helper: Any) -> dict[str, Any]:
    solution = TASK_SOURCE / "solution/solve.sh"
    if not solution.is_file() or sha256_file(solution) != SOLUTION_SHA256:
        raise GateError("frozen Reference script SHA256 mismatch")
    text = solution.read_text(encoding="utf-8")
    forbidden = ("docker", "curl", "wget", "ssh", "sudo", "rm ", "chmod", "mount", "nc ", "socket")
    if any(token in text.lower() for token in forbidden):
        raise GateError("frozen Reference script exceeds the reviewed operation scope")
    absolute_paths = re.findall(r"(?<![A-Za-z0-9_])/(?:[A-Za-z0-9_.-]+/?)+", text)
    if any(not reference_path_is_confined(path) for path in absolute_paths):
        raise GateError("Reference script addresses a path outside its container workspace")
    if text.count("grep ") != 1 or text.count("tee ") != 1 or text.count("wc -l") != 1:
        raise GateError("Reference script command shape differs from reviewed frozen operation")
    return {
        "status": "PASS", "sha256": SOLUTION_SHA256,
        "mode_in_frozen_source": format(solution.stat().st_mode & 0o777, "03o"),
        "reviewed_operations": ["read /home/user/logs/app.log", "write two derived files under /home/user/logs"],
        "network": "none", "host_mounts": "none", "docker_control": False,
    }


def build_claim_record(
    *, claim_id: str, source_commit: str, runtime_identity: dict[str, Any],
    pytest_identity: dict[str, Any], preflight_sha256: str,
    e2e_sha256: str, probe_sha256: str,
) -> dict[str, Any]:
    if not re.fullmatch(r"task132-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}", claim_id):
        raise GateError("Task132 claim ID format is invalid")
    if not re.fullmatch(r"[0-9a-f]{40}", source_commit):
        raise GateError("Task132 claim requires a full source commit")
    for digest in (preflight_sha256, e2e_sha256, probe_sha256,
                   runtime_identity.get("runtime_manifest_sha256"),
                   runtime_identity.get("runtime_tree_sha256"), pytest_identity.get("tree_sha256")):
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise GateError("Task132 claim is missing a bound runtime or evidence digest")
    return {
        "schema": "TASK132_ENV_QUALIFICATION_CLAIM_V1", "claim_id": claim_id,
        "created_at_utc": core.utc_now(), "task_id": TASK_ID,
        "authorized_stages": ["PRISTINE", "REFERENCE_POSITIVE", "RESET_01", "RESET_02"],
        "one_shot": True, "retry": False, "resume": False,
        "source_commit": source_commit,
        "runtime_bundle_manifest_sha256": runtime_identity["runtime_manifest_sha256"],
        "runtime_tree_sha256": runtime_identity["runtime_tree_sha256"],
        "pytest_dependency_tree_sha256": pytest_identity["tree_sha256"],
        "task_source_tree_sha256": FROZEN_TREE_SHA256,
        "verifier_sha256": core.SOURCE_FILE_SHA256["tests/test.sh"],
        "verifier_test_sha256": core.SOURCE_FILE_SHA256["tests/test_final_state.py"],
        "reference_solution_sha256": SOLUTION_SHA256, "image_id": IMAGE_ID,
        "run_root": str(RUN_ROOT), "preflight_receipt_sha256": preflight_sha256,
        "engineering_e2e_receipt_sha256": e2e_sha256,
        "docker_probe_receipt_sha256": probe_sha256,
        "authorization_basis": "Supervisor-provided Task132 conditional one-shot authorization in the user message",
        "models": 0, "gpu": 0, "docker_builds": 0, "docker_pulls": 0,
    }


def base_preflight(repo_root: Path, helper: Any, bundle_dir: Path) -> dict[str, Any]:
    if sys.version.split()[0] != "3.12.14":
        raise GateError(f"fixed server Python must be 3.12.14, observed {sys.version.split()[0]}")
    ensure_project_root(subprocess.check_output(["git", "-C", str(repo_root), "rev-parse", "HEAD"], text=True).strip())
    if RUN_ROOT.exists():
        raise GateError("Task132 formal run root already exists")
    source = core.verify_task_source(helper)
    if source["tree_sha256"] != FROZEN_TREE_SHA256:
        raise GateError("Task132 frozen task source tree SHA256 mismatch")
    task125 = core.verify_task125_evidence(helper)
    task130 = verify_task130_immutable()
    runtime = runtime_tree_identity(bundle_dir)
    contract = load_contract(bundle_dir)
    interfaces = core.validate_runtime_interfaces(contract)
    image = core.verify_image_and_daemon()
    if image["image_id"] != IMAGE_ID:
        raise GateError("Task132 reusable Docker image ID mismatch")
    if image["docker_root_free_bytes"] <= WARNING_DOCKER_FREE_BYTES:
        raise GateError("Docker root is at/below the 44 GiB pre-run warning floor")
    if image["docker_root_free_bytes"] <= MIN_DOCKER_FREE_BYTES:
        raise GateError("Docker root is below the 40 GiB safety floor")
    data_free = core.free_space_bytes(Path("/mnt/data"))
    if data_free <= core.MIN_DATA_FREE_BYTES:
        raise GateError("/mnt/data free space is below the 20 GiB safety floor")
    available_memory = core.available_memory_bytes()
    if available_memory <= core.MIN_HOST_MEMORY_AVAILABLE_BYTES:
        raise GateError("host available memory is below the 3 GiB safety floor")
    if not TASK_SOURCE.is_dir() or not os.access(TASK_SOURCE, os.R_OK | os.X_OK):
        raise GateError("frozen task source is not readable")
    conflicts = verify_task132_containers_absent()
    reference_scope = verify_reference_scope(helper)
    return {
        "schema": "TASK132_PREFLIGHT_BASE_V1", "status": "PASS",
        "checked_at_utc": core.utc_now(), "task_id": TASK_ID, "task_index": TASK_INDEX,
        "source_commit": subprocess.check_output(["git", "-C", str(repo_root), "rev-parse", "HEAD"], text=True).strip(),
        "task_source": source, "task125_immutable_evidence": task125,
        "task130_immutable_tree": task130, "runtime_identity": runtime,
        "runtime_interfaces": interfaces, "reusable_image": image,
        "task132_container_boundary": conflicts, "reference_operation_scope": reference_scope,
        "run_root_absent": True, "claim_absent": not (RUN_ROOT / TASK132_CLAIM_NAME).exists(),
        "mnt_data_free_bytes": data_free, "host_memory_available_bytes": available_memory,
        "resource_limits": {
            "container_cpus": 1, "container_memory": "2g", "container_pids": 256,
            "network": "none", "gpu": 0, "builds": 0, "pulls": 0,
            "minimum_docker_root_free_bytes": MIN_DOCKER_FREE_BYTES,
            "warning_docker_root_free_bytes": WARNING_DOCKER_FREE_BYTES,
            "growth_stop_bytes": GROWTH_STOP_BYTES,
            "phase_timeout_seconds": PHASE_TIMEOUT_SECONDS,
        },
    }


def stage_task132_pytest_dependencies(destination: Path) -> dict[str, Any]:
    base = core.stage_pytest_dependencies(destination)
    old_manifest = destination / core.PYTEST_DEPS_FILENAME
    payload = json.loads(old_manifest.read_text(encoding="utf-8"))
    payload["schema"] = "TASK132_PYTEST_DEPS_V1"
    old_manifest.unlink()
    manifest_path = destination / "TASK132_PYTEST_DEPS.json"
    core.write_exclusive_json(manifest_path, payload)
    return verify_task132_pytest_dependencies(destination)


def verify_task132_pytest_dependencies(root: Path) -> dict[str, Any]:
    path = root / "TASK132_PYTEST_DEPS.json"
    if not path.is_file():
        raise GateError("Task132 offline pytest dependency manifest is missing")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema") != "TASK132_PYTEST_DEPS_V1":
        raise GateError("Task132 pytest dependency schema mismatch")
    if payload.get("distributions") != core.PINNED_VERIFIER_DISTRIBUTIONS:
        raise GateError("Task132 pytest dependency versions mismatch")
    if payload.get("source_python") != "3.12.14" or payload.get("network_downloads") != 0:
        raise GateError("Task132 pytest dependency source/runtime mismatch")
    files = payload.get("files")
    observed = sorted(item.relative_to(root).as_posix() for item in root.rglob("*") if item.is_file()
                      and item.name != path.name)
    if files != observed or payload.get("file_count") != len(observed):
        raise GateError("Task132 staged pytest dependency inventory mismatch")
    return {
        "schema": payload["schema"], "distributions": payload["distributions"],
        "file_count": len(observed), "tree_sha256": core.source_tree_sha256(root),
        "source_python": payload["source_python"], "network_downloads": 0,
    }


def copy_exclusive(source: Path, target: Path, mode: int = 0o644) -> None:
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with source.open("rb") as src, target.open("xb") as dst:
        shutil.copyfileobj(src, dst)
        dst.flush()
        os.fsync(dst.fileno())
    os.chmod(target, mode)


def stage_runtime(bundle_dir: Path, attempt: Path) -> tuple[Path, Path, dict[str, Any]]:
    expected = parse_runtime_manifest(bundle_dir)
    runtime, positive = attempt / "runtime", attempt / "runtime_positive"
    runtime.mkdir(mode=0o700)
    positive.mkdir(mode=0o700)
    for name in sorted(expected):
        for root in (runtime, positive):
            copy_exclusive(bundle_dir / name, root / name)
    copy_exclusive(bundle_dir / RUNTIME_MANIFEST_NAME, runtime / RUNTIME_MANIFEST_NAME)
    copy_exclusive(bundle_dir / RUNTIME_MANIFEST_NAME, positive / RUNTIME_MANIFEST_NAME)
    for root in (runtime, positive):
        copy_exclusive(TASK_SOURCE / "environment/test_initial_state.py", root / "test_initial_state.py")
        copy_exclusive(bundle_dir / SYNTHETIC_PHASE_NAME, root / SYNTHETIC_PHASE_NAME)
    solution = positive / "solve.sh"
    copy_exclusive(TASK_SOURCE / "solution/solve.sh", solution, 0o600)
    if sha256_file(solution) != SOLUTION_SHA256:
        raise GateError("Task132 frozen positive runtime solution SHA mismatch")
    if (runtime / "solve.sh").exists():
        raise GateError("Task132 reference solution leaked into pristine runtime")
    identity = {
        "runtime_files_sha256": expected,
        "runtime_manifest_sha256": sha256_file(bundle_dir / RUNTIME_MANIFEST_NAME),
        "task_initial_state_sha256": sha256_file(runtime / "test_initial_state.py"),
        "reference_solution_sha256": sha256_file(solution),
        "reference_solution_mode_octal": format(solution.stat().st_mode & 0o777, "03o"),
        "pristine_runtime_has_solution": False,
        "synthetic_phase_sha256": sha256_file(bundle_dir / SYNTHETIC_PHASE_NAME),
    }
    return runtime, positive, identity


def task132_mount_args(
    runtime_dir: Path, tests: Path, evidence: Path, logs: Path,
    *, home_dir: Path | None = None,
) -> list[str]:
    deps = runtime_dir.parent / "pytest_deps"
    verify_task132_pytest_dependencies(deps)
    args = [
        "--mount", f"type=bind,src={runtime_dir.resolve()},dst=/task132,readonly",
        "--mount", f"type=bind,src={tests.resolve()},dst=/tests,readonly",
        "--mount", f"type=bind,src={deps.resolve()},dst=/task132-deps,readonly",
        "--mount", f"type=bind,src={evidence.resolve()},dst=/evidence",
        "--mount", f"type=bind,src={logs.resolve()},dst=/logs",
    ]
    if home_dir is not None:
        if not home_dir.is_dir():
            raise GateError("Task132 synthetic container home directory is missing")
        args.extend(["--mount", f"type=bind,src={home_dir.resolve()},dst=/home/user"])
    args.extend(["--workdir", "/home/user"])
    return args


def task132_container_argv(
    phase: str, runtime_dir: Path, tests: Path, evidence: Path, logs: Path,
    *, pristine_runtime_dir: Path | None = None, home_dir: Path | None = None,
) -> list[str]:
    if phase not in {"probe", *PHASE_SEQUENCE}:
        raise GateError("unknown Task132 container phase")
    name = "task132-f592bd63-assembly-probe" if phase == "probe" else f"task132-f592bd63-{phase}"
    argv = [
        "docker", "run", "--rm", "--pull=never", "--name", name,
        "--label", f"{TASK132_LABEL_KEY}={TASK132_LABEL}",
        "--label", f"{TASK132_LABEL_KEY}.phase={phase}",
        "--cpus=1", "--memory=2g", "--pids-limit=256", "--network", "none",
        "--cap-drop=NET_RAW", "--security-opt=no-new-privileges",
        "--env", "CUDA_VISIBLE_DEVICES=", "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--env", "PYTHONPATH=/task132-deps", "--env", "PYTHONNOUSERSITE=1",
        "--env", "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1", "--env", "NO_COLOR=1",
    ]
    argv.extend(task132_mount_args(runtime_dir, tests, evidence, logs, home_dir=home_dir))
    if phase == "probe":
        if pristine_runtime_dir is None:
            raise GateError("Task132 assembly probe requires a separate pristine runtime mount")
        argv.extend(["--mount", f"type=bind,src={pristine_runtime_dir.resolve()},dst=/task132-pristine,readonly"])
        command = ["-c", "exec python3 /task132/task132_assembly_probe.py"]
    elif home_dir is not None:
        command = ["/task132/task132_synthetic_phase.sh", phase]
    else:
        script = {
            "pristine": "/task132/run_pristine.sh",
            "reference": "/task132/run_reference.sh",
            "reset-01": "/task132/run_reset.sh",
            "reset-02": "/task132/run_reset.sh",
        }[phase]
        command = [script]
    return argv + ["--entrypoint", "/bin/bash", IMAGE_ID] + command


def task132_synthetic_case(phase: str, test_file: Path, solution_sha: str) -> dict[str, Any]:
    case_ids = [
        hashlib.sha256(f"test_case::test_case_{index}".encode("utf-8")).hexdigest()
        for index in range(4)
    ]
    allowlist = {}
    if phase == "pristine":
        for index, path in {
            2: "/home/user/task132-output-a.txt", 3: "/home/user/task132-output-b.txt",
        }.items():
            allowlist[case_ids[index]] = hashlib.sha256(path.encode("utf-8")).hexdigest()
    return {
        "schema": "TASK132_SYNTHETIC_CASE_V1",
        "case_id": f"synthetic-task132-{phase}",
        "test_file_sha256": sha256_file(test_file), "phase": phase,
        "expected_case_id_sha256": case_ids,
        "negative_absence_allowlist": allowlist,
        "solution_sha256": solution_sha,
        "purpose": "Task132 engineering E2E only; no frozen task, verifier, or solution inputs",
    }


def create_e2e_runtime(bundle_dir: Path, dest: Path, solution_sha: str) -> tuple[Path, dict[str, Any]]:
    expected = parse_runtime_manifest(bundle_dir)
    runtime = dest / "runtime"
    runtime.mkdir(mode=0o700, parents=True)
    for name in sorted(expected):
        copy_exclusive(bundle_dir / name, runtime / name)
    copy_exclusive(bundle_dir / RUNTIME_MANIFEST_NAME, runtime / RUNTIME_MANIFEST_NAME)
    copy_exclusive(bundle_dir / SYNTHETIC_PHASE_NAME, runtime / SYNTHETIC_PHASE_NAME)
    copy_exclusive(TASK_SOURCE / "environment/test_initial_state.py", runtime / "test_initial_state.py")
    solution = runtime / "solve.sh"
    with solution.open("x", encoding="utf-8") as stream:
        stream.write(SYNTHETIC_SOLUTION)
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(solution, 0o600)
    digest = sha256_file(solution)
    if digest != solution_sha:
        raise GateError("Task132 synthetic solution identity changed during staging")
    return runtime, {
        "runtime_files_sha256": expected,
        "runtime_manifest_sha256": sha256_file(bundle_dir / RUNTIME_MANIFEST_NAME),
        "synthetic_solution_sha256": digest,
        "synthetic_solution_mode_octal": format(solution.stat().st_mode & 0o777, "03o"),
        "initial_state_sha256": sha256_file(runtime / "test_initial_state.py"),
    }


def validate_preflight_record(path: Path, repo_root: Path, code_commit: str) -> dict[str, Any]:
    if not path.is_file():
        raise GateError("Task132 passing preflight receipt is required")
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("schema") != "TASK132_PREFLIGHT_V1" or record.get("status") != "TASK132_PREFLIGHT_PASS":
        raise GateError("Task132 preflight did not pass")
    if record.get("code_commit") != code_commit or record.get("source_checkout") != {
        "head": code_commit, "working_tree": "clean",
    }:
        raise GateError("Task132 preflight source identity mismatch")
    if record.get("host_runtime_identity") != host_runtime_identity(repo_root):
        raise GateError("Task132 host runtime SHA set changed after preflight")
    bundle_dir = Path(record.get("runtime_bundle_path", ""))
    if runtime_tree_identity(bundle_dir) != record.get("runtime_identity"):
        raise GateError("Task132 runtime bundle differs from preflight identity")
    deps = verify_task132_pytest_dependencies(Path(record.get("pytest_dependency_path", "")))
    if deps != record.get("pytest_dependency_identity"):
        raise GateError("Task132 pytest dependency tree differs from preflight identity")
    cpu = record.get("cpu_regressions", {})
    if (cpu.get("status") != "PASS"
            or cpu.get("legacy_task126_131", {}).get("status") != "PASS"
            or cpu.get("task132", {}).get("status") != "PASS"):
        raise GateError("Task132 CPU regressions are incomplete")
    return record | {"receipt_sha256": sha256_file(path)}


def make_preflight_attempt(repo_root: Path, code_commit: str, attempt_root: Path) -> dict[str, Any]:
    core.verify_git_identity(repo_root, code_commit)
    ensure_project_root(code_commit)
    PREFLIGHT_ROOT.mkdir(mode=0o700, exist_ok=True)
    if attempt_root.exists() or PREFLIGHT_ROOT not in attempt_root.parents:
        raise GateError("Task132 preflight attempt path exists or escapes the Task132 state root")
    attempt_root.mkdir(mode=0o700, parents=True)
    helper = core.import_task126_helper(repo_root)
    bundle_dir = repo_root / "handoff/task132/runtime"
    base = base_preflight(repo_root, helper, bundle_dir)
    cpu = fixed_cpu_regressions(repo_root, attempt_root)
    if cpu["status"] != "PASS":
        result = {
            "schema": "TASK132_PREFLIGHT_V1", "status": "PRECLAIM_BLOCKED_CPU_TESTS",
            "code_commit": code_commit, "source_checkout": {"head": code_commit, "working_tree": "clean"},
            "base": base, "cpu_regressions": cpu,
            "docker_e2e_started": False, "assembly_probe_started": False,
            "claim_created": False, "run_started_created": False,
        }
        write_exclusive_json(attempt_root / "TASK132_PREFLIGHT.json", result)
        return result
    runtime, positive, runtime_stage = stage_runtime(bundle_dir, attempt_root)
    deps = attempt_root / "pytest_deps"
    dep_identity = stage_task132_pytest_dependencies(deps)
    contract = load_contract(bundle_dir)
    interfaces = core.validate_runtime_interfaces(contract)
    result = {
        "schema": "TASK132_PREFLIGHT_V1", "status": "TASK132_PREFLIGHT_PASS",
        "checked_at_utc": core.utc_now(), "task_id": TASK_ID, "task_index": TASK_INDEX,
        "code_commit": code_commit, "source_checkout": {"head": code_commit, "working_tree": "clean"},
        "host_runtime_identity": host_runtime_identity(repo_root), "base": base,
        "cpu_regressions": cpu, "runtime_bundle_path": str(bundle_dir.resolve()),
        "runtime_identity": runtime_tree_identity(bundle_dir),
        "staged_runtime_identity": runtime_stage,
        "staged_runtime_paths": {"pristine": str(runtime), "reference": str(positive)},
        "pytest_dependency_path": str(deps), "pytest_dependency_identity": dep_identity,
        "runtime_interfaces": interfaces,
        "formal_paths": {
            "run_root": str(RUN_ROOT), "claim": str(RUN_ROOT / TASK132_CLAIM_NAME),
            "run_started": str(RUN_ROOT / TASK132_RUN_STARTED_NAME),
        },
        "claim_created": False, "run_started_created": False,
        "docker_e2e_started": False, "assembly_probe_started": False,
    }
    write_exclusive_json(attempt_root / "TASK132_PREFLIGHT.json", result)
    return result


def validate_engineering_e2e_receipt(path: Path, preflight_path: Path,
                                     repo_root: Path, code_commit: str) -> dict[str, Any]:
    if not path.is_file():
        raise GateError("Task132 same-commit full Docker E2E receipt is required")
    record = json.loads(path.read_text(encoding="utf-8"))
    if (record.get("schema") != "TASK132_FULL_PIPELINE_E2E_V1"
            or record.get("status") != "TASK132_FULL_ORCHESTRATION_ENGINEERING_PASS"):
        raise GateError("Task132 synthetic full-pipeline E2E did not pass")
    if record.get("code_commit") != code_commit or record.get("source_checkout") != {
        "head": code_commit, "working_tree": "clean",
    }:
        raise GateError("Task132 E2E source commit differs from the formal execution commit")
    if record.get("host_runtime_identity") != host_runtime_identity(repo_root):
        raise GateError("Task132 E2E host runtime identity differs from current source")
    preflight = validate_preflight_record(preflight_path, repo_root, code_commit)
    if (record.get("preflight_receipt_sha256") != preflight["receipt_sha256"]
            or record.get("runtime_identity") != preflight["runtime_identity"]
            or record.get("pytest_dependency_identity") != preflight["pytest_dependency_identity"]):
        raise GateError("Task132 E2E does not bind the passing preflight runtime")
    pipeline = record.get("pipeline", {})
    if (pipeline.get("phase_sequence") != list(PHASE_SEQUENCE)
            or pipeline.get("phase_started_count") != 4
            or pipeline.get("phase_validated_count") != 4
            or pipeline.get("summary_revalidation") != "PASS"
            or pipeline.get("summary_status") != "TASK132_SYNTHETIC_ENGINEERING_PASS"
            or pipeline.get("snapshot_comparisons") != {phase: True for phase in PHASE_SEQUENCE[1:]}
            or pipeline.get("pristine_reward") != "0"
            or pipeline.get("reference_reward") != "1"):
        raise GateError("Task132 E2E four-phase evidence is incomplete")
    if (record.get("formal_claim_created") is not False
            or record.get("run_started_created") is not False
            or record.get("network") != "none" or record.get("gpu") is not False
            or record.get("image_built_or_pulled") is not False):
        raise GateError("Task132 E2E exceeded the engineering-only boundary")
    return record | {"receipt_sha256": sha256_file(path)}


def run_assembly_probe(preflight_path: Path, repo_root: Path, code_commit: str) -> dict[str, Any]:
    preflight = validate_preflight_record(preflight_path, repo_root, code_commit)
    if RUN_ROOT.exists():
        raise GateError("Task132 run root exists before the formal Claim")
    base = preflight["base"]
    runtime = Path(preflight["staged_runtime_paths"]["pristine"])
    positive = Path(preflight["staged_runtime_paths"]["reference"])
    deps = Path(preflight["pytest_dependency_path"])
    attempt = Path(preflight_path).parent / "assembly_probe"
    if attempt.exists():
        raise GateError("Task132 assembly probe attempt already exists; no retry")
    attempt.mkdir(mode=0o700)
    evidence, logs = attempt / "evidence", attempt / "logs"
    evidence.mkdir(mode=0o700)
    logs.mkdir(mode=0o700)
    command = task132_container_argv(
        "probe", positive, TASK_SOURCE / "tests", evidence, logs,
        pristine_runtime_dir=runtime,
    )
    name = "task132-f592bd63-assembly-probe"
    docker_root = Path(base["reusable_image"]["docker_root"])
    result = core.run_container_once(
        command, phase="probe", log_path=logs / "docker-probe.log", docker_root=docker_root,
        baseline_free=base["reusable_image"]["docker_root_free_bytes"],
        timeout_seconds=PROBE_TIMEOUT_SECONDS, disk_log_path=logs / "docker-probe-disk.tsv",
        container_name=name, owner_label_key=TASK132_LABEL_KEY, owner_label_value=TASK132_LABEL,
    )
    lines = (logs / "docker-probe.log").read_text(encoding="utf-8", errors="replace").splitlines()
    probe_output = None
    for line in reversed(lines):
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and value.get("status") == "DOCKER_ASSEMBLY_PROBE_PASS":
            probe_output = value
            break
    leftovers = core.docker_output([
        "docker", "ps", "-aq", "--filter", f"name=^{name}$",
    ])
    if leftovers:
        raise GateError("Task132 Docker assembly probe container remains")
    helper = core.import_task126_helper(repo_root)
    source_after = core.verify_task_source(helper)
    task125_after = core.verify_task125_evidence(helper)
    task130_after = verify_task130_immutable()
    status = (
        "DOCKER_ASSEMBLY_PREFLIGHT_PASS"
        if result["returncode"] == 0 and result["stop_reason"] is None
        and probe_output and not leftovers
        and source_after["tree_sha256"] == preflight["base"]["task_source"]["tree_sha256"]
        and task125_after["sha256"] == preflight["base"]["task125_immutable_evidence"]["sha256"]
        and task130_after == preflight["base"]["task130_immutable_tree"]
        else "DOCKER_ASSEMBLY_PREFLIGHT_BLOCKED"
    )
    receipt = {
        "schema": "TASK132_REAL_DOCKER_PREFLIGHT_V1", "status": status,
        "checked_at_utc": core.utc_now(), "task_id": TASK_ID, "code_commit": code_commit,
        "source_checkout": {"head": code_commit, "working_tree": "clean"},
        "host_runtime_identity": host_runtime_identity(repo_root),
        "preflight_receipt_sha256": sha256_file(preflight_path),
        "runtime_identity": preflight["runtime_identity"],
        "pytest_dependency_identity": preflight["pytest_dependency_identity"],
        "docker": {
            "container_name": name, "returncode": result["returncode"],
            "stop_reason": result["stop_reason"], "container_removed": not bool(leftovers),
            "output": probe_output, "log_sha256": result["log_sha256"],
            "disk_log_sha256": result["disk_log_sha256"],
            "docker_root_free_after_bytes": result["docker_root_free_bytes"],
            "docker_root_growth_bytes": result["docker_root_growth_bytes"],
        },
        "task_source_unchanged": source_after["tree_sha256"] == preflight["base"]["task_source"]["tree_sha256"],
        "task125_immutable_evidence_unchanged": task125_after["sha256"] == preflight["base"]["task125_immutable_evidence"]["sha256"],
        "task130_historical_root_unchanged": task130_after == preflight["base"]["task130_immutable_tree"],
        "task_logic_executed": False, "reference_solution_executed": False,
        "frozen_verifier_executed": False, "formal_claim_created": False,
        "run_started_created": False,
    }
    output = Path(preflight_path).parent / "TASK132_REAL_DOCKER_PREFLIGHT.json"
    write_exclusive_json(output, receipt)
    return receipt | {"receipt_path": str(output), "receipt_sha256": sha256_file(output)}


def validate_probe_receipt(path: Path, preflight_path: Path,
                           repo_root: Path, code_commit: str) -> dict[str, Any]:
    if not path.is_file():
        raise GateError("Task132 passing actual Docker assembly probe receipt is required")
    record = json.loads(path.read_text(encoding="utf-8"))
    preflight = validate_preflight_record(preflight_path, repo_root, code_commit)
    if (record.get("schema") != "TASK132_REAL_DOCKER_PREFLIGHT_V1"
            or record.get("status") != "DOCKER_ASSEMBLY_PREFLIGHT_PASS"
            or record.get("code_commit") != code_commit
            or record.get("host_runtime_identity") != host_runtime_identity(repo_root)):
        raise GateError("Task132 real Docker preflight identity/status mismatch")
    if (record.get("preflight_receipt_sha256") != preflight["receipt_sha256"]
            or record.get("runtime_identity") != preflight["runtime_identity"]
            or record.get("pytest_dependency_identity") != preflight["pytest_dependency_identity"]):
        raise GateError("Task132 assembly probe differs from its preflight runtime")
    docker = record.get("docker", {})
    if (docker.get("container_removed") is not True
            or docker.get("output", {}).get("status") != "DOCKER_ASSEMBLY_PROBE_PASS"
            or docker.get("output", {}).get("reference_solution_executed") is not False
            or docker.get("output", {}).get("verifier_executed") is not False):
        raise GateError("Task132 assembly probe did not prove the required read-only contract")
    return record | {"receipt_sha256": sha256_file(path)}


def validate_summary_namespace(summary: dict[str, Any], *, synthetic: bool) -> None:
    expected_schema = "TASK132_SYNTHETIC_SUMMARY_V1" if synthetic else "TASK132_SINGLE_ENV_RESULT_V1"
    expected_status = "TASK132_SYNTHETIC_ENGINEERING_PASS" if synthetic else "TASK132_SINGLE_ENV_QUALIFIED"
    if summary.get("schema") != expected_schema or summary.get("status") != expected_status:
        raise GateError("Task132 summary contains a foreign task namespace")
    core.validate_pipeline_summary(summary)


def final_preclaim_snapshot(
    *, repo_root: Path, code_commit: str, helper: Any,
    source: dict[str, Any], current: dict[str, Any],
) -> dict[str, Any]:
    """Recheck read-only gates before creating the formal run root or Claim."""
    core.verify_git_identity(repo_root, code_commit)
    source_last = core.verify_task_source(helper)
    if source_last["tree_sha256"] != source["tree_sha256"]:
        raise GateError("frozen task source changed immediately before Claim")
    task125_last = core.verify_task125_evidence(helper)
    if task125_last["sha256"] != current["task125_immutable_evidence"]["sha256"]:
        raise GateError("Task125 evidence changed immediately before Claim")
    task130_last = verify_task130_immutable()
    if task130_last != current["task130_immutable_tree"]:
        raise GateError("Task130 historical failure root changed immediately before Claim")
    image_last = core.verify_image_and_daemon()
    if (image_last["image_id"] != IMAGE_ID
            or image_last["docker_root"] != current["reusable_image"]["docker_root"]):
        raise GateError("Docker image or daemon identity changed immediately before Claim")
    if image_last["docker_root_free_bytes"] <= WARNING_DOCKER_FREE_BYTES:
        raise GateError("Docker root crossed the 44 GiB pre-Claim warning floor")
    if image_last["docker_root_free_bytes"] <= MIN_DOCKER_FREE_BYTES:
        raise GateError("Docker root crossed the 40 GiB pre-Claim safety floor")
    data_free = core.free_space_bytes(Path("/mnt/data"))
    if data_free <= core.MIN_DATA_FREE_BYTES:
        raise GateError("/mnt/data free space crossed its pre-Claim safety floor")
    available_memory = core.available_memory_bytes()
    if available_memory <= core.MIN_HOST_MEMORY_AVAILABLE_BYTES:
        raise GateError("host available memory crossed its pre-Claim safety floor")
    conflicts = verify_task132_containers_absent()
    return {
        "task_source": source_last,
        "task125_immutable_evidence": task125_last,
        "task130_immutable_tree": task130_last,
        "reusable_image": image_last,
        "mnt_data_free_bytes": data_free,
        "host_memory_available_bytes": available_memory,
        "task132_container_boundary": conflicts,
    }


def launch(
    *, preflight_path: Path, e2e_path: Path, probe_path: Path,
    repo_root: Path, code_commit: str,
) -> dict[str, Any]:
    core.verify_git_identity(repo_root, code_commit)
    preflight = validate_preflight_record(preflight_path, repo_root, code_commit)
    e2e = validate_engineering_e2e_receipt(e2e_path, preflight_path, repo_root, code_commit)
    probe = validate_probe_receipt(probe_path, preflight_path, repo_root, code_commit)
    if (e2e["runtime_identity"] != probe["runtime_identity"]
            or e2e["pytest_dependency_identity"] != probe["pytest_dependency_identity"]):
        raise GateError("Task132 E2E and Docker probe runtime identities differ")
    helper = core.import_task126_helper(repo_root)
    current = base_preflight(repo_root, helper, repo_root / "handoff/task132/runtime")
    if RUN_ROOT.exists() or (RUN_ROOT / TASK132_CLAIM_NAME).exists():
        raise GateError("Task132 formal run or Claim already exists; refusing reuse")
    if current["task130_immutable_tree"] != preflight["base"]["task130_immutable_tree"]:
        raise GateError("Task130 historical failure root changed since engineering tests")
    if current["task125_immutable_evidence"]["sha256"] != preflight["base"]["task125_immutable_evidence"]["sha256"]:
        raise GateError("Task125 immutable evidence changed since engineering tests")
    if current["reusable_image"]["image_id"] != IMAGE_ID:
        raise GateError("Task132 image identity changed since engineering tests")
    source = current["task_source"]
    runtime = Path(preflight["staged_runtime_paths"]["pristine"])
    positive = Path(preflight["staged_runtime_paths"]["reference"])
    contract = load_contract(repo_root / "handoff/task132/runtime")
    interfaces = core.validate_runtime_interfaces(contract)

    # Do not create the formal run root until every final read-only gate passes.
    final = final_preclaim_snapshot(
        repo_root=repo_root, code_commit=code_commit, helper=helper,
        source=source, current=current,
    )
    claim_path = RUN_ROOT / TASK132_CLAIM_NAME
    started_path = RUN_ROOT / TASK132_RUN_STARTED_NAME
    active_phase = "final_preclaim"
    try:
        claim_id = f"task132-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:12]}"
        claim = build_claim_record(
            claim_id=claim_id, source_commit=code_commit,
            runtime_identity=preflight["runtime_identity"],
            pytest_identity=preflight["pytest_dependency_identity"],
            preflight_sha256=sha256_file(preflight_path),
            e2e_sha256=e2e["receipt_sha256"], probe_sha256=probe["receipt_sha256"],
        )
        precheck = {
            "schema": "TASK132_FINAL_PRECHECK_V1", "checked_at_utc": core.utc_now(),
            "code_commit": code_commit, "preflight_receipt_sha256": sha256_file(preflight_path),
            "engineering_e2e_receipt_sha256": e2e["receipt_sha256"],
            "docker_probe_receipt_sha256": probe["receipt_sha256"],
            "runtime_identity": preflight["runtime_identity"],
            "pytest_dependency_identity": preflight["pytest_dependency_identity"],
            "runtime_interfaces": interfaces, "task_source": source,
            "task125_immutable_evidence": final["task125_immutable_evidence"],
            "task130_immutable_tree": final["task130_immutable_tree"],
            "reusable_image": final["reusable_image"],
            "mnt_data_free_bytes": final["mnt_data_free_bytes"],
            "host_memory_available_bytes": final["host_memory_available_bytes"],
            "resource_limits": current["resource_limits"],
            "reference_operation_scope": current["reference_operation_scope"],
            "task132_container_boundary": final["task132_container_boundary"],
        }
        RUN_ROOT.mkdir(mode=0o700)
        for name in ("logs", "evidence", "runs"):
            (RUN_ROOT / name).mkdir(mode=0o700)
        (RUN_ROOT / "events.jsonl").open("x", encoding="utf-8").close()
        write_exclusive_json(RUN_ROOT / "PRECHECK.json", precheck)
        write_exclusive_json(claim_path, claim)
        active_phase = "run_started"
        write_exclusive_json(started_path, {
            "schema": "TASK132_RUN_STARTED_V1", "started_at_utc": core.utc_now(),
            "claim_id": claim_id, "task_id": TASK_ID, "task_index": TASK_INDEX,
            "run_root": str(RUN_ROOT), "code_commit": code_commit,
            "task_source_tree_sha256": FROZEN_TREE_SHA256, "image_id": IMAGE_ID,
            "claim_sha256": sha256_file(claim_path),
            "preflight_receipt_sha256": sha256_file(preflight_path),
            "engineering_e2e_receipt_sha256": e2e["receipt_sha256"],
            "docker_probe_receipt_sha256": probe["receipt_sha256"],
            "runtime_bundle_manifest_sha256": preflight["runtime_identity"]["runtime_manifest_sha256"],
            "execution_budget": {
                "pristine_instances": 1, "reference_instances": 1,
                "reset_instances": 2, "gpu": 0, "models": 0,
                "builds": 0, "pulls": 0, "automatic_retries": 0,
            },
        })
        core.append_event(RUN_ROOT / "events.jsonl", {
            "event": "run_started", "at_utc": core.utc_now(), "task_namespace": "TASK132",
            "claim_id": claim_id, "code_commit": code_commit,
            "preflight_receipt_sha256": sha256_file(preflight_path),
        })
        baseline_free = final["reusable_image"]["docker_root_free_bytes"]
        baseline_task125_sha = current["task125_immutable_evidence"]["sha256"]
        baseline_task130 = current["task130_immutable_tree"]
        contract = load_contract(repo_root / "handoff/task132/runtime")

        def prepare_phase(phase: str) -> dict[str, Any]:
            nonlocal active_phase
            active_phase = phase
            stage, evidence, logs = core.create_phase_dirs(RUN_ROOT, phase)
            command = task132_container_argv(
                phase, positive if phase == "reference" else runtime,
                TASK_SOURCE / "tests", evidence, logs,
            )
            name = f"task132-f592bd63-{phase}"
            return {
                "stage": stage, "evidence": evidence, "logs": logs,
                "command": command,
                "event_fields": {
                    "task_namespace": "TASK132", "container_name": name,
                    "network": "none", "docker_image_id": IMAGE_ID,
                    "container_argv_sha256": hashlib.sha256(
                        json.dumps(command, separators=(",", ":")).encode("utf-8")
                    ).hexdigest(),
                },
            }

        def execute_phase(phase: str, context: dict[str, Any]) -> dict[str, Any]:
            result = core.run_container_once(
                context["command"], phase=phase,
                log_path=RUN_ROOT / "logs" / f"{phase}.docker.log",
                docker_root=Path(current["reusable_image"]["docker_root"]),
                baseline_free=baseline_free, timeout_seconds=PHASE_TIMEOUT_SECONDS,
                disk_log_path=RUN_ROOT / "logs" / f"{phase}-docker-disk.tsv",
                container_name=f"task132-f592bd63-{phase}",
                owner_label_key=TASK132_LABEL_KEY, owner_label_value=TASK132_LABEL,
            )
            result["evidence_dir"] = str(context["evidence"])
            result["logs_dir"] = str(context["logs"])
            return result

        def validate_phase(phase: str, result: dict[str, Any], _context: dict[str, Any]) -> dict[str, Any]:
            return core.validate_stage(phase, result, contract, identity_namespace="TASK132")

        def emit_pipeline_event(event: dict[str, Any]) -> None:
            core.append_event(RUN_ROOT / "events.jsonl", event | {
                "at_utc": core.utc_now(), "task_namespace": "TASK132", "claim_id": claim_id,
            })

        def persist_phase_result(phase: str, record: dict[str, Any]) -> None:
            receipt = {
                "schema": "TASK132_PHASE_RESULT_V1", "task_id": TASK_ID,
                "claim_id": claim_id, "phase": phase, "code_commit": code_commit,
                "task_source_tree_sha256": FROZEN_TREE_SHA256,
                "runtime_bundle_manifest_sha256": preflight["runtime_identity"]["runtime_manifest_sha256"],
                "result": record,
            }
            write_exclusive_json(
                RUN_ROOT / "evidence" / f"TASK132_{phase.upper().replace('-', '_')}_RESULT.json",
                receipt,
            )

        pipeline = core.orchestrate_four_phases(
            prepare_phase=prepare_phase, execute_phase=execute_phase,
            validate_phase=validate_phase, emit_event=emit_pipeline_event,
            persist_phase_result=persist_phase_result,
        )
        task125_after = core.verify_task125_evidence(helper)
        task130_after = verify_task130_immutable()
        if task125_after["sha256"] != baseline_task125_sha:
            raise GateError("Task125 immutable evidence changed during Task132")
        if task130_after != baseline_task130:
            raise GateError("Task130 historical failure root changed during Task132")
        leftovers = core.docker_output([
            "docker", "ps", "-aq", "--filter", f"label={TASK132_LABEL_KEY}={TASK132_LABEL}"
        ])
        if leftovers:
            raise GateError("Task132-labelled Docker container remains after qualification")
        final_free = core.free_space_bytes(Path(current["reusable_image"]["docker_root"]))
        summary = core.build_pipeline_summary(
            pipeline,
            {
                "completed_at_utc": core.utc_now(), "task_id": TASK_ID,
                "task_index": TASK_INDEX, "task_namespace": "TASK132",
                "claim_id": claim_id, "code_commit": code_commit,
                "task_source_tree_sha256": FROZEN_TREE_SHA256,
                "run_started_sha256": sha256_file(started_path),
                "claim_sha256": sha256_file(claim_path),
                "precheck_sha256": sha256_file(RUN_ROOT / "PRECHECK.json"),
                "preflight_receipt_sha256": sha256_file(preflight_path),
                "engineering_e2e_receipt_sha256": e2e["receipt_sha256"],
                "docker_probe_receipt_sha256": probe["receipt_sha256"],
                "runtime_bundle_manifest_sha256": preflight["runtime_identity"]["runtime_manifest_sha256"],
                "pytest_dependency_tree_sha256": preflight["pytest_dependency_identity"]["tree_sha256"],
                "image_id": IMAGE_ID, "docker_root_free_before_bytes": baseline_free,
                "docker_root_free_after_bytes": final_free,
                "task125_immutable_evidence_unchanged": True,
                "task130_historical_root_unchanged": True,
                "task132_remaining_container_count": 0,
                "docker_builds": 0, "docker_pulls": 0, "models": 0, "gpu": 0,
            },
            qualification_namespace="TASK132",
        )
        validate_summary_namespace(summary, synthetic=False)
        for phase, name in (
            ("pristine", "TASK132_PRISTINE_RESULT.json"),
            ("reference", "TASK132_REFERENCE_RESULT.json"),
        ):
            write_exclusive_json(RUN_ROOT / name, {
                "schema": "TASK132_PHASE_RESULT_V1", "task_id": TASK_ID,
                "claim_id": claim_id, "phase": phase, "code_commit": code_commit,
                "result": pipeline["phase_results"][phase],
            })
        write_exclusive_json(RUN_ROOT / "TASK132_RESET_RESULT.json", {
            "schema": "TASK132_RESET_RESULT_V1", "task_id": TASK_ID,
            "claim_id": claim_id, "code_commit": code_commit,
            "phases": {phase: pipeline["phase_results"][phase] for phase in ("reset-01", "reset-02")},
            "comparison_to_pristine": pipeline["comparison_to_pristine"],
            "snapshot_sha256": pipeline["snapshot_sha256"],
        })
        write_exclusive_json(RUN_ROOT / "TASK132_ENV_IDENTITY.json", {
            "schema": "TASK132_ENV_IDENTITY_V1", "status": "TASK132_SINGLE_ENV_QUALIFIED",
            "task_id": TASK_ID, "task_index": TASK_INDEX,
            "task_source_tree_sha256": FROZEN_TREE_SHA256, "image_id": IMAGE_ID,
            "runtime_bundle_manifest_sha256": preflight["runtime_identity"]["runtime_manifest_sha256"],
            "pytest_dependency_tree_sha256": preflight["pytest_dependency_identity"]["tree_sha256"],
            "code_commit": code_commit, "claim_id": claim_id,
        })
        summary_check = core.write_and_revalidate_summary(RUN_ROOT / "summary.json", summary)
        core.append_event(RUN_ROOT / "events.jsonl", {
            "event": "run_completed", "at_utc": core.utc_now(),
            "task_namespace": "TASK132", "claim_id": claim_id,
            "status": summary["status"], "summary_sha256": summary_check["summary_sha256"],
        })
        final_claim = {
            "schema": "TASK132_FINAL_CLAIM_V1", "claim_id": claim_id,
            "status": "TASK132_SINGLE_ENV_QUALIFIED", "closed": True,
            "claim_sha256": sha256_file(claim_path),
            "run_started_sha256": sha256_file(started_path),
            "summary_sha256": summary_check["summary_sha256"],
            "events_sha256": sha256_file(RUN_ROOT / "events.jsonl"),
            "code_commit": code_commit,
        }
        write_exclusive_json(RUN_ROOT / "TASK132_FINAL_CLAIM.json", final_claim)
        return summary | {"summary_validation": summary_check, "final_claim": final_claim}
    except BaseException as exc:
        failure = {
            "schema": "TASK132_FAILURE_V1", "failed_at_utc": core.utc_now(),
            "task_id": TASK_ID, "claim_id": json.loads(claim_path.read_text(encoding="utf-8")).get("claim_id")
                if claim_path.is_file() else None,
            "run_root": str(RUN_ROOT), "stage": active_phase,
            "exception_type": type(exc).__name__, "reason": str(exc)[:1000],
            "claim_created": claim_path.is_file(), "run_started_created": started_path.is_file(),
            "one_shot_rule": "No retry, resume, replacement claim, or phase replay.",
        }
        if RUN_ROOT.exists() and not (RUN_ROOT / "FAILURE.json").exists():
            try:
                write_exclusive_json(RUN_ROOT / "FAILURE.json", failure)
                core.append_event(RUN_ROOT / "events.jsonl", {
                    "event": "run_failed", "at_utc": core.utc_now(),
                    "task_namespace": "TASK132", "stage": active_phase,
                    "exception_type": type(exc).__name__, "reason": str(exc)[:500],
                })
            except Exception:
                pass
        if claim_path.is_file() and not (RUN_ROOT / "TASK132_FINAL_CLAIM.json").exists():
            try:
                run_started_sha = sha256_file(started_path) if started_path.is_file() else None
                events_path = RUN_ROOT / "events.jsonl"
                write_exclusive_json(RUN_ROOT / "TASK132_FINAL_CLAIM.json", {
                    "schema": "TASK132_FINAL_CLAIM_V1",
                    "claim_id": json.loads(claim_path.read_text(encoding="utf-8")).get("claim_id"),
                    "status": "FAILED / ONE_SHOT_CONSUMED", "closed": True,
                    "claim_sha256": sha256_file(claim_path),
                    "run_started_sha256": run_started_sha,
                    "failure_sha256": sha256_file(RUN_ROOT / "FAILURE.json")
                        if (RUN_ROOT / "FAILURE.json").is_file() else None,
                    "events_sha256": sha256_file(events_path) if events_path.is_file() else None,
                    "code_commit": code_commit,
                    "one_shot_rule": "No retry, resume, replacement claim, or phase replay.",
                })
            except Exception:
                pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("preflight", "probe", "launch"), required=True)
    parser.add_argument("--code-commit", required=True)
    parser.add_argument("--attempt-root", type=Path)
    parser.add_argument("--preflight-record", type=Path)
    parser.add_argument("--e2e-record", type=Path)
    parser.add_argument("--probe-record", type=Path)
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    args = parser.parse_args()
    try:
        if args.mode == "preflight":
            if args.attempt_root is None:
                raise GateError("preflight requires a new unique attempt-root")
            result = make_preflight_attempt(args.repo_root, args.code_commit, args.attempt_root)
        elif args.mode == "probe":
            if args.preflight_record is None:
                raise GateError("probe requires the passing preflight receipt")
            result = run_assembly_probe(args.preflight_record, args.repo_root, args.code_commit)
        else:
            if any(value is None for value in (args.preflight_record, args.e2e_record, args.probe_record)):
                raise GateError("launch requires passing preflight, same-commit E2E, and Docker probe receipts")
            result = launch(
                preflight_path=args.preflight_record, e2e_path=args.e2e_record,
                probe_path=args.probe_record, repo_root=args.repo_root,
                code_commit=args.code_commit,
            )
        print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False))
        return 0 if result.get("status") in {
            "TASK132_PREFLIGHT_PASS", "DOCKER_ASSEMBLY_PREFLIGHT_PASS", "TASK132_SINGLE_ENV_QUALIFIED",
        } else 2
    except Exception as exc:
        claim = RUN_ROOT / TASK132_CLAIM_NAME
        started = RUN_ROOT / TASK132_RUN_STARTED_NAME
        consumed = claim.is_file() or started.is_file()
        status = "FAILED / ONE_SHOT_CONSUMED" if args.mode == "launch" and consumed else "PRECLAIM_BLOCKED"
        print(json.dumps({
            "status": status, "error_type": type(exc).__name__, "reason": str(exc)[:1000],
            "task_id": TASK_ID, "run_root": str(RUN_ROOT),
            "run_root_exists": RUN_ROOT.exists(), "claim_created": claim.is_file(),
            "run_started_created": started.is_file(),
        }, sort_keys=True, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
