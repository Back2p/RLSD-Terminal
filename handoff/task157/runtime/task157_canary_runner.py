#!/usr/bin/env python3
"""Task157 no-consumption readiness checks for a future CPU Docker Canary.

This entry point intentionally implements preclaim checks only. It has no
container-start, RUN_STARTED, Claim, or marker-writing path. A later, separately
authorized executor must consume the frozen identities and authorization.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, Mapping

REPO_ROOT = Path(__file__).resolve().parents[3]
for _path in (REPO_ROOT, REPO_ROOT / "src"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from handoff.task150.runtime.task150_producer_capture import (
    Task150CaptureError,
    Task150ProducerCapture,
)
from handoff.task152.runtime.task152_docker_adapter import (
    FROZEN_TEST_SHA256,
    FROZEN_TREE_SHA256,
    FROZEN_VERIFIER_SHA256,
    IMAGE_ID,
    TASK_ID,
    Task152DockerError,
    sha256_file,
    source_tree_sha256,
)
from handoff.task152.runtime.task152_reward_bridge import (
    RewardBridgeError,
    validate_reward_projection,
)
from handoff.task153.runtime import task153_canary_runner as shared_runner
from handoff.task153.runtime.task153_execution_receipt import canonical_bytes
from handoff.task155.runtime import task155_canary_runner as task155_runtime
from handoff.task157.runtime.task157_docker_adapter import (
    TASK157_FIXED_ACTION,
    Task157DockerAdapter,
)
from handoff.task157.runtime.task157_execution_contract import (
    ORDERED_INDEX,
    RUN_ID,
    Task157ContractError,
    authorization_bytes,
    assert_execution_identity_binding,
    canonical_bytes as task157_canonical_bytes,
    seal_task157_receipt,
    sha256_bytes as task157_sha256_bytes,
    validate_task157_receipt,
)


TASK157_PARENT = Path("/mnt/data/ywj/task157_cpu_canary_20261023")
TASK157_RUN_ROOT = TASK157_PARENT / "canary-001"
TASK157_MARKER = TASK157_PARENT / "TASK157_CPU_CANARY_CONSUMED.json"
TASK157_RUN_STARTED = "RUN_STARTED.json"
TASK_SOURCE = Path(
    "/mnt/data/ywj/formal_v22_endless_scale_v22/source_batch_01/task_000000_f592bd63"
)
DEPENDENCIES = Path(
    "/mnt/data/ywj/task132_f592bd63_20261022/preflight/attempt_03/pytest_deps"
)
EXPECTED_DEPS_SHA256 = "ffd37b63d7c5c12d84082d86a057eaab027046606ac688215870129c7e428443"
WARN_DOCKER_FREE_BYTES = 44 * 1024**3
MIN_DOCKER_FREE_BYTES = 40 * 1024**3


class Task157PreclaimError(RuntimeError):
    """Raised when a no-consumption readiness condition is not satisfied."""


class _NoRequestInferenceClient:
    def __init__(self) -> None:
        self.requests = 0

    async def generate(self, _engine_input):
        self.requests += 1
        raise AssertionError("preclaim initialization must not issue inference")


def _capture_identity() -> dict[str, Any]:
    environment_manifest = {
        "schema": "TASK157_ENGINEERING_DOCKER_ENV_V1",
        "image_id": IMAGE_ID,
        "task_source_tree_sha256": FROZEN_TREE_SHA256,
    }
    return {
        "run_id": RUN_ID,
        "condition": "M0",
        "model_tree_sha256": hashlib.sha256(b"TASK157_SYNTHETIC_NO_MODEL_LOADED").hexdigest(),
        "task_id": TASK_ID,
        "source_tree_sha256": FROZEN_TREE_SHA256,
        "seed": 0,
        "slot": 0,
        "environment_image_id": IMAGE_ID,
        "environment_manifest_sha256": hashlib.sha256(canonical_bytes(environment_manifest)).hexdigest(),
        "protocol_sha256": hashlib.sha256(b"TASK157_ENGINEERING_CANARY_NOT_A_TASK151_SLOT").hexdigest(),
        "environment_registry_sha256": hashlib.sha256(
            b"TASK157_LOCAL_ENGINEERING_ENV_REGISTRY_NOT_PRODUCTION"
        ).hexdigest(),
    }


def _build_stage0a_extras(*, execution_commit: str, task_source: Path,
                          runtime_root: Path) -> dict[str, Any]:
    return {"extra_info": {
        "task_id": TASK_ID,
        "task_instruction": "Task157 CPU engineering Canary. Use the fixed harmless action, then finish.",
        "sif_path": "/not-used/task157-no-sif.sif",
        "tests_path": str(Path(task_source) / "tests"),
        "runtime_root": str(runtime_root),
        "apptainer_path": "/not-used/task157-no-apptainer",
        "source_commit": execution_commit,
        "task150_capture_identity": _capture_identity(),
    }}


def _build_docker_config(*, run_root: Path, task_source: Path,
                         dependencies: Path, docker_cli: str) -> dict[str, Any]:
    return {
        "task_id": TASK_ID,
        "image_id": IMAGE_ID,
        "task_source": str(task_source),
        "tests_path": str(Path(task_source) / "tests"),
        "runtime_path": str(Path(run_root) / "task132_runtime_minimal"),
        "dependencies_path": str(dependencies),
        "evidence_path": str(Path(run_root) / "docker_evidence"),
        "logs_path": str(Path(run_root) / "docker_logs"),
        "run_id": RUN_ID,
        "owner_namespace": "task157",
        "require_pytest_environment": True,
        "fixed_action": TASK157_FIXED_ACTION,
        "docker_cli": docker_cli,
        "agent_timeout_s": 30.0,
        "verifier_timeout_s": 180.0,
    }


def _build_task157_receipt_payload(*, execution_commit: str, checkout_sha: str,
                                   stage0a_extras: Mapping[str, Any],
                                   authorization_record_value: Mapping[str, Any],
                                   capture_check: Mapping[str, Any],
                                   capture_manifest: Mapping[str, Any],
                                   capture_event_log_raw: bytes,
                                   reward_bridge: Mapping[str, Any],
                                   reward_bridge_raw: bytes,
                                   verifier_evidence: Mapping[str, bytes]) -> tuple[dict[str, Any], bytes]:
    """Build the one production receipt shape from checked Capture/Verifier bytes."""
    auth_raw = authorization_bytes(
        authorization_record_value, expected_execution_commit=execution_commit,
    )
    shell = {"run_id": RUN_ID, "execution_commit": execution_commit}
    binding = assert_execution_identity_binding(
        stage0a_extras=stage0a_extras, checkout_sha=checkout_sha,
        authorization_record_value=authorization_record_value, receipt=shell,
    )
    identity = stage0a_extras["extra_info"]["task150_capture_identity"]
    verifier_keys = {
        "adapter_result_raw", "reward_file_raw", "junit_raw", "stdout_raw", "stderr_raw",
        "pytest_returncode_raw",
    }
    if set(verifier_evidence) != verifier_keys:
        raise Task157PreclaimError("Verifier evidence byte inventory is incomplete")
    bridge_sha = task157_sha256_bytes(reward_bridge_raw)
    verifier = {
        "status": reward_bridge.get("status"),
        "phase": reward_bridge.get("phase"),
        "reward": reward_bridge.get("normalized_reward"),
        "raw_reward": reward_bridge.get("raw_reward"),
        "pytest_returncode": reward_bridge.get("pytest_returncode"),
        "test_count": reward_bridge.get("test_count"),
        "passed": reward_bridge.get("passed"),
        "failed": reward_bridge.get("failed"),
        "errors": reward_bridge.get("errors"),
        "skipped": reward_bridge.get("skipped"),
        "junit_sha256": task157_sha256_bytes(verifier_evidence["junit_raw"]),
        "stdout_sha256": task157_sha256_bytes(verifier_evidence["stdout_raw"]),
        "stderr_sha256": task157_sha256_bytes(verifier_evidence["stderr_raw"]),
        "pytest_returncode_sha256": task157_sha256_bytes(verifier_evidence["pytest_returncode_raw"]),
        "adapter_result_sha256": task157_sha256_bytes(verifier_evidence["adapter_result_raw"]),
        "reward_file_sha256": task157_sha256_bytes(verifier_evidence["reward_file_raw"]),
        "reward_bridge_sha256": bridge_sha,
    }
    capture = {
        "status": capture_check.get("status"),
        "signing_status": capture_check.get("signing_status"),
        "signatures_present": False,
        "observed_receipt_issued": False,
        "identity_sha256": task157_sha256_bytes(task157_canonical_bytes(dict(identity))),
        "manifest_sha256": capture_check.get("manifest_sha256"),
        "event_log_sha256": task157_sha256_bytes(capture_event_log_raw),
        "event_chain_tip_sha256": capture_manifest.get("event_chain_tip_sha256"),
        "request_count": capture_manifest.get("request_count"),
        "tool_action_count": capture_manifest.get("tool_action_count"),
        "observation_count": capture_manifest.get("observation_count"),
        "event_count": capture_manifest.get("event_count"),
    }
    artifacts = {
        "capture_manifest_sha256": capture["manifest_sha256"],
        "capture_event_log_sha256": capture["event_log_sha256"],
        "verifier_bridge_sha256": bridge_sha,
        "adapter_result_sha256": verifier["adapter_result_sha256"],
        "reward_file_sha256": verifier["reward_file_sha256"],
        "junit_sha256": verifier["junit_sha256"],
        "stdout_sha256": verifier["stdout_sha256"],
        "stderr_sha256": verifier["stderr_sha256"],
        "pytest_returncode_sha256": verifier["pytest_returncode_sha256"],
    }
    payload = {
        "status": "COMPLETE",
        "evidence_class": "SYNTHETIC_FIXTURE",
        "run_id": RUN_ID,
        "execution_commit": execution_commit,
        "authorization": {
            "source": authorization_record_value["source"],
            "authorization_record_sha256": task157_sha256_bytes(auth_raw),
            "claim_created": False,
            "claim_id": None,
            "approved_by": authorization_record_value["approved_by"],
            "scope": authorization_record_value["scope"],
        },
        "execution_binding": binding,
        "task": {
            "task_id": TASK_ID,
            "ordered_index": ORDERED_INDEX,
            "source_tree_sha256": FROZEN_TREE_SHA256,
            "image_id": IMAGE_ID,
        },
        "model": {
            "condition": "M0", "model_loaded": False,
            "gpu_used": False, "gpu_uuids": [],
        },
        "verifier": verifier,
        "capture": capture,
        "artifacts": artifacts,
    }
    return payload, auth_raw


def _write_receipt_exclusive(path: Path, value: Mapping[str, Any]) -> bytes:
    raw = json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False).encode("utf-8") + b"\n"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    return raw


def _seal_and_readback_task157_receipt(*, receipt_path: Path,
                                       payload: Mapping[str, Any],
                                       authorization_record_raw: bytes,
                                       stage0a_extras: Mapping[str, Any],
                                       checkout_sha: str) -> dict[str, Any]:
    """Use the production Task157 seal/validator and verify persisted readback."""
    receipt = seal_task157_receipt(
        payload, authorization_record_raw=authorization_record_raw,
    )
    assert_execution_identity_binding(
        stage0a_extras=stage0a_extras, checkout_sha=checkout_sha,
        authorization_record_value=json.loads(authorization_record_raw.decode("utf-8")),
        receipt=receipt,
    )
    _write_receipt_exclusive(receipt_path, receipt)
    saved = json.loads(receipt_path.read_text(encoding="utf-8"))
    checked = validate_task157_receipt(
        saved, authorization_record_raw=authorization_record_raw,
    )
    assert_execution_identity_binding(
        stage0a_extras=stage0a_extras, checkout_sha=checkout_sha,
        authorization_record_value=json.loads(authorization_record_raw.decode("utf-8")),
        receipt=checked,
    )
    if saved != checked:
        raise Task157PreclaimError("Task157 receipt readback differs from validated receipt")
    return checked


def _validate_initialization(*, stage0a_extras: Mapping[str, Any],
                             adapter_config: Mapping[str, Any],
                             expected_execution_commit: str) -> dict[str, Any]:
    info = stage0a_extras.get("extra_info") if isinstance(stage0a_extras, Mapping) else None
    required = {
        "task_id", "task_instruction", "sif_path", "tests_path", "runtime_root",
        "apptainer_path", "source_commit", "task150_capture_identity",
    }
    if not isinstance(info, Mapping) or set(info) != required:
        raise Task157PreclaimError("Stage0A extras do not match the frozen production interface")
    if (info.get("task_id") != TASK_ID or info.get("source_commit") != expected_execution_commit
            or not isinstance(expected_execution_commit, str)
            or len(expected_execution_commit) != 40
            or any(ch not in "0123456789abcdef" for ch in expected_execution_commit)):
        raise Task157PreclaimError("Stage0A source_commit differs from the frozen execution SHA")
    identity = info.get("task150_capture_identity")
    if not isinstance(identity, Mapping):
        raise Task157PreclaimError("Task150 Capture identity is absent")
    expected_identity_fields = {
        "run_id", "condition", "model_tree_sha256", "task_id", "source_tree_sha256",
        "seed", "slot", "environment_image_id", "environment_manifest_sha256",
        "protocol_sha256", "environment_registry_sha256",
    }
    if set(identity) != expected_identity_fields or "execution_commit" in identity:
        raise Task157PreclaimError("Task150 identity differs from its exact eleven-field contract")
    if (identity.get("run_id") != RUN_ID or identity.get("task_id") != TASK_ID
            or identity.get("source_tree_sha256") != FROZEN_TREE_SHA256
            or identity.get("environment_image_id") != IMAGE_ID
            or type(identity.get("seed")) is not int or type(identity.get("slot")) is not int):
        raise Task157PreclaimError("Task150 identity facts differ from Task157 frozen inputs")

    with tempfile.TemporaryDirectory(prefix="task157-capture-preclaim-") as temporary:
        capture_root = Path(temporary) / "capture"
        try:
            Task150ProducerCapture.create(capture_root, identity)
            opened = Task150ProducerCapture.open(capture_root, identity)
        except Task150CaptureError as exc:
            raise Task157PreclaimError("Task150 production create/open check failed") from exc
        if opened.identity != dict(identity):
            raise Task157PreclaimError("Task150 identity readback changed")
        temporary_file_count = sum(path.is_file() for path in capture_root.rglob("*"))
        if temporary_file_count != 2:
            raise Task157PreclaimError("Task150 preclaim probe produced an unexpected file set")
    if capture_root.exists():
        raise Task157PreclaimError("temporary Task150 preclaim capture was not removed")

    try:
        stage0a, generator = task155_runtime._stage0a_generator(_NoRequestInferenceClient())
    except Exception as exc:
        raise Task157PreclaimError("Stage0A production initialization failed") from exc
    if (not callable(getattr(generator.inference_engine_client, "generate", None))
            or not callable(getattr(stage0a, "parser_class", None))):
        raise Task157PreclaimError("Stage0A generation/parser interface is incomplete")
    try:
        adapter = Task157DockerAdapter(config=adapter_config)
    except (Task152DockerError, KeyError, TypeError, ValueError) as exc:
        raise Task157PreclaimError("Task157 production adapter config is invalid") from exc
    if (adapter.owner_namespace != "task157" or adapter.run_id != RUN_ID
            or adapter.fixed_action != TASK157_FIXED_ACTION
            or adapter.require_pytest_environment is not True):
        raise Task157PreclaimError("Task157 adapter identity differs from the isolated namespace")
    try:
        validate_reward_projection(
            status="VALID_NEGATIVE", raw_reward="0", reward=0, reward_written=True,
        )
        validate_reward_projection(
            status="VALID_POSITIVE", raw_reward="1", reward=1, reward_written=True,
        )
    except RewardBridgeError as exc:
        raise Task157PreclaimError("Task154 Reward Bridge contract unavailable") from exc
    return {
        "status": "PRECLAIM_INIT_PASS",
        "execution_commit": expected_execution_commit,
        "capture_identity_sha256": hashlib.sha256(canonical_bytes(dict(identity))).hexdigest(),
        "capture_identity_fields": sorted(identity),
        "task150_create_open_readback": True,
        "temporary_capture_file_count": temporary_file_count,
        "temporary_capture_removed": True,
        "stage0a_generator_initialized_without_request": True,
        "task154_reward_bridge_contract_checked": True,
        "adapter_config_validated_without_docker": True,
    }


def _git_identity(expected_commit: str) -> dict[str, str]:
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=False,
        capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL,
    )
    status = subprocess.run(
        ["git", "status", "--porcelain"], cwd=REPO_ROOT, check=False,
        capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL,
    )
    if head.returncode or status.returncode or head.stdout.strip() != expected_commit or status.stdout:
        raise Task157PreclaimError("Task157 checkout is not the exact clean frozen execution commit")
    return {"actual_checkout_sha": head.stdout.strip(), "working_tree": "CLEAN"}


def _run_readonly(argv: list[str], *, timeout: float = 20.0) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(argv, check=False, capture_output=True, text=True,
                              timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Task157PreclaimError(f"read-only preflight command unavailable: {Path(argv[0]).name}") from exc


def _require_ok(argv: list[str], *, timeout: float = 20.0) -> subprocess.CompletedProcess[str]:
    result = _run_readonly(argv, timeout=timeout)
    if result.returncode != 0:
        raise Task157PreclaimError(f"read-only preflight command failed: {Path(argv[0]).name}")
    return result


def _path_is_absent(path: Path) -> bool:
    cursor = Path(path)
    if cursor.exists() or cursor.is_symlink():
        return False
    while cursor != cursor.parent:
        if cursor.is_symlink():
            raise Task157PreclaimError("Task157 target path traverses a symlink")
        cursor = cursor.parent
    return True


def validate_preconsume_identity_gate(*, stage0a_extras: Mapping[str, Any],
                                      checkout_sha: str,
                                      authorization_record_value: Mapping[str, Any],
                                      planned_receipt: Mapping[str, Any],
                                      run_root: Path, marker_path: Path) -> dict[str, Any]:
    """Check all cross-component commit identities before any consumption write.

    The future executor must call this with the exact Stage0A object and
    authorization bytes it will use, before creating RUN_STARTED or the
    one-shot marker. This function is intentionally read-only.
    """
    if not _path_is_absent(Path(run_root)) or not _path_is_absent(Path(marker_path)):
        raise Task157PreclaimError("Task157 run root or consumption marker already exists")
    try:
        binding = assert_execution_identity_binding(
            stage0a_extras=stage0a_extras,
            checkout_sha=checkout_sha,
            authorization_record_value=authorization_record_value,
            receipt=planned_receipt,
        )
    except Task157ContractError as exc:
        raise Task157PreclaimError("Task157 four-way execution identity binding failed") from exc
    if Path(run_root).exists() or Path(marker_path).exists():
        raise Task157PreclaimError("identity precheck unexpectedly created a formal run artifact")
    return {"status": "PRECLAIM_IDENTITY_PASS", "execution_binding": binding,
            "run_root_absent": True, "consumed_marker_absent": True}


def _docker_preflight(docker_cli: str) -> dict[str, Any]:
    info = _require_ok([docker_cli, "info", "--format", "{{json .}}"])
    try:
        daemon = json.loads(info.stdout)
    except json.JSONDecodeError as exc:
        raise Task157PreclaimError("Docker info JSON is malformed") from exc
    root = Path(str(daemon.get("DockerRootDir", "")))
    try:
        root = root.resolve(strict=True)
        stat = os.statvfs(root)
    except OSError as exc:
        raise Task157PreclaimError("Docker root is not readable for a space check") from exc
    free_bytes = int(stat.f_bavail * stat.f_frsize)
    if free_bytes <= WARN_DOCKER_FREE_BYTES:
        raise Task157PreclaimError("Docker root is at/below the 44 GiB warning threshold")
    image_raw = _require_ok([
        docker_cli, "image", "inspect", IMAGE_ID, "--format", "{{json .}}",
    ]).stdout
    try:
        image = json.loads(image_raw)
    except json.JSONDecodeError as exc:
        raise Task157PreclaimError("Docker image identity response is malformed") from exc
    if (image.get("Id") != IMAGE_ID or image.get("Os") != "linux"
            or image.get("Architecture") != "amd64"):
        raise Task157PreclaimError("frozen Task132 image ID or platform mismatch")
    residual_counts: dict[str, int] = {}
    for namespace in ("task153", "task155", "task157"):
        rows = _require_ok([
            docker_cli, "container", "ls", "--all", "--no-trunc",
            "--filter", f"label=org.rlsd.{namespace}=engineering-canary",
            "--format", "{{json .}}",
        ]).stdout.splitlines()
        residual_counts[namespace] = sum(bool(row.strip()) for row in rows)
    if any(residual_counts.values()):
        raise Task157PreclaimError("Task153/155/157-owned container residue exists; no cleanup attempted")
    return {
        "context": _require_ok([docker_cli, "context", "show"]).stdout.strip(),
        "server_version": daemon.get("ServerVersion"),
        "docker_root": str(root),
        "docker_root_free_bytes": free_bytes,
        "warning_threshold_bytes": WARN_DOCKER_FREE_BYTES,
        "hard_minimum_bytes": MIN_DOCKER_FREE_BYTES,
        "image_id": image["Id"],
        "image_os": image["Os"],
        "image_architecture": image["Architecture"],
        "image_size_bytes": image.get("Size"),
        "owned_residual_container_counts": residual_counts,
    }


def preflight(*, expected_commit: str, run_root: Path = TASK157_RUN_ROOT,
              task_source: Path = TASK_SOURCE, task132_runtime: Path | None = None,
              dependencies: Path = DEPENDENCIES, docker_cli: str = "docker") -> dict[str, Any]:
    """Read-only preclaim readiness; never creates a run root or consumes a marker."""
    runtime = task132_runtime or (REPO_ROOT / "handoff/task132/runtime")
    expected_paths = {
        "run_root": (Path(run_root), TASK157_RUN_ROOT),
        "task_source": (Path(task_source), TASK_SOURCE),
        "task132_runtime": (Path(runtime), REPO_ROOT / "handoff/task132/runtime"),
        "dependencies": (Path(dependencies), DEPENDENCIES),
    }
    for label, (observed, expected) in expected_paths.items():
        if observed != expected:
            raise Task157PreclaimError(f"Task157 {label} path differs from the frozen contract")
    if sys.version_info[:3] != (3, 12, 14):
        raise Task157PreclaimError("authorized server Python must be exactly 3.12.14")
    if (TASK157_PARENT.parent != Path("/mnt/data/ywj")
            or not TASK157_PARENT.parent.is_dir()
            or TASK157_PARENT.parent.is_symlink()
            or not os.access(TASK157_PARENT.parent, os.W_OK | os.X_OK)):
        raise Task157PreclaimError("approved Task157 data root is absent, symlinked, or inaccessible")
    git = _git_identity(expected_commit)
    if not _path_is_absent(TASK157_PARENT) or not _path_is_absent(TASK157_RUN_ROOT) \
            or not _path_is_absent(TASK157_MARKER):
        raise Task157PreclaimError("Task157 run root or one-shot marker already exists")
    if (source_tree_sha256(TASK_SOURCE) != FROZEN_TREE_SHA256
            or sha256_file(TASK_SOURCE / "tests/test_final_state.py") != FROZEN_TEST_SHA256
            or sha256_file(TASK_SOURCE / "tests/test.sh") != FROZEN_VERIFIER_SHA256):
        raise Task157PreclaimError("frozen Task132 task/Verifier identity mismatch")
    dependencies_sha = source_tree_sha256(DEPENDENCIES)
    if dependencies_sha != EXPECTED_DEPS_SHA256:
        raise Task157PreclaimError("frozen Task132 pytest dependency tree mismatch")
    try:
        shared_preflight = shared_runner.preflight(
            task_source=TASK_SOURCE, task132_runtime=runtime,
            dependencies=DEPENDENCIES, docker_cli=docker_cli,
        )
    except Exception as exc:
        raise Task157PreclaimError("shared frozen Task132/Task151 production preflight failed") from exc
    if (shared_preflight.get("status") != "PRECLAIM_PASS"
            or shared_preflight.get("source_tree_sha256") != FROZEN_TREE_SHA256
            or shared_preflight.get("dependency_tree_sha256") != dependencies_sha):
        raise Task157PreclaimError("shared production preflight identities do not reconcile")
    shared_docker = shared_preflight.get("docker")
    if not isinstance(shared_docker, Mapping) or shared_docker.get("task152_labelled_residual_count") != 0:
        raise Task157PreclaimError("shared Task152-owned container inventory is not clear")
    history_auditor = __import__(
        "handoff.task156.runtime.task156_history_invariance", fromlist=["snapshot"]
    )
    historical_before = history_auditor.snapshot()
    if historical_before.get("status") != "READ_ONLY_AUDIT_PASS":
        raise Task157PreclaimError("Task153/155 sealed history identity check failed")

    stage0a_extras = _build_stage0a_extras(
        execution_commit=expected_commit, task_source=TASK_SOURCE,
        runtime_root=TASK157_RUN_ROOT / "stage0a_runtime",
    )
    adapter_config = _build_docker_config(
        run_root=TASK157_RUN_ROOT, task_source=TASK_SOURCE,
        dependencies=DEPENDENCIES, docker_cli=docker_cli,
    )
    initialization = _validate_initialization(
        stage0a_extras=stage0a_extras, adapter_config=adapter_config,
        expected_execution_commit=expected_commit,
    )
    if stage0a_extras["extra_info"]["source_commit"] != git["actual_checkout_sha"]:
        raise Task157PreclaimError("Stage0A source_commit differs from actual checkout SHA")
    docker = _docker_preflight(docker_cli)
    docker["task152_labelled_residual_count"] = shared_docker["task152_labelled_residual_count"]
    docker["shared_docker_system_df_sha256"] = shared_docker.get("docker_system_df_sha256")
    historical_after = history_auditor.snapshot()
    if historical_after != historical_before:
        raise Task157PreclaimError("Task153/155 historical evidence changed during read-only preflight")
    if TASK157_PARENT.exists() or TASK157_RUN_ROOT.exists() or TASK157_MARKER.exists():
        raise Task157PreclaimError("preclaim path unexpectedly appeared; refusing to continue")
    return {
        "schema": "TASK157_PRECLAIM_READINESS_V1",
        "status": "PRECLAIM_PASS",
        "execution_commit": expected_commit,
        "git": git,
        "run_id": RUN_ID,
        "run_root_absent": True,
        "consumed_marker_absent": True,
        "authorization_record_created": False,
        "formal_claim_created": False,
        "task_id": TASK_ID,
        "ordered_index": ORDERED_INDEX,
        "source_tree_sha256": FROZEN_TREE_SHA256,
        "verifier_test_sha256": FROZEN_TEST_SHA256,
        "verifier_wrapper_sha256": FROZEN_VERIFIER_SHA256,
        "dependency_tree_sha256": dependencies_sha,
        "shared_runtime_source_sha256": shared_preflight["runtime_source_sha256"],
        "task151_protocol_sha256": shared_preflight["task151_protocol_sha256"],
        "task151_slots_executed": 0,
        "docker": docker,
        "task150_preclaim": initialization,
        "historical_task153_task155_snapshot_sha256": hashlib.sha256(
            canonical_bytes(historical_after)
        ).hexdigest(),
        "execution_not_started": True,
        "model_loaded": False,
        "gpu_used": False,
        "claim_created": False,
        "note": "Readiness only; a separate Supervisor authorization is required before any run.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Task157 no-consumption preclaim readiness")
    parser.add_argument("--execution-commit", required=True)
    parser.add_argument("--run-root", type=Path, default=TASK157_RUN_ROOT)
    parser.add_argument("--task-source", type=Path, default=TASK_SOURCE)
    parser.add_argument("--task132-runtime", type=Path)
    parser.add_argument("--dependencies", type=Path, default=DEPENDENCIES)
    parser.add_argument("--docker-cli", default="docker")
    parser.add_argument("--preflight-only", action="store_true", required=True)
    args = parser.parse_args()
    try:
        result = preflight(
            expected_commit=args.execution_commit, run_root=args.run_root,
            task_source=args.task_source, task132_runtime=args.task132_runtime,
            dependencies=args.dependencies, docker_cli=args.docker_cli,
        )
    except Exception as exc:
        print(json.dumps({
            "schema": "TASK157_PRECLAIM_READINESS_V1",
            "status": "PRECLAIM_BLOCKED",
            "error_type": type(exc).__name__,
            "reason": str(exc),
            "run_started_created": False,
            "consumed_marker_created": False,
            "docker_container_started": False,
        }, sort_keys=True, indent=2))
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
