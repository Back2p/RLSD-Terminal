#!/usr/bin/env python3
"""Read-only mounted-file probe; never runs a task snapshot, solution, or verifier."""

from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys


EXPECTED_SOLUTION_SHA256 = "c586c1958360dfb080870e71d66135c5ee0af4b71f498fc5b2f2e49fc5a81fef"
EXPECTED_TEST_SHA256 = "52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3298"
EXPECTED_INITIAL_STATE_SHA256 = "6ddb98087f33b87b51e55b58ad4c578877ca1e2dec9c85272386da076b0e823d"
EXPECTED_FINAL_TEST_SHA256 = "4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15"
RUNTIME_FILES = (
    "run_pristine.sh",
    "run_reference.sh",
    "run_reset.sh",
    "task130_snapshot_initial_state.py",
    "task130_verifier_contract.py",
    "task130_assembly_probe.py",
    "task130_verifier_adapter.py",
)
RUNTIME_MANIFEST = "TASK130_RUNTIME_BUNDLE_SHA256SUMS.txt"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_file(path: Path, label: str) -> dict[str, object]:
    if not path.is_file() or not os.access(path, os.R_OK):
        raise RuntimeError(f"missing_or_unreadable:{label}")
    return {
        "present": True,
        "readable": True,
        "mode_octal": format(stat.S_IMODE(path.stat().st_mode), "04o"),
        "size_bytes": path.stat().st_size,
    }


def verify_mounted_bundle(root: Path) -> dict[str, str]:
    manifest_path = root / RUNTIME_MANIFEST
    require_file(manifest_path, f"{root.name}/{RUNTIME_MANIFEST}")
    entries = {}
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        parts = line.split("  ", 1)
        if len(parts) != 2 or parts[1] in entries:
            raise RuntimeError("malformed_runtime_manifest")
        entries[parts[1]] = parts[0]
    if set(entries) != set(RUNTIME_FILES):
        raise RuntimeError("runtime_manifest_file_set_mismatch")
    for name, expected in entries.items():
        path = root / name
        if not path.is_file() or sha256(path) != expected:
            raise RuntimeError(f"runtime_manifest_hash_mismatch:{name}")
    return entries


def main() -> int:
    runtime = Path("/task130")
    pristine = Path("/task130-pristine")
    tests = Path("/tests")
    required = {}
    for name in RUNTIME_FILES:
        required[f"runtime/{name}"] = require_file(runtime / name, f"runtime/{name}")
    mounted_bundle = verify_mounted_bundle(runtime)
    required["runtime/test_initial_state.py"] = require_file(
        runtime / "test_initial_state.py", "runtime/test_initial_state.py"
    )
    required["tests/test.sh"] = require_file(tests / "test.sh", "tests/test.sh")
    required["tests/test_final_state.py"] = require_file(
        tests / "test_final_state.py", "tests/test_final_state.py"
    )
    deps = Path("/task130-deps")
    required["pytest_dependencies/manifest"] = require_file(
        deps / "TASK130_PYTEST_DEPS.json", "pytest_dependencies/manifest"
    )
    for name in RUNTIME_FILES:
        require_file(pristine / name, f"pristine_runtime/{name}")
    pristine_bundle = verify_mounted_bundle(pristine)
    if pristine_bundle != mounted_bundle:
        raise RuntimeError("runtime_and_pristine_bundle_differ")
    require_file(pristine / "test_initial_state.py", "pristine_runtime/test_initial_state.py")
    if (pristine / "solve.sh").exists():
        raise RuntimeError("reference_solution_leaked_into_pristine_mount")
    solution = runtime / "solve.sh"
    required["runtime/solve.sh"] = require_file(solution, "runtime/solve.sh")
    observed_solution_sha = sha256(solution)
    solution_mode = format(stat.S_IMODE(solution.stat().st_mode), "03o")
    if observed_solution_sha != EXPECTED_SOLUTION_SHA256 or solution_mode != "600":
        raise RuntimeError("reference_solution_identity_or_mode_mismatch")

    observed_hashes = {
        "tests/test.sh": sha256(tests / "test.sh"),
        "tests/test_final_state.py": sha256(tests / "test_final_state.py"),
        "runtime/test_initial_state.py": sha256(runtime / "test_initial_state.py"),
    }
    if observed_hashes != {
        "tests/test.sh": EXPECTED_TEST_SHA256,
        "tests/test_final_state.py": EXPECTED_FINAL_TEST_SHA256,
        "runtime/test_initial_state.py": EXPECTED_INITIAL_STATE_SHA256,
    }:
        raise RuntimeError("mounted_frozen_test_identity_mismatch")

    if not Path("/home/user").is_dir() or not Path("/home/user/logs").is_dir():
        raise RuntimeError("expected_working_directory_missing")
    if Path("/var/run/docker.sock").exists():
        raise RuntimeError("docker_socket_must_not_be_mounted")

    bash_syntax = {}
    for name in ("run_pristine.sh", "run_reference.sh", "run_reset.sh"):
        check = subprocess.run(
            ["bash", "-n", str(runtime / name)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=10, check=False,
        )
        if check.returncode:
            raise RuntimeError(f"stage_script_syntax_error:{name}")
        bash_syntax[name] = "PASS"
    check = subprocess.run(
        ["bash", "-n", str(tests / "test.sh")],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, timeout=10, check=False,
    )
    if check.returncode:
        raise RuntimeError("verifier_wrapper_syntax_error")
    bash_syntax["tests/test.sh"] = "PASS"

    python_files = [
        runtime / "task130_snapshot_initial_state.py",
        runtime / "task130_verifier_contract.py",
        runtime / "task130_assembly_probe.py",
        runtime / "task130_verifier_adapter.py",
        runtime / "test_initial_state.py",
    ]
    python_syntax = {}
    for path in python_files:
        ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
        python_syntax[path.name] = "PASS"
    dependency_check = subprocess.run(
        [sys.executable, "-S", "-c", (
            "import importlib.metadata as m, json, sys; "
            "names=('pytest','pluggy','iniconfig','packaging','pygments'); "
            "print(json.dumps({'python':sys.version.split()[0],"
            "'distributions':{n:m.version(n) for n in names},"
            "'site_packages_leaked':any('site-packages' in p for p in sys.path)}))"
        )],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=10,
        check=False,
        env={
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "HOME": "/home/user",
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "PYTHONPATH": "/task130-deps",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTHONNOUSERSITE": "1",
        },
    )
    if dependency_check.returncode != 0:
        raise RuntimeError("isolated_pytest_dependency_import_failed")
    dependency_result = json.loads(dependency_check.stdout)
    if dependency_result != {
        "python": "3.12.15",
        "distributions": {
            "pytest": "8.4.1", "pluggy": "1.6.0", "iniconfig": "2.3.0",
            "packaging": "25.0", "pygments": "2.19.2",
        },
        "site_packages_leaked": False,
    }:
        raise RuntimeError("isolated_pytest_dependency_identity_mismatch")
    pytest_version = subprocess.run(
        [sys.executable, "-S", "-m", "pytest", "--version"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=10,
        check=False,
        env={
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "HOME": "/home/user",
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "PYTHONPATH": "/task130-deps",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTHONNOUSERSITE": "1",
        },
    )
    if pytest_version.returncode != 0 or pytest_version.stdout.strip() != "pytest 8.4.1":
        raise RuntimeError("isolated_pytest_entrypoint_check_failed")
    uv_versions = {}
    for binary in ("uv", "uvx"):
        path = shutil.which(binary)
        if not path:
            raise RuntimeError(f"frozen_image_missing_{binary}")
        version = subprocess.run(
            [binary, "--version"], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, timeout=10, check=False,
        )
        if version.returncode != 0 or "0.9.5" not in version.stdout:
            raise RuntimeError(f"frozen_image_{binary}_version_mismatch")
        uv_versions[binary] = version.stdout.strip()

    result = {
        "status": "DOCKER_ASSEMBLY_PROBE_PASS",
        "container_uid": os.getuid(),
        "working_directory": os.getcwd(),
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "isolated_pytest_runtime": dependency_result,
        "isolated_pytest_entrypoint": pytest_version.stdout.strip(),
        "bootstrap_tools": uv_versions,
        "mounted_files": required,
        "mounted_test_hashes": observed_hashes,
        "mounted_runtime_bundle_sha256": mounted_bundle,
        "reference_solution_sha256": observed_solution_sha,
        "reference_solution_mode_octal": solution_mode,
        "mounted_pristine_bundle_sha256": pristine_bundle,
        "bash_syntax": bash_syntax,
        "python_syntax": python_syntax,
        "task_snapshot_executed": False,
        "reference_solution_executed": False,
        "verifier_executed": False,
        "frozen_assertions_executed": False,
        "network_access": "none",
        "model_or_gpu": False,
    }
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        # Never echo task files or private action contents in the probe log.
        print(json.dumps({"status": "DOCKER_ASSEMBLY_PROBE_FAILED", "error": str(exc)}))
        raise SystemExit(2)
