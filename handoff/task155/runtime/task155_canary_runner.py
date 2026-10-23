#!/usr/bin/env python3
"""Single-use Task155 CPU engineering Canary in an isolated namespace.

This runner reuses the Task153 production Stage0A loop, Task132 verifier, Task150
capture implementation, and Task154 reward bridge. It never loads a model,
starts a Claim, executes a Reference, or consumes a Task151 slot.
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
from typing import Any, Mapping

REPO_ROOT = Path(__file__).resolve().parents[3]
for _path in (REPO_ROOT, REPO_ROOT / "src"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from handoff.task132.runtime.task132_verifier_contract import FROZEN_CASE_ID_SHA256
from handoff.task150.runtime.task150_producer_capture import validate_capture
from handoff.task152.runtime.task152_docker_adapter import (
    FROZEN_ADAPTER_SHA256,
    FROZEN_CONTRACT_SHA256,
    FROZEN_SNAPSHOT_SHA256,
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
    reconcile_reward_bridge_files,
    receipt_verifier_fields,
    sha256_bytes,
)
from handoff.task153.runtime import task153_canary_runner as shared_runner
from handoff.task153.runtime.task153_execution_receipt import canonical_bytes
from handoff.task155.runtime.task155_docker_adapter import (
    TASK155_FIXED_ACTION,
    Task155DockerAdapter,
)
from handoff.task155.runtime.task155_execution_receipt import (
    AUTHORIZATION_SCOPE,
    AUTHORIZATION_SOURCE,
    TASK155_RUN_ID,
    authorization_record_bytes,
    seal_task155_receipt,
    validate_task155_receipt,
)


TASK155_PARENT = Path("/mnt/data/ywj/task155_reward_bridge_canary_20261023")
TASK155_RUN_ROOT = TASK155_PARENT / "canary-001"
TASK153_RUN_ROOT = Path(
    "/mnt/data/ywj/task153_real_docker_verifier_20261023/canary-001"
)
TASK_SOURCE = Path(
    "/mnt/data/ywj/formal_v22_endless_scale_v22/source_batch_01/task_000000_f592bd63"
)
DEPENDENCIES = Path(
    "/mnt/data/ywj/task132_f592bd63_20261022/preflight/attempt_03/pytest_deps"
)
TASK155_MARKER_NAME = "TASK155_ENGINEERING_CANARY_CONSUMED.json"
TASK155_RUN_STARTED_NAME = "RUN_STARTED.json"
MIN_DOCKER_FREE_BYTES = 40 * 1024**3
WARN_DOCKER_FREE_BYTES = 44 * 1024**3


class Task155CanaryError(RuntimeError):
    """Raised when Task155 preflight or the unique engineering run fails."""


class _Task155SyntheticInferenceClient:
    def __init__(self) -> None:
        self.requests = 0
        self.responses = iter((
            f"<command>{TASK155_FIXED_ACTION}</command>",
            "<action>done</action>",
        ))

    async def generate(self, _engine_input):
        self.requests += 1
        return {
            "responses": [next(self.responses)], "stop_reasons": ["stop"],
            "engine_stop_details": [{}], "generated_token_counts": [8],
        }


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


def _record_failure(*, run_root: Path, parent: Path, run_id: str,
                    execution_commit: str, authorization_sha256: str,
                    error: BaseException, raw_traceback: bytes,
                    evidence_path: Path,
                    adapters: list[Task155DockerAdapter]) -> None:
    target = run_root if run_root.is_dir() else parent
    failure = {
        "schema": "TASK155_ENGINEERING_CANARY_FAILURE_V1",
        "status": "ENGINEERING_CANARY_FAILED / ONE_SHOT_CONSUMED",
        "run_id": run_id,
        "execution_commit": execution_commit,
        "authorization_record_sha256": authorization_sha256,
        "exception_type": type(error).__name__,
        "reason": str(error)[:500],
        "traceback_sha256": sha256_bytes(raw_traceback),
        "pytest_started": (evidence_path / "verifier.stdout.txt").is_file(),
        "owned_container_cleanup": [adapter.cleanup_status for adapter in adapters],
        "reward": None,
        "claim_created": False,
        "model_loaded": False,
        "gpu_used": False,
        "task151_slots_executed": 0,
    }
    failure_path = target / "TASK155_ENGINEERING_CANARY_FAILURE.json"
    if not failure_path.exists():
        _write_json_exclusive(failure_path, failure)
    trace_path = target / "TASK155_PRIVATE_TRACEBACK.json"
    if not trace_path.exists():
        _write_json_exclusive(
            trace_path,
            {"traceback": raw_traceback.decode("utf-8", errors="replace")},
        )
        trace_path.chmod(0o600)


def _assert_task155_paths(*, run_root: Path, task_source: Path,
                          task132_runtime: Path, dependencies: Path) -> None:
    fixed = {
        "run root": (Path(run_root), TASK155_RUN_ROOT),
        "task source": (Path(task_source), TASK_SOURCE),
        "Task132 runtime": (Path(task132_runtime), REPO_ROOT / "handoff/task132/runtime"),
        "pytest dependencies": (Path(dependencies), DEPENDENCIES),
    }
    for name, (observed, expected) in fixed.items():
        if observed != expected:
            raise Task155CanaryError(f"Task155 {name} path differs from the frozen execution contract")
    if TASK155_PARENT.parent != Path("/mnt/data/ywj"):
        raise Task155CanaryError("Task155 parent is outside its approved data root")
    if (not TASK155_PARENT.parent.is_dir()
            or TASK155_PARENT.parent.is_symlink()
            or not os.access(TASK155_PARENT.parent, os.W_OK | os.X_OK)):
        raise Task155CanaryError("approved Task155 data root is absent or not writable")
    for parent in (TASK155_PARENT.parent, TASK155_PARENT):
        if parent.exists() and parent.is_symlink():
            raise Task155CanaryError("Task155 run path contains a symlink")
    if TASK155_PARENT.exists():
        raise Task155CanaryError("Task155 parent already exists; refusing reuse or resume")


def _assert_no_task153_or_task155_containers(docker_cli: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for namespace in ("task153", "task155"):
        result = shared_runner._require_ok([
            docker_cli, "container", "ls", "--all", "--no-trunc",
            "--filter", f"label=org.rlsd.{namespace}=engineering-canary",
            "--format", "{{json .}}",
        ], timeout=20.0)
        rows = [line for line in result.stdout.splitlines() if line.strip()]
        counts[namespace] = len(rows)
        if rows:
            raise Task155CanaryError(
                f"Task153/155-owned container residue detected ({namespace}); no cleanup performed"
            )
    return counts


def _task155_runtime_identity() -> dict[str, str]:
    runtime_files = {
        "task155_runner": Path(__file__).resolve(),
        "task155_adapter": REPO_ROOT / "handoff/task155/runtime/task155_docker_adapter.py",
        "task155_receipt": REPO_ROOT / "handoff/task155/runtime/task155_execution_receipt.py",
        "task152_reward_bridge": REPO_ROOT / "handoff/task152/runtime/task152_reward_bridge.py",
        "task152_docker_adapter": REPO_ROOT / "handoff/task152/runtime/task152_docker_adapter.py",
        "task153_runner": REPO_ROOT / "handoff/task153/runtime/task153_canary_runner.py",
        "task153_receipt": REPO_ROOT / "handoff/task153/runtime/task153_execution_receipt.py",
        "task150_capture": REPO_ROOT / "handoff/task150/runtime/task150_producer_capture.py",
        "stage0a_agent_loop": REPO_ROOT / "scripts/formal_v22_stage0a_action_format.py",
        "termigen_env": REPO_ROOT / "src/terminal_rlsd/termigen_env.py",
        "termigen_skyrl_wrapper": REPO_ROOT / "src/terminal_rlsd/termigen_skyrl_env.py",
        "task151_protocol": REPO_ROOT / "handoff/task151/runtime/task151_preliminary_eval.py",
    }
    result: dict[str, str] = {}
    for name, path in runtime_files.items():
        if path.is_symlink() or not path.is_file():
            raise Task155CanaryError(f"Task155 runtime identity file is absent: {name}")
        result[name] = sha256_file(path)
    return result


def preflight(*, expected_commit: str, run_root: Path = TASK155_RUN_ROOT,
              task_source: Path = TASK_SOURCE,
              task132_runtime: Path | None = None,
              dependencies: Path = DEPENDENCIES,
              docker_cli: str = "docker") -> dict[str, Any]:
    runtime = task132_runtime or (REPO_ROOT / "handoff/task132/runtime")
    _assert_task155_paths(
        run_root=run_root, task_source=task_source,
        task132_runtime=runtime, dependencies=dependencies,
    )
    if sys.version_info[:3] != (3, 12, 14):
        raise Task155CanaryError("Task155 execution host must use frozen Python 3.12.14")
    shared_runner._assert_clean_commit(expected_commit)

    marker = TASK155_PARENT / TASK155_MARKER_NAME
    if marker.exists() or marker.is_symlink() or TASK155_RUN_ROOT.exists():
        raise Task155CanaryError("Task155 run or consumed marker already exists")

    historical = importlib.import_module(
        "handoff.task154.runtime.task154_readonly_replay"
    ).replay(TASK153_RUN_ROOT)
    if (historical.get("status") != "POSTHOC_READ_ONLY_REPLAY_PASS"
            or historical.get("historical_task153_status")
            != "ENGINEERING_CANARY_FAILED / ONE_SHOT_CONSUMED"
            or not historical.get("historical_evidence_unchanged")):
        raise Task155CanaryError("Task153 historical failed/consumed evidence did not pass read-only identity review")

    base = shared_runner.preflight(
        task_source=task_source, task132_runtime=runtime,
        dependencies=dependencies, docker_cli=docker_cli,
    )
    if base.get("status") != "PRECLAIM_PASS":
        raise Task155CanaryError("shared frozen Task132 runtime preflight did not pass")
    residual_counts = _assert_no_task153_or_task155_containers(docker_cli)
    if any(residual_counts.values()):
        raise Task155CanaryError("Task153/155 residual container count must be zero")
    if base["docker"]["docker_root_free_bytes"] <= WARN_DOCKER_FREE_BYTES:
        raise Task155CanaryError("Docker root is at or below the 44 GiB warning threshold")

    return {
        "schema": "TASK155_CPU_CANARY_PREFLIGHT_V1",
        "status": "PRECLAIM_PASS",
        "execution_commit": expected_commit,
        "host_python": base["host_python"],
        "task_id": base["task_id"],
        "ordered_index": 134,
        "source_tree_sha256": base["source_tree_sha256"],
        "verifier_test_sha256": base["verifier_test_sha256"],
        "verifier_wrapper_sha256": base["verifier_wrapper_sha256"],
        "dependency_tree_sha256": base["dependency_tree_sha256"],
        "dependency_file_count": base["dependency_file_count"],
        "dependency_bytes": base["dependency_bytes"],
        "task151_protocol_sha256": base["task151_protocol_sha256"],
        "task151_slots_executed": 0,
        "historical_task153_status": historical["historical_task153_status"],
        "task153_historical_files_sha_verified": historical["frozen_evidence_hashes_verified"],
        "task153_historical_tree_sha256": historical["run_root_tree_sha256_before_after"][0],
        "task153_consumed_marker_sha256": historical["consumed_marker_sha256_before_after"][0],
        "task153_task155_residual_container_counts": residual_counts,
        "docker": base["docker"],
        "runtime_source_sha256": {**base["runtime_source_sha256"], **_task155_runtime_identity()},
        "authorization_source": "TASK155_DIRECT_USER_INSTRUCTION",
        "authorization_scope": AUTHORIZATION_SCOPE,
        "new_claim_created": False,
        "task155_run_root_previously_absent": True,
        "task155_consumed_marker_previously_absent": True,
    }


def _capture_identity(execution_commit: str) -> dict[str, Any]:
    environment_manifest = {
        "schema": "TASK155_ENGINEERING_DOCKER_ENV_V1",
        "image_id": IMAGE_ID,
        "task_source_tree_sha256": FROZEN_TREE_SHA256,
    }
    return {
        "run_id": TASK155_RUN_ID,
        "condition": "M0",
        "model_tree_sha256": hashlib.sha256(
            b"TASK155_SYNTHETIC_NO_MODEL_LOADED"
        ).hexdigest(),
        "task_id": TASK_ID,
        "source_tree_sha256": FROZEN_TREE_SHA256,
        "seed": 0,
        "slot": 0,
        "environment_image_id": IMAGE_ID,
        "environment_manifest_sha256": hashlib.sha256(
            canonical_bytes(environment_manifest)
        ).hexdigest(),
        "protocol_sha256": hashlib.sha256(
            b"TASK155_ENGINEERING_CANARY_NOT_A_TASK151_SLOT"
        ).hexdigest(),
        "environment_registry_sha256": hashlib.sha256(
            b"TASK155_LOCAL_ENGINEERING_ENV_REGISTRY_NOT_PRODUCTION"
        ).hexdigest(),
        "execution_commit": execution_commit,
    }


def run_canary(*, expected_commit: str, run_root: Path = TASK155_RUN_ROOT,
               task_source: Path = TASK_SOURCE,
               task132_runtime: Path | None = None,
               dependencies: Path = DEPENDENCIES,
               docker_cli: str = "docker") -> dict[str, Any]:
    runtime = task132_runtime or (REPO_ROOT / "handoff/task132/runtime")
    prepared = preflight(
        expected_commit=expected_commit, run_root=run_root,
        task_source=task_source, task132_runtime=runtime,
        dependencies=dependencies, docker_cli=docker_cli,
    )
    shared_runner._assert_clean_commit(expected_commit)
    auth_raw = authorization_record_bytes(expected_commit)
    auth_record = json.loads(auth_raw.decode("utf-8"))
    marker_value = {
        "schema": "TASK155_ENGINEERING_CANARY_START_V1",
        "run_id": TASK155_RUN_ID,
        "execution_commit": expected_commit,
        "preflight_status": "PRECLAIM_PASS",
        "authorization_source": AUTHORIZATION_SOURCE,
        "authorization_record_sha256": sha256_bytes(auth_raw),
        "task_id": TASK_ID,
        "task151_slots_executed": 0,
        "claim_created": False,
    }

    # This exclusive marker is the Task155 one-shot consumption boundary.
    adapters: list[Task155DockerAdapter] = []
    evidence_path = Path(run_root) / "docker_evidence"
    parent_created = False
    marker_path = TASK155_PARENT / TASK155_MARKER_NAME
    try:
        TASK155_PARENT.mkdir(mode=0o700, parents=False, exist_ok=False)
        parent_created = True
        _write_json_exclusive(marker_path, marker_value)
    except Exception as exc:
        raw_traceback = traceback.format_exc().encode("utf-8")
        if marker_path.exists() or marker_path.is_symlink():
            _record_failure(
                run_root=Path(run_root), parent=TASK155_PARENT,
                run_id=TASK155_RUN_ID, execution_commit=expected_commit,
                authorization_sha256=sha256_bytes(auth_raw), error=exc,
                raw_traceback=raw_traceback, evidence_path=evidence_path,
                adapters=adapters,
            )
        elif parent_created:
            # The one-shot marker was never created, so remove only this newly
            # created, still-empty Task155 directory and leave shared paths alone.
            try:
                TASK155_PARENT.rmdir()
            except OSError:
                pass
        raise
    try:
        Path(run_root).mkdir(mode=0o700, parents=False, exist_ok=False)
        _write_json_exclusive(Path(run_root) / TASK155_RUN_STARTED_NAME, marker_value)
        _write_json_exclusive(Path(run_root) / "TASK155_AUTHORIZATION_RECORD.json", auth_record)
        _write_json_exclusive(Path(run_root) / "TASK155_PRIVATE_PREFLIGHT.json", prepared)

        runtime_stage = Path(run_root) / "task132_runtime_minimal"
        runtime_stage.mkdir(mode=0o700)
        for name in (
            "task132_verifier_adapter.py", "task132_verifier_contract.py",
            "task132_snapshot_initial_state.py",
        ):
            source = runtime / name
            if source.is_symlink() or not source.is_file():
                raise Task155CanaryError("required frozen Task132 runtime source is absent")
            shutil.copyfile(source, runtime_stage / name)
            (runtime_stage / name).chmod(0o444)

        logs_path = Path(run_root) / "docker_logs"
        evidence_path.mkdir(mode=0o700)
        logs_path.mkdir(mode=0o700)
        capture_parent = Path(run_root) / "stage0a_runtime"
        capture_parent.mkdir(mode=0o700)
        config = {
            "task_id": TASK_ID,
            "image_id": IMAGE_ID,
            "task_source": str(task_source),
            "tests_path": str(task_source / "tests"),
            "runtime_path": str(runtime_stage),
            "dependencies_path": str(dependencies),
            "evidence_path": str(evidence_path),
            "logs_path": str(logs_path),
            "run_id": TASK155_RUN_ID,
            "owner_namespace": "task155",
            "require_pytest_environment": True,
            "fixed_action": TASK155_FIXED_ACTION,
            "docker_cli": docker_cli,
            "agent_timeout_s": 30.0,
            "verifier_timeout_s": 180.0,
        }
    except Exception as exc:
        raw_traceback = traceback.format_exc().encode("utf-8")
        _record_failure(
            run_root=Path(run_root), parent=TASK155_PARENT,
            run_id=TASK155_RUN_ID, execution_commit=expected_commit,
            authorization_sha256=sha256_bytes(auth_raw), error=exc,
            raw_traceback=raw_traceback, evidence_path=evidence_path,
            adapters=adapters,
        )
        raise

    def factory(**adapter_kwargs):
        adapter = Task155DockerAdapter(config=config, **adapter_kwargs)
        adapters.append(adapter)
        return adapter

    inference = _Task155SyntheticInferenceClient()
    try:
        stage0a = importlib.import_module("scripts.formal_v22_stage0a_action_format")
        extras = {"extra_info": {
            "task_id": TASK_ID,
            "task_instruction": (
                "Task155 CPU engineering Canary. Return the supplied fixed harmless action, then finish."
            ),
            "sif_path": "/not-used/task155-no-sif.sif",
            "tests_path": str(task_source / "tests"),
            "runtime_root": str(capture_parent),
            "apptainer_path": "/not-used/task155-no-apptainer",
            "source_commit": expected_commit,
            "task150_capture_identity": _capture_identity(expected_commit),
        }}
        prompt = [
            {"role": "system", "content": "Use the required terminal action format."},
            {"role": "user", "content": extras["extra_info"]["task_instruction"]},
        ]
        generator = stage0a.Stage0AGenerator(
            shared_runner._SyntheticBaseGenerator(), inference,
            generation_budget=32, max_input_length=4096,
        )
        from unittest.mock import patch
        with patch.dict(sys.modules, shared_runner._install_runtime_shims(factory)):
            result = asyncio.run(generator.agent_loop(
                prompt, "termigen_stage0a", extras,
                {"temperature": 0.0, "max_tokens": 32},
            ))
        if len(adapters) != 1 or inference.requests != 2:
            raise Task155CanaryError("production Stage0A did not follow the one-action/two-generation contract")
        adapter = adapters[0]
        if (result.get("reward") != 0.0
                or result.get("command_timeout_seen") is not False
                or result.get("fully_parser_valid") is not True
                or result.get("episode_termination_cause") != "environment_done"
                or len(result.get("turns", [])) != 2):
            raise Task155CanaryError("Stage0A/Parser/TermiGen result differs from Task155 Canary contract")
        if (adapter.owner_namespace != "task155"
                or not adapter.container_name.startswith("task155-canary-task155-canary-001-")
                or adapter.cleanup_status != "OWNED_CONTAINER_ABSENT"
                or adapter.active):
            raise Task155CanaryError("Task155 container ownership or cleanup was not verified")

        capture_root = capture_parent / "task150_capture"
        capture_check = validate_capture(capture_root, extras["extra_info"]["task150_capture_identity"])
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
            raise Task155CanaryError("Task154 bridge or frozen verifier evidence is absent")
        adapter_raw = adapter_result_path.read_bytes()
        reward_raw = reward_path.read_bytes()
        bridge_raw = bridge_path.read_bytes()
        try:
            bridge = json.loads(bridge_raw.decode("utf-8"))
            bridge = reconcile_reward_bridge_files(
                bridge, adapter_result_raw=adapter_raw, reward_file_raw=reward_raw,
                junit_raw=pytest_paths[0].read_bytes(),
                stdout_raw=pytest_paths[1].read_bytes(),
                stderr_raw=pytest_paths[2].read_bytes(),
                pytest_returncode_raw=pytest_paths[3].read_bytes(),
            )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise Task155CanaryError("Task154 reward bridge failed strict evidence reconciliation") from exc
        if (bridge["status"] != "VALID_NEGATIVE"
                or type(bridge["normalized_reward"]) is not int
                or bridge["normalized_reward"] != 0
                or bridge["raw_reward"] != "0"
                or bridge["pytest_returncode"] != 1
                or bridge["test_count"] != 4
                or bridge["failed"] != 4
                or bridge["errors"] != 0
                or bridge["skipped"] != 0):
            raise Task155CanaryError("frozen Task132 Verifier result is not a complete valid negative")
        if (capture_check.get("observed_receipt_issued") is not False
                or manifest.get("signatures") is not None
                or manifest.get("claim_created") is not False
                or manifest.get("model_loaded_by_test") is not False
                or manifest.get("gpu_used") is not False
                or manifest.get("verifier_reward") != bridge["normalized_reward"]):
            raise Task155CanaryError("Task150 Capture overstates execution or disagrees with reward bridge")

        runtime_hashes = {**prepared["runtime_source_sha256"]}
        runtime_hashes.update({
            "task132_runtime_minimal_tree": sha256_bytes(canonical_bytes({
                name: sha256_file(runtime_stage / name)
                for name in sorted(path.name for path in runtime_stage.iterdir())
            })),
            "pytest_dependency_tree": prepared["dependency_tree_sha256"],
            "task_source_tree": FROZEN_TREE_SHA256,
            "task_verifier_test": FROZEN_TEST_SHA256,
            "task_verifier_wrapper": FROZEN_VERIFIER_SHA256,
            "protocol_document": prepared["task151_protocol_sha256"],
            "authorization_record": sha256_bytes(auth_raw),
        })
        event_path = capture_root / "events.jsonl"
        artifacts = {
            "generation_log_sha256": sha256_bytes(canonical_bytes({
                "requests": shared_runner._artifact_inventory_sha256(
                    capture_root / "artifacts" / "requests"
                ),
                "responses": shared_runner._artifact_inventory_sha256(
                    capture_root / "artifacts" / "responses"
                ),
                "raw_stage0a_journal_sha256": sha256_file(
                    capture_parent / "raw_assistant_outputs.jsonl"
                ),
            })),
            "action_log_sha256": shared_runner._artifact_inventory_sha256(
                capture_root / "artifacts" / "actions"
            ),
            "observation_sha256": shared_runner._artifact_inventory_sha256(
                capture_root / "artifacts" / "observations"
            ),
            "runtime_manifest_sha256": sha256_bytes(canonical_bytes(runtime_hashes)),
            "event_log_sha256": sha256_file(event_path),
            "verifier_reward_bridge_sha256": sha256_bytes(bridge_raw),
        }
        payload = shared_runner._receipt_payload(
            run_id=TASK155_RUN_ID,
            execution_commit=expected_commit,
            source_sha=FROZEN_TREE_SHA256,
            runtime_hashes=runtime_hashes,
            adapter=adapter,
            capture_check=capture_check,
            capture_manifest=manifest,
            reward_bridge=bridge,
            reward_bridge_sha256=artifacts["verifier_reward_bridge_sha256"],
            artifact_hashes=artifacts,
        )
        payload["run_id"] = TASK155_RUN_ID
        payload["authorization"] = {
            "source": AUTHORIZATION_SOURCE,
            "authorization_record_sha256": sha256_bytes(auth_raw),
            "claim_created": False,
            "claim_id": None,
            "approved_by": "direct-user-task155-instruction",
            "scope": AUTHORIZATION_SCOPE,
        }
        receipt = seal_task155_receipt(payload, authorization_record_raw=auth_raw)
        receipt_path = Path(run_root) / "TASK155_CPU_CANARY_RESULT.json"
        _write_json_exclusive(receipt_path, receipt)
        saved = json.loads(receipt_path.read_text(encoding="utf-8"))
        checked = validate_task155_receipt(saved, authorization_record_raw=auth_raw)
        if saved != checked:
            raise Task155CanaryError("Task155 final receipt readback differs from its validated payload")
        return {
            "status": "ENGINEERING_CANARY_COMPLETE",
            "run_id": TASK155_RUN_ID,
            "execution_commit": expected_commit,
            "receipt_sha256": sha256_file(receipt_path),
            "reward": 0,
            "raw_reward": "0",
            "capture_status": capture_check["status"],
            "container_cleanup": adapter.cleanup_status,
            "claim_created": False,
            "model_loaded": False,
            "gpu_used": False,
            "reference_executed": False,
            "task151_slots_executed": 0,
        }
    except Exception as exc:
        for adapter in adapters:
            try:
                adapter.close()
            except Exception:
                pass
        raw_traceback = traceback.format_exc().encode("utf-8")
        _record_failure(
            run_root=Path(run_root), parent=TASK155_PARENT,
            run_id=TASK155_RUN_ID, execution_commit=expected_commit,
            authorization_sha256=sha256_bytes(auth_raw), error=exc,
            raw_traceback=raw_traceback, evidence_path=evidence_path,
            adapters=adapters,
        )
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description="Task155 single CPU engineering Canary")
    parser.add_argument("--execution-commit", required=True)
    parser.add_argument("--run-root", type=Path, default=TASK155_RUN_ROOT)
    parser.add_argument("--task-source", type=Path, default=TASK_SOURCE)
    parser.add_argument("--task132-runtime", type=Path)
    parser.add_argument("--dependencies", type=Path, default=DEPENDENCIES)
    parser.add_argument("--docker-cli", default="docker")
    parser.add_argument("--preflight-only", action="store_true")
    args = parser.parse_args()
    try:
        if args.preflight_only:
            result = preflight(
                expected_commit=args.execution_commit,
                run_root=args.run_root,
                task_source=args.task_source,
                task132_runtime=args.task132_runtime,
                dependencies=args.dependencies,
                docker_cli=args.docker_cli,
            )
        else:
            result = run_canary(
                expected_commit=args.execution_commit,
                run_root=args.run_root,
                task_source=args.task_source,
                task132_runtime=args.task132_runtime,
                dependencies=args.dependencies,
                docker_cli=args.docker_cli,
            )
    except Exception as exc:
        consumed = (TASK155_PARENT / TASK155_MARKER_NAME).is_file()
        print(json.dumps({
            "schema": "TASK155_PRECLAIM_OR_CANARY_STATUS_V1",
            "status": "FAILED / ONE_SHOT_CONSUMED" if consumed else "PRECLAIM_BLOCKED",
            "exception_type": type(exc).__name__,
            "reason": str(exc)[:500],
            "run_id": TASK155_RUN_ID,
            "task151_slots_executed": 0,
        }, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
