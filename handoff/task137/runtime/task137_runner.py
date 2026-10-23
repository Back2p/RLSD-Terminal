#!/usr/bin/env python3
"""Task137 cross-task recovery runner.

The runner binds a per-task static semantic audit, an isolated Docker image,
the real Docker assembly probe, a synthetic Docker four-phase E2E, and (only
after those gates) one independent formal qualification claim. The shared
Task131/130 four-phase state machine remains the sole orchestration core.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import shlex
import signal
import stat
import subprocess
import sys
import time
import uuid
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
RUN_NAMESPACE = os.environ.get("RLSD_TASK_QUALIFICATION_NAMESPACE", "TASK137")
if RUN_NAMESPACE not in {"TASK137", "TASK138", "TASK139", "TASK140", "TASK141", "TASK142", "TASK148", "TASK149"}:
    raise RuntimeError("unsupported qualification-run namespace")
RUN_SLUG = RUN_NAMESPACE.lower()
STATE_ROOT = {
    "TASK137": Path("/mnt/data/ywj/task137_cross_task_env_recovery_20261022"),
    "TASK138": Path("/mnt/data/ywj/task138_index135_primary_20261023"),
    "TASK139": Path("/mnt/data/ywj/task139_v2_replay_20261023"),
    "TASK140": Path("/mnt/data/ywj/task140_overnight_20261023"),
    "TASK141": Path("/mnt/data/ywj/task141_index133_20261023/state"),
    "TASK142": Path("/mnt/data/ywj/task142_index136_20261023/state"),
    "TASK148": Path("/mnt/data/ywj/task148_index138_primary_20261023/state"),
    "TASK149": Path("/mnt/data/ywj/task149_index139_primary_20261023/state"),
}[RUN_NAMESPACE]
TASK122_MANIFEST = REPO_ROOT / "handoff/task122/TASK122_FROZEN_EVAL_MANIFEST.json"
TASK123_MANIFEST = REPO_ROOT / "handoff/task123/TASK123_ENV_BUILD_MANIFEST.json"
TASK130_RUNTIME = REPO_ROOT / "handoff/task130/runtime"
TASK132_RUNTIME = REPO_ROOT / "handoff/task132/runtime"
TASK133_RUNTIME = REPO_ROOT / "handoff/task133/runtime"
TASK134_RUNTIME = REPO_ROOT / "handoff/task134/runtime"
TASK135_RUNTIME = REPO_ROOT / "handoff/task135/runtime"
TASK136_RUNTIME = REPO_ROOT / "handoff/task136/runtime"
TASK135_CONFIG_DIR = REPO_ROOT / "handoff/task135/config"
TASK132_PYTEST_DEPS = Path("/mnt/data/ywj/task132_f592bd63_20261022/preflight/attempt_03/pytest_deps")
TASK137_RUNTIME = Path(__file__).resolve().parent
TASK138_RUNTIME = REPO_ROOT / "handoff/task138/runtime"
TASK139_RUNTIME = REPO_ROOT / "handoff/task139/runtime"
TASK140_RUNTIME = REPO_ROOT / "handoff/task140/runtime"
TASK141_RUNTIME = REPO_ROOT / "handoff/task141/runtime"
TASK142_RUNTIME = REPO_ROOT / "handoff/task142/runtime"
TASK144_RUNTIME = REPO_ROOT / "handoff/task144/runtime"
TASK144_CONFIG_DIR = REPO_ROOT / "handoff/task144/config"
TASK144_EVIDENCE_DIR = REPO_ROOT / "handoff/task144/evidence"
TASK148_RUNTIME = REPO_ROOT / "handoff/task148/runtime"
TASK137_CONFIG_DIR = REPO_ROOT / "handoff/task137/config"
TASK135_POLICY = TASK137_CONFIG_DIR / "TASK135_INDEX135_FROZEN_POLICY.json"
TASK135_EVIDENCE = TASK137_CONFIG_DIR / "TASK135_STATIC_COVERAGE_EVIDENCE.json"
TASK137_POLICY = TASK137_CONFIG_DIR / "TASK137_INDEX135_SEMANTIC_POLICY_V2.json"
TASK137_EVIDENCE = TASK137_CONFIG_DIR / "TASK137_STATIC_COVERAGE_EVIDENCE_V2.json"
TASK137_SOURCE_RECHECK = REPO_ROOT / "handoff/task137/TASK137_SOURCE_HASH_RECHECK.json"
TASK135_COMMIT = "7aafad4af395b6fb7c95d270f6509b43b2ce876e"
TASK138_PREFLIGHT_PATH = Path(
    "/mnt/data/ywj/task138_index135_primary_20261023/preflight/index135/"
    "20261022T165248Z-42ec5c85ef-a7372444/TASK138_PREFLIGHT.json"
)
TASK138_PREFLIGHT_SHA256 = "c89d0ca5937b45687a1ad9b776413701d216f1b6caf3bf73d5a38d14277db350"
TASK138_IMAGE_ID = "sha256:a16268c822dc52d33d3a2cab71b7b703f8276264c7bdeec5eebfa27695fc9645"
TASK138_BUILD_COMMIT = "42ec5c85ef8c46b133f03d5939e4a5e38dc5c595"
FIXED_REGRESSION_RUNTIME_PATHS = (
    TASK137_RUNTIME, TASK132_RUNTIME, TASK133_RUNTIME, TASK134_RUNTIME,
    TASK135_RUNTIME, TASK136_RUNTIME, TASK130_RUNTIME, TASK139_RUNTIME, TASK140_RUNTIME,
    TASK141_RUNTIME,
    TASK142_RUNTIME,
    TASK144_RUNTIME, TASK148_RUNTIME,
)

sys.path.insert(0, str(TASK130_RUNTIME))
sys.path.insert(0, str(TASK132_RUNTIME))
sys.path.insert(0, str(TASK133_RUNTIME))
sys.path.insert(0, str(TASK135_RUNTIME))
sys.path.insert(0, str(TASK137_RUNTIME))
sys.path.insert(0, str(TASK141_RUNTIME))
sys.path.insert(0, str(TASK142_RUNTIME))
sys.path.insert(0, str(TASK144_RUNTIME))
sys.path.insert(0, str(TASK148_RUNTIME))

import task130_runner as core
import task133_runner as prior
import task132_verifier_contract as base_contract
from task137_contract import Task137ContractError, classify_initial_state, classify_result, validate_config
from task137_semantics import (
    SemanticAuditError,
    audit_test_semantics,
    validate_missing_output_failure_coverage,
    validate_policy_coverage,
)
from task137_policy import (
    Task137PolicyError,
    assertion_inventory,
    runtime_path_bindings,
    testcase_function_inventory,
    validate_task137_runtime_sources,
    validate_reconciled_static_coverage,
)
from task135_semantics import Task135PolicyError, validate_static_policy
from task137_policy_contract import validate_v2_lineage
import task137_source_hash_recheck as independent_source_audit
import task141_policy
import task142_policy
import task148_contract
import task148_policy


TASKS = {
    135: "task_000000_77c55706",
}
if RUN_NAMESPACE == "TASK141":
    TASKS = {133: "task_000000_b4502202"}
elif RUN_NAMESPACE == "TASK142":
    TASKS = {136: "task_000000_edfab650"}
elif RUN_NAMESPACE == "TASK148":
    TASKS = {138: "task_000000_164fd07b"}
elif RUN_NAMESPACE == "TASK149":
    TASKS = {139: "task_000000_8113449f"}
BASE_DIGEST = prior.BASE_DIGEST
BASE_REFERENCE = prior.BASE_REFERENCE
DOCKER_OWNER_LABEL = f"org.rlsd.{RUN_SLUG}.owner"
DOCKER_INDEX_LABEL = f"org.rlsd.{RUN_SLUG}.index"
MIN_DOCKER_FREE = 40 * 1024**3
WARN_DOCKER_FREE = 44 * 1024**3
BUILD_GROWTH_STOP = int(2.25 * 1024**3)
MIN_DATA_FREE = 20 * 1024**3
MIN_HOST_MEMORY = 3 * 1024**3
BUILD_TIMEOUT = 1800
PROBE_TIMEOUT = 120
PHASE_TIMEOUT = 660
NORMALIZATION = "Excludes mtimes, container ID/hostname, and other ephemeral metadata."
PHASE_SEQUENCE = core.PHASE_SEQUENCE


class GateError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(canonical_bytes(value))


def config_file_sha256(value: Any) -> str:
    """Hash the exact canonical JSON bytes written by write_json_exclusive()."""
    return sha256_bytes(canonical_bytes(value) + b"\n")


def source_tree_identity(root: Path) -> str:
    """Read the pinned Task133 helper's SHA string and reject API drift."""
    digest = prior.core.source_tree_sha256(root)
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise GateError("pinned source-tree helper returned an unexpected identity type")
    return digest


def write_exclusive(path: Path, data: bytes, mode: int = 0o600) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(path, mode)


def write_json_exclusive(path: Path, value: Any, mode: int = 0o600) -> None:
    write_exclusive(path, canonical_bytes(value) + b"\n", mode)


def append_event(path: Path, previous: str, event: dict[str, Any]) -> str:
    body = {"previous_event_sha256": previous, **event}
    digest = canonical_sha256(body)
    record = body | {"event_sha256": digest}
    flags = os.O_WRONLY | os.O_APPEND
    fd = os.open(path, flags)
    try:
        data = canonical_bytes(record) + b"\n"
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    return digest


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def tree_digest(root: Path) -> tuple[str, dict[str, str], int]:
    if not root.is_dir():
        raise GateError("frozen task source tree is absent")
    digest = hashlib.sha256()
    files: dict[str, str] = {}
    total = 0
    for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
        if path.is_symlink():
            raise GateError("frozen source tree contains a symlink; refusing ambiguous traversal")
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        content_hash = sha256_file(path)
        size = path.stat().st_size
        digest.update(len(relative.encode()).to_bytes(8, "big"))
        digest.update(relative.encode())
        digest.update(size.to_bytes(8, "big"))
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        files[relative] = content_hash
        total += size
    return digest.hexdigest(), files, total


def _objects(value: Any):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from _objects(child)


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GateError(f"frozen manifest is unreadable: {path.name}") from exc


def _manifest_entry(path: Path, index: int, task_id: str, *, kind: str) -> dict[str, Any]:
    candidates = [item for item in _objects(_load_json(path))
                  if item.get("ordered_index") == index and item.get("task_id") == task_id]
    if kind == "task122":
        candidates = [item for item in candidates if isinstance(item.get("environment_source"), dict)]
    elif kind == "task123":
        candidates = [item for item in candidates if "source_tree_sha256_expected" in item]
    if len(candidates) != 1:
        raise GateError(f"{kind} manifest does not contain one unique frozen candidate")
    return candidates[0]


def _policy_for_index(index: int, task122: dict[str, Any], audit: dict[str, Any],
                      source_root: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any],
                                                  dict[str, Any], dict[str, Any], dict[str, Any],
                                                  dict[str, str]]:
    if index != 135:
        raise GateError("Task137 only accepts the frozen index135 PRIMARY candidate")
    policy_v1 = _load_json(TASK135_POLICY)
    evidence_v1 = _load_json(TASK135_EVIDENCE)
    policy = _load_json(TASK137_POLICY)
    evidence = _load_json(TASK137_EVIDENCE)
    source_recheck = _load_json(TASK137_SOURCE_RECHECK)
    source_recheck_code_sha = sha256_file(TASK137_RUNTIME / "task137_source_hash_recheck.py")
    source_recheck_sha = sha256_file(TASK137_SOURCE_RECHECK)
    try:
        independent_report = independent_source_audit.build_report(
            source_root, TASK135_POLICY, TASK135_EVIDENCE)
        if canonical_bytes(independent_report) != canonical_bytes(source_recheck):
            raise Task137PolicyError("stored independent source recheck differs from live source")
        lineage = validate_v2_lineage(
            policy_v1=policy_v1, evidence_v1=evidence_v1,
            policy_v2=policy, evidence_v2=evidence, source_recheck=source_recheck,
            policy_v1_sha256=sha256_file(TASK135_POLICY),
            evidence_v1_sha256=sha256_file(TASK135_EVIDENCE),
            source_recheck_sha256=source_recheck_sha,
            source_recheck_code_sha256=source_recheck_code_sha,
        )
        source_check = validate_task137_runtime_sources(
            policy_v1=policy_v1, evidence_v1=evidence_v1,
            policy=policy, evidence=evidence, source_recheck=source_recheck,
            policy_v1_sha256=sha256_file(TASK135_POLICY),
            evidence_v1_sha256=sha256_file(TASK135_EVIDENCE),
            source_recheck_sha256=source_recheck_sha,
            source_recheck_code_sha256=source_recheck_code_sha,
            verifier_path=source_root / "tests/test_final_state.py",
            initial_state_path=source_root / "environment/test_initial_state.py",
            reference_path=source_root / "solution/solve.sh",
        )
        bindings = runtime_path_bindings(source_root / "tests/test_final_state.py", policy)
    except (Task135PolicyError, Task137PolicyError) as exc:
        raise GateError("Task137 V1-to-V2 source-bound policy validation failed") from exc
    if (policy.get("task_id") != TASKS[index]
            or policy.get("source_tree_sha256") != task122["environment_source"]["source_tree_sha256_expected"]
            or policy.get("verifier", {}).get("sha256") != audit["verifier_sha256"]
            or policy.get("reference", {}).get("sha256") != audit["reference_sha256"]
            or source_check.get("status") != "PASS"
            or lineage.get("status") != "PASS"):
        raise GateError("Task137 V2 policy is not bound to the current frozen Task122 source")
    return (policy, evidence, policy_v1, evidence_v1, source_recheck,
            {"v1_policy": sha256_file(TASK135_POLICY),
             "v1_evidence": sha256_file(TASK135_EVIDENCE),
             "v2_policy": sha256_file(TASK137_POLICY),
             "v2_evidence": sha256_file(TASK137_EVIDENCE),
             "source_recheck": source_recheck_sha,
             "source_recheck_code": source_recheck_code_sha}, bindings, source_check)


def _required_apt_packages(dockerfile: Path) -> list[str]:
    text = re.sub(r"\\\r?\n\s*", " ", dockerfile.read_text(encoding="utf-8"))
    packages: set[str] = set()
    for match in re.finditer(r"(?i)\bapt(?:-get)?\s+install\b([^;&|]+)", text):
        try:
            tokens = shlex.split(match.group(1))
        except ValueError as exc:
            raise GateError("Dockerfile apt package list cannot be statically parsed") from exc
        for token in tokens:
            if token.startswith("-"):
                continue
            package = token.split("=", 1)[0]
            if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]*", package):
                raise GateError("Dockerfile apt package list contains dynamic or unsupported syntax")
            packages.add(package)
    if not packages:
        raise GateError("Dockerfile package inventory could not be statically established")
    return sorted(packages)


def _make_task141_config(index: int, frozen: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    if index != 133 or frozen.get("prior_preassigned_role") != "PRIMARY":
        raise GateError("Task141 only accepts the frozen index133 PRIMARY candidate")
    source_info = frozen["environment_source"]
    source_root = Path(source_info["source_tree_root"])
    observed_tree, files, total = tree_digest(source_root)
    expected_tree = source_info["source_tree_sha256_expected"]
    if observed_tree != expected_tree or source_info.get("source_tree_match") is not True:
        raise GateError("current index133 source tree differs from Task122 frozen identity")
    expected_file_sha = {
        "environment/task.json": source_info.get("task_json_sha256"),
        "task.toml": source_info.get("task_toml_sha256"),
        "instruction.md": source_info.get("instruction_md_sha256"),
        "tests/test_final_state.py": frozen.get("verifier", {}).get("sha256"),
    }
    for relative, expected in expected_file_sha.items():
        if expected and files.get(relative) != expected:
            raise GateError(f"Task122 frozen index133 source-file hash mismatch: {relative}")

    verifier_path = source_root / "tests/test_final_state.py"
    initial_path = source_root / "environment/test_initial_state.py"
    reference_path = source_root / "solution/solve.sh"
    dockerfile_path = source_root / "environment/Dockerfile"
    tests_wrapper_path = source_root / "tests/test.sh"
    if any(not path.is_file() for path in
           (verifier_path, initial_path, reference_path, dockerfile_path, tests_wrapper_path)):
        raise GateError("Task122 frozen index133 source omits a required environment or test input")
    if sha256_file(verifier_path) != frozen.get("verifier", {}).get("sha256"):
        raise GateError("Task122 frozen index133 Verifier SHA mismatch")

    task122_sha = sha256_file(TASK122_MANIFEST)
    try:
        policy, policy_evidence = task141_policy.build_policy(
            source_root=source_root, task122_manifest_sha256=task122_sha,
            source_tree_sha256=expected_tree,
        )
        audit = audit_test_semantics(verifier_path, reference_path, initial_path)
    except (task141_policy.Task141PolicyError, SemanticAuditError) as exc:
        raise GateError("index133 static semantic policy could not be established fail-closed") from exc
    if (policy_evidence.get("verifier_case_count") != 7
            or policy_evidence.get("initial_state_case_count") != 4
            or policy_evidence.get("unresolved_verifier_access_count") != 0
            or policy_evidence.get("unresolved_reference_write_count") != 0):
        raise GateError("index133 static semantic policy is incomplete")

    test_ids = prior.derive_pytest_case_ids(verifier_path)
    initial_ids = prior.derive_pytest_case_ids(initial_path)
    if sorted(test_ids) != sorted(policy["verifier"]["case_id_sha256"]):
        raise GateError("index133 pytest collection identities differ from the static policy")
    if sorted(initial_ids) != sorted(policy["initial_state"]["case_id_sha256"]):
        raise GateError("index133 initial-state pytest identities differ from the static policy")

    dockerfile_sha = sha256_file(dockerfile_path)
    packages = _required_apt_packages(dockerfile_path)
    reference_identity = {
        "path": "solution/solve.sh", "sha256": sha256_file(reference_path),
        "mode_octal": format(stat.S_IMODE(reference_path.stat().st_mode), "03o"),
    }
    reference_scope = prior.verify_reference_scope(
        reference_path, {"task_id": TASKS[index], "source": {"tree_sha256": expected_tree},
                         "reference": reference_identity},
    )
    path_bindings = runtime_path_bindings(verifier_path, policy)
    policy_sha = hashlib.sha256(canonical_bytes(policy)).hexdigest()
    evidence_sha = hashlib.sha256(canonical_bytes(policy_evidence)).hexdigest()
    config = {
        "schema": "TASK141_TASK_ENV_CONFIG_V1", "execution_namespace": "TASK141",
        "task_id": TASKS[index], "ordered_index": index,
        "task_role": "PRIMARY_CANDIDATE",
        "source": {
            "dataset": source_info["dataset"], "revision": source_info["revision"],
            "root": str(source_root), "tree_sha256": expected_tree,
            "files": files, "files_sha256": files,
            "task122_manifest_sha256": task122_sha,
            "source_bytes": total,
        },
        "build": {
            "platform": "linux/amd64", "requested_base": "ubuntu:22.04",
            "resolved_base": BASE_REFERENCE, "base_image_id": BASE_DIGEST,
            "dockerfile_sha256": dockerfile_sha,
            "container_python_version_prefix": "3.10.",
            "required_debian_packages": packages,
            "build_context_policy": "Task133-derived frozen Dockerfile only; no source or task data in build context",
        },
        "verifier": {"path": "tests/test_final_state.py", "sha256": sha256_file(verifier_path),
                     "expected_case_count": len(test_ids), "expected_case_id_sha256": test_ids},
        "initial_state": {"path": "environment/test_initial_state.py",
                           "sha256": sha256_file(initial_path),
                           "expected_case_count": len(initial_ids), "expected_case_id_sha256": initial_ids},
        "reference": reference_identity | {"scope_audit": reference_scope},
        "container_identity": {
            "uid": 0, "gid": 0, "home": "/home/user", "capabilities": ["DAC_OVERRIDE"],
            "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2",
                                 "CapInh": "0x0", "CapBnd": "0x2"},
            "privilege_mode": "container-root-single-capability",
        },
        "semantic_audit": {
            "audit": audit, "policy": policy, "policy_evidence": policy_evidence,
            "policy_sha256": policy_sha, "evidence_sha256": evidence_sha,
            "policy_evidence_sha256": evidence_sha,
            "policy_source": "Task141 source-derived per-test policy from Task122 frozen source",
        },
        "runtime_path_bindings": path_bindings,
        "runtime_verifier_source_path": "/tests/test_final_state.py",
        "reset": {"normalization": NORMALIZATION, "fresh_instances": 2,
                  "reference_pre_action_snapshot_must_equal_pristine": True},
        "execution": {"pytest_timeout_seconds": 600, "phase_timeout_seconds": PHASE_TIMEOUT},
        "resource_limits": {"cpus": 1, "memory": "2g", "pids": 256,
                            "network": "none", "gpu": 0, "privileged": False,
                            "docker_socket": False, "min_docker_free_bytes": MIN_DOCKER_FREE,
                            "warn_docker_free_bytes": WARN_DOCKER_FREE,
                            "build_growth_stop_bytes": BUILD_GROWTH_STOP},
        "research_boundary": {
            "model_runs": 0, "gpu_runs": 0, "evaluation_score": "not authorized by Task141",
            "task122_prior_role": frozen.get("prior_preassigned_role"),
            "task122_candidate_status": frozen.get("candidate_status"),
            "task87_reference_exposure": frozen.get("exposure", {}).get(
                "historical_task_source_and_reference_solution_seen_during_task87_qualification"),
            "task122_prompt_seen": frozen.get("exposure", {}).get("prompt_seen_during_task122_lexical_duplicate_screen"),
            "task122_partial_truth_exposure": frozen.get("exposure", {}).get("task122_partial_truth_field_exposure"),
            "researcher_blind": False,
        },
    }
    try:
        validate_config(config)
    except (Task137ContractError, Task137PolicyError, TypeError, KeyError) as exc:
        raise GateError("generated Task141 index133 contract failed validation") from exc
    return config, {"task122": frozen, "task123": None}


def _make_task142_config(index: int, frozen: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build the index136 contract from Task122 only; no Task123 row is assumed."""
    if index != 136 or frozen.get("prior_preassigned_role") != "PRIMARY":
        raise GateError("Task142 only accepts frozen Task122 PRIMARY index136")
    source_info = frozen["environment_source"]
    source_root = Path(source_info["source_tree_root"])
    expected_tree = source_info.get("source_tree_sha256_expected")
    observed_tree, files, total = tree_digest(source_root)
    if (expected_tree != task142_policy.SOURCE_TREE_SHA256
            or observed_tree != expected_tree
            or source_info.get("source_tree_match") is not True):
        raise GateError("Task122 index136 source tree differs from its frozen identity")

    verifier_path = source_root / "tests/test_final_state.py"
    initial_path = source_root / "environment/test_initial_state.py"
    reference_path = source_root / "solution/solve.sh"
    dockerfile_path = source_root / "environment/Dockerfile"
    tests_wrapper_path = source_root / "tests/test.sh"
    if any(not path.is_file() for path in
           (verifier_path, initial_path, reference_path, dockerfile_path, tests_wrapper_path)):
        raise GateError("Task122 index136 omits a required frozen source file")

    expected_file_sha = {
        "tests/test_final_state.py": task142_policy.VERIFIER_SHA256,
        "environment/test_initial_state.py": task142_policy.INITIAL_SHA256,
        "solution/solve.sh": task142_policy.REFERENCE_SHA256,
        "environment/Dockerfile": task142_policy.DOCKERFILE_SHA256,
        "task.toml": frozen.get("task_toml_sha256"),
        "instruction.md": frozen.get("instruction_sha256"),
    }
    for relative, expected in expected_file_sha.items():
        if expected and files.get(relative) != expected:
            raise GateError(f"Task122 index136 frozen file SHA mismatch: {relative}")

    task122_sha = sha256_file(TASK122_MANIFEST)
    try:
        policy, evidence = task142_policy.build_policy(
            source_root=source_root, task122_manifest_sha256=task122_sha,
            source_tree_sha256=expected_tree,
        )
    except task142_policy.Task142PolicyError as exc:
        raise GateError("index136 source-derived static semantic contract is incomplete") from exc

    test_ids = sorted(policy["verifier"]["case_id_sha256"])
    initial_ids = sorted(policy["initial_state"]["case_id_sha256"])
    if len(test_ids) != 3 or len(initial_ids) != 5:
        raise GateError("Task142 pytest identities differ from frozen static policy")
    packages = _required_apt_packages(dockerfile_path)
    path_bindings = task142_policy.runtime_path_bindings(verifier_path, initial_path, policy)
    policy_sha = canonical_sha256(policy)
    evidence_sha = canonical_sha256(evidence)
    reference_mode = format(stat.S_IMODE(reference_path.stat().st_mode), "03o")
    audit = {
        "coverage_status": "STATIC_COVERAGE_COMPLETE",
        "verifier_case_count": len(test_ids),
        "initial_state_case_count": len(initial_ids),
        "verifier_access_site_count": evidence["verifier_access_site_count"],
        "initial_state_access_site_count": evidence["initial_state_access_site_count"],
        "unresolved_verifier_access_count": 0,
        "unresolved_initial_state_access_count": 0,
        "unresolved_reference_operation_count": 0,
    }
    config = {
        "schema": "TASK142_TASK_ENV_CONFIG_V1", "execution_namespace": "TASK142",
        "task_id": task142_policy.TASK_ID, "ordered_index": 136,
        "task_role": "PRIMARY_CANDIDATE",
        "source": {
            "dataset": source_info["dataset"], "revision": source_info["revision"],
            "root": str(source_root), "tree_sha256": expected_tree,
            "files": files, "files_sha256": files,
            "task122_manifest_sha256": task122_sha, "source_bytes": total,
        },
        "build": {
            "platform": "linux/amd64", "requested_base": "ubuntu:22.04",
            "resolved_base": BASE_REFERENCE, "base_image_id": BASE_DIGEST,
            "dockerfile_sha256": sha256_file(dockerfile_path),
            "container_python_version_prefix": "3.10.",
            "required_debian_packages": packages,
            "build_context_policy": "Task142-derived frozen Dockerfile only; frozen task source mounted read-only at runtime",
        },
        "verifier": {"path": "tests/test_final_state.py",
                     "sha256": task142_policy.VERIFIER_SHA256,
                     "expected_case_count": len(test_ids),
                     "expected_case_id_sha256": test_ids},
        "initial_state": {"path": "environment/test_initial_state.py",
                           "sha256": task142_policy.INITIAL_SHA256,
                           "expected_case_count": len(initial_ids),
                           "expected_case_id_sha256": initial_ids},
        "reference": {"path": "solution/solve.sh",
                      "sha256": task142_policy.REFERENCE_SHA256,
                      "mode_octal": reference_mode,
                      "scope_audit": policy["reference"]},
        "container_identity": {
            "uid": 1002, "gid": 1002, "home": "/home/user", "capabilities": [],
            "capability_masks": {"CapEff": "0x0", "CapPrm": "0x0",
                                 "CapInh": "0x0", "CapBnd": "0x0"},
            "privilege_mode": "unprivileged-nonroot-no-capabilities",
        },
        "semantic_audit": {
            "audit": audit, "policy": policy, "policy_evidence": evidence,
            "policy_sha256": policy_sha, "evidence_sha256": evidence_sha,
            "policy_source": "Task142 source-derived exact testcase/access policy from Task122 frozen source",
        },
        "runtime_path_bindings": path_bindings,
        "runtime_verifier_source_path": "/tests/test_final_state.py",
        "reset": {"normalization": NORMALIZATION, "fresh_instances": 2,
                  "reference_pre_action_snapshot_must_equal_pristine": True},
        "execution": {"pytest_timeout_seconds": 600, "phase_timeout_seconds": PHASE_TIMEOUT},
        "resource_limits": {"cpus": 1, "memory": "2g", "pids": 256,
                            "network": "none", "gpu": 0, "privileged": False,
                            "docker_socket": False,
                            "min_docker_free_bytes": MIN_DOCKER_FREE,
                            "warn_docker_free_bytes": WARN_DOCKER_FREE,
                            "build_growth_stop_bytes": BUILD_GROWTH_STOP},
        "research_boundary": {
            "model_runs": 0, "gpu_runs": 0,
            "evaluation_score": "not authorized by Task142",
            "task122_prior_role": frozen.get("prior_preassigned_role"),
            "task122_candidate_status": frozen.get("candidate_status"),
            "task87_reference_exposure": frozen.get("exposure", {}).get(
                "historical_task_source_and_reference_solution_seen_during_task87_qualification"),
            "task122_prompt_seen": frozen.get("exposure", {}).get(
                "prompt_seen_during_task122_lexical_duplicate_screen"),
            "task122_partial_truth_exposure": frozen.get("exposure", {}).get(
                "task122_partial_truth_field_exposure"),
            "researcher_blind": False,
        },
    }
    try:
        validate_config(config)
    except (Task137ContractError, Task137PolicyError, TypeError, KeyError) as exc:
        raise GateError("generated Task142 frozen contract failed validation") from exc
    return config, {"task122": frozen, "task123": None}


def _make_task148_config(index: int, frozen: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build a Task144-policy-bound config for one of the two authorized tasks."""
    expected_namespace = "TASK148" if index == 138 else "TASK149"
    if (RUN_NAMESPACE != expected_namespace or index not in TASKS
            or frozen.get("prior_preassigned_role") != "PRIMARY"):
        raise GateError("Task148/149 accepts only its assigned frozen Task122 PRIMARY")
    source_info = frozen["environment_source"]
    source_root = Path(source_info["source_tree_root"])
    observed_tree, files, total = tree_digest(source_root)
    expected_tree = source_info.get("source_tree_sha256_expected")
    if observed_tree != expected_tree or source_info.get("source_tree_match") is not True:
        raise GateError("Task122 frozen source tree does not match current task files")
    for relative, expected in {
        "environment/task.json": source_info.get("task_json_sha256"),
        "task.toml": frozen.get("task_toml_sha256"),
        "instruction.md": frozen.get("instruction_sha256"),
    }.items():
        if expected and files.get(relative) != expected:
            raise GateError(f"Task122 frozen source-file identity mismatch: {relative}")
    verifier_path = source_root / "tests/test_final_state.py"
    initial_path = source_root / "environment/test_initial_state.py"
    reference_path = source_root / "solution/solve.sh"
    dockerfile_path = source_root / "environment/Dockerfile"
    tests_wrapper = source_root / "tests/test.sh"
    if any(not path.is_file() for path in
           (verifier_path, initial_path, reference_path, dockerfile_path, tests_wrapper)):
        raise GateError("frozen Task122 source omits required verifier, initial, Reference, or Docker inputs")

    bundle = task148_policy.load_frozen_policy(REPO_ROOT, index, source_root)
    policy, evidence = bundle["policy"], bundle["evidence"]
    verifier_ids = task148_contract.validated_expanded_case_ids(
        policy, bundle["source_audit"])
    initial_ids = prior.derive_pytest_case_ids(initial_path)
    if len(initial_ids) != policy["initial_state"]["expanded_case_count"]:
        raise GateError("Task144 frozen initial-state testcase identities differ from source audit")
    if sha256_file(verifier_path) != policy["verifier"]["source_sha256"]:
        raise GateError("Task144 policy Verifier SHA differs from the frozen source")
    if sha256_file(initial_path) != policy["initial_state"]["source_sha256"]:
        raise GateError("Task144 policy initial-state SHA differs from the frozen source")
    if sha256_file(reference_path) != evidence["reference"]["source_sha256"]:
        raise GateError("Task144 evidence Reference SHA differs from the frozen source")

    docker_text = dockerfile_path.read_text(encoding="utf-8")
    user_directives = [line.split(None, 1)[1].strip() for line in docker_text.splitlines()
                       if line.strip().upper().startswith("USER ")]
    if len(user_directives) > 1:
        raise GateError("Dockerfile user identity is dynamically ambiguous")
    if user_directives:
        # The numeric identity is resolved from the built image, never guessed from the username.
        probe_uid = probe_gid = -1
        user_contract = user_directives[0]
    else:
        probe_uid = probe_gid = 0
        user_contract = "IMAGE_DEFAULT_ROOT"
    zero_caps = {"CapEff": "0x0", "CapPrm": "0x0", "CapInh": "0x0", "CapBnd": "0x0"}
    policy_file = TASK144_CONFIG_DIR / f"index{index}_semantic_policy_v1.json"
    evidence_file = TASK144_EVIDENCE_DIR / f"index{index}_static_evidence_v1.json"
    policy_sha, evidence_sha = sha256_file(policy_file), sha256_file(evidence_file)
    task122_sha = sha256_file(TASK122_MANIFEST)
    reference_mode = format(stat.S_IMODE(reference_path.stat().st_mode), "03o")
    config = {
        "schema": "TASK148_TASK_ENV_CONFIG_V1", "execution_namespace": expected_namespace,
        "task_id": TASKS[index], "ordered_index": index, "task_role": "PRIMARY_CANDIDATE",
        "source": {"dataset": source_info.get("dataset"), "revision": source_info.get("revision"),
                   "root": str(source_root), "tree_sha256": expected_tree,
                   "files": files, "files_sha256": files,
                   "task122_manifest_sha256": task122_sha, "source_bytes": total},
        "build": {"platform": "linux/amd64", "requested_base": "ubuntu:22.04",
                  "resolved_base": BASE_REFERENCE, "base_image_id": BASE_DIGEST,
                  "dockerfile_sha256": sha256_file(dockerfile_path),
                  "container_python_version_prefix": "3.10.",
                  "required_debian_packages": _required_apt_packages(dockerfile_path),
                  "dockerfile_user_contract": user_contract,
                  "build_context_policy": "Task144 frozen Dockerfile only; task files mounted read-only at runtime"},
        "verifier": {"path": "tests/test_final_state.py", "sha256": sha256_file(verifier_path),
                     "expected_case_count": len(verifier_ids),
                     "expected_case_id_sha256": sorted(verifier_ids)},
        "initial_state": {"path": "environment/test_initial_state.py",
                           "sha256": sha256_file(initial_path),
                           "expected_case_count": len(initial_ids),
                           "expected_case_id_sha256": sorted(initial_ids)},
        "reference": {"path": "solution/solve.sh", "sha256": sha256_file(reference_path),
                      "mode_octal": reference_mode,
                      "scope_audit": prior.verify_reference_scope(
                          reference_path, {"task_id": TASKS[index],
                                           "source": {"tree_sha256": expected_tree},
                                           "reference": {"path": "solution/solve.sh",
                                                         "sha256": sha256_file(reference_path),
                                                         "mode_octal": reference_mode}})},
        "container_identity": {"uid": probe_uid, "gid": probe_gid, "home": "/home/user",
                               "capabilities": [], "capability_masks": zero_caps,
                               "privilege_mode": "container-default-no-capabilities"},
        "semantic_audit": {
            "coverage_status": "STATIC_SEMANTICS_QUALIFIED",
            "policy": policy, "evidence": evidence,
            "policy_sha256": policy_sha, "evidence_sha256": evidence_sha,
            "policy_file_sha256": policy_sha, "evidence_file_sha256": evidence_sha,
            "path_bindings": bundle["path_bindings"],
            "policy_source": "Task144 frozen source-derived per-testcase policy",
        },
        "runtime_path_bindings": bundle["path_bindings"],
        "runtime_verifier_source_path": "/tests/test_final_state.py",
        "reset": {"normalization": NORMALIZATION, "fresh_instances": 2,
                  "reference_pre_action_snapshot_must_equal_pristine": True},
        "execution": {"pytest_timeout_seconds": 600, "phase_timeout_seconds": PHASE_TIMEOUT},
        "resource_limits": {"cpus": 1, "memory": "2g", "pids": 256, "network": "none",
                            "gpu": 0, "privileged": False, "docker_socket": False,
                            "min_docker_free_bytes": MIN_DOCKER_FREE,
                            "warn_docker_free_bytes": WARN_DOCKER_FREE,
                            "build_growth_stop_bytes": BUILD_GROWTH_STOP},
        "research_boundary": {"model_runs": 0, "gpu_runs": 0, "evaluation_score": "not authorized",
                              "task122_prior_role": frozen.get("prior_preassigned_role"),
                              "task122_candidate_status": frozen.get("candidate_status"),
                              "researcher_blind": False},
    }
    if probe_uid >= 0:
        task148_policy.validate_runtime_config(config)
    return config, {"task122": frozen, "task123": None, "policy_bundle": bundle}


def make_config(index: int) -> tuple[dict[str, Any], dict[str, Any]]:
    if RUN_NAMESPACE == "TASK141":
        task_id = TASKS.get(index)
        if task_id is None:
            raise GateError("Task141 only accepts index133 from the frozen Task122 PRIMARY order")
        frozen = _manifest_entry(TASK122_MANIFEST, index, task_id, kind="task122")
        return _make_task141_config(index, frozen)
    if RUN_NAMESPACE == "TASK142":
        task_id = TASKS.get(index)
        if task_id is None:
            raise GateError("Task142 only accepts index136 from frozen Task122 PRIMARY order")
        frozen = _manifest_entry(TASK122_MANIFEST, index, task_id, kind="task122")
        return _make_task142_config(index, frozen)
    if RUN_NAMESPACE in {"TASK148", "TASK149"}:
        task_id = TASKS.get(index)
        if task_id is None:
            raise GateError(f"{RUN_NAMESPACE} only accepts its assigned Task122 PRIMARY")
        frozen = _manifest_entry(TASK122_MANIFEST, index, task_id, kind="task122")
        return _make_task148_config(index, frozen)
    task_id = TASKS[index]
    frozen = _manifest_entry(TASK122_MANIFEST, index, task_id, kind="task122")
    earlier = _manifest_entry(TASK123_MANIFEST, index, task_id, kind="task123")
    source_info = frozen["environment_source"]
    source_root = Path(source_info["source_tree_root"])
    observed_tree, files, total = tree_digest(source_root)
    expected_tree = source_info["source_tree_sha256_expected"]
    if (observed_tree != expected_tree or source_info.get("source_tree_match") is not True
            or earlier.get("source_tree_sha256_expected") != expected_tree
            or earlier.get("source_tree_sha256_recomputed") != expected_tree):
        raise GateError("Task122/123/current source-tree identity does not agree")
    expected_file_sha = {
        "task.toml": frozen.get("task_toml_sha256"),
        "instruction.md": frozen.get("instruction_sha256"),
        "tests/test_final_state.py": frozen.get("verifier", {}).get("sha256"),
    }
    for relative, expected in expected_file_sha.items():
        if expected and files.get(relative) != expected:
            raise GateError(f"Task122 frozen source-file hash mismatch: {relative}")
    verifier_path = source_root / "tests/test_final_state.py"
    initial_path = source_root / "environment/test_initial_state.py"
    reference_path = source_root / "solution/solve.sh"
    dockerfile_path = source_root / "environment/Dockerfile"
    tests_wrapper_path = source_root / "tests/test.sh"
    required_paths = (verifier_path, initial_path, reference_path, dockerfile_path, tests_wrapper_path)
    if any(not path.is_file() for path in required_paths):
        raise GateError("Task122 frozen source omits a required verifier/build input")
    if (sha256_file(verifier_path) != frozen.get("verifier", {}).get("sha256")
            or sha256_file(verifier_path) != earlier.get("verifier_sha256_expected_and_recomputed")):
        raise GateError("Task122/123 frozen Verifier identity mismatch")
    audit = audit_test_semantics(verifier_path, reference_path, initial_path)
    (policy, policy_evidence, policy_v1, evidence_v1, source_recheck,
     policy_hashes, path_bindings, source_check) = _policy_for_index(index, frozen, audit, source_root)
    try:
        audit["coverage_reconciliation"] = validate_reconciled_static_coverage(
            audit, source_check, evidence_v1)
    except Task137PolicyError as exc:
        raise GateError("static test access coverage is not completely reconciled") from exc
    initial_ids = prior.derive_pytest_case_ids(initial_path)
    test_ids = prior.derive_pytest_case_ids(verifier_path)
    dockerfile_sha = sha256_file(dockerfile_path)
    source_files = {name: digest for name, digest in sorted(files.items())}
    packages = _required_apt_packages(dockerfile_path)
    reference_identity = {
        "path": "solution/solve.sh", "sha256": audit["reference_sha256"],
        "mode_octal": format(stat.S_IMODE(reference_path.stat().st_mode), "03o"),
    }
    reference_scope = prior.verify_reference_scope(
        reference_path, {"task_id": task_id, "source": {"tree_sha256": expected_tree},
                         "reference": reference_identity},
    )
    config = {
        "schema": "TASK137_TASK_ENV_CONFIG_V1",
        "task_id": task_id, "ordered_index": index,
        "task_role": "PRIMARY_CANDIDATE",
        "source": {
            "dataset": source_info["dataset"], "revision": source_info["revision"],
            "root": str(source_root), "tree_sha256": expected_tree,
            "files": source_files, "files_sha256": source_files,
            "task122_manifest_sha256": sha256_file(TASK122_MANIFEST),
            "task123_manifest_sha256": sha256_file(TASK123_MANIFEST),
            "source_bytes": total,
        },
        "build": {
            "platform": "linux/amd64", "requested_base": "ubuntu:22.04",
            "resolved_base": BASE_REFERENCE, "base_image_id": BASE_DIGEST,
            "dockerfile_sha256": dockerfile_sha,
            "container_python_version_prefix": "3.10.",
            "required_debian_packages": packages,
            "build_context_policy": "Task137-derived Dockerfile only; frozen source is mounted only at runtime",
        },
        "verifier": {"path": "tests/test_final_state.py", "sha256": audit["verifier_sha256"],
                     "expected_case_count": len(test_ids), "expected_case_id_sha256": test_ids},
        "initial_state": {"path": "environment/test_initial_state.py",
                           "sha256": audit["initial_state_path_inventory"]["sha256"],
                           "expected_case_count": len(initial_ids), "expected_case_id_sha256": initial_ids},
        "reference": reference_identity | {"scope_audit": reference_scope},
        "container_identity": {
            "uid": 0, "gid": 0, "home": "/home/user",
            "capabilities": ["DAC_OVERRIDE"],
            "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2",
                                 "CapInh": "0x0", "CapBnd": "0x2"},
            "privilege_mode": "container-root-single-capability",
        },
        "semantic_audit": {
            "audit": audit, "policy": policy, "policy_evidence": policy_evidence,
            "policy_v1": policy_v1, "policy_evidence_v1": evidence_v1,
            "source_recheck": source_recheck,
            "policy_sha256": policy_hashes["v2_policy"],
            "policy_evidence_sha256": policy_hashes["v2_evidence"],
            "policy_v1_sha256": policy_hashes["v1_policy"],
            "policy_evidence_v1_sha256": policy_hashes["v1_evidence"],
            "source_recheck_sha256": policy_hashes["source_recheck"],
            "source_recheck_code_sha256": policy_hashes["source_recheck_code"],
            "policy_source": "Task137 V2 corrected source-bound policy with Task135 V1 lineage",
        },
        "runtime_path_bindings": path_bindings,
        "runtime_verifier_source_path": "/tests/test_final_state.py",
        "reset": {"normalization": NORMALIZATION, "fresh_instances": 2,
                  "reference_pre_action_snapshot_must_equal_pristine": True},
        "execution": {"pytest_timeout_seconds": 600, "phase_timeout_seconds": PHASE_TIMEOUT},
        "resource_limits": {"cpus": 1, "memory": "2g", "pids": 256, "network": "none",
                            "gpu": 0, "privileged": False, "docker_socket": False,
                            "min_docker_free_bytes": MIN_DOCKER_FREE,
                            "warn_docker_free_bytes": WARN_DOCKER_FREE,
                            "build_growth_stop_bytes": BUILD_GROWTH_STOP},
        "research_boundary": {"model_runs": 0, "gpu_runs": 0,
                              "evaluation_score": "not authorized by Task137",
                              "task122_prior_role": frozen.get("prior_preassigned_role"),
                              "task122_candidate_status": frozen.get("candidate_status")},
    }
    try:
        validate_config(config)
    except (Task137ContractError, Task137PolicyError, Task135PolicyError, TypeError, KeyError) as exc:
        raise GateError("generated Task137 task contract failed validation") from exc
    return config, {"task122": frozen, "task123": earlier}


def verify_task141_static_gate(commit: str, expected_runtime_identity: dict[str, Any]) -> dict[str, Any]:
    if RUN_NAMESPACE != "TASK141" or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise GateError("Task141 static gate requires its own frozen namespace and full commit")
    config, manifests = make_config(133)
    frozen = manifests["task122"]
    if (frozen.get("candidate_status") != "CANDIDATE_NOT_EXECUTABLE"
            or config["source"]["tree_sha256"] != "dd84254a0abf777a645deeab46cd349961c7cbb80884a278eba2b8a438ea2efc"
            or config["verifier"]["sha256"] != "eb0e25ac3b88a853685a9f0d19628888625a9ffe2fef4a3340bcf516d06a0d1c"
            or config["semantic_audit"]["policy_evidence"].get("coverage_status") != "STATIC_COVERAGE_COMPLETE"):
        raise GateError("Task141 static policy is not bound to the frozen Task122 index133 candidate")
    return {
        "status": "TASK141_STATIC_SEMANTICS_PASS",
        "code_commit": commit,
        "task122_manifest_sha256": config["source"]["task122_manifest_sha256"],
        "source_tree_sha256": config["source"]["tree_sha256"],
        "verifier_sha256": config["verifier"]["sha256"],
        "initial_state_sha256": config["initial_state"]["sha256"],
        "reference_sha256": config["reference"]["sha256"],
        "policy_sha256": config["semantic_audit"]["policy_sha256"],
        "evidence_sha256": config["semantic_audit"]["evidence_sha256"],
        "verifier_case_count": config["verifier"]["expected_case_count"],
        "initial_state_case_count": config["initial_state"]["expected_case_count"],
        "reference_output_file_count": len(config["semantic_audit"]["policy"]["reference"]["created_file_path_sha256"]),
        "reference_output_directory_count": len(config["semantic_audit"]["policy"]["reference"]["created_directory_path_sha256"]),
        "unresolved_access_count": config["semantic_audit"]["policy_evidence"]["unresolved_verifier_access_count"],
        "unresolved_reference_write_count": config["semantic_audit"]["policy_evidence"]["unresolved_reference_write_count"],
        "runtime_identity_sha256": expected_runtime_identity.get("identity_sha256"),
        "task123_entry_for_index133": "NOT_AVAILABLE_NOT_USED",
    }


def verify_task142_static_gate(commit: str, expected_runtime_identity: dict[str, Any]) -> dict[str, Any]:
    if RUN_NAMESPACE != "TASK142" or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise GateError("Task142 static gate requires its own namespace and full commit")
    config, manifests = make_config(136)
    frozen = manifests["task122"]
    evidence = config["semantic_audit"]["policy_evidence"]
    if (frozen.get("prior_preassigned_role") != "PRIMARY"
            or config["source"]["tree_sha256"] != task142_policy.SOURCE_TREE_SHA256
            or config["verifier"]["sha256"] != task142_policy.VERIFIER_SHA256
            or evidence.get("coverage_status") != "STATIC_COVERAGE_COMPLETE"
            or evidence.get("unresolved_verifier_access_count") != 0
            or evidence.get("unresolved_initial_state_access_count") != 0
            or evidence.get("unresolved_reference_operation_count") != 0):
        raise GateError("Task142 source-derived policy is incomplete or not frozen index136")
    return {
        "status": "TASK142_STATIC_SEMANTICS_PASS",
        "code_commit": commit,
        "task122_manifest_sha256": config["source"]["task122_manifest_sha256"],
        "source_tree_sha256": config["source"]["tree_sha256"],
        "verifier_sha256": config["verifier"]["sha256"],
        "initial_state_sha256": config["initial_state"]["sha256"],
        "reference_sha256": config["reference"]["sha256"],
        "policy_sha256": config["semantic_audit"]["policy_sha256"],
        "evidence_sha256": config["semantic_audit"]["evidence_sha256"],
        "verifier_case_count": config["verifier"]["expected_case_count"],
        "initial_state_case_count": config["initial_state"]["expected_case_count"],
        "runtime_identity_sha256": expected_runtime_identity.get("identity_sha256"),
        "task123_entry": "NOT_USED_NO_FROZEN_INDEX136_ENTRY",
    }


def task_state_dir(index: int) -> Path:
    return STATE_ROOT / "tasks" / f"index{index}-{TASKS[index].rsplit('_', 1)[-1]}"


def task_run_dir(index: int) -> Path:
    return task_state_dir(index) / "run"


def claim_path(index: int) -> Path:
    return task_state_dir(index) / f"{RUN_NAMESPACE}_QUALIFICATION_CLAIM.json"


def attempt_id(code_commit: str) -> str:
    return f"{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{code_commit[:10]}-{uuid.uuid4().hex[:8]}"


def runtime_identity() -> dict[str, Any]:
    paths = {
        "task137_runner.py": TASK137_RUNTIME / "task137_runner.py",
        "task137_contract.py": TASK137_RUNTIME / "task137_contract.py",
        "task137_semantics.py": TASK137_RUNTIME / "task137_semantics.py",
        "task137_policy.py": TASK137_RUNTIME / "task137_policy.py",
        "task137_policy_contract.py": TASK137_RUNTIME / "task137_policy_contract.py",
        "task137_source_hash_recheck.py": TASK137_RUNTIME / "task137_source_hash_recheck.py",
        "task137_pytest_plugin.py": TASK137_RUNTIME / "task137_pytest_plugin.py",
        "task137_container_phase.py": TASK137_RUNTIME / "task137_container_phase.py",
        "task137_verifier_adapter.py": TASK137_RUNTIME / "task137_verifier_adapter.py",
        "task137_assembly_probe.py": TASK137_RUNTIME / "task137_assembly_probe.py",
        "task135_semantics.py": TASK137_RUNTIME / "task135_semantics.py",
        "task135_upstream_semantics.py": TASK135_RUNTIME / "task135_semantics.py",
        "task135_policy.json": TASK135_POLICY,
        "task135_policy_evidence.json": TASK135_EVIDENCE,
        "task137_policy_v2.json": TASK137_POLICY,
        "task137_policy_evidence_v2.json": TASK137_EVIDENCE,
        "task137_source_recheck.json": TASK137_SOURCE_RECHECK,
        "task130_runner.py": TASK130_RUNTIME / "task130_runner.py",
        "task132_verifier_contract.py": TASK132_RUNTIME / "task132_verifier_contract.py",
        "task133_runner.py": TASK133_RUNTIME / "task133_runner.py",
        "task133_contract.py": TASK133_RUNTIME / "task133_contract.py",
        "task134_runner.py": TASK134_RUNTIME / "task134_runner.py",
        "task134_contract.py": TASK134_RUNTIME / "task134_contract.py",
        "task134_semantics.py": TASK134_RUNTIME / "task134_semantics.py",
        "task134_assembly_probe.py": TASK134_RUNTIME / "task134_assembly_probe.py",
        "task136_runner.py": TASK136_RUNTIME / "task136_runner.py",
        "task136_contract.py": TASK136_RUNTIME / "task136_contract.py",
        "task136_policy.py": TASK136_RUNTIME / "task136_policy.py",
        "task136_assembly_probe.py": TASK136_RUNTIME / "task136_assembly_probe.py",
        "task133_pytest_compat_lock.json": prior.PYTEST_COMPAT_LOCK,
        "pytest_compat_exceptiongroup_wheel": prior.PYTEST_COMPAT_WHEEL_DIR / "exceptiongroup-1.3.1-py3-none-any.whl",
        "pytest_compat_typing_extensions_wheel": prior.PYTEST_COMPAT_WHEEL_DIR / "typing_extensions-4.15.0-py3-none-any.whl",
        "task122_manifest": TASK122_MANIFEST,
    }
    if RUN_NAMESPACE not in {"TASK142", "TASK148", "TASK149"}:
        paths["task123_manifest"] = TASK123_MANIFEST
    if RUN_NAMESPACE == "TASK138":
        paths["task138_runner.py"] = TASK138_RUNTIME / "task138_runner.py"
    elif RUN_NAMESPACE == "TASK139":
        paths["task139_runner.py"] = TASK139_RUNTIME / "task139_runner.py"
        paths["task139_readonly_replay.py"] = TASK139_RUNTIME / "task139_readonly_replay.py"
    elif RUN_NAMESPACE == "TASK140":
        paths["task139_readonly_replay.py"] = TASK139_RUNTIME / "task139_readonly_replay.py"
        paths["task140_runner.py"] = TASK140_RUNTIME / "task140_runner.py"
        paths["task140_readonly_replay.py"] = TASK140_RUNTIME / "task140_readonly_replay.py"
        paths["task140_regression_tests.py"] = REPO_ROOT / "handoff/task140/tests/test_task140_namespace_and_gates.py"
    elif RUN_NAMESPACE == "TASK141":
        paths["task141_runner.py"] = TASK141_RUNTIME / "task141_runner.py"
        paths["task141_policy.py"] = TASK141_RUNTIME / "task141_policy.py"
        paths["task141_regression_tests.py"] = REPO_ROOT / "handoff/task141/tests/test_task141_policy.py"
    elif RUN_NAMESPACE == "TASK142":
        paths["task142_policy.py"] = TASK142_RUNTIME / "task142_policy.py"
        paths["task142_runner.py"] = TASK142_RUNTIME / "task142_runner.py"
        paths["task142_policy_tests.py"] = REPO_ROOT / "handoff/task142/tests/test_task142_policy.py"
    elif RUN_NAMESPACE in {"TASK148", "TASK149"}:
        index = 138 if RUN_NAMESPACE == "TASK148" else 139
        paths.update({
            "task148_contract.py": TASK148_RUNTIME / "task148_contract.py",
            "task148_policy.py": TASK148_RUNTIME / "task148_policy.py",
            "task148_pytest_plugin.py": TASK148_RUNTIME / "task148_pytest_plugin.py",
            "task148_verifier_adapter.py": TASK148_RUNTIME / "task148_verifier_adapter.py",
            "task148_policy_tests.py": REPO_ROOT / "handoff/task148/tests/test_task148_contract.py",
            "task144_static_contract.py": TASK144_RUNTIME / "task144_static_contract.py",
            f"TASK144_INDEX{index}_SEMANTIC_POLICY_V1.json": TASK144_CONFIG_DIR / f"index{index}_semantic_policy_v1.json",
            f"TASK144_INDEX{index}_STATIC_COVERAGE_EVIDENCE_V1.json": TASK144_EVIDENCE_DIR / f"index{index}_static_evidence_v1.json",
            "task144_readiness": REPO_ROOT / "handoff/task144/TASK144_PRIMARY_READINESS.json",
            "task148_runner.py": TASK148_RUNTIME / ("task148_runner.py" if index == 138 else "task149_runner.py"),
        })
    if any(not path.is_file() for path in paths.values()):
        raise GateError("a Task137 runtime dependency is missing")
    observed = {name: sha256_file(path) for name, path in sorted(paths.items())}
    return {"files_sha256": observed, "identity_sha256": canonical_sha256(observed)}


def resource_snapshot(*, before_build: bool = False) -> dict[str, Any]:
    python_version = sys.version.split()[0]
    if python_version != "3.12.14":
        raise GateError("Task137 requires the fixed server Python 3.12.14")
    docker_root = Path(core.docker_output(["docker", "info", "--format", "{{.DockerRootDir}}"])).resolve()
    free = core.free_space_bytes(docker_root)
    root_free_disk = shutil.disk_usage(docker_root).free
    if free != root_free_disk:
        raise GateError("Docker-root free-space readings disagree")
    if free <= MIN_DOCKER_FREE:
        raise GateError("Docker-root free space is at/below the 40-GiB hard floor")
    warning = free <= WARN_DOCKER_FREE
    if before_build and warning and free - BUILD_GROWTH_STOP <= MIN_DOCKER_FREE:
        raise GateError("44-GiB warning review found insufficient headroom for the build stop threshold")
    data_root = Path("/mnt/data")
    data_free = core.free_space_bytes(data_root)
    memory = core.available_memory_bytes()
    if data_free <= MIN_DATA_FREE or memory <= MIN_HOST_MEMORY:
        raise GateError("host data-space or memory gate failed")
    active_count = len([line for line in core.docker_output(["docker", "ps", "-q"]).splitlines() if line])
    docker_usage = core.docker_output(["docker", "system", "df"])
    owned = core.docker_output(["docker", "ps", "-aq", "--filter",
                                f"label={DOCKER_OWNER_LABEL}"])
    if owned:
        raise GateError("Task137-owned container exists before this operation")
    base = core.docker_output([
        "docker", "image", "inspect", BASE_REFERENCE, "--format",
        '{{.Id}}|{{.Os}}|{{.Architecture}}|{{.Size}}',
    ]).split("|")
    if len(base) != 4 or base[:3] != [BASE_DIGEST, "linux", "amd64"]:
        raise GateError("pinned Ubuntu 22.04 base image identity is unavailable")
    return {
        "fixed_python": python_version, "docker_root": str(docker_root),
        "docker_server_version": core.docker_output(["docker", "info", "--format", "{{.ServerVersion}}"]),
        "docker_root_free_bytes": free, "docker_44_gib_warning": warning,
        "build_growth_stop_bytes": BUILD_GROWTH_STOP,
        "headroom_after_max_growth_bytes": free - BUILD_GROWTH_STOP,
        "mnt_data_free_bytes": data_free, "host_memory_available_bytes": memory,
        "active_container_count_only": active_count,
        "docker_system_df": docker_usage,
        "task137_owned_containers": 0,
        "base_image_id": base[0], "base_os": base[1], "base_architecture": base[2],
        "base_size_bytes": int(base[3]),
    }


def require_task140_docker_headroom(resources: dict[str, Any], operation: str) -> None:
    """Keep the 44-GiB warning band closed for overnight qualification work."""
    if RUN_NAMESPACE not in {"TASK140", "TASK141", "TASK142", "TASK148", "TASK149"}:
        return
    free = resources.get("docker_root_free_bytes")
    warning = resources.get("docker_44_gib_warning")
    if type(free) is not int or free <= WARN_DOCKER_FREE or warning is not False:
        raise GateError(f"Task140 Docker headroom gate blocks {operation}")


def wait_for_docker_root_quiescence(root: Path, baseline_free: int,
                                    *, timeout_seconds: int = 60) -> dict[str, Any]:
    """After our build client exits, require the shared Docker root to settle."""
    samples: list[dict[str, Any]] = []
    previous: int | None = None
    stable_transitions = 0
    started = time.monotonic()
    while time.monotonic() - started <= timeout_seconds:
        free = core.free_space_bytes(root)
        growth = baseline_free - free
        sample = {"timestamp_utc": utc_now(), "free_bytes": free, "growth_bytes": growth}
        samples.append(sample)
        stable_transitions = stable_transitions + 1 if previous == free else 0
        previous = free
        if stable_transitions >= 3:
            return {"status": "PASS", "stable_samples": len(samples), "samples": samples,
                    "growth_bytes": growth, "hard_floor_respected": free > MIN_DOCKER_FREE,
                    "growth_budget_respected": growth < BUILD_GROWTH_STOP}
        time.sleep(2)
    final_free = core.free_space_bytes(root)
    growth = baseline_free - final_free
    return {"status": "NOT_QUIESCENT", "stable_samples": len(samples), "samples": samples,
            "growth_bytes": growth, "hard_floor_respected": final_free > MIN_DOCKER_FREE,
            "growth_budget_respected": growth < BUILD_GROWTH_STOP}


def verify_task137_static_gate(commit: str, expected_runtime_identity: dict[str, Any]) -> dict[str, Any]:
    """Bind immutable Task135 V1 and its reviewed Task137 V2 correction to this checkout."""
    if RUN_NAMESPACE == "TASK141":
        return verify_task141_static_gate(commit, expected_runtime_identity)
    if RUN_NAMESPACE == "TASK142":
        return verify_task142_static_gate(commit, expected_runtime_identity)
    if RUN_NAMESPACE in {"TASK148", "TASK149"}:
        if not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise GateError("Task148/149 requires a full source commit")
        index = 138 if RUN_NAMESPACE == "TASK148" else 139
        config, manifests = make_config(index)
        bundle = manifests["policy_bundle"]
        policy = bundle["policy"]
        evidence = bundle["evidence"]
        if (policy.get("static_semantics_status") != "STATIC_SEMANTICS_QUALIFIED"
                or bundle["source_audit"].get("status") != "SOURCE_IDENTITY_AND_TESTCASE_BINDINGS_PASS"
                or bundle["source_audit"].get("expanded_verifier_cases")
                != policy.get("verifier", {}).get("expanded_case_count")
                or bundle["source_audit"].get("expanded_initial_state_cases")
                != policy.get("initial_state", {}).get("expanded_case_count")):
            raise GateError("Task144 source-derived contract is not fully resolved")
        return {
            "status": f"{RUN_NAMESPACE}_TASK144_STATIC_POLICY_PASS",
            "code_commit": commit,
            "task122_manifest_sha256": config["source"]["task122_manifest_sha256"],
            "source_tree_sha256": config["source"]["tree_sha256"],
            "verifier_sha256": config["verifier"]["sha256"],
            "initial_state_sha256": config["initial_state"]["sha256"],
            "reference_sha256": config["reference"]["sha256"],
            "policy_sha256": config["semantic_audit"]["policy_sha256"],
            "evidence_sha256": config["semantic_audit"]["evidence_sha256"],
            "verifier_case_count": config["verifier"]["expected_case_count"],
            "initial_state_case_count": config["initial_state"]["expected_case_count"],
            "container_user_contract": config["build"]["dockerfile_user_contract"],
            "runtime_identity_sha256": expected_runtime_identity.get("identity_sha256"),
            "task123_entry": "NOT_USED_TASK122_AND_TASK144_ONLY",
        }
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise GateError("Task137 requires a full source commit")
    try:
        policy_v1 = _load_json(TASK135_POLICY)
        evidence_v1 = _load_json(TASK135_EVIDENCE)
        policy_v2 = _load_json(TASK137_POLICY)
        evidence_v2 = _load_json(TASK137_EVIDENCE)
        source_recheck = _load_json(TASK137_SOURCE_RECHECK)
        validate_static_policy(policy_v1, evidence_v1)
        source_root = Path(_manifest_entry(
            TASK122_MANIFEST, 135, TASKS[135], kind="task122")["environment_source"]["source_tree_root"])
        live_recheck = independent_source_audit.build_report(source_root, TASK135_POLICY, TASK135_EVIDENCE)
        if canonical_bytes(live_recheck) != canonical_bytes(source_recheck):
            raise Task137PolicyError("stored independent path recheck differs from frozen source")
        validate_v2_lineage(
            policy_v1=policy_v1, evidence_v1=evidence_v1,
            policy_v2=policy_v2, evidence_v2=evidence_v2,
            source_recheck=source_recheck,
            policy_v1_sha256=sha256_file(TASK135_POLICY),
            evidence_v1_sha256=sha256_file(TASK135_EVIDENCE),
            source_recheck_sha256=sha256_file(TASK137_SOURCE_RECHECK),
            source_recheck_code_sha256=sha256_file(TASK137_RUNTIME / "task137_source_hash_recheck.py"),
        )
    except (Task135PolicyError, Task137PolicyError, OSError, ValueError, KeyError) as exc:
        raise GateError("Task137 V1/V2 source-bound policy chain is unavailable or invalid") from exc
    bindings = {
        "handoff/task135/runtime/task135_semantics.py": (
            TASK135_RUNTIME / "task135_semantics.py", TASK137_RUNTIME / "task135_semantics.py"),
        "handoff/task135/config/TASK135_INDEX135_FROZEN_POLICY.json": (
            TASK135_CONFIG_DIR / "TASK135_INDEX135_FROZEN_POLICY.json", TASK135_POLICY),
        "handoff/task135/config/TASK135_STATIC_COVERAGE_EVIDENCE.json": (
            TASK135_CONFIG_DIR / "TASK135_STATIC_COVERAGE_EVIDENCE.json", TASK135_EVIDENCE),
    }
    for relative, (upstream_path, task137_copy) in bindings.items():
        result = subprocess.run(["git", "show", f"{TASK135_COMMIT}:{relative}"], cwd=REPO_ROOT,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, check=False, env=core.minimal_env())
        accepted_sha = hashlib.sha256(result.stdout).hexdigest()
        if (result.returncode or not upstream_path.is_file() or not task137_copy.is_file()
                or accepted_sha != sha256_file(upstream_path)
                or accepted_sha != sha256_file(task137_copy)):
            raise GateError("Task137 Task135 source artifact differs from the accepted commit")
    if policy_v1.get("source_tree_sha256") != "4db9fb21c31d850314d14ecc26ecc7e690cca17ae3707998d08b4f245179fb7a":
        raise GateError("Task135 V1 source-tree identity is not the frozen index135 tree")
    return {
        "status": "TASK137_V1_TO_V2_POLICY_LINEAGE_PASS",
        "accepted_task135_commit": TASK135_COMMIT,
        "task137_code_commit": commit,
        "task135_v1_policy_sha256": sha256_file(TASK135_POLICY),
        "task135_v1_evidence_sha256": sha256_file(TASK135_EVIDENCE),
        "task137_v2_policy_sha256": sha256_file(TASK137_POLICY),
        "task137_v2_evidence_sha256": sha256_file(TASK137_EVIDENCE),
        "source_recheck_sha256": sha256_file(TASK137_SOURCE_RECHECK),
        "runtime_identity_sha256": expected_runtime_identity.get("identity_sha256"),
    }


def _copy_file(source: Path, target: Path, mode: int = 0o444) -> None:
    if not source.is_file() or source.is_symlink():
        raise GateError("staging source is not a regular file")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with source.open("rb") as src, target.open("xb") as dst:
        shutil.copyfileobj(src, dst)
        dst.flush()
        os.fsync(dst.fileno())
    os.chmod(target, mode)


def runtime_source_paths() -> dict[str, Path]:
    paths = {
        "task137_contract.py": TASK137_RUNTIME / "task137_contract.py",
        "task137_semantics.py": TASK137_RUNTIME / "task137_semantics.py",
        "task137_policy.py": TASK137_RUNTIME / "task137_policy.py",
        "task137_policy_contract.py": TASK137_RUNTIME / "task137_policy_contract.py",
        "task137_source_hash_recheck.py": TASK137_RUNTIME / "task137_source_hash_recheck.py",
        "task137_pytest_plugin.py": TASK137_RUNTIME / "task137_pytest_plugin.py",
        "task137_container_phase.py": TASK137_RUNTIME / "task137_container_phase.py",
        "task137_verifier_adapter.py": TASK137_RUNTIME / "task137_verifier_adapter.py",
        "task137_assembly_probe.py": TASK137_RUNTIME / "task137_assembly_probe.py",
        "task135_semantics.py": TASK137_RUNTIME / "task135_semantics.py",
        "TASK135_INDEX135_FROZEN_POLICY.json": TASK135_POLICY,
        "TASK135_STATIC_COVERAGE_EVIDENCE.json": TASK135_EVIDENCE,
        "TASK137_INDEX135_SEMANTIC_POLICY_V2.json": TASK137_POLICY,
        "TASK137_STATIC_COVERAGE_EVIDENCE_V2.json": TASK137_EVIDENCE,
        "TASK137_SOURCE_HASH_RECHECK.json": TASK137_SOURCE_RECHECK,
        "task132_verifier_contract.py": TASK132_RUNTIME / "task132_verifier_contract.py",
    }
    if RUN_NAMESPACE == "TASK141":
        paths["task141_policy.py"] = TASK141_RUNTIME / "task141_policy.py"
    elif RUN_NAMESPACE == "TASK142":
        paths["task142_policy.py"] = TASK142_RUNTIME / "task142_policy.py"
    elif RUN_NAMESPACE in {"TASK148", "TASK149"}:
        index = 138 if RUN_NAMESPACE == "TASK148" else 139
        paths.update({
            "task148_contract.py": TASK148_RUNTIME / "task148_contract.py",
            "task148_policy.py": TASK148_RUNTIME / "task148_policy.py",
            "task148_pytest_plugin.py": TASK148_RUNTIME / "task148_pytest_plugin.py",
            "task148_verifier_adapter.py": TASK148_RUNTIME / "task148_verifier_adapter.py",
            f"TASK144_INDEX{index}_SEMANTIC_POLICY_V1.json":
                TASK144_CONFIG_DIR / f"index{index}_semantic_policy_v1.json",
            f"TASK144_INDEX{index}_STATIC_COVERAGE_EVIDENCE_V1.json":
                TASK144_EVIDENCE_DIR / f"index{index}_static_evidence_v1.json",
            "task148_runner_entry.py": TASK148_RUNTIME / ("task148_runner.py" if index == 138 else "task149_runner.py"),
        })
    return paths


def file_manifest(root: Path) -> dict[str, str]:
    return {path.relative_to(root).as_posix(): sha256_file(path)
            for path in sorted(root.rglob("*")) if path.is_file()}


def manifest_text(files: dict[str, str]) -> str:
    return "".join(f"{digest}  {name}\n" for name, digest in sorted(files.items()))


def use_bundled_docker_frontend(text: str) -> str:
    syntax_directive = "# syntax=docker/dockerfile:1"
    syntax_lines = [line.strip() for line in text.splitlines()
                    if line.strip().lower().startswith("# syntax=")]
    if len(syntax_lines) > 1 or any(line != syntax_directive for line in syntax_lines):
        raise GateError("derived Dockerfile contains an unapproved frontend directive")
    if syntax_lines:
        text = "\n".join(line for line in text.splitlines()
                          if line.strip() != syntax_directive) + "\n"
    supported_instructions = {"FROM", "LABEL", "RUN", "ENV", "WORKDIR", "USER", "CMD"}
    lines = text.splitlines()
    pending_heredocs: list[tuple[str, bool]] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if pending_heredocs:
            delimiter, strip_tabs = pending_heredocs[0]
            candidate = line.lstrip("\t") if strip_tabs else line
            if candidate == delimiter:
                pending_heredocs.pop(0)
            index += 1
            continue
        parts = [line]
        index += 1
        while parts[-1].rstrip().endswith("\\") and index < len(lines):
            parts[-1] = parts[-1].rstrip()[:-1]
            parts.append(lines[index])
            index += 1
        logical = " ".join(part.strip() for part in parts).strip()
        stripped = logical
        if not stripped or stripped.startswith("#"):
            continue
        instruction = stripped.split(None, 1)[0].upper()
        if instruction not in supported_instructions:
            raise GateError("derived Dockerfile uses an instruction outside the bundled frontend contract")
        if instruction == "RUN" and stripped.upper().startswith("RUN --"):
            raise GateError("derived Dockerfile RUN flags require a non-default frontend")
        for match in re.finditer(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2", logical):
            pending_heredocs.append((match.group(3), match.group(1) == "-"))
    if pending_heredocs:
        raise GateError("derived Dockerfile contains an unterminated heredoc")
    return text


def derive_recipe(config: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    source_root = Path(config["source"]["root"])
    text, recipe = prior.derive_build_recipe(config, source_root)
    if "org.rlsd.task133." not in text:
        raise GateError("Task133-derived recipe labels were not found; refusing a blind rewrite")
    text = use_bundled_docker_frontend(text)
    text = text.replace("org.rlsd.task133.", f"org.rlsd.{RUN_SLUG}.")
    recipe = dict(recipe)
    recipe["schema"] = f"{RUN_NAMESPACE}_DERIVED_DOCKER_RECIPE_V1"
    recipe["frontend_resolution"] = "Docker daemon bundled default frontend; no external syntax image fetch"
    recipe["derived_recipe_sha256"] = sha256_bytes(text.encode("utf-8"))
    recipe["task_id"] = config["task_id"]
    recipe["ordered_index"] = config["ordered_index"]
    if "org.rlsd.task133." in text or f"org.rlsd.{RUN_SLUG}." not in text:
        raise GateError("Docker recipe namespace migration failed")
    return text, recipe


def image_tag(config: dict[str, Any], recipe: dict[str, Any], commit: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise GateError("Task137 image tag requires the full frozen Git commit")
    task_suffix = config["task_id"].rsplit("_", 1)[-1]
    recipe_sha = recipe.get("derived_recipe_sha256")
    if not isinstance(recipe_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", recipe_sha):
        raise GateError("Task137 image tag requires a validated recipe digest")
    return (f"rlsd-{RUN_SLUG}/index{config['ordered_index']}-{task_suffix}:"
            f"{recipe_sha[:12]}-{commit[:12]}")


def build_image(config: dict[str, Any], attempt_root: Path, commit: str) -> dict[str, Any]:
    before = resource_snapshot(before_build=True)
    require_task140_docker_headroom(before, "Docker build start")
    recipe_text, recipe = derive_recipe(config)
    context = attempt_root / "build_context"
    context.mkdir(mode=0o700)
    dockerfile = context / "Dockerfile"
    write_exclusive(dockerfile, recipe_text.encode("utf-8"))
    if file_manifest(context) != {"Dockerfile": sha256_file(dockerfile)}:
        raise GateError("Task137 build context contains unexpected files")
    tag = image_tag(config, recipe, commit)
    inspect = subprocess.run(["docker", "image", "inspect", tag], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, check=False,
                             env=core.minimal_env())
    if inspect.returncode == 0:
        raise GateError("Task137 image tag already exists; refusing implicit reuse or overwrite")
    if inspect.returncode != 1:
        raise GateError("cannot establish that Task137 image tag is unused")
    root = Path(before["docker_root"])
    log_path, disk_path = attempt_root / "docker-build.log", attempt_root / "docker-build-disk.tsv"
    owner = f"{RUN_SLUG}-index{config['ordered_index']}-{uuid.uuid4().hex[:12]}"
    command = ["docker", "build", "--progress=plain", "--pull=false", "--network=default",
               "--tag", tag, "--label", f"{DOCKER_OWNER_LABEL}={owner}",
               "--label", f"{DOCKER_INDEX_LABEL}={config['ordered_index']}",
               "--label", f"org.rlsd.{RUN_SLUG}.task-id={config['task_id']}",
               "--label", f"org.rlsd.{RUN_SLUG}.recipe-sha256={recipe['derived_recipe_sha256']}",
               "--label", f"org.rlsd.{RUN_SLUG}.source-tree-sha256={config['source']['tree_sha256']}",
               "--label", f"org.rlsd.{RUN_SLUG}.code-commit={commit}",
               "--file", str(dockerfile), str(context)]
    baseline = before["docker_root_free_bytes"]
    with log_path.open("xb") as log, disk_path.open("x", encoding="utf-8") as disk:
        disk.write("utc\tfree_bytes\tgrowth_bytes\tstate\n"); disk.flush(); os.fsync(disk.fileno())
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log,
                                 stderr=subprocess.STDOUT, start_new_session=True,
                                 close_fds=True, env=core.minimal_env())
        started, stop_reason = time.monotonic(), None
        try:
            while child.poll() is None:
                free = core.free_space_bytes(root)
                growth = baseline - free
                elapsed = time.monotonic() - started
                if free <= MIN_DOCKER_FREE:
                    stop_reason = "Docker root reached the 40-GiB hard floor"
                elif growth >= BUILD_GROWTH_STOP:
                    stop_reason = "Task137 build reached the 2.25-GiB growth stop"
                elif elapsed >= BUILD_TIMEOUT:
                    stop_reason = "Task137 build timeout"
                disk.write(f"{utc_now()}\t{free}\t{growth}\t{stop_reason or 'building'}\n")
                disk.flush()
                if stop_reason:
                    os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL); child.wait(timeout=15)
                    break
                time.sleep(2)
        except BaseException:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL); child.wait(timeout=10)
            raise
        returncode = child.wait()
        quiescence = wait_for_docker_root_quiescence(root, baseline)
        for sample in quiescence["samples"]:
            disk.write(f"{sample['timestamp_utc']}\t{sample['free_bytes']}\t{sample['growth_bytes']}\tpost-build-quiescence\n")
        after = core.free_space_bytes(root)
        if (quiescence["status"] != "PASS" or not quiescence["hard_floor_respected"]
                or not quiescence["growth_budget_respected"]):
            stop_reason = stop_reason or "Docker root did not settle within the post-build resource guard"
        disk.write(f"{utc_now()}\t{after}\t{baseline-after}\tfinal:rc={returncode};stop={stop_reason or 'none'}\n")
        disk.flush(); os.fsync(disk.fileno()); log.flush(); os.fsync(log.fileno())
    if stop_reason or returncode != 0:
        raise GateError(f"Task137 image build did not complete cleanly: {stop_reason or 'docker build failed'}")
    if baseline - after >= BUILD_GROWTH_STOP or after <= MIN_DOCKER_FREE:
        raise GateError("Task137 post-build disk budget verification failed")
    observed = core.docker_output([
        "docker", "image", "inspect", tag, "--format",
        '{{.Id}}|{{.Os}}|{{.Architecture}}|{{.Size}}|{{index .Config.Labels "org.rlsd.' + RUN_SLUG + '.task-id"}}|{{index .Config.Labels "org.rlsd.' + RUN_SLUG + '.recipe-sha256"}}|{{index .Config.Labels "org.rlsd.' + RUN_SLUG + '.source-tree-sha256"}}|{{index .Config.Labels "org.rlsd.' + RUN_SLUG + '.code-commit"}}',
    ]).split("|")
    expected = ["linux", "amd64", config["task_id"], recipe["derived_recipe_sha256"],
                config["source"]["tree_sha256"], commit]
    if len(observed) != 8 or observed[1:3] + observed[4:] != expected:
        raise GateError("built Task137 image labels or platform mismatch")
    return {
        "schema": "TASK137_DOCKER_BUILD_RECEIPT_V1", "status": "IMAGE_BUILT",
        "task_id": config["task_id"], "ordered_index": config["ordered_index"],
        "code_commit": commit, "image_tag": tag, "image_id": observed[0],
        "os": observed[1], "architecture": observed[2], "image_size_bytes": int(observed[3]),
        "recipe": recipe, "recipe_file_sha256": sha256_file(dockerfile),
        "build_context_files": ["Dockerfile"], "docker_root_free_before_bytes": baseline,
        "docker_root_free_after_bytes": after, "docker_root_growth_bytes": baseline-after,
        "build_log_sha256": sha256_file(log_path), "disk_log_sha256": sha256_file(disk_path),
        "post_build_quiescence": quiescence,
        "no_pull": True, "task_runtime_network": "none",
    }


def verify_image(config: dict[str, Any], build: dict[str, Any]) -> dict[str, Any]:
    observed = core.docker_output([
        "docker", "image", "inspect", build["image_id"], "--format",
        '{{.Id}}|{{.Os}}|{{.Architecture}}|{{.Size}}|{{index .Config.Labels "org.rlsd.' + RUN_SLUG + '.task-id"}}|{{index .Config.Labels "org.rlsd.' + RUN_SLUG + '.recipe-sha256"}}|{{index .Config.Labels "org.rlsd.' + RUN_SLUG + '.source-tree-sha256"}}|{{index .Config.Labels "org.rlsd.' + RUN_SLUG + '.code-commit"}}',
    ]).split("|")
    expected = (build["image_id"], "linux", "amd64", config["task_id"],
                build["recipe"]["derived_recipe_sha256"], config["source"]["tree_sha256"],
                build["code_commit"])
    if len(observed) != 8 or (observed[0], observed[1], observed[2], *observed[4:]) != expected:
        raise GateError("Task137 image identity changed")
    return {"image_id": observed[0], "os": observed[1], "architecture": observed[2],
            "size_bytes": int(observed[3]), "task_id": observed[4],
            "recipe_sha256": observed[5], "source_tree_sha256": observed[6],
            "code_commit": observed[7]}


def reuse_task138_image(config: dict[str, Any]) -> dict[str, Any]:
    """Bind Task139/140 runs to the already-qualified Task138 image, without build/pull."""
    if sha256_file(TASK138_PREFLIGHT_PATH) != TASK138_PREFLIGHT_SHA256:
        raise GateError("Task138 preflight identity changed; refusing image reuse")
    source = _read_json(TASK138_PREFLIGHT_PATH, "Task138 image provenance receipt is unreadable")
    original_build = source.get("build", {})
    original_image = source.get("image", {})
    recipe = original_build.get("recipe", {})
    if (source.get("schema") != "TASK138_PREFLIGHT_V1"
            or source.get("status") != "TASK138_PREFLIGHT_PASS"
            or source.get("code_commit") != TASK138_BUILD_COMMIT
            or source.get("config", {}).get("task_id") != config.get("task_id")
            or source.get("config", {}).get("source", {}).get("tree_sha256")
            != config.get("source", {}).get("tree_sha256")
            or original_build.get("status") != "IMAGE_BUILT"
            or original_image.get("image_id") != TASK138_IMAGE_ID
            or original_build.get("image_id") != TASK138_IMAGE_ID
            or recipe.get("derived_recipe_sha256") != original_image.get("recipe_sha256")
            or original_image.get("source_tree_sha256") != config["source"]["tree_sha256"]):
        raise GateError("Task138 preflight does not prove the frozen Task139 image provenance")
    return {
        "schema": f"{RUN_NAMESPACE}_REUSED_TASK138_IMAGE_V1",
        "status": "REUSED_EXISTING_IMAGE_NO_BUILD_NO_PULL",
        "image_id": TASK138_IMAGE_ID,
        "code_commit": TASK138_BUILD_COMMIT,
        "task_id": config["task_id"],
        "source_tree_sha256": config["source"]["tree_sha256"],
        "recipe": {"derived_recipe_sha256": recipe["derived_recipe_sha256"]},
        "source_preflight_sha256": TASK138_PREFLIGHT_SHA256,
        "source_preflight_path": str(TASK138_PREFLIGHT_PATH),
        "source_build_receipt_sha256": canonical_sha256(original_build),
        "source_image_receipt_sha256": canonical_sha256(original_image),
        "no_build": True,
        "no_pull": True,
    }


def verify_task139_reused_image(config: dict[str, Any], build: dict[str, Any]) -> dict[str, Any]:
    if (build.get("schema") != f"{RUN_NAMESPACE}_REUSED_TASK138_IMAGE_V1"
            or build.get("status") != "REUSED_EXISTING_IMAGE_NO_BUILD_NO_PULL"
            or build.get("no_build") is not True or build.get("no_pull") is not True
            or build.get("image_id") != TASK138_IMAGE_ID
            or build.get("source_preflight_sha256") != TASK138_PREFLIGHT_SHA256
            or build.get("source_tree_sha256") != config["source"]["tree_sha256"]):
        raise GateError("Task139 existing-image provenance receipt is malformed")
    observed = core.docker_output([
        "docker", "image", "inspect", TASK138_IMAGE_ID, "--format",
        '{{.Id}}|{{.Os}}|{{.Architecture}}|{{.Size}}|'
        '{{index .Config.Labels "org.rlsd.task138.task-id"}}|'
        '{{index .Config.Labels "org.rlsd.task138.recipe-sha256"}}|'
        '{{index .Config.Labels "org.rlsd.task138.source-tree-sha256"}}|'
        '{{index .Config.Labels "org.rlsd.task138.code-commit"}}',
    ]).split("|")
    expected = [TASK138_IMAGE_ID, "linux", "amd64", config["task_id"],
                build["recipe"]["derived_recipe_sha256"],
                config["source"]["tree_sha256"], TASK138_BUILD_COMMIT]
    if len(observed) != 8 or [observed[0], observed[1], observed[2], *observed[4:]] != expected:
        raise GateError("Task139 reused image ID or Task138 provenance labels do not match")
    return {"image_id": observed[0], "os": observed[1], "architecture": observed[2],
            "size_bytes": int(observed[3]), "task_id": observed[4],
            "recipe_sha256": observed[5], "source_tree_sha256": observed[6],
            "code_commit": observed[7], "reuse_only": True}


def _verify_preflight_image(config: dict[str, Any], build: dict[str, Any]) -> dict[str, Any]:
    if RUN_NAMESPACE in {"TASK139", "TASK140"}:
        return verify_task139_reused_image(config, build)
    image = verify_image(config, build)
    if RUN_NAMESPACE in {"TASK148", "TASK149"}:
        image["container_identity"] = config["container_identity"]
    return image


def verify_preflight_image_identity(config: dict[str, Any], build: dict[str, Any],
                                    attempt_root: Path,
                                    resources: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Bind the image receipt after resolving its default runtime identity.

    For Task148/149 the first inspect is used to run an image-default UID/GID
    probe. That probe updates ``config.container_identity``; re-inspect after
    it so the frozen image receipt contains the same resolved identity as the
    staged config and later preflight validator.
    """
    image = _verify_preflight_image(config, build)
    identity_probe = None
    if RUN_NAMESPACE in {"TASK148", "TASK149"}:
        identity_probe = probe_image_default_identity(
            config, image["image_id"], attempt_root, resources)
        build["image_default_identity_probe"] = identity_probe
        image = _verify_preflight_image(config, build)
    return image, identity_probe


def _stage_runtime_bundle(config: dict[str, Any], runtime: Path, tests: Path,
                          reference: Path, source_root: Path) -> dict[str, Any]:
    runtime.mkdir(mode=0o700, parents=True)
    tests.mkdir(mode=0o700, parents=True)
    reference.mkdir(mode=0o700, parents=True)
    sources = runtime_source_paths()
    for name, path in sources.items():
        _copy_file(path, runtime / name)
    if config.get("schema") == "TASK141_TASK_ENV_CONFIG_V1":
        semantic = config["semantic_audit"]
        write_exclusive(runtime / "TASK141_INDEX133_SEMANTIC_POLICY_V1.json",
                        canonical_bytes(semantic["policy"]), 0o444)
        write_exclusive(runtime / "TASK141_INDEX133_STATIC_COVERAGE_EVIDENCE_V1.json",
                        canonical_bytes(semantic["policy_evidence"]), 0o444)
    elif config.get("schema") == "TASK142_TASK_ENV_CONFIG_V1":
        semantic = config["semantic_audit"]
        write_exclusive(runtime / "TASK142_INDEX136_SEMANTIC_POLICY_V1.json",
                        canonical_bytes(semantic["policy"]), 0o444)
        write_exclusive(runtime / "TASK142_INDEX136_STATIC_COVERAGE_EVIDENCE_V1.json",
                        canonical_bytes(semantic["policy_evidence"]), 0o444)
    elif config.get("schema") == "TASK148_TASK_ENV_CONFIG_V1":
        semantic = config["semantic_audit"]
        write_exclusive(runtime / "task148_case_map.json",
                        canonical_bytes({"case_map": task148_policy.build_case_map(semantic["policy"])}), 0o444)
    _copy_file(source_root / config["verifier"]["path"], tests / "test_final_state.py")
    _copy_file(source_root / config["initial_state"]["path"], runtime / "test_initial_state.py")
    _copy_file(source_root / config["reference"]["path"], reference / "solve.sh",
               int(config["reference"]["mode_octal"], 8))
    if RUN_NAMESPACE in {"TASK148", "TASK149"}:
        # These are bind-mount leaf directories. The phase container runs with
        # all capabilities dropped, so host mode 0700 would make even 0444
        # inputs unreachable. Keep both trees read-only and traversable.
        os.chmod(tests, 0o555)
        os.chmod(reference, 0o555)
    _copy_file(runtime.parent / "task_config.json", runtime / "task_config.json")
    manifest = file_manifest(runtime)
    write_exclusive(runtime / "TASK137_RUNTIME_SHA256SUMS.txt",
                    manifest_text(manifest).encode("ascii"), 0o444)
    for path in sorted((item for item in runtime.rglob("*") if item.is_dir()),
                       key=lambda item: len(item.parts), reverse=True):
        os.chmod(path, 0o555)
    os.chmod(runtime, 0o555)
    return {
        "runtime_files_sha256": manifest,
        "runtime_manifest_sha256": sha256_file(runtime / "TASK137_RUNTIME_SHA256SUMS.txt"),
        "runtime_tree_sha256": source_tree_identity(runtime),
        "test_files_sha256": file_manifest(tests),
        "reference_files_sha256": file_manifest(reference),
        "reference_mode_octal": format(stat.S_IMODE((reference / "solve.sh").stat().st_mode), "03o"),
    }


def runtime_bundle_matches(runtime: Path, expected_files: dict[str, str],
                           expected_manifest_sha256: str) -> bool:
    """Validate payload files and their detached manifest without self-inclusion."""
    manifest_path = runtime / "TASK137_RUNTIME_SHA256SUMS.txt"
    if not manifest_path.is_file() or sha256_file(manifest_path) != expected_manifest_sha256:
        return False
    actual = file_manifest(runtime)
    actual.pop("TASK137_RUNTIME_SHA256SUMS.txt", None)
    if actual != expected_files:
        return False
    try:
        manifest: dict[str, str] = {}
        for line in manifest_path.read_text(encoding="ascii").splitlines():
            digest, name = line.split("  ", 1)
            if name in manifest or not re.fullmatch(r"[0-9a-f]{64}", digest):
                return False
            manifest[name] = digest
    except (OSError, UnicodeError, ValueError):
        return False
    return manifest == expected_files


def stage_inputs(config: dict[str, Any], attempt_root: Path) -> dict[str, Any]:
    runtime = attempt_root / "runtime_bundle"
    tests = attempt_root / "task_tests"
    reference = attempt_root / "reference_bundle"
    dep_info = prior.verify_pytest_dependency_bundle()
    if RUN_NAMESPACE in {"TASK148", "TASK149"}:
        source_deps = Path(dep_info["path"])
        staged_deps = attempt_root / "pytest_deps"
        stage_readonly_tree(source_deps, staged_deps, dep_info["tree_sha256"])
        dep_info = {**dep_info, "source_path": str(source_deps),
                    "path": str(staged_deps), "staged_readonly_copy": True}
    compat = prior.extract_pytest_compat_bundle(attempt_root)
    config_path = attempt_root / "task_config.json"
    write_json_exclusive(config_path, config, 0o444)
    staged = _stage_runtime_bundle(config, runtime, tests, reference,
                                   Path(config["source"]["root"]))
    return {
        "paths": {"runtime": str(runtime), "tests": str(tests), "reference": str(reference),
                  "config": str(config_path), "pytest_deps": dep_info["path"],
                  "pytest_compat": compat["path"]},
        **staged,
        "pytest_dependency_bundle": dep_info,
        "pytest_compat_bundle": compat,
    }


def stage_readonly_tree(source: Path, target: Path, expected_sha256: str) -> None:
    """Copy a frozen dependency tree without changing its shared source permissions."""
    source = Path(source)
    target = Path(target)
    if (source.is_symlink() or not source.is_dir() or target.exists()
            or target.is_symlink()
            or not re.fullmatch(r"[0-9a-f]{64}", str(expected_sha256))):
        raise GateError("Task148 dependency tree source/target identity is invalid")
    if source_tree_identity(source) != expected_sha256:
        raise GateError("Task148 dependency tree source SHA256 changed before staging")
    target.mkdir(mode=0o700, parents=False)
    directories = [target]
    for entry in sorted(source.rglob("*"), key=lambda item: item.relative_to(source).as_posix()):
        if entry.is_symlink():
            raise GateError("Task148 dependency tree contains an unexpected symlink")
        destination = target / entry.relative_to(source)
        if entry.is_dir():
            destination.mkdir(mode=0o700, parents=True, exist_ok=False)
            directories.append(destination)
        elif entry.is_file():
            destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            shutil.copyfile(entry, destination)
            os.chmod(destination, 0o444)
        else:
            raise GateError("Task148 dependency tree contains a non-file entry")
    for directory in sorted(directories, key=lambda item: len(item.parts), reverse=True):
        os.chmod(directory, 0o555)
    if source_tree_identity(target) != expected_sha256:
        raise GateError("Task148 staged dependency tree differs from the frozen source SHA256")


def _container_mount_args(paths: dict[str, str], evidence: Path, logs: Path,
                          *, include_reference: bool) -> list[str]:
    required = ("runtime", "tests", "pytest_deps", "pytest_compat")
    for key in required:
        if not Path(paths[key]).is_dir():
            raise GateError(f"Task137 mount source is absent: {key}")
    if not evidence.is_dir() or not logs.is_dir():
        raise GateError("Task137 writable evidence/log mount is absent")
    mounts = [
        (Path(paths["runtime"]), "/task137", True),
        (Path(paths["tests"]), "/tests", True),
        (Path(paths["pytest_deps"]), "/task137-deps", True),
        (Path(paths["pytest_compat"]), "/task137-pytest-compat", True),
        (evidence, "/evidence", False),
        (logs, "/logs", False),
    ]
    if include_reference:
        reference = Path(paths["reference"])
        if not reference.is_dir():
            raise GateError("Task137 Reference bundle is absent")
        mounts.append((reference, "/task137-reference", True))
    args: list[str] = []
    for source, target, readonly in mounts:
        if not source.exists() or source.is_symlink():
            raise GateError("Task137 mount source is not a real local path")
        args.extend(["--mount", f"type=bind,src={source.resolve()},dst={target}" + (",readonly" if readonly else "")])
    return args


def prepare_task148_writable_mount(path: Path) -> None:
    """Grant only the mounted leaf write/traverse bits; keep parents private."""
    target = Path(path)
    allowed_leaf = target.name in {"evidence", "logs"} or (
        target.name == "verifier" and target.parent.name == "logs")
    if (not allowed_leaf or target.is_symlink()
            or not target.is_dir()):
        raise GateError("Task148 writable bind mount is not an owned evidence/log directory")
    resolved = target.resolve(strict=True)
    state_root = STATE_ROOT.resolve(strict=True)
    if resolved == state_root or not resolved.is_relative_to(state_root):
        raise GateError("Task148 writable bind mount escapes its private state root")
    metadata = resolved.stat()
    if metadata.st_uid != os.getuid():
        raise GateError("Task148 writable bind mount is not owned by the executing user")
    os.chmod(resolved, 0o733)
    if stat.S_IMODE(resolved.stat().st_mode) != 0o733:
        raise GateError("Task148 writable bind mount permissions did not apply exactly")


def _docker_name(index: int, owner: str, suffix: str) -> str:
    owner_token = next((part[-8:] for part in reversed(owner.split("-"))
                        if re.fullmatch(r"[a-f0-9]{8,64}", part)), None)
    if owner_token is None:
        raise GateError("Task138 container owner has no stable hexadecimal identity token")
    name = f"{RUN_SLUG}-i{index}-{owner_token}-{suffix}"
    if not re.fullmatch(rf"{RUN_SLUG}-i\d+-[a-f0-9]{{8}}-[a-z0-9-]{{1,48}}", name) or len(name) > 127:
        raise GateError("container name is outside its isolated run namespace")
    result = subprocess.run(["docker", "ps", "-aq", "--filter", f"name=^{name}$"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, check=False, env=core.minimal_env())
    if result.returncode or result.stdout.strip():
        raise GateError("Task137 container name is unavailable")
    return name


def _docker_command(*, config: dict[str, Any], image_id: str, paths: dict[str, str],
                    evidence: Path, logs: Path, phase: str, owner: str,
                    readonly_probe: bool = False,
                    source_check_only: bool = False) -> tuple[list[str], str]:
    index = int(config["ordered_index"])
    if readonly_probe and source_check_only:
        raise GateError("a Docker command cannot combine assembly and source-check probe modes")
    if source_check_only:
        if phase not in {"pristine", "reference"}:
            raise GateError("production source-check probe only supports Pristine or Reference")
        suffix = f"source-{phase}"
        entry = ["-lc", "exec python3 -S /task137/task137_verifier_adapter.py "
                 f"--phase {phase} --source-check-only --test-file /tests/test_final_state.py "
                 "--config /task137/task_config.json"]
        reference = phase == "reference"
    elif readonly_probe:
        suffix = "assembly-probe"
        entry = ["-lc", "exec python3 -S /task137/task137_assembly_probe.py"]
        reference = False
    else:
        if phase not in PHASE_SEQUENCE:
            raise GateError("unsupported Task137 phase")
        suffix = phase
        entry = ["-lc", f"exec python3 -S /task137/task137_container_phase.py {phase}"]
        reference = phase == "reference"
    if RUN_NAMESPACE in {"TASK148", "TASK149"}:
        prepare_task148_writable_mount(evidence)
        prepare_task148_writable_mount(logs)
        if (logs / "verifier").exists():
            prepare_task148_writable_mount(logs / "verifier")
    name = _docker_name(index, owner, suffix)
    cap_args = ["--cap-drop=ALL"]
    capabilities = config["container_identity"].get("capabilities", [])
    if capabilities == ["DAC_OVERRIDE"]:
        cap_args.append("--cap-add=DAC_OVERRIDE")
    elif capabilities != []:
        raise GateError("container capability list is not an approved restricted identity")
    argv = [
        "docker", "run", "--rm", "--pull=never", "--name", name,
        "--label", f"{DOCKER_OWNER_LABEL}={owner}",
        "--label", f"{DOCKER_INDEX_LABEL}={index}",
        "--label", f"org.rlsd.{RUN_SLUG}.phase={'probe' if readonly_probe else phase}",
        "--label", f"org.rlsd.{RUN_SLUG}.task-id={config['task_id']}",
        "--cpus=1", "--memory=2g", "--pids-limit=256", "--network=none",
        *cap_args, "--security-opt=no-new-privileges",
        "--user", f"{config['container_identity']['uid']}:{config['container_identity']['gid']}",
        "--env", "CUDA_VISIBLE_DEVICES=", "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--env", f"HOME={config['container_identity']['home']}",
        "--env", "PYTHONPATH=/task137-pytest-compat:/task137-deps:/task137",
        "--env", "PYTHONNOUSERSITE=1", "--env", "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
        "--env", "NO_COLOR=1", "--env", "LANG=C.UTF-8",
    ]
    argv.extend(_container_mount_args(paths, evidence, logs, include_reference=reference))
    argv.extend(["--workdir", "/home/user"])
    if readonly_probe or source_check_only:
        argv.extend(["--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m"])
    argv.extend(["--entrypoint", "/bin/bash", image_id, *entry])
    return argv, name


def _read_json(path: Path, message: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GateError(message) from exc
    if not isinstance(value, dict):
        raise GateError(message)
    return value


def run_owned_container(command: list[str], *, root: Path, phase: str, name: str,
                        owner: str, log_path: Path, disk_path: Path,
                        timeout_seconds: int) -> dict[str, Any]:
    free = core.free_space_bytes(root)
    if free <= MIN_DOCKER_FREE:
        raise GateError("Docker root is at/below 40-GiB floor before container start")
    if free <= WARN_DOCKER_FREE:
        # The 44-GiB warning is an explicit recheck boundary. Do not start a
        # new container if the headroom has already entered the warning band.
        raise GateError("Docker root is at/below 44-GiB warning; re-review before container start")
    return core.run_container_once(
        command, phase=phase, log_path=log_path, docker_root=root,
        baseline_free=free, timeout_seconds=timeout_seconds,
        disk_log_path=disk_path, container_name=name,
        owner_label_key=DOCKER_OWNER_LABEL, owner_label_value=owner,
    )


def _copy_compat_for_e2e(preflight: dict[str, Any], e2e_root: Path) -> dict[str, Any]:
    source = Path(preflight["staged_inputs"]["paths"]["pytest_compat"])
    target = e2e_root / "pytest_compat"
    shutil.copytree(source, target, copy_function=shutil.copyfile)
    for path in target.rglob("*"):
        if path.is_file():
            os.chmod(path, 0o444)
        elif path.is_dir():
            os.chmod(path, 0o555)
    os.chmod(target, 0o555)
    return {"path": str(target), "tree_sha256": source_tree_identity(target),
            "files_sha256": file_manifest(target)}


def _synthetic_config(root: Path, actual_config: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Path]]:
    source_root = root / "synthetic_source"
    source_root.mkdir(mode=0o700)
    verifier = source_root / "test_final_state.py"
    initial = source_root / "test_initial_state.py"
    reference = source_root / "solve.sh"
    output_paths = [f"/tmp/task137-synthetic-output-{index}.txt" for index in range(1, 4)]
    output_dir = "/tmp/task137-synthetic-output-directory"
    verifier_lines = ["from pathlib import Path", "",
                      *(f"OUTPUT_{index} = Path({path!r})"
                        for index, path in enumerate(output_paths, start=1)),
                      f"OUTPUT_DIR = Path({output_dir!r})", ""]
    for index in range(1, 4):
        verifier_lines.extend([f"def test_output_{index}():",
                               f"    assert OUTPUT_{index}.exists()", ""])
    verifier_lines.extend([
        "def test_directory_conditional():",
        "    if OUTPUT_DIR.exists():",
        "        assert OUTPUT_DIR.is_dir()",
        "    else:",
        "        assert OUTPUT_DIR.exists()",
        "",
        "def test_process_state_contract():",
        "    assert 1 == 1",
        "",
    ])
    verifier.write_text("\n".join(verifier_lines), encoding="utf-8")
    initial_lines = ["from pathlib import Path", "",
                     "def test_home_exists():", "    assert Path('/home/user').is_dir()", ""]
    for index, path in enumerate(output_paths, start=1):
        initial_lines.extend([f"def test_output_{index}_starts_absent():",
                              f"    assert not Path({path!r}).exists()", ""])
    initial_lines.extend(["def test_output_directory_initial_state():",
                          f"    assert not Path({output_dir!r}).exists() or Path({output_dir!r}).is_dir()", ""])
    initial.write_text("\n".join(initial_lines), encoding="utf-8")
    reference_lines = ["#!/bin/bash", "set -e", f"mkdir -p {shlex.quote(output_dir)}"]
    reference_lines.extend(f"printf 'synthetic-only\\n' > {shlex.quote(path)}" for path in output_paths)
    reference.write_text("\n".join(reference_lines) + "\n", encoding="utf-8")
    synthetic_reference_mode = 0o444 if RUN_NAMESPACE in {"TASK148", "TASK149"} else 0o600
    os.chmod(reference, synthetic_reference_mode)
    audit = audit_test_semantics(verifier, reference, initial)
    ids = prior.derive_pytest_case_ids(verifier)
    initial_ids = prior.derive_pytest_case_ids(initial)
    output_hashes = [hashlib.sha256(path.encode("utf-8")).hexdigest() for path in output_paths]
    directory_hash = hashlib.sha256(output_dir.encode("utf-8")).hexdigest()
    functions = testcase_function_inventory(verifier)
    sites = assertion_inventory(verifier)
    source_lines = verifier.read_text(encoding="utf-8").splitlines()
    audit_by_id = {case["case_id_sha256"]: case for case in audit["cases"]}
    policy_cases = []
    for case_id, function in functions.items():
        case_audit = audit_by_id[case_id]
        failure_modes = []
        expectation: Any
        if function.startswith("test_output_"):
            expectation = "TASK_NEGATIVE"
            paths = case_audit.get("observed_path_sha256", [])
            if len(paths) != 1 or len(sites[case_id]) != 1:
                raise GateError("synthetic output test does not have a unique path/assertion")
            line, assertion_sha = next(iter(sites[case_id].items()))
            failure_modes = [{"exception_type": "AssertionError", "line": line,
                              "assertion_sha256": assertion_sha,
                              "trigger_path_sha256": paths[0]}]
        elif function == "test_directory_conditional":
            expectation = {"mode": "CONDITIONAL_ON_INITIAL_STATE", "branches": [
                {"condition": {"policy_directory_state": "ABSENT"}, "outcome": "TASK_NEGATIVE"},
                {"condition": {"policy_directory_state": "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"},
                 "outcome": "PASS"},
            ]}
            line_number = next((i for i, line_text in enumerate(source_lines, start=1)
                                if line_text.strip() == "assert OUTPUT_DIR.exists()"), None)
            if line_number is None or line_number not in sites[case_id]:
                raise GateError("synthetic directory negative assertion was not uniquely identified")
            failure_modes = [{"exception_type": "AssertionError", "line": line_number,
                              "assertion_sha256": sites[case_id][line_number],
                              "trigger_path_sha256": directory_hash}]
        elif function == "test_process_state_contract":
            expectation = "PASS"
        else:
            raise GateError("synthetic verifier contains an unclassified testcase")
        policy_cases.append({
            "case_id_sha256": case_id, "test_function": function,
            "task_output_path_sha256": case_audit.get("observed_path_sha256", []),
            "file_accesses": case_audit.get("file_accesses", []),
            "pristine_expectation": expectation,
            "assertion_sites": [{"line": line, "sha256": digest}
                                for line, digest in sorted(sites[case_id].items())],
            "allowed_failure_modes": failure_modes,
        })
    policy = {
        "schema": "TASK137_SYNTHETIC_POLICY_V1",
        "verifier_cases": policy_cases,
        "initial_state": {
            "policy_directory_path_sha256": directory_hash,
            "policy_directory_valid_states": ["ABSENT", "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"],
            "expected_absent_output_path_sha256": output_hashes,
        },
        "reference": {"created_file_path_sha256": output_hashes,
                      "created_directory_path_sha256": [directory_hash]},
    }
    source_hash = canonical_sha256({"verifier": sha256_file(verifier),
                                    "initial_state": sha256_file(initial),
                                    "reference": sha256_file(reference)})
    config = {
        "schema": "TASK137_TASK_ENV_CONFIG_V1", "execution_namespace": RUN_NAMESPACE,
        "task_id": "synthetic-task137-four-phase",
        "ordered_index": 0, "synthetic_only": True, "formal_claim_created": False,
        "source": {"tree_sha256": source_hash, "root": str(source_root),
                   "files_sha256": {"test_final_state.py": sha256_file(verifier),
                                    "test_initial_state.py": sha256_file(initial),
                                    "solve.sh": sha256_file(reference)}},
        "build": {"platform": "linux/amd64", "container_python_version_prefix": "3.10.",
                  "required_debian_packages": ["python3", "python3-pip"]},
        "verifier": {"sha256": audit["verifier_sha256"], "expected_case_count": len(ids),
                     "expected_case_id_sha256": ids, "path": "tests/test_final_state.py"},
        "semantic_audit": {"audit": audit, "policy": policy,
                           "policy_sha256": canonical_sha256(policy),
                           "policy_source": "synthetic fixture; no task content"},
        "initial_state": {"sha256": audit["initial_state_path_inventory"]["sha256"],
                          "policy_directory_path_sha256": directory_hash,
                          "policy_directory_valid_states": ["ABSENT", "PRESENT_WITHOUT_REFERENCE_ARTIFACTS"],
                          "expected_absent_output_path_sha256": output_hashes,
                          "expected_case_count": len(initial_ids),
                          "expected_case_id_sha256": initial_ids},
        "reference": {"sha256": audit["reference_sha256"],
                      "mode_octal": format(synthetic_reference_mode, "03o")},
        "runtime_verifier_source_path": "/tests/test_final_state.py",
        "runtime_path_bindings": {**dict(zip(output_hashes, output_paths)),
                                  directory_hash: output_dir},
        "container_identity": actual_config["container_identity"],
        "reset": {"normalization": NORMALIZATION, "fresh_instances": 2},
        "execution": {"pytest_timeout_seconds": 120, "phase_timeout_seconds": PHASE_TIMEOUT},
    }
    validate_config(config)
    return config, {"verifier": verifier, "initial": initial, "reference": reference}


def _stage_synthetic(preflight: dict[str, Any], e2e_root: Path,
                     synthetic_config: dict[str, Any], source_paths: dict[str, Path]) -> dict[str, Any]:
    runtime = e2e_root / "runtime"
    tests = e2e_root / "tests"
    reference = e2e_root / "reference"
    runtime.mkdir(mode=0o700); tests.mkdir(mode=0o700); reference.mkdir(mode=0o700)
    for name, source in runtime_source_paths().items():
        _copy_file(source, runtime / name)
    _copy_file(source_paths["initial"], runtime / "test_initial_state.py")
    _copy_file(source_paths["verifier"], tests / "test_final_state.py")
    synthetic_reference_mode = 0o444 if RUN_NAMESPACE in {"TASK148", "TASK149"} else 0o600
    _copy_file(source_paths["reference"], reference / "solve.sh", synthetic_reference_mode)
    if RUN_NAMESPACE in {"TASK148", "TASK149"}:
        os.chmod(tests, 0o555)
        os.chmod(reference, 0o555)
    config_path = runtime / "task_config.json"
    write_json_exclusive(config_path, synthetic_config, 0o444)
    manifest = file_manifest(runtime)
    write_exclusive(runtime / "TASK137_RUNTIME_SHA256SUMS.txt", manifest_text(manifest).encode(), 0o444)
    for path in sorted((item for item in runtime.rglob("*") if item.is_dir()),
                       key=lambda item: len(item.parts), reverse=True):
        os.chmod(path, 0o555)
    os.chmod(runtime, 0o555)
    compat = _copy_compat_for_e2e(preflight, e2e_root)
    paths = {"runtime": str(runtime), "tests": str(tests), "reference": str(reference),
             "pytest_deps": preflight["staged_inputs"]["paths"]["pytest_deps"],
             "pytest_compat": compat["path"]}
    return {"paths": paths, "runtime_files_sha256": manifest,
            "runtime_manifest_sha256": sha256_file(runtime / "TASK137_RUNTIME_SHA256SUMS.txt"),
            "runtime_tree_sha256": source_tree_identity(runtime),
            "test_files_sha256": file_manifest(tests),
            "reference_files_sha256": file_manifest(reference),
            "reference_mode_octal": format(stat.S_IMODE((reference / "solve.sh").stat().st_mode), "03o"),
            "pytest_compat": compat}


def run_assembly_probe(preflight: dict[str, Any], commit: str) -> dict[str, Any]:
    probe_root = Path(preflight["receipt_path"]).parent / "docker_assembly_probe"
    probe_root.mkdir(mode=0o700)
    evidence, logs = probe_root / "evidence", probe_root / "logs"
    evidence.mkdir(mode=0o700); logs.mkdir(mode=0o700)
    owner = f"{RUN_SLUG}-index{preflight['ordered_index']}-{preflight['attempt_id']}"
    argv, name = _docker_command(config=preflight["config"], image_id=preflight["image"]["image_id"],
                                 paths=preflight["staged_inputs"]["paths"], evidence=evidence,
                                 logs=logs, phase="probe", owner=owner, readonly_probe=True)
    root = Path(preflight["resources"]["docker_root"])
    result = run_owned_container(argv, root=root, phase="assembly-probe", name=name, owner=owner,
                                 log_path=logs / "docker-probe.log", disk_path=logs / "docker-probe-disk.tsv",
                                 timeout_seconds=PROBE_TIMEOUT)
    output = None
    for line in reversed((logs / "docker-probe.log").read_text(encoding="utf-8", errors="replace").splitlines()):
        try:
            candidate = json.loads(line)
        except json.JSONDecodeError:
            continue
        if candidate.get("schema") == "TASK137_DOCKER_ASSEMBLY_PROBE_V1":
            output = candidate; break
    if (result["returncode"] != 0 or result["stop_reason"] is not None
            or not isinstance(output, dict) or output.get("status") != "PASS"
            or output.get("container_identity") != {
                "uid": preflight["config"]["container_identity"]["uid"],
                "gid": preflight["config"]["container_identity"]["gid"],
                "home": preflight["config"]["container_identity"]["home"],
                "capabilities": preflight["config"]["container_identity"]["capabilities"],
                "capability_masks": preflight["config"]["container_identity"]["capability_masks"],
            }):
        raise GateError("actual Task137 Docker assembly probe did not pass")
    leftovers = core.docker_output(["docker", "ps", "-aq", "--filter", f"label={DOCKER_OWNER_LABEL}={owner}"])
    if leftovers:
        raise GateError("Task137 assembly probe left an owned container")
    return {"schema": "TASK137_REAL_DOCKER_PROBE_V1", "status": "PASS",
            "code_commit": commit, "probe_receipt": output, "container_removed": True,
            "container_name": name, "container_result": result,
            "docker_root_free_after_bytes": core.free_space_bytes(root)}


def run_production_source_probe(preflight: dict[str, Any], commit: str,
                                phase: str) -> dict[str, Any]:
    """Run the actual adapter's source-only gate with its production mounts."""
    if phase not in {"pristine", "reference"}:
        raise GateError("unsupported production source-check phase")
    probe_root = Path(preflight["receipt_path"]).parent / f"production_{phase}_source_probe"
    probe_root.mkdir(mode=0o700)
    evidence, logs = probe_root / "evidence", probe_root / "logs"
    evidence.mkdir(mode=0o700); logs.mkdir(mode=0o700)
    owner = f"{RUN_SLUG}-index{preflight['ordered_index']}-{preflight['attempt_id']}-{phase}"
    argv, name = _docker_command(
        config=preflight["config"], image_id=preflight["image"]["image_id"],
        paths=preflight["staged_inputs"]["paths"], evidence=evidence, logs=logs,
        phase=phase, owner=owner, source_check_only=True,
    )
    ref_targets = [arg for arg in argv if "dst=/task137-reference" in arg]
    if (phase == "pristine" and ref_targets) or (phase == "reference" and not ref_targets):
        raise GateError("production source probe mounts violate the phase-specific Reference contract")
    root = Path(preflight["resources"]["docker_root"])
    result = run_owned_container(
        argv, root=root, phase=f"source-check-{phase}", name=name, owner=owner,
        log_path=logs / "docker-source-check.log", disk_path=logs / "docker-source-check-disk.tsv",
        timeout_seconds=PROBE_TIMEOUT,
    )
    lines = (logs / "docker-source-check.log").read_text(encoding="utf-8", errors="replace").splitlines()
    receipt = None
    for line in reversed(lines):
        try:
            candidate = json.loads(line)
        except json.JSONDecodeError:
            continue
        if candidate.get("schema") == "TASK137_PRODUCTION_SOURCE_CHECK_V1":
            receipt = candidate
            break
    expected_mount = phase == "reference"
    if (result["returncode"] != 0 or result["stop_reason"] is not None
            or not isinstance(receipt, dict) or receipt.get("status") != "PASS"
            or receipt.get("phase") != phase or receipt.get("pytest_executed") is not False
            or receipt.get("reference_executed") is not False
            or receipt.get("mount_contract", {}).get("reference_mounted") is not expected_mount
            or receipt.get("mount_contract", {}).get("reference_script_read") is not expected_mount
            or receipt.get("source_contract", {}).get("status") != "PASS"
            or receipt.get("source_contract", {}).get("reference_source_read") is not expected_mount):
        raise GateError(f"actual production {phase} source-check probe failed")
    leftovers = core.docker_output(["docker", "ps", "-aq", "--filter", f"label={DOCKER_OWNER_LABEL}={owner}"])
    if leftovers:
        raise GateError(f"production {phase} source-check probe left an owned container")
    return {"schema": "TASK137_PRODUCTION_SOURCE_PROBE_V1", "status": "PASS",
            "phase": phase, "code_commit": commit, "mount_args_include_reference": bool(ref_targets),
            "probe_receipt": receipt, "container_removed": True,
            "container_name": name, "container_result": result,
            "docker_root_free_after_bytes": core.free_space_bytes(root)}


def probe_image_default_identity(config: dict[str, Any], image_id: str,
                                 attempt_root: Path, resources: dict[str, Any]) -> dict[str, Any]:
    """Resolve image-default UID/GID/capabilities and bind runtime HOME separately."""
    root = Path(resources["docker_root"])
    owner = f"{RUN_SLUG}-index{config['ordered_index']}-{uuid.uuid4().hex[:12]}"
    name = _docker_name(config["ordered_index"], owner, "image-identity")
    output, disk = attempt_root / "image-identity-probe.log", attempt_root / "image-identity-probe-disk.tsv"
    script = ("set -eu; printf 'UID='; id -u; printf 'GID='; id -g; "
              "printf 'HOME=%s\\n' \"${HOME-}\"; "
              "awk '/^(CapEff|CapPrm|CapInh|CapBnd):/ {print $1 \"=0x\" $2}' /proc/self/status")
    argv = ["docker", "run", "--rm", "--pull=never", "--name", name,
            "--label", f"{DOCKER_OWNER_LABEL}={owner}",
            "--label", f"{DOCKER_INDEX_LABEL}={config['ordered_index']}",
            "--cpus=1", "--memory=2g", "--pids-limit=256", "--network=none",
            "--cap-drop=ALL", "--security-opt=no-new-privileges", "--read-only",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=16m", "--entrypoint", "/bin/sh",
            image_id, "-lc", script]
    result = run_owned_container(argv, root=root, phase="image-identity-probe", name=name,
                                 owner=owner, log_path=output, disk_path=disk,
                                 timeout_seconds=PROBE_TIMEOUT)
    if result["returncode"] != 0 or result["stop_reason"] is not None:
        raise GateError("image-default identity probe failed")
    values = parse_image_identity_probe_output(output.read_text(encoding="utf-8", errors="strict"))
    masks = {"CapEff": "0x0", "CapPrm": "0x0", "CapInh": "0x0", "CapBnd": "0x0"}
    if any(values["capability_masks"][key] != expected for key, expected in masks.items()):
        raise GateError("image-default capability masks are unexpected")
    uid, gid, image_default_home = values["uid"], values["gid"], values["home"]
    runtime_home = config["container_identity"]["home"]
    if runtime_home != "/home/user":
        raise GateError("frozen Task144 runtime HOME contract is not /home/user")
    if config["build"]["dockerfile_user_contract"] == "IMAGE_DEFAULT_ROOT" and (uid, gid) != (0, 0):
        raise GateError("image default identity differs from the frozen no-USER Dockerfile")
    config["container_identity"] = {
        "uid": uid, "gid": gid, "home": runtime_home, "capabilities": [],
        "capability_masks": masks, "privilege_mode": "container-default-no-capabilities",
    }
    task148_policy.validate_runtime_config(config)
    if core.docker_output(["docker", "ps", "-aq", "--filter", f"label={DOCKER_OWNER_LABEL}={owner}"]):
        raise GateError("image-default identity probe left an owned container")
    return {"schema": f"{RUN_NAMESPACE}_IMAGE_DEFAULT_IDENTITY_PROBE_V1", "status": "PASS",
            "container_name": name, "container_removed": True, "image_id": image_id,
            "uid": uid, "gid": gid, "image_default_home": image_default_home,
            "home": runtime_home, "capabilities": [],
            "capability_masks": masks, "network": "none", "read_only_rootfs": True,
            "stdout_sha256": sha256_file(output), "disk_log_sha256": sha256_file(disk),
            "container_result": result}


def parse_image_identity_probe_output(raw: str) -> dict[str, Any]:
    """Strictly parse identity fields, normalizing /proc's trailing colon."""
    values: dict[str, str] = {}
    allowed = {"UID", "GID", "HOME", "CapEff", "CapPrm", "CapInh", "CapBnd"}
    for line in raw.splitlines():
        if not line:
            continue
        key, separator, value = line.strip().partition("=")
        key = key.removesuffix(":")
        if not separator or key not in allowed or key in values or not value:
            raise GateError("image-default identity probe output is malformed")
        values[key] = value
    masks = {"CapEff": "0x0", "CapPrm": "0x0", "CapInh": "0x0", "CapBnd": "0x0"}
    if set(values) != {"UID", "GID", "HOME", *masks}:
        raise GateError("image-default UID/GID or capability masks are incomplete/unexpected")
    if not values["UID"].isdecimal() or not values["GID"].isdecimal():
        raise GateError("image-default UID/GID are not decimal integers")
    for key in masks:
        if not re.fullmatch(r"0x[0-9a-fA-F]+", values[key]) or int(values[key], 16) != 0:
            raise GateError("image-default capability masks are nonzero or malformed")
    return {"uid": int(values["UID"]), "gid": int(values["GID"]), "home": values["HOME"],
            "capability_masks": masks}


def _phase_dirs(run_root: Path, phase: str) -> tuple[Path, Path, Path]:
    return core.create_phase_dirs(run_root, phase)


def _snapshot_from_evidence(evidence: Path) -> tuple[dict[str, Any], str]:
    path = evidence / "initial_snapshot.json"
    snapshot = _read_json(path, "normalized Task137 initial snapshot missing or invalid")
    if (snapshot.get("snapshot_schema") != "TASK137_HOME_TREE_SNAPSHOT_V1"
            or snapshot.get("normalization") != NORMALIZATION):
        raise GateError("Task137 snapshot identity or normalization mismatch")
    return snapshot, sha256_file(path)


def _check_initial_state(config: dict[str, Any], evidence: Path) -> dict[str, Any]:
    stdout_path, xml_path, rc_path = (evidence / name for name in (
        "initial_state.stdout.txt", "initial_state.junit.xml", "initial_state.returncode.txt"))
    if any(not path.is_file() for path in (stdout_path, xml_path, rc_path)):
        raise GateError("Task137 initial-state evidence is incomplete")
    rc_text = rc_path.read_text(encoding="ascii").strip()
    if not rc_text.isdecimal():
        raise GateError("Task137 initial-state pytest return code is malformed")
    parsed = classify_initial_state(config=config,
                                    junit_xml=xml_path.read_text(encoding="utf-8", errors="strict"),
                                    returncode=int(rc_text),
                                    stdout=stdout_path.read_text(encoding="utf-8", errors="replace"))
    saved = _read_json(evidence / "initial_state.validation.json", "initial-state validation receipt missing")
    if saved != parsed or parsed.get("status") != "INITIAL_STATE_PASS":
        raise GateError("Task137 initial-state adapter and host validation disagree")
    return {"status": parsed["status"], "parsed": parsed,
            "stdout_sha256": sha256_file(stdout_path), "junit_sha256": sha256_file(xml_path),
            "returncode": int(rc_text)}


def _validate_adapter(config: dict[str, Any], phase: str, evidence: Path,
                      logs: Path, config_sha: str, snapshot_path_state: dict[str, Any],
                      verifier_source_path: Path) -> dict[str, Any]:
    paths = {
        "receipt": evidence / "verifier_adapter_result.json",
        "junit": evidence / "verifier.junit.xml",
        "call_report": evidence / "pytest.call_reports.jsonl",
        "stdout": evidence / "verifier.stdout.txt",
        "stderr": evidence / "verifier.stderr.txt",
        "pytest_rc": evidence / "pytest.returncode.txt",
        "script_rc": evidence / "verifier_script.returncode.txt",
        "adapter_stdout": evidence / "verifier_adapter.stdout.txt",
        "adapter_stderr": evidence / "verifier_adapter.stderr.txt",
        "reward": logs / "verifier/reward.txt",
    }
    if any(not path.is_file() for path in paths.values()):
        raise GateError("Task137 structured Verifier artifacts are incomplete")
    receipt = _read_json(paths["receipt"], "Task137 adapter receipt is unreadable")
    expected_status, expected_reward = ("VALID_NEGATIVE", "0") if phase == "pristine" else ("VALID_POSITIVE", "1")
    expected_adapter_schema = ("TASK148_VERIFIER_ADAPTER_RESULT_V1"
                               if config.get("schema") == "TASK148_TASK_ENV_CONFIG_V1"
                               else "TASK137_VERIFIER_ADAPTER_RESULT_V1")
    if (receipt.get("schema") != expected_adapter_schema
            or receipt.get("task_id") != config["task_id"]
            or receipt.get("ordered_index") != config["ordered_index"]
            or receipt.get("phase") != phase
            or receipt.get("test_sha256") != config["verifier"]["sha256"]
            or receipt.get("config_sha256") != config_sha):
        raise GateError("Task137 adapter receipt identity/config mismatch")
    if (receipt.get("status") != expected_status or receipt.get("reward") != expected_reward
            or receipt.get("reward_written") is not True):
        raise GateError("Task137 adapter receipt does not match the required phase result")
    junit_text = paths["junit"].read_text(encoding="utf-8", errors="strict")
    call_report_text = paths["call_report"].read_text(encoding="utf-8", errors="strict")
    stdout_text = paths["stdout"].read_text(encoding="utf-8", errors="replace")
    stderr_text = paths["stderr"].read_bytes()
    rc_text, script_rc_text = paths["pytest_rc"].read_text().strip(), paths["script_rc"].read_text().strip()
    if not rc_text.isdecimal() or not script_rc_text.isdecimal() or int(script_rc_text) != 0:
        raise GateError("Task137 adapter process/pytest exit evidence is malformed")
    if (int(rc_text) != receipt.get("pytest_returncode")
            or receipt.get("junit_sha256") != sha256_file(paths["junit"])
            or receipt.get("call_report_sha256") != sha256_file(paths["call_report"])
            or receipt.get("stdout_sha256") != sha256_file(paths["stdout"])
            or receipt.get("stderr_sha256") != sha256_bytes(stderr_text)):
        raise GateError("Task137 adapter receipt hashes or pytest exit code disagree with files")
    receipt_path_state = receipt.get("initial_path_state")
    if phase == "pristine":
        if not isinstance(receipt_path_state, dict) or receipt_path_state != snapshot_path_state:
            raise GateError("Task137 Pristine path-state receipt differs from the phase-start snapshot")
    elif receipt_path_state is not None:
        raise GateError("Task137 Reference adapter unexpectedly includes a Pristine path-state receipt")
    classification = classify_result(config=config, junit_xml=junit_text,
                                      returncode=int(rc_text), stdout=stdout_text, phase=phase,
                                      call_report_jsonl=call_report_text,
                                      path_state=receipt_path_state,
                                      verifier_source_path=verifier_source_path)
    if (classification != receipt.get("classification")
            or classification.get("status") != expected_status
            or classification.get("reward") != expected_reward):
        raise GateError("Task137 host-side Verifier classification disagrees with adapter")
    if paths["reward"].read_text(encoding="ascii") != f"{expected_reward}\n":
        raise GateError("Task137 reward file is not the exact valid phase reward")
    return {"status": expected_status, "reward": expected_reward,
            "case_count": config["verifier"]["expected_case_count"],
            "case_id_sha256": config["verifier"]["expected_case_id_sha256"],
            "adapter_receipt_sha256": sha256_file(paths["receipt"]),
            "junit_sha256": sha256_file(paths["junit"]),
            "call_report_sha256": sha256_file(paths["call_report"]),
            "stdout_sha256": sha256_file(paths["stdout"]),
            "stderr_sha256": sha256_file(paths["stderr"]),
            "pytest_returncode": int(rc_text), "reward_file_sha256": sha256_file(paths["reward"])}


def _validate_phase(phase: str, result: dict[str, Any], context: dict[str, Any],
                    config: dict[str, Any], config_sha: str) -> dict[str, Any]:
    evidence, logs = Path(result["evidence_dir"]), Path(result["logs_dir"])
    snapshot, snapshot_file_sha = _snapshot_from_evidence(evidence)
    identity = config["container_identity"]
    if (snapshot.get("uid") != identity["uid"] or snapshot.get("gid") != identity["gid"]
            or snapshot.get("home_env") != identity["home"]
            or snapshot.get("effective_capabilities") != identity["capabilities"]
            or snapshot.get("capability_masks") != identity["capability_masks"]):
        raise GateError("Task137 phase container identity differs from its frozen UID/capability identity")
    expected_status = core.PHASE_VALIDATION_STATUS[phase]
    validation: dict[str, Any] = {"status": expected_status, "snapshot": snapshot,
                                  "snapshot_file_sha256": snapshot_file_sha,
                                  "container_identity": {
                                      "uid": snapshot["uid"], "gid": snapshot["gid"],
                                      "home": snapshot["home_env"],
                                      "capabilities": snapshot["effective_capabilities"],
                                      "capability_masks": snapshot["capability_masks"],
                                  }}
    if phase in {"pristine", "reference"}:
        initial = _check_initial_state(config, evidence)
        if phase == "reference":
            action_files = {name: evidence / name for name in (
                "action.returncode.txt", "action.sha256.txt", "action.mode.txt",
                "action.stdout.txt", "action.stderr.txt")}
            if any(not path.is_file() for path in action_files.values()):
                raise GateError("Task137 Reference action evidence is incomplete")
            if (action_files["action.returncode.txt"].read_text().strip() != "0"
                    or action_files["action.sha256.txt"].read_text().strip() != config["reference"]["sha256"]
                    or action_files["action.mode.txt"].read_text().strip() != config["reference"]["mode_octal"]):
                raise GateError("Task137 Reference action status, SHA or mode mismatch")
            validation["action"] = {"returncode": 0, "reference_sha256": config["reference"]["sha256"],
                                     "mode_octal": config["reference"]["mode_octal"],
                                     "stdout_sha256": sha256_file(action_files["action.stdout.txt"]),
                                     "stderr_sha256": sha256_file(action_files["action.stderr.txt"])}
        adapter = _validate_adapter(
            config, phase, evidence, logs, config_sha,
            snapshot.get("task_path_state"),
            Path(context["verifier_source_path"]))
        if (adapter["status"], adapter["reward"]) != (
                ("VALID_NEGATIVE", "0") if phase == "pristine" else ("VALID_POSITIVE", "1")):
            raise GateError("Task137 Verifier reward is invalid for phase")
        validation["initial_state"] = initial
        validation["verifier"] = adapter
    return validation


def _event_writer(path: Path, *, create: bool = True,
                  state: dict[str, str] | None = None):
    if create:
        write_exclusive(path, b"")
    elif not path.is_file():
        raise GateError("Task137 event journal was not initialized")
    state = state if state is not None else {"previous": "0" * 64}
    def emit(event: dict[str, Any]) -> None:
        state["previous"] = append_event(path, state["previous"], {"timestamp_utc": utc_now(), **event})
    return emit, state


def _initialize_phase_root(run_root: Path) -> Path:
    runs_root = run_root / "runs"
    try:
        runs_root.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise GateError("Task137 phase run directory already exists; refusing reuse") from exc
    return runs_root


def _execute_pipeline(*, config: dict[str, Any], image: dict[str, Any], paths: dict[str, str],
                      run_root: Path, owner: str, events_path: Path,
                      formal: bool, event_state: dict[str, str] | None = None,
                      create_events: bool = True) -> dict[str, Any]:
    emit_event, event_state = _event_writer(events_path, create=create_events, state=event_state)
    _initialize_phase_root(run_root)
    config_path = Path(paths["runtime"]) / "task_config.json"
    config_sha = sha256_file(config_path)
    docker_root = Path(core.docker_output(["docker", "info", "--format", "{{.DockerRootDir}}"])).resolve()
    current_resources = resource_snapshot()
    if int(current_resources["docker_root_free_bytes"]) <= WARN_DOCKER_FREE:
        raise GateError("Docker root entered the 44-GiB warning band before phase execution")
    def prepare(phase: str) -> dict[str, Any]:
        stage, evidence, logs = _phase_dirs(run_root, phase)
        return {"phase": phase, "stage_dir": str(stage), "evidence_dir": str(evidence),
                "logs_dir": str(logs), "owner": owner,
                "verifier_source_path": str(Path(paths["tests"]) / "test_final_state.py"),
                "event_fields": {"task_id": config["task_id"],
                                 "ordered_index": config["ordered_index"],
                                 "container_owner_label": owner,
                                 "config_sha256": config_sha,
                                 "image_id": image["image_id"]}}
    def execute(phase: str, context: dict[str, Any]) -> dict[str, Any]:
        evidence, logs = Path(context["evidence_dir"]), Path(context["logs_dir"])
        argv, name = _docker_command(config=config, image_id=image["image_id"], paths=paths,
                                     evidence=evidence, logs=logs, phase=phase, owner=owner)
        result = run_owned_container(argv, root=docker_root, phase=phase, name=name,
                                     owner=owner, log_path=logs / "docker.log",
                                     disk_path=logs / "docker-disk.tsv", timeout_seconds=PHASE_TIMEOUT)
        return {"phase": phase, "returncode": result["returncode"],
                "stop_reason": result["stop_reason"], "evidence_dir": str(evidence),
                "logs_dir": str(logs), "container_name": name,
                "docker_result": result}
    def validate(phase: str, result: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
        return _validate_phase(phase, result, context, config, config_sha)
    def persist(phase: str, record: dict[str, Any]) -> None:
        write_json_exclusive(Path(run_root) / "phases" / f"{phase}.host_validation.json", record)
    pipeline = core.orchestrate_four_phases(prepare_phase=prepare, execute_phase=execute,
                                             validate_phase=validate, emit_event=emit_event,
                                             persist_phase_result=persist)
    with events_path.open("rb") as stream:
        event_count = sum(1 for _ in stream)
    return {"pipeline": pipeline, "event_chain_sha256": event_state["previous"],
            "event_count": event_count,
            "docker_root": str(docker_root), "config_sha256": config_sha}


def _make_summary(pipeline: dict[str, Any], metadata: dict[str, Any], *, synthetic: bool,
                  namespace: str = RUN_NAMESPACE) -> dict[str, Any]:
    if pipeline.get("pipeline_status") != "ALL_FOUR_PHASES_VALIDATED":
        raise GateError("Task137 refuses to summarize an incomplete four-phase run")
    phase_results = pipeline.get("phase_results")
    comparisons = pipeline.get("comparison_to_pristine")
    hashes = pipeline.get("snapshot_sha256")
    if (not isinstance(phase_results, dict) or tuple(phase_results) != PHASE_SEQUENCE
            or not isinstance(comparisons, dict)
            or comparisons != {phase: True for phase in PHASE_SEQUENCE[1:]}
            or not isinstance(hashes, dict) or set(hashes) != set(PHASE_SEQUENCE)):
        raise GateError("Task137 pipeline phase order or Reset comparison is invalid")
    for phase, expected in core.PHASE_VALIDATION_STATUS.items():
        if phase_results[phase].get("validation_status") != expected:
            raise GateError(f"Task137 missing accepted phase validation: {phase}")
    event_chain = metadata.get("event_chain_sha256")
    event_count = metadata.get("event_count")
    if (not isinstance(event_chain, str) or not re.fullmatch(r"[0-9a-f]{64}", event_chain)
            or type(event_count) is not int or event_count < 1):
        raise GateError("Task137 summary is not bound to a complete event journal")
    reserved = {"schema", "status", "synthetic_only", "formal_claim_created",
                "run_started_created", "phase_sequence", "phase_results", "reset"}
    if reserved & set(metadata):
        raise GateError("Task137 summary metadata cannot override contract fields")
    summary = {
        "schema": f"{namespace}_SYNTHETIC_SUMMARY_V1" if synthetic else f"{namespace}_PRIMARY_ENV_RESULT_V1",
        "status": f"{namespace}_SYNTHETIC_ENGINEERING_PASS" if synthetic else f"{namespace}_PRIMARY_ENV_QUALIFIED",
        "synthetic_only": synthetic, "formal_claim_created": not synthetic,
        "run_started_created": not synthetic,
        "phase_sequence": list(PHASE_SEQUENCE), "phase_results": phase_results,
        "reset": {"status": "RESET一致", "comparison_to_pristine": comparisons,
                  "snapshot_sha256": hashes, "independent_fresh_instances": 2},
        **metadata,
    }
    _validate_summary(summary, namespace=namespace)
    return summary


def _validate_summary(summary: dict[str, Any], *, namespace: str = RUN_NAMESPACE) -> dict[str, Any]:
    synthetic = summary.get("schema") == f"{namespace}_SYNTHETIC_SUMMARY_V1"
    expected_schema = f"{namespace}_SYNTHETIC_SUMMARY_V1" if synthetic else f"{namespace}_PRIMARY_ENV_RESULT_V1"
    expected_status = f"{namespace}_SYNTHETIC_ENGINEERING_PASS" if synthetic else f"{namespace}_PRIMARY_ENV_QUALIFIED"
    if (summary.get("status") != expected_status
            or summary.get("schema") != expected_schema
            or summary.get("synthetic_only") is not synthetic
            or summary.get("formal_claim_created") is not (not synthetic)
            or summary.get("run_started_created") is not (not synthetic)):
        raise GateError("Task137 summary namespace or Claim state mismatch")
    expected_formal_index = {"TASK141": 133, "TASK142": 136,
                             "TASK148": 138, "TASK149": 139}.get(namespace, 135)
    if not synthetic and (summary.get("task_id") != TASKS[expected_formal_index]
                          or summary.get("ordered_index") != expected_formal_index
                          or summary.get("task_role") != "PRIMARY_CANDIDATE"):
        raise GateError("formal summary is not bound to the frozen PRIMARY task")
    if not synthetic:
        required_hashes = (
            "claim_sha256", "config_sha256", "source_tree_sha256", "verifier_sha256",
            "reference_sha256", "policy_sha256", "preflight_sha256",
            "engineering_e2e_sha256",
        )
        if (not isinstance(summary.get("code_commit"), str)
                or not re.fullmatch(r"[0-9a-f]{40}", summary["code_commit"])
                or not isinstance(summary.get("host_runtime_identity"), dict)
                or not re.fullmatch(r"[0-9a-f]{64}", str(summary["host_runtime_identity"].get("identity_sha256", "")))
                or not isinstance(summary.get("image_id"), str)
                or not summary["image_id"].startswith("sha256:")
                or any(not isinstance(summary.get(key), str)
                       or not re.fullmatch(r"[0-9a-f]{64}", summary[key])
                       for key in required_hashes)):
            raise GateError("Task137 formal summary omits frozen source/runtime/Claim identities")
    if (not isinstance(summary.get("event_chain_sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", summary["event_chain_sha256"])
            or type(summary.get("event_count")) is not int or summary["event_count"] < 1):
        raise GateError("Task137 summary event-journal identity is invalid")
    results, reset = summary.get("phase_results"), summary.get("reset")
    if (not isinstance(results, dict) or tuple(results) != PHASE_SEQUENCE
            or summary.get("phase_sequence") != list(PHASE_SEQUENCE)
            or not isinstance(reset, dict)
            or reset.get("comparison_to_pristine") != {phase: True for phase in PHASE_SEQUENCE[1:]}
            or reset.get("independent_fresh_instances") != 2):
        raise GateError("Task137 summary omits phases or Reset equivalence")
    identity = summary.get("container_identity")
    if namespace in {"TASK148", "TASK149"}:
        zero_caps = {"CapEff": "0x0", "CapPrm": "0x0", "CapInh": "0x0", "CapBnd": "0x0"}
        if (not isinstance(identity, dict) or type(identity.get("uid")) is not int
                or identity["uid"] < 0 or type(identity.get("gid")) is not int
                or identity["gid"] < 0 or identity.get("home") != "/home/user"
                or identity.get("capabilities") != []
                or identity.get("capability_masks") != zero_caps
                or identity.get("privilege_mode") != "container-default-no-capabilities"):
            raise GateError("Task148/149 summary does not bind the image-probed capability-free identity")
    expected_identity = ({
        "uid": 1002, "gid": 1002, "home": "/home/user", "capabilities": [],
        "capability_masks": {"CapEff": "0x0", "CapPrm": "0x0",
                             "CapInh": "0x0", "CapBnd": "0x0"},
        "privilege_mode": "unprivileged-nonroot-no-capabilities",
    } if namespace == "TASK142" else (
        identity if namespace in {"TASK148", "TASK149"} else {
        "uid": 0, "gid": 0, "home": "/home/user", "capabilities": ["DAC_OVERRIDE"],
        "capability_masks": {"CapEff": "0x2", "CapPrm": "0x2",
                             "CapInh": "0x0", "CapBnd": "0x2"},
        "privilege_mode": "container-root-single-capability",
        }))
    if not isinstance(identity, dict) or identity != expected_identity:
        raise GateError("summary omits its frozen container UID/capability contract")
    for phase in PHASE_SEQUENCE:
        phase_record = results[phase]
        phase_identity = phase_record.get("container_identity")
        snapshot_file_sha = phase_record.get("snapshot_file_sha256")
        snapshot_sha = phase_record.get("normalized_snapshot_sha256")
        container_name = phase_record.get("container_name")
        if (phase_identity != {"uid": identity["uid"], "gid": identity["gid"],
                               "home": identity["home"], "capabilities": identity["capabilities"],
                               "capability_masks": identity["capability_masks"]}
                or phase_record.get("phase") != phase
                or not isinstance(container_name, str) or not container_name
                or not isinstance(snapshot_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", snapshot_sha)
                or not isinstance(snapshot_file_sha, str)
                or not re.fullmatch(r"[0-9a-f]{64}", snapshot_file_sha)):
            raise GateError("Task137 phase snapshot does not match the frozen container identity")
    container_names = [results[phase]["container_name"] for phase in PHASE_SEQUENCE]
    if len(set(container_names)) != len(PHASE_SEQUENCE):
        raise GateError("Task137 summary reuses a container identity across phases")
    for phase, status in core.PHASE_VALIDATION_STATUS.items():
        if not isinstance(results.get(phase), dict) or results[phase].get("validation_status") != status:
            raise GateError("Task137 summary has a missing or invalid phase status")
    for phase, expected in (("pristine", ("VALID_NEGATIVE", "0")),
                            ("reference", ("VALID_POSITIVE", "1"))):
        verifier = results[phase].get("verifier")
        if not isinstance(verifier, dict) or (verifier.get("status"), verifier.get("reward")) != expected:
            raise GateError("Task137 summary contains an invalid Verifier phase result")
    if any("verifier" in results[phase] for phase in PHASE_SEQUENCE[2:]):
        raise GateError("Task137 Reset stages must not contain Verifier rewards")
    if reset.get("snapshot_sha256") != {
            phase: results[phase].get("normalized_snapshot_sha256") for phase in PHASE_SEQUENCE}:
        raise GateError("Task137 summary snapshot identities disagree")
    return {"status": "PASS", "phase_count": 4, "synthetic_only": synthetic}


def run_synthetic_e2e(preflight_path: Path, commit: str) -> dict[str, Any]:
    preflight = validate_preflight(preflight_path, commit)
    root = preflight_path.parent / "synthetic_four_phase_e2e"
    root.mkdir(mode=0o700)
    config, source_paths = _synthetic_config(root, preflight["config"])
    if RUN_NAMESPACE in {"TASK139", "TASK140", "TASK142"}:
        for case in config["semantic_audit"]["policy"]["verifier_cases"]:
            expectation = case["pristine_expectation"]
            if isinstance(expectation, str):
                case["pristine_expectation"] = {
                    "mode": expectation,
                    "basis": f"{RUN_NAMESPACE} synthetic fixture mirrors Task137 V2 fixed expectation shape",
                }
            elif expectation.get("mode") == "CONDITIONAL_ON_INITIAL_STATE":
                expectation["other_states"] = "INVALID"
        validate_config(config)
    staged = _stage_synthetic(preflight, root, config, source_paths)
    e2e_run_root = root / "run"
    e2e_run_root.mkdir(mode=0o700)
    events_path = root / "events.jsonl"
    owner = f"{RUN_SLUG}-e2e-{uuid.uuid4().hex[:12]}"
    identity = runtime_identity()
    pipeline_result = _execute_pipeline(
        config=config, image=preflight["image"], paths=staged["paths"],
        run_root=e2e_run_root, owner=owner, events_path=events_path,
        formal=False,
    )
    pipeline = pipeline_result["pipeline"]
    event_writer, event_state = _event_writer(
        events_path, create=False,
        state={"previous": pipeline_result["event_chain_sha256"]},
    )
    event_writer({"event": "four_phase_pipeline_complete", "formal_claim_created": False})
    event_chain = _validate_event_chain(events_path)
    summary = _make_summary(pipeline, {
        "task_id": config["task_id"], "ordered_index": 0,
        "code_commit": commit, "host_runtime_identity": identity,
        "container_identity": config["container_identity"],
        "preflight_sha256": sha256_file(preflight_path),
        "image_id": preflight["image"]["image_id"],
        "synthetic_config_sha256": pipeline_result["config_sha256"],
        "event_count": event_chain["event_count"],
        "event_chain_sha256": event_chain["final_event_sha256"],
        "scope": {"formal_claim_created": False, "run_started_created": False,
                  "frozen_task_verifier_executed": False, "frozen_reference_executed": False,
                  "synthetic_pytest_and_reference_executed": True, "gpu": False, "model": False},
    }, synthetic=True)
    summary_path = root / f"{RUN_NAMESPACE}_SYNTHETIC_SUMMARY.json"
    write_json_exclusive(summary_path, summary)
    observed_summary = _read_json(summary_path, "Task137 synthetic summary cannot be read back")
    _validate_summary(observed_summary)
    if observed_summary != summary:
        raise GateError("Task137 synthetic summary changed after serialization")
    result = {
        "schema": f"{RUN_NAMESPACE}_ENGINEERING_E2E_V1",
        "status": f"{RUN_NAMESPACE}_ENGINEERING_E2E_PASS",
        "task_id": preflight["task_id"], "ordered_index": preflight["ordered_index"],
        "code_commit": commit, "preflight_sha256": sha256_file(preflight_path),
        "host_runtime_identity": identity, "formal_config_sha256": preflight["config_sha256"],
        "synthetic_config_sha256": pipeline_result["config_sha256"],
        "image_id": preflight["image"]["image_id"],
        "staged_synthetic_inputs": staged,
        "pipeline_status": pipeline["pipeline_status"],
        "phase_sequence": list(PHASE_SEQUENCE),
        "phase_validation_statuses": {phase: pipeline["phase_results"][phase]["validation_status"]
                                       for phase in PHASE_SEQUENCE},
        "snapshot_sha256": pipeline["snapshot_sha256"],
        "comparison_to_pristine": pipeline["comparison_to_pristine"],
        "event_count": event_chain["event_count"],
        "event_chain_sha256": event_chain["final_event_sha256"],
        "summary_sha256": sha256_file(summary_path),
        "scope": {"formal_claim_created": False, "run_started_created": False,
                  "frozen_task_tests_executed": False, "frozen_reference_executed": False,
                  "synthetic_docker_pytest_and_reference_executed": True,
                  "gpu": False, "model": False, "evaluation": False},
    }
    result_path = root / f"{RUN_NAMESPACE}_ENGINEERING_E2E_RESULT.json"
    write_json_exclusive(result_path, result)
    result["receipt_path"] = str(result_path)
    result["receipt_sha256"] = sha256_file(result_path)
    return result


def validate_e2e(path: Path, preflight: dict[str, Any], preflight_path: Path,
                 commit: str) -> dict[str, Any]:
    result = _read_json(path, "Task137 synthetic Docker E2E receipt is missing or invalid")
    if (result.get("schema") != f"{RUN_NAMESPACE}_ENGINEERING_E2E_V1"
            or result.get("status") != f"{RUN_NAMESPACE}_ENGINEERING_E2E_PASS"
            or result.get("code_commit") != commit
            or result.get("task_id") != preflight["task_id"]
            or result.get("ordered_index") != preflight["ordered_index"]
            or result.get("preflight_sha256") != sha256_file(preflight_path)
            or result.get("host_runtime_identity") != preflight["host_runtime_identity"]
            or result.get("formal_config_sha256") != preflight["config_sha256"]
            or result.get("image_id") != preflight["image"]["image_id"]
            or result.get("pipeline_status") != "ALL_FOUR_PHASES_VALIDATED"
            or result.get("phase_sequence") != list(PHASE_SEQUENCE)
            or result.get("comparison_to_pristine") != {phase: True for phase in PHASE_SEQUENCE[1:]}):
        raise GateError("Task137 synthetic E2E receipt is not bound to the exact preflight")
    if result.get("phase_validation_statuses") != core.PHASE_VALIDATION_STATUS:
        raise GateError("Task137 synthetic E2E phase statuses are incomplete")
    if result.get("scope", {}).get("formal_claim_created") is not False:
        raise GateError("Task137 synthetic E2E could be confused with a formal Claim")
    summary_path = path.parent / f"{RUN_NAMESPACE}_SYNTHETIC_SUMMARY.json"
    summary = _read_json(summary_path, "Task137 synthetic E2E summary is missing")
    _validate_summary(summary)
    if sha256_file(summary_path) != result.get("summary_sha256"):
        raise GateError("Task137 synthetic E2E summary identity changed")
    events = path.parent / "events.jsonl"
    if not events.is_file():
        raise GateError("Task137 synthetic E2E event journal is missing")
    chain = _validate_event_chain(events)
    if (chain["event_count"] != result.get("event_count")
            or chain["final_event_sha256"] != result.get("event_chain_sha256")
            or summary.get("event_count") != chain["event_count"]
            or summary.get("event_chain_sha256") != chain["final_event_sha256"]):
        raise GateError("Task137 synthetic E2E event-chain identity mismatch")
    return result | {"receipt_sha256": sha256_file(path)}


def _validate_event_chain(path: Path) -> dict[str, Any]:
    previous = "0" * 64
    count = 0
    with path.open("r", encoding="utf-8") as stream:
        for line in stream:
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise GateError("Task137 event journal contains invalid JSON") from exc
            digest = record.pop("event_sha256", None)
            if record.get("previous_event_sha256") != previous or digest != canonical_sha256(record):
                raise GateError("Task137 event hash chain is invalid")
            previous = digest
            count += 1
    if count == 0:
        raise GateError("Task137 event journal is empty")
    return {"status": "PASS", "event_count": count, "final_event_sha256": previous}


def validate_task140_historical_replay(path: Path, preflight: dict[str, Any]) -> dict[str, Any]:
    """Bind Task140's launch to the immutable, production-classified Task138 replay."""
    resolved = path.resolve()
    if not resolved.is_relative_to(STATE_ROOT.resolve()) or resolved == STATE_ROOT.resolve():
        raise GateError("Task140 historical replay receipt is outside its independent state root")
    replay = _read_json(path, "Task140 historical replay receipt is missing or invalid")
    evidence = replay.get("evidence_integrity", {})
    hashes = evidence.get("file_sha256", {})
    classifier = replay.get("production_classifier", {})
    initial = replay.get("initial_state", {})
    config = preflight.get("config", {})
    policy_sha = config.get("semantic_audit", {}).get("policy_sha256")
    policy_evidence_sha = config.get("semantic_audit", {}).get("policy_evidence_sha256")
    if (RUN_NAMESPACE != "TASK140"
            or replay.get("schema") != "TASK140_TASK138_READONLY_REPLAY_V1"
            or replay.get("status") != "TASK140_HISTORICAL_PRISTINE_REPLAY_PASS"
            or replay.get("task138_original_status") != "FAILED / ONE_SHOT_CONSUMED"
            or replay.get("task138_modified") is not False
            or replay.get("task138_reward_written") is not False
            or replay.get("task138_summary_present") is not False
            or replay.get("task140_formal_claim_created") is not False
            or replay.get("code_commit") != preflight.get("code_commit")
            or replay.get("runtime_identity_sha256") != preflight.get(
                "host_runtime_identity", {}).get("identity_sha256")
            or evidence.get("status") != "PASS"
            or len(hashes) != 32
            or classifier.get("function") != "task137_contract.classify_result"
            or classifier.get("status") != "VALID_NEGATIVE"
            or classifier.get("reward_interpretation") != "0"
            or classifier.get("case_identity_count") != 5
            or initial.get("status") != "INITIAL_STATE_PASS"
            or initial.get("tests") != 5 or initial.get("passed") != 5
            or hashes.get("preflight/runtime_bundle/TASK137_INDEX135_SEMANTIC_POLICY_V2.json") != policy_sha
            or hashes.get("preflight/runtime_bundle/TASK137_STATIC_COVERAGE_EVIDENCE_V2.json") != policy_evidence_sha):
        raise GateError("Task140 historical replay does not match the sealed Task138/V2 contract")
    # Re-run only the read-only historical evidence verifier before consuming the
    # new claim. This proves that the receipt's detailed classifications and all
    # 32 file identities still match the sealed Task138 bytes, rather than merely
    # trusting a structurally plausible JSON document.
    if str(TASK139_RUNTIME) not in sys.path:
        sys.path.insert(0, str(TASK139_RUNTIME))
    import task139_readonly_replay as task139_replay
    fresh = task139_replay.replay(
        task139_replay.TASK138_ROOT,
        task139_replay.TASK138_PREFLIGHT_ROOT,
    )
    if (hashes != task139_replay.EXPECTED_SHA256
            or evidence != fresh.get("evidence_integrity")
            or classifier != fresh.get("production_classifier")
            or initial != fresh.get("initial_state")
            or replay.get("task138_modified") != fresh.get("task138_modified")
            or replay.get("task138_reward_written") != fresh.get("task138_reward_written")
            or replay.get("task138_summary_present") != fresh.get("task138_summary_present")
            or replay.get("task138_original_status") != fresh.get("task138_original_status")):
        raise GateError("Task140 replay receipt differs from a fresh read-only Task138 evidence replay")
    return {"path": str(path), "sha256": sha256_file(path),
            "status": replay["status"], "task138_status": replay["task138_original_status"],
            "evidence_file_count": len(hashes)}


def run_formal(index: int, commit: str, preflight_path: Path,
               e2e_path: Path, replay_path: Path | None = None) -> dict[str, Any]:
    if RUN_NAMESPACE == "TASK139":
        raise GateError("Task139 engineering scope does not authorize formal qualification")
    preflight = validate_preflight(preflight_path, commit)
    e2e = validate_e2e(e2e_path, preflight, preflight_path, commit)
    historical_replay = None
    if RUN_NAMESPACE == "TASK140":
        if replay_path is None:
            raise GateError("Task140 requires its Task138 historical replay before Claim creation")
        historical_replay = validate_task140_historical_replay(replay_path, preflight)
    elif replay_path is not None:
        raise GateError("historical Task140 replay cannot be attached to another namespace")
    if index != preflight["ordered_index"]:
        raise GateError("Task137 launch index differs from the frozen preflight")
    config = preflight["config"]
    static_gate = verify_task137_static_gate(commit, preflight["host_runtime_identity"])
    resources = resource_snapshot()
    require_task140_docker_headroom(resources, "formal claim creation")
    if resources["docker_root_free_bytes"] <= WARN_DOCKER_FREE:
        raise GateError("Task137 44-GiB resource warning prevents Claim creation")
    state_dir = task_state_dir(index)
    claim_file = claim_path(index)
    run_root = task_run_dir(index)
    if any(os.path.lexists(path) for path in (claim_file, run_root, state_dir)):
        raise GateError("Task137 one-shot formal state path already exists; refusing Claim reuse")
    if core.docker_output(["docker", "ps", "-aq", "--filter", f"label={DOCKER_OWNER_LABEL}"]):
        raise GateError("Task137-owned container exists before Claim creation")
    # Last pre-Claim source, config, runtime and image identity checks.
    source_identity = _task_source_identity(index, config)
    if runtime_identity() != preflight["host_runtime_identity"]:
        raise GateError("Task137 code/dependency SHA changed before Claim")
    image_identity = _verify_preflight_image(config, preflight["build"])
    if image_identity != preflight["image"]:
        raise GateError("Task137 Docker image changed before Claim")
    claim = {
        "schema": f"{RUN_NAMESPACE}_ENV_QUALIFICATION_CLAIM_V1",
        "status": "CONSUMED", "one_shot": True, "retry_allowed": False,
        "created_at_utc": utc_now(), "task_id": config["task_id"],
        "ordered_index": index, "task_role": config["task_role"],
        "code_commit": commit, "host_runtime_identity": preflight["host_runtime_identity"],
        "config_sha256": preflight["config_sha256"],
        "source_tree_sha256": config["source"]["tree_sha256"],
        "verifier_sha256": config["verifier"]["sha256"],
        "reference_sha256": config["reference"]["sha256"],
        "policy_sha256": config["semantic_audit"]["policy_sha256"],
        "image_id": preflight["image"]["image_id"],
        "preflight_sha256": sha256_file(preflight_path),
        "engineering_e2e_sha256": sha256_file(e2e_path),
        **({"task138_historical_replay_sha256": historical_replay["sha256"],
            "task138_historical_replay_path": historical_replay["path"]}
           if historical_replay is not None else {}),
        "preflight_path": str(preflight_path),
        "engineering_e2e_path": str(e2e_path),
        "authorization": f"Task{RUN_NAMESPACE.removeprefix('TASK')} conditional single qualification authorization",
        "gpu": False, "model": False, "evaluation_score": False,
        "claim_path": str(claim_file), "run_root": str(run_root),
        ({"TASK142": "task142_static_gate", "TASK148": "task144_static_gate",
          "TASK149": "task144_static_gate"}.get(RUN_NAMESPACE, "task135_static_gate")): static_gate,
    }
    write_json_exclusive(claim_file, claim)
    claim_sha = sha256_file(claim_file)
    try:
        run_root.mkdir(mode=0o700)
        run_started = {
            "schema": f"{RUN_NAMESPACE}_RUN_STARTED_V1", "status": "RUN_STARTED",
            "timestamp_utc": utc_now(), "task_id": config["task_id"],
            "ordered_index": index, "claim_sha256": claim_sha,
            "code_commit": commit, "config_sha256": preflight["config_sha256"],
            "image_id": preflight["image"]["image_id"],
            "claim_consumed": True, "retry_allowed": False,
        }
        write_json_exclusive(run_root / "RUN_STARTED.json", run_started)
        events_path = run_root / "events.jsonl"
        emit, state = _event_writer(events_path)
        emit({"event": "claim_consumed", "task_id": config["task_id"],
              "ordered_index": index, "claim_sha256": claim_sha})
        emit({"event": "run_started", "run_started_sha256": sha256_file(run_root / "RUN_STARTED.json")})
        result = _execute_pipeline(
            config=config, image=preflight["image"], paths=preflight["staged_inputs"]["paths"],
            run_root=run_root, owner=f"{RUN_SLUG}-index{index}-{uuid.uuid4().hex[:12]}",
            events_path=events_path, formal=True, event_state=state, create_events=False,
        )
        pipeline = result["pipeline"]
        emit({"event": "four_phase_pipeline_complete", "formal_claim_created": True})
        chain = _validate_event_chain(events_path)
        summary = _make_summary(pipeline, {
            "task_id": config["task_id"], "ordered_index": index,
            "task_role": config["task_role"], "code_commit": commit,
            "container_identity": config["container_identity"],
            "claim_sha256": claim_sha, "config_sha256": preflight["config_sha256"],
            "source_tree_sha256": config["source"]["tree_sha256"],
            "verifier_sha256": config["verifier"]["sha256"],
            "reference_sha256": config["reference"]["sha256"],
            "policy_sha256": config["semantic_audit"]["policy_sha256"],
            "image_id": preflight["image"]["image_id"],
            "preflight_sha256": sha256_file(preflight_path),
            "engineering_e2e_sha256": sha256_file(e2e_path),
            "source_identity": source_identity,
            "scope": {"model": False, "gpu": False, "model_evaluation": False},
            "event_count": chain["event_count"],
            "event_chain_sha256": chain["final_event_sha256"],
            "host_runtime_identity": preflight["host_runtime_identity"],
            **({"task138_historical_replay": historical_replay}
               if historical_replay is not None else {}),
        }, synthetic=False)
        summary_path = run_root / f"{RUN_NAMESPACE}_FINAL_SUMMARY.json"
        expected_summary_sha = sha256_bytes(canonical_bytes(summary) + b"\n")
        result_record = {
            "schema": f"{RUN_NAMESPACE}_TASK_QUALIFICATION_RESULT_V1",
            "status": f"{RUN_NAMESPACE}_PRIMARY_ENV_QUALIFIED",
            "task_id": config["task_id"], "ordered_index": index,
            "task_role": config["task_role"], "claim_status": "CONSUMED_AND_CLOSED",
            "claim_sha256": claim_sha, "run_started_sha256": sha256_file(run_root / "RUN_STARTED.json"),
            "summary_sha256": expected_summary_sha, "event_chain": chain,
            "summary_readback_required": True,
            "reset_comparisons": summary["reset"]["comparison_to_pristine"],
            "source_tree_sha256": config["source"]["tree_sha256"],
            "image_id": preflight["image"]["image_id"], "code_commit": commit,
            **({"task138_historical_replay_sha256": historical_replay["sha256"]}
               if historical_replay is not None else {}),
        }
        write_json_exclusive(summary_path, summary)
        readback = _read_json(summary_path, "Task final summary failed readback")
        _validate_summary(readback, namespace=RUN_NAMESPACE)
        if readback != summary or sha256_file(summary_path) != expected_summary_sha:
            raise GateError("final summary readback differs from the validated object")
        result_path = state_dir / f"{RUN_NAMESPACE}_PRIMARY_{index}_RESULT.json"
        write_json_exclusive(result_path, result_record)
        close_record = {
            "schema": f"{RUN_NAMESPACE}_CLAIM_TERMINAL_RECEIPT_V1", "status": "CLOSED_QUALIFIED",
            "claim_sha256": claim_sha, "summary_sha256": expected_summary_sha,
            "result_sha256": sha256_file(result_path), "event_chain": chain,
            "closed_at_utc": utc_now(), "retry_allowed": False,
            "summary_readback_required": True,
        }
        terminal_name = {
            "TASK138": "TASK138_FINAL_CLAIM.json",
            "TASK140": "TASK140_FINAL_CLAIM.json",
            "TASK141": "TASK141_FINAL_CLAIM.json",
            "TASK142": "TASK142_FINAL_CLAIM.json",
            "TASK148": "TASK148_FINAL_CLAIM.json",
            "TASK149": "TASK149_FINAL_CLAIM.json",
        }.get(RUN_NAMESPACE, "TASK137_CLAIM_TERMINAL.json")
        write_json_exclusive(state_dir / terminal_name, close_record)
        return result_record | {"summary_path": str(summary_path), "result_path": str(result_path)}
    except BaseException as exc:
        failure = {
            "schema": f"{RUN_NAMESPACE}_FAILURE_V1", "status": "FAILED / ONE_SHOT_CONSUMED",
            "task_id": config["task_id"], "ordered_index": index,
            "claim_sha256": claim_sha, "failed_at_utc": utc_now(),
            "failure_type": type(exc).__name__,
            "failure_message_sha256": sha256_bytes(str(exc).encode("utf-8")),
            "run_started_present": (run_root / "RUN_STARTED.json").is_file(),
            "last_event_sha256": (state["previous"] if "state" in locals() else None),
            "retry_allowed": False,
        }
        failure_path = state_dir / f"{RUN_NAMESPACE}_FAILURE.json"
        if not failure_path.exists():
            write_json_exclusive(failure_path, failure)
        if RUN_NAMESPACE in {"TASK138", "TASK140", "TASK141", "TASK142", "TASK148", "TASK149"}:
            final_claim_name = {
                "TASK138": "TASK138_FINAL_CLAIM.json",
                "TASK140": "TASK140_FINAL_CLAIM.json",
                "TASK141": "TASK141_FINAL_CLAIM.json",
                "TASK142": "TASK142_FINAL_CLAIM.json",
                "TASK148": "TASK148_FINAL_CLAIM.json",
                "TASK149": "TASK149_FINAL_CLAIM.json",
            }[RUN_NAMESPACE]
            final_claim_path = state_dir / final_claim_name
            if not final_claim_path.exists():
                write_json_exclusive(final_claim_path, {
                    "schema": f"{RUN_NAMESPACE}_CLAIM_TERMINAL_RECEIPT_V1",
                    "status": "FAILED / ONE_SHOT_CONSUMED",
                    "claim_sha256": claim_sha, "failure_sha256": sha256_file(failure_path),
                    "closed_at_utc": utc_now(), "retry_allowed": False,
                })
        raise



def _fixed_server_regressions(attempt_root: Path) -> dict[str, Any]:
    if sys.version.split()[0] != "3.12.14":
        raise GateError("fixed-server regressions must run under Python 3.12.14")
    suites = ([REPO_ROOT / f"handoff/task{number}/tests" for number in range(126, 137)]
              + [REPO_ROOT / "handoff/task137/tests"]
              + ([REPO_ROOT / "handoff/task138/tests"]
                 if RUN_NAMESPACE in {"TASK138", "TASK139", "TASK140", "TASK142"} else [])
              + ([REPO_ROOT / "handoff/task139/tests"]
                 if RUN_NAMESPACE in {"TASK139", "TASK140", "TASK142"} else [])
              + ([REPO_ROOT / "handoff/task140/tests"] if RUN_NAMESPACE in {"TASK140", "TASK141", "TASK142"} else [])
              + ([REPO_ROOT / "handoff/task141/tests"] if RUN_NAMESPACE in {"TASK141", "TASK142"} else [])
              + ([REPO_ROOT / "handoff/task142/tests"] if RUN_NAMESPACE == "TASK142" else []))
    if RUN_NAMESPACE in {"TASK148", "TASK149"}:
        suites = ([REPO_ROOT / f"handoff/task{number}/tests" for number in range(126, 138)]
                  + [REPO_ROOT / f"handoff/task{number}/tests" for number in
                     (138, 139, 140, 141, 142, 144, 145, 146, 147, 148)])
    log_path = attempt_root / "fixed-server-regressions.log"
    env = core.minimal_env()
    env["PYTHONPATH"] = os.pathsep.join(str(path) for path in FIXED_REGRESSION_RUNTIME_PATHS)
    returncodes = []
    with log_path.open("xb") as log:
        for suite in suites:
            if not suite.is_dir():
                raise GateError("a required Task126-137 regression suite is missing")
            result = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", str(suite),
                 "-p", "test*.py", "-v"], cwd=REPO_ROOT,
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                timeout=1200, check=False, env=env,
            )
            returncodes.append(result.returncode)
            log.flush(); os.fsync(log.fileno())
            if result.returncode:
                break
    if len(returncodes) != len(suites) or any(returncodes):
        raise GateError("Task137 fixed-server CPU regression failed; see private server log")
    return {"status": "PASS", "python": sys.version.split()[0],
            "suite_count": len(suites), "returncodes": returncodes,
            "suite_paths": [path.relative_to(REPO_ROOT).as_posix() for path in suites],
            "log_sha256": sha256_file(log_path)}


def _task_source_identity(index: int, config: dict[str, Any]) -> dict[str, Any]:
    current, files, total = tree_digest(Path(config["source"]["root"]))
    if current != config["source"]["tree_sha256"] or files != config["source"]["files"]:
        raise GateError("Task137 frozen source tree/files changed after static audit")
    task122 = _manifest_entry(TASK122_MANIFEST, index, config["task_id"], kind="task122")
    if RUN_NAMESPACE in {"TASK141", "TASK142", "TASK148", "TASK149"}:
        expected_index = {"TASK141": 133, "TASK142": 136,
                          "TASK148": 138, "TASK149": 139}[RUN_NAMESPACE]
        if (task122["environment_source"]["source_tree_sha256_expected"] != current
                or task122.get("prior_preassigned_role") != "PRIMARY"):
            raise GateError(f"{RUN_NAMESPACE} source identity differs from the frozen Task122 PRIMARY record")
        if index != expected_index:
            raise GateError(f"{RUN_NAMESPACE} source identity is bound to the wrong frozen index")
        return {"status": "PASS", "tree_sha256": current, "file_count": len(files),
                "total_bytes": total, "source_files_sha256": files,
                "task122_manifest_sha256": sha256_file(TASK122_MANIFEST),
                "task123_candidate_entry": "NOT_USED_TASK122_AND_TASK144_ONLY"}
    task123 = _manifest_entry(TASK123_MANIFEST, index, config["task_id"], kind="task123")
    if (task122["environment_source"]["source_tree_sha256_expected"] != current
            or task123["source_tree_sha256_expected"] != current
            or task123["source_tree_sha256_recomputed"] != current):
        raise GateError("Task137 current source identity differs from Task122/123 manifests")
    return {"status": "PASS", "tree_sha256": current, "file_count": len(files),
            "total_bytes": total, "source_files_sha256": files,
            "task122_manifest_sha256": sha256_file(TASK122_MANIFEST),
            "task123_manifest_sha256": sha256_file(TASK123_MANIFEST)}


def run_preflight(index: int, commit: str) -> dict[str, Any]:
    core.verify_git_identity(REPO_ROOT, commit)
    expected_index = {"TASK141": 133, "TASK142": 136,
                      "TASK148": 138, "TASK149": 139}.get(RUN_NAMESPACE, 135)
    if index != expected_index or index not in TASKS:
        raise GateError(f"{RUN_NAMESPACE} only accepts its frozen index{expected_index} candidate")
    if any(os.path.lexists(path) for path in
           (claim_path(index), task_run_dir(index), task_state_dir(index))):
        raise GateError("Task137 formal Claim or run root already exists; refusing reuse")
    config, manifests = make_config(index)
    source_identity = _task_source_identity(index, config)
    resources = resource_snapshot(before_build=(RUN_NAMESPACE not in {"TASK139", "TASK140"}))
    require_task140_docker_headroom(resources, "preflight probes")
    identity = runtime_identity()
    static_gate = verify_task137_static_gate(commit, identity)
    attempt = attempt_id(commit)
    attempt_root = STATE_ROOT / "preflight" / f"index{index}" / attempt
    attempt_root.mkdir(mode=0o700, parents=True)
    regressions = _fixed_server_regressions(attempt_root)
    if RUN_NAMESPACE in {"TASK139", "TASK140"}:
        build = reuse_task138_image(config)
    else:
        build = build_image(config, attempt_root, commit)
    image, image_identity_probe = verify_preflight_image_identity(
        config, build, attempt_root, resources)
    staged = stage_inputs(config, attempt_root)
    config_sha = sha256_file(Path(staged["paths"]["config"]))
    if config_sha != config_file_sha256(config):
        raise GateError("staged Task137 config does not match the canonical config identity")
    provisional = {
        "schema": "TASK137_PREFLIGHT_V1", "status": "TASK137_PREFLIGHT_IN_PROGRESS",
        "created_at_utc": utc_now(), "attempt_id": attempt,
        "task_id": config["task_id"], "ordered_index": index, "code_commit": commit,
        "config": config, "config_sha256": config_sha,
        "source_identity": source_identity, "manifest_identities": {
            "task122_sha256": sha256_file(TASK122_MANIFEST),
            "task123_sha256": (None if RUN_NAMESPACE in {"TASK141", "TASK142", "TASK148", "TASK149"}
                               else sha256_file(TASK123_MANIFEST)),
            "policy_sha256": config["semantic_audit"]["policy_sha256"],
        },
        "static_semantic_gate": static_gate, "fixed_server_regressions": regressions,
        "resources": resources, "build": build, "image": image,
        "image_default_identity_probe": image_identity_probe,
        "staged_inputs": staged, "host_runtime_identity": identity,
        "formal_paths": {"claim_absent": True, "run_root_absent": True},
        "scope": {"claim_created": False, "run_started_created": False,
                  "frozen_verifier_executed": False, "frozen_reference_executed": False,
                  "model": False, "gpu": False},
        "research_boundary": config["research_boundary"],
    }
    intended_receipt = attempt_root / f"{RUN_NAMESPACE}_PREFLIGHT.json"
    provisional["receipt_path"] = str(intended_receipt)
    probe = run_assembly_probe(provisional, commit)
    provisional["docker_assembly_probe"] = probe
    source_probes = {
        phase: run_production_source_probe(provisional, commit, phase)
        for phase in ("pristine", "reference")
    }
    provisional["production_source_probes"] = source_probes
    provisional["schema"] = f"{RUN_NAMESPACE}_PREFLIGHT_V1"
    provisional["status"] = f"{RUN_NAMESPACE}_PREFLIGHT_PASS"
    write_json_exclusive(intended_receipt, provisional)
    provisional["receipt_sha256"] = sha256_file(intended_receipt)
    provisional["receipt_path"] = str(intended_receipt)
    return provisional


def validate_preflight(path: Path, commit: str, *, allow_consumed: bool = False) -> dict[str, Any]:
    record = _read_json(path, "Task137 preflight receipt is missing or invalid")
    if (record.get("schema") != f"{RUN_NAMESPACE}_PREFLIGHT_V1"
            or record.get("status") != f"{RUN_NAMESPACE}_PREFLIGHT_PASS"
            or record.get("code_commit") != commit):
        raise GateError("Task137 preflight identity/status mismatch")
    core.verify_git_identity(REPO_ROOT, commit)
    index = record.get("ordered_index")
    config, _ = make_config(index)
    if RUN_NAMESPACE in {"TASK148", "TASK149"}:
        identity_probe = record.get("image_default_identity_probe")
        recorded_identity = record.get("config", {}).get("container_identity")
        if (not isinstance(identity_probe, dict) or identity_probe.get("status") != "PASS"
                or identity_probe.get("container_removed") is not True
                or not isinstance(recorded_identity, dict)
                or (identity_probe.get("uid"), identity_probe.get("gid"), identity_probe.get("home"))
                != (recorded_identity.get("uid"), recorded_identity.get("gid"), recorded_identity.get("home"))
                or identity_probe.get("capability_masks") != recorded_identity.get("capability_masks")
                or identity_probe.get("capabilities") != recorded_identity.get("capabilities")):
            raise GateError("Task148/149 image identity probe is absent or inconsistent")
        config["container_identity"] = recorded_identity
        task148_policy.validate_runtime_config(config)
    if config != record.get("config"):
        raise GateError("Task137 frozen task contract changed since preflight")
    if config_file_sha256(config) != record.get("config_sha256"):
        raise GateError("Task137 config SHA256 mismatch")
    source = _task_source_identity(index, config)
    if source != record.get("source_identity"):
        raise GateError("Task137 frozen source identity changed since preflight")
    if runtime_identity() != record.get("host_runtime_identity"):
        raise GateError("Task137 runtime/dependency SHA changed since preflight")
    staged = record["staged_inputs"]
    paths = staged["paths"]
    if (not runtime_bundle_matches(Path(paths["runtime"]), staged["runtime_files_sha256"],
                                   staged["runtime_manifest_sha256"])
            or file_manifest(Path(paths["tests"])) != staged["test_files_sha256"]
            or file_manifest(Path(paths["reference"])) != staged["reference_files_sha256"]
            or sha256_file(Path(paths["config"])) != record["config_sha256"]):
        raise GateError("Task137 staged runtime/test/reference/config input changed")
    manifest = {}
    for line in (Path(paths["runtime"]) / "TASK137_RUNTIME_SHA256SUMS.txt").read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ", 1); manifest[name] = digest
    if manifest != staged["runtime_files_sha256"]:
        raise GateError("Task137 staged runtime manifest mismatch")
    if source_tree_identity(Path(paths["pytest_compat"])) != staged["pytest_compat_bundle"]["tree_sha256"]:
        raise GateError("Task137 pytest compatibility overlay changed")
    if source_tree_identity(Path(paths["pytest_deps"])) != staged["pytest_dependency_bundle"]["tree_sha256"]:
        raise GateError("Task137 pytest dependency bundle changed")
    image = _verify_preflight_image(config, record["build"])
    if image != record.get("image"):
        raise GateError("Task137 Docker image identity changed since preflight")
    probe = record.get("docker_assembly_probe", {})
    if probe.get("status") != "PASS" or probe.get("code_commit") != commit or probe.get("container_removed") is not True:
        raise GateError("Task137 real Docker assembly probe receipt is invalid")
    source_probes = record.get("production_source_probes")
    if not isinstance(source_probes, dict) or set(source_probes) != {"pristine", "reference"}:
        raise GateError("Task137 production source-check probe receipts are incomplete")
    for phase, should_mount_reference in (("pristine", False), ("reference", True)):
        source_probe = source_probes[phase]
        inner = source_probe.get("probe_receipt", {})
        mount = inner.get("mount_contract", {})
        source = inner.get("source_contract", {})
        if (source_probe.get("status") != "PASS" or source_probe.get("phase") != phase
                or source_probe.get("code_commit") != commit
                or source_probe.get("container_removed") is not True
                or source_probe.get("mount_args_include_reference") is not should_mount_reference
                or inner.get("status") != "PASS" or inner.get("pytest_executed") is not False
                or inner.get("reference_executed") is not False
                or mount.get("reference_mounted") is not should_mount_reference
                or mount.get("reference_script_read") is not should_mount_reference
                or mount.get("mount_read_only") != (True if should_mount_reference else None)
                or source.get("status") != "PASS"
                or source.get("reference_source_read") is not should_mount_reference):
            raise GateError(f"Task137 production {phase} source probe receipt is invalid")
    if allow_consumed:
        claim = _read_json(claim_path(index), "Task137 consumed Claim is missing")
        if (not task_run_dir(index).is_dir()
                or claim.get("preflight_sha256") != sha256_file(path)
                or claim.get("code_commit") != commit):
            raise GateError("Task137 consumed run does not match this preflight")
    elif any(os.path.lexists(item) for item in (claim_path(index), task_run_dir(index), task_state_dir(index))):
        raise GateError("Task137 formal path appeared after preflight")
    expected_index = {"TASK141": 133, "TASK142": 136,
                      "TASK148": 138, "TASK149": 139}.get(RUN_NAMESPACE, 135)
    if index != expected_index:
        raise GateError(f"{RUN_NAMESPACE} preflight is not bound to index{expected_index}")
    verify_task137_static_gate(commit, record["host_runtime_identity"])
    return record


def _preflight_coverage_status(config: dict[str, Any], namespace: str) -> str:
    if namespace in {"TASK148", "TASK149"}:
        status = config.get("semantic_audit", {}).get("coverage_status")
        if status != "STATIC_SEMANTICS_QUALIFIED":
            raise GateError("Task144 static semantic status is not qualified")
        return status
    audit = config["semantic_audit"]["audit"]
    if namespace == "TASK141":
        status = audit.get("coverage_status")
        if status != "STATIC_COVERAGE_COMPLETE":
            raise GateError("Task141 source-derived coverage is not complete")
        return status
    if namespace == "TASK142":
        status = audit.get("coverage_status")
        if status != "STATIC_COVERAGE_COMPLETE":
            raise GateError("Task142 source-derived coverage is not complete")
        return status
    reconciliation = audit["coverage_reconciliation"]
    return reconciliation["effective_status"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{RUN_NAMESPACE} Terminal environment qualification")
    subparsers = parser.add_subparsers(dest="command", required=True)

    preflight_parser = subparsers.add_parser("preflight")
    preflight_parser.add_argument("--index", type=int, choices=sorted(TASKS), required=True)
    preflight_parser.add_argument("--commit", required=True)

    e2e_parser = subparsers.add_parser("e2e")
    e2e_parser.add_argument("--preflight", type=Path, required=True)
    e2e_parser.add_argument("--commit", required=True)

    launch_parser = subparsers.add_parser("launch")
    launch_parser.add_argument("--index", type=int, choices=sorted(TASKS), required=True)
    launch_parser.add_argument("--preflight", type=Path, required=True)
    launch_parser.add_argument("--e2e", type=Path, required=True)
    launch_parser.add_argument("--commit", required=True)
    if RUN_NAMESPACE == "TASK140":
        launch_parser.add_argument("--replay", type=Path, required=True)
        replay_parser = subparsers.add_parser("replay")
        replay_parser.add_argument("--output", type=Path, required=True)
        replay_parser.add_argument("--commit", required=True)

    args = parser.parse_args(argv)
    try:
        if RUN_NAMESPACE == "TASK139" and args.command == "launch":
            raise GateError("Task139 engineering scope disables formal qualification launch")
        if args.command == "replay":
            from task140_readonly_replay import main as replay_main
            return replay_main(["--output", str(args.output), "--commit", args.commit])
        if args.command == "preflight":
            result = run_preflight(args.index, args.commit)
            output = {
                "status": result["status"], "task_id": result["task_id"],
                "ordered_index": result["ordered_index"], "code_commit": result["code_commit"],
                "receipt_path": result["receipt_path"],
                "config_sha256": result["config_sha256"],
                "image_id": result["image"]["image_id"],
                "static_semantic_coverage": _preflight_coverage_status(
                    result["config"], RUN_NAMESPACE),
                "raw_static_semantic_coverage": result["config"]["semantic_audit"].get(
                    "audit", {}).get("coverage_status",
                    result["config"]["semantic_audit"].get("coverage_status")),
                "fixed_server_regressions": result["fixed_server_regressions"]["status"],
                "docker_assembly_probe": result["docker_assembly_probe"]["status"],
                "formal_claim_created": False,
            }
        elif args.command == "e2e":
            result = run_synthetic_e2e(args.preflight, args.commit)
            output = {key: result[key] for key in (
                "status", "task_id", "ordered_index", "code_commit", "receipt_path",
                "receipt_sha256", "preflight_sha256", "formal_config_sha256", "image_id",
                "pipeline_status", "phase_sequence", "event_count", "event_chain_sha256",
            )}
        else:
            result = run_formal(args.index, args.commit, args.preflight, args.e2e,
                                getattr(args, "replay", None))
            output = result
        print(json.dumps(output, ensure_ascii=False, sort_keys=True))
        return 0
    except BaseException as exc:
        index = getattr(args, "index", None)
        claimed = bool(index in TASKS and claim_path(index).is_file())
        status = "FAILED / ONE_SHOT_CONSUMED" if claimed else "PRECLAIM_BLOCKED"
        print(json.dumps({"status": status, "error_type": type(exc).__name__,
                          "reason": str(exc), "claim_exists": claimed},
                         ensure_ascii=False, sort_keys=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
