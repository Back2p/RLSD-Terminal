#!/usr/bin/env python3
"""Read-only real-container assembly probe; never collects or executes task tests."""

from __future__ import annotations

import ast
import hashlib
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from typing import Any


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def container_capability_snapshot() -> dict[str, str]:
    observed: dict[str, str] = {}
    for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            if key in {"CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb", "NoNewPrivs"}:
                observed[key] = value.strip()
    expected = {
        "CapInh": "0000000000000000", "CapPrm": "0000000000000002",
        "CapEff": "0000000000000002", "CapBnd": "0000000000000002",
        "CapAmb": "0000000000000000", "NoNewPrivs": "1",
    }
    if observed != expected:
        raise SystemExit("container capability set differs from the least-privilege probe contract")
    return observed


def expected_frozen_input_paths(config: dict[str, Any]) -> dict[str, str]:
    return {
        "/tests/test_final_state.py": config["verifier"]["sha256"],
        "/task133/test_initial_state.py": config["initial_state"]["sha256"],
        "/task133-reference/solve.sh": config["reference"]["sha256"],
    }


def main() -> int:
    config_path = Path("/task133/task_config.json")
    config: dict[str, Any] = json.loads(config_path.read_text(encoding="utf-8"))
    capabilities = container_capability_snapshot()
    required_runtime = (
        "task133_contract.py", "task133_container_phase.py",
        "task133_verifier_adapter.py", "task133_assembly_probe.py",
        "task132_verifier_contract.py", "task133_pytest_compat_lock.json", "task_config.json",
        "test_initial_state.py", "TASK133_RUNTIME_BUNDLE_SHA256SUMS.txt",
    )
    runtime_files: dict[str, str] = {}
    for name in required_runtime:
        path = Path("/task133") / name
        if not path.is_file() or not os.access(path, os.R_OK):
            raise SystemExit(f"runtime file unavailable: {name}")
        runtime_files[name] = sha256_file(path)
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"), filename=name)
    manifest_path = Path("/task133/TASK133_RUNTIME_BUNDLE_SHA256SUMS.txt")
    manifest = {}
    for line in manifest_path.read_text(encoding="ascii").splitlines():
        parts = line.split("  ", 1)
        if len(parts) != 2 or len(parts[0]) != 64 or parts[1] in manifest:
            raise SystemExit("runtime bundle manifest is malformed")
        manifest[parts[1]] = parts[0]
    if (set(manifest) != set(required_runtime) - {"TASK133_RUNTIME_BUNDLE_SHA256SUMS.txt"}
            or any(sha256_file(Path("/task133") / name) != digest
                   for name, digest in manifest.items())):
        raise SystemExit("runtime bundle file inventory or SHA256 differs from its manifest")

    compat_root = Path("/task133-pytest-compat")
    compat_manifest_path = compat_root / "TASK133_PYTEST_COMPAT_SHA256SUMS.txt"
    if not compat_manifest_path.is_file() or not os.access(compat_manifest_path, os.R_OK):
        raise SystemExit("pytest compatibility manifest is unavailable")
    compat_manifest: dict[str, str] = {}
    for line in compat_manifest_path.read_text(encoding="ascii").splitlines():
        parts = line.split("  ", 1)
        if len(parts) != 2 or len(parts[0]) != 64 or parts[1] in compat_manifest:
            raise SystemExit("pytest compatibility manifest is malformed")
        compat_manifest[parts[1]] = parts[0]
    compat_files = {
        path.relative_to(compat_root).as_posix(): sha256_file(path)
        for path in sorted(compat_root.rglob("*"))
        if path.is_file() and path != compat_manifest_path
    }
    if compat_manifest != compat_files:
        raise SystemExit("pytest compatibility overlay file inventory or SHA256 mismatch")
    expected_compat = {"exceptiongroup": "1.3.1", "typing-extensions": "4.15.0"}
    observed_compat = {
        name: importlib.metadata.version(name) for name in expected_compat
    }
    if observed_compat != expected_compat:
        raise SystemExit("pytest compatibility overlay distribution version mismatch")
    importlib.import_module("exceptiongroup")
    importlib.import_module("typing_extensions")

    expected_files = expected_frozen_input_paths(config)
    observed_files = {}
    for raw_path, expected_sha in expected_files.items():
        path = Path(raw_path)
        if not path.is_file() or not os.access(path, os.R_OK):
            raise SystemExit(f"frozen input is unavailable: {path.parent.name}/{path.name}")
        digest = sha256_file(path)
        if digest != expected_sha:
            raise SystemExit(f"frozen input identity mismatch: {path.name}")
        observed_files[path.name] = {"sha256": digest, "readable": True}
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
    solution_mode = format(stat.S_IMODE(Path("/task133-reference/solve.sh").stat().st_mode), "03o")
    if solution_mode != config["reference"]["mode_octal"]:
        raise SystemExit("Reference mounted mode differs from its frozen mode")

    root_path = Path("/tests")
    if not root_path.is_dir() or not Path("/home/user").is_dir():
        raise SystemExit("task test or home mount is unavailable")
    if importlib.metadata.version("pytest") != "8.4.1":
        raise SystemExit("offline pytest version mismatch")
    for distribution, expected in {
        "pluggy": "1.6.0", "iniconfig": "2.3.0",
        "packaging": "25.0", "pygments": "2.19.2",
    }.items():
        if importlib.metadata.version(distribution) != expected:
            raise SystemExit(f"offline pytest dependency version mismatch: {distribution}")
    release = {}
    for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            release[key] = value.strip('"')
    if release.get("ID") != "ubuntu" or release.get("VERSION_ID") != "22.04":
        raise SystemExit("container base is not Ubuntu 22.04")
    expected_packages = config["build"]["required_debian_packages"]
    package_result = subprocess.run(
        ["dpkg-query", "-W", "-f=${Package}=${Version}\\n", *expected_packages],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, timeout=10, check=False,
    )
    if package_result.returncode != 0:
        raise SystemExit("one or more frozen task runtime packages are unavailable")
    package_versions = {}
    for line in package_result.stdout.splitlines():
        if "=" not in line:
            raise SystemExit("package identity response is malformed")
        name, version = line.split("=", 1)
        package_versions[name] = version
    if set(package_versions) != set(expected_packages):
        raise SystemExit("installed task runtime package set differs from the frozen config")
    python_version = ".".join(str(item) for item in sys.version_info[:3])
    if not python_version.startswith(config["build"]["container_python_version_prefix"]):
        raise SystemExit("container Python version differs from the frozen config")
    output = {
        "schema": "TASK133_REAL_DOCKER_ASSEMBLY_PROBE_V1",
        "status": "PASS",
        "task_id": config["task_id"],
        "container_python": sys.version.split()[0],
        "container_python_executable": sys.executable,
        "container_package_versions": package_versions,
        "pytest": importlib.metadata.version("pytest"),
        "pytest_dependencies": {
            name: importlib.metadata.version(name)
            for name in ("pluggy", "iniconfig", "packaging", "pygments")
        },
        "pytest_compatibility_overlay": {
            "distributions": observed_compat,
            "files": {**compat_files, compat_manifest_path.name: sha256_file(compat_manifest_path)},
            "manifest_sha256": sha256_file(compat_manifest_path),
            "imports": ["exceptiongroup", "typing_extensions"],
        },
        "os_release": {key: release.get(key) for key in ("ID", "VERSION_ID")},
        "cwd": os.getcwd(),
        "runtime_file_sha256": runtime_files,
        "runtime_manifest_sha256": sha256_file(manifest_path),
        "frozen_input_sha256": observed_files,
        "reference_mode_octal": solution_mode,
        "container_capabilities": capabilities,
        "task_tests_collected": False,
        "task_tests_executed": False,
        "reference_executed": False,
        "verifier_executed": False,
        "reward_written": False,
        "formal_claim_created": False,
        "network": "none",
    }
    print(json.dumps(output, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
