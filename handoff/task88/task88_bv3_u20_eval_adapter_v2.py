"""One-shot Task88 B-v3 U20 evaluator adapter (preflight revision 2).

This adapter reuses the byte-pinned Task86 M3 evaluator and its frozen core,
while replacing only the Task86-M3-specific training receipt verifier with a
read-only verifier for the already completed Task88 B-v3 run.

The preflight mode performs no model load/forward/generation. Launch mode
revalidates all static identities and resources, writes an exclusive claim,
then calls the frozen evaluator exactly once. A post-claim exception is final.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import sys
import time
from pathlib import Path
from typing import Any


TASK88_ROOT = Path("/mnt/data/ywj/task88_grpo_20261018")
TRAIN_ROOT = TASK88_ROOT / "runs/task88_m0_direct_grpo_u20_v3"
U20_ROOT = TRAIN_ROOT / "exports/global_step_21/policy"
M0_ROOT = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17")
PLAN_PATH = TASK88_ROOT / "status/arm_b_v3/ARM_B_V3_EXECUTION_PLAN.json"
SCHEDULE_PATH = TASK88_ROOT / "data/schedules/arm_b_v3_20261018_r2/arm_b_v3_schedule.json"
RESOLVED_CONFIG_PATH = TASK88_ROOT / "config_revision_b_v3/ARM_B_V3_RESOLVED_CONFIG.json"
CONFIG_MANIFEST_PATH = TASK88_ROOT / "config_revision_b_v3/ARM_B_V3_CONFIG_MANIFEST.json"

TASK86_ROOT = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
M3_ADAPTER_PATH = Path("/mnt/data/ywj/task86_sft_grpo_20261018/runtime/task86_m3_eval_bdf9c0f/task86_m3_eval.py")
M3_ADAPTER_SHA256 = "3bf806123707dfa024b0fca030186ddcec835bf5b1d0f0437ee0ebeb2048125a"
EXPECTED_PLAN_SHA256 = "906c7f99fe3f90570a0cda8d7990b1598a046d62a3bf6fd44fb7844576d4c5d6"
EXPECTED_PLAN_FILE_SHA256 = "fef0a4ab4773ed8ba32e499c47cf57793d7b158a3cfffc83d20e4d3e4eed4642"
EXPECTED_M0_TREE_SHA256 = "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
EXPECTED_U20_RECEIPT_TREE_SHA256 = "37bc85361862d8dea9a81df53d0b991ac958912a7fcecc5c6ddfda3935c0525c"
EXPECTED_U20_TASK86_TREE_SHA256 = "b71b53739fcd86e24e1543f76e69666798866274bcc90b5e0a4cdf68dc70811a"
EXPECTED_CONFIG_SHA256 = "134bdf92752f5f4a3686ef5bdc3d592a45e1a02f5e8948bdfdc682aa7bd91787"
EXPECTED_SCHEDULE_SHA256 = "65641741d026ae57a44c90a35f64c9c309717b348a3f3f5c7a1e8d1057e3a47f"
EXPECTED_PARQUET_SHA256 = "661657c4b98a48261069aec09ce50e07ded8782a9565f58582ab2c5c3c35c18d"
EXPECTED_TRAIN_CLAIM_SHA256 = "02fa9a7010b10515cfd8d56124dd990de15d1e2ff41bf862ff7270680353ecc9"
TRAIN_CLOSEOUT_COMMIT = "664854798e303c197497f02a0baaff580a3557fd"
TRAIN_CLOSEOUT_BLOB = "5014ca788ad6e406d7110c09f7c988ef3006ed47"

STATUS_ROOT = TASK88_ROOT / "status/task88_b_v3_u20_dev_eval_v1"
RUN_ROOT = TASK88_ROOT / "runs/task88_b_v3_u20_dev_eval_v1/B_V3_U20"
PREFLIGHT_PATH = STATUS_ROOT / "B_V3_U20_PREFLIGHT.json"
RESOURCE_PREFLIGHT_PATH = STATUS_ROOT / "B_V3_U20_RESOURCE_PREFLIGHT.json"
RESOURCE_LAUNCH_PATH = STATUS_ROOT / "B_V3_U20_RESOURCE_BEFORE_CLAIM.json"
CLAIM_PATH = STATUS_ROOT / "B_V3_U20_EVAL_CLAIM.json"

CONDITION = "TASK88_B_V3_U20_DIRECT_GRPO_20_UPDATES"
SUMMARY_STATUS = "TASK88_B_V3_U20_DEV_EVAL_COMPLETE"
EVAL_SCOPE = "TASK86_FIXED_40_SLOT_IN_POOL_DEV_ALREADY_INSPECTED_NOT_BLIND_OR_GENERALIZATION"
MAX_TRAJECTORIES = 40
MAX_MODEL_CALLS = 320
DISK_RESERVATION_BYTES = 128 * 1024**3
DISK_GUARD_BYTES = 64 * 1024**3
RAM_MIN_BYTES = 128 * 1024**3
EXPECTED_GPU_UUIDS = {
    "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
    "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
    "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
    "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
    "GPU-c864a3c2-62de-9294-0351-07ac36735d4f",
    "GPU-218deb0f-9e30-8fd0-a9e3-dd04e1962d7a",
    "GPU-dcc8a9a9-80db-18d6-12fe-535337516dc7",
    "GPU-5445fba8-bd1c-f11f-889b-280f85e7859c",
}


class Task88EvalError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def exclusive_json(path: Path, payload: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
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


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def verify_bv3_training(harness: Any) -> dict[str, Any]:
    claim_path = TRAIN_ROOT / "TASK88_GRPO_CLAIM.json"
    boot_path = TRAIN_ROOT / "WORKER_BOOT.json"
    exit_path = TRAIN_ROOT / "WORKER_EXIT.json"
    intent_path = TRAIN_ROOT / "DISPATCH_INTENT.json"
    monitor_path = TRAIN_ROOT / "MONITOR_PLAN.json"
    accounting_path = TRAIN_ROOT / "metrics/accounting.jsonl"
    provenance_path = TRAIN_ROOT / "metrics/provenance.jsonl"
    stderr_path = TRAIN_ROOT / "logs/trainer.stderr.log"
    required = (claim_path, boot_path, exit_path, intent_path, monitor_path, accounting_path, provenance_path, stderr_path, PLAN_PATH, SCHEDULE_PATH, RESOLVED_CONFIG_PATH, CONFIG_MANIFEST_PATH)
    if not all(path.is_file() and not path.is_symlink() for path in required):
        raise Task88EvalError("one or more immutable B-v3 training receipts are absent or indirect")

    claim, boot, exit_record = (json.loads(p.read_text(encoding="utf-8")) for p in (claim_path, boot_path, exit_path))
    intent = json.loads(intent_path.read_text(encoding="utf-8"))
    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    schedule = json.loads(SCHEDULE_PATH.read_text(encoding="utf-8"))
    resolved = json.loads(RESOLVED_CONFIG_PATH.read_text(encoding="utf-8"))
    config_manifest = json.loads(CONFIG_MANIFEST_PATH.read_text(encoding="utf-8"))

    bound_plan = plan.get("plan_sha256")
    if bound_plan != EXPECTED_PLAN_SHA256 or sha256_file(PLAN_PATH) != EXPECTED_PLAN_FILE_SHA256:
        raise Task88EvalError("B-v3 execution plan identity changed")
    unsigned_plan = {k: v for k, v in plan.items() if k != "plan_sha256"}
    if canonical_sha(unsigned_plan) != bound_plan:
        raise Task88EvalError("B-v3 execution plan self-hash is invalid")
    if any(row.get("execution_plan_sha256", row.get("plan_sha256")) != bound_plan for row in (claim, boot, exit_record, intent)):
        raise Task88EvalError("B-v3 claim/worker/dispatch receipts do not bind the same plan")
    if claim.get("status") != "TASK88_ARM_B_V3_GRPO_CLAIM_CONSUMED" or exit_record.get("status") != "TASK88_TRAINER_MAIN_RETURNED" or exit_record.get("terminal") is not True:
        raise Task88EvalError("B-v3 did not reach its frozen terminal trainer return")
    if claim.get("no_retry_or_resume") is not True or claim.get("resume_mode") != "none":
        raise Task88EvalError("B-v3 claim does not certify no-retry/no-resume")
    if claim.get("model_source_tree_sha256") != EXPECTED_M0_TREE_SHA256 or claim.get("expected_updates") != 20 or claim.get("expected_rollout_slots") != 320:
        raise Task88EvalError("B-v3 claim does not bind the frozen M0/20-update/320-rollout budget")
    if claim.get("resolved_config_sha256") != EXPECTED_CONFIG_SHA256 or claim.get("schedule_manifest_sha256") != EXPECTED_SCHEDULE_SHA256 or claim.get("train_parquet_sha256") != EXPECTED_PARQUET_SHA256:
        raise Task88EvalError("B-v3 claim config/schedule/Parquet identity mismatch")
    if sha256_file(SCHEDULE_PATH) != EXPECTED_SCHEDULE_SHA256 or sha256_file(RESOLVED_CONFIG_PATH) != EXPECTED_CONFIG_SHA256 or sha256_file(CONFIG_MANIFEST_PATH) != "1817a4e64312e824844c7d083d02942418218ce21a831a770b5a4e19047eb93a":
        raise Task88EvalError("B-v3 config or schedule bytes changed")
    if resolved.get("trainer", {}).get("policy", {}).get("model", {}).get("path") != str(M0_ROOT) or resolved.get("trainer", {}).get("seed") != 17 or schedule.get("base_seed") != 17:
        raise Task88EvalError("B-v3 initializer path or seed differs from frozen M0/seed17")
    if resolved.get("trainer", {}).get("algorithm", {}).get("advantage_estimator") not in (None, "grpo") and resolved.get("trainer", {}).get("algorithm") != "grpo":
        raise Task88EvalError("unexpected B-v3 algorithm identity")
    if int(resolved.get("trainer", {}).get("ckpt_interval", -1)) != 0 or int(resolved.get("trainer", {}).get("hf_save_interval", 0)) != -1 or resolved.get("trainer", {}).get("resume_mode") != "none":
        raise Task88EvalError("B-v3 checkpoint/resume policy differs from final-only frozen policy")

    accounting = _jsonl(accounting_path)
    batches = [r for r in accounting if r.get("event") == "rollout_batch_completed"]
    completed = [r for r in accounting if r.get("event") == "target_model_reward_rollout_completed"]
    requests = [r for r in accounting if r.get("event") == "target_model_generation_request_attempt"]
    exports = [r for r in accounting if r.get("event") == "final_semantic_export_written"]
    if (len(batches), len(completed), len(requests), len(exports)) != (20, 320, 2157, 1):
        raise Task88EvalError("B-v3 accounting counts do not match the sealed 20/320/2157/1 receipt")
    if any(int(r.get("target_model_reward_rollouts", 0)) != 16 or int(r.get("critic_model_call_attempts", 0)) != 0 for r in batches):
        raise Task88EvalError("B-v3 batch count or critic-free boundary mismatch")

    schedule_rows = schedule.get("source_row_map", [])
    expected_slots = set()
    for row in schedule_rows:
        update = int(row["logical_update"])
        task_id = str(row["task_id"])
        if int(row.get("rollouts", 0)) != 4:
            raise Task88EvalError("B-v3 schedule row does not specify four rollouts")
        for sample_index in range(4):
            expected_slots.add((update, task_id, sample_index))
    observed_slots = [(int(r["schedule_update"]), str(r["task_id"]), int(r["sample_index"])) for r in completed]
    if len(schedule_rows) != 80 or len(expected_slots) != 320 or len(set(observed_slots)) != 320 or set(observed_slots) != expected_slots:
        raise Task88EvalError("B-v3 completed task/update/sample slots differ from the frozen schedule")
    rollout_ids = [str(r.get("rollout_id", "")) for r in completed]
    if any(not value for value in rollout_ids) or len(set(rollout_ids)) != 320:
        raise Task88EvalError("B-v3 completed rollout IDs are missing or duplicated")

    provenance = _jsonl(provenance_path)
    if len(provenance) != 20 or [int(r.get("global_step", -1)) for r in provenance] != list(range(1, 21)):
        raise Task88EvalError("B-v3 provenance does not contain exactly global steps 1..20")
    provenance_ids = []
    for record in provenance:
        trajectories = record.get("trajectories", [])
        if len(trajectories) != 16 or any(t.get("condition") != "grpo" or int(t.get("seed", -1)) != 17 for t in trajectories):
            raise Task88EvalError("B-v3 provenance row count/condition/seed mismatch")
        provenance_ids.extend(str(t.get("rollout_id", "")) for t in trajectories)
        if int(record.get("diagnostics", {}).get("critic_model_call_attempts", 0)) != 0:
            raise Task88EvalError("B-v3 provenance records a critic call")
    if len(provenance_ids) != 320 or len(set(provenance_ids)) != 320 or set(provenance_ids) != set(rollout_ids):
        raise Task88EvalError("B-v3 provenance rollout IDs do not bijectively match completed accounting")

    text = stderr_path.read_text(encoding="utf-8", errors="replace")
    steps = [int(v) for v in re.findall(r"'trainer/global_step':\s*(\d+)", text)]
    update_steps = [float(v) for v in re.findall(r"'policy/policy_update_steps':\s*'([0-9.]+)'", text)]
    grad = [float(v) for v in re.findall(r"'raw_grad_norm':\s*([0-9.eE+-]+)", text)]
    kl = [float(v) for v in re.findall(r"'policy_kl':\s*([0-9.eE+-]+)", text)]
    if steps != list(range(1, 21)) or update_steps != [1.0] * 20 or len(grad) != 20 or len(kl) != 20 or not all(math.isfinite(v) for v in grad + kl):
        raise Task88EvalError("B-v3 trainer log does not prove 20 finite one-update windows")
    if "Training done!" not in text or "Successfully saved model weights." not in text:
        raise Task88EvalError("B-v3 trainer completion/final-export marker missing")

    export_indexes = sorted((TRAIN_ROOT / "exports").rglob("model.safetensors.index.json"))
    if export_indexes != [U20_ROOT / "model.safetensors.index.json"]:
        raise Task88EvalError("B-v3 must have exactly one final semantic export and no intermediate export")

    reward_by_update: dict[int, list[dict[str, Any]]] = {}
    for record in completed:
        reward_by_update.setdefault(int(record["schedule_update"]), []).append(record)
    train_curve = []
    for update in range(1, 21):
        rows = reward_by_update[update]
        grouped: dict[str, list[float]] = {}
        for row in rows:
            grouped.setdefault(str(row["task_id"]), []).append(float(row["reward"]))
        train_curve.append({
            "update": update,
            "mean_raw_reward": sum(float(row["reward"]) for row in rows) / 16,
            "pass_at_4": sum(any(value > 0 for value in group) for group in grouped.values()) / 4,
        })

    return {
        "status": "TASK88_B_V3_TRAINING_RECEIPTS_PASS",
        "claim_sha256": sha256_file(claim_path),
        "execution_plan_sha256": bound_plan,
        "execution_plan_file_sha256": sha256_file(PLAN_PATH),
        "resolved_config_sha256": sha256_file(RESOLVED_CONFIG_PATH),
        "config_manifest_sha256": sha256_file(CONFIG_MANIFEST_PATH),
        "schedule_sha256": sha256_file(SCHEDULE_PATH),
        "train_parquet_sha256": EXPECTED_PARQUET_SHA256,
        "worker_exit_sha256": sha256_file(exit_path),
        "accounting_sha256": sha256_file(accounting_path),
        "provenance_sha256": sha256_file(provenance_path),
        "trainer_stderr_sha256": sha256_file(stderr_path),
        "global_steps": steps,
        "policy_update_steps": update_steps,
        "completed_rollouts": len(completed),
        "unique_rollout_ids": len(set(rollout_ids)),
        "generation_request_attempts": len(requests),
        "critic_calls": 0,
        "teacher_forwards": 0,
        "final_exports": len(exports),
        "train_reward_curve": train_curve,
        "all_finite_policy_kl": all(math.isfinite(x) for x in kl),
        "policy_kl_min": min(kl),
        "policy_kl_max": max(kl),
        "policy_kl_u20": kl[-1],
        "all_finite_raw_grad_norm": all(math.isfinite(x) for x in grad),
        "raw_grad_norm_min": min(grad),
        "raw_grad_norm_max": max(grad),
        "raw_grad_norm_u20": grad[-1],
        "all_advantages_zero_updates": [int(r["global_step"]) for r in provenance if r.get("diagnostics", {}).get("all_advantages_zero") is True],
        "no_retry_or_resume": True,
    }


def load_adapter():
    if not M3_ADAPTER_PATH.is_file() or sha256_file(M3_ADAPTER_PATH) != M3_ADAPTER_SHA256:
        raise Task88EvalError("pinned Task86 M3 adapter bytes do not match the expected digest")
    spec = importlib.util.spec_from_file_location("task86_m3_adapter_for_task88_bv3", M3_ADAPTER_PATH)
    if spec is None or spec.loader is None:
        raise Task88EvalError("could not load pinned Task86 evaluator adapter")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    module.TRAIN_ROOT = TRAIN_ROOT
    module.M3_ROOT = U20_ROOT
    module.STATUS_ROOT = STATUS_ROOT
    module.RUN_ROOT = RUN_ROOT
    module.PREFLIGHT_PATH = PREFLIGHT_PATH
    module.RESOURCE_PREFLIGHT_PATH = RESOURCE_PREFLIGHT_PATH
    module.RESOURCE_LAUNCH_PATH = RESOURCE_LAUNCH_PATH
    module.CLAIM_PATH = CLAIM_PATH
    module.M3_CONDITION = CONDITION
    module.M3_SUMMARY_STATUS = SUMMARY_STATUS
    module.M3_EVAL_SCOPE = EVAL_SCOPE
    module._verify_training = verify_bv3_training
    return module


def _assert_resource_gate(resources: dict[str, Any]) -> None:
    if resources.get("host") != "lh4090-node031":
        raise Task88EvalError("evaluation host is not the frozen lh4090-node031")
    gpus = resources.get("gpus", [])
    if len(gpus) != 8 or {g.get("uuid") for g in gpus} != EXPECTED_GPU_UUIDS:
        raise Task88EvalError("expected eight frozen RTX 4090 GPU UUIDs are not all present")
    if any(int(g.get("memory_used_mib", -1)) != 0 for g in gpus) or resources.get("compute_pids"):
        raise Task88EvalError("GPU memory or compute PID is present; do not dispatch")
    if int(resources.get("disk_free_bytes", 0)) < DISK_RESERVATION_BYTES + DISK_GUARD_BYTES:
        raise Task88EvalError("evaluation disk reservation plus 64-GiB guard is not satisfied")
    if int(resources.get("ram_available_bytes", 0)) < RAM_MIN_BYTES:
        raise Task88EvalError("host available RAM is below the frozen 128-GiB minimum")


def _ensure_new_outputs(*, launch: bool) -> None:
    if RUN_ROOT.exists() or RUN_ROOT.is_symlink() or CLAIM_PATH.exists() or CLAIM_PATH.is_symlink():
        raise Task88EvalError("Task88 B-v3 evaluation output/claim already exists; no retry or resume")
    if launch:
        if not PREFLIGHT_PATH.is_file() or not RESOURCE_PREFLIGHT_PATH.is_file() or RESOURCE_LAUNCH_PATH.exists():
            raise Task88EvalError("fresh durable preflight is required and the one-shot launch marker must be absent")
    elif any(path.exists() or path.is_symlink() for path in (STATUS_ROOT, RUN_ROOT.parent)):
        raise Task88EvalError("Task88 B-v3 evaluation preflight/output path is not new")


def _historical_prompt_hash_gate(harness: Any, manifest: dict[str, Any]) -> dict[str, Any]:
    condition_paths = {
        "M0": TASK86_ROOT / "runs/task86_m0_m2_eval_v1/M0/trajectories.jsonl",
        "M2": TASK86_ROOT / "runs/task86_m0_m2_eval_v1/M2/trajectories.jsonl",
        "M3": TASK86_ROOT / "runs/task86_m3_eval_v2/M3/trajectories.jsonl",
    }
    expected = [(str(r["task_id"]), int(r["seed"]), int(r["slot"])) for r in manifest["entries"]]
    expected_by_key = {(str(r["task_id"]), int(r["seed"]), int(r["slot"])): r for r in manifest["entries"]}
    prompt_hashes: dict[str, list[str]] = {}
    for condition, path in condition_paths.items():
        if not path.is_file():
            raise Task88EvalError("one of the original 40-slot evaluation trajectory files is absent")
        rows = [r for r in _jsonl(path) if "task_id" in r]
        keys = [(str(r["task_id"]), int(r["eval_seed"]), int(r["eval_slot"])) for r in rows]
        if len(rows) != 40 or keys != expected:
            raise Task88EvalError(f"historical {condition} trajectory order/keys differ from frozen manifest")
        if any(r.get("student_prompt_sha256") != expected_by_key[k].get("student_prompt_sha256") for r, k in zip(rows, keys)):
            raise Task88EvalError(f"historical {condition} prompt hash differs from frozen manifest")
        prompt_hashes[condition] = [str(r["student_prompt_sha256"]) for r in rows]
    if not (prompt_hashes["M0"] == prompt_hashes["M2"] == prompt_hashes["M3"]):
        raise Task88EvalError("historical M0/M2/M3 per-slot prompt hashes are not identical")
    return {"historical_conditions": {k: 40 for k in prompt_hashes}, "per_slot_prompt_hashes_match_manifest": True, "prompt_hashes_identical_across_conditions": True}


def collect_gates(adapter: Any) -> tuple[dict[str, Any], dict[str, Any], Any, dict[str, Any], dict[str, Any], dict[str, Any]]:
    if sha256_file(M3_ADAPTER_PATH) != M3_ADAPTER_SHA256:
        raise Task88EvalError("pinned Task86 M3 adapter changed")
    preflight, resources, core, manifest, split, rows = adapter.collect_gates(include_parameter_delta=False)
    _assert_resource_gate(resources)
    delta = adapter._bfloat16_parameter_delta(M0_ROOT, U20_ROOT)
    delta["comparison"] = "Frozen M0 and B-v3 U20 tensors cast to BF16, elementwise exact comparison"
    if int(delta.get("changed_elements", 0)) <= 0 or int(delta.get("tensor_keys", 0)) != 399:
        raise Task88EvalError("M0/U20 BF16-aligned parameter delta is absent or incomplete")
    preflight["status"] = "TASK88_B_V3_U20_DEV_PREFLIGHT_PASS_NO_MODEL_CALL"
    preflight["task88_eval_adapter_sha256"] = sha256_file(Path(__file__).resolve())
    preflight["task88_train_closeout_commit"] = TRAIN_CLOSEOUT_COMMIT
    preflight["task88_train_closeout_blob"] = TRAIN_CLOSEOUT_BLOB
    preflight["historical_prompt_hash_gate"] = _historical_prompt_hash_gate(adapter._load_harness(), manifest)
    preflight["model"]["parameter_delta_bf16_m0_u20"] = delta
    preflight["cuda_initialized"] = False
    return preflight, resources, core, manifest, split, rows


def mode_preflight() -> None:
    _ensure_new_outputs(launch=False)
    adapter = load_adapter()
    preflight, resources, _, _, _, _ = collect_gates(adapter)
    preflight["resource_snapshot"] = resources
    preflight["resource_snapshot_sha256"] = canonical_sha(resources)
    preflight["free_bytes"] = resources["disk_free_bytes"]
    preflight["preflight_sha256"] = canonical_sha({k: v for k, v in preflight.items() if k not in {"preflight_sha256", "created_unix"}})
    preflight["created_unix"] = time.time()
    resource_sha = exclusive_json(RESOURCE_PREFLIGHT_PATH, resources)
    preflight["resource_snapshot_file_sha256"] = resource_sha
    preflight["preflight_sha256"] = canonical_sha({k: v for k, v in preflight.items() if k not in {"preflight_sha256", "created_unix"}})
    preflight_sha = exclusive_json(PREFLIGHT_PATH, preflight)
    import torch
    if torch.cuda.is_initialized() or preflight.get("model_loads", 0) != 0 or preflight.get("model_calls", 0) != 0 or preflight.get("generation_requests", 0) != 0:
        raise Task88EvalError("model-free preflight unexpectedly initialized CUDA or counted model activity")
    print(json.dumps({"status": preflight["status"], "preflight_file_sha256": preflight_sha, "preflight_sha256": preflight["preflight_sha256"], "manifest_sha256": preflight["evaluation_manifest_sha256"], "export_tree_sha256": preflight["model"]["tree_sha256"], "disk_free_bytes": resources["disk_free_bytes"], "projected_after_reservation_bytes": resources["disk_projected_after_reservation_bytes"], "disk_guard_bytes": DISK_GUARD_BYTES, "ram_available_bytes": resources["ram_available_bytes"], "gpu_count": len(resources["gpus"]), "compute_pids": resources["compute_pids"], "model_loads": 0, "model_calls": 0, "generation": 0, "optimizer": 0, "endpoint": 0}, sort_keys=True, indent=2), flush=True)


def mode_launch() -> None:
    _ensure_new_outputs(launch=True)
    recorded = json.loads(PREFLIGHT_PATH.read_text(encoding="utf-8"))
    saved_resource = json.loads(RESOURCE_PREFLIGHT_PATH.read_text(encoding="utf-8"))
    adapter = load_adapter()
    fresh, resources, core, manifest, split, rows = collect_gates(adapter)
    fresh["model"]["parameter_delta_bf16_m0_u20"] = recorded["model"]["parameter_delta_bf16_m0_u20"]
    fresh["resource_snapshot"] = recorded["resource_snapshot"]
    fresh["resource_snapshot_sha256"] = recorded["resource_snapshot_sha256"]
    fresh["resource_snapshot_file_sha256"] = recorded["resource_snapshot_file_sha256"]
    fresh["free_bytes"] = recorded["free_bytes"]
    fresh["preflight_sha256"] = recorded["preflight_sha256"]
    fresh["created_unix"] = recorded["created_unix"]
    if adapter._static_preflight(fresh) != adapter._static_preflight(recorded):
        raise Task88EvalError("fresh static training/export/tokenizer/manifest identities differ from sealed preflight")
    if canonical_sha(saved_resource) != recorded.get("resource_snapshot_sha256"):
        raise Task88EvalError("saved resource preflight digest is invalid")
    _assert_resource_gate(resources)

    entries = manifest["entries"]
    heldout_rows = {task: rows[task] for task in split["heldout_eval_task_ids"]}
    model_identity = {
        "path": str(U20_ROOT),
        "tree_sha256": fresh["model"]["tree_sha256"],
        "config_sha256": fresh["model"]["config_sha256"],
        "parent_training_updates": 20,
        "parent_training_evidence": fresh["training_evidence"],
        "parameter_delta_bf16_m0_u20": recorded["model"]["parameter_delta_bf16_m0_u20"],
    }
    core.MODEL = U20_ROOT
    core.RUN_DIR = RUN_ROOT
    core.PREFLIGHT_PATH = PREFLIGHT_PATH
    core.CONDITION = CONDITION
    core.SUMMARY_STATUS = SUMMARY_STATUS
    core.EVALUATION_SCOPE = EVAL_SCOPE
    core.PARENT_TRAINING_UPDATES = 20
    core.CHECKPOINT_TREE_SHA256 = model_identity["tree_sha256"]
    core.PARENT_TRAINING_EVIDENCE = model_identity["parent_training_evidence"]
    core.EXPECTED_MANIFEST_SHA256 = adapter.EXPECTED_FROZEN_EVAL_MANIFEST_SHA256
    core.EXPECTED_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
    core.EXPECTED_MODEL_CONFIG_SHA256 = model_identity["config_sha256"]
    core.DISK_GUARD_BYTES = DISK_GUARD_BYTES
    core.VLLM_HF_OVERRIDES = adapter.M3_VLLM_HF_OVERRIDES
    core.EVALUATION_RUNTIME_EVIDENCE = {
        "task88_bv3_eval_adapter_sha256": sha256_file(Path(__file__).resolve()),
        "task86_m3_adapter_sha256": sha256_file(M3_ADAPTER_PATH),
        "task86_frozen_manifest_sha256": adapter.EXPECTED_FROZEN_EVAL_MANIFEST_SHA256,
        "task86_evaluator_harness_sha256": adapter.EXPECTED_EVAL_HARNESS_SHA256,
        "pinned_n20_evaluator_core_sha256": adapter.EXPECTED_N20_EVAL_CORE_SHA256,
        "task88_train_closeout_commit": TRAIN_CLOSEOUT_COMMIT,
        "task88_train_closeout_blob": TRAIN_CLOSEOUT_BLOB,
        "runtime": fresh["runtime"],
        "resource_snapshot_before_claim_sha256": canonical_sha(resources),
        "vllm_hf_overrides": adapter.M3_VLLM_HF_OVERRIDES,
    }
    core.MAX_INPUT_TOKENS = 36_608
    core.MAX_GENERATE_TOKENS_PER_TURN = 4_096
    core.MAX_TURNS = 8
    core.MAX_OUTPUT_CHARS = 20_000
    core.MODEL_CALL_CEILING = MAX_MODEL_CALLS

    if RUN_ROOT.parent.is_symlink() or STATUS_ROOT.is_symlink() or RUN_ROOT.exists() or CLAIM_PATH.exists():
        raise Task88EvalError("B-v3 evaluation output or claim root is not fresh")
    if not core.PREFLIGHT_PATH.is_file() or sha256_file(core.PREFLIGHT_PATH) != sha256_file(PREFLIGHT_PATH):
        raise Task88EvalError("durable B-v3 preflight changed immediately before claim")

    resource_file_sha = exclusive_json(RESOURCE_LAUNCH_PATH, resources)
    claim = {
        "status": "TASK88_B_V3_U20_DEV_EVAL_CLAIM_CONSUMED",
        "condition": CONDITION,
        "authorization": "Back2p/RLSD-Terminal#3, Supervisor ruling comment 6251217040; conditional one-time fixed-40 Task86 DEV evaluation after Phase-1 PASS",
        "evaluation_manifest_sha256": adapter.EXPECTED_FROZEN_EVAL_MANIFEST_SHA256,
        "preflight_sha256": sha256_file(PREFLIGHT_PATH),
        "task88_bv3_eval_adapter_sha256": sha256_file(Path(__file__).resolve()),
        "task86_m3_adapter_sha256": sha256_file(M3_ADAPTER_PATH),
        "evaluator_harness_sha256": adapter.EXPECTED_EVAL_HARNESS_SHA256,
        "evaluator_core_sha256": adapter.EXPECTED_N20_EVAL_CORE_SHA256,
        "training_closeout_commit": TRAIN_CLOSEOUT_COMMIT,
        "training_closeout_blob": TRAIN_CLOSEOUT_BLOB,
        "model": model_identity,
        "resource_snapshot_sha256": canonical_sha(resources),
        "resource_snapshot_file_sha256": resource_file_sha,
        "trajectory_target": 40,
        "max_generation_requests": 320,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluations": 0,
        "no_retry_or_resume": True,
        "consumed_unix": time.time(),
    }
    claim_sha = hashlib.sha256((json.dumps(claim, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")).hexdigest()
    core.EVALUATION_RUNTIME_EVIDENCE["claim_sha256"] = claim_sha
    if exclusive_json(CLAIM_PATH, claim) != claim_sha:
        raise Task88EvalError("durable one-shot claim hash mismatch; claim remains consumed, do not retry")

    # No additional pre-evaluation operation belongs between the durable claim
    # and the single frozen evaluator dispatch.
    core.run_base(manifest, entries, heldout_rows, recorded)
    summary = json.loads((RUN_ROOT / "summary.json").read_text(encoding="utf-8"))
    if summary.get("status") != SUMMARY_STATUS or summary.get("completed_trajectories") != 40 or int(summary.get("model_calls", -1)) > MAX_MODEL_CALLS:
        raise Task88EvalError("claimed B-v3 DEV evaluation did not complete the exact 40-slot/320-request contract")
    print(json.dumps({"status": summary["status"], "completed_trajectories": summary["completed_trajectories"], "success_count": summary.get("success_count"), "success_rate": summary.get("success_rate"), "model_calls": summary.get("model_calls"), "parser_failures": summary.get("parser_failure_count"), "timeouts": summary.get("timeout_count"), "claim_sha256": claim_sha}, sort_keys=True, indent=2), flush=True)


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
        print(json.dumps({"status": "TASK88_B_V3_U20_DEV_EVAL_FAIL_CLOSED", "error_type": type(exc).__name__, "error": str(exc)}, sort_keys=True), file=sys.stderr, flush=True)
        raise
