#!/usr/bin/env python3
"""Task130 one-task Docker qualification with a real pre-RUN_STARTED mount probe."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import inspect
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
from typing import Any, Callable


TASK_ID = "task_000000_f592bd63"
TASK_INDEX = 134
TASK_SOURCE = Path(
    "/mnt/data/ywj/formal_v22_endless_scale_v22/source_batch_01/task_000000_f592bd63"
)
TASK125_ROOT = Path("/mnt/data/ywj/task125_f592bd63_20261022")
TASK130_ROOT = Path("/mnt/data/ywj/task130_f592bd63_20261022")
RUN_ROOT = TASK130_ROOT / "run"
PREFLIGHT_ROOT = TASK130_ROOT / "preflight"
IMAGE_ID = "sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334"
IMAGE_TAG = "rlsd-task125/f592bd63:repair1"
FROZEN_TREE_SHA256 = "354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245"
SOLUTION_SHA256 = "c586c1958360dfb080870e71d66135c5ee0af4b71f498fc5b2f2e49fc5a81fef"
TASK125_LABEL = "task125-f592bd63-20261022"
TASK130_LABEL = "task130-f592bd63-20261022"
TASK130_LABEL_KEY = "org.rlsd.task130"
TASK131_LABEL = "task131-orchestration-e2e-20261022"
TASK131_LABEL_KEY = "org.rlsd.task131"
PHASE_SEQUENCE = ("pristine", "reference", "reset-01", "reset-02")
PHASE_VALIDATION_STATUS = {
    "pristine": "PRISTINE_EXPECTED_NEGATIVE_PASS",
    "reference": "REFERENCE_EXPECTED_POSITIVE_PASS",
    "reset-01": "RESET_SNAPSHOT_CAPTURED",
    "reset-02": "RESET_SNAPSHOT_CAPTURED",
}
CONTAINER_NAMES = {
    "probe": "task130-f592bd63-assembly-probe",
    "pristine": "task130-f592bd63-pristine",
    "reference": "task130-f592bd63-reference",
    "reset-01": "task130-f592bd63-reset-01",
    "reset-02": "task130-f592bd63-reset-02",
}
SOURCE_FILE_SHA256 = {
    "task.toml": "5e8c77884777068ff42eeac6cccbaa5336c212e92137649eecc38f31dcd11d6d",
    "instruction.md": "81292d3d2e463fddbc5cabc647994c9ae03e4129097efe61f3f4752749e6c168",
    "environment/task.json": "9c019a261777e64de4158a4115dcd56a795c80047ee43ba8b75b77a60cfaef93",
    "environment/Dockerfile": "4942c10b3452fe1f4dab084ee6e9705e3466e57c932fc931fed1e9a510c9a55c",
    "environment/test_initial_state.py": "6ddb98087f33b87b51e55b58ad4c578877ca1e2dec9c85272386da076b0e823d",
    "tests/test.sh": "52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3298",
    "tests/test_final_state.py": "4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15",
    "solution/solve.sh": SOLUTION_SHA256,
}
MIN_DOCKER_FREE_BYTES = 40 * 1024**3
WARNING_DOCKER_FREE_BYTES = 44 * 1024**3
GROWTH_STOP_BYTES = int(2.25 * 1024**3)
MIN_DATA_FREE_BYTES = 20 * 1024**3
MIN_HOST_MEMORY_AVAILABLE_BYTES = 3 * 1024**3
PHASE_TIMEOUT_SECONDS = 600
PROBE_TIMEOUT_SECONDS = 120
RUNTIME_REQUIRED = {
    "run_pristine.sh",
    "run_reference.sh",
    "run_reset.sh",
    "task130_snapshot_initial_state.py",
    "task130_verifier_contract.py",
    "task130_assembly_probe.py",
    "task130_verifier_adapter.py",
}
RUNTIME_MANIFEST_NAME = "TASK130_RUNTIME_BUNDLE_SHA256SUMS.txt"
PINNED_TASK126_HELPER_SHA256 = "4777c5fe465b53c6d1623d34d3fcfa175e7ed8ef0e527e7734512586bcf82fbb"
PINNED_TASK126_CONTRACT_SHA256 = "2199804c060c84a700beb604967e8a28b603e8cb0cce53e5b596ece8a6882744"
PINNED_VERIFIER_DISTRIBUTIONS = {
    "pytest": "8.4.1",
    "pluggy": "1.6.0",
    "iniconfig": "2.3.0",
    "packaging": "25.0",
    "pygments": "2.19.2",
}
PYTEST_DEPS_MANIFEST = "TASK130_PYTEST_DEPS_V1"
PYTEST_DEPS_FILENAME = "TASK130_PYTEST_DEPS.json"
SYNTHETIC_CASE_FILE = "TASK130_SYNTHETIC_CASE.json"
SYNTHETIC_E2E_EXPECTED = {
    "all-pass": ("VALID_POSITIVE", "1"),
    "all-assertion-fail": ("VALID_NEGATIVE", "0"),
    "mixed-assertion-and-expected-missing-output": ("VALID_NEGATIVE", "0"),
    "unexpected-file-not-found": ("INVALID_EXIT_OR_MIXED_RESULT", None),
    "fixture-setup-error": ("INVALID_EXECUTION_ERROR", None),
    "collection-error": ("INVALID_EXECUTION_ERROR", None),
    "import-error": ("INVALID_EXECUTION_ERROR", None),
    "insufficient-count": ("INVALID_TEST_COUNT", None),
    "missing-xml": ("INVALID_XML_MISSING", None),
    "corrupt-xml": ("INVALID_XML", None),
    "warning-does-not-change-result": ("VALID_POSITIVE", "1"),
    "returncode-mismatch": ("INVALID_EXIT_OR_MIXED_RESULT", None),
    "console-mismatch": ("INVALID_CONSOLE_SUMMARY", None),
}
NON_RUNTIME_CONSOLE_SCRIPTS = {
    "pytest": {"../../../bin/py.test", "../../../bin/pytest"},
    "pygments": {"../../../bin/pygmentize"},
}


class GateError(RuntimeError):
    pass


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_tree_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def stage_pytest_dependencies(destination: Path) -> dict[str, Any]:
    """Copy only the pinned pure-Python pytest runtime from the fixed host venv."""
    try:
        from importlib import metadata
        import sysconfig
    except Exception as exc:  # pragma: no cover - environment guard
        raise GateError(f"cannot inspect fixed Python package inventory: {type(exc).__name__}") from exc
    site_root = Path(sysconfig.get_paths()["purelib"]).resolve()
    destination.mkdir(mode=0o700)
    copied: set[str] = set()
    skipped_entrypoints: list[dict[str, str]] = []
    observed: dict[str, str] = {}
    for name, expected_version in PINNED_VERIFIER_DISTRIBUTIONS.items():
        try:
            distribution = metadata.distribution(name)
        except metadata.PackageNotFoundError as exc:
            raise GateError(f"fixed Python dependency missing: {name}") from exc
        if distribution.version != expected_version:
            raise GateError(f"fixed Python dependency version mismatch: {name}={distribution.version}")
        observed[name] = distribution.version
        for entry in distribution.files or ():
            source = Path(distribution.locate_file(entry)).resolve()
            try:
                relative = source.relative_to(site_root).as_posix()
            except ValueError as exc:
                entry_name = str(entry)
                if entry_name in NON_RUNTIME_CONSOLE_SCRIPTS.get(name, set()):
                    skipped_entrypoints.append({"distribution": name, "path": entry_name})
                    continue
                raise GateError(f"dependency file escapes fixed site-packages: {name}") from exc
            if not source.is_file():
                continue
            if source.suffix in {".so", ".pyd", ".dll", ".dylib"}:
                raise GateError(f"non-pure-Python dependency file rejected: {relative}")
            if relative in copied:
                continue
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            shutil.copy2(source, target)
            copied.add(relative)
    required = {
        "pytest/__init__.py", "_pytest/__init__.py", "pluggy/__init__.py",
        "iniconfig/__init__.py", "packaging/__init__.py", "pygments/__init__.py",
    }
    if not required.issubset(copied):
        raise GateError("staged pytest runtime is missing a required import root")
    payload = {
        "schema": PYTEST_DEPS_MANIFEST,
        "source_python": sys.version.split()[0],
        "source_site_packages": str(site_root),
        "distributions": observed,
        "files": sorted(copied),
        "file_count": len(copied),
        "excluded_non_runtime_console_scripts": sorted(
            skipped_entrypoints, key=lambda item: (item["distribution"], item["path"])
        ),
        "network_downloads": 0,
        "native_extensions": 0,
        "pytest_plugin_autoload": False,
    }
    write_exclusive_json(destination / PYTEST_DEPS_FILENAME, payload)
    return payload | {"tree_sha256": source_tree_sha256(destination)}


def verify_pytest_dependencies(root: Path, expected: dict[str, str] | None = None) -> dict[str, Any]:
    manifest_path = root / PYTEST_DEPS_FILENAME
    if not manifest_path.is_file():
        raise GateError("Task130 pinned pytest dependency manifest is missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != PYTEST_DEPS_MANIFEST or manifest.get("distributions") != PINNED_VERIFIER_DISTRIBUTIONS:
        raise GateError("Task130 pytest dependency manifest differs from the pinned contract")
    tree_hash = source_tree_sha256(root)
    if expected is not None and expected.get("tree_sha256") != tree_hash:
        raise GateError("staged Task130 pytest dependency tree changed")
    return {"manifest": manifest, "tree_sha256": tree_hash}


def free_space_bytes(path: Path) -> int:
    info = os.statvfs(path)
    return info.f_bavail * info.f_frsize


def disk_stop_reason(baseline_free_bytes: int, current_free_bytes: int, elapsed_seconds: float, timeout_seconds: int) -> str | None:
    if baseline_free_bytes - current_free_bytes >= GROWTH_STOP_BYTES:
        return "growth-stop-threshold"
    if current_free_bytes <= MIN_DOCKER_FREE_BYTES:
        return "minimum-free-space-threshold"
    if elapsed_seconds >= timeout_seconds:
        return "phase-timeout"
    return None


def available_memory_bytes() -> int:
    for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    raise GateError("host MemAvailable is unavailable")


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def preflight_attempt_id(code_commit: str, bundle_sha256: str, nonce_ns: int) -> str:
    if not re.fullmatch(r"[0-9a-f]{40}", code_commit):
        raise GateError("preflight attempt requires a full source commit")
    if not re.fullmatch(r"[0-9a-f]{64}", bundle_sha256) or nonce_ns <= 0:
        raise GateError("preflight attempt identity is invalid")
    return f"{code_commit[:12]}-{bundle_sha256[:12]}-{nonce_ns:x}"


def write_exclusive_json(path: Path, value: Any) -> None:
    payload = json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    with path.open("x", encoding="utf-8") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def append_event(path: Path, event: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(event, sort_keys=True, separators=(",", ":")) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def minimal_env() -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/home/ywj"),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
    }


def docker_output(argv: list[str], timeout: int = 30) -> str:
    result = subprocess.run(
        argv, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, timeout=timeout, env=minimal_env(),
    )
    if result.returncode:
        raise GateError(f"Docker check failed ({argv[1]}): {result.stderr.strip()[:500]}")
    return result.stdout.strip()


def import_task126_helper(repo_root: Path):
    helper_path = repo_root / "handoff/task126/runtime/task126_runner.py"
    if not helper_path.is_file():
        raise GateError("pinned Task126 helper is missing")
    spec = importlib.util.spec_from_file_location("task130_pinned_task126_helper", helper_path)
    if spec is None or spec.loader is None:
        raise GateError("cannot load pinned Task126 helper")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    module.TASK_SOURCE = TASK_SOURCE
    module.TASK125_ROOT = TASK125_ROOT
    module.SOLUTION_SHA256 = SOLUTION_SHA256
    module.SOURCE_FILE_SHA256 = SOURCE_FILE_SHA256
    return module


def repo_root_from_runner() -> Path:
    return Path(__file__).resolve().parents[3]


def verify_git_identity(repo_root: Path, expected_commit: str) -> dict[str, str]:
    """Require the exact committed checkout and no uncommitted source changes."""
    if not re.fullmatch(r"[0-9a-f]{40}", expected_commit):
        raise GateError("Task130 source commit must be a full lowercase SHA")
    try:
        head_result = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"], check=False,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            stdin=subprocess.DEVNULL, timeout=10, env=minimal_env(),
        )
        status_result = subprocess.run(
            ["git", "-C", str(repo_root), "status", "--porcelain=v1", "--untracked-files=all"],
            check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            stdin=subprocess.DEVNULL, timeout=10, env=minimal_env(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GateError("cannot verify Task130 Git checkout identity") from exc
    if head_result.returncode or status_result.returncode:
        raise GateError("cannot verify Task130 Git checkout identity")
    head, status = head_result.stdout.strip(), status_result.stdout.strip()
    if head != expected_commit:
        raise GateError("Task130 checkout HEAD differs from the bound source commit")
    if status:
        raise GateError("Task130 source checkout is not clean")
    return {"head": head, "working_tree": "clean"}


def verify_task_source(helper: Any) -> dict[str, Any]:
    result = helper.verify_task_source()
    if result["tree_sha256"] != FROZEN_TREE_SHA256 or result["verified_files"] != len(SOURCE_FILE_SHA256):
        raise GateError("frozen Task122/123 source identity mismatch")
    return result


def verify_task125_evidence(helper: Any) -> dict[str, Any]:
    result = helper.verify_task125_evidence()
    if result["files_checked"] != 13:
        raise GateError("Task125 immutable evidence file count mismatch")
    return result


def parse_runtime_manifest(bundle_dir: Path) -> dict[str, str]:
    path = bundle_dir / RUNTIME_MANIFEST_NAME
    if not path.is_file():
        raise GateError("Task130 runtime manifest is missing")
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split("  ", 1)
        if len(parts) != 2:
            raise GateError("malformed Task130 runtime manifest")
        digest, name = parts
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or name in values:
            raise GateError("invalid or duplicate runtime manifest entry")
        values[name] = digest
    if set(values) != RUNTIME_REQUIRED:
        raise GateError("runtime manifest file set differs from the frozen contract")
    for name, digest in values.items():
        target = bundle_dir / name
        if not target.is_file() or sha256_file(target) != digest:
            raise GateError(f"runtime bundle identity mismatch: {name}")
    return values


def verify_image_and_daemon() -> dict[str, Any]:
    docker_root = Path(docker_output(["docker", "info", "--format", "{{.DockerRootDir}}"])).resolve()
    daemon_version = docker_output(["docker", "info", "--format", "{{.ServerVersion}}"])
    raw = docker_output([
        "docker", "image", "inspect", IMAGE_ID, "--format",
        '{{.Id}}|{{.Os}}|{{.Architecture}}|{{.Size}}|'
        '{{index .Config.Labels "org.rlsd.task125.task-id"}}|'
        '{{index .Config.Labels "org.rlsd.task125.variant"}}',
    ])
    parts = raw.split("|")
    if len(parts) != 6:
        raise GateError("repair image identity response is malformed")
    image_id, os_name, arch, size, task_label, variant = parts
    if (image_id, os_name, arch, task_label, variant) != (
        IMAGE_ID, "linux", "amd64", TASK_ID, "repair1"
    ):
        raise GateError("Task125 repair image identity mismatch")
    tags = docker_output(["docker", "image", "inspect", IMAGE_ID, "--format", "{{json .RepoTags}}"])
    if IMAGE_TAG not in tags:
        raise GateError("frozen repair image tag is not present")
    existing = docker_output([
        "docker", "ps", "-aq", "--filter", f"label={TASK130_LABEL_KEY}={TASK130_LABEL}"
    ])
    if existing:
        raise GateError("Task130-labelled container already exists")
    name_collisions = []
    for name in CONTAINER_NAMES.values():
        found = docker_output(["docker", "ps", "-aq", "--filter", f"name=^{name}$"])
        if found:
            name_collisions.append(name)
    if name_collisions:
        raise GateError("Task130 container name collision")
    return {
        "docker_root": str(docker_root),
        "docker_server_version": daemon_version,
        "image_id": image_id,
        "image_tag": IMAGE_TAG,
        "image_os": os_name,
        "image_architecture": arch,
        "image_size_bytes": int(size),
        "image_task_label": task_label,
        "image_variant_label": variant,
        "task130_container_count": 0,
        "docker_root_free_bytes": free_space_bytes(docker_root),
    }


def preflight(bundle_dir: Path, helper: Any) -> dict[str, Any]:
    if RUN_ROOT.exists():
        raise GateError("Task130 run root exists; refusing reuse or overwrite")
    if not TASK130_ROOT.parent.is_dir() or not os.access(TASK130_ROOT.parent, os.W_OK):
        raise GateError("Task130 parent output directory is unavailable or not writable")
    if TASK130_ROOT.exists() and not (TASK130_ROOT / "TASK130_PROJECT.json").is_file():
        raise GateError("Task130 workspace exists without its identity marker")
    if TASK130_ROOT.exists():
        marker = json.loads((TASK130_ROOT / "TASK130_PROJECT.json").read_text(encoding="utf-8"))
        if marker.get("task_id") != TASK_ID or marker.get("schema") != "TASK130_PROJECT_V1":
            raise GateError("Task130 workspace identity marker mismatch")
    source = verify_task_source(helper)
    task125 = verify_task125_evidence(helper)
    bundle = parse_runtime_manifest(bundle_dir)
    runtime_interfaces = validate_runtime_interfaces(load_contract(bundle_dir))
    daemon = verify_image_and_daemon()
    docker_free = daemon["docker_root_free_bytes"]
    if docker_free <= WARNING_DOCKER_FREE_BYTES:
        raise GateError("Docker root is at/below the 44 GiB preflight warning floor")
    data_free = free_space_bytes(Path("/mnt/data"))
    if data_free <= MIN_DATA_FREE_BYTES:
        raise GateError("/mnt/data free space is below the 20 GiB safety floor")
    available_memory = available_memory_bytes()
    if available_memory <= MIN_HOST_MEMORY_AVAILABLE_BYTES:
        raise GateError("host available memory is below the 3 GiB safety floor")
    if not TASK_SOURCE.is_dir() or not os.access(TASK_SOURCE, os.R_OK | os.X_OK):
        raise GateError("frozen task source is not readable")
    return {
        "schema": "TASK130_PREFLIGHT_V1",
        "status": "TASK130_PREFLIGHT_PASS",
        "checked_at_utc": utc_now(),
        "task_id": TASK_ID,
        "task_index": TASK_INDEX,
        "task_source": source,
        "task125_evidence_files_checked": task125["files_checked"],
        "task125_evidence_sha256": task125["sha256"],
        "reusable_image": daemon,
        "runtime_bundle": bundle,
        "runtime_bundle_manifest_sha256": sha256_file(bundle_dir / RUNTIME_MANIFEST_NAME),
        "runtime_interfaces": runtime_interfaces,
        "run_root_absent": True,
        "task130_parent_writable": True,
        "mnt_data_free_bytes": data_free,
        "host_memory_available_bytes": available_memory,
        "resource_limits": {
            "container_cpus": 1,
            "container_memory": "2g",
            "container_pids": 256,
            "minimum_docker_root_free_bytes": MIN_DOCKER_FREE_BYTES,
            "warning_docker_root_free_bytes": WARNING_DOCKER_FREE_BYTES,
            "growth_stop_bytes": GROWTH_STOP_BYTES,
            "minimum_mnt_data_free_bytes": MIN_DATA_FREE_BYTES,
            "phase_timeout_seconds": PHASE_TIMEOUT_SECONDS,
        },
        "scope": {
            "docker_build": False,
            "docker_pull": False,
            "network": "none for probe, pristine, reference and reset; no package downloads",
            "model_or_gpu": False,
            "verifier_phases": ["pristine", "reference"],
            "reset_instances": 2,
            "task_count": 1,
            "task125_mutation": False,
            "frozen_verifier_test_mutation": False,
            "offline_pytest_adapter": True,
        },
    }


def container_mount_args(
    runtime_dir: Path,
    task_tests: Path,
    evidence_dir: Path,
    logs_dir: Path,
    *,
    home_dir: Path | None = None,
) -> list[str]:
    """Single production mount contract shared by probe and all stages."""
    pytest_deps = runtime_dir.parent / "pytest_deps"
    verify_pytest_dependencies(pytest_deps)
    mounts = [
        "--mount", f"type=bind,src={runtime_dir.resolve()},dst=/task130,readonly",
        "--mount", f"type=bind,src={task_tests.resolve()},dst=/tests,readonly",
        "--mount", f"type=bind,src={pytest_deps.resolve()},dst=/task130-deps,readonly",
        "--mount", f"type=bind,src={evidence_dir.resolve()},dst=/evidence",
        "--mount", f"type=bind,src={logs_dir.resolve()},dst=/logs",
    ]
    if home_dir is not None:
        if not home_dir.is_dir():
            raise GateError("optional container home mount is missing")
        mounts.extend(["--mount", f"type=bind,src={home_dir.resolve()},dst=/home/user"])
    mounts.extend(["--workdir", "/home/user"])
    return mounts


def network_mode_for_phase(phase: str) -> str:
    """No Task130 phase performs package installation or needs external access."""
    if phase in {"probe", "pristine", "reference", "reset-01", "reset-02"}:
        return "none"
    raise GateError(f"unsupported Task130 container phase: {phase}")


def container_argv(
    phase: str,
    runtime_dir: Path,
    task_tests: Path,
    evidence_dir: Path,
    logs_dir: Path,
    *,
    pristine_runtime_dir: Path | None = None,
) -> list[str]:
    name = CONTAINER_NAMES[phase]
    common = [
        "docker", "run", "--rm", "--pull=never",
        "--name", name,
        "--label", f"{TASK130_LABEL_KEY}={TASK130_LABEL}",
        "--label", f"{TASK130_LABEL_KEY}.phase={phase}",
        "--cpus=1", "--memory=2g", "--pids-limit=256",
        "--network", network_mode_for_phase(phase),
        "--cap-drop=NET_RAW", "--security-opt=no-new-privileges",
        "--env", "CUDA_VISIBLE_DEVICES=",
        "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--env", "PYTHONPATH=/task130-deps",
        "--env", "PYTHONNOUSERSITE=1",
        "--env", "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
    ]
    common.extend(container_mount_args(runtime_dir, task_tests, evidence_dir, logs_dir))
    if phase == "probe":
        if pristine_runtime_dir is None:
            raise GateError("probe requires the separate pristine runtime mount")
        common.extend([
            "--mount",
            f"type=bind,src={pristine_runtime_dir.resolve()},dst=/task130-pristine,readonly",
        ])
        command = ["-c", "exec python3 /task130/task130_assembly_probe.py"]
    else:
        script = {
            "pristine": "/task130/run_pristine.sh",
            "reference": "/task130/run_reference.sh",
            "reset-01": "/task130/run_reset.sh",
            "reset-02": "/task130/run_reset.sh",
        }.get(phase)
        if script is None:
            raise GateError(f"unknown Task130 phase: {phase}")
        command = [script]
    return common + ["--entrypoint", "/bin/bash", IMAGE_ID] + command


def synthetic_container_argv(
    name: str,
    runtime_dir: Path,
    synthetic_tests: Path,
    evidence_dir: Path,
    logs_dir: Path,
    *,
    phase: str,
    fault: str = "none",
) -> list[str]:
    """Use the production mount/resource builder for synthetic-only E2E cases."""
    if not re.fullmatch(r"task130-e2e-[a-z0-9-]{1,64}", name):
        raise GateError("synthetic container name is outside the Task130 namespace")
    if phase not in {"pristine", "reference"}:
        raise GateError("synthetic verifier phase must be pristine or reference")
    if fault not in {"none", "missing-xml", "corrupt-xml", "returncode-mismatch", "console-mismatch"}:
        raise GateError("unknown synthetic fault injection")
    engineering_phase = f"engineering-{name.removeprefix('task130-e2e-')}"
    CONTAINER_NAMES[engineering_phase] = name
    argv = [
        "docker", "run", "--rm", "--pull=never", "--name", name,
        "--label", f"{TASK130_LABEL_KEY}={TASK130_LABEL}",
        "--label", f"{TASK130_LABEL_KEY}.phase=engineering-e2e",
        "--cpus=1", "--memory=2g", "--pids-limit=256",
        "--network", "none", "--cap-drop=NET_RAW", "--security-opt=no-new-privileges",
        "--env", "CUDA_VISIBLE_DEVICES=", "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--env", "PYTHONPATH=/task130-deps", "--env", "PYTHONNOUSERSITE=1",
        "--env", "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1", "--env", "NO_COLOR=1",
    ]
    argv.extend(container_mount_args(runtime_dir, synthetic_tests, evidence_dir, logs_dir))
    argv.extend([
        "--entrypoint", "/bin/bash", IMAGE_ID, "-lc",
        "exec python3 -S /task130/task130_verifier_adapter.py "
        f"--mode synthetic-e2e --phase {phase} --test-file /tests/test_case.py "
        "--evidence-dir /evidence --reward-file /logs/verifier/reward.txt "
        f"--synthetic-fault {fault}",
    ])
    return argv


def task131_synthetic_container_argv(
    name: str,
    runtime_dir: Path,
    synthetic_tests: Path,
    evidence_dir: Path,
    logs_dir: Path,
    home_dir: Path,
    *,
    phase: str,
) -> list[str]:
    """Build a Task131-only container command using the production mount builder."""
    if not re.fullmatch(r"task131-e2e-(?:pristine|reference|reset-01|reset-02)", name):
        raise GateError("synthetic container name is outside the Task131 namespace")
    if phase not in PHASE_SEQUENCE:
        raise GateError("unknown Task131 synthetic phase")
    argv = [
        "docker", "run", "--rm", "--pull=never", "--name", name,
        "--label", f"{TASK131_LABEL_KEY}={TASK131_LABEL}",
        "--label", f"{TASK131_LABEL_KEY}.phase={phase}",
        "--cpus=1", "--memory=2g", "--pids-limit=256",
        "--network", "none", "--cap-drop=NET_RAW", "--security-opt=no-new-privileges",
        "--env", "CUDA_VISIBLE_DEVICES=", "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--env", "PYTHONPATH=/task130-deps", "--env", "PYTHONNOUSERSITE=1",
        "--env", "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1", "--env", "NO_COLOR=1",
    ]
    argv.extend(container_mount_args(
        runtime_dir, synthetic_tests, evidence_dir, logs_dir, home_dir=home_dir,
    ))
    argv.extend([
        "--entrypoint", "/bin/bash", IMAGE_ID,
        f"/task130/task131_synthetic_phase.sh", phase,
    ])
    return argv


def host_runtime_identity(repo_root: Path) -> dict[str, str]:
    paths = {
        "task130_runner.py": Path(__file__).resolve(),
        "task130_engineering_e2e.py": repo_root / "handoff/task130/task130_engineering_e2e.py",
        "task130_verifier_adapter.py": repo_root / "handoff/task130/runtime/task130_verifier_adapter.py",
        "task130_verifier_contract.py": repo_root / "handoff/task130/runtime/task130_verifier_contract.py",
        "task131_full_pipeline_e2e.py": repo_root / "handoff/task131/task131_full_pipeline_e2e.py",
        "task131_evidence_replay.py": repo_root / "handoff/task131/task131_evidence_replay.py",
        "task131_synthetic_phase.sh": repo_root / "handoff/task130/runtime/task131_synthetic_phase.sh",
        "task126_runner.py": repo_root / "handoff/task126/runtime/task126_runner.py",
        "task126_verifier_contract.py": repo_root / "handoff/task126/runtime/task126_verifier_contract.py",
    }
    for name, path in paths.items():
        if not path.is_file():
            raise GateError(f"host runtime dependency missing: {name}")
    observed = {name: sha256_file(path) for name, path in paths.items()}
    if observed["task126_runner.py"] != PINNED_TASK126_HELPER_SHA256:
        raise GateError("Task126 base runner differs from the approved 467b053 source")
    if observed["task126_verifier_contract.py"] != PINNED_TASK126_CONTRACT_SHA256:
        raise GateError("Task126 verifier contract differs from the approved 467b053 source")
    regression_files: dict[str, str] = {}
    for suite in ("task126", "task127", "task128", "task129", "task130", "task131"):
        tests_root = repo_root / f"handoff/{suite}/tests"
        if not tests_root.is_dir():
            raise GateError(f"pinned regression suite is missing: {suite}")
        for path in sorted(tests_root.rglob("test*.py")):
            if path.is_file():
                name = f"{suite}/tests/{path.relative_to(tests_root).as_posix()}"
                regression_files[name] = sha256_file(path)
    observed["regression_test_sources_sha256"] = canonical_sha256(regression_files)
    return observed


def copy_runtime_assets(
    source_bundle: Path,
    task_source: Path,
    preflight_attempt: Path,
) -> tuple[Path, Path, dict[str, Any]]:
    verify = parse_runtime_manifest(source_bundle)
    runtime = preflight_attempt / "runtime"
    positive = preflight_attempt / "runtime_positive"
    runtime.mkdir(mode=0o700)
    positive.mkdir(mode=0o700)
    for name in sorted(verify):
        for target_root in (runtime, positive):
            target = target_root / name
            with (source_bundle / name).open("rb") as src, target.open("xb") as dst:
                while True:
                    block = src.read(1024 * 1024)
                    if not block:
                        break
                    dst.write(block)
                dst.flush()
                os.fsync(dst.fileno())
            os.chmod(target, 0o644)
    for target_root in (runtime, positive):
        manifest_target = target_root / RUNTIME_MANIFEST_NAME
        with (source_bundle / RUNTIME_MANIFEST_NAME).open("rb") as src, manifest_target.open("xb") as dst:
            dst.write(src.read())
            dst.flush()
            os.fsync(dst.fileno())
        os.chmod(manifest_target, 0o644)
        initial = target_root / "test_initial_state.py"
        with (task_source / "environment/test_initial_state.py").open("rb") as src, initial.open("xb") as dst:
            dst.write(src.read())
            dst.flush()
            os.fsync(dst.fileno())
        os.chmod(initial, 0o644)
    solution = positive / "solve.sh"
    with (task_source / "solution/solve.sh").open("rb") as src, solution.open("xb") as dst:
        while True:
            block = src.read(1024 * 1024)
            if not block:
                break
            dst.write(block)
        dst.flush()
        os.fsync(dst.fileno())
    os.chmod(solution, 0o600)
    if sha256_file(solution) != SOLUTION_SHA256:
        raise GateError("Task130 private reference copy hash mismatch")
    hashes = {name: sha256_file(runtime / name) for name in sorted(verify)}
    positive_hashes = {name: sha256_file(positive / name) for name in sorted(verify)}
    if hashes != positive_hashes:
        raise GateError("runtime and positive runtime differ in shared files")
    if sha256_file(runtime / "test_initial_state.py") != SOURCE_FILE_SHA256["environment/test_initial_state.py"]:
        raise GateError("Task130 initial-state test copy hash mismatch")
    return runtime, positive, {
        "runtime_files_sha256": hashes,
        "runtime_manifest_sha256": sha256_file(runtime / RUNTIME_MANIFEST_NAME),
        "initial_state_test_sha256": sha256_file(runtime / "test_initial_state.py"),
        "reference_solution_sha256": sha256_file(solution),
        "reference_solution_mode_octal": format(solution.stat().st_mode & 0o777, "03o"),
        "reference_solution_present_in_pristine_runtime": False,
    }


def verify_staged_runtime(runtime: Path, positive: Path, expected_bundle: dict[str, str]) -> None:
    for base in (runtime, positive):
        if parse_runtime_manifest(base) != expected_bundle:
            raise GateError("staged runtime manifest mismatch")
        for name, expected in expected_bundle.items():
            if sha256_file(base / name) != expected:
                raise GateError(f"staged runtime file changed: {name}")
        if sha256_file(base / "test_initial_state.py") != SOURCE_FILE_SHA256["environment/test_initial_state.py"]:
            raise GateError("staged initial-state test changed")
    solution = positive / "solve.sh"
    if not solution.is_file() or sha256_file(solution) != SOLUTION_SHA256:
        raise GateError("staged private reference identity mismatch")
    if format(solution.stat().st_mode & 0o777, "03o") != "600":
        raise GateError("staged private reference mode mismatch")
    if (runtime / "solve.sh").exists():
        raise GateError("reference solution leaked into pristine runtime")


def stop_owned_container(
    name: str,
    log: Any,
    *,
    label_key: str = TASK130_LABEL_KEY,
    label_value: str = TASK130_LABEL,
) -> bool:
    result = subprocess.run(
        ["docker", "inspect", "--format", f'{{{{index .Config.Labels "{label_key}"}}}}', name],
        check=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, timeout=15, env=minimal_env(),
    )
    if result.returncode or result.stdout.strip() != label_value:
        return False
    subprocess.run(
        ["docker", "stop", "--time", "10", name], check=False,
        stdout=log, stderr=subprocess.STDOUT, timeout=20, env=minimal_env(),
    )
    return True


def stop_process_group(
    child: subprocess.Popen[Any],
    name: str,
    log: Any,
    *,
    label_key: str = TASK130_LABEL_KEY,
    label_value: str = TASK130_LABEL,
) -> None:
    for sig, timeout in ((signal.SIGINT, 15), (signal.SIGTERM, 10), (signal.SIGKILL, 5)):
        if child.poll() is not None:
            break
        try:
            os.killpg(child.pid, sig)
        except ProcessLookupError:
            break
        try:
            child.wait(timeout=timeout)
            break
        except subprocess.TimeoutExpired:
            continue
    stop_owned_container(name, log, label_key=label_key, label_value=label_value)


def run_container_once(
    command: list[str],
    *,
    phase: str,
    log_path: Path,
    docker_root: Path,
    baseline_free: int,
    timeout_seconds: int,
    disk_log_path: Path,
    container_name: str | None = None,
    owner_label_key: str = TASK130_LABEL_KEY,
    owner_label_value: str = TASK130_LABEL,
) -> dict[str, Any]:
    name = container_name or CONTAINER_NAMES[phase]
    with log_path.open("x", encoding="utf-8") as log, disk_log_path.open("x", encoding="utf-8") as disk_log:
        disk_log.write("utc\tfree_bytes\tgrowth_from_baseline_bytes\tstate\n")
        disk_log.flush()
        os.fsync(disk_log.fileno())
        child = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True, close_fds=True, env=minimal_env(),
        )
        started = time.monotonic()
        stop_reason = None
        try:
            while child.poll() is None:
                free = free_space_bytes(docker_root)
                elapsed = time.monotonic() - started
                growth = baseline_free - free
                stop_reason = disk_stop_reason(baseline_free, free, elapsed, timeout_seconds)
                disk_log.write(
                    f"{utc_now()}\t{free}\t{growth}\t"
                    f"{f'stop:{stop_reason}' if stop_reason else 'running'}\n"
                )
                disk_log.flush()
                if stop_reason:
                    stop_process_group(
                        child, name, log,
                        label_key=owner_label_key, label_value=owner_label_value,
                    )
                    break
                time.sleep(2)
        except BaseException:
            stop_process_group(
                child, name, log,
                label_key=owner_label_key, label_value=owner_label_value,
            )
            raise
        returncode = child.wait()
        final_free = free_space_bytes(docker_root)
        disk_log.write(
            f"{utc_now()}\t{final_free}\t{baseline_free-final_free}\t"
            f"final:rc={returncode};stop={stop_reason or 'none'}\n"
        )
        disk_log.flush()
        os.fsync(disk_log.fileno())
        log.flush()
        os.fsync(log.fileno())
    remaining = docker_output(["docker", "ps", "-aq", "--filter", f"name=^{name}$"])
    if remaining:
        with log_path.open("a", encoding="utf-8") as cleanup_log:
            stop_owned_container(
                name, cleanup_log,
                label_key=owner_label_key, label_value=owner_label_value,
            )
        raise GateError(f"Task130 container remains after phase: {phase}")
    return {
        "phase": phase,
        "container_name": name,
        "returncode": returncode,
        "stop_reason": stop_reason,
        "docker_root_free_bytes": final_free,
        "docker_root_growth_bytes": baseline_free - final_free,
        "log_path": str(log_path),
        "log_sha256": sha256_file(log_path),
        "disk_log_path": str(disk_log_path),
        "disk_log_sha256": sha256_file(disk_log_path),
    }


def create_phase_dirs(root: Path, phase: str) -> tuple[Path, Path, Path]:
    stage = root / "runs" / phase
    evidence = stage / "evidence"
    logs = stage / "logs"
    stage.mkdir(mode=0o700)
    evidence.mkdir(mode=0o700)
    logs.mkdir(mode=0o700)
    (logs / "verifier").mkdir(mode=0o700)
    return stage, evidence, logs


def _load_normalized_snapshot(evidence: Path, phase: str) -> tuple[dict[str, Any], str]:
    path = evidence / "initial_snapshot.json"
    if not path.is_file():
        raise GateError(f"initial environment snapshot is missing: {phase}")
    try:
        snapshot = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GateError(f"initial environment snapshot is invalid: {phase}") from exc
    if not isinstance(snapshot, dict) or snapshot.get("normalization") != (
            "Excludes mtimes, container ID/hostname, and other ephemeral metadata."):
        raise GateError(f"initial environment snapshot schema/normalization mismatch: {phase}")
    return snapshot, sha256_file(path)


def validate_stage(
    phase: str,
    result: dict[str, Any],
    contract: Any,
    *,
    synthetic_case: dict[str, Any] | None = None,
    identity_namespace: str = "TASK130",
) -> dict[str, Any]:
    if identity_namespace not in {"TASK130", "TASK132"}:
        raise GateError("unsupported phase-result identity namespace")
    if result["returncode"] != 0 or result["stop_reason"] is not None:
        raise GateError(f"container phase failed: {phase}, rc={result['returncode']}, stop={result['stop_reason']}")
    evidence = Path(result["evidence_dir"])
    logs = Path(result["logs_dir"])
    initial_summary: dict[str, Any] | None = None
    if phase in {"pristine", "reference"}:
        initial_stdout = evidence / "initial_state.stdout.txt"
        initial_stderr = evidence / "initial_state.stderr.txt"
        initial_rc_path = evidence / "initial_state.returncode.txt"
        if any(not path.is_file() for path in (initial_stdout, initial_stderr, initial_rc_path)):
            raise GateError(f"initial-state test evidence is missing: {phase}")
        if initial_rc_path.read_text(encoding="ascii").strip() != "0":
            raise GateError(f"initial-state test did not exit successfully: {phase}")
        try:
            initial_summary = contract.parse_console_summary(
                initial_stdout.read_text(encoding="utf-8", errors="replace")
            )
        except contract.VerifierContractError as exc:
            raise GateError(f"initial-state pytest summary is invalid: {phase}") from exc
        if (initial_summary["passed"] != 3 or initial_summary["failed"]
                or initial_summary["errors"] or initial_summary["skipped"]
                or initial_summary["xfailed"] or initial_summary["xpassed"]):
            raise GateError(f"initial-state tests did not all pass: {phase}")

    if phase == "pristine":
        verifier_rc = evidence / "verifier_script.returncode.txt"
        if not verifier_rc.is_file() or verifier_rc.read_text(encoding="ascii").strip() != "0":
            raise GateError("Pristine Verifier adapter did not complete normally")
        verifier_kwargs = {}
        if synthetic_case is not None:
            verifier_kwargs["synthetic_case"] = synthetic_case
        if identity_namespace != "TASK130":
            verifier_kwargs["identity_namespace"] = identity_namespace
        verifier = validate_structured_verifier(
            evidence, logs,
            contract, phase=phase, expected="VALID_NEGATIVE", reward="0",
            **verifier_kwargs,
        )
        snapshot, snapshot_file_sha = _load_normalized_snapshot(evidence, phase)
        return {
            "status": "PRISTINE_EXPECTED_NEGATIVE_PASS",
            "initial_state_tests": initial_summary,
            "initial_state_stdout_sha256": sha256_file(evidence / "initial_state.stdout.txt"),
            "initial_state_stderr_sha256": sha256_file(evidence / "initial_state.stderr.txt"),
            "verifier": verifier,
            "verifier_script_returncode": 0,
            "snapshot": snapshot,
            "snapshot_file_sha256": snapshot_file_sha,
        }
    elif phase == "reference":
        action_rc = evidence / "action.returncode.txt"
        action_sha_path = evidence / "action.sha256.txt"
        action_mode_path = evidence / "action.mode.txt"
        if (not action_rc.is_file() or action_rc.read_text(encoding="ascii").strip() != "0"
                or not action_sha_path.is_file() or not action_mode_path.is_file()):
            raise GateError("Reference action evidence is missing or unsuccessful")
        action_sha = action_sha_path.read_text(encoding="ascii").strip()
        action_mode = action_mode_path.read_text(encoding="ascii").strip()
        expected_solution_sha = (
            SOLUTION_SHA256 if synthetic_case is None else synthetic_case.get("solution_sha256")
        )
        if not isinstance(expected_solution_sha, str) or action_sha != expected_solution_sha or action_mode != "600":
            raise GateError("Reference action identity or protected mode mismatch")
        verifier_rc = evidence / "verifier_script.returncode.txt"
        if not verifier_rc.is_file() or verifier_rc.read_text(encoding="ascii").strip() != "0":
            raise GateError("Reference Verifier adapter did not complete normally")
        verifier_kwargs = {}
        if synthetic_case is not None:
            verifier_kwargs["synthetic_case"] = synthetic_case
        if identity_namespace != "TASK130":
            verifier_kwargs["identity_namespace"] = identity_namespace
        verifier = validate_structured_verifier(
            evidence, logs,
            contract, phase=phase, expected="VALID_POSITIVE", reward="1",
            **verifier_kwargs,
        )
        snapshot, snapshot_file_sha = _load_normalized_snapshot(evidence, phase)
        return {
            "status": "REFERENCE_EXPECTED_POSITIVE_PASS",
            "initial_state_tests": initial_summary,
            "initial_state_stdout_sha256": sha256_file(evidence / "initial_state.stdout.txt"),
            "initial_state_stderr_sha256": sha256_file(evidence / "initial_state.stderr.txt"),
            "action_returncode": 0,
            "action_sha256": action_sha,
            "action_mode_octal": action_mode,
            "action_stdout_sha256": sha256_file(evidence / "action.stdout.txt"),
            "action_stderr_sha256": sha256_file(evidence / "action.stderr.txt"),
            "verifier": verifier,
            "verifier_script_returncode": 0,
            "snapshot": snapshot,
            "snapshot_file_sha256": snapshot_file_sha,
        }
    elif phase.startswith("reset-"):
        snapshot_path = evidence / "initial_snapshot.json"
        stderr_path = evidence / "initial_snapshot.stderr.txt"
        if not snapshot_path.is_file() or not stderr_path.is_file():
            raise GateError(f"reset snapshot evidence is missing: {phase}")
        try:
            snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise GateError(f"reset snapshot is invalid: {phase}") from exc
        if not isinstance(snapshot, dict) or snapshot.get("normalization") != (
                "Excludes mtimes, container ID/hostname, and other ephemeral metadata."):
            raise GateError(f"reset snapshot schema/normalization mismatch: {phase}")
        return {
            "status": "RESET_SNAPSHOT_CAPTURED",
            "snapshot_sha256": sha256_file(snapshot_path),
            "snapshot": snapshot,
        }
    raise GateError(f"unknown Task130 phase: {phase}")


def _check_callback_signature(name: str, callback: Callable[..., Any], positional: int) -> str:
    if not callable(callback):
        raise GateError(f"orchestration callback missing: {name}")
    try:
        signature = inspect.signature(callback)
        signature.bind(*([None] * positional))
    except (TypeError, ValueError) as exc:
        raise GateError(f"orchestration callback signature mismatch: {name}") from exc
    return str(signature)


def orchestrate_four_phases(
    *,
    prepare_phase: Callable[[str], dict[str, Any]],
    execute_phase: Callable[[str, dict[str, Any]], dict[str, Any]],
    validate_phase: Callable[[str, dict[str, Any], dict[str, Any]], dict[str, Any]],
    emit_event: Callable[[dict[str, Any]], None],
    persist_phase_result: Callable[[str, dict[str, Any]], None],
) -> dict[str, Any]:
    """Shared fail-closed state machine used by formal launch and engineering E2E."""
    signatures = {
        "prepare_phase": _check_callback_signature("prepare_phase", prepare_phase, 1),
        "execute_phase": _check_callback_signature("execute_phase", execute_phase, 2),
        "validate_phase": _check_callback_signature("validate_phase", validate_phase, 3),
        "emit_event": _check_callback_signature("emit_event", emit_event, 1),
        "persist_phase_result": _check_callback_signature("persist_phase_result", persist_phase_result, 2),
    }
    phase_results: dict[str, Any] = {}
    snapshots: dict[str, dict[str, Any]] = {}
    snapshot_hashes: dict[str, str] = {}

    for phase in PHASE_SEQUENCE:
        context = prepare_phase(phase)
        if not isinstance(context, dict):
            raise GateError(f"phase preparation returned an invalid context: {phase}")
        event_fields = context.get("event_fields", {})
        if (not isinstance(event_fields, dict)
                or {"event", "phase"} & set(event_fields)):
            raise GateError(f"phase event fields are invalid: {phase}")
        emit_event({"event": "phase_started", "phase": phase, **event_fields})

        result = execute_phase(phase, context)
        if not isinstance(result, dict):
            raise GateError(f"phase execution returned an invalid result: {phase}")
        required_result = {"phase", "returncode", "stop_reason", "evidence_dir", "logs_dir"}
        if not required_result.issubset(result):
            missing = sorted(required_result - set(result))
            raise GateError(f"phase result missing required fields ({phase}): {','.join(missing)}")
        if (result["phase"] != phase or type(result["returncode"]) is not int
                or result["returncode"] != 0 or result["stop_reason"] is not None):
            raise GateError(f"phase result identity/exit state is invalid: {phase}")

        validation = validate_phase(phase, result, context)
        if not isinstance(validation, dict) or validation.get("status") != PHASE_VALIDATION_STATUS[phase]:
            raise GateError(f"phase validation returned an unexpected status: {phase}")
        snapshot = validation.get("snapshot")
        if (not isinstance(snapshot, dict) or snapshot.get("normalization") != (
                "Excludes mtimes, container ID/hostname, and other ephemeral metadata.")):
            raise GateError(f"phase validation did not provide a normalized snapshot: {phase}")
        snapshot_digest = canonical_sha256(snapshot)
        saved_validation = {key: value for key, value in validation.items() if key != "snapshot"}
        record = dict(result) | saved_validation | {
            "phase": phase,
            "validation_status": validation["status"],
            "normalized_snapshot_sha256": snapshot_digest,
        }

        # The durable stage record must exist before a phase_validated event.
        persist_phase_result(phase, record)
        emit_event({
            "event": "phase_validated", "phase": phase,
            "status": validation["status"],
            "normalized_snapshot_sha256": snapshot_digest,
        })
        phase_results[phase] = record
        snapshots[phase] = snapshot
        snapshot_hashes[phase] = snapshot_digest

    comparisons = {
        phase: snapshots[phase] == snapshots["pristine"]
        for phase in PHASE_SEQUENCE[1:]
    }
    if set(phase_results) != set(PHASE_SEQUENCE) or not all(comparisons.values()):
        raise GateError("four-phase pipeline incomplete or normalized snapshots differ")
    return {
        "phase_results": phase_results,
        "snapshot_sha256": snapshot_hashes,
        "comparison_to_pristine": comparisons,
        "callback_signatures": signatures,
        "pipeline_status": "ALL_FOUR_PHASES_VALIDATED",
    }


def build_pipeline_summary(
    pipeline: dict[str, Any],
    metadata: dict[str, Any],
    *,
    synthetic_only: bool = False,
    qualification_namespace: str = "TASK130",
    synthetic_namespace: str = "TASK131",
) -> dict[str, Any]:
    """Build a summary only from a complete result returned by the shared core."""
    if pipeline.get("pipeline_status") != "ALL_FOUR_PHASES_VALIDATED":
        raise GateError("cannot summarize an incomplete phase pipeline")
    results = pipeline.get("phase_results")
    comparisons = pipeline.get("comparison_to_pristine")
    hashes = pipeline.get("snapshot_sha256")
    if (not isinstance(results, dict) or tuple(results) != PHASE_SEQUENCE
            or not isinstance(comparisons, dict)
            or set(comparisons) != set(PHASE_SEQUENCE[1:])
            or not all(comparisons.values())
            or not isinstance(hashes, dict) or set(hashes) != set(PHASE_SEQUENCE)):
        raise GateError("pipeline summary fields do not satisfy the four-phase contract")
    if not isinstance(metadata, dict):
        raise GateError("summary metadata must be an object")
    if {"schema", "status", "phase_results", "phase_sequence", "reset",
        "synthetic_only", "formal_claim_created", "run_started_created"} & set(metadata):
        raise GateError("summary metadata cannot override contract fields")
    if qualification_namespace not in {"TASK130", "TASK132"}:
        raise GateError("unsupported qualification summary namespace")
    if synthetic_namespace not in {"TASK131", "TASK132"}:
        raise GateError("unsupported synthetic summary namespace")
    if synthetic_only:
        summary = {
            "schema": f"{synthetic_namespace}_SYNTHETIC_SUMMARY_V1",
            "status": f"{synthetic_namespace}_SYNTHETIC_ENGINEERING_PASS",
            "synthetic_only": True,
            "formal_claim_created": False,
            "run_started_created": False,
        }
    else:
        summary = {
            "schema": f"{qualification_namespace}_SINGLE_ENV_RESULT_V1",
            "status": f"{qualification_namespace}_SINGLE_ENV_QUALIFIED",
        }
    summary.update(metadata)
    summary["phase_results"] = results
    summary["phase_sequence"] = list(PHASE_SEQUENCE)
    summary["reset"] = {
        "status": "RESET一致",
        "comparison_to_pristine": comparisons,
        "snapshot_sha256": hashes,
        "independent_fresh_instances": 2,
    }
    validate_pipeline_summary(summary)
    return summary


def validate_pipeline_summary(summary: dict[str, Any]) -> dict[str, Any]:
    """Independently validate a summary after serialization and read-back."""
    if not isinstance(summary, dict):
        raise GateError("summary must be a JSON object")
    schema_status = {
        "TASK130_SINGLE_ENV_RESULT_V1": "TASK130_SINGLE_ENV_QUALIFIED",
        "TASK132_SINGLE_ENV_RESULT_V1": "TASK132_SINGLE_ENV_QUALIFIED",
        "TASK131_SYNTHETIC_SUMMARY_V1": "TASK131_SYNTHETIC_ENGINEERING_PASS",
        "TASK132_SYNTHETIC_SUMMARY_V1": "TASK132_SYNTHETIC_ENGINEERING_PASS",
    }
    schema = summary.get("schema")
    if schema not in schema_status:
        raise GateError("summary schema is not an accepted version")
    synthetic = schema in {"TASK131_SYNTHETIC_SUMMARY_V1", "TASK132_SYNTHETIC_SUMMARY_V1"}
    expected = (schema, schema_status.get(schema))
    if (summary.get("schema"), summary.get("status")) != expected:
        raise GateError("summary schema/status mismatch")
    if synthetic and (summary.get("synthetic_only") is not True
                      or summary.get("formal_claim_created") is not False
                      or summary.get("run_started_created") is not False):
        raise GateError("synthetic summary could be confused with a formal qualification")
    results = summary.get("phase_results")
    reset = summary.get("reset")
    if (not isinstance(results, dict) or set(results) != set(PHASE_SEQUENCE)
            or summary.get("phase_sequence") != list(PHASE_SEQUENCE)
            or not isinstance(reset, dict)
            or reset.get("comparison_to_pristine") != {phase: True for phase in PHASE_SEQUENCE[1:]}
            or reset.get("status") != "RESET一致"
            or reset.get("independent_fresh_instances") != 2):
        raise GateError("summary omits a phase or has invalid reset results")
    if any(not isinstance(results[phase], dict)
           or results[phase].get("validation_status") != PHASE_VALIDATION_STATUS[phase]
           for phase in PHASE_SEQUENCE):
        raise GateError("summary contains an invalid phase validation status")
    expected_rewards = {"pristine": ("VALID_NEGATIVE", "0"),
                        "reference": ("VALID_POSITIVE", "1")}
    for phase, (expected_status, expected_reward) in expected_rewards.items():
        verifier = results[phase].get("verifier")
        if (not isinstance(verifier, dict) or verifier.get("status") != expected_status
                or verifier.get("reward") != expected_reward):
            raise GateError(f"summary contains an invalid Verifier outcome: {phase}")
    if any("verifier" in results[phase] for phase in PHASE_SEQUENCE[2:]):
        raise GateError("reset phases cannot contain Verifier rewards")
    hashes = reset.get("snapshot_sha256")
    if (not isinstance(hashes, dict) or set(hashes) != set(PHASE_SEQUENCE)
            or any(not re.fullmatch(r"[0-9a-f]{64}", str(value)) for value in hashes.values())):
        raise GateError("summary snapshot identities are incomplete")
    if any(results[phase].get("normalized_snapshot_sha256") != hashes[phase]
           for phase in PHASE_SEQUENCE):
        raise GateError("summary phase snapshot identities disagree")
    return {"status": "PASS", "phase_count": len(PHASE_SEQUENCE), "synthetic_only": synthetic}


def write_and_revalidate_summary(path: Path, summary: dict[str, Any]) -> dict[str, Any]:
    write_exclusive_json(path, summary)
    try:
        observed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GateError("serialized summary cannot be reloaded") from exc
    validate_pipeline_summary(observed)
    if observed != summary:
        raise GateError("serialized summary differs from the validated in-memory object")
    return {"status": "PASS", "summary_sha256": sha256_file(path)}


def validate_structured_verifier(
    evidence: Path,
    logs: Path,
    contract: Any,
    *,
    phase: str,
    expected: str,
    reward: str,
    synthetic_case: dict[str, Any] | None = None,
    identity_namespace: str = "TASK130",
) -> dict[str, Any]:
    """Independently reconcile adapter receipt, JUnit, console, rc, and reward."""
    if identity_namespace not in {"TASK130", "TASK132"}:
        raise GateError("unsupported Verifier receipt identity namespace")
    result_path = evidence / "verifier_adapter_result.json"
    xml_path = evidence / "verifier.junit.xml"
    stdout_path = evidence / "verifier.stdout.txt"
    rc_path = evidence / "pytest.returncode.txt"
    reward_path = logs / "verifier" / "reward.txt"
    if any(not item.is_file() for item in (result_path, xml_path, stdout_path, rc_path, reward_path)):
        raise GateError("structured Verifier result is missing a required artifact")
    receipt = json.loads(result_path.read_text(encoding="utf-8"))
    expected_mode = "production" if synthetic_case is None else "synthetic-e2e"
    if (receipt.get("schema") != f"{identity_namespace}_VERIFIER_ADAPTER_RESULT_V1"
            or receipt.get("mode") != expected_mode or receipt.get("phase") != phase):
        raise GateError("structured Verifier receipt schema/mode mismatch")
    if receipt.get("status") != expected or receipt.get("reward") != reward or receipt.get("reward_written") is not True:
        raise GateError("structured Verifier receipt does not authorize the expected reward")
    if synthetic_case is None:
        if receipt.get("test_sha256") != SOURCE_FILE_SHA256["tests/test_final_state.py"]:
            raise GateError("structured Verifier receipt is not bound to the frozen assertion file")
    else:
        expected_synthetic_prefix = "synthetic-task131-" if identity_namespace == "TASK130" else "synthetic-task132-"
        if (synthetic_case.get("schema") != f"{identity_namespace}_SYNTHETIC_CASE_V1"
                or synthetic_case.get("phase") != phase
                or not str(synthetic_case.get("case_id", "")).startswith(expected_synthetic_prefix)
                or receipt.get("case_id") != synthetic_case.get("case_id")
                or receipt.get("test_sha256") != synthetic_case.get("test_file_sha256")):
            raise GateError("synthetic verifier receipt identity mismatch")
    xml_text = xml_path.read_text(encoding="utf-8", errors="strict")
    stdout = stdout_path.read_text(encoding="utf-8", errors="replace")
    rc_text = rc_path.read_text(encoding="ascii").strip()
    if not rc_text.isdecimal() or int(rc_text) != receipt.get("pytest_returncode"):
        raise GateError("pytest return-code artifact contradicts adapter receipt")
    if sha256_file(xml_path) != receipt.get("junit_sha256") or sha256_file(stdout_path) != receipt.get("stdout_sha256"):
        raise GateError("structured Verifier artifact SHA256 mismatch")
    classify_kwargs: dict[str, Any] = {}
    if synthetic_case is not None:
        classify_kwargs = {
            "expected_case_id_sha256": synthetic_case.get("expected_case_id_sha256"),
            "negative_absence_allowlist": synthetic_case.get("negative_absence_allowlist"),
        }
    parsed = contract.classify_result(
        junit_xml=xml_text, returncode=int(rc_text), stdout=stdout,
        phase=phase, expected_count=4, **classify_kwargs,
    )
    if (parsed.get("status") != expected or parsed.get("reward") != reward
            or receipt.get("classification") != parsed):
        raise GateError("host-side structured revalidation disagrees with adapter receipt")
    if reward_path.read_text(encoding="ascii").strip() != reward:
        raise GateError("reward file contradicts structured Verifier result")
    return {
        "phase": phase,
        "status": expected,
        "reward": reward,
        "testcases": parsed.get("junit", {}).get("tests"),
        "xml_sha256": sha256_file(xml_path),
        "console_sha256": sha256_file(stdout_path),
        "adapter_receipt_sha256": sha256_file(result_path),
        "reward_sha256": sha256_file(reward_path),
    }


def run_cpu_tests(repo_root: Path, log_path: Path) -> dict[str, Any]:
    """Run Task126-130 regressions plus the shared Task131 orchestration contracts."""
    suites = [
        repo_root / "handoff/task126/tests",
        repo_root / "handoff/task127/tests",
        repo_root / "handoff/task128/tests",
        repo_root / "handoff/task129/tests",
        repo_root / "handoff/task130/tests",
        repo_root / "handoff/task131/tests",
    ]
    codes = []
    with log_path.open("x", encoding="utf-8") as log:
        for suite in suites:
            result = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", str(suite), "-p", "test*.py", "-v"],
                cwd=repo_root, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                text=True, timeout=600, env=minimal_env(), check=False,
            )
            codes.append(result.returncode)
            if result.returncode:
                break
        log.flush()
        os.fsync(log.fileno())
    return {
        "status": "PASS" if len(codes) == len(suites) and all(code == 0 for code in codes) else "FAIL",
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "suites": [str(path.relative_to(repo_root)) for path in suites],
        "returncodes": codes,
        "log_path": str(log_path),
        "log_sha256": sha256_file(log_path),
    }


def load_contract(bundle_dir: Path):
    contract_path = bundle_dir / "task130_verifier_contract.py"
    spec = importlib.util.spec_from_file_location("task130_runtime_verifier_contract", contract_path)
    if spec is None or spec.loader is None:
        raise GateError("cannot import Task130 verifier contract")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def validate_runtime_interfaces(contract: Any) -> dict[str, Any]:
    """Fail before any formal Claim if the real contract/orchestrator APIs drift."""
    required = {
        "parse_console_summary": 1,
        "classify_result": 0,
    }
    observed: dict[str, str] = {}
    for name, positional_count in required.items():
        function = getattr(contract, name, None)
        if not callable(function):
            raise GateError(f"Verifier runtime API missing callable: {name}")
        try:
            signature = inspect.signature(function)
            if name == "parse_console_summary":
                signature.bind("pytest summary")
            else:
                signature.bind(
                    junit_xml="<testsuite />", returncode=0, stdout="", phase="pristine",
                    expected_case_id_sha256=[], negative_absence_allowlist={}, expected_count=4,
                )
        except (TypeError, ValueError) as exc:
            raise GateError(f"Verifier runtime API signature mismatch: {name}") from exc
        observed[name] = str(signature)
    error_type = getattr(contract, "VerifierContractError", None)
    if not isinstance(error_type, type) or not issubclass(error_type, Exception):
        raise GateError("Verifier runtime API missing VerifierContractError exception")
    for name, positional_args, required_kwargs in (
        ("validate_structured_verifier", [None, None, None], {
            "phase": "pristine", "expected": "VALID_NEGATIVE", "reward": "0",
            "synthetic_case": None,
        }),
        ("validate_stage", ["pristine", None, None], {"synthetic_case": None}),
    ):
        function = globals().get(name)
        if not callable(function):
            raise GateError(f"host runtime API missing callable: {name}")
        try:
            signature = inspect.signature(function)
            signature.bind(*positional_args, **required_kwargs)
        except (TypeError, ValueError) as exc:
            raise GateError(f"host runtime API signature mismatch: {name}") from exc
        observed[name] = str(signature)
    orchestration = globals().get("orchestrate_four_phases")
    if not callable(orchestration):
        raise GateError("host runtime API missing callable: orchestrate_four_phases")
    try:
        signature = inspect.signature(orchestration)
        signature.bind(
            prepare_phase=lambda _phase: {},
            execute_phase=lambda _phase, _context: {},
            validate_phase=lambda _phase, _result, _context: {},
            emit_event=lambda _event: None,
            persist_phase_result=lambda _phase, _result: None,
        )
    except (TypeError, ValueError) as exc:
        raise GateError("host runtime API signature mismatch: orchestrate_four_phases") from exc
    observed["orchestrate_four_phases"] = str(signature)
    return {
        "status": "PASS",
        "contract_module": getattr(contract, "__name__", type(contract).__name__),
        "required_api_signatures": observed,
        "orchestration_core": "orchestrate_four_phases",
    }


def probe(
    bundle_dir: Path,
    *,
    code_commit: str,
    repo_root: Path,
    helper: Any,
) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{40}", code_commit):
        raise GateError("probe requires the exact 40-character source commit")
    verify_git_identity(repo_root, code_commit)
    base = preflight(bundle_dir, helper)
    bundle_hash = base["runtime_bundle_manifest_sha256"]
    passed_receipt = TASK130_ROOT / "TASK130_REAL_DOCKER_PREFLIGHT.json"
    if passed_receipt.exists():
        raise GateError("a passing real Docker preflight already exists; reuse it for launch")
    attempt_id = preflight_attempt_id(code_commit, bundle_hash, time.time_ns())
    if not TASK130_ROOT.exists():
        TASK130_ROOT.mkdir(mode=0o700)
        write_exclusive_json(TASK130_ROOT / "TASK130_PROJECT.json", {
            "schema": "TASK130_PROJECT_V1", "task_id": TASK_ID,
            "created_at_utc": utc_now(), "source_commit": code_commit,
        })
    else:
        marker = json.loads((TASK130_ROOT / "TASK130_PROJECT.json").read_text(encoding="utf-8"))
        if marker.get("schema") != "TASK130_PROJECT_V1" or marker.get("task_id") != TASK_ID:
            raise GateError("Task130 workspace marker is invalid")
    attempt = PREFLIGHT_ROOT / "probes" / attempt_id
    if attempt.exists():
        raise GateError("this exact Docker preflight probe already exists; refusing rerun")
    attempt.mkdir(parents=True, mode=0o700)
    cpu_log = attempt / "cpu-tests.log"
    cpu_result = run_cpu_tests(repo_root, cpu_log)
    if cpu_result["status"] != "PASS":
        result = {
            "schema": "TASK130_DOCKER_PREFLIGHT_ATTEMPT_V1",
            "status": "PRECLAIM_BLOCKED_CPU_TESTS",
            "code_commit": code_commit,
            "preflight": base,
            "host_runtime_sha256": host_runtime_identity(repo_root),
            "cpu_tests": cpu_result,
            "docker_probe_started": False,
            "run_started_created": False,
        }
        write_exclusive_json(attempt / "probe_result.json", result)
        return result

    runtime, positive, staged = copy_runtime_assets(bundle_dir, TASK_SOURCE, attempt)
    pytest_deps_identity = stage_pytest_dependencies(attempt / "pytest_deps")
    staged["pytest_dependencies"] = pytest_deps_identity
    verify_staged_runtime(runtime, positive, base["runtime_bundle"])
    for name in ("run_pristine.sh", "run_reference.sh", "run_reset.sh"):
        script_text = (runtime / name).read_text(encoding="utf-8")
        if "python3 /task130/task130_snapshot_initial_state.py" not in script_text:
            raise GateError(f"stage script has a non-assembled snapshot path: {name}")
    if "bash /task130/solve.sh" not in (positive / "run_reference.sh").read_text(encoding="utf-8"):
        raise GateError("reference script does not invoke protected solution through bash")

    evidence = attempt / "probe_evidence"
    logs = attempt / "probe_logs"
    evidence.mkdir(mode=0o700)
    logs.mkdir(mode=0o700)
    command = container_argv(
        "probe", positive, TASK_SOURCE / "tests", evidence, logs,
        pristine_runtime_dir=runtime,
    )
    docker_root = Path(base["reusable_image"]["docker_root"])
    probe_result = run_container_once(
        command, phase="probe", log_path=logs / "docker_probe.log",
        docker_root=docker_root,
        baseline_free=base["reusable_image"]["docker_root_free_bytes"],
        timeout_seconds=PROBE_TIMEOUT_SECONDS,
        disk_log_path=logs / "docker_probe_disk.tsv",
    )
    probe_output = (logs / "docker_probe.log").read_text(encoding="utf-8", errors="replace").splitlines()
    probe_json = None
    for line in reversed(probe_output):
        try:
            candidate = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(candidate, dict) and candidate.get("status", "").startswith("DOCKER_ASSEMBLY_PROBE_"):
            probe_json = candidate
            break
    container_removed = not docker_output([
        "docker", "ps", "-aq", "--filter", f"name=^{CONTAINER_NAMES['probe']}$"
    ])
    if not container_removed:
        raise GateError("Task130 assembly probe container remains")
    source_after = verify_task_source(helper)
    task125_after = verify_task125_evidence(helper)
    unchanged = task125_after["sha256"] == base["task125_evidence_sha256"]
    status = (
        "DOCKER_ASSEMBLY_PREFLIGHT_PASS"
        if probe_result["returncode"] == 0 and probe_result["stop_reason"] is None
        and probe_json and probe_json.get("status") == "DOCKER_ASSEMBLY_PROBE_PASS"
        and container_removed and unchanged
        else "DOCKER_ASSEMBLY_PREFLIGHT_BLOCKED"
    )
    result = {
        "schema": "TASK130_DOCKER_PREFLIGHT_ATTEMPT_V1",
        "status": status,
        "checked_at_utc": utc_now(),
        "task_id": TASK_ID,
        "code_commit": code_commit,
        "host_runtime_sha256": host_runtime_identity(repo_root),
        "preflight": base,
        "cpu_tests": cpu_result,
        "runtime_mounts": {
            "production_mount_builder": "container_mount_args",
            "probe_container_argv_sha256": hashlib.sha256(json.dumps(command).encode()).hexdigest(),
            "runtime_path": str(runtime),
            "positive_runtime_path": str(positive),
            "tests_path": str(TASK_SOURCE / "tests"),
            "evidence_path": str(evidence),
            "logs_path": str(logs),
            "container_workdir": "/home/user",
            "pytest_dependency_mount": str(attempt / "pytest_deps"),
            "pytest_dependency_tree_sha256": pytest_deps_identity["tree_sha256"],
            "network_mode": "none",
        },
        "staged_runtime_identity": staged,
        "docker_probe": {
            "container_name": CONTAINER_NAMES["probe"],
            "container_returncode": probe_result["returncode"],
            "stop_reason": probe_result["stop_reason"],
            "container_removed": container_removed,
            "probe_output": probe_json,
            "log_sha256": probe_result["log_sha256"],
            "docker_root_free_after_bytes": probe_result["docker_root_free_bytes"],
            "docker_root_growth_bytes": probe_result["docker_root_growth_bytes"],
        },
        "task_source_unchanged_after_probe": source_after["tree_sha256"] == FROZEN_TREE_SHA256,
        "task125_evidence_unchanged_after_probe": unchanged,
        "run_started_created": False,
        "task_logic_executed_by_probe": False,
        "reference_solution_executed_by_probe": False,
        "verifier_executed_by_probe": False,
    }
    write_exclusive_json(attempt / "probe_result.json", result)
    if status == "DOCKER_ASSEMBLY_PREFLIGHT_PASS":
        write_exclusive_json(TASK130_ROOT / "TASK130_REAL_DOCKER_PREFLIGHT.json", result)
    return result


def validate_probe_receipt(path: Path, bundle_dir: Path, code_commit: str, helper: Any, repo_root: Path) -> dict[str, Any]:
    if not path.is_file():
        raise GateError("a passed real Docker preflight receipt is required")
    record = json.loads(path.read_text(encoding="utf-8"))
    expected_runtime = parse_runtime_manifest(bundle_dir)
    if record.get("status") != "DOCKER_ASSEMBLY_PREFLIGHT_PASS":
        raise GateError("Docker assembly preflight did not pass")
    if record.get("code_commit") != code_commit:
        raise GateError("preflight source commit differs from launch commit")
    if record.get("preflight", {}).get("runtime_bundle") != expected_runtime:
        raise GateError("runtime bundle differs from the probed bundle")
    if record.get("preflight", {}).get("runtime_bundle_manifest_sha256") != sha256_file(bundle_dir / RUNTIME_MANIFEST_NAME):
        raise GateError("runtime manifest differs from the probed manifest")
    deps_path = Path(record["runtime_mounts"]["pytest_dependency_mount"])
    deps_identity = verify_pytest_dependencies(
        deps_path,
        record.get("staged_runtime_identity", {}).get("pytest_dependencies"),
    )
    if deps_identity["tree_sha256"] != record["runtime_mounts"].get("pytest_dependency_tree_sha256"):
        raise GateError("pytest dependency tree differs from the real Docker probe")
    if record.get("host_runtime_sha256") != host_runtime_identity(repo_root):
        raise GateError("host runtime differs from the probed host runtime")
    if not record.get("docker_probe", {}).get("container_removed"):
        raise GateError("preflight probe container cleanup was not verified")
    if not record.get("task125_evidence_unchanged_after_probe"):
        raise GateError("Task125 evidence changed during the preflight probe")
    source = verify_task_source(helper)
    if record.get("preflight", {}).get("task_source", {}).get("tree_sha256") != source["tree_sha256"]:
        raise GateError("frozen task source differs from the probed source")
    return record


def validate_engineering_e2e_receipt(
    path: Path,
    bundle_dir: Path,
    repo_root: Path,
    code_commit: str,
) -> dict[str, Any]:
    """Require Task131's production-core four-phase Docker E2E before any Claim."""
    if not path.is_file():
        raise GateError("a passing Task131 full-pipeline E2E receipt is required")
    record = json.loads(path.read_text(encoding="utf-8"))
    if (record.get("schema") != "TASK131_FULL_PIPELINE_E2E_V1"
            or record.get("status") != "TASK131_FULL_ORCHESTRATION_ENGINEERING_PASS"):
        raise GateError("Task131 full orchestration E2E did not pass")
    pipeline = record.get("pipeline", {})
    if (pipeline.get("phase_sequence") != list(PHASE_SEQUENCE)
            or pipeline.get("phase_started_count") != 4
            or pipeline.get("phase_validated_count") != 4
            or pipeline.get("summary_revalidation") != "PASS"
            or pipeline.get("summary_status") != "TASK131_SYNTHETIC_ENGINEERING_PASS"
            or pipeline.get("snapshot_comparisons") != {phase: True for phase in PHASE_SEQUENCE[1:]}):
        raise GateError("Task131 four-phase pipeline evidence is incomplete or inconsistent")
    if record.get("network") != "none" or record.get("gpu") is not False:
        raise GateError("Task131 E2E resource isolation differs from the contract")
    if record.get("formal_claim_created") is not False or record.get("run_started_created") is not False:
        raise GateError("synthetic Task131 E2E improperly created a formal run")
    if record.get("code_commit") != code_commit:
        raise GateError("engineering E2E code commit differs from the launch commit")
    if record.get("source_checkout") != {"head": code_commit, "working_tree": "clean"}:
        raise GateError("Task131 E2E did not attest the exact clean source checkout")
    cpu = record.get("cpu_tests", {})
    if (cpu.get("status") != "PASS" or cpu.get("python_version") != "3.12.14"
            or cpu.get("returncodes") != [0, 0, 0, 0, 0, 0]):
        raise GateError("Task131 fixed-Python CPU regressions did not pass")
    log_path = path.parent / "cpu-tests.log"
    if not log_path.is_file() or sha256_file(log_path) != cpu.get("log_sha256"):
        raise GateError("Task131 E2E CPU regression log is missing or changed")
    current_host_identity = host_runtime_identity(repo_root)
    if record.get("host_runtime_identity") != current_host_identity:
        raise GateError("Task131 source/test identity differs from the E2E-tested version")
    expected_runtime = parse_runtime_manifest(bundle_dir)
    runtime_identity = record.get("runtime_identity", {})
    if runtime_identity.get("runtime_files_sha256") != expected_runtime:
        raise GateError("runtime bundle differs from the Task131 E2E-tested version")
    if runtime_identity.get("runtime_manifest_sha256") != sha256_file(bundle_dir / RUNTIME_MANIFEST_NAME):
        raise GateError("runtime manifest differs from the Task131 E2E-tested version")
    summary_relative = pipeline.get("summary_relative_path")
    if not isinstance(summary_relative, str) or Path(summary_relative).is_absolute() or ".." in Path(summary_relative).parts:
        raise GateError("Task131 synthetic summary path is invalid")
    summary_path = path.parent / summary_relative
    if not summary_path.is_file() or sha256_file(summary_path) != pipeline.get("summary_sha256"):
        raise GateError("Task131 synthetic summary is missing or changed")
    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GateError("Task131 synthetic summary cannot be parsed") from exc
    if validate_pipeline_summary(summary).get("synthetic_only") is not True:
        raise GateError("Task131 persisted summary is not explicitly synthetic")
    if (summary.get("schema") != "TASK131_SYNTHETIC_SUMMARY_V1"
            or summary.get("status") != "TASK131_SYNTHETIC_ENGINEERING_PASS"
            or summary.get("phase_results", {}).get("pristine", {}).get("verifier", {}).get("reward") != "0"
            or summary.get("phase_results", {}).get("reference", {}).get("verifier", {}).get("reward") != "1"
            or pipeline.get("phase_statuses") != {
                phase: summary["phase_results"][phase]["validation_status"]
                for phase in PHASE_SEQUENCE
            }
            or pipeline.get("pristine_reward") != "0"
            or pipeline.get("reference_reward") != "1"):
        raise GateError("Task131 synthetic receipt contradicts its persisted phase summary")
    events_relative = pipeline.get("events_relative_path")
    if not isinstance(events_relative, str) or Path(events_relative).is_absolute() or ".." in Path(events_relative).parts:
        raise GateError("Task131 synthetic event path is invalid")
    events_path = path.parent / events_relative
    if not events_path.is_file() or sha256_file(events_path) != pipeline.get("events_sha256"):
        raise GateError("Task131 synthetic events are missing or changed")
    events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line]
    if ([event.get("phase") for event in events if event.get("event") == "phase_started"]
            != list(PHASE_SEQUENCE)
            or [event.get("phase") for event in events if event.get("event") == "phase_validated"]
            != list(PHASE_SEQUENCE)
            or len(events) != 2 * len(PHASE_SEQUENCE)
            or any(event.get("engineering_only") is not True for event in events)
            or any(event.get("event") not in {"phase_started", "phase_validated"} for event in events)):
        raise GateError("Task131 phase event chain is incomplete or out of order")
    if (record.get("docker_root_free_after_bytes", 0) <= MIN_DOCKER_FREE_BYTES
            or record.get("docker_root_growth_bytes", GROWTH_STOP_BYTES) >= GROWTH_STOP_BYTES):
        raise GateError("Task131 engineering E2E crossed the Docker storage safety limits")
    deps = runtime_identity.get("pytest_dependencies", {})
    if (deps.get("distributions") != PINNED_VERIFIER_DISTRIBUTIONS
            or deps.get("source_python") != "3.12.14"
            or deps.get("network_downloads") != 0):
        raise GateError("Task131 E2E pytest dependency contract differs from the pinned runtime")
    return {
        "status": record["status"],
        "code_commit": record.get("code_commit"),
        "receipt_sha256": sha256_file(path),
        "runtime_bundle_manifest_sha256": runtime_identity["runtime_manifest_sha256"],
        "pytest_dependency_tree_sha256": deps.get("tree_sha256"),
        "scenario_count": len(PHASE_SEQUENCE),
        "cpu_log_sha256": cpu["log_sha256"],
    }


def write_result(root: Path, name: str, value: Any) -> None:
    write_exclusive_json(root / name, value)


def launch(
    bundle_dir: Path,
    *,
    code_commit: str,
    probe_record_path: Path,
    e2e_record_path: Path,
    repo_root: Path,
    helper: Any,
) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{40}", code_commit):
        raise GateError("launch requires the exact source commit")
    verify_git_identity(repo_root, code_commit)
    checks = preflight(bundle_dir, helper)
    e2e_record = validate_engineering_e2e_receipt(
        e2e_record_path, bundle_dir, repo_root, code_commit,
    )
    probe_record = validate_probe_receipt(probe_record_path, bundle_dir, code_commit, helper, repo_root)
    if e2e_record["pytest_dependency_tree_sha256"] != probe_record["runtime_mounts"].get("pytest_dependency_tree_sha256"):
        raise GateError("Task130 pytest dependency tree differs from the tested E2E runtime")
    runtime = Path(probe_record["runtime_mounts"]["runtime_path"])
    positive = Path(probe_record["runtime_mounts"]["positive_runtime_path"])
    verify_staged_runtime(runtime, positive, checks["runtime_bundle"])
    contract = load_contract(bundle_dir)
    interface_identity = validate_runtime_interfaces(contract)
    if RUN_ROOT.exists():
        raise GateError("Task130 run root already exists; one-shot run will not be reused")
    if TASK130_ROOT.exists() and not (TASK130_ROOT / "TASK130_PROJECT.json").is_file():
        raise GateError("Task130 project root identity is missing")

    # Preparing the unique output root occurs only after CPU tests and the real
    # mount probe have passed. RUN_STARTED is written after another identity check.
    RUN_ROOT.mkdir(mode=0o700)
    (RUN_ROOT / "logs").mkdir(mode=0o700)
    (RUN_ROOT / "evidence").mkdir(mode=0o700)
    (RUN_ROOT / "runs").mkdir(mode=0o700)
    (RUN_ROOT / "events.jsonl").open("x", encoding="utf-8").close()
    try:
        active_phase = "final_precheck"
        precheck = {
            "schema": "TASK130_FINAL_PRECHECK_V1",
            "checked_at_utc": utc_now(),
            "code_commit": code_commit,
            "preflight_receipt_sha256": sha256_file(probe_record_path),
            "engineering_e2e_receipt_sha256": e2e_record["receipt_sha256"],
            "engineering_e2e_code_commit": e2e_record["code_commit"],
            "preflight_receipt_status": probe_record["status"],
            "runtime_bundle_manifest_sha256": checks["runtime_bundle_manifest_sha256"],
            "runtime_interfaces": interface_identity,
            "host_runtime_sha256": host_runtime_identity(repo_root),
            "task_source": checks["task_source"],
            "task125_evidence_files_checked": checks["task125_evidence_files_checked"],
            "reusable_image": checks["reusable_image"],
            "runtime_mounts": probe_record["runtime_mounts"],
            "scope": checks["scope"],
            "resources": checks["resource_limits"],
        }
        write_exclusive_json(RUN_ROOT / "PRECHECK.json", precheck)
        # Last fail-closed identity checks immediately before RUN_STARTED.
        verify_task_source(helper)
        before = verify_task125_evidence(helper)
        if before["sha256"] != checks["task125_evidence_sha256"]:
            raise GateError("Task125 evidence changed after preflight")
        current_image = verify_image_and_daemon()
        if current_image["image_id"] != IMAGE_ID or current_image["docker_root"] != checks["reusable_image"]["docker_root"]:
            raise GateError("Docker image or daemon identity changed after preflight")
        baseline_free = current_image["docker_root_free_bytes"]
        if baseline_free <= WARNING_DOCKER_FREE_BYTES:
            raise GateError("Docker root crossed the pre-run warning floor")
        write_exclusive_json(RUN_ROOT / "TASK130_QUALIFICATION_CLAIM.json", {
            "schema": "TASK130_ENV_QUALIFICATION_CLAIM_V1",
            "created_at_utc": utc_now(),
            "task_id": TASK_ID,
            "authorized_stages": ["PRISTINE", "REFERENCE_POSITIVE", "RESET_01", "RESET_02"],
            "one_shot": True,
            "retry": False,
            "resume": False,
            "source_commit": code_commit,
            "source_tree_sha256": checks["task_source"]["tree_sha256"],
            "runtime_bundle_sha256": checks["runtime_bundle_manifest_sha256"],
            "pytest_dependency_tree_sha256": probe_record["runtime_mounts"]["pytest_dependency_tree_sha256"],
            "engineering_e2e_receipt_sha256": e2e_record["receipt_sha256"],
            "engineering_e2e_code_commit": e2e_record["code_commit"],
            "image_id": IMAGE_ID,
            "task125_source_status": "CLOSED; image reused only",
            "task126_status": "FAILED / ONE_SHOT_CONSUMED; immutable",
            "task127_status": "FAILED / ONE_SHOT_CONSUMED; immutable",
            "task128_status": "FAILED / ONE_SHOT_CONSUMED; immutable",
            "task129_status": "FAILED / ONE_SHOT_CONSUMED; immutable",
        })
        write_exclusive_json(RUN_ROOT / "RUN_STARTED.json", {
            "schema": "TASK130_RUN_STARTED_V1",
            "started_at_utc": utc_now(),
            "task_id": TASK_ID,
            "task_index": TASK_INDEX,
            "run_root": str(RUN_ROOT),
            "code_commit": code_commit,
            "task_source_tree_sha256": checks["task_source"]["tree_sha256"],
            "image_id": IMAGE_ID,
            "preflight_receipt_sha256": sha256_file(probe_record_path),
            "engineering_e2e_receipt_sha256": e2e_record["receipt_sha256"],
            "runtime_bundle_manifest_sha256": checks["runtime_bundle_manifest_sha256"],
            "pytest_dependency_tree_sha256": probe_record["runtime_mounts"]["pytest_dependency_tree_sha256"],
            "host_runtime_sha256": host_runtime_identity(repo_root),
            "execution_budget": {
                "pristine_instances": 1, "reference_instances": 1,
                "reset_instances": 2, "models": 0, "gpu": 0,
                "builds": 0, "pulls": 0, "automatic_retries": 0,
            },
        })
        append_event(RUN_ROOT / "events.jsonl", {
            "event": "run_started", "at_utc": utc_now(), "code_commit": code_commit,
            "preflight_receipt_sha256": sha256_file(probe_record_path),
        })

        baseline_task125 = before["sha256"]

        def prepare_phase(phase: str) -> dict[str, Any]:
            nonlocal active_phase
            active_phase = phase
            stage, evidence, logs = create_phase_dirs(RUN_ROOT, phase)
            command = container_argv(
                phase, positive if phase == "reference" else runtime,
                TASK_SOURCE / "tests", evidence, logs,
            )
            return {
                "stage": stage,
                "evidence": evidence,
                "logs": logs,
                "command": command,
                "event_fields": {
                "container_name": CONTAINER_NAMES[phase],
                "network": network_mode_for_phase(phase),
                "container_argv_sha256": hashlib.sha256(json.dumps(command).encode()).hexdigest(),
                },
            }

        def execute_phase(phase: str, context: dict[str, Any]) -> dict[str, Any]:
            result = run_container_once(
                context["command"], phase=phase,
                log_path=RUN_ROOT / "logs" / f"{phase}.log",
                docker_root=Path(checks["reusable_image"]["docker_root"]),
                baseline_free=baseline_free, timeout_seconds=PHASE_TIMEOUT_SECONDS,
                disk_log_path=RUN_ROOT / "logs" / f"{phase}-disk.tsv",
            )
            result["evidence_dir"] = str(context["evidence"])
            result["logs_dir"] = str(context["logs"])
            return result

        def validate_phase(phase: str, result: dict[str, Any], _context: dict[str, Any]) -> dict[str, Any]:
            return validate_stage(phase, result, contract)

        def emit_pipeline_event(event: dict[str, Any]) -> None:
            append_event(RUN_ROOT / "events.jsonl", event | {"at_utc": utc_now()})

        def persist_phase_result(phase: str, record: dict[str, Any]) -> None:
            write_exclusive_json(
                RUN_ROOT / "evidence" / f"{phase.upper().replace('-', '_')}_RESULT.json",
                record,
            )

        pipeline = orchestrate_four_phases(
            prepare_phase=prepare_phase,
            execute_phase=execute_phase,
            validate_phase=validate_phase,
            emit_event=emit_pipeline_event,
            persist_phase_result=persist_phase_result,
        )
        phase_results = pipeline["phase_results"]
        comparisons = pipeline["comparison_to_pristine"]
        after = verify_task125_evidence(helper)
        if after["sha256"] != baseline_task125:
            raise GateError("Task125 immutable evidence changed during Task130")
        final_free = free_space_bytes(Path(checks["reusable_image"]["docker_root"]))
        leftovers = docker_output([
            "docker", "ps", "-aq", "--filter", f"label={TASK130_LABEL_KEY}={TASK130_LABEL}"
        ])
        if leftovers:
            raise GateError("Task130 labelled container remains after qualification")

        identity = {
            "schema": "TASK130_ENV_IDENTITY_V1",
            "status": "TASK130_SINGLE_ENV_QUALIFIED",
            "task_id": TASK_ID,
            "task_index": TASK_INDEX,
            "source_tree_sha256": checks["task_source"]["tree_sha256"],
            "image_id": IMAGE_ID,
            "image_tag": IMAGE_TAG,
            "runtime_bundle_manifest_sha256": checks["runtime_bundle_manifest_sha256"],
            "staged_runtime_identity": probe_record["staged_runtime_identity"],
            "verifier_sha256": SOURCE_FILE_SHA256["tests/test.sh"],
            "verifier_test_file_sha256": SOURCE_FILE_SHA256["tests/test_final_state.py"],
            "task125_evidence_unchanged": True,
        }
        summary = build_pipeline_summary(pipeline, {
            "completed_at_utc": utc_now(),
            "task_id": TASK_ID,
            "task_index": TASK_INDEX,
            "code_commit": code_commit,
            "run_started_sha256": sha256_file(RUN_ROOT / "RUN_STARTED.json"),
            "precheck_sha256": sha256_file(RUN_ROOT / "PRECHECK.json"),
            "preflight_receipt_sha256": sha256_file(probe_record_path),
            "task125_immutable_files_checked_before_and_after": after["files_checked"],
            "task125_evidence_unchanged": True,
            "docker_root_free_before_bytes": baseline_free,
            "docker_root_free_after_bytes": final_free,
            "task130_remaining_container_count": 0,
            "docker_builds": 0,
            "docker_pulls": 0,
            "models": 0,
            "gpu": 0,
        })
        pristine = phase_results["pristine"]
        reference = phase_results["reference"]
        reset = summary["reset"]
        write_result(RUN_ROOT, "TASK130_PRISTINE_RESULT.json", pristine)
        write_result(RUN_ROOT, "TASK130_REFERENCE_RESULT.json", reference)
        write_result(RUN_ROOT, "TASK130_RESET_RESULT.json", reset)
        write_result(RUN_ROOT, "TASK130_ENV_IDENTITY.json", identity)
        summary_validation = write_and_revalidate_summary(RUN_ROOT / "summary.json", summary)
        append_event(RUN_ROOT / "events.jsonl", {
            "event": "run_completed", "at_utc": utc_now(), "status": summary["status"],
            "summary_sha256": summary_validation["summary_sha256"],
        })
        return summary
    except BaseException as exc:
        failure = {
            "schema": "TASK130_FAILURE_V1",
            "failed_at_utc": utc_now(),
            "task_id": TASK_ID,
            "run_root": str(RUN_ROOT),
            "stage": locals().get("active_phase", "launch_initialization"),
            "exception_type": type(exc).__name__,
            "reason": str(exc)[:1000],
            "run_started": (RUN_ROOT / "RUN_STARTED.json").is_file(),
            "one_shot_rule": "No retry, resume, or replacement instance.",
        }
        if RUN_ROOT.exists() and not (RUN_ROOT / "FAILURE.json").exists():
            try:
                write_exclusive_json(RUN_ROOT / "FAILURE.json", failure)
                append_event(RUN_ROOT / "events.jsonl", {
                    "event": "run_failed", "at_utc": utc_now(),
                    "exception_type": type(exc).__name__, "reason": str(exc)[:500],
                })
            except Exception:
                pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("preflight", "probe", "launch"), required=True)
    parser.add_argument("--bundle-dir", type=Path, required=True)
    parser.add_argument("--code-commit", default="UNSET")
    parser.add_argument("--probe-record", type=Path)
    parser.add_argument("--e2e-record", type=Path)
    parser.add_argument("--repo-root", type=Path, default=repo_root_from_runner())
    args = parser.parse_args()
    try:
        helper = import_task126_helper(args.repo_root)
        if args.mode == "preflight":
            result = preflight(args.bundle_dir, helper)
        elif args.mode == "probe":
            result = probe(args.bundle_dir, code_commit=args.code_commit, repo_root=args.repo_root, helper=helper)
        else:
            if args.probe_record is None:
                raise GateError("launch requires --probe-record from the passing real Docker probe")
            if args.e2e_record is None:
                raise GateError("launch requires --e2e-record from the passing synthetic Docker E2E")
            result = launch(
                args.bundle_dir, code_commit=args.code_commit,
                probe_record_path=args.probe_record, e2e_record_path=args.e2e_record,
                repo_root=args.repo_root, helper=helper,
            )
        print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False))
        return 0 if result.get("status") in {
            "TASK130_PREFLIGHT_PASS", "DOCKER_ASSEMBLY_PREFLIGHT_PASS", "TASK130_SINGLE_ENV_QUALIFIED"
        } else 2
    except Exception as exc:
        run_started = (RUN_ROOT / "RUN_STARTED.json").is_file()
        claim_created = (RUN_ROOT / "TASK130_QUALIFICATION_CLAIM.json").is_file()
        status = (
            "TASK130_FAILED_ONE_SHOT"
            if args.mode == "launch" and (claim_created or run_started)
            else "PRECLAIM_BLOCKED"
        )
        print(json.dumps({
            "status": status,
            "error_type": type(exc).__name__,
            "reason": str(exc)[:1000],
            "run_root_exists": RUN_ROOT.exists(),
            "claim_created": claim_created,
            "run_started_exists": run_started,
        }, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
