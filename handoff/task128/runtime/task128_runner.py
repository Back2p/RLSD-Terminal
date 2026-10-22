#!/usr/bin/env python3
"""Task128 one-task Docker qualification with a real pre-RUN_STARTED mount probe."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
from typing import Any


TASK_ID = "task_000000_f592bd63"
TASK_INDEX = 134
TASK_SOURCE = Path(
    "/mnt/data/ywj/formal_v22_endless_scale_v22/source_batch_01/task_000000_f592bd63"
)
TASK125_ROOT = Path("/mnt/data/ywj/task125_f592bd63_20261022")
TASK128_ROOT = Path("/mnt/data/ywj/task128_f592bd63_20261022")
RUN_ROOT = TASK128_ROOT / "run"
PREFLIGHT_ROOT = TASK128_ROOT / "preflight"
IMAGE_ID = "sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334"
IMAGE_TAG = "rlsd-task125/f592bd63:repair1"
FROZEN_TREE_SHA256 = "354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245"
SOLUTION_SHA256 = "c586c1958360dfb080870e71d66135c5ee0af4b71f498fc5b2f2e49fc5a81fef"
TASK125_LABEL = "task125-f592bd63-20261022"
TASK128_LABEL = "task128-f592bd63-20261022"
TASK128_LABEL_KEY = "org.rlsd.task128"
CONTAINER_NAMES = {
    "probe": "task128-f592bd63-assembly-probe",
    "pristine": "task128-f592bd63-pristine",
    "reference": "task128-f592bd63-reference",
    "reset-01": "task128-f592bd63-reset-01",
    "reset-02": "task128-f592bd63-reset-02",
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
    "task128_snapshot_initial_state.py",
    "task128_verifier_contract.py",
    "task128_assembly_probe.py",
    "task128_verifier_adapter.py",
}
RUNTIME_MANIFEST_NAME = "TASK128_RUNTIME_BUNDLE_SHA256SUMS.txt"
PINNED_TASK126_HELPER_SHA256 = "4777c5fe465b53c6d1623d34d3fcfa175e7ed8ef0e527e7734512586bcf82fbb"
PINNED_TASK126_CONTRACT_SHA256 = "2199804c060c84a700beb604967e8a28b603e8cb0cce53e5b596ece8a6882744"
PINNED_VERIFIER_DISTRIBUTIONS = {
    "pytest": "8.4.1",
    "pluggy": "1.6.0",
    "iniconfig": "2.3.0",
    "packaging": "25.0",
    "pygments": "2.19.2",
}
PYTEST_DEPS_MANIFEST = "TASK128_PYTEST_DEPS_V1"
PYTEST_DEPS_FILENAME = "TASK128_PYTEST_DEPS.json"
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
        raise GateError("Task128 pinned pytest dependency manifest is missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != PYTEST_DEPS_MANIFEST or manifest.get("distributions") != PINNED_VERIFIER_DISTRIBUTIONS:
        raise GateError("Task128 pytest dependency manifest differs from the pinned contract")
    tree_hash = source_tree_sha256(root)
    if expected is not None and expected.get("tree_sha256") != tree_hash:
        raise GateError("staged Task128 pytest dependency tree changed")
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
    spec = importlib.util.spec_from_file_location("task128_pinned_task126_helper", helper_path)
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
        raise GateError("Task128 runtime manifest is missing")
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split("  ", 1)
        if len(parts) != 2:
            raise GateError("malformed Task128 runtime manifest")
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
        "docker", "ps", "-aq", "--filter", f"label={TASK128_LABEL_KEY}={TASK128_LABEL}"
    ])
    if existing:
        raise GateError("Task128-labelled container already exists")
    name_collisions = []
    for name in CONTAINER_NAMES.values():
        found = docker_output(["docker", "ps", "-aq", "--filter", f"name=^{name}$"])
        if found:
            name_collisions.append(name)
    if name_collisions:
        raise GateError("Task128 container name collision")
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
        "task128_container_count": 0,
        "docker_root_free_bytes": free_space_bytes(docker_root),
    }


def preflight(bundle_dir: Path, helper: Any) -> dict[str, Any]:
    if RUN_ROOT.exists():
        raise GateError("Task128 run root exists; refusing reuse or overwrite")
    if not TASK128_ROOT.parent.is_dir() or not os.access(TASK128_ROOT.parent, os.W_OK):
        raise GateError("Task128 parent output directory is unavailable or not writable")
    if TASK128_ROOT.exists() and not (TASK128_ROOT / "TASK128_PROJECT.json").is_file():
        raise GateError("Task128 workspace exists without its identity marker")
    if TASK128_ROOT.exists():
        marker = json.loads((TASK128_ROOT / "TASK128_PROJECT.json").read_text(encoding="utf-8"))
        if marker.get("task_id") != TASK_ID or marker.get("schema") != "TASK128_PROJECT_V1":
            raise GateError("Task128 workspace identity marker mismatch")
    source = verify_task_source(helper)
    task125 = verify_task125_evidence(helper)
    bundle = parse_runtime_manifest(bundle_dir)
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
        "schema": "TASK128_PREFLIGHT_V1",
        "status": "TASK128_PREFLIGHT_PASS",
        "checked_at_utc": utc_now(),
        "task_id": TASK_ID,
        "task_index": TASK_INDEX,
        "task_source": source,
        "task125_evidence_files_checked": task125["files_checked"],
        "task125_evidence_sha256": task125["sha256"],
        "reusable_image": daemon,
        "runtime_bundle": bundle,
        "runtime_bundle_manifest_sha256": sha256_file(bundle_dir / RUNTIME_MANIFEST_NAME),
        "run_root_absent": True,
        "task128_parent_writable": True,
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
) -> list[str]:
    """Single production mount contract shared by probe and all stages."""
    pytest_deps = runtime_dir.parent / "pytest_deps"
    verify_pytest_dependencies(pytest_deps)
    return [
        "--mount", f"type=bind,src={runtime_dir.resolve()},dst=/task128,readonly",
        "--mount", f"type=bind,src={task_tests.resolve()},dst=/tests,readonly",
        "--mount", f"type=bind,src={pytest_deps.resolve()},dst=/task128-deps,readonly",
        "--mount", f"type=bind,src={evidence_dir.resolve()},dst=/evidence",
        "--mount", f"type=bind,src={logs_dir.resolve()},dst=/logs",
        "--workdir", "/home/user",
    ]


def network_mode_for_phase(phase: str) -> str:
    """No Task128 phase performs package installation or needs external access."""
    if phase in {"probe", "pristine", "reference", "reset-01", "reset-02"}:
        return "none"
    raise GateError(f"unsupported Task128 container phase: {phase}")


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
        "--label", f"{TASK128_LABEL_KEY}={TASK128_LABEL}",
        "--label", f"{TASK128_LABEL_KEY}.phase={phase}",
        "--cpus=1", "--memory=2g", "--pids-limit=256",
        "--network", network_mode_for_phase(phase),
        "--cap-drop=NET_RAW", "--security-opt=no-new-privileges",
        "--env", "CUDA_VISIBLE_DEVICES=",
        "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--env", "PYTHONPATH=/task128-deps",
        "--env", "PYTHONNOUSERSITE=1",
        "--env", "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
    ]
    common.extend(container_mount_args(runtime_dir, task_tests, evidence_dir, logs_dir))
    if phase == "probe":
        if pristine_runtime_dir is None:
            raise GateError("probe requires the separate pristine runtime mount")
        common.extend([
            "--mount",
            f"type=bind,src={pristine_runtime_dir.resolve()},dst=/task128-pristine,readonly",
        ])
        command = ["-c", "exec python3 /task128/task128_assembly_probe.py"]
    else:
        script = {
            "pristine": "/task128/run_pristine.sh",
            "reference": "/task128/run_reference.sh",
            "reset-01": "/task128/run_reset.sh",
            "reset-02": "/task128/run_reset.sh",
        }.get(phase)
        if script is None:
            raise GateError(f"unknown Task128 phase: {phase}")
        command = [script]
    return common + ["--entrypoint", "/bin/bash", IMAGE_ID] + command


def host_runtime_identity(repo_root: Path) -> dict[str, str]:
    paths = {
        "task128_runner.py": Path(__file__).resolve(),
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
        raise GateError("Task128 private reference copy hash mismatch")
    hashes = {name: sha256_file(runtime / name) for name in sorted(verify)}
    positive_hashes = {name: sha256_file(positive / name) for name in sorted(verify)}
    if hashes != positive_hashes:
        raise GateError("runtime and positive runtime differ in shared files")
    if sha256_file(runtime / "test_initial_state.py") != SOURCE_FILE_SHA256["environment/test_initial_state.py"]:
        raise GateError("Task128 initial-state test copy hash mismatch")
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


def stop_owned_container(name: str, log: Any) -> bool:
    result = subprocess.run(
        ["docker", "inspect", "--format", f'{{{{index .Config.Labels "{TASK128_LABEL_KEY}"}}}}', name],
        check=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, timeout=15, env=minimal_env(),
    )
    if result.returncode or result.stdout.strip() != TASK128_LABEL:
        return False
    subprocess.run(
        ["docker", "stop", "--time", "10", name], check=False,
        stdout=log, stderr=subprocess.STDOUT, timeout=20, env=minimal_env(),
    )
    return True


def stop_process_group(child: subprocess.Popen[Any], name: str, log: Any) -> None:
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
    stop_owned_container(name, log)


def run_container_once(
    command: list[str],
    *,
    phase: str,
    log_path: Path,
    docker_root: Path,
    baseline_free: int,
    timeout_seconds: int,
    disk_log_path: Path,
) -> dict[str, Any]:
    name = CONTAINER_NAMES[phase]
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
                    stop_process_group(child, name, log)
                    break
                time.sleep(2)
        except BaseException:
            stop_process_group(child, name, log)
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
            stop_owned_container(name, cleanup_log)
        raise GateError(f"Task128 container remains after phase: {phase}")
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


def validate_stage(phase: str, result: dict[str, Any], helper: Any, contract: Any) -> dict[str, Any]:
    if result["returncode"] != 0 or result["stop_reason"] is not None:
        raise GateError(f"container phase failed: {phase}, rc={result['returncode']}, stop={result['stop_reason']}")
    return helper.validate_container_stage(phase, {
        "returncode": result["returncode"],
        "stop_reason": result["stop_reason"],
        "evidence_dir": result["evidence_dir"],
        "logs_dir": result["logs_dir"],
    }, contract)


def run_cpu_tests(repo_root: Path, log_path: Path) -> dict[str, Any]:
    """Run Task126/127 regressions and Task128 offline-runner contracts."""
    suites = [
        repo_root / "handoff/task126/tests",
        repo_root / "handoff/task127/tests",
        repo_root / "handoff/task128/tests",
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
    contract_path = bundle_dir / "task128_verifier_contract.py"
    spec = importlib.util.spec_from_file_location("task128_runtime_verifier_contract", contract_path)
    if spec is None or spec.loader is None:
        raise GateError("cannot import Task128 verifier contract")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def probe(
    bundle_dir: Path,
    *,
    code_commit: str,
    repo_root: Path,
    helper: Any,
) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{40}", code_commit):
        raise GateError("probe requires the exact 40-character source commit")
    base = preflight(bundle_dir, helper)
    bundle_hash = base["runtime_bundle_manifest_sha256"]
    passed_receipt = TASK128_ROOT / "TASK128_REAL_DOCKER_PREFLIGHT.json"
    if passed_receipt.exists():
        raise GateError("a passing real Docker preflight already exists; reuse it for launch")
    attempt_id = preflight_attempt_id(code_commit, bundle_hash, time.time_ns())
    if not TASK128_ROOT.exists():
        TASK128_ROOT.mkdir(mode=0o700)
        write_exclusive_json(TASK128_ROOT / "TASK128_PROJECT.json", {
            "schema": "TASK128_PROJECT_V1", "task_id": TASK_ID,
            "created_at_utc": utc_now(), "source_commit": code_commit,
        })
    else:
        marker = json.loads((TASK128_ROOT / "TASK128_PROJECT.json").read_text(encoding="utf-8"))
        if marker.get("schema") != "TASK128_PROJECT_V1" or marker.get("task_id") != TASK_ID:
            raise GateError("Task128 workspace marker is invalid")
    attempt = PREFLIGHT_ROOT / "probes" / attempt_id
    if attempt.exists():
        raise GateError("this exact Docker preflight probe already exists; refusing rerun")
    attempt.mkdir(parents=True, mode=0o700)
    cpu_log = attempt / "cpu-tests.log"
    cpu_result = run_cpu_tests(repo_root, cpu_log)
    if cpu_result["status"] != "PASS":
        result = {
            "schema": "TASK128_DOCKER_PREFLIGHT_ATTEMPT_V1",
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
        if "python3 /task128/task128_snapshot_initial_state.py" not in script_text:
            raise GateError(f"stage script has a non-assembled snapshot path: {name}")
    if "bash /task128/solve.sh" not in (positive / "run_reference.sh").read_text(encoding="utf-8"):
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
        raise GateError("Task128 assembly probe container remains")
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
        "schema": "TASK128_DOCKER_PREFLIGHT_ATTEMPT_V1",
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
        write_exclusive_json(TASK128_ROOT / "TASK128_REAL_DOCKER_PREFLIGHT.json", result)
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


def write_result(root: Path, name: str, value: Any) -> None:
    write_exclusive_json(root / name, value)


def launch(
    bundle_dir: Path,
    *,
    code_commit: str,
    probe_record_path: Path,
    repo_root: Path,
    helper: Any,
) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{40}", code_commit):
        raise GateError("launch requires the exact source commit")
    checks = preflight(bundle_dir, helper)
    probe_record = validate_probe_receipt(probe_record_path, bundle_dir, code_commit, helper, repo_root)
    runtime = Path(probe_record["runtime_mounts"]["runtime_path"])
    positive = Path(probe_record["runtime_mounts"]["positive_runtime_path"])
    verify_staged_runtime(runtime, positive, checks["runtime_bundle"])
    if RUN_ROOT.exists():
        raise GateError("Task128 run root already exists; one-shot run will not be reused")
    if TASK128_ROOT.exists() and not (TASK128_ROOT / "TASK128_PROJECT.json").is_file():
        raise GateError("Task128 project root identity is missing")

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
            "schema": "TASK128_FINAL_PRECHECK_V1",
            "checked_at_utc": utc_now(),
            "code_commit": code_commit,
            "preflight_receipt_sha256": sha256_file(probe_record_path),
            "preflight_receipt_status": probe_record["status"],
            "runtime_bundle_manifest_sha256": checks["runtime_bundle_manifest_sha256"],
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
        write_exclusive_json(RUN_ROOT / "TASK128_QUALIFICATION_CLAIM.json", {
            "schema": "TASK128_ENV_QUALIFICATION_CLAIM_V1",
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
            "image_id": IMAGE_ID,
            "task125_source_status": "CLOSED; image reused only",
            "task126_status": "FAILED / ONE_SHOT_CONSUMED; immutable",
            "task127_status": "FAILED / ONE_SHOT_CONSUMED; immutable",
        })
        write_exclusive_json(RUN_ROOT / "RUN_STARTED.json", {
            "schema": "TASK128_RUN_STARTED_V1",
            "started_at_utc": utc_now(),
            "task_id": TASK_ID,
            "task_index": TASK_INDEX,
            "run_root": str(RUN_ROOT),
            "code_commit": code_commit,
            "task_source_tree_sha256": checks["task_source"]["tree_sha256"],
            "image_id": IMAGE_ID,
            "preflight_receipt_sha256": sha256_file(probe_record_path),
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

        contract = load_contract(bundle_dir)
        phase_results: dict[str, Any] = {}
        snapshots: dict[str, Any] = {}
        baseline_task125 = before["sha256"]
        for phase in ("pristine", "reference", "reset-01", "reset-02"):
            active_phase = phase
            stage, evidence, logs = create_phase_dirs(RUN_ROOT, phase)
            command = container_argv(
                phase, positive if phase == "reference" else runtime,
                TASK_SOURCE / "tests", evidence, logs,
            )
            append_event(RUN_ROOT / "events.jsonl", {
                "event": "phase_started", "phase": phase, "at_utc": utc_now(),
                "container_name": CONTAINER_NAMES[phase],
                "network": network_mode_for_phase(phase),
                "container_argv_sha256": hashlib.sha256(json.dumps(command).encode()).hexdigest(),
            })
            result = run_container_once(
                command, phase=phase, log_path=RUN_ROOT / "logs" / f"{phase}.log",
                docker_root=Path(checks["reusable_image"]["docker_root"]),
                baseline_free=baseline_free, timeout_seconds=PHASE_TIMEOUT_SECONDS,
                disk_log_path=RUN_ROOT / "logs" / f"{phase}-disk.tsv",
            )
            result["evidence_dir"] = str(evidence)
            result["logs_dir"] = str(logs)
            validation = validate_stage(phase, result, helper, contract)
            sanitized = {key: value for key, value in validation.items() if key != "snapshot"}
            phase_results[phase] = dict(result) | sanitized
            if phase in {"pristine", "reference"}:
                snapshot_path = evidence / "initial_snapshot.json"
                if not snapshot_path.is_file():
                    raise GateError(f"initial environment snapshot missing: {phase}")
                snapshots[phase] = json.loads(snapshot_path.read_text(encoding="utf-8"))
                phase_results[phase]["initial_snapshot_sha256"] = sha256_file(snapshot_path)
            else:
                snapshots[phase] = validation["snapshot"]
                phase_results[phase]["snapshot_sha256"] = validation["snapshot_sha256"]
            append_event(RUN_ROOT / "events.jsonl", {
                "event": "phase_validated", "phase": phase, "at_utc": utc_now(),
                "status": validation["status"],
            })
            write_exclusive_json(RUN_ROOT / "evidence" / f"{phase.upper().replace('-', '_')}_RESULT.json", phase_results[phase])

        comparisons = {
            phase: snapshots[phase] == snapshots["pristine"]
            for phase in ("reference", "reset-01", "reset-02")
        }
        if not all(comparisons.values()):
            raise GateError("normalized pristine/reference/reset snapshots differ")
        after = verify_task125_evidence(helper)
        if after["sha256"] != baseline_task125:
            raise GateError("Task125 immutable evidence changed during Task128")
        final_free = free_space_bytes(Path(checks["reusable_image"]["docker_root"]))
        leftovers = docker_output([
            "docker", "ps", "-aq", "--filter", f"label={TASK128_LABEL_KEY}={TASK128_LABEL}"
        ])
        if leftovers:
            raise GateError("Task128 labelled container remains after qualification")

        identity = {
            "schema": "TASK128_ENV_IDENTITY_V1",
            "status": "TASK128_SINGLE_ENV_QUALIFIED",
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
        pristine = phase_results["pristine"]
        reference = phase_results["reference"]
        reset = {
            "schema": "TASK128_RESET_RESULT_V1",
            "status": "RESET一致" if all(comparisons.values()) else "RESET不一致",
            "comparison_to_pristine": comparisons,
            "snapshot_sha256": {
                phase: canonical_sha256(snapshots[phase]) for phase in snapshots
            },
            "independent_fresh_instances": 2,
        }
        summary = {
            "schema": "TASK128_SINGLE_ENV_RESULT_V1",
            "status": "TASK128_SINGLE_ENV_QUALIFIED",
            "completed_at_utc": utc_now(),
            "task_id": TASK_ID,
            "task_index": TASK_INDEX,
            "code_commit": code_commit,
            "run_started_sha256": sha256_file(RUN_ROOT / "RUN_STARTED.json"),
            "precheck_sha256": sha256_file(RUN_ROOT / "PRECHECK.json"),
            "preflight_receipt_sha256": sha256_file(probe_record_path),
            "phase_results": phase_results,
            "reset": reset,
            "task125_immutable_files_checked_before_and_after": after["files_checked"],
            "task125_evidence_unchanged": True,
            "docker_root_free_before_bytes": baseline_free,
            "docker_root_free_after_bytes": final_free,
            "task128_remaining_container_count": 0,
            "docker_builds": 0,
            "docker_pulls": 0,
            "models": 0,
            "gpu": 0,
        }
        write_result(RUN_ROOT, "TASK128_PRISTINE_RESULT.json", pristine)
        write_result(RUN_ROOT, "TASK128_REFERENCE_RESULT.json", reference)
        write_result(RUN_ROOT, "TASK128_RESET_RESULT.json", reset)
        write_result(RUN_ROOT, "TASK128_ENV_IDENTITY.json", identity)
        write_exclusive_json(RUN_ROOT / "summary.json", summary)
        append_event(RUN_ROOT / "events.jsonl", {
            "event": "run_completed", "at_utc": utc_now(), "status": summary["status"],
        })
        return summary
    except BaseException as exc:
        failure = {
            "schema": "TASK128_FAILURE_V1",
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
            result = launch(
                args.bundle_dir, code_commit=args.code_commit,
                probe_record_path=args.probe_record, repo_root=args.repo_root, helper=helper,
            )
        print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False))
        return 0 if result.get("status") in {
            "TASK128_PREFLIGHT_PASS", "DOCKER_ASSEMBLY_PREFLIGHT_PASS", "TASK128_SINGLE_ENV_QUALIFIED"
        } else 2
    except Exception as exc:
        run_started = (RUN_ROOT / "RUN_STARTED.json").is_file()
        status = (
            "PRECLAIM_BLOCKED"
            if args.mode in {"preflight", "probe"} or not run_started
            else "TASK128_FAILED_ONE_SHOT"
        )
        print(json.dumps({
            "status": status,
            "error_type": type(exc).__name__,
            "reason": str(exc)[:1000],
            "run_root_exists": RUN_ROOT.exists(),
            "run_started_exists": run_started,
        }, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
