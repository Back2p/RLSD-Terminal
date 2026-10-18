#!/usr/bin/env python3
"""Task89-only one-shot adapter over the frozen Task86 40-slot evaluation grid.

The Task86 harness, manifest, decoder, verifier, and evaluator core remain pinned
and unchanged. This adapter binds Task89's checkpoint/training receipt and uses
a Task89-only claim/output root; it never trains or retries.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any


TASK86_ROOT = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
TASK89_ROOT = Path("/mnt/data/ywj/task89_m3_lr3e7_20261019")
EVAL_HARNESS = TASK86_ROOT / "cpu_templatefix_m0m2_eval_25f732e/task86_paired_eval.py"
EXPECTED_EVAL_HARNESS_SHA256 = "3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4"
EXPECTED_N20_EVAL_CORE_SHA256 = "bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272"
FROZEN_EVAL_MANIFEST = TASK86_ROOT / "manifests/task86_m0_m2_eval_manifest_v1.json"
EXPECTED_FROZEN_EVAL_MANIFEST_SHA256 = "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4"

TRAIN_ROOT = TASK89_ROOT / "runs/grpo_m3_lr3e7_seed17_u5"
TRAIN_PLAN_PATH = TASK89_ROOT / "preclaim_r4/status/TASK89_EXECUTION_PLAN.json"
TRAIN_CONFIG_PATH = TASK89_ROOT / "preclaim_r4/config/TASK89_RESOLVED_GRPO.json"
TASK89_BASE_M3_ROOT = Path("/mnt/data/ywj/task88_grpo_20261018/models/m3_native_qwen3_architecture_view")
TASK89_BASE_M3_SOURCE_ROOT = TASK86_ROOT / "runs/grpo_sft_m2_seed17_raychildfix_20261018/exports/global_step_6/policy"
TASK89_BASE_M3_VIEW_ATTESTATION = TASK89_ROOT.parent / "task88_grpo_20261018/models/M3_METADATA_VIEW_ATTESTATION.json"
M2_ROOT = TASK89_BASE_M3_ROOT  # Compatibility name used by unchanged Task86 helpers.
M3_ROOT = TRAIN_ROOT / "exports/global_step_6/policy"
STATUS_ROOT = TASK89_ROOT / "eval_v2/status"
RUN_ROOT = TASK89_ROOT / "runs/task89_lr3e7_dev40_v2"
PREFLIGHT_PATH = STATUS_ROOT / "TASK89_EVAL_PREFLIGHT.json"
RESOURCE_PREFLIGHT_PATH = STATUS_ROOT / "TASK89_EVAL_RESOURCE_PREFLIGHT.json"
RESOURCE_LAUNCH_PATH = STATUS_ROOT / "TASK89_EVAL_RESOURCE_BEFORE_CLAIM.json"
CLAIM_PATH = STATUS_ROOT / "TASK89_EVAL_CLAIM.json"

TASK89_EXPECTED_PLAN_SHA256 = "62509af8f8d25d75be5c35b6bf990545c515e56658babe0dc05c6c73feca587d"
TASK89_EXPECTED_CONFIG_SHA256 = "eeb5fc173500daff35e1fec73f4f91e7e3096c632d61ce6dd0266bc7f0bb9f6f"
TASK89_EXPECTED_PARQUET_SHA256 = "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c"
TASK89_EXPECTED_SCHEDULE_SHA256 = "731221f6c9b92e351361ea47db343b78a1d0653bfe903303be6380564ae90baf"
TASK89_EXPECTED_AUTH_SHA256 = "086ecf8548218db28d428065825a45d78f8c305101bf558483d7edf37833c7ba"
TASK89_SOURCE_COMMIT = "38a5709a2a1f86ebcfd2943444cd0e41ec8c5ccc"
TASK89_BASE_M3_TREE_SHA256 = "e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab"
TASK89_BASE_M3_VIEW_ATTESTATION_SHA256 = "7803b84694c65f5522a66a4a3675c31e3a688f8f7ca61fefba88979e78e8aa89"
TASK89_BASE_M3_SOURCE_CONFIG_SHA256 = "a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8"
TASK89_BASE_M3_VIEW_CONFIG_SHA256 = "ff45a577760154563362bc19316fb64261d4ff899d88a58f7cee8ca42bfaa393"
TASK89_CONDITION = "TASK89_M3_LR3E7_NEW_FRESH_OPTIMIZER_FIVE_UPDATES"
TASK89_SUMMARY_STATUS = "TASK89_M3_LR3E7_DEV_EVAL_COMPLETE"
TASK89_EVAL_SCOPE = "OBSERVED_TASK86_FROZEN_40_SLOT_DEV_NOT_BLIND_OR_GENERALIZATION"
TASK89_VLLM_HF_OVERRIDES = {"architectures": ["Qwen3ForCausalLM"]}
TASK89_CONFIG_METADATA_ONLY_FIELDS = {"architectures"}
TASK89_EXPECTED_EXPORT_FILES = {
    "added_tokens.json",
    "chat_template.jinja",
    "config.json",
    "generation_config.json",
    "merges.txt",
    *(f"model-{index:05d}-of-00007.safetensors" for index in range(1, 8)),
    "model.safetensors.index.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.json",
}
MAX_TRAJECTORIES = 40
MAX_MODEL_CALLS = 40 * 8
DISK_RESERVATION_BYTES = 128 * 1024**3
DISK_GUARD_BYTES = 64 * 1024**3
RAM_MIN_BYTES = 128 * 1024**3


class M3EvalError(RuntimeError):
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


def expected_grid(heldout_task_ids: list[str]) -> list[tuple[str, int, int]]:
    if len(heldout_task_ids) != 10 or len(set(heldout_task_ids)) != 10:
        raise M3EvalError("frozen Task86 split must contain ten unique heldout tasks")
    return [
        (task, seed, slot)
        for task in heldout_task_ids
        for seed, slot in ((311, 0), (311, 1), (313, 0), (313, 1))
    ]


def validate_frozen_grid(entries: list[dict[str, Any]], heldout_task_ids: list[str]) -> None:
    observed = [
        (str(row.get("task_id", "")), int(row.get("seed", -1)), int(row.get("slot", -1)))
        for row in entries
    ]
    if len(entries) != 40 or [int(row.get("order", -1)) for row in entries] != list(range(40)):
        raise M3EvalError("frozen Task86 evaluation entries must have order 0..39")
    if len(set(observed)) != 40 or observed != expected_grid(heldout_task_ids):
        raise M3EvalError("M3 evaluation grid differs from the exact frozen task/seed/slot order")


def validate_execution_plan_bindings(
    plan: dict[str, Any], evidence_hashes: list[str | None]
) -> str:
    """Validate the plan's canonical self-hash and all three runtime receipts."""
    embedded = plan.get("plan_sha256")
    if not isinstance(embedded, str) or not re.fullmatch(r"[0-9a-f]{64}", embedded):
        raise M3EvalError("execution plan has no valid embedded plan_sha256")
    unsigned_plan = {key: value for key, value in plan.items() if key != "plan_sha256"}
    if canonical_sha(unsigned_plan) != embedded:
        raise M3EvalError("execution plan embedded canonical self-hash is invalid")
    if len(evidence_hashes) != 3 or any(value != embedded for value in evidence_hashes):
        raise M3EvalError("GRPO claim/worker/exit do not bind the same execution plan")
    return embedded


def validate_m3_export_inventory(rows: list[dict[str, Any]], total_bytes: int) -> None:
    paths = [str(row.get("path", "")) for row in rows]
    if len(paths) != len(set(paths)) or set(paths) != TASK89_EXPECTED_EXPORT_FILES:
        missing = sorted(TASK89_EXPECTED_EXPORT_FILES - set(paths))
        unexpected = sorted(set(paths) - TASK89_EXPECTED_EXPORT_FILES)
        raise M3EvalError(f"M3 export file set mismatch: missing={missing}, unexpected={unexpected}")
    if any(int(row.get("size_bytes", 0)) <= 0 for row in rows):
        raise M3EvalError("M3 export inventory contains an empty or invalid file")
    if sum(int(row["size_bytes"]) for row in rows) != total_bytes or total_bytes <= 32_000_000_000:
        raise M3EvalError("M3 export inventory byte total is inconsistent or below the frozen size floor")
    if any(not re.fullmatch(r"[0-9a-f]{64}", str(row.get("sha256", ""))) for row in rows):
        raise M3EvalError("M3 export inventory contains an invalid file SHA256")


def validate_config_pair(m2_config: dict[str, Any], m3_config: dict[str, Any]) -> dict[str, Any]:
    if m2_config.get("model_type") != "qwen3" or m3_config.get("model_type") != "qwen3":
        raise M3EvalError("M2/M3 model_type must both be qwen3")
    differences = {
        key: {"M2": m2_config.get(key), "M3": m3_config.get(key)}
        for key in sorted(set(m2_config) | set(m3_config))
        if m2_config.get(key) != m3_config.get(key)
    }
    if m3_config.get("architectures") != ["FSDPQwen3ForCausalLM"]:
        raise M3EvalError("Task89 final export architecture label differs from the observed FSDP wrapper")
    if set(differences) != TASK89_CONFIG_METADATA_ONLY_FIELDS:
        raise M3EvalError(f"unexpected M2/M3 config differences: {sorted(differences)}")
    return differences


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise M3EvalError(f"cannot import module at {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_harness():
    if sha256_file(EVAL_HARNESS) != EXPECTED_EVAL_HARNESS_SHA256:
        raise M3EvalError("frozen M0/M2 evaluator adapter SHA256 changed")
    recovery = EVAL_HARNESS.parent / "recovery03"
    if str(recovery) not in sys.path:
        sys.path.insert(0, str(recovery))
    return load_module(EVAL_HARNESS, "task86_frozen_m0_m2_eval_harness")


def validate_task89_rollout_events(rollouts: list[dict[str, Any]], schedule_groups: list[list[dict[str, Any]]]) -> None:
    if len(schedule_groups) != 5 or len(rollouts) != 80:
        raise M3EvalError("Task89 training evidence must contain five batches and 80 rollouts")
    rollout_ids = [str(row.get("rollout_id", "")) for row in rollouts]
    slots = [(int(row.get("schedule_update", -1)), str(row.get("task_id", "")), int(row.get("sample_index", -1))) for row in rollouts]
    if any(not value for value in rollout_ids) or len(set(rollout_ids)) != 80 or len(set(slots)) != 80:
        raise M3EvalError("Task89 rollout IDs or update/task/sample slots are missing or duplicated")
    for update, group in enumerate(schedule_groups, start=1):
        task_ids = [str(row.get("task_id", "")) for row in group]
        if len(task_ids) != 4 or len(set(task_ids)) != 4 or any(int(row.get("schedule_update", -1)) != update for row in group):
            raise M3EvalError(f"Task89 frozen update {update} does not contain four unique task rows")
        expected = {(update, task_id, sample) for task_id in task_ids for sample in range(4)}
        observed = {slot for slot in slots if slot[0] == update}
        if observed != expected:
            raise M3EvalError(f"Task89 rollout slots differ from the frozen production schedule at update {update}")


def validate_task89_m3_metadata_view(
    *,
    source_root: Path,
    view_root: Path,
    attestation: dict[str, Any],
    source_rows: list[dict[str, Any]],
    source_tree_sha256: str,
    expected_source_tree_sha256: str,
    expected_view_config_sha256: str,
) -> dict[str, Any]:
    """Validate the already-frozen Qwen3 view without broadly allowing symlinks."""
    if source_root.is_symlink() or view_root.is_symlink() or not source_root.is_dir() or not view_root.is_dir():
        raise M3EvalError("Task89 M3 source/view root is absent or indirect")
    if attestation.get("status") != "TASK88_M3_METADATA_VIEW_PASS_NO_MODEL_LOAD":
        raise M3EvalError("frozen Task88 M3 metadata-view attestation status is invalid")
    if attestation.get("source_root") != str(source_root) or attestation.get("target_root") != str(view_root):
        raise M3EvalError("frozen Task88 M3 metadata-view attestation points at another source/view")
    if source_tree_sha256 != expected_source_tree_sha256 or attestation.get("source_tree_sha256") != expected_source_tree_sha256:
        raise M3EvalError("Task89 base M3 source tree differs from its frozen identity")
    if attestation.get("target_config_sha256") != expected_view_config_sha256:
        raise M3EvalError("Task89 base M3 native-view config hash differs from the frozen attestation")
    if attestation.get("changed_config_fields") != ["architectures"] or attestation.get("target_architectures") != ["Qwen3ForCausalLM"]:
        raise M3EvalError("Task89 base M3 view changed fields beyond the approved Qwen3 architecture label")
    if any(int(attestation.get(key, -1)) != 0 for key in ("model_loads", "forward_calls", "generation_requests", "optimizer_updates", "cuda_initialized")):
        raise M3EvalError("Task89 M3 metadata-view attestation reports model/runtime execution")

    rows = attestation.get("source_file_inventory")
    if not isinstance(rows, list) or len(rows) != 17:
        raise M3EvalError("Task89 M3 metadata-view attestation lacks the 17-file source inventory")
    def normalized(values: list[dict[str, Any]]) -> list[tuple[str, int, str]]:
        return sorted((str(row["path"]), int(row.get("size_bytes", row.get("size", -1))), str(row["sha256"])) for row in values)
    if normalized(rows) != normalized(source_rows):
        raise M3EvalError("Task89 M3 source tree files differ from the frozen metadata-view inventory")
    expected_names = {str(row["path"]) for row in rows}
    actual_entries = list(view_root.iterdir())
    if {entry.name for entry in actual_entries} != expected_names or len(actual_entries) != len(expected_names):
        raise M3EvalError("Task89 M3 native view has missing or unexpected directory entries")

    config_path = view_root / "config.json"
    if config_path.is_symlink() or not config_path.is_file() or sha256_file(config_path) != expected_view_config_sha256:
        raise M3EvalError("Task89 M3 native-view config is not the frozen regular-file architecture view")
    inventory_by_name = {str(row["path"]): row for row in rows}
    for name, row in inventory_by_name.items():
        source_path = source_root / name
        if source_path.is_symlink() or not source_path.is_file():
            raise M3EvalError(f"Task89 M3 source artifact is not a regular file: {name}")
        if sha256_file(source_path) != str(row["sha256"]) or source_path.stat().st_size != int(row.get("size_bytes", row.get("size", -1))):
            raise M3EvalError(f"Task89 M3 source artifact differs from its frozen inventory: {name}")
        view_path = view_root / name
        if name == "config.json":
            if sha256_file(source_path) != TASK89_BASE_M3_SOURCE_CONFIG_SHA256:
                raise M3EvalError("Task89 M3 source config hash differs from the frozen source config")
            continue
        if not view_path.is_symlink() or os.readlink(view_path) != str(source_path):
            raise M3EvalError(f"Task89 M3 view symlink is not bound to the exact source file: {name}")
        if view_path.resolve(strict=True) != source_path.resolve(strict=True):
            raise M3EvalError(f"Task89 M3 view symlink resolves outside its exact source file: {name}")

    return {
        "source_tree_sha256": source_tree_sha256,
        "view_attestation_sha256": TASK89_BASE_M3_VIEW_ATTESTATION_SHA256,
        "source_file_count": len(rows),
        "verified_exact_source_symlinks": len(rows) - 1,
        "view_config_sha256": expected_view_config_sha256,
        "allowed_config_difference": ["architectures"],
        "model_loads": 0,
        "cuda_initialized": False,
    }


def _verify_training(harness) -> dict[str, Any]:
    claim_path = TASK89_ROOT / "status/TASK89_GRPO_CLAIM.json"
    exit_path = TRAIN_ROOT / "WORKER_EXIT.json"
    boot_path = TRAIN_ROOT / "WORKER_BOOT.json"
    intent_path = TRAIN_ROOT / "DISPATCH_INTENT.json"
    accounting_path = TRAIN_ROOT / "metrics/accounting.jsonl"
    stderr_path = TRAIN_ROOT / "logs/trainer.stderr.log"
    resolved_path = TRAIN_CONFIG_PATH
    plan_path = TRAIN_PLAN_PATH
    required = (claim_path, exit_path, boot_path, intent_path, accounting_path, stderr_path, resolved_path, plan_path)
    if not all(path.is_file() for path in required):
        raise M3EvalError("one or more immutable Task89 training evidence files are missing")
    claim = json.loads(claim_path.read_text())
    exit_record = json.loads(exit_path.read_text())
    boot = json.loads(boot_path.read_text())
    intent = json.loads(intent_path.read_text())
    plan = json.loads(plan_path.read_text())
    resolved = json.loads(resolved_path.read_text())
    plan_file_sha = sha256_file(plan_path)
    plan_sha = validate_execution_plan_bindings(plan, [claim.get("execution_plan_sha256"), boot.get("plan_sha256"), exit_record.get("plan_sha256")])
    if plan_sha != TASK89_EXPECTED_PLAN_SHA256 or sha256_file(resolved_path) != TASK89_EXPECTED_CONFIG_SHA256:
        raise M3EvalError("Task89 execution plan or resolved config differs from the frozen run")
    if claim.get("status") != "TASK89_GRPO_CLAIM_CONSUMED" or claim.get("authorization_sha256") != TASK89_EXPECTED_AUTH_SHA256:
        raise M3EvalError("Task89 training claim/auth binding is invalid")
    if exit_record.get("status") != "TASK88_TRAINER_MAIN_RETURNED" or exit_record.get("terminal") is not True:
        raise M3EvalError("Task89 worker did not reach terminal trainer return")
    if plan.get("source_bundle_commit_sha") != TASK89_SOURCE_COMMIT or plan.get("arm") != "B":
        raise M3EvalError("Task89 source commit or Ray worker arm identity differs")
    if int(plan.get("updates", -1)) != 5 or int(plan.get("rollout_slots", -1)) != 80 or plan.get("no_retry_or_resume") is not True:
        raise M3EvalError("Task89 plan does not bind the one-shot 5-update/80-rollout budget")
    if plan.get("parquet_sha256") != TASK89_EXPECTED_PARQUET_SHA256 or plan.get("schedule_sha256") != TASK89_EXPECTED_SCHEDULE_SHA256:
        raise M3EvalError("Task89 training Parquet/schedule binding differs")
    if claim.get("m3_tree_sha256") != TASK89_BASE_M3_TREE_SHA256 or claim.get("learning_rate") != 3e-7 or int(claim.get("seed", -1)) != 17:
        raise M3EvalError("Task89 training claim does not bind the frozen M3/LR/seed")
    if not plan.get("config", {}).get("checks") or not all(v is True for v in plan["config"]["checks"].values()):
        raise M3EvalError("a frozen Task89 scientific/config check is not true")
    if intent.get("plan_sha256") != plan_sha or intent.get("authorization_sha256") != TASK89_EXPECTED_AUTH_SHA256:
        raise M3EvalError("Task89 dispatch intent does not bind the consumed authorization and plan")
    if any(value != 0 for key, value in intent.get("counters_before_claim", {}).items()):
        raise M3EvalError("Task89 dispatch intent did not start with zero execution counters")

    trainer = resolved.get("trainer", {})
    policy = trainer.get("policy", {})
    if policy.get("model", {}).get("path") != str(M2_ROOT):
        raise M3EvalError("Task89 GRPO was not initialized from the sealed Task86 M3 export")
    if float(policy.get("optimizer_config", {}).get("lr", -1)) != 3e-7 or int(trainer.get("seed", -1)) != 17:
        raise M3EvalError("Task89 resolved LR or seed differs from the frozen plan")
    if trainer.get("resume_mode") != "none" or trainer.get("resume_path") is not None:
        raise M3EvalError("Task89 optimizer/model resume was unexpectedly enabled")
    if trainer.get("algorithm", {}).get("advantage_estimator") != "grpo" or float(trainer.get("algorithm", {}).get("kl_loss_coef", -1)) != 0.001:
        raise M3EvalError("Task89 resolved algorithm/KL setting differs from the frozen GRPO contract")
    if trainer.get("terminal_rlsd", {}).get("enabled") is not False or trainer.get("turn_credit", {}).get("condition") != "grpo":
        raise M3EvalError("Task89 resolved method is not plain GRPO")
    if int(trainer.get("ckpt_interval", -1)) != 0 or int(trainer.get("hf_save_interval", 0)) != -1:
        raise M3EvalError("Task89 checkpoint/export policy differs from final-export-only")

    records = [json.loads(line) for line in accounting_path.read_text().splitlines() if line.strip()]
    batch = [row for row in records if row.get("event") == "rollout_batch_completed"]
    rollouts = [row for row in records if row.get("event") == "target_model_reward_rollout_completed"]
    requests = [row for row in records if row.get("event") == "target_model_generation_request_attempt"]
    exports = [row for row in records if row.get("event") == "final_semantic_export_written"]
    if len(batch) != 5 or len(rollouts) != 80 or len(requests) != 403 or len(exports) != 1:
        raise M3EvalError(f"Task89 accounting mismatch: batches={len(batch)}, rollouts={len(rollouts)}, requests={len(requests)}, exports={len(exports)}")
    if sum(int(row.get("target_model_reward_rollouts", 0)) for row in batch) != 80 or any(int(row.get("target_model_reward_rollouts", 0)) != 16 for row in batch):
        raise M3EvalError("Task89 rollout-batch accounting does not show five batches of 16")
    if any(int(row.get("critic_model_call_attempts", 0)) != 0 for row in batch):
        raise M3EvalError("critic calls were recorded in the plain-GRPO run")
    validate_task89_rollout_events(rollouts, plan.get("schedule", {}).get("actual_loader_groups", []))
    seeds = [int(row.get("request_seed", -1)) for row in requests]
    if any(seed < 0 for seed in seeds) or len(set(seeds)) != len(seeds):
        raise M3EvalError("Task89 generation request seeds are missing or duplicated")

    text = stderr_path.read_text(errors="replace")
    step_values = [int(value) for value in re.findall(r"'trainer/global_step':\s*(\d+)", text)]
    update_values = [float(value) for value in re.findall(r"'policy/policy_update_steps':\s*'([0-9.]+)'", text)]
    grad_values = [float(value) for value in re.findall(r"'raw_grad_norm':\s*([0-9.eE+-]+)", text)]
    kl_values = [float(value) for value in re.findall(r"'policy_kl':\s*([0-9.eE+-]+)", text)]
    if step_values != [1, 2, 3, 4, 5] or update_values != [1.0] * 5 or len(grad_values) != 5 or len(kl_values) != 5:
        raise M3EvalError(f"Task89 optimizer-update evidence mismatch: steps={step_values}, updates={update_values}")
    if not all(__import__("math").isfinite(value) for value in grad_values + kl_values):
        raise M3EvalError("Task89 optimizer diagnostics contain non-finite values")
    if "Training done!" not in text or "Successfully saved model weights." not in text:
        raise M3EvalError("Task89 trainer completion/final export receipt is missing")

    export_indexes = list((TRAIN_ROOT / "exports").rglob("model.safetensors.index.json"))
    if export_indexes != [M3_ROOT / "model.safetensors.index.json"]:
        raise M3EvalError(f"expected exactly one Task89 final export, found {export_indexes}")
    checkpoint_root = TRAIN_ROOT / "checkpoints"
    if checkpoint_root.exists() and any(checkpoint_root.rglob("*")):
        raise M3EvalError("unexpected intermediate Task89 checkpoint files exist")
    return {
        "status": "TASK89_GRPO_5_OF_5_UPDATES_80_OF_80_ROLLOUTS",
        "execution_plan_sha256": plan_sha,
        "execution_plan_file_sha256": plan_file_sha,
        "claim_sha256": sha256_file(claim_path),
        "worker_boot_sha256": sha256_file(boot_path),
        "worker_exit_sha256": sha256_file(exit_path),
        "dispatch_intent_sha256": sha256_file(intent_path),
        "accounting_sha256": sha256_file(accounting_path),
        "trainer_stderr_sha256": sha256_file(stderr_path),
        "resolved_config_sha256": sha256_file(resolved_path),
        "updates": step_values,
        "policy_update_steps_metric": update_values,
        "raw_grad_norm": grad_values,
        "policy_kl": kl_values,
        "training_rollouts": len(rollouts),
        "generation_request_attempts": len(requests),
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_evaluations_during_training": 0,
        "checkpoint_files": 0,
        "final_export": str(M3_ROOT),
        "optimizer_semantics_note": "This is a new five-update GRPO run from sealed Task86 M3 with a fresh optimizer, not a resumed continuous optimizer trajectory. Final tensor comparison verifies cumulative parameter change; no per-step parameter snapshots were configured.",
    }


def _safetensor_shapes(root: Path) -> tuple[dict[str, str], dict[str, tuple[int, ...]]]:
    from safetensors import safe_open

    index = json.loads((root / "model.safetensors.index.json").read_text())
    weight_map = index.get("weight_map", {})
    shapes: dict[str, tuple[int, ...]] = {}
    dtypes: dict[str, str] = {}
    for filename in sorted(set(weight_map.values())):
        with safe_open(str(root / filename), framework="pt", device="cpu") as shard:
            for key in shard.keys():
                shapes[key] = tuple(shard.get_slice(key).get_shape())
                dtypes[key] = str(shard.get_slice(key).get_dtype())
    if set(shapes) != set(weight_map):
        raise M3EvalError(f"safetensors index/header key mismatch at {root}")
    return dtypes, shapes


def _bfloat16_parameter_delta(m2_root: Path, m3_root: Path) -> dict[str, Any]:
    """Compare the saved M3 tensors after the frozen evaluation BF16 cast."""
    import torch
    from safetensors import safe_open

    idx0 = json.loads((m2_root / "model.safetensors.index.json").read_text())["weight_map"]
    idx1 = json.loads((m3_root / "model.safetensors.index.json").read_text())["weight_map"]
    if set(idx0) != set(idx1):
        raise M3EvalError("M2/M3 safetensors tensor key sets differ")
    readers0 = {f: safe_open(str(m2_root / f), framework="pt", device="cpu") for f in set(idx0.values())}
    readers1 = {f: safe_open(str(m3_root / f), framework="pt", device="cpu") for f in set(idx1.values())}
    for reader in (*readers0.values(), *readers1.values()):
        reader.__enter__()
    changed_tensors = changed_elements = total_elements = 0
    max_abs_delta = delta_sq = 0.0
    try:
        with torch.no_grad():
            for key in sorted(idx0):
                a = readers0[idx0[key]].get_tensor(key).to(torch.bfloat16).reshape(-1)
                b = readers1[idx1[key]].get_tensor(key).to(torch.bfloat16).reshape(-1)
                if a.numel() != b.numel():
                    raise M3EvalError(f"M2/M3 tensor element-count mismatch: {key}")
                changed_this_tensor = 0
                total_elements += a.numel()
                for start in range(0, a.numel(), 1_000_000):
                    d = b[start:start + 1_000_000].float() - a[start:start + 1_000_000].float()
                    changed_this_tensor += int(torch.count_nonzero(d).item())
                    if d.numel():
                        max_abs_delta = max(max_abs_delta, float(torch.max(torch.abs(d)).item()))
                        delta_sq += float(torch.sum(d.double() * d.double()).item())
                changed_elements += changed_this_tensor
                changed_tensors += int(changed_this_tensor > 0)
                del a, b
    finally:
        for reader in (*readers0.values(), *readers1.values()):
            reader.__exit__(None, None, None)
    if changed_elements == 0:
        raise M3EvalError("M3 equals M2 after the frozen BF16 evaluation cast")
    return {
        "comparison": "M3 and M2 safetensors cast to bfloat16, elementwise exact comparison",
        "tensor_keys": len(idx0),
        "total_elements": total_elements,
        "changed_tensors": changed_tensors,
        "changed_elements": changed_elements,
        "changed_fraction": changed_elements / total_elements,
        "max_abs_delta": max_abs_delta,
        "delta_l2": delta_sq ** 0.5,
        "no_model_forward_or_gpu_used": True,
    }


def _check_m3_model(harness, *, include_parameter_delta: bool) -> dict[str, Any]:
    from transformers import AutoConfig, AutoTokenizer
    if not M3_ROOT.is_dir() or M3_ROOT.is_symlink() or M3_ROOT.resolve(strict=True) != M3_ROOT:
        raise M3EvalError("M3 export root is absent, indirect, or a symlink")
    m2_config = json.loads((M2_ROOT / "config.json").read_text())
    m3_config = json.loads((M3_ROOT / "config.json").read_text())
    config_differences = validate_config_pair(m2_config, m3_config)
    if m3_config.get("vocab_size") != m2_config.get("vocab_size") or m3_config.get("hidden_size") != m2_config.get("hidden_size"):
        raise M3EvalError("M3 Qwen3 architecture dimensions differ from M2")
    m2_dtypes, m2_shapes = _safetensor_shapes(M2_ROOT)
    m3_dtypes, m3_shapes = _safetensor_shapes(M3_ROOT)
    if m2_shapes != m3_shapes:
        raise M3EvalError("M2/M3 tensor names or shapes differ")
    if set(m2_dtypes.values()) != {"F32"} or set(m3_dtypes.values()) != {"F32"}:
        raise M3EvalError("Task89 expects F32 safetensors in both sealed M3 input and Task89 export")

    if sha256_file(TASK89_BASE_M3_VIEW_ATTESTATION) != TASK89_BASE_M3_VIEW_ATTESTATION_SHA256:
        raise M3EvalError("Task89 base M3 metadata-view attestation SHA256 mismatch")
    base_attestation = json.loads(TASK89_BASE_M3_VIEW_ATTESTATION.read_text(encoding="utf-8"))
    base_rows, base_total_bytes, base_tree_sha = harness.task86_pf.task86_merged_tree_inventory(TASK89_BASE_M3_SOURCE_ROOT)
    base_view = validate_task89_m3_metadata_view(
        source_root=TASK89_BASE_M3_SOURCE_ROOT,
        view_root=TASK89_BASE_M3_ROOT,
        attestation=base_attestation,
        source_rows=base_rows,
        source_tree_sha256=base_tree_sha,
        expected_source_tree_sha256=TASK89_BASE_M3_TREE_SHA256,
        expected_view_config_sha256=TASK89_BASE_M3_VIEW_CONFIG_SHA256,
    )
    if base_total_bytes != int(base_attestation.get("source_total_bytes", -1)):
        raise M3EvalError("Task89 M3 source byte total differs from its frozen metadata-view attestation")

    rows, total_bytes, tree_sha = harness.task86_pf.task86_merged_tree_inventory(M3_ROOT)
    validate_m3_export_inventory(rows, total_bytes)
    index_path = M3_ROOT / "model.safetensors.index.json"
    index_sha = sha256_file(index_path)
    index = json.loads(index_path.read_text())
    if len(index.get("weight_map", {})) != len(m3_shapes) or len(set(index["weight_map"].values())) != 7:
        raise M3EvalError("M3 index does not cover the expected seven shards and tensor set")
    config = AutoConfig.from_pretrained(str(M3_ROOT), local_files_only=True, trust_remote_code=False)
    tokenizer = AutoTokenizer.from_pretrained(str(M3_ROOT), local_files_only=True, use_fast=True, trust_remote_code=False)
    if config.model_type != "qwen3" or len(tokenizer) != 151669:
        raise M3EvalError("M3 local-only HF config/tokenizer preflight failed")
    return {
        "path": str(M3_ROOT),
        "tree_sha256": tree_sha,
        "config_sha256": sha256_file(M3_ROOT / "config.json"),
        "index_sha256": index_sha,
        "inventory_file_count": len(rows),
        "inventory_bytes": total_bytes,
        "safetensors_tensor_count": len(m3_shapes),
        "shard_count": len(set(index["weight_map"].values())),
        "tensor_shape_match_to_m2": True,
        "stored_dtypes": sorted(set(m3_dtypes.values())),
        "config_differences_from_m2": config_differences,
        "local_auto_config_tokenizer_pass": True,
        "task89_initialization_m3_metadata_view": base_view,
        "parameter_delta_bf16": _bfloat16_parameter_delta(M2_ROOT, M3_ROOT) if include_parameter_delta else None,
        "inventory_rows": rows,
    }


def _check_tokenizer_prompts(harness, split, rows) -> dict[str, Any]:
    from transformers import AutoTokenizer
    from formal_v22_stage0a_action_format import ModeAwareTokenizer

    roots = {
        "M0": harness.EXPECTED_MODELS["M0"]["path"],
        "M2": M2_ROOT,
        "M3": M3_ROOT,
    }
    files = ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja", "special_tokens_map.json", "added_tokens.json", "vocab.json", "merges.txt")
    file_hashes = {}
    for name, root in roots.items():
        file_hashes[name] = {}
        for filename in files:
            path = root / filename
            if not path.is_file():
                raise M3EvalError(f"tokenizer asset missing for {name}: {filename}")
            file_hashes[name][filename] = sha256_file(path)
    if not (file_hashes["M0"] == file_hashes["M2"] == file_hashes["M3"]):
        raise M3EvalError("M0/M2/M3 tokenizer and chat-template assets are not byte-identical")

    tokenizers = {}
    for name, root in roots.items():
        raw = AutoTokenizer.from_pretrained(str(root), local_files_only=True, use_fast=True, trust_remote_code=False)
        raw.padding_side = "left"
        tokenizers[name] = ModeAwareTokenizer(raw, "current_thinking")
    lengths = {}
    for task in split["heldout_eval_task_ids"]:
        prompt = rows[task]["prompt"]
        ids = {name: tok.apply_chat_template(prompt, add_generation_prompt=False, tokenize=True) for name, tok in tokenizers.items()}
        if not ids["M0"] or len(ids["M0"]) > 36_608 or not (ids["M0"] == ids["M2"] == ids["M3"]):
            raise M3EvalError(f"M3 rendered heldout prompt IDs differ or exceed budget: {task}")
        lengths[task] = len(ids["M0"])
    return {"tokenizer_file_sha256": file_hashes["M3"], "prompt_task_count": len(lengths), "prompt_token_ids_equal_m0_m2_m3": True, "prompt_lengths": lengths}


def collect_gates(*, include_parameter_delta: bool) -> tuple[dict[str, Any], dict[str, Any], Any, dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]:
    harness = _load_harness()
    core, runtime, old_report, built_manifest = harness._prepare_runtime_and_probe(run_probe=False)
    frozen_manifest_sha = sha256_file(FROZEN_EVAL_MANIFEST)
    if frozen_manifest_sha != EXPECTED_FROZEN_EVAL_MANIFEST_SHA256:
        raise M3EvalError("frozen Task86 M0/M2 evaluation manifest SHA256 changed")
    frozen_manifest = json.loads(FROZEN_EVAL_MANIFEST.read_text(encoding="utf-8"))
    if built_manifest != frozen_manifest:
        raise M3EvalError("reconstructed M0/M2 manifest differs from frozen manifest bytes")
    split, _, rows, _ = harness._load_rows_and_manifests()
    validate_frozen_grid(frozen_manifest.get("entries", []), split["heldout_eval_task_ids"])
    if frozen_manifest.get("evaluation", {}).get("trajectory_count_per_model") != 40:
        raise M3EvalError("frozen evaluation protocol does not specify 40 trajectories per condition")
    for condition in ("M0", "M2"):
        summary_path = harness.RUNS_ROOT / condition / "summary.json"
        summary = json.loads(summary_path.read_text())
        if summary.get("status") != f"TASK86_{condition}_EVAL_COMPLETE" or summary.get("completed_trajectories") != 40:
            raise M3EvalError(f"{condition} frozen evaluation is not complete at 40/40")
    training = _verify_training(harness)
    model = _check_m3_model(harness, include_parameter_delta=include_parameter_delta)
    tokenizer = _check_tokenizer_prompts(harness, split, rows)

    import torch
    from transformers import AutoConfig
    from vllm.model_executor.models import ModelRegistry
    if torch.cuda.is_initialized():
        raise M3EvalError("model-free M3 preflight unexpectedly initialized CUDA")
    original_config = AutoConfig.from_pretrained(str(M3_ROOT), local_files_only=True, trust_remote_code=False)
    _, original_resolved_arch = ModelRegistry.inspect_model_cls(original_config.architectures)
    _, override_resolved_arch = ModelRegistry.inspect_model_cls(TASK89_VLLM_HF_OVERRIDES["architectures"])
    if original_resolved_arch != "TransformersForCausalLM" or override_resolved_arch != "Qwen3ForCausalLM":
        raise M3EvalError(f"unexpected vLLM architecture resolution: raw={original_resolved_arch}, normalized={override_resolved_arch}")
    resources = harness._resource_snapshot()
    m3_preflight = {
        "status": "TASK89_EVAL_PREFLIGHT_PASS_NO_MODEL_CALL",
        "condition": TASK89_CONDITION,
        "evaluation_manifest_sha256": frozen_manifest_sha,
        "task89_training_parquet_sha256": TASK89_EXPECTED_PARQUET_SHA256,
        "task86_evaluation_source_parquet_sha256": harness.EXPECTED_TRAIN_PARQUET_SHA256,
        "n20_eval_core_sha256": EXPECTED_N20_EVAL_CORE_SHA256,
        "evaluator_harness_sha256": EXPECTED_EVAL_HARNESS_SHA256,
        "task89_eval_adapter_sha256": sha256_file(Path(__file__).resolve()),
        "model": {key: value for key, value in model.items() if key != "inventory_rows"},
        "tokenizer_prompt_identity": tokenizer,
        "training_evidence": training,
        "runtime": runtime,
        "vllm_architecture_resolution": {
            "raw_export_architecture": original_config.architectures,
            "raw_resolution": original_resolved_arch,
            "hf_overrides": TASK89_VLLM_HF_OVERRIDES,
            "normalized_resolution": override_resolved_arch,
            "reason": "M3 config records the FSDP wrapper class; weights/index shapes and qwen3 model_type match M2. Override selects the same native Qwen3 vLLM architecture used for M0/M2, without modifying model files or weights.",
        },
        "trajectory_count": MAX_TRAJECTORIES,
        "maximum_model_calls": MAX_MODEL_CALLS,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluations": 0,
        "evaluation_settings_sha256": canonical_sha(frozen_manifest["evaluation"]),
        "evaluation_settings": frozen_manifest["evaluation"],
        "resource_snapshot_sha256": canonical_sha(resources),
        "free_bytes": resources["disk_free_bytes"],
        "resource_snapshot": resources,
        "cuda_initialized": torch.cuda.is_initialized(),
        "created_unix": time.time(),
    }
    return m3_preflight, resources, core, frozen_manifest, split, rows


def _ensure_fresh_paths(*, require_preflight: bool) -> None:
    if RUN_ROOT.exists() or RUN_ROOT.is_symlink() or CLAIM_PATH.exists() or CLAIM_PATH.is_symlink():
        raise M3EvalError("Task89 evaluation run/claim already exists; no retry or resume")
    if require_preflight:
        if not PREFLIGHT_PATH.is_file() or not RESOURCE_PREFLIGHT_PATH.is_file():
            raise M3EvalError("fresh Task89 evaluation preflight and resource evidence are required")
        if RESOURCE_LAUNCH_PATH.exists():
            raise M3EvalError("launch resource snapshot already exists; Task89 evaluation one-shot boundary is consumed")
    elif STATUS_ROOT.exists() or STATUS_ROOT.is_symlink() or PREFLIGHT_PATH.exists() or RESOURCE_PREFLIGHT_PATH.exists():
        raise M3EvalError("Task89 preflight output already exists; refusing to overwrite or repeat preparation")


def mode_preflight() -> None:
    _ensure_fresh_paths(require_preflight=False)
    preflight, resources, _, _, _, _ = collect_gates(include_parameter_delta=True)
    resource_sha = canonical_sha(resources)
    preflight["resource_snapshot_sha256"] = resource_sha
    preflight["free_bytes"] = resources["disk_free_bytes"]
    preflight["task89_evaluator_adapter_sha256"] = sha256_file(Path(__file__).resolve())
    resource_sha_file = exclusive_json(RESOURCE_PREFLIGHT_PATH, resources)
    preflight["resource_snapshot_file_sha256"] = resource_sha_file
    preflight["preflight_sha256"] = canonical_sha({k: v for k, v in preflight.items() if k not in {"preflight_sha256", "created_unix"}})
    exclusive_json(PREFLIGHT_PATH, preflight)
    print(json.dumps({"status": preflight["status"], "preflight_sha256": preflight["preflight_sha256"], "resource_snapshot_sha256": resource_sha, "free_bytes": resources["disk_free_bytes"], "projected_free_after_reservation_bytes": resources["disk_projected_after_reservation_bytes"], "gpu_count": len(resources["gpus"]), "rollouts": MAX_TRAJECTORIES, "optimizer_updates": 0, "cuda_initialized": preflight["cuda_initialized"]}, sort_keys=True, indent=2), flush=True)


def _static_preflight(preflight: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in preflight.items() if k not in {"created_unix", "free_bytes", "resource_snapshot", "resource_snapshot_sha256", "resource_snapshot_file_sha256", "preflight_sha256", "evaluator_script_sha256"}}


def mode_launch() -> None:
    _ensure_fresh_paths(require_preflight=True)
    recorded = json.loads(PREFLIGHT_PATH.read_text())
    saved_resource = json.loads(RESOURCE_PREFLIGHT_PATH.read_text())
    fresh, resources, core, manifest, split, rows = collect_gates(include_parameter_delta=False)
    # The large tensor-delta calculation is bound to the exact M2/M3 tree hashes
    # in the saved preflight. Reuse that attestation only after byte identities
    # and all other static gates have been independently rechecked.
    fresh["model"]["parameter_delta_bf16"] = recorded["model"]["parameter_delta_bf16"]
    fresh["resource_snapshot_sha256"] = recorded["resource_snapshot_sha256"]
    fresh["resource_snapshot_file_sha256"] = recorded["resource_snapshot_file_sha256"]
    fresh["free_bytes"] = recorded["free_bytes"]
    fresh["evaluator_script_sha256"] = EXPECTED_EVAL_HARNESS_SHA256
    fresh["task89_evaluator_adapter_sha256"] = sha256_file(Path(__file__).resolve())
    fresh["preflight_sha256"] = recorded["preflight_sha256"]
    if _static_preflight(fresh) != _static_preflight(recorded):
        raise M3EvalError("fresh Task89 model/training/tokenizer/manifest identity differs from sealed preflight")
    if canonical_sha(saved_resource) != recorded["resource_snapshot_sha256"]:
        raise M3EvalError("stored M3 resource preflight checksum is invalid")
    if resources["disk_free_bytes"] < DISK_RESERVATION_BYTES + DISK_GUARD_BYTES:
        raise M3EvalError("fresh Task89 evaluation disk reservation plus 64-GiB guard failed")

    # Resolve every Python-level setting before the one-shot claim is written.
    entries = manifest["entries"]
    heldout_rows = {task: rows[task] for task in split["heldout_eval_task_ids"]}
    runtime = fresh["runtime"]
    model_identity = {
        "path": str(M3_ROOT),
        "tree_sha256": fresh["model"]["tree_sha256"],
        "config_sha256": fresh["model"]["config_sha256"],
        "initialization_m3_tree_sha256": TASK89_BASE_M3_TREE_SHA256,
        "task89_new_grpo_updates": 5,
        "fresh_optimizer": True,
        "parent_training_evidence": {
            "task86_m3_initialization_tree_sha256": TASK89_BASE_M3_TREE_SHA256,
            "task89_grpo_run_root": str(TRAIN_ROOT),
            "task89_grpo_claim_sha256": fresh["training_evidence"]["claim_sha256"],
            "task89_execution_plan_sha256": fresh["training_evidence"]["execution_plan_sha256"],
            "task89_resolved_config_sha256": fresh["training_evidence"]["resolved_config_sha256"],
            "task89_schedule_sha256": TASK89_EXPECTED_SCHEDULE_SHA256,
            "task89_training_rollouts": 80,
            "task89_generation_request_attempts": fresh["training_evidence"]["generation_request_attempts"],
            "task89_accounting_sha256": fresh["training_evidence"]["accounting_sha256"],
            "task89_trainer_stderr_sha256": fresh["training_evidence"]["trainer_stderr_sha256"],
            "task89_parameter_delta_after_bfloat16_cast": fresh["model"]["parameter_delta_bf16"],
            "lineage_note": "Task89 is a separate fresh-optimizer five-update GRPO run from the sealed Task86 M3 export; it is not a resumed continuous Task86 optimizer trajectory.",
        },
    }
    preflight_for_core = dict(recorded)
    preflight_for_core["free_bytes"] = resources["disk_free_bytes"]
    preflight_for_core["evaluator_script_sha256"] = EXPECTED_EVAL_HARNESS_SHA256
    core.MODEL = M3_ROOT
    core.RUN_DIR = RUN_ROOT
    core.PREFLIGHT_PATH = PREFLIGHT_PATH
    core.CONDITION = TASK89_CONDITION
    core.SUMMARY_STATUS = TASK89_SUMMARY_STATUS
    core.EVALUATION_SCOPE = TASK89_EVAL_SCOPE
    core.PARENT_TRAINING_UPDATES = 5
    core.CHECKPOINT_TREE_SHA256 = model_identity["tree_sha256"]
    core.PARENT_TRAINING_EVIDENCE = model_identity["parent_training_evidence"]
    core.EXPECTED_MANIFEST_SHA256 = EXPECTED_FROZEN_EVAL_MANIFEST_SHA256
    core.EXPECTED_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
    core.EXPECTED_MODEL_CONFIG_SHA256 = model_identity["config_sha256"]
    core.DISK_GUARD_BYTES = DISK_GUARD_BYTES
    core.VLLM_HF_OVERRIDES = TASK89_VLLM_HF_OVERRIDES
    core.EVALUATION_RUNTIME_EVIDENCE = {
        "task89_eval_adapter_sha256": sha256_file(Path(__file__).resolve()),
        "task89_training_plan_sha256": TASK89_EXPECTED_PLAN_SHA256,
        "task86_frozen_manifest_sha256": EXPECTED_FROZEN_EVAL_MANIFEST_SHA256,
        "pinned_n20_evaluator_core_sha256": EXPECTED_N20_EVAL_CORE_SHA256,
        "runtime": runtime,
        "resource_snapshot_before_claim_sha256": canonical_sha(resources),
        "vllm_hf_overrides": TASK89_VLLM_HF_OVERRIDES,
    }
    core.MAX_INPUT_TOKENS = 36_608
    core.MAX_GENERATE_TOKENS_PER_TURN = 4_096
    core.MAX_TURNS = 8
    core.MAX_OUTPUT_CHARS = 20_000
    core.MODEL_CALL_CEILING = MAX_MODEL_CALLS

    if STATUS_ROOT.is_symlink() or RUN_ROOT.parent.is_symlink():
        raise M3EvalError("Task89 output roots must not be symlinks")
    if not core.PREFLIGHT_PATH.is_file() or sha256_file(core.PREFLIGHT_PATH) != sha256_file(PREFLIGHT_PATH):
        raise M3EvalError("Task89 durable preflight changed immediately before claim")
    resource_file_sha = exclusive_json(RESOURCE_LAUNCH_PATH, resources)
    claim = {
        "status": "TASK89_EVAL_CLAIM_CONSUMED",
        "condition": TASK89_CONDITION,
        "authorization": "Task89 Issue #4 conditional authorization for one frozen Task86 40-slot DEV evaluation after the 5/5, 80/80 and export gates pass",
        "evaluation_manifest_sha256": EXPECTED_FROZEN_EVAL_MANIFEST_SHA256,
        "preflight_sha256": sha256_file(PREFLIGHT_PATH),
        "task89_eval_adapter_sha256": sha256_file(Path(__file__).resolve()),
        "evaluator_harness_sha256": EXPECTED_EVAL_HARNESS_SHA256,
        "evaluator_core_sha256": EXPECTED_N20_EVAL_CORE_SHA256,
        "model": model_identity,
        "resource_snapshot_sha256": canonical_sha(resources),
        "resource_snapshot_file_sha256": resource_file_sha,
        "trajectory_target": MAX_TRAJECTORIES,
        "max_generation_requests": MAX_MODEL_CALLS,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "no_retry_or_resume": True,
        "consumed_unix": time.time(),
    }
    claim_sha = hashlib.sha256((json.dumps(claim, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")).hexdigest()
    core.EVALUATION_RUNTIME_EVIDENCE["claim_sha256"] = claim_sha
    # Claim is the final persistent action before entering the frozen evaluator.
    actual_claim_sha = exclusive_json(CLAIM_PATH, claim)
    if actual_claim_sha != claim_sha:
        raise M3EvalError("durable Task89 claim hash mismatch; claim remains consumed, do not retry")
    core.run_base(manifest, entries, heldout_rows, preflight_for_core)
    summary = json.loads((RUN_ROOT / "summary.json").read_text())
    if summary.get("status") != TASK89_SUMMARY_STATUS or summary.get("completed_trajectories") != 40:
        raise M3EvalError("Task89 one-shot evaluation did not produce exactly 40 completed trajectories")
    if int(summary.get("model_calls", -1)) > MAX_MODEL_CALLS:
        raise M3EvalError("Task89 evaluation exceeded its 320-request ceiling")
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
        print(json.dumps({"status": "TASK89_EVAL_FAIL_CLOSED", "error_type": type(exc).__name__, "error": str(exc)}, sort_keys=True), file=sys.stderr, flush=True)
        raise
