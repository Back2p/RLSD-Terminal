#!/usr/bin/env python3
"""Read-only in-container mount probe; does not collect/execute task tests."""

from __future__ import annotations

import ast
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys

from task137_contract import validate_config
from task137_policy import validate_runtime_verifier_source, validate_task137_runtime_sources


REQUIRED_RUNTIME_FILES = (
    "task137_contract.py", "task137_semantics.py", "task137_container_phase.py",
    "task137_policy.py", "task137_policy_contract.py", "task137_source_hash_recheck.py",
    "task137_pytest_plugin.py", "task137_verifier_adapter.py",
    "task137_assembly_probe.py", "task135_semantics.py",
    "TASK135_INDEX135_FROZEN_POLICY.json", "TASK135_STATIC_COVERAGE_EVIDENCE.json",
    "TASK137_INDEX135_SEMANTIC_POLICY_V2.json", "TASK137_STATIC_COVERAGE_EVIDENCE_V2.json",
    "TASK137_SOURCE_HASH_RECHECK.json",
    "task132_verifier_contract.py", "task_config.json", "test_initial_state.py",
    "TASK137_RUNTIME_SHA256SUMS.txt",
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capability_masks(expected_masks: dict[str, str]) -> dict[str, str]:
    values = {}
    for line in Path("/proc/self/status").read_text().splitlines():
        name, separator, value = line.partition(":")
        if separator and name in {"CapEff", "CapPrm", "CapInh", "CapBnd"}:
            values[name] = int(value.strip(), 16)
    expected = {name: int(value, 16) for name, value in expected_masks.items()}
    if values != expected:
        raise SystemExit(f"Task137 capability masks differ from the frozen DAC_OVERRIDE-only contract: {values}")
    return {name: f"0x{value:x}" for name, value in values.items()}


def main() -> int:
    config_path = Path("/task137/task_config.json")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    validate_config(config)
    expected_identity = config["container_identity"]
    observed_identity = {"uid": os.getuid(), "gid": os.getgid(), "home": os.environ.get("HOME"),
                         "capabilities": expected_identity["capabilities"],
                         "capability_masks": capability_masks(expected_identity["capability_masks"])}
    if observed_identity != {"uid": expected_identity["uid"], "gid": expected_identity["gid"],
                            "home": expected_identity["home"],
                            "capabilities": expected_identity["capabilities"],
                            "capability_masks": expected_identity["capability_masks"]}:
        raise SystemExit("Task137 container identity differs from the frozen config")
    runtime = Path("/task137")
    required = set(REQUIRED_RUNTIME_FILES)
    if (runtime / "task141_policy.py").is_file():
        required.add("task141_policy.py")
    if (runtime / "task142_policy.py").is_file():
        required.add("task142_policy.py")
    if config.get("schema") == "TASK141_TASK_ENV_CONFIG_V1":
        required.update({"TASK141_INDEX133_SEMANTIC_POLICY_V1.json",
                         "TASK141_INDEX133_STATIC_COVERAGE_EVIDENCE_V1.json"})
    if config.get("schema") == "TASK142_TASK_ENV_CONFIG_V1":
        required.update({"TASK142_INDEX136_SEMANTIC_POLICY_V1.json",
                         "TASK142_INDEX136_STATIC_COVERAGE_EVIDENCE_V1.json"})
    if config.get("schema") == "TASK148_TASK_ENV_CONFIG_V1":
        index = config.get("ordered_index")
        required.update({"task148_contract.py", "task148_policy.py", "task148_pytest_plugin.py",
                         "task148_verifier_adapter.py", "task148_runner_entry.py",
                         "task148_case_map.json",
                         f"TASK144_INDEX{index}_SEMANTIC_POLICY_V1.json",
                         f"TASK144_INDEX{index}_STATIC_COVERAGE_EVIDENCE_V1.json"})
    required = tuple(sorted(required))
    observed = {}
    for name in required:
        path = runtime / name
        if not path.is_file() or not os.access(path, os.R_OK):
            raise SystemExit(f"Task137 runtime file unavailable: {name}")
        observed[name] = sha256_file(path)
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"), filename=name)
    manifest = {}
    for line in (runtime / "TASK137_RUNTIME_SHA256SUMS.txt").read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ", 1)
        manifest[name] = digest
    if set(manifest) != set(required) - {"TASK137_RUNTIME_SHA256SUMS.txt"} or manifest != {
            key: value for key, value in observed.items() if key != "TASK137_RUNTIME_SHA256SUMS.txt"}:
        raise SystemExit("Task137 runtime manifest mismatch")
    test_file = Path("/tests/test_final_state.py")
    initial = runtime / "test_initial_state.py"
    for path, expected in ((test_file, config["verifier"]["sha256"]),
                           (initial, config["initial_state"]["sha256"])):
        if not path.is_file() or not os.access(path, os.R_OK) or sha256_file(path) != expected:
            raise SystemExit(f"Task137 frozen input unavailable or mismatched: {path.name}")
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
    if not Path("/home/user").is_dir() or not Path("/tests").is_dir():
        raise SystemExit("Task137 task workdir/test mount is absent")
    semantic = config["semantic_audit"]
    if config.get("schema") == "TASK141_TASK_ENV_CONFIG_V1":
        artifact_hashes = {
            "TASK141_INDEX133_SEMANTIC_POLICY_V1.json": semantic["policy_sha256"],
            "TASK141_INDEX133_STATIC_COVERAGE_EVIDENCE_V1.json": semantic["evidence_sha256"],
        }
        if any(sha256_file(runtime / name) != expected for name, expected in artifact_hashes.items()):
            raise SystemExit("Task141 policy/evidence bytes differ from the bound config")
        static_binding = validate_runtime_verifier_source(
            config, test_file, phase="pristine", reference_path=None,
        )
    elif config.get("schema") == "TASK142_TASK_ENV_CONFIG_V1":
        artifact_hashes = {
            "TASK142_INDEX136_SEMANTIC_POLICY_V1.json": semantic["policy_sha256"],
            "TASK142_INDEX136_STATIC_COVERAGE_EVIDENCE_V1.json": semantic["evidence_sha256"],
        }
        if any(sha256_file(runtime / name) != expected for name, expected in artifact_hashes.items()):
            raise SystemExit("Task142 policy/evidence bytes differ from the bound config")
        static_binding = validate_runtime_verifier_source(
            config, test_file, phase="pristine", reference_path=None,
        )
    elif config.get("schema") == "TASK148_TASK_ENV_CONFIG_V1":
        from task148_contract import build_case_map as task148_case_map
        semantic = config["semantic_audit"]
        artifact_hashes = {
            f"TASK144_INDEX{config['ordered_index']}_SEMANTIC_POLICY_V1.json": semantic["policy_file_sha256"],
            f"TASK144_INDEX{config['ordered_index']}_STATIC_COVERAGE_EVIDENCE_V1.json": semantic["evidence_file_sha256"],
        }
        if any(sha256_file(runtime / name) != expected for name, expected in artifact_hashes.items()):
            raise SystemExit("Task148 Task144 policy/evidence bytes differ from bound config")
        case_map = json.loads((runtime / "task148_case_map.json").read_text(encoding="utf-8"))
        if case_map.get("case_map") != task148_case_map(semantic["policy"]):
            raise SystemExit("Task148 expanded pytest case map differs from frozen policy")
        static_binding = validate_runtime_verifier_source(
            config, test_file, phase="pristine", reference_path=None,
        )
    else:
        artifact_hashes = {
            "TASK135_INDEX135_FROZEN_POLICY.json": semantic["policy_v1_sha256"],
            "TASK135_STATIC_COVERAGE_EVIDENCE.json": semantic["policy_evidence_v1_sha256"],
            "TASK137_INDEX135_SEMANTIC_POLICY_V2.json": semantic["policy_sha256"],
            "TASK137_STATIC_COVERAGE_EVIDENCE_V2.json": semantic["policy_evidence_sha256"],
            "TASK137_SOURCE_HASH_RECHECK.json": semantic["source_recheck_sha256"],
        }
        if any(sha256_file(runtime / name) != expected for name, expected in artifact_hashes.items()):
            raise SystemExit("Task135 V1 / Task137 V2 policy artifacts differ from the bound config")
        static_binding = validate_task137_runtime_sources(
            policy_v1=semantic["policy_v1"], evidence_v1=semantic["policy_evidence_v1"],
            policy=semantic["policy"], evidence=semantic["policy_evidence"],
            source_recheck=semantic["source_recheck"],
            policy_v1_sha256=semantic["policy_v1_sha256"],
            evidence_v1_sha256=semantic["policy_evidence_v1_sha256"],
            source_recheck_sha256=semantic["source_recheck_sha256"],
            source_recheck_code_sha256=semantic["source_recheck_code_sha256"],
            verifier_path=test_file, initial_state_path=initial, reference_path=None,
            phase="pristine",
            declared_path_bindings=config["runtime_path_bindings"],
            allow_python310_ast_dump_variance=(
                tuple(sys.version_info[:2]) == (3, 10)
                and config["build"]["container_python_version_prefix"] == "3.10."
            ),
        )
    if importlib.metadata.version("pytest") != "8.4.1":
        raise SystemExit("Task137 pinned pytest is unavailable")
    for package, version in {"pluggy": "1.6.0", "iniconfig": "2.3.0",
                             "packaging": "25.0", "pygments": "2.19.2"}.items():
        if importlib.metadata.version(package) != version:
            raise SystemExit(f"Task137 pytest dependency mismatch: {package}")
    package_versions = {}
    for package in config["build"]["required_debian_packages"]:
        result = subprocess.run(["dpkg-query", "-W", "-f=${Version}", package],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, timeout=5, check=False)
        if result.returncode != 0 or not result.stdout.strip():
            raise SystemExit(f"Task137 required Debian package unavailable: {package}")
        package_versions[package] = result.stdout.strip()
    python_version = subprocess.run(["python3", "--version"], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, timeout=5, check=False)
    if (python_version.returncode != 0
            or not python_version.stdout.strip().startswith("Python " + config["build"]["container_python_version_prefix"])):
        raise SystemExit("Task137 task-container Python version differs from the frozen build contract")
    os_release = Path("/etc/os-release").read_text(encoding="utf-8")
    if "ID=ubuntu" not in os_release or "VERSION_ID=\"22.04\"" not in os_release:
        raise SystemExit("Task137 task image is not Ubuntu 22.04")
    print(json.dumps({
        "schema": "TASK137_DOCKER_ASSEMBLY_PROBE_V1", "status": "PASS",
        "task_id": config["task_id"], "ordered_index": config["ordered_index"],
        "runtime_file_sha256": observed,
        "frozen_mounts": {"verifier": sha256_file(test_file), "initial_state": sha256_file(initial),
                          "reference": "NOT_MOUNTED_BY_DESIGN",
                          "reference_sha256_expected": config["reference"]["sha256"]},
        "static_source_binding": static_binding,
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
