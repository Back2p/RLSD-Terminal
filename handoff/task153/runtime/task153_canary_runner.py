#!/usr/bin/env python3
"""One independent Task153 CPU Docker engineering canary.

No Claim, model, GPU, Reference, or Task151 slot is created here. The run root
is single-use. This is a new namespace and does not call or alter Task152's
run-001..run-003 runner guard.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback
import types
from typing import Any, Mapping, Sequence
from uuid import uuid4

REPO_ROOT = Path(__file__).resolve().parents[3]
for _path in (REPO_ROOT, REPO_ROOT / "src"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from handoff.task150.runtime.task150_producer_capture import validate_capture
from handoff.task151.runtime.task151_preliminary_eval import load_frozen_protocol
from handoff.task132.runtime.task132_verifier_contract import FROZEN_CASE_ID_SHA256
from handoff.task152.runtime.task152_docker_adapter import (
    FROZEN_ADAPTER_SHA256,
    FROZEN_CONTRACT_SHA256,
    FROZEN_SNAPSHOT_SHA256,
    FROZEN_TEST_SHA256,
    FROZEN_TREE_SHA256,
    FROZEN_VERIFIER_SHA256,
    IMAGE_ID,
    TASK153_FIXED_ACTION,
    TASK_ID,
    Task152DockerError,
    sha256_file,
    source_tree_sha256,
)
from handoff.task152.runtime.task152_reward_bridge import (
    reconcile_reward_bridge_files,
    receipt_verifier_fields,
)
from handoff.task153.runtime.task153_docker_adapter import Task153DockerAdapter
from handoff.task153.runtime.task153_execution_receipt import (
    SCHEMA,
    canonical_bytes,
    seal_receipt,
    sha256_bytes,
    validate_receipt,
)


EXPECTED_DEPS_SHA256 = "ffd37b63d7c5c12d84082d86a057eaab027046606ac688215870129c7e428443"
TASK151_PROTOCOL_SHA256 = "d3d6f088dc527d15b3adf8186622205c13bb3d1753a469cb4cbcb473f8ca0611"
TASK153_RUN_ID = "task153-canary-001"
TASK153_PARENT_NAME = "task153_real_docker_verifier_20261023"
MIN_DOCKER_FREE_BYTES = 40 * 1024**3
WARN_DOCKER_FREE_BYTES = 44 * 1024**3
MAX_DOCKER_GROWTH_BYTES = int(2.25 * 1024**3)


class Task153CanaryError(RuntimeError):
    pass


def _write_exclusive(path: Path, raw: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def _write_json_exclusive(path: Path, value: Mapping[str, Any]) -> None:
    _write_exclusive(
        path,
        json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False).encode("utf-8") + b"\n",
    )


def _run_readonly(argv: list[str], *, timeout: float = 15.0) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            argv, check=False, capture_output=True, text=True, timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Task153CanaryError(f"read-only preflight command unavailable: {Path(argv[0]).name}") from exc


def _require_ok(argv: list[str], *, timeout: float = 15.0) -> subprocess.CompletedProcess[str]:
    result = _run_readonly(argv, timeout=timeout)
    if result.returncode != 0:
        # Do not copy daemon diagnostics into a public result; the private run
        # log may retain them on the server.
        raise Task153CanaryError(f"preflight command failed: {Path(argv[0]).name} {argv[1]}")
    return result


def _tree_digest(root: Path) -> tuple[str, int, int]:
    if root.is_symlink() or not root.is_dir():
        raise Task153CanaryError("frozen source/dependency directory missing or symlinked")
    paths: list[Path] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise Task153CanaryError("frozen source/dependency tree contains a symlink")
        if path.is_file():
            paths.append(path)
    return source_tree_sha256(root), len(paths), sum(item.stat().st_size for item in paths)


def _assert_clean_commit(expected_commit: str) -> None:
    try:
        head_result = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=False,
            capture_output=True, text=True, timeout=10.0, stdin=subprocess.DEVNULL,
        )
        status_result = subprocess.run(
            ["git", "status", "--porcelain"], cwd=REPO_ROOT, check=False,
            capture_output=True, text=True, timeout=10.0, stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Task153CanaryError("could not read the Task153 Git identity") from exc
    if head_result.returncode or status_result.returncode:
        raise Task153CanaryError("could not read the Task153 Git identity")
    head, dirty = head_result.stdout.strip(), status_result.stdout
    if head != expected_commit or dirty:
        raise Task153CanaryError("Task153 checkout is not the exact clean execution commit")


def _docker_preflight(docker_cli: str) -> dict[str, Any]:
    context = _require_ok([docker_cli, "context", "show"]).stdout.strip()
    info = _require_ok([
        docker_cli, "info", "--format", "{{json .}}",
    ], timeout=20.0)
    try:
        daemon = json.loads(info.stdout)
    except json.JSONDecodeError as exc:
        raise Task153CanaryError("Docker info did not return JSON") from exc
    root = Path(str(daemon.get("DockerRootDir", "")))
    try:
        root = root.resolve(strict=True)
        stat = os.statvfs(root)
    except OSError as exc:
        raise Task153CanaryError("Docker root is not stat-able on the execution host") from exc
    free_bytes = int(stat.f_bavail * stat.f_frsize)
    if free_bytes <= WARN_DOCKER_FREE_BYTES:
        raise Task153CanaryError("Docker root is at/below the 44 GiB warning threshold")

    # This exact label filter is read-only. Any residual is reported and left
    # untouched; the preflight never removes or stops a Task152 container.
    listing = _require_ok([
        docker_cli, "container", "ls", "--all", "--no-trunc",
        "--filter", "label=org.rlsd.task152=engineering-canary",
        "--format", "{{json .}}",
    ], timeout=20.0)
    residuals = []
    for line in listing.stdout.splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise Task153CanaryError("Task152 residual-container listing is malformed") from exc
        residuals.append({
            "id_sha256": sha256_bytes(str(row.get("ID", "")).encode("utf-8")),
            "name_sha256": sha256_bytes(str(row.get("Names", "")).encode("utf-8")),
        })
    if residuals:
        raise Task153CanaryError("Task152-labelled container(s) remain; no cleanup or Task153 launch")

    image_raw = _require_ok([
        docker_cli, "image", "inspect", IMAGE_ID, "--format", "{{json .}}",
    ], timeout=20.0).stdout
    try:
        image = json.loads(image_raw)
    except json.JSONDecodeError as exc:
        raise Task153CanaryError("frozen image inspect response is malformed") from exc
    if (image.get("Id") != IMAGE_ID or image.get("Os") != "linux"
            or image.get("Architecture") != "amd64"):
        raise Task153CanaryError("frozen Task132 image identity/platform mismatch")

    # Keep the potentially shared-daemon inventory private; report only its
    # digest and byte count in the public evidence.
    usage = _require_ok([docker_cli, "system", "df"], timeout=20.0).stdout
    return {
        "context": context,
        "server_version": daemon.get("ServerVersion"),
        "docker_root_free_bytes": free_bytes,
        "docker_root_warning_threshold_bytes": WARN_DOCKER_FREE_BYTES,
        "docker_root_hard_threshold_bytes": MIN_DOCKER_FREE_BYTES,
        "task152_labelled_residual_count": 0,
        "image_id": image.get("Id"),
        "image_os": image.get("Os"),
        "image_architecture": image.get("Architecture"),
        "image_size_bytes": image.get("Size"),
        "docker_system_df_sha256": sha256_bytes(usage.encode("utf-8")),
    }


def _source_runtime_identity(repo_root: Path, task132_runtime: Path) -> dict[str, str]:
    paths = {
        "task153_runner": repo_root / "handoff/task153/runtime/task153_canary_runner.py",
        "task153_adapter": repo_root / "handoff/task153/runtime/task153_docker_adapter.py",
        "task153_receipt": repo_root / "handoff/task153/runtime/task153_execution_receipt.py",
        "task152_docker_adapter": repo_root / "handoff/task152/runtime/task152_docker_adapter.py",
        "task152_reward_bridge": repo_root / "handoff/task152/runtime/task152_reward_bridge.py",
        "task150_capture": repo_root / "handoff/task150/runtime/task150_producer_capture.py",
        "task151_protocol_validator": repo_root / "handoff/task151/runtime/task151_preliminary_eval.py",
        "stage0a_agent_loop": repo_root / "scripts/formal_v22_stage0a_action_format.py",
        "termigen_skyrl_wrapper": repo_root / "src/terminal_rlsd/termigen_skyrl_env.py",
        "termigen_result_contract": repo_root / "src/terminal_rlsd/termigen_env.py",
        "task132_verifier_adapter": task132_runtime / "task132_verifier_adapter.py",
        "task132_verifier_contract": task132_runtime / "task132_verifier_contract.py",
        "task132_snapshot": task132_runtime / "task132_snapshot_initial_state.py",
    }
    if task132_runtime.is_symlink() or not task132_runtime.is_dir():
        raise Task153CanaryError("Task132 runtime root is absent or symlinked")
    if any(path.is_symlink() or not path.is_file() for path in paths.values()):
        raise Task153CanaryError("required Task153/production runtime source is absent or symlinked")
    observed = {name: sha256_file(path) for name, path in paths.items()}
    expected = {
        "task132_verifier_adapter": FROZEN_ADAPTER_SHA256,
        "task132_verifier_contract": FROZEN_CONTRACT_SHA256,
        "task132_snapshot": FROZEN_SNAPSHOT_SHA256,
    }
    if any(observed[name] != digest for name, digest in expected.items()):
        raise Task153CanaryError("frozen Task132 runtime source identity mismatch")
    return observed


def _artifact_inventory_sha256(root: Path) -> str:
    if root.is_symlink() or not root.is_dir():
        raise Task153CanaryError("capture artifact directory is absent or symlinked")
    rows = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise Task153CanaryError("capture artifact directory contains a symlink")
        if path.is_file():
            rows.append({
                "path": path.relative_to(root).as_posix(),
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            })
    if not rows:
        raise Task153CanaryError("capture artifact directory is empty")
    return sha256_bytes(canonical_bytes(rows))


class _SyntheticTokenizer:
    def apply_chat_template(self, history, **kwargs):
        del kwargs
        return [101, *"\n".join(row["content"] for row in history).encode("utf-8")]


class _SyntheticBaseGenerator:
    def __init__(self) -> None:
        self.tokenizer = _SyntheticTokenizer()
        self.skyrl_gym_cfg: dict[str, Any] = {}
        self.use_conversation_multi_turn = False
        self.custom_chat_template = None
        self.env_executor = None

    def _update_engine_input_chat_history(self, history, chat_end_index, unused,
                                          input_ids, assistant, new_obs):
        del chat_end_index, unused
        updated = list(history)
        updated.append({"role": "assistant", "content": assistant})
        updated.extend(dict(row) for row in new_obs)
        raw = "\n".join(row["content"] for row in new_obs).encode("utf-8")
        return updated, len(updated), None, list(input_ids) + [202] + list(raw)


class _SyntheticInferenceInput(dict):
    __getattr__ = dict.__getitem__


class _SyntheticInferenceClient:
    def __init__(self) -> None:
        self.requests = 0
        self.responses = iter((f"<command>{TASK153_FIXED_ACTION}</command>", "<action>done</action>"))

    async def generate(self, _engine_input):
        self.requests += 1
        return {
            "responses": [next(self.responses)], "stop_reasons": ["stop"],
            "engine_stop_details": [{}], "generated_token_counts": [8],
        }


def _install_runtime_shims(adapter_factory):
    skyrl_gym = types.ModuleType("skyrl_gym")
    skyrl_gym.make = lambda _name, env_config, extras: importlib.import_module(
        "terminal_rlsd.termigen_skyrl_env"
    ).TermiGenSkyRLEnv(env_config=env_config, extras=extras, adapter_factory=adapter_factory)
    skyrl_train = types.ModuleType("skyrl_train")
    skyrl_train.__path__ = []
    engines = types.ModuleType("skyrl_train.inference_engines")
    engines.__path__ = []
    base = types.ModuleType("skyrl_train.inference_engines.base")
    base.InferenceEngineInput = _SyntheticInferenceInput
    return {
        "skyrl_gym": skyrl_gym,
        "skyrl_train": skyrl_train,
        "skyrl_train.inference_engines": engines,
        "skyrl_train.inference_engines.base": base,
    }


def preflight(*, task_source: Path, task132_runtime: Path, dependencies: Path,
              docker_cli: str = "docker") -> dict[str, Any]:
    if sys.version_info[:3] != (3, 12, 14):
        raise Task153CanaryError("Task153 execution host must use frozen Python 3.12.14")
    task_tree_sha, _, _ = _tree_digest(task_source)
    if task_tree_sha != FROZEN_TREE_SHA256:
        raise Task153CanaryError("index134 frozen source tree identity mismatch")
    if (sha256_file(task_source / "tests/test_final_state.py") != FROZEN_TEST_SHA256
            or sha256_file(task_source / "tests/test.sh") != FROZEN_VERIFIER_SHA256):
        raise Task153CanaryError("index134 frozen Verifier identity mismatch")
    runtime_files = _source_runtime_identity(REPO_ROOT, task132_runtime)
    deps_sha, deps_count, deps_bytes = _tree_digest(dependencies)
    if deps_sha != EXPECTED_DEPS_SHA256:
        raise Task153CanaryError("Task132 frozen pytest dependency tree identity mismatch")
    protocol, protocol_sha = load_frozen_protocol(REPO_ROOT)
    if protocol_sha != TASK151_PROTOCOL_SHA256 or protocol.get("execution_schedule") is None:
        raise Task153CanaryError("Task151 V1 protocol identity mismatch")
    docker = _docker_preflight(docker_cli)
    return {
        "status": "PRECLAIM_PASS",
        "host_python": sys.version.split()[0],
        "task_id": TASK_ID,
        "source_tree_sha256": FROZEN_TREE_SHA256,
        "verifier_test_sha256": FROZEN_TEST_SHA256,
        "verifier_wrapper_sha256": FROZEN_VERIFIER_SHA256,
        "runtime_source_sha256": runtime_files,
        "dependency_tree_sha256": deps_sha,
        "dependency_file_count": deps_count,
        "dependency_bytes": deps_bytes,
        "task151_protocol_sha256": protocol_sha,
        "task151_slots_executed": 0,
        "docker": docker,
    }


def _receipt_payload(*, run_id: str, execution_commit: str, source_sha: str,
                     runtime_hashes: Mapping[str, str], adapter: Task153DockerAdapter,
                     capture_check: Mapping[str, Any], capture_manifest: Mapping[str, Any],
                     reward_bridge: Mapping[str, Any], reward_bridge_sha256: str,
                     artifact_hashes: Mapping[str, str],
                     synthetic_adapter: bool = False,
                     environment_source: str = "TERMIGEN_REAL_DOCKER",
                     observation_source: str = "DOCKER_EXECUTION_OUTPUT",
                     verifier_source: str = "TASK132_FROZEN_VERIFIER",
                     expected_test_sha256: str = FROZEN_TEST_SHA256,
                     expected_case_id_sha256: Sequence[str] = tuple(sorted(FROZEN_CASE_ID_SHA256)),
                     expected_test_count: int = 4) -> dict[str, Any]:
    verifier_projection = receipt_verifier_fields(
        reward_bridge, reward_bridge_sha256=reward_bridge_sha256,
        expected_test_sha256=expected_test_sha256,
        expected_case_id_sha256=expected_case_id_sha256,
        expected_count=expected_test_count,
    )
    event_log = adapter.evidence_path.parent / "stage0a_runtime" / "task150_capture" / "events.jsonl"
    if synthetic_adapter:
        docker_facts = {
            "network": "SYNTHETIC_FIXTURE",
            "privileged": False,
            "gpu_device_requests": 0,
            "docker_socket_mount_present": False,
            "reference_mount_present": False,
            "cleanup_status": "SYNTHETIC_ADAPTER_NO_CONTAINER",
            "uid": None,
            "gid": None,
            "cap_eff_hex": "NOT_APPLICABLE",
            "cap_drop": ["NOT_APPLICABLE"],
            "cap_add": [],
            "memory_bytes": 0,
            "pids_limit": 0,
            "root_free_before_bytes": 0,
            "root_free_after_bytes": 0,
            "initial_snapshot_sha256": sha256_bytes(b"TASK156_SYNTHETIC_NO_CONTAINER"),
            "pytest_environment": {"mode": "FROZEN_FIXTURE", "pytest_executed": False},
        }
    else:
        docker_facts = {
            "network": adapter.container_facts["network"],
            "privileged": adapter.container_facts["privileged"],
            "gpu_device_requests": adapter.container_facts["gpu_device_requests"],
            "docker_socket_mount_present": adapter.container_facts["docker_socket_mount_present"],
            "reference_mount_present": adapter.container_facts["reference_mount_present"],
            "cleanup_status": adapter.cleanup_status,
            "uid": adapter.container_facts["process_identity"]["uid"],
            "gid": adapter.container_facts["process_identity"]["gid"],
            "cap_eff_hex": hex(int(adapter.container_facts["process_identity"]["cap_eff"], 16)),
            "cap_drop": adapter.container_facts["cap_drop_normalized"],
            "cap_add": adapter.container_facts["cap_add_normalized"],
            "memory_bytes": adapter.container_facts["memory_bytes"],
            "pids_limit": adapter.container_facts["pids_limit"],
            "root_free_before_bytes": adapter.docker_root_free_before_bytes,
            "root_free_after_bytes": adapter.docker_root_free_after_bytes,
            "initial_snapshot_sha256": adapter.snapshot_sha256,
            "pytest_environment": adapter.container_facts.get("pytest_environment"),
        }
    return {
        "schema": SCHEMA,
        "status": "COMPLETE",
        "run_class": "ENGINEERING_CANARY",
        "evidence_class": "SYNTHETIC_FIXTURE",
        "run_id": run_id,
        "execution_commit": execution_commit,
        "authorization": {
            "source": "SUPERVISOR_TASK153_INSTRUCTION",
            "authorization_record_sha256": sha256_bytes(canonical_bytes({
                "source": "SUPERVISOR_TASK153_INSTRUCTION",
                "scope": "CPU-only one-shot engineering canary; no claim/model/GPU/reference/slots",
            }) + b"\n"),
            "claim_created": False, "claim_id": None,
            "approved_by": "user-provided Supervisor instruction",
            "scope": "CPU-only engineering Canary; no model, GPU, Reference, Claim, or evaluation slots",
        },
        "task": {
            "task_id": TASK_ID, "ordered_index": 134,
            "source_tree_sha256": source_sha, "image_id": IMAGE_ID,
        },
        "runtime": dict(runtime_hashes),
        "model": {
            "condition": "M0", "model_tree_sha256": None,
            "tokenizer_tree_sha256": None, "model_loaded": False,
            "gpu_used": False, "gpu_uuids": [],
        },
        "generation": {
            "source": "SYNTHETIC_FIXTURE",
            "request_count": int(capture_manifest["request_count"]),
            "response_count": len(capture_manifest["generation_requests"]),
        },
        "sources": {
            "generation": "SYNTHETIC_FIXTURE",
            "agent_loop": "STAGE0A_PRODUCTION",
            "action_parser": "STAGE0A_PRODUCTION",
            "environment": environment_source,
            "observation": observation_source,
            "verifier": verifier_source,
            "closeout": "TASK150_UNSIGNED_CAPTURE",
        },
        "execution_facts": {
            "claim_created": False, "model_loaded": False, "gpu_used": False,
            "reference_executed": False, "formal_evaluation_started": False,
            "docker_builds": 0, "docker_pulls": 0,
            "task151_protocol_slots_executed": 0,
        },
        "protocol": {
            "schema": "TASK151_PRELIMINARY_2TASK_PROTOCOL_V1",
            "sha256": TASK151_PROTOCOL_SHA256,
            "status": "FROZEN_NOT_EXECUTED", "planned_slots": 24,
            "executed_slots": 0, "slot": None,
        },
        "docker": docker_facts,
        "verifier": verifier_projection,
        "capture": {
            "status": capture_check["status"],
            "signing_status": capture_check["signing_status"],
            "signatures_present": capture_manifest["signatures"] is not None,
            "observed_receipt_issued": capture_check["observed_receipt_issued"],
            "manifest_sha256": capture_check["manifest_sha256"],
            "event_log_sha256": capture_manifest["event_log_sha256"],
            "event_chain_tip_sha256": capture_manifest["event_chain_tip_sha256"],
            "request_count": capture_manifest["request_count"],
            "tool_action_count": capture_manifest["tool_action_count"],
            "observation_count": capture_manifest["observation_count"],
            "event_count": capture_manifest["event_count"],
        },
        "artifacts": {
            **dict(artifact_hashes),
            "event_log_sha256": sha256_file(event_log),
        },
        "limitations": [
            "Synthetic inference client; no model weights or tokenizer were loaded.",
            "Real Docker action, observation and frozen Verifier evidence are engineering-only, not model scores.",
            "Receipt SHA256 is an integrity digest, not producer authentication.",
            "Task151 preliminary slots, Reference, GPU and model loading were not executed.",
        ],
    }


def run_canary(*, expected_commit: str, run_root: Path, task_source: Path,
               task132_runtime: Path, dependencies: Path, docker_cli: str = "docker") -> dict[str, Any]:
    run_root = Path(run_root)
    parent = run_root.parent
    if (run_root.name != "canary-001" or run_root.parent.name != TASK153_PARENT_NAME
            or run_root.parent.parent != Path("/mnt/data/ywj")
            or "task152_real_agent_canary_20261023" in run_root.parts
            or run_root.exists() or run_root.is_symlink()):
        raise Task153CanaryError("Task153 has one fixed, new canary root; refusing resume or retry")
    if parent.is_symlink():
        raise Task153CanaryError("Task153 parent is symlinked")
    marker = parent / "TASK153_ENGINEERING_CANARY_CONSUMED.json"
    if marker.exists() or marker.is_symlink():
        raise Task153CanaryError("Task153 one-shot marker already exists")

    prepared = preflight(
        task_source=task_source, task132_runtime=task132_runtime,
        dependencies=dependencies, docker_cli=docker_cli,
    )
    _assert_clean_commit(expected_commit)
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if parent.is_symlink() or marker.exists():
        raise Task153CanaryError("Task153 run parent changed during preflight")
    marker_value = {
        "schema": "TASK153_ENGINEERING_CANARY_START_V1",
        "run_id": TASK153_RUN_ID,
        "execution_commit": expected_commit,
        "preflight_status": prepared["status"],
        "task151_slots_executed": 0,
    }
    _write_json_exclusive(marker, marker_value)
    run_root.mkdir(mode=0o700, parents=False, exist_ok=False)
    _write_json_exclusive(run_root / "RUN_STARTED.json", marker_value)
    _write_json_exclusive(run_root / "TASK153_PRIVATE_PREFLIGHT.json", prepared)

    runtime_stage = run_root / "task132_runtime_minimal"
    runtime_stage.mkdir(mode=0o700)
    for name in (
        "task132_verifier_adapter.py",
        "task132_verifier_contract.py",
        "task132_snapshot_initial_state.py",
    ):
        shutil.copyfile(task132_runtime / name, runtime_stage / name)
        (runtime_stage / name).chmod(0o444)
    evidence_path = run_root / "docker_evidence"
    logs_path = run_root / "docker_logs"
    evidence_path.mkdir(mode=0o700)
    logs_path.mkdir(mode=0o700)
    capture_parent = run_root / "stage0a_runtime"
    capture_parent.mkdir(mode=0o700)

    config = {
        "task_id": TASK_ID, "image_id": IMAGE_ID,
        "task_source": str(task_source), "tests_path": str(task_source / "tests"),
        "runtime_path": str(runtime_stage), "dependencies_path": str(dependencies),
        "evidence_path": str(evidence_path), "logs_path": str(logs_path),
        "run_id": TASK153_RUN_ID, "owner_namespace": "task153",
        "require_pytest_environment": True, "fixed_action": TASK153_FIXED_ACTION,
        "docker_cli": docker_cli, "agent_timeout_s": 30.0, "verifier_timeout_s": 180.0,
    }
    adapters: list[Task153DockerAdapter] = []

    def factory(**adapter_kwargs):
        adapter = Task153DockerAdapter(config=config, **adapter_kwargs)
        adapters.append(adapter)
        return adapter

    def sha_text(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    capture_identity = {
        "run_id": TASK153_RUN_ID,
        "condition": "M0",
        "model_tree_sha256": sha_text("TASK153_SYNTHETIC_NO_MODEL_LOADED"),
        "task_id": TASK_ID,
        "source_tree_sha256": FROZEN_TREE_SHA256,
        "seed": 0,
        "slot": 0,
        "environment_image_id": IMAGE_ID,
        "environment_manifest_sha256": sha_text(canonical_bytes({
            "schema": "TASK153_ENGINEERING_DOCKER_ENV_V1",
            "image_id": IMAGE_ID, "task_source_tree_sha256": FROZEN_TREE_SHA256,
        }).decode("utf-8")),
        "protocol_sha256": sha_text("TASK153_ENGINEERING_CANARY_NOT_A_TASK151_SLOT"),
        "environment_registry_sha256": sha_text("TASK153_LOCAL_ENGINEERING_REGISTRY_NOT_PRODUCTION"),
    }

    stage0a = importlib.import_module("scripts.formal_v22_stage0a_action_format")
    inference = _SyntheticInferenceClient()
    generator = stage0a.Stage0AGenerator(
        _SyntheticBaseGenerator(), inference,
        generation_budget=32, max_input_length=4096,
    )
    extras = {"extra_info": {
        "task_id": TASK_ID,
        "task_instruction": "Task153 CPU engineering Canary. Return the supplied fixed harmless action, then finish.",
        "sif_path": "/not-used/task153-no-sif.sif",
        "tests_path": str(task_source / "tests"),
        "runtime_root": str(capture_parent),
        "apptainer_path": "/not-used/task153-no-apptainer",
        "source_commit": expected_commit,
        "task150_capture_identity": capture_identity,
    }}
    prompt = [
        {"role": "system", "content": "Use the required terminal action format."},
        {"role": "user", "content": extras["extra_info"]["task_instruction"]},
    ]

    try:
        from unittest.mock import patch
        with patch.dict(sys.modules, _install_runtime_shims(factory)):
            result = asyncio.run(generator.agent_loop(
                prompt, "termigen_stage0a", extras,
                {"temperature": 0.0, "max_tokens": 32},
            ))
        if len(adapters) != 1:
            raise Task153CanaryError("production Stage0A did not create exactly one Task153 adapter")
        adapter = adapters[0]
        if inference.requests != 2:
            raise Task153CanaryError("synthetic inference request count differs from the fixed two-response script")
        if (result.get("reward") != 0.0 or result.get("command_timeout_seen") is not False
                or result.get("fully_parser_valid") is not True
                or result.get("episode_termination_cause") != "environment_done"
                or len(result.get("turns", [])) != 2):
            raise Task153CanaryError("Stage0A/parser/TermiGen result differs from the canary contract")
        if adapter.cleanup_status != "OWNED_CONTAINER_ABSENT" or adapter.active:
            raise Task153CanaryError("Task153-owned Docker container cleanup was not verified")

        capture_root = capture_parent / "task150_capture"
        capture_check = validate_capture(capture_root, capture_identity)
        manifest_path = capture_root / "capture_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        adapter_result_path = evidence_path / "verifier_adapter_result.json"
        reward_path = logs_path / "verifier" / "reward.txt"
        bridge_path = evidence_path / "verifier_reward_bridge.json"
        pytest_paths = (
            evidence_path / "verifier.junit.xml",
            evidence_path / "verifier.stdout.txt",
            evidence_path / "verifier.stderr.txt",
            evidence_path / "pytest.returncode.txt",
        )
        if any(path.is_symlink() or not path.is_file()
               for path in (adapter_result_path, reward_path, bridge_path, *pytest_paths)):
            raise Task153CanaryError("normalized verifier evidence is absent or symlinked")
        adapter_result_raw = adapter_result_path.read_bytes()
        reward_file_raw = reward_path.read_bytes()
        bridge_raw = bridge_path.read_bytes()
        try:
            bridge_record = json.loads(bridge_raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise Task153CanaryError("normalized verifier reward bridge is malformed") from exc
        try:
            bridge_record = reconcile_reward_bridge_files(
                bridge_record, adapter_result_raw=adapter_result_raw,
                reward_file_raw=reward_file_raw,
                junit_raw=pytest_paths[0].read_bytes(),
                stdout_raw=pytest_paths[1].read_bytes(),
                stderr_raw=pytest_paths[2].read_bytes(),
                pytest_returncode_raw=pytest_paths[3].read_bytes(),
            )
        except ValueError as exc:
            raise Task153CanaryError("Task153 reward bridge failed receipt reconciliation") from exc
        if (bridge_record["status"] != "VALID_NEGATIVE"
                or type(bridge_record["normalized_reward"]) is not int
                or bridge_record["normalized_reward"] != 0
                or bridge_record["raw_reward"] != "0"
                or bridge_record["pytest_returncode"] != 1
                or bridge_record["test_count"] != 4
                or bridge_record["failed"] != 4
                or bridge_record["errors"] != 0
                or bridge_record["skipped"] != 0):
            raise Task153CanaryError("frozen Task132 Verifier did not produce the complete expected negative")
        if (capture_check.get("observed_receipt_issued") is not False
                or manifest.get("signatures") is not None
                or manifest.get("claim_created") is not False
                or manifest.get("model_loaded_by_test") is not False
                or manifest.get("gpu_used") is not False
                or manifest.get("verifier_reward") != bridge_record["normalized_reward"]):
            raise Task153CanaryError("Task150 closeout overstates execution or differs from Verifier")

        runtime_hashes = dict(prepared["runtime_source_sha256"])
        runtime_hashes["task132_runtime_minimal_tree"] = sha256_bytes(canonical_bytes({
            name: sha256_file(runtime_stage / name)
            for name in sorted(path.name for path in runtime_stage.iterdir())
        }))
        runtime_hashes["pytest_dependency_tree"] = prepared["dependency_tree_sha256"]
        runtime_hashes["task_source_tree"] = FROZEN_TREE_SHA256
        runtime_hashes["task_verifier_test"] = FROZEN_TEST_SHA256
        runtime_hashes["task_verifier_wrapper"] = FROZEN_VERIFIER_SHA256
        runtime_hashes["protocol_document"] = prepared["task151_protocol_sha256"]

        event_path = capture_root / "events.jsonl"
        generation_inventory = {
            "requests": _artifact_inventory_sha256(capture_root / "artifacts" / "requests"),
            "responses": _artifact_inventory_sha256(capture_root / "artifacts" / "responses"),
            "raw_stage0a_journal_sha256": sha256_file(capture_parent / "raw_assistant_outputs.jsonl"),
        }
        artifacts = {
            "generation_log_sha256": sha256_bytes(canonical_bytes(generation_inventory)),
            "action_log_sha256": _artifact_inventory_sha256(capture_root / "artifacts" / "actions"),
            "observation_sha256": _artifact_inventory_sha256(capture_root / "artifacts" / "observations"),
            "runtime_manifest_sha256": sha256_bytes(canonical_bytes(runtime_hashes)),
            "event_log_sha256": sha256_file(event_path),
            "verifier_reward_bridge_sha256": sha256_bytes(bridge_raw),
        }
        receipt = seal_receipt(_receipt_payload(
            run_id=TASK153_RUN_ID, execution_commit=expected_commit,
            source_sha=FROZEN_TREE_SHA256, runtime_hashes=runtime_hashes,
            adapter=adapter, capture_check=capture_check, capture_manifest=manifest,
            reward_bridge=bridge_record,
            reward_bridge_sha256=artifacts["verifier_reward_bridge_sha256"],
            artifact_hashes=artifacts,
        ))
        validate_receipt(receipt)
        _write_json_exclusive(run_root / "TASK153_REAL_DOCKER_VERIFIER_RESULT.json", receipt)
        return receipt
    except Exception as exc:
        for adapter in adapters:
            try:
                adapter.close()
            except Exception:
                pass
        raw_traceback = traceback.format_exc().encode("utf-8")
        failure = {
            "schema": "TASK153_ENGINEERING_CANARY_FAILURE_V1",
            "status": "ENGINEERING_CANARY_FAILED",
            "run_id": TASK153_RUN_ID,
            "execution_commit": expected_commit,
            "exception_type": type(exc).__name__,
            "reason": str(exc)[:500],
            "traceback_sha256": sha256_bytes(raw_traceback),
            "pytest_started": (evidence_path / "verifier.stdout.txt").is_file(),
            "owned_container_cleanup": [adapter.cleanup_status for adapter in adapters],
            "reward": None,
            "task151_slots_executed": 0,
        }
        if not (run_root / "TASK153_ENGINEERING_CANARY_FAILURE.json").exists():
            _write_json_exclusive(run_root / "TASK153_ENGINEERING_CANARY_FAILURE.json", failure)
        traceback_path = run_root / "TASK153_PRIVATE_TRACEBACK.json"
        if not traceback_path.exists():
            _write_json_exclusive(traceback_path, {"traceback": raw_traceback.decode("utf-8", errors="replace")})
            traceback_path.chmod(0o600)
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execution-commit", required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--task-source", type=Path, required=True)
    parser.add_argument("--task132-runtime", type=Path, required=True)
    parser.add_argument("--dependencies", type=Path, required=True)
    parser.add_argument("--docker-cli", default="docker")
    parser.add_argument("--preflight-only", action="store_true")
    args = parser.parse_args()
    try:
        if args.preflight_only:
            result = preflight(
                task_source=args.task_source, task132_runtime=args.task132_runtime,
                dependencies=args.dependencies, docker_cli=args.docker_cli,
            )
        else:
            result = run_canary(
                expected_commit=args.execution_commit, run_root=args.run_root,
                task_source=args.task_source, task132_runtime=args.task132_runtime,
                dependencies=args.dependencies, docker_cli=args.docker_cli,
            )
    except Exception as exc:
        print(json.dumps({
            "schema": "TASK153_PRECLAIM_OR_CANARY_STATUS_V1",
            "status": "PRECLAIM_BLOCKED" if not args.run_root.exists() else "ENGINEERING_CANARY_FAILED",
            "exception_type": type(exc).__name__, "reason": str(exc)[:500],
        }, sort_keys=True))
        return 1
    print(json.dumps({
        "schema": "TASK153_PRECLAIM_OR_CANARY_STATUS_V1",
        "status": result.get("status", "COMPLETE"),
        "run_id": result.get("run_id"),
        "execution_commit": result.get("execution_commit"),
        "task151_slots_executed": 0,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
