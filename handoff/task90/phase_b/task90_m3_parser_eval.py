#!/usr/bin/env python3
"""One-shot Task90 parser-only evaluation adapter over frozen Task86 M3.

This is an isolated copy-integration wrapper: it imports the immutable Task86
M3 adapter and pinned N20 evaluator, redirects only Task90 evidence/output
paths, injects the Task90 parser into the exact environment module used by the
evaluator, and creates one new evaluation claim. It never trains or retries.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
import time
from pathlib import Path
from typing import Any


TASK90_ROOT = Path("/mnt/data/ywj/task90_parser_20261019")
TASK90_PHASE_A = TASK90_ROOT / "phase_a"
if str(TASK90_PHASE_A) not in sys.path:
    sys.path.insert(0, str(TASK90_PHASE_A))

TASK86_ADAPTER = Path(
    "/mnt/data/ywj/task86_sft_grpo_20261018/runtime/"
    "task86_m3_eval_bdf9c0f/task86_m3_eval.py"
)
TASK90_STATUS_ROOT = TASK90_ROOT / "status"
TASK90_RUN_ROOT = TASK90_ROOT / "runs/task90_m3_parser_fixeddev"
TASK90_PREFLIGHT = TASK90_STATUS_ROOT / "TASK90_PREFLIGHT.json"
TASK90_RESOURCE_PREFLIGHT = TASK90_STATUS_ROOT / "TASK90_RESOURCE_PREFLIGHT.json"
TASK90_RESOURCE_BEFORE_CLAIM = TASK90_STATUS_ROOT / "TASK90_RESOURCE_BEFORE_CLAIM.json"
TASK90_CLAIM = TASK90_STATUS_ROOT / "TASK90_EVAL_CLAIM.json"
TASK90_RECOVERY_LOG = TASK90_RUN_ROOT / "evidence/task90_parser_recoveries.jsonl"

EXPECTED_TASK90_HELPER_SHA256 = (
    "2664826d88831051f84f8f07ffef5cc49f382de623b728c9f8b34dee56430e86"
)
EXPECTED_STRICT_PARSER_SHA256 = (
    "416ff8d7d1c72aeac8a856c4024c22533889a0ff845bfd3ef7890a52ff47d7ce"
)
EXPECTED_M3_TREE_SHA256 = (
    "e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab"
)
EXPECTED_M3_CONFIG_SHA256 = (
    "a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8"
)
EXPECTED_TASK86_MANIFEST_SHA256 = (
    "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4"
)
TASK90_CONDITION = "TASK90_M3_FROZEN_M3_WITH_TASK90_PARSER_RECOVERY"
TASK90_SUMMARY_STATUS = "TASK90_M3_PARSER_EVAL_COMPLETE"
TASK90_EVALUATION_SCOPE = (
    "Task90 parser-only inference-system comparison on the repeatedly observed "
    "Task86 fixed 40-slot DEV; not blind or external generalization"
)


class Task90EvalError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def exclusive_json(path: Path, payload: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (
        json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return hashlib.sha256(raw).hexdigest()


def _append_recovery_event(event: dict[str, Any]) -> None:
    """Durably record a recovery before the environment executes its action."""
    if not TASK90_RECOVERY_LOG.parent.is_dir():
        raise Task90EvalError("Task90 recovery evidence directory is not ready")
    payload = {"event": "task90_parser_recovery", **dict(event)}
    raw = (json.dumps(payload, sort_keys=True, ensure_ascii=False) + "\n").encode(
        "utf-8"
    )
    fd = os.open(
        TASK90_RECOVERY_LOG,
        os.O_WRONLY | os.O_CREAT | os.O_APPEND,
        0o600,
    )
    try:
        with os.fdopen(fd, "ab", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    dir_fd = os.open(TASK90_RECOVERY_LOG.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def _load_task86_adapter():
    if sha256_file(TASK86_ADAPTER) != "3bf806123707dfa024b0fca030186ddcec835bf5b1d0f0437ee0ebeb2048125a":
        raise Task90EvalError("frozen Task86 M3 adapter hash changed")
    spec = importlib.util.spec_from_file_location(
        "task90_parent_task86_m3_adapter", TASK86_ADAPTER
    )
    if spec is None or spec.loader is None:
        raise Task90EvalError("cannot import frozen Task86 M3 adapter")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    # Keep all Task86 inputs and the evaluator/runtime intact; redirect only
    # Task90-owned evidence paths and the descriptive condition labels.
    module.STATUS_ROOT = TASK90_STATUS_ROOT
    module.RUN_ROOT = TASK90_RUN_ROOT
    module.PREFLIGHT_PATH = TASK90_PREFLIGHT
    module.RESOURCE_PREFLIGHT_PATH = TASK90_RESOURCE_PREFLIGHT
    module.RESOURCE_LAUNCH_PATH = TASK90_RESOURCE_BEFORE_CLAIM
    module.CLAIM_PATH = TASK90_CLAIM
    module.M3_CONDITION = TASK90_CONDITION
    module.M3_SUMMARY_STATUS = TASK90_SUMMARY_STATUS
    module.M3_EVAL_SCOPE = TASK90_EVALUATION_SCOPE

    original_collect = module.collect_gates

    def collect_gates(*, include_parameter_delta: bool):
        result = original_collect(include_parameter_delta=include_parameter_delta)
        preflight, resources, core, manifest, split, rows = result
        if preflight["evaluation_manifest_sha256"] != EXPECTED_TASK86_MANIFEST_SHA256:
            raise Task90EvalError("Task86 frozen 40-slot manifest hash changed")
        if preflight["model"]["tree_sha256"] != EXPECTED_M3_TREE_SHA256:
            raise Task90EvalError("frozen M3 tree hash differs from Task90 binding")
        if preflight["model"]["config_sha256"] != EXPECTED_M3_CONFIG_SHA256:
            raise Task90EvalError("frozen M3 config hash differs from Task90 binding")
        preflight["task90_adapter_sha256"] = sha256_file(Path(__file__).resolve())
        preflight["task90_parser_binding"] = _install_and_verify_parser(core)
        return preflight, resources, core, manifest, split, rows

    module.collect_gates = collect_gates
    return module


def _install_and_verify_parser(core) -> dict[str, Any]:
    import terminal_rlsd.termigen_skyrl_env as env_module
    from task90_action_parser import (
        RULE_ID,
        TRAIN_VALID_COMMAND_HEADS_SHA256,
        install_task90_parser,
    )

    env_path = Path(env_module.__file__).resolve(strict=True)
    env_sha = sha256_file(env_path)
    if env_sha != EXPECTED_STRICT_PARSER_SHA256:
        raise Task90EvalError("strict parser runtime source hash changed")
    helper_path = Path(sys.modules["task90_action_parser"].__file__).resolve(strict=True)
    helper_sha = sha256_file(helper_path)
    if helper_sha != EXPECTED_TASK90_HELPER_SHA256:
        raise Task90EvalError("Task90 parser helper source hash changed")

    strict_parser = env_module.extract_terminal_action
    if getattr(strict_parser, "__name__", "") == "task90_parser_wrapper":
        raise Task90EvalError("Task90 parser was already installed in this process")
    install_task90_parser(env_module, on_recovery=_append_recovery_event)
    wrapper = env_module.extract_terminal_action

    adapter = __import__("n20_termigen_adapter", fromlist=["N20TermiGenSkyRLEnv"])
    env_class = adapter.N20TermiGenSkyRLEnv
    base_class = env_module.TermiGenSkyRLEnv
    if base_class not in env_class.__mro__:
        raise Task90EvalError("evaluator N20 environment does not inherit frozen TermiGen class")
    if env_class.step.__globals__ is not env_module.__dict__:
        raise Task90EvalError("evaluator environment step uses a different parser module globals")
    if env_class.step.__globals__.get("extract_terminal_action") is not wrapper:
        raise Task90EvalError("Task90 parser is not the parser used by evaluator environment step")
    if core is None or not callable(getattr(core, "run_base", None)):
        raise Task90EvalError("pinned N20 evaluator core is not the active evaluator")

    return {
        "status": "TASK90_PARSER_INJECTED_IN_PINNED_EVALUATOR_ENV",
        "rule_id": RULE_ID,
        "allowlist_sha256": TRAIN_VALID_COMMAND_HEADS_SHA256,
        "helper_path": str(helper_path),
        "helper_sha256": helper_sha,
        "strict_parser_module_path": str(env_path),
        "strict_parser_module_sha256": env_sha,
        "strict_parser_callable_preserved": callable(strict_parser),
        "n20_environment_module_path": str(Path(adapter.__file__).resolve()),
        "n20_environment_module_sha256": sha256_file(Path(adapter.__file__).resolve()),
        "n20_env_class": f"{env_class.__module__}.{env_class.__qualname__}",
        "step_globals_are_strict_parser_module": env_class.step.__globals__ is env_module.__dict__,
        "step_uses_task90_parser": env_class.step.__globals__["extract_terminal_action"] is wrapper,
        "pinned_core_path": str(Path(core.__file__).resolve()),
        "pinned_core_sha256": sha256_file(Path(core.__file__).resolve()),
    }


def _load_parent_and_apply_task90_paths():
    parent = _load_task86_adapter()
    if parent.RUN_ROOT.exists() or parent.RUN_ROOT.is_symlink():
        raise Task90EvalError("Task90 run root exists; no resume or overwrite")
    if parent.CLAIM_PATH.exists() or parent.CLAIM_PATH.is_symlink():
        raise Task90EvalError("Task90 claim exists; one-shot is consumed")
    return parent


def mode_preflight() -> None:
    parent = _load_parent_and_apply_task90_paths()
    parent.mode_preflight()
    recorded = json.loads(TASK90_PREFLIGHT.read_text(encoding="utf-8"))
    if recorded.get("status") != "TASK86_M3_EVAL_PREFLIGHT_PASS_NO_MODEL_CALL":
        raise Task90EvalError("parent model-free validation did not pass")
    if recorded.get("task90_parser_binding", {}).get("status") != "TASK90_PARSER_INJECTED_IN_PINNED_EVALUATOR_ENV":
        raise Task90EvalError("Task90 parser/evaluator binding evidence is absent")
    if recorded.get("task90_adapter_sha256") != sha256_file(Path(__file__).resolve()):
        raise Task90EvalError("Task90 adapter preflight hash mismatch")
    if recorded.get("cuda_initialized") is not False:
        raise Task90EvalError("model-free preflight unexpectedly initialized CUDA")
    if TASK90_CLAIM.exists() or TASK90_RUN_ROOT.exists():
        raise Task90EvalError("preflight unexpectedly created a claim or run root")
    print(json.dumps({
        "status": "TASK90_PRECLAIM_PREFLIGHT_PASS_NO_MODEL_CALL",
        "preflight_sha256": sha256_file(TASK90_PREFLIGHT),
        "adapter_sha256": recorded["task90_adapter_sha256"],
        "parser_binding": recorded["task90_parser_binding"],
        "evaluation_manifest_sha256": recorded["evaluation_manifest_sha256"],
        "m3_tree_sha256": recorded["model"]["tree_sha256"],
        "model_calls": 0,
        "claim": "ABSENT",
        "run_root": "ABSENT",
    }, sort_keys=True, indent=2), flush=True)


def _static_preflight(preflight: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in preflight.items()
        if key not in {
            "created_unix",
            "free_bytes",
            "resource_snapshot",
            "resource_snapshot_sha256",
            "resource_snapshot_file_sha256",
            "preflight_sha256",
            "evaluator_script_sha256",
        }
    }


def mode_launch() -> None:
    parent = _load_parent_and_apply_task90_paths()
    parent._ensure_fresh_paths(require_preflight=True)
    recorded = json.loads(TASK90_PREFLIGHT.read_text(encoding="utf-8"))
    saved_resource = json.loads(TASK90_RESOURCE_PREFLIGHT.read_text(encoding="utf-8"))
    fresh, resources, core, manifest, split, rows = parent.collect_gates(
        include_parameter_delta=False
    )

    # Reuse the already attested CPU tensor-delta calculation only after every
    # immutable source/model/manifest/runtime/parser binding has been rechecked.
    fresh["model"]["parameter_delta_bf16"] = recorded["model"]["parameter_delta_bf16"]
    fresh["resource_snapshot_sha256"] = recorded["resource_snapshot_sha256"]
    fresh["resource_snapshot_file_sha256"] = recorded["resource_snapshot_file_sha256"]
    fresh["free_bytes"] = recorded["free_bytes"]
    fresh["evaluator_script_sha256"] = parent.EXPECTED_EVAL_HARNESS_SHA256
    fresh["preflight_sha256"] = recorded["preflight_sha256"]
    if _static_preflight(fresh) != _static_preflight(recorded):
        raise Task90EvalError("fresh model/parser/runtime/manifest identity differs from sealed preflight")
    if canonical_sha(saved_resource) != recorded["resource_snapshot_sha256"]:
        raise Task90EvalError("stored Task90 resource preflight checksum is invalid")
    if resources["disk_free_bytes"] < parent.DISK_RESERVATION_BYTES + parent.DISK_GUARD_BYTES:
        raise Task90EvalError("fresh Task90 disk reservation plus guard failed")

    entries = manifest["entries"]
    heldout_rows = {task: rows[task] for task in split["heldout_eval_task_ids"]}
    runtime = fresh["runtime"]
    model_identity = {
        "path": str(parent.M3_ROOT),
        "tree_sha256": fresh["model"]["tree_sha256"],
        "config_sha256": fresh["model"]["config_sha256"],
        "parent_task86_updates": 22,
        "parent_training_evidence": {
            "m2_tree_sha256": "2e27af6f7052456061d120b645ce739d69bbc70b14e247fc8cdcae9efd1d11a6",
            "m2_sft_merge_receipt_sha256": "1d1a28292a736f9fde768de9128af2d6a0cfee236e9aa68033353c7376270e00",
            "grpo_run_root": str(parent.TRAIN_ROOT),
            "grpo_claim_sha256": fresh["training_evidence"]["claim_sha256"],
            "grpo_execution_plan_sha256": fresh["training_evidence"]["execution_plan_sha256"],
            "grpo_optimizer_updates": 5,
            "grpo_rollouts": 80,
            "grpo_accounting_sha256": fresh["training_evidence"]["accounting_sha256"],
            "grpo_trainer_stderr_sha256": fresh["training_evidence"]["trainer_stderr_sha256"],
            "m3_parameter_delta_after_bfloat16_cast": fresh["model"]["parameter_delta_bf16"],
        },
    }
    preflight_for_core = dict(recorded)
    preflight_for_core["free_bytes"] = resources["disk_free_bytes"]
    preflight_for_core["evaluator_script_sha256"] = parent.EXPECTED_EVAL_HARNESS_SHA256

    core.MODEL = parent.M3_ROOT
    core.RUN_DIR = TASK90_RUN_ROOT
    core.PREFLIGHT_PATH = TASK90_PREFLIGHT
    core.CONDITION = TASK90_CONDITION
    core.SUMMARY_STATUS = TASK90_SUMMARY_STATUS
    core.EVALUATION_SCOPE = TASK90_EVALUATION_SCOPE
    core.PARENT_TRAINING_UPDATES = 22
    core.CHECKPOINT_TREE_SHA256 = model_identity["tree_sha256"]
    core.PARENT_TRAINING_EVIDENCE = model_identity["parent_training_evidence"]
    core.EXPECTED_MANIFEST_SHA256 = EXPECTED_TASK86_MANIFEST_SHA256
    core.EXPECTED_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
    core.EXPECTED_MODEL_CONFIG_SHA256 = model_identity["config_sha256"]
    core.DISK_GUARD_BYTES = parent.DISK_GUARD_BYTES
    core.VLLM_HF_OVERRIDES = parent.M3_VLLM_HF_OVERRIDES
    core.EVALUATION_RUNTIME_EVIDENCE = {
        "task90_adapter_sha256": sha256_file(Path(__file__).resolve()),
        "task90_parser_binding": fresh["task90_parser_binding"],
        "task86_m3_adapter_sha256": parent.sha256_file(Path(parent.__file__).resolve()),
        "task86_frozen_manifest_sha256": EXPECTED_TASK86_MANIFEST_SHA256,
        "pinned_n20_evaluator_core_sha256": parent.EXPECTED_N20_EVAL_CORE_SHA256,
        "runtime": runtime,
        "resource_snapshot_before_claim_sha256": canonical_sha(resources),
        "vllm_hf_overrides": parent.M3_VLLM_HF_OVERRIDES,
    }
    core.MAX_INPUT_TOKENS = 36_608
    core.MAX_GENERATE_TOKENS_PER_TURN = 4_096
    core.MAX_TURNS = 8
    core.MAX_OUTPUT_CHARS = 20_000
    core.MODEL_CALL_CEILING = 320

    if TASK90_STATUS_ROOT.is_symlink() or TASK90_RUN_ROOT.parent.is_symlink():
        raise Task90EvalError("Task90 output roots must not be symlinks")
    if TASK90_RUN_ROOT.exists() or TASK90_RUN_ROOT.is_symlink():
        raise Task90EvalError("Task90 run root already exists; no resume or retry")
    if not TASK90_PREFLIGHT.is_file() or sha256_file(TASK90_PREFLIGHT) != sha256_file(parent.PREFLIGHT_PATH):
        raise Task90EvalError("Task90 durable preflight changed immediately before claim")

    resource_file_sha = exclusive_json(TASK90_RESOURCE_BEFORE_CLAIM, resources)
    claim = {
        "status": "TASK90_EVAL_CLAIM_CONSUMED",
        "condition": TASK90_CONDITION,
        "authorization": "Task90 conditional one-shot inference/evaluation authorization in Back2p/RLSD-Terminal Issue #5; frozen M3 and Task86 40-slot DEV only",
        "evaluation_manifest_sha256": EXPECTED_TASK86_MANIFEST_SHA256,
        "preflight_sha256": sha256_file(TASK90_PREFLIGHT),
        "task90_adapter_sha256": sha256_file(Path(__file__).resolve()),
        "task90_parser_helper_sha256": EXPECTED_TASK90_HELPER_SHA256,
        "strict_parser_module_sha256": EXPECTED_STRICT_PARSER_SHA256,
        "task86_m3_adapter_sha256": parent.sha256_file(Path(parent.__file__).resolve()),
        "evaluator_harness_sha256": parent.EXPECTED_EVAL_HARNESS_SHA256,
        "evaluator_core_sha256": parent.EXPECTED_N20_EVAL_CORE_SHA256,
        "model": model_identity,
        "resource_snapshot_sha256": canonical_sha(resources),
        "resource_snapshot_file_sha256": resource_file_sha,
        "trajectory_target": 40,
        "max_generation_requests": 320,
        "max_turns_per_slot": 8,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "no_retry_or_resume": True,
        "consumed_unix": time.time(),
    }
    claim_sha = hashlib.sha256(
        (json.dumps(claim, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    ).hexdigest()
    core.EVALUATION_RUNTIME_EVIDENCE["claim_sha256"] = claim_sha
    actual_claim_sha = exclusive_json(TASK90_CLAIM, claim)
    if actual_claim_sha != claim_sha:
        raise Task90EvalError("durable Task90 claim hash mismatch; claim remains consumed, do not retry")

    # Claim is the final durable action before entering the frozen evaluator.
    core.run_base(manifest, entries, heldout_rows, preflight_for_core)
    summary = json.loads((TASK90_RUN_ROOT / "summary.json").read_text(encoding="utf-8"))
    if summary.get("status") != TASK90_SUMMARY_STATUS or summary.get("completed_trajectories") != 40:
        raise Task90EvalError("Task90 one-shot did not produce exactly 40 completed trajectories")
    if int(summary.get("model_calls", -1)) > 320:
        raise Task90EvalError("Task90 exceeded the 320 generation-request ceiling")
    print(json.dumps({
        "status": summary["status"],
        "completed_trajectories": summary["completed_trajectories"],
        "success_count": summary.get("success_count"),
        "success_rate": summary.get("success_rate"),
        "model_calls": summary.get("model_calls"),
        "parser_failures": summary.get("parser_failure_count"),
        "timeouts": summary.get("timeout_count"),
        "claim_sha256": claim_sha,
    }, sort_keys=True, indent=2), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("preflight", "launch"), required=True)
    args = parser.parse_args()
    if args.mode == "preflight":
        mode_preflight()
    else:
        mode_launch()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({
            "status": "TASK90_FAIL_CLOSED",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "claim_exists": TASK90_CLAIM.exists(),
        }, sort_keys=True), file=sys.stderr, flush=True)
        raise
