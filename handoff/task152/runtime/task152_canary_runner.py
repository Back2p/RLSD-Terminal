#!/usr/bin/env python3
"""Run one synthetic Stage0A rollout through the real CPU Docker Canary path.

This engineering runner has no Claim creation or model-loading code. Its only
model-like component is an explicitly synthetic two-response client.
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
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
for _path in (REPO_ROOT, REPO_ROOT / "src"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from handoff.task150.runtime.task150_producer_capture import validate_capture
from handoff.task152.runtime.task152_reward_bridge import (
    RewardBridgeError,
    reconcile_reward_bridge_files,
    sha256_bytes as reward_bridge_sha256,
)
from handoff.task151.runtime.task151_preliminary_eval import load_frozen_protocol
from handoff.task152.runtime.task152_docker_adapter import (
    FROZEN_ACTION, FROZEN_ADAPTER_SHA256, FROZEN_CONTRACT_SHA256,
    FROZEN_SNAPSHOT_SHA256, FROZEN_TEST_SHA256, FROZEN_TREE_SHA256,
    FROZEN_VERIFIER_SHA256, IMAGE_ID, TASK_ID, Task152DockerAdapter,
    sha256_file, source_tree_sha256,
)
from handoff.task152.runtime.task152_receipt_contract import (
    SCHEMA, canonical_bytes, seal_receipt, sha256_bytes, validate_receipt,
)


TASK_SOURCE = Path("/mnt/data/ywj/formal_v22_endless_scale_v22/source_batch_01") / TASK_ID
TASK132_RUNTIME = REPO_ROOT / "handoff/task132/runtime"
TASK132_DEPS = Path("/mnt/data/ywj/task132_f592bd63_20261022/preflight/attempt_03/pytest_deps")
EXPECTED_DEPS_SHA256 = "ffd37b63d7c5c12d84082d86a057eaab027046606ac688215870129c7e428443"
TASK151_PROTOCOL = REPO_ROOT / "handoff/task151/config/TASK151_PRELIMINARY_2TASK_PROTOCOL_V1.json"
TASK152_ROOT = Path("/mnt/data/ywj/task152_real_agent_canary_20261023")


class CanaryError(RuntimeError):
    pass


def _sha_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _frozen_dependency_tree_identity(root: Path) -> tuple[str, int, int]:
    """Return Task130's frozen source-tree identity for a staged runtime tree.

    Task132's ``pytest_dependency_tree_sha256`` was produced by
    ``task130_runner.source_tree_sha256``: length-prefixed relative path,
    file size, then file bytes. It is not the canonical JSON inventory digest
    used for some Task132 manifests. Keep the historical identity algorithm
    explicit here so mode bits or a different serialization cannot create a
    false mismatch (or, worse, a different digest silently treated as equal).
    """
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise CanaryError("frozen runtime dependency root is absent or symlinked")
    files: list[Path] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise CanaryError("runtime dependency tree contains a symlink")
        if path.is_file():
            files.append(path)
    return (
        source_tree_sha256(root),
        len(files),
        sum(path.stat().st_size for path in files),
    )


def _assert_clean_commit(expected_commit: str) -> None:
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True,
        capture_output=True, text=True, timeout=10,
    ).stdout.strip()
    changes = subprocess.run(
        ["git", "status", "--porcelain"], cwd=REPO_ROOT, check=True,
        capture_output=True, text=True, timeout=10,
    ).stdout
    if head != expected_commit or changes:
        raise CanaryError("Task152 checkout is not the exact clean execution commit")


def _source_runtime_identity() -> dict[str, str]:
    identity = {
        "task152_docker_adapter": REPO_ROOT / "handoff/task152/runtime/task152_docker_adapter.py",
        "task152_reward_bridge": REPO_ROOT / "handoff/task152/runtime/task152_reward_bridge.py",
        "task152_receipt_contract": REPO_ROOT / "handoff/task152/runtime/task152_receipt_contract.py",
        "task152_canary_runner": REPO_ROOT / "handoff/task152/runtime/task152_canary_runner.py",
        "task150_capture": REPO_ROOT / "handoff/task150/runtime/task150_producer_capture.py",
        "task151_protocol_validator": REPO_ROOT / "handoff/task151/runtime/task151_preliminary_eval.py",
        "stage0a_agent_loop": REPO_ROOT / "scripts/formal_v22_stage0a_action_format.py",
        "termigen_skyrl_wrapper": REPO_ROOT / "src/terminal_rlsd/termigen_skyrl_env.py",
        "termigen_result_contract": REPO_ROOT / "src/terminal_rlsd/termigen_env.py",
        "task132_verifier_adapter": TASK132_RUNTIME / "task132_verifier_adapter.py",
        "task132_verifier_contract": TASK132_RUNTIME / "task132_verifier_contract.py",
        "task132_snapshot": TASK132_RUNTIME / "task132_snapshot_initial_state.py",
    }
    if any(path.is_symlink() or not path.is_file() for path in identity.values()):
        raise CanaryError("a required Task152 runtime identity file is absent or symlinked")
    observed = {name: sha256_file(path) for name, path in identity.items()}
    expected = {
        "task132_verifier_adapter": FROZEN_ADAPTER_SHA256,
        "task132_verifier_contract": FROZEN_CONTRACT_SHA256,
        "task132_snapshot": FROZEN_SNAPSHOT_SHA256,
    }
    if any(observed[name] != value for name, value in expected.items()):
        raise CanaryError("frozen Task132 runtime identity differs from Task132 receipt")
    return observed


def _write_json_exclusive(path: Path, value: Any) -> None:
    raw = json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False).encode("utf-8") + b"\n"
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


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

    def _update_engine_input_chat_history(
        self, history, chat_end_index, unused, input_ids, assistant, new_obs,
    ):
        del chat_end_index, unused
        updated = list(history)
        updated.append({"role": "assistant", "content": assistant})
        updated.extend(dict(row) for row in new_obs)
        obs_bytes = "\n".join(row["content"] for row in new_obs).encode("utf-8")
        return updated, len(updated), None, list(input_ids) + [202] + list(obs_bytes)


class _SyntheticInferenceInput(dict):
    __getattr__ = dict.__getitem__


class _SyntheticInferenceClient:
    def __init__(self) -> None:
        self.inputs: list[list[int]] = []
        self.responses = iter((f"<command>{FROZEN_ACTION}</command>", "<action>done</action>"))

    async def generate(self, engine_input):
        self.inputs.append(list(engine_input["prompt_token_ids"][0]))
        return {
            "responses": [next(self.responses)], "stop_reasons": ["stop"],
            "engine_stop_details": [{}], "generated_token_counts": [8],
        }


def _install_runtime_shims(adapter_factory):
    # Only the inference client and SkyRL's abstract input wrapper are fixtures.
    # The Stage0A loop, parser, TermiGen wrapper, Docker adapter, frozen Verifier,
    # and Task150 capture are imported from production code.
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


def run_canary(*, expected_commit: str, run_root: Path) -> dict[str, Any]:
    _assert_clean_commit(expected_commit)
    if sys.version_info[:3] != (3, 12, 14):
        raise CanaryError("Task152 server interpreter must be the frozen Python 3.12.14")
    run_root = Path(run_root)
    if (run_root.name not in {"run-001", "run-002", "run-003"}
            or run_root.parent != TASK152_ROOT
            or run_root.exists() or run_root.is_symlink()):
        raise CanaryError("Task152 engineering run root already exists")
    if TASK152_ROOT.is_symlink():
        raise CanaryError("Task152 dedicated parent path is symlinked")
    if run_root.name != "run-001":
        previous_name = f"run-{int(run_root.name[-3:]) - 1:03d}"
        previous = TASK152_ROOT / previous_name
        failure_path = previous / "TASK152_ENGINEERING_FAILURE.json"
        events_path = previous / "stage0a_runtime/task150_capture/events.jsonl"
        evidence_path = previous / "docker_evidence/verifier_adapter_result.json"
        manifest_path = previous / "stage0a_runtime/task150_capture/capture_manifest.json"
        if (not failure_path.is_file() or not events_path.is_file()
                or evidence_path.exists() or manifest_path.exists()):
            raise CanaryError("follow-up run requires a prior pre-action failure without Verifier evidence")
        previous_events = [
            json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line
        ]
        if [row.get("event_type") for row in previous_events] != [
                "generation_request", "generation_response"]:
            raise CanaryError("follow-up run is forbidden after any prior tool action or Verifier event")
    if source_tree_sha256(TASK_SOURCE) != FROZEN_TREE_SHA256:
        raise CanaryError("Task132 Canary source tree identity mismatch")
    if sha256_file(TASK_SOURCE / "tests/test_final_state.py") != FROZEN_TEST_SHA256:
        raise CanaryError("Task132 frozen testcase SHA mismatch")
    if sha256_file(TASK_SOURCE / "tests/test.sh") != FROZEN_VERIFIER_SHA256:
        raise CanaryError("Task132 frozen test wrapper SHA mismatch")
    runtime_identity = _source_runtime_identity()
    if not TASK132_DEPS.is_dir() or TASK132_DEPS.is_symlink():
        raise CanaryError("frozen offline pytest dependency tree is missing")
    deps_sha, deps_count, deps_bytes = _frozen_dependency_tree_identity(TASK132_DEPS)
    if deps_sha != EXPECTED_DEPS_SHA256:
        raise CanaryError("frozen offline pytest dependency tree identity mismatch")

    # Validate the actual frozen Task151 protocol, but do not allocate or execute
    # any of its 24 model/task slots in this engineering canary.
    _, protocol_sha = load_frozen_protocol(REPO_ROOT)
    if protocol_sha != "d3d6f088dc527d15b3adf8186622205c13bb3d1753a469cb4cbcb473f8ca0611":
        raise CanaryError("Task151 preliminary protocol SHA differs from its frozen identity")

    TASK152_ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if TASK152_ROOT.is_symlink() or not TASK152_ROOT.is_dir():
        raise CanaryError("Task152 dedicated parent path is not a real directory")
    run_root.mkdir(mode=0o700, parents=False, exist_ok=False)
    runtime_stage = run_root / "task132_runtime_minimal"
    runtime_stage.mkdir(mode=0o700)
    for name in (
        "task132_verifier_adapter.py",
        "task132_verifier_contract.py",
        "task132_snapshot_initial_state.py",
    ):
        shutil.copyfile(TASK132_RUNTIME / name, runtime_stage / name)
        (runtime_stage / name).chmod(0o444)
    evidence_path = run_root / "docker_evidence"
    logs_path = run_root / "docker_logs"
    evidence_path.mkdir(mode=0o700)
    logs_path.mkdir(mode=0o700)
    capture_parent = run_root / "stage0a_runtime"
    capture_parent.mkdir(mode=0o700)

    run_id = run_root.name
    docker_config = {
        "task_id": TASK_ID, "image_id": IMAGE_ID, "task_source": str(TASK_SOURCE),
        "tests_path": str(TASK_SOURCE / "tests"), "runtime_path": str(runtime_stage),
        "dependencies_path": str(TASK132_DEPS), "evidence_path": str(evidence_path),
        "logs_path": str(logs_path), "run_id": run_id,
        "agent_timeout_s": 30.0, "verifier_timeout_s": 180.0,
    }
    adapters: list[Task152DockerAdapter] = []

    def factory(**adapter_kwargs):
        adapter = Task152DockerAdapter(config=docker_config, **adapter_kwargs)
        adapters.append(adapter)
        return adapter

    capture_identity = {
        # Task150 V1 has a closed model-condition enum. These fields are
        # explicitly synthetic sentinels; the outer Task152 receipt declares
        # inference_source=SYNTHETIC_FIXTURE and model_loaded=false.
        "run_id": run_id, "condition": "M0",
        "model_tree_sha256": _sha_text("TASK152_SYNTHETIC_NO_MODEL_LOADED"),
        "task_id": TASK_ID, "source_tree_sha256": FROZEN_TREE_SHA256,
        "seed": 0, "slot": 0, "environment_image_id": IMAGE_ID,
        "environment_manifest_sha256": _sha_text(canonical_bytes({
            "schema": "TASK152_ENGINEERING_DOCKER_ENV_V1",
            "image_id": IMAGE_ID, "task_source_tree_sha256": FROZEN_TREE_SHA256,
        }).decode("utf-8")),
        "protocol_sha256": _sha_text("TASK152_ENGINEERING_CANARY_NOT_A_TASK151_SLOT"),
        "environment_registry_sha256": _sha_text("TASK152_LOCAL_ENGINEERING_REGISTRY_NOT_PRODUCTION"),
    }

    stage0a = importlib.import_module("scripts.formal_v22_stage0a_action_format")
    generator = stage0a.Stage0AGenerator(
        _SyntheticBaseGenerator(), _SyntheticInferenceClient(),
        generation_budget=32, max_input_length=4096,
    )
    extras = {"extra_info": {
        "task_id": TASK_ID,
        "task_instruction": "Task152 engineering-only Canary. Return the supplied fixed safe action, then finish.",
        "sif_path": "/not-used/task152-no-sif.sif",
        "tests_path": str(TASK_SOURCE / "tests"),
        "runtime_root": str(capture_parent),
        "apptainer_path": "/not-used/task152-no-apptainer",
        "source_commit": expected_commit,
        "task150_capture_identity": capture_identity,
    }}
    prompt = [
        {"role": "system", "content": "Use the required terminal action format."},
        {"role": "user", "content": extras["extra_info"]["task_instruction"]},
    ]

    try:
        with __import__("unittest.mock", fromlist=["patch"]).patch.dict(
            sys.modules, _install_runtime_shims(factory),
        ):
            result = asyncio.run(generator.agent_loop(
                prompt, "termigen_stage0a", extras,
                {"temperature": 0.0, "max_tokens": 32},
            ))
        if len(adapters) != 1:
            raise CanaryError("Stage0A did not use exactly one Task152-owned Docker adapter")
        adapter = adapters[0]
        if (result.get("reward") != 0.0 or result.get("command_timeout_seen") is not False
                or result.get("fully_parser_valid") is not True
                or result.get("episode_termination_cause") != "environment_done"
                or len(result.get("turns", [])) != 2):
            raise CanaryError("Stage0A episode result differs from the one-action Canary contract")
        if adapter.cleanup_status != "OWNED_CONTAINER_ABSENT" or adapter.active:
            raise CanaryError("Task152-owned Docker container was not cleanly removed")
        capture_root = capture_parent / "task150_capture"
        capture_check = validate_capture(capture_root, capture_identity)
        capture_manifest_path = capture_root / "capture_manifest.json"
        capture_manifest = json.loads(capture_manifest_path.read_text(encoding="utf-8"))
        evidence_result_path = evidence_path / "verifier_adapter_result.json"
        bridge_path = evidence_path / "verifier_reward_bridge.json"
        reward_path = logs_path / "verifier" / "reward.txt"
        pytest_paths = {
            name: evidence_path / name for name in (
                "verifier.junit.xml", "verifier.stdout.txt", "verifier.stderr.txt",
                "pytest.returncode.txt",
            )
        }
        evidence_paths = [evidence_result_path, bridge_path, reward_path, *pytest_paths.values()]
        if any(path.is_symlink() or not path.is_file() for path in evidence_paths):
            raise CanaryError("Task132 verifier evidence or normalized reward bridge is absent")
        bridge_raw = bridge_path.read_bytes()
        try:
            bridge = reconcile_reward_bridge_files(
                json.loads(bridge_raw.decode("utf-8")),
                adapter_result_raw=evidence_result_path.read_bytes(),
                reward_file_raw=reward_path.read_bytes(),
                junit_raw=pytest_paths["verifier.junit.xml"].read_bytes(),
                stdout_raw=pytest_paths["verifier.stdout.txt"].read_bytes(),
                stderr_raw=pytest_paths["verifier.stderr.txt"].read_bytes(),
                pytest_returncode_raw=pytest_paths["pytest.returncode.txt"].read_bytes(),
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, RewardBridgeError) as exc:
            raise CanaryError("Task132 frozen reward failed strict bridge reconciliation") from exc
        junit = {
            "tests": bridge["test_count"], "errors": bridge["errors"],
            "skipped": bridge["skipped"], "passed": bridge["passed"],
            "failures": bridge["failed"],
        }
        if (capture_check.get("observed_receipt_issued") is not False
                or capture_manifest.get("claim_created") is not False
                or capture_manifest.get("model_loaded_by_test") is not False
                or capture_manifest.get("gpu_used") is not False):
            raise CanaryError("Task150 unsigned capture attempted to claim authenticated/model evidence")
        if (bridge.get("status") != "VALID_NEGATIVE"
                or bridge.get("phase") != "pristine"
                or type(bridge.get("normalized_reward")) is not int
                or bridge.get("normalized_reward") != 0
                or bridge.get("raw_reward") != "0"
                or bridge.get("reward_written") is not True
                or junit.get("tests") != 4 or junit.get("errors") != 0
                or junit.get("skipped") != 0):
            raise CanaryError("real frozen Task132 Verifier did not produce a complete valid negative")

        pytest_files = {
            name: sha256_file(evidence_path / name)
            for name in ("verifier.junit.xml", "verifier.stdout.txt", "verifier.stderr.txt")
        }
        action_events = [
            json.loads(line) for line in (capture_root / "events.jsonl").read_text(encoding="utf-8").splitlines()
            if json.loads(line).get("event_type") == "tool_action"
        ]
        observation_events = [
            json.loads(line) for line in (capture_root / "events.jsonl").read_text(encoding="utf-8").splitlines()
            if json.loads(line).get("event_type") == "observation"
        ]
        if len(action_events) != 1 or len(observation_events) != 1:
            raise CanaryError("Task150 action/observation event counts differ from one-action canary")
        action_payload = action_events[0]["payload"]
        observation_payload = observation_events[0]["payload"]
        action_capture_root = capture_root
        command_raw = (action_capture_root / action_payload["command_artifact"]["path"]).read_bytes()
        stdout_raw = (action_capture_root / action_payload["stdout_artifact"]["path"]).read_bytes()
        stderr_raw = (action_capture_root / action_payload["stderr_artifact"]["path"]).read_bytes()
        observation_raw = (action_capture_root / observation_payload["artifact"]["path"]).read_bytes()

        runtime_hashes = dict(runtime_identity)
        runtime_hashes["task132_runtime_minimal_tree"] = sha256_bytes(canonical_bytes({
            name: sha256_file(runtime_stage / name)
            for name in sorted(item.name for item in runtime_stage.iterdir())
        }))
        runtime_hashes["pytest_dependency_tree"] = deps_sha
        runtime_hashes["task_source_tree"] = FROZEN_TREE_SHA256
        runtime_hashes["task_verifier_test"] = FROZEN_TEST_SHA256
        runtime_hashes["task_verifier_wrapper"] = FROZEN_VERIFIER_SHA256

        protocol_value = json.loads(TASK151_PROTOCOL.read_text(encoding="utf-8"))
        if protocol_value.get("execution_authorized") is not False:
            raise CanaryError("frozen Task151 protocol is no longer non-launchable")
        receipt_payload = {
            "schema": SCHEMA,
            "status": "ENGINEERING_CANARY_COMPLETE",
            "run_class": "ENGINEERING_CANARY",
            "evidence_class": "EXPLORATORY_UNAUTHENTICATED",
            "run_id": run_id,
            "execution_commit": expected_commit,
            "task": {"task_id": TASK_ID, "ordered_index": 134,
                     "source_tree_sha256": FROZEN_TREE_SHA256},
            "runtime": runtime_hashes,
            "sources": {
                "generation": "SYNTHETIC_FIXTURE",
                "action_parser": "STAGE0A_PRODUCTION",
                "environment": "TASK152_REAL_DOCKER_CPU_ADAPTER",
                "observation": "REAL_DOCKER_STDOUT_STDERR",
                "verifier": "TASK132_FROZEN_VERIFIER_ADAPTER",
                "closeout": "TASK150_UNSIGNED_PRODUCER_CAPTURE",
            },
            "execution_facts": {
                "claim_created": False, "model_loaded": False, "gpu_used": False,
                "reference_executed": False, "formal_evaluation_started": False,
                "docker_builds": 0, "docker_pulls": 0,
                "task151_protocol_slots_executed": 0,
            },
            "capture": {
                "status": capture_check["status"],
                "evidence_class": capture_check["evidence_class"],
                "signing_status": capture_check["signing_status"],
                "observed_receipt_issued": capture_check["observed_receipt_issued"],
                "claim_created": capture_manifest["claim_created"],
                "model_loaded_by_test": capture_manifest["model_loaded_by_test"],
                "gpu_used": capture_manifest["gpu_used"],
                "signatures_present": capture_manifest["signatures"] is not None,
                "request_count": capture_manifest["request_count"],
                "tool_action_count": capture_manifest["tool_action_count"],
                "observation_count": capture_manifest["observation_count"],
                "event_count": capture_manifest["event_count"],
                "manifest_sha256": capture_check["manifest_sha256"],
                "event_log_sha256": capture_manifest["event_log_sha256"],
                "event_chain_tip_sha256": capture_manifest["event_chain_tip_sha256"],
            },
            "docker": {
                "image_id": IMAGE_ID,
                "network": adapter.container_facts["network"],
                "privileged": adapter.container_facts["privileged"],
                "gpu_device_requests": adapter.container_facts["gpu_device_requests"],
                "cuda_visible_devices_empty": adapter.container_facts["cuda_visible_devices_empty"],
                "reference_mount_present": adapter.container_facts["reference_mount_present"],
                "docker_socket_mount_present": adapter.container_facts["docker_socket_mount_present"],
                "cleanup_status": adapter.cleanup_status,
                "cap_drop_configured": adapter.container_facts["cap_drop"],
                "cap_add_configured": adapter.container_facts["cap_add"],
                "cap_drop_normalized": adapter.container_facts["cap_drop_normalized"],
                "cap_add_normalized": adapter.container_facts["cap_add_normalized"],
                "root_free_before_bytes": adapter.docker_root_free_before_bytes,
                "root_free_after_bytes": adapter.docker_root_free_after_bytes,
                "initial_snapshot_sha256": adapter.snapshot_sha256,
                "uid": adapter.container_facts["process_identity"]["uid"],
                "gid": adapter.container_facts["process_identity"]["gid"],
                "cap_eff_hex": hex(int(adapter.container_facts["process_identity"]["cap_eff"], 16)),
                "memory_bytes": adapter.container_facts["memory_bytes"],
                "pids_limit": adapter.container_facts["pids_limit"],
            },
            "action": {
                "source": "SYNTHETIC_MODEL_OUTPUT_PARSED_BY_STAGE0A",
                "returncode": action_payload["returncode"],
                "timed_out": action_payload["timed_out"],
                "command_sha256": sha256_bytes(command_raw),
                "stdout_sha256": sha256_bytes(stdout_raw),
                "stderr_sha256": sha256_bytes(stderr_raw),
                "observation_sha256": sha256_bytes(observation_raw),
                "generation_request_count": capture_manifest["request_count"],
            },
            "verifier": {
                "status": bridge["status"], "phase": bridge["phase"],
                "reward": bridge["normalized_reward"], "raw_reward": bridge["raw_reward"],
                "reward_written": bridge["reward_written"],
                "reward_file_sha256": bridge["reward_file_sha256"],
                "reward_bridge_sha256": reward_bridge_sha256(bridge_raw),
                "frozen_test_sha256": bridge["test_sha256"],
                "test_count": junit["tests"], "execution_errors": junit["errors"],
                "skipped": junit["skipped"], "passed": junit["passed"],
                "failed": junit["failures"],
                "pytest_returncode": bridge["pytest_returncode"],
                "junit_sha256": pytest_files["verifier.junit.xml"],
                "stdout_sha256": pytest_files["verifier.stdout.txt"],
                "stderr_sha256": pytest_files["verifier.stderr.txt"],
                "adapter_result_sha256": bridge["adapter_result_sha256"],
            },
            "protocol_reference": {
                "schema": "TASK151_PRELIMINARY_2TASK_PROTOCOL_V1",
                "sha256": protocol_sha,
                "status": "FROZEN_NOT_EXECUTED", "planned_slots": 24,
                "executed_slots": 0,
            },
            "limitations": [
                "Synthetic inference client; no model weights or tokenizer were loaded.",
                "This engineering Canary is not an environment qualification Claim or model score.",
                "Task150 capture is unsigned; authenticated production provenance is pending.",
                "Task151 two-task preliminary slots were not executed.",
                "Task132's historical Reference was neither mounted nor executed.",
            ],
        }
        receipt = seal_receipt(receipt_payload)
        validate_receipt(receipt)
        result_path = run_root / "TASK152_CPU_DOCKER_CANARY_RESULT.json"
        _write_json_exclusive(result_path, receipt)
        return receipt
    except Exception as exc:
        for adapter in adapters:
            try:
                adapter.close()
            except Exception:
                pass
        # Raw traceback is retained only in this mode-restricted server run
        # directory; public receipts contain hashes and sanitized status only.
        raw_tb = traceback.format_exc().encode("utf-8")
        failure = {
            "schema": "TASK152_ENGINEERING_FAILURE_V1",
            "status": "ENGINEERING_CANARY_FAILED",
            "run_id": run_id,
            "exception_type": type(exc).__name__,
            "reason": str(exc),
            "traceback_sha256": sha256_bytes(raw_tb),
        }
        failure_path = run_root / "TASK152_ENGINEERING_FAILURE.json"
        if not failure_path.exists():
            _write_json_exclusive(failure_path, failure)
        traceback_path = run_root / "TASK152_PRIVATE_TRACEBACK.json"
        if not traceback_path.exists():
            _write_json_exclusive(traceback_path, {"traceback": raw_tb.decode("utf-8", errors="replace")})
            traceback_path.chmod(0o600)
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execution-commit", required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    args = parser.parse_args()
    try:
        receipt = run_canary(expected_commit=args.execution_commit, run_root=args.run_root)
    except Exception as exc:
        print(json.dumps({
            "schema": "TASK152_ENGINEERING_FAILURE_V1",
            "status": "ENGINEERING_CANARY_FAILED",
            "exception_type": type(exc).__name__,
            "reason": str(exc),
        }, sort_keys=True))
        return 1
    print(json.dumps(receipt, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
