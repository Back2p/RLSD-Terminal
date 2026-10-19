#!/usr/bin/env python3
"""Task96 one-shot Hindsight-only fixed DEV40 adapter.

This adapter reuses the frozen Task86/N20 evaluator implementation and the
previously audited Task86 M3 gate helpers. It never trains or retries. The
model-free preflight executes the real ``core.run_base`` up to its first vLLM
model-import boundary, with positive and negative disk-guard controls.
"""

from __future__ import annotations

import argparse
import builtins
import hashlib
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


TASK96_ROOT = Path("/mnt/data/ywj/task96_hindsight_20261019_v1")
TASK96_BUNDLE = Path("/mnt/data/ywj/task96_hindsight_20261019_bundle_v1")
TASK86_ROOT = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
MODEL_ROOT = TASK96_ROOT / "exports/global_step_6/policy"
EVAL_ROOT = TASK96_ROOT / "eval40_hindsight_v1"
STATUS_ROOT = EVAL_ROOT / "status"
RUN_ROOT = EVAL_ROOT / "run"
PREFLIGHT_PATH = STATUS_ROOT / "TASK96_H_PREFLIGHT.json"
RESOURCE_PREFLIGHT_PATH = STATUS_ROOT / "TASK96_H_RESOURCE_PREFLIGHT.json"
CORE_GATE_PATH = STATUS_ROOT / "TASK96_H_CORE_RUN_BASE_GATE.json"
READY_PATH = STATUS_ROOT / "READY_TO_EVALUATE.json"
RESOURCE_LAUNCH_PATH = STATUS_ROOT / "TASK96_H_RESOURCE_BEFORE_CLAIM.json"
CLAIM_PATH = STATUS_ROOT / "TASK96_H_FIXED40_EVAL_CLAIM.json"

TASK86_M3_ADAPTER = TASK86_ROOT / "runtime/task86_m3_eval_bdf9c0f/task86_m3_eval.py"
EXPECTED_TASK86_M3_ADAPTER_SHA256 = "3bf806123707dfa024b0fca030186ddcec835bf5b1d0f0437ee0ebeb2048125a"
EXPECTED_TASK86_HARNESS_SHA256 = "3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4"
EXPECTED_N20_CORE_SHA256 = "bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272"
EXPECTED_MANIFEST_SHA256 = "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4"
EXPECTED_TASK96_PLAN_CANONICAL_SHA256 = "193f51f71861c98dac8f0756ca067b187c1d282c312adee2580effca68da79ff"
EXPECTED_TASK96_PLAN_FILE_SHA256 = "d4a661f25d38cd090f0e641998170abcbca05874ec4e3c2859ee23fc2c367cd5"
EXPECTED_TASK96_CONFIG_SHA256 = "7275fa7b0e046eef7bb1d8e14a1efebebb8585b64bd63bd74d0156356262d685"
EXPECTED_TRAIN_AUTH_SHA256 = "f94acb15ec9506dd1580ea5db3abe69350e07493d3b533311a4e2afb32ac5d90"
EXPECTED_M2_TREE_SHA256 = "2e27af6f7052456061d120b645ce739d69bbc70b14e247fc8cdcae9efd1d11a6"
EXPECTED_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
CONDITION = "TASK96_HINDSIGHT_M2_SEED17_U5_FIXED_DEV40"
SUMMARY_STATUS = "TASK96_H_HINDSIGHT_EVAL_COMPLETE"
EVAL_SCOPE = "TASK86_FROZEN_40_SLOT_DEV_IN_POOL_PRELIMINARY_NOT_BLIND_OR_GENERALIZATION"
TRAJECTORIES = 40
MAX_MODEL_CALLS = 320
DISK_RESERVATION_BYTES = 128 * 1024**3
DISK_GUARD_BYTES = 64 * 1024**3
RAM_MIN_BYTES = 128 * 1024**3
VLLM_HF_OVERRIDES = {"architectures": ["Qwen3ForCausalLM"]}


class Task96EvalError(RuntimeError):
    pass


class _ReachedPreModelBoundary(Exception):
    pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def write_exclusive_json(module: Any, path: Path, payload: dict[str, Any]) -> str:
    return module.exclusive_json(path, payload)


def _load_task86_adapter():
    if sha256_file(TASK86_M3_ADAPTER) != EXPECTED_TASK86_M3_ADAPTER_SHA256:
        raise Task96EvalError("pinned Task86 M3 gate adapter changed")
    spec = importlib.util.spec_from_file_location("task96_pinned_task86_m3_eval_helpers", TASK86_M3_ADAPTER)
    if spec is None or spec.loader is None:
        raise Task96EvalError("cannot import the pinned Task86 M3 gate adapter")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    module.TRAIN_ROOT = TASK96_ROOT
    module.TRAIN_BUNDLE = TASK96_BUNDLE
    module.M3_ROOT = MODEL_ROOT
    module.STATUS_ROOT = STATUS_ROOT
    module.RUN_ROOT = RUN_ROOT
    module.PREFLIGHT_PATH = PREFLIGHT_PATH
    module.RESOURCE_PREFLIGHT_PATH = RESOURCE_PREFLIGHT_PATH
    module.RESOURCE_LAUNCH_PATH = RESOURCE_LAUNCH_PATH
    module.CLAIM_PATH = CLAIM_PATH
    module.M3_CONDITION = CONDITION
    module.M3_SUMMARY_STATUS = SUMMARY_STATUS
    module.M3_EVAL_SCOPE = EVAL_SCOPE
    module.MAX_TRAJECTORIES = TRAJECTORIES
    module.MAX_MODEL_CALLS = MAX_MODEL_CALLS
    module.DISK_RESERVATION_BYTES = DISK_RESERVATION_BYTES
    module.DISK_GUARD_BYTES = DISK_GUARD_BYTES
    module.RAM_MIN_BYTES = RAM_MIN_BYTES
    module.M3_VLLM_HF_OVERRIDES = VLLM_HF_OVERRIDES
    module._verify_training = lambda harness: _verify_task96_training(module, harness)
    return module


def _verify_task96_training(module: Any, harness: Any) -> dict[str, Any]:
    claim_path = TASK96_ROOT / "TASK96_H_TRAIN_CLAIM.json"
    boot_path = TASK96_ROOT / "WORKER_BOOT.json"
    exit_path = TASK96_ROOT / "WORKER_EXIT.json"
    intent_path = TASK96_ROOT / "DISPATCH_INTENT.json"
    accounting_path = TASK96_ROOT / "metrics/accounting.jsonl"
    provenance_path = TASK96_ROOT / "metrics/provenance.jsonl"
    stderr_path = TASK96_ROOT / "logs/trainer.stderr.log"
    plan_path = TASK96_BUNDLE / "execution_plan.json"
    resolved_path = TASK96_BUNDLE / "resolved_grpo.json"
    required = (claim_path, boot_path, exit_path, intent_path, accounting_path,
                provenance_path, stderr_path, plan_path, resolved_path)
    if not all(path.is_file() and not path.is_symlink() for path in required):
        raise Task96EvalError("Task96 immutable training evidence is incomplete")

    claim, boot, exit_record, intent, plan, resolved = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in (claim_path, boot_path, exit_path, intent_path, plan_path, resolved_path)
    ]
    if sha256_file(plan_path) != EXPECTED_TASK96_PLAN_FILE_SHA256:
        raise Task96EvalError("Task96 execution-plan file SHA256 mismatch")
    if sha256_file(resolved_path) != EXPECTED_TASK96_CONFIG_SHA256:
        raise Task96EvalError("Task96 resolved config SHA256 mismatch")
    plan_sha = module.validate_execution_plan_bindings(
        plan,
        [claim.get("execution_plan_sha256"), boot.get("execution_plan_sha256"),
         exit_record.get("execution_plan_sha256")],
    )
    if plan_sha != EXPECTED_TASK96_PLAN_CANONICAL_SHA256:
        raise Task96EvalError("Task96 canonical execution-plan binding mismatch")
    if intent.get("execution_plan_sha256") != plan_sha:
        raise Task96EvalError("Task96 dispatch intent does not bind the verified execution plan")
    if claim.get("status") != "CLAIM_CONSUMED" or claim.get("authorization_sha256") != EXPECTED_TRAIN_AUTH_SHA256:
        raise Task96EvalError("Task96 training claim is not the authorized consumed claim")
    if exit_record.get("status") != "TRAINER_MAIN_RETURNED" or exit_record.get("terminal") is not True:
        raise Task96EvalError("Task96 trainer did not return terminally")
    if boot.get("pid") != exit_record.get("pid") or boot.get("terminal") is not False:
        raise Task96EvalError("Task96 worker boot/exit process identity mismatch")
    if intent.get("terminal") is not False or intent.get("model_calls_before_dispatch") != 0:
        raise Task96EvalError("Task96 dispatch intent is malformed")

    trainer = resolved.get("trainer", {})
    if trainer.get("seed") != 17 or trainer.get("policy", {}).get("model", {}).get("path") != str(TASK86_ROOT / "models/m2_terminal_sft_recovery03"):
        raise Task96EvalError("Task96 initialization model or seed differs from frozen plan")
    if resolved.get("turn_credit", {}).get("condition") != "hindsight" or trainer.get("turn_credit", {}).get("condition") != "hindsight":
        raise Task96EvalError("resolved Task96 top-level/nested method is not Hindsight")
    if int(trainer.get("turn_credit", {}).get("save_final_export", 0)) != 1:
        raise Task96EvalError("Task96 final export setting differs from the completed run plan")

    records = [json.loads(line) for line in accounting_path.read_text().splitlines() if line.strip()]
    event_counts: dict[str, int] = {}
    for row in records:
        event = row.get("event")
        event_counts[event] = event_counts.get(event, 0) + 1
    batches = [r for r in records if r.get("event") == "rollout_batch_completed"]
    rollouts = [r for r in records if r.get("event") == "target_model_reward_rollout_completed"]
    requests = [r for r in records if r.get("event") == "target_model_generation_request_attempt"]
    gates = [r for r in records if r.get("event") == "task95_hindsight_pre_optimizer_gate_passed"]
    if len(batches) != 5 or len(rollouts) != 80 or len(requests) != 409 or len(gates) != 5:
        raise Task96EvalError(f"Task96 training counts mismatch: batches={len(batches)}, rollouts={len(rollouts)}, requests={len(requests)}, gates={len(gates)}")
    if any(r.get("condition") != "hindsight" or int(r.get("target_model_reward_rollouts", 0)) != 16 or int(r.get("critic_model_call_attempts", 0)) != 16 for r in batches):
        raise Task96EvalError("Task96 batch accounting does not show 16 Hindsight rollouts and critic calls per update")
    if sum(int(r.get("target_model_reward_rollouts", 0)) for r in batches) != 80 or sum(int(r.get("critic_model_call_attempts", 0)) for r in batches) != 80:
        raise Task96EvalError("Task96 cumulative rollout or Critic-call accounting mismatch")
    if event_counts.get("hindsight_critic_output_before_parse") != 80 or event_counts.get("hindsight_critic_parse_completed") != 80:
        raise Task96EvalError("Task96 does not have 80 Critic output/parse records")

    rollout_ids: list[str] = []
    for expected_step, gate in enumerate(gates, start=1):
        diagnostics = gate.get("turn_credit_diagnostics") or {}
        if gate.get("global_step") != expected_step or gate.get("condition") != "hindsight":
            raise Task96EvalError("Task96 pre-optimizer gate steps/condition are not canonical")
        if gate.get("critic_valid_rows") != 16 or gate.get("critic_fallback_count") != 0 or gate.get("errors"):
            raise Task96EvalError(f"Task96 Hindsight gate {expected_step} has invalid Critic/fallback evidence")
        if diagnostics.get("condition") != "hindsight" or diagnostics.get("critic_fallback_count") != 0:
            raise Task96EvalError(f"Task96 Hindsight diagnostics {expected_step} are inconsistent")
        if diagnostics.get("nontrivial_turn_variation") is not True or diagnostics.get("all_advantages_zero") is not False or diagnostics.get("action_span_ownership_pass") is not True:
            raise Task96EvalError(f"Task96 Hindsight gate {expected_step} lacks nontrivial, action-owned credit")
        ids = gate.get("rollout_ids") or []
        if len(ids) != 16:
            raise Task96EvalError(f"Task96 Hindsight gate {expected_step} does not bind 16 rollout IDs")
        rollout_ids.extend(str(item) for item in ids)
    if len(set(rollout_ids)) != 80:
        raise Task96EvalError("Task96 rollout IDs are not 80 unique identities")

    provenance = [json.loads(line) for line in provenance_path.read_text().splitlines() if line.strip()]
    if len(provenance) != 5 or [r.get("global_step") for r in provenance] != [1, 2, 3, 4, 5]:
        raise Task96EvalError("Task96 provenance does not contain five ordered steps")
    if any((r.get("diagnostics") or {}).get("condition") != "hindsight" for r in provenance):
        raise Task96EvalError("Task96 provenance contains a non-Hindsight batch")

    text = stderr_path.read_text(errors="replace")
    steps = [int(v) for v in re.findall(r"'trainer/global_step':\s*(\d+)", text)]
    update_metrics = [float(v) for v in re.findall(r"'policy/policy_update_steps':\s*'([0-9.]+)'", text)]
    grad_metrics = [float(v) for v in re.findall(r"'policy/raw_grad_norm':\s*'([0-9.eE+-]+)'", text)]
    kl_metrics = [float(v) for v in re.findall(r"'policy/policy_kl':\s*'([0-9.eE+-]+)'", text)]
    if steps != [1, 2, 3, 4, 5] or update_metrics != [1.0] * 5 or len(grad_metrics) != 5 or len(kl_metrics) != 5:
        raise Task96EvalError(f"Task96 trainer update evidence mismatch: steps={steps}, update_metrics={update_metrics}")
    if not all(math.isfinite(v) for v in grad_metrics + kl_metrics):
        raise Task96EvalError("Task96 trainer diagnostics include non-finite values")
    if "Training done!" not in text or "Successfully saved model weights." not in text:
        raise Task96EvalError("Task96 trainer completion/export-success records are missing")

    exports = list((TASK96_ROOT / "exports").rglob("model.safetensors.index.json"))
    expected_export = MODEL_ROOT / "model.safetensors.index.json"
    if exports != [expected_export]:
        raise Task96EvalError(f"Task96 export inventory is not final-only: {exports}")
    checkpoint_root = TASK96_ROOT / "checkpoints"
    if checkpoint_root.exists() and any(checkpoint_root.rglob("*")):
        raise Task96EvalError("unexpected Task96 intermediate checkpoint files exist")

    return {
        "status": "TASK96_HINDSIGHT_5_OF_5_GLOBAL_UPDATES_80_OF_80_FRESH_ROLLOUTS",
        "execution_plan_canonical_sha256": plan_sha,
        "execution_plan_file_sha256": sha256_file(plan_path),
        "resolved_config_sha256": sha256_file(resolved_path),
        "training_claim_sha256": sha256_file(claim_path),
        "worker_boot_sha256": sha256_file(boot_path),
        "worker_exit_sha256": sha256_file(exit_path),
        "accounting_sha256": sha256_file(accounting_path),
        "provenance_sha256": sha256_file(provenance_path),
        "trainer_stderr_sha256": sha256_file(stderr_path),
        "updates": steps,
        "policy_update_steps_metric": update_metrics,
        "raw_grad_norm": grad_metrics,
        "policy_kl": kl_metrics,
        "training_rollouts": len(rollouts),
        "target_generation_request_attempts": len(requests),
        "critic_valid_parse_records": 80,
        "critic_fallbacks": 0,
        "pre_optimizer_hindsight_gates": len(gates),
        "distinct_rollout_ids": len(set(rollout_ids)),
        "teacher_forwards": 0,
        "note": "Five trainer global updates and policy_update_steps metrics are evidenced; low-level optimizer.step invocation count was not independently instrumented. Gate event literal retains legacy task95 name but records Task96 Hindsight payloads.",
    }


def _customize_preflight(module: Any, preflight: dict[str, Any]) -> dict[str, Any]:
    result = dict(preflight)
    result["status"] = "TASK96_H_FIXED40_PREFLIGHT_PASS_NO_MODEL_CALL"
    result["condition"] = CONDITION
    result["evaluation_scope"] = EVAL_SCOPE
    result.pop("m3_adapter_sha256", None)
    result["task86_m3_gate_template_sha256"] = EXPECTED_TASK86_M3_ADAPTER_SHA256
    result["task96_eval_adapter_sha256"] = sha256_file(Path(__file__).resolve())
    result["evaluator_script_sha256"] = EXPECTED_N20_CORE_SHA256
    result["trajectory_count"] = TRAJECTORIES
    result["maximum_model_calls"] = MAX_MODEL_CALLS
    result["optimizer_updates"] = 0
    result["critic_calls"] = 0
    result["teacher_forwards"] = 0
    result["blind_evaluations"] = 0
    return result


def _probe_production_python_gpu_visibility() -> dict[str, Any]:
    probe_code = (
        "import json,os,sys,torch; "
        "print(json.dumps({'python':sys.executable,'cuda_visible_devices':os.environ.get('CUDA_VISIBLE_DEVICES','<unset>'),"
        "'cuda_available':torch.cuda.is_available(),'device_count':torch.cuda.device_count(),"
        "'cuda_initialized':torch.cuda.is_initialized()}))"
    )
    completed = subprocess.run(
        [sys.executable, "-c", probe_code], capture_output=True, text=True,
        timeout=30, check=False, env=os.environ.copy(),
    )
    if completed.returncode != 0:
        raise Task96EvalError(f"production Python GPU visibility probe failed: {completed.stderr[-2000:]}")
    try:
        result = json.loads(completed.stdout.strip().splitlines()[-1])
    except Exception as exc:
        raise Task96EvalError("production Python GPU visibility probe returned invalid JSON") from exc
    visible = result.get("cuda_visible_devices")
    if visible == "" or result.get("cuda_available") is not True or int(result.get("device_count", 0)) < 4:
        raise Task96EvalError(f"evaluator Python cannot see the required four GPUs: {result}")
    if result.get("cuda_initialized") is not False:
        raise Task96EvalError(f"model-free visibility probe unexpectedly initialized CUDA: {result}")
    return result


def _configure_core(module: Any, core: Any, preflight: dict[str, Any], resources: dict[str, Any]) -> dict[str, Any]:
    training = preflight["training_evidence"]
    model = preflight["model"]
    parent_evidence = {
        "initial_model_tree_sha256": EXPECTED_M2_TREE_SHA256,
        "task96_training_root": str(TASK96_ROOT),
        "task96_training_claim_sha256": training["training_claim_sha256"],
        "task96_execution_plan_sha256": training["execution_plan_canonical_sha256"],
        "task96_accounting_sha256": training["accounting_sha256"],
        "task96_provenance_sha256": training["provenance_sha256"],
        "task96_trainer_stderr_sha256": training["trainer_stderr_sha256"],
        "task96_hindsight_gate_count": training["pre_optimizer_hindsight_gates"],
        "task96_training_rollouts": training["training_rollouts"],
        "task96_training_global_updates": training["updates"],
        "model_parameter_delta_after_bfloat16_cast": model["parameter_delta_bf16"],
    }
    core.MODEL = MODEL_ROOT
    core.RUN_DIR = RUN_ROOT
    core.PREFLIGHT_PATH = PREFLIGHT_PATH
    core.CONDITION = CONDITION
    core.SUMMARY_STATUS = SUMMARY_STATUS
    core.EVALUATION_SCOPE = EVAL_SCOPE
    core.PARENT_TRAINING_UPDATES = 5
    core.CHECKPOINT_TREE_SHA256 = model["tree_sha256"]
    core.PARENT_TRAINING_EVIDENCE = parent_evidence
    core.EXPECTED_MANIFEST_SHA256 = EXPECTED_MANIFEST_SHA256
    core.EXPECTED_PARQUET_SHA256 = EXPECTED_PARQUET_SHA256
    core.EXPECTED_MODEL_CONFIG_SHA256 = model["config_sha256"]
    core.DISK_GUARD_BYTES = DISK_GUARD_BYTES
    core.VLLM_HF_OVERRIDES = VLLM_HF_OVERRIDES
    core.EVALUATION_RUNTIME_EVIDENCE = {
        "task96_eval_adapter_sha256": sha256_file(Path(__file__).resolve()),
        "task86_m3_gate_template_sha256": EXPECTED_TASK86_M3_ADAPTER_SHA256,
        "task86_frozen_manifest_sha256": EXPECTED_MANIFEST_SHA256,
        "pinned_n20_evaluator_core_sha256": EXPECTED_N20_CORE_SHA256,
        "runtime": preflight["runtime"],
        "resource_snapshot_before_claim_sha256": canonical_sha(resources),
        "vllm_hf_overrides": VLLM_HF_OVERRIDES,
    }
    core.MAX_INPUT_TOKENS = 36_608
    core.MAX_GENERATE_TOKENS_PER_TURN = 4_096
    core.MAX_TURNS = 8
    core.MAX_OUTPUT_CHARS = 20_000
    core.MODEL_CALL_CEILING = MAX_MODEL_CALLS
    return parent_evidence


def _assert_fresh_paths() -> None:
    if EVAL_ROOT.is_symlink() or STATUS_ROOT.is_symlink() or RUN_ROOT.is_symlink():
        raise Task96EvalError("Task96 eval path must not traverse a symlink")
    if RUN_ROOT.exists() or CLAIM_PATH.exists() or CLAIM_PATH.is_symlink():
        raise Task96EvalError("Task96 eval output or claim already exists; no retry/resume")


def _dry_run_real_core(module: Any, core: Any, preflight: dict[str, Any], manifest: dict[str, Any], split: dict[str, Any], rows: dict[str, Any]) -> dict[str, Any]:
    _configure_core(module, core, preflight, preflight["resource_snapshot"])
    entries = manifest["entries"]
    heldout_rows = {task: rows[task] for task in split["heldout_eval_task_ids"]}
    original_import = builtins.__import__
    observed = {"vllm_llm_import_attempts": 0}

    def blocked_vllm_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "vllm" and "LLM" in tuple(fromlist or ()):
            observed["vllm_llm_import_attempts"] += 1
            raise _ReachedPreModelBoundary("stopped before importing/creating the evaluator model")
        return original_import(name, globals, locals, fromlist, level)

    negative = dict(preflight)
    negative["free_bytes"] = DISK_GUARD_BYTES - 1
    negative_rejected = False
    builtins.__import__ = blocked_vllm_import
    try:
        try:
            core.run_base(manifest, entries, heldout_rows, negative)
        except RuntimeError as exc:
            negative_rejected = "disk space is below" in str(exc)
        if not negative_rejected:
            raise Task96EvalError("negative control did not reject low top-level free_bytes")
        if observed["vllm_llm_import_attempts"] != 0:
            raise Task96EvalError("negative disk control crossed the vLLM/model import boundary")

        try:
            core.run_base(manifest, entries, heldout_rows, preflight)
        except _ReachedPreModelBoundary:
            pass
        else:
            raise Task96EvalError("positive control did not reach the guarded pre-model vLLM import boundary")
    finally:
        builtins.__import__ = original_import

    try:
        import torch
        cuda_initialized = bool(torch.cuda.is_initialized())
    except Exception:
        cuda_initialized = None
    if observed["vllm_llm_import_attempts"] != 1 or RUN_ROOT.exists() or (RUN_ROOT / "RUN_STARTED.json").exists():
        raise Task96EvalError("model-free core dry-run crossed a stateful evaluator boundary")
    if cuda_initialized is not False:
        raise Task96EvalError(f"model-free core dry-run unexpectedly initialized CUDA: {cuda_initialized}")
    return {
        "status": "TASK96_REAL_CORE_RUN_BASE_GUARD_POSITIVE_NEGATIVE_PASS",
        "pinned_core_sha256": EXPECTED_N20_CORE_SHA256,
        "core_run_base_called": True,
        "persisted_preflight_path": str(PREFLIGHT_PATH),
        "persisted_preflight_sha256": sha256_file(PREFLIGHT_PATH),
        "positive_control": "persisted top-level free_bytes passed actual core guard and reached intercepted first vLLM LLM import",
        "negative_control": "same persisted preflight; low top-level free_bytes argument rejected before vLLM import",
        "vllm_llm_import_attempts": observed["vllm_llm_import_attempts"],
        "cuda_initialized": cuda_initialized,
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "RUN_STARTED_absent": not (RUN_ROOT / "RUN_STARTED.json").exists(),
        "run_root_absent": not RUN_ROOT.exists(),
    }


def mode_preflight() -> None:
    _assert_fresh_paths()
    if STATUS_ROOT.exists() or PREFLIGHT_PATH.exists() or READY_PATH.exists() or CORE_GATE_PATH.exists():
        raise Task96EvalError("Task96 eval preflight evidence already exists; refusing overwrite")
    module = _load_task86_adapter()
    preflight, resources, core, manifest, split, rows = module.collect_gates(include_parameter_delta=True)
    if sha256_file(module.FROZEN_EVAL_MANIFEST) != EXPECTED_MANIFEST_SHA256:
        raise Task96EvalError("frozen Task86 DEV40 manifest SHA256 changed")
    preflight = _customize_preflight(module, preflight)
    preflight["production_python_gpu_visibility"] = _probe_production_python_gpu_visibility()
    preflight["free_bytes"] = resources["disk_free_bytes"]
    preflight["resource_snapshot"] = resources
    preflight["resource_snapshot_sha256"] = canonical_sha(resources)
    preflight["disk_reservation_bytes"] = DISK_RESERVATION_BYTES
    preflight["disk_guard_bytes"] = DISK_GUARD_BYTES
    preflight["projected_free_after_reservation_bytes"] = resources["disk_free_bytes"] - DISK_RESERVATION_BYTES
    preflight["resource_snapshot_file_sha256"] = write_exclusive_json(module, RESOURCE_PREFLIGHT_PATH, resources)
    preflight["preflight_sha256"] = canonical_sha({k: v for k, v in preflight.items() if k not in {"preflight_sha256", "created_unix"}})
    write_exclusive_json(module, PREFLIGHT_PATH, preflight)
    core_gate = _dry_run_real_core(module, core, preflight, manifest, split, rows)
    core_gate["task96_eval_adapter_sha256"] = sha256_file(Path(__file__).resolve())
    core_gate_sha = write_exclusive_json(module, CORE_GATE_PATH, core_gate)
    ready = {
        "status": "READY_TO_EVALUATE",
        "task": "Task96 Hindsight-only fixed Task86 DEV40, evaluation-only",
        "task96_eval_adapter_sha256": sha256_file(Path(__file__).resolve()),
        "task86_gate_template_sha256": EXPECTED_TASK86_M3_ADAPTER_SHA256,
        "task86_harness_sha256": EXPECTED_TASK86_HARNESS_SHA256,
        "n20_evaluator_core_sha256": EXPECTED_N20_CORE_SHA256,
        "manifest_sha256": EXPECTED_MANIFEST_SHA256,
        "training_preflight_sha256": sha256_file(PREFLIGHT_PATH),
        "training_core_guard_attestation_sha256": core_gate_sha,
        "model_tree_sha256": preflight["model"]["tree_sha256"],
        "model_config_sha256": preflight["model"]["config_sha256"],
        "production_python_gpu_visibility_sha256": canonical_sha(preflight["production_python_gpu_visibility"]),
        "parent_training_claim_sha256": preflight["training_evidence"]["training_claim_sha256"],
        "parent_training_updates": 5,
        "max_trajectories": 40,
        "max_generation_requests": 320,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "created_unix": time.time(),
    }
    ready["ready_sha256"] = canonical_sha(ready)
    write_exclusive_json(module, READY_PATH, ready)
    print(json.dumps({
        "status": ready["status"],
        "ready_sha256": ready["ready_sha256"],
        "adapter_sha256": ready["task96_eval_adapter_sha256"],
        "manifest_sha256": ready["manifest_sha256"],
        "model_tree_sha256": ready["model_tree_sha256"],
        "free_bytes": resources["disk_free_bytes"],
        "reservation_bytes": DISK_RESERVATION_BYTES,
        "projected_free_bytes": preflight["projected_free_after_reservation_bytes"],
        "disk_guard_bytes": DISK_GUARD_BYTES,
        "gpu_count": len(resources["gpus"]),
        "model_calls": 0,
        "RUN_STARTED_absent": True,
        "claim_absent": True,
    }, sort_keys=True, indent=2), flush=True)


def mode_launch() -> None:
    module = _load_task86_adapter()
    _assert_fresh_paths()
    if not all(p.is_file() and not p.is_symlink() for p in (PREFLIGHT_PATH, RESOURCE_PREFLIGHT_PATH, CORE_GATE_PATH, READY_PATH)):
        raise Task96EvalError("durable Task96 preflight/READY_TO_EVALUATE attestations are incomplete")
    recorded = json.loads(PREFLIGHT_PATH.read_text())
    recorded_resource = json.loads(RESOURCE_PREFLIGHT_PATH.read_text())
    core_gate = json.loads(CORE_GATE_PATH.read_text())
    ready = json.loads(READY_PATH.read_text())
    if canonical_sha(recorded_resource) != recorded.get("resource_snapshot_sha256"):
        raise Task96EvalError("Task96 persisted resource-preflight hash mismatch")
    ready_body = {k: v for k, v in ready.items() if k != "ready_sha256"}
    if ready.get("status") != "READY_TO_EVALUATE" or ready.get("ready_sha256") != canonical_sha(ready_body):
        raise Task96EvalError("Task96 READY_TO_EVALUATE attestation is invalid")
    if ready.get("task96_eval_adapter_sha256") != sha256_file(Path(__file__).resolve()):
        raise Task96EvalError("Task96 evaluator bytes changed after readiness attestation")
    if ready.get("training_core_guard_attestation_sha256") != sha256_file(CORE_GATE_PATH):
        raise Task96EvalError("Task96 real-core gate attestation changed")

    fresh, resources, core, manifest, split, rows = module.collect_gates(include_parameter_delta=False)
    fresh = _customize_preflight(module, fresh)
    fresh["production_python_gpu_visibility"] = _probe_production_python_gpu_visibility()
    fresh["model"]["parameter_delta_bf16"] = recorded["model"]["parameter_delta_bf16"]
    for key in ("resource_snapshot_sha256", "resource_snapshot_file_sha256", "free_bytes", "disk_reservation_bytes", "disk_guard_bytes", "projected_free_after_reservation_bytes", "preflight_sha256"):
        fresh[key] = recorded[key]
    if module._static_preflight(fresh) != module._static_preflight(recorded):
        raise Task96EvalError("fresh model/training/manifest identity differs from durable Task96 preflight")
    if resources["disk_free_bytes"] < DISK_RESERVATION_BYTES + DISK_GUARD_BYTES:
        raise Task96EvalError("fresh Task96 eval disk reservation/guard failed")
    if len(resources.get("gpus", [])) != 8 or any(g["memory_used_mib"] != 0 for g in resources["gpus"]) or resources.get("compute_pids"):
        raise Task96EvalError("fresh Task96 eval GPU/compute-PID gate failed")
    if resources.get("ram_available_bytes", 0) < RAM_MIN_BYTES:
        raise Task96EvalError("fresh Task96 eval RAM reserve failed")
    if sha256_file(module.FROZEN_EVAL_MANIFEST) != EXPECTED_MANIFEST_SHA256:
        raise Task96EvalError("Task86 frozen DEV manifest changed immediately before claim")
    resources = module._load_harness()._resource_snapshot()
    if resources["disk_free_bytes"] < DISK_RESERVATION_BYTES + DISK_GUARD_BYTES or len(resources.get("gpus", [])) != 8 or any(g["memory_used_mib"] != 0 for g in resources["gpus"]) or resources.get("compute_pids"):
        raise Task96EvalError("final pre-claim resource snapshot failed")
    if RUN_ROOT.exists() or CLAIM_PATH.exists() or CLAIM_PATH.is_symlink():
        raise Task96EvalError("Task96 eval claim/run root already exists; no retry or resume")

    entries = manifest["entries"]
    heldout_rows = {task: rows[task] for task in split["heldout_eval_task_ids"]}
    parent_evidence = _configure_core(module, core, recorded, resources)
    core_preflight = dict(recorded)
    core_preflight["free_bytes"] = resources["disk_free_bytes"]
    core_preflight["evaluator_script_sha256"] = EXPECTED_N20_CORE_SHA256
    resource_file_sha = write_exclusive_json(module, RESOURCE_LAUNCH_PATH, resources)
    claim = {
        "status": "TASK96_H_FIXED40_EVAL_CLAIM_CONSUMED",
        "condition": CONDITION,
        "issue_authorization": "Task96 Issue #12 conditional authorization: after 5/5 Hindsight, 80/80 rollout, valid export and gate checks",
        "ready_to_evaluate_sha256": ready["ready_sha256"],
        "preflight_file_sha256": sha256_file(PREFLIGHT_PATH),
        "core_guard_attestation_sha256": sha256_file(CORE_GATE_PATH),
        "task96_eval_adapter_sha256": sha256_file(Path(__file__).resolve()),
        "task86_harness_sha256": EXPECTED_TASK86_HARNESS_SHA256,
        "n20_evaluator_core_sha256": EXPECTED_N20_CORE_SHA256,
        "evaluation_manifest_sha256": EXPECTED_MANIFEST_SHA256,
        "model": {
            "path": str(MODEL_ROOT),
            "tree_sha256": recorded["model"]["tree_sha256"],
            "config_sha256": recorded["model"]["config_sha256"],
            "parent_optimizer_updates": 5,
            "parent_training_evidence": parent_evidence,
        },
        "resource_snapshot_sha256": canonical_sha(resources),
        "resource_snapshot_file_sha256": resource_file_sha,
        "max_trajectories": TRAJECTORIES,
        "max_generation_requests": MAX_MODEL_CALLS,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "no_retry_or_resume": True,
        "consumed_unix": time.time(),
    }
    claim_raw = (json.dumps(claim, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    claim_sha = hashlib.sha256(claim_raw).hexdigest()
    core.EVALUATION_RUNTIME_EVIDENCE["claim_sha256"] = claim_sha
    actual_claim_sha = write_exclusive_json(module, CLAIM_PATH, claim)
    if actual_claim_sha != claim_sha:
        raise Task96EvalError("Task96 evaluation claim file/hash mismatch; consumed slot must not be retried")
    # The next operation after the one-shot claim is the frozen evaluator.
    core.run_base(manifest, entries, heldout_rows, core_preflight)
    summary = json.loads((RUN_ROOT / "summary.json").read_text(encoding="utf-8"))
    if summary.get("status") != SUMMARY_STATUS or summary.get("completed_trajectories") != TRAJECTORIES:
        raise Task96EvalError("Task96 Hindsight DEV evaluation did not complete exactly 40 trajectories")
    if int(summary.get("model_calls", -1)) > MAX_MODEL_CALLS:
        raise Task96EvalError("Task96 Hindsight DEV evaluation exceeded its 320-request ceiling")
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
        print(json.dumps({"status": "TASK96_H_EVAL_FAIL_CLOSED", "error_type": type(exc).__name__, "error": str(exc)}, sort_keys=True), file=sys.stderr, flush=True)
        raise
