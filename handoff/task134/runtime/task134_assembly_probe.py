#!/usr/bin/env python3
"""Read-only in-container mount probe; does not collect/execute task tests."""

from __future__ import annotations

import ast
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import stat
import subprocess
import sys


REQUIRED_RUNTIME_FILES = (
    "task134_contract.py", "task134_semantics.py", "task134_container_phase.py",
    "task134_verifier_adapter.py", "task134_assembly_probe.py",
    "task132_verifier_contract.py", "task_config.json", "test_initial_state.py",
    "TASK134_RUNTIME_SHA256SUMS.txt",
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capability_masks() -> dict[str, str]:
    values = {}
    for line in Path("/proc/self/status").read_text().splitlines():
        name, separator, value = line.partition(":")
        if separator and name in {"CapEff", "CapPrm", "CapInh", "CapBnd"}:
            values[name] = int(value.strip(), 16)
    expected = {"CapEff": 0x2, "CapPrm": 0x2, "CapInh": 0, "CapBnd": 0x2}
    if values != expected:
        raise SystemExit(f"Task134 capability masks differ from the frozen DAC_OVERRIDE-only contract: {values}")
    return {name: f"0x{value:x}" for name, value in values.items()}


def main() -> int:
    config_path = Path("/task134/task_config.json")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    expected_identity = config["container_identity"]
    observed_identity = {"uid": os.getuid(), "gid": os.getgid(), "home": os.environ.get("HOME"),
                         "capabilities": ["DAC_OVERRIDE"], "capability_masks": capability_masks()}
    if observed_identity != {"uid": expected_identity["uid"], "gid": expected_identity["gid"],
                            "home": expected_identity["home"],
                            "capabilities": expected_identity["capabilities"],
                            "capability_masks": expected_identity["capability_masks"]}:
        raise SystemExit("Task134 container identity differs from the frozen config")
    required = REQUIRED_RUNTIME_FILES
    runtime = Path("/task134")
    observed = {}
    for name in required:
        path = runtime / name
        if not path.is_file() or not os.access(path, os.R_OK):
            raise SystemExit(f"Task134 runtime file unavailable: {name}")
        observed[name] = sha256_file(path)
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"), filename=name)
    manifest = {}
    for line in (runtime / "TASK134_RUNTIME_SHA256SUMS.txt").read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ", 1)
        manifest[name] = digest
    if set(manifest) != set(required) - {"TASK134_RUNTIME_SHA256SUMS.txt"} or manifest != {
            key: value for key, value in observed.items() if key != "TASK134_RUNTIME_SHA256SUMS.txt"}:
        raise SystemExit("Task134 runtime manifest mismatch")
    test_file = Path("/tests/test_final_state.py")
    initial = runtime / "test_initial_state.py"
    reference = Path("/task134-reference/solve.sh")
    for path, expected in ((test_file, config["verifier"]["sha256"]),
                           (initial, config["initial_state"]["sha256"]),
                           (reference, config["reference"]["sha256"])):
        if not path.is_file() or not os.access(path, os.R_OK) or sha256_file(path) != expected:
            raise SystemExit(f"Task134 frozen input unavailable or mismatched: {path.name}")
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
    mode = format(stat.S_IMODE(reference.stat().st_mode), "03o")
    if mode != config["reference"]["mode_octal"]:
        raise SystemExit("Task134 Reference mode mismatch")
    if not Path("/home/user").is_dir() or not Path("/tests").is_dir():
        raise SystemExit("Task134 task workdir/test mount is absent")
    if importlib.metadata.version("pytest") != "8.4.1":
        raise SystemExit("Task134 pinned pytest is unavailable")
    for package, version in {"pluggy": "1.6.0", "iniconfig": "2.3.0",
                             "packaging": "25.0", "pygments": "2.19.2"}.items():
        if importlib.metadata.version(package) != version:
            raise SystemExit(f"Task134 pytest dependency mismatch: {package}")
    package_versions = {}
    for package in config["build"]["required_debian_packages"]:
        result = subprocess.run(["dpkg-query", "-W", "-f=${Version}", package],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, timeout=5, check=False)
        if result.returncode != 0 or not result.stdout.strip():
            raise SystemExit(f"Task134 required Debian package unavailable: {package}")
        package_versions[package] = result.stdout.strip()
    python_version = subprocess.run(["python3", "--version"], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, timeout=5, check=False)
    if (python_version.returncode != 0
            or not python_version.stdout.strip().startswith("Python " + config["build"]["container_python_version_prefix"])):
        raise SystemExit("Task134 task-container Python version differs from the frozen build contract")
    os_release = Path("/etc/os-release").read_text(encoding="utf-8")
    if "ID=ubuntu" not in os_release or "VERSION_ID=\"22.04\"" not in os_release:
        raise SystemExit("Task134 task image is not Ubuntu 22.04")
    print(json.dumps({
        "schema": "TASK134_DOCKER_ASSEMBLY_PROBE_V1", "status": "PASS",
        "task_id": config["task_id"], "ordered_index": config["ordered_index"],
        "runtime_file_sha256": observed,
        "frozen_mounts": {"verifier": sha256_file(test_file), "initial_state": sha256_file(initial),
                          "reference": sha256_file(reference), "reference_mode_octal": mode},
        "python": sys.version.split()[0], "pytest": importlib.metadata.version("pytest"),
        "container_identity": observed_identity,
        "python3_version_output": python_version.stdout.strip(),
        "required_debian_package_versions": package_versions,
        "tests_collected_or_executed": False, "reference_executed": False,
        "verifier_reward_created": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
