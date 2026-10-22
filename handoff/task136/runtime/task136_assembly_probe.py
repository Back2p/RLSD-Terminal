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

from task136_contract import validate_config
from task136_policy import validate_task135_runtime_sources


REQUIRED_RUNTIME_FILES = (
    "task136_contract.py", "task136_semantics.py", "task136_container_phase.py",
    "task136_policy.py", "task136_pytest_plugin.py", "task136_verifier_adapter.py",
    "task136_assembly_probe.py", "task135_semantics.py",
    "TASK135_INDEX135_FROZEN_POLICY.json", "TASK135_STATIC_COVERAGE_EVIDENCE.json",
    "task132_verifier_contract.py", "task_config.json", "test_initial_state.py",
    "TASK136_RUNTIME_SHA256SUMS.txt",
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
        raise SystemExit(f"Task136 capability masks differ from the frozen DAC_OVERRIDE-only contract: {values}")
    return {name: f"0x{value:x}" for name, value in values.items()}


def main() -> int:
    config_path = Path("/task136/task_config.json")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    validate_config(config)
    expected_identity = config["container_identity"]
    observed_identity = {"uid": os.getuid(), "gid": os.getgid(), "home": os.environ.get("HOME"),
                         "capabilities": ["DAC_OVERRIDE"], "capability_masks": capability_masks()}
    if observed_identity != {"uid": expected_identity["uid"], "gid": expected_identity["gid"],
                            "home": expected_identity["home"],
                            "capabilities": expected_identity["capabilities"],
                            "capability_masks": expected_identity["capability_masks"]}:
        raise SystemExit("Task136 container identity differs from the frozen config")
    required = REQUIRED_RUNTIME_FILES
    runtime = Path("/task136")
    observed = {}
    for name in required:
        path = runtime / name
        if not path.is_file() or not os.access(path, os.R_OK):
            raise SystemExit(f"Task136 runtime file unavailable: {name}")
        observed[name] = sha256_file(path)
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"), filename=name)
    manifest = {}
    for line in (runtime / "TASK136_RUNTIME_SHA256SUMS.txt").read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ", 1)
        manifest[name] = digest
    if set(manifest) != set(required) - {"TASK136_RUNTIME_SHA256SUMS.txt"} or manifest != {
            key: value for key, value in observed.items() if key != "TASK136_RUNTIME_SHA256SUMS.txt"}:
        raise SystemExit("Task136 runtime manifest mismatch")
    test_file = Path("/tests/test_final_state.py")
    initial = runtime / "test_initial_state.py"
    reference = Path("/task136-reference/solve.sh")
    for path, expected in ((test_file, config["verifier"]["sha256"]),
                           (initial, config["initial_state"]["sha256"]),
                           (reference, config["reference"]["sha256"])):
        if not path.is_file() or not os.access(path, os.R_OK) or sha256_file(path) != expected:
            raise SystemExit(f"Task136 frozen input unavailable or mismatched: {path.name}")
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
    mode = format(stat.S_IMODE(reference.stat().st_mode), "03o")
    if mode != config["reference"]["mode_octal"]:
        raise SystemExit("Task136 Reference mode mismatch")
    if not Path("/home/user").is_dir() or not Path("/tests").is_dir():
        raise SystemExit("Task136 task workdir/test mount is absent")
    if (sha256_file(runtime / "TASK135_INDEX135_FROZEN_POLICY.json")
            != config["semantic_audit"]["policy_sha256"]
            or sha256_file(runtime / "TASK135_STATIC_COVERAGE_EVIDENCE.json")
            != config["semantic_audit"]["policy_evidence_sha256"]):
        raise SystemExit("Task135 static policy/evidence files differ from the bound config")
    static_binding = validate_task135_runtime_sources(
        policy=config["semantic_audit"]["policy"],
        evidence=config["semantic_audit"]["policy_evidence"],
        verifier_path=test_file, initial_state_path=initial, reference_path=reference,
        declared_path_bindings=config["runtime_path_bindings"],
    )
    if importlib.metadata.version("pytest") != "8.4.1":
        raise SystemExit("Task136 pinned pytest is unavailable")
    for package, version in {"pluggy": "1.6.0", "iniconfig": "2.3.0",
                             "packaging": "25.0", "pygments": "2.19.2"}.items():
        if importlib.metadata.version(package) != version:
            raise SystemExit(f"Task136 pytest dependency mismatch: {package}")
    package_versions = {}
    for package in config["build"]["required_debian_packages"]:
        result = subprocess.run(["dpkg-query", "-W", "-f=${Version}", package],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, timeout=5, check=False)
        if result.returncode != 0 or not result.stdout.strip():
            raise SystemExit(f"Task136 required Debian package unavailable: {package}")
        package_versions[package] = result.stdout.strip()
    python_version = subprocess.run(["python3", "--version"], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, timeout=5, check=False)
    if (python_version.returncode != 0
            or not python_version.stdout.strip().startswith("Python " + config["build"]["container_python_version_prefix"])):
        raise SystemExit("Task136 task-container Python version differs from the frozen build contract")
    os_release = Path("/etc/os-release").read_text(encoding="utf-8")
    if "ID=ubuntu" not in os_release or "VERSION_ID=\"22.04\"" not in os_release:
        raise SystemExit("Task136 task image is not Ubuntu 22.04")
    print(json.dumps({
        "schema": "TASK136_DOCKER_ASSEMBLY_PROBE_V1", "status": "PASS",
        "task_id": config["task_id"], "ordered_index": config["ordered_index"],
        "runtime_file_sha256": observed,
        "frozen_mounts": {"verifier": sha256_file(test_file), "initial_state": sha256_file(initial),
                          "reference": sha256_file(reference), "reference_mode_octal": mode},
        "task135_static_source_binding": static_binding,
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
