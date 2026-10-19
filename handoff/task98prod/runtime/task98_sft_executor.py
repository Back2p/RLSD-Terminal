#!/usr/bin/env python3
"""Task98 production SFT executor, bound to the frozen expanded dataset/M0.

Importing this module is model-free. Production model construction is reachable
only from ``--mode worker`` after the Task98-PROD chain claim has been consumed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any, Mapping

HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parents[1] / "task98r" / "runtime"
HANDOFF = HERE.parents[1]
TASK98_BATCH_RUNTIME = HANDOFF / "task98" / "runtime"
for _path in (str(HERE), str(RUNTIME), str(TASK98_BATCH_RUNTIME)):
    if _path not in sys.path:
        sys.path.insert(0, _path)
# Prefer the Task98-PROD instrumented copy over the reviewed component copy.
sys.path.remove(str(HERE)) if str(HERE) in sys.path else None
sys.path.insert(0, str(HERE))

from task98_identity import (
    DATASET_SHA256, MANIFEST_SHA256, M0_CONFIG_SHA256, M0_RECEIPT_SHA256,
    M0_TREE_SHA256, sha256_file, validate_task98_frozen_data,
    validate_task98_sft_config, verify_m0_tree,
)
from task98_sft_runtime import build_task98_training_dataset, make_resolved_training_plan

PINNED_PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
M0_ROOT = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17")
M0_RECEIPT = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/TASK83_MERGE_RECOVERY_RECEIPT_V2.json")
M0_CONFIG = M0_ROOT / "config.json"
DATASET = Path("/mnt/data/ywj/task97_expanded_sft_grpo_20261019/preflight_20261019T1500Z/selected_dataset/task97_sft_examples.jsonl")
DATA_MANIFEST = DATASET.with_name("task97_sft_data_manifest.json")
TASK98_CONFIG = HANDOFF / "task98r" / "config" / "task98_sft_config.json"
SCIENCE_CONFIG = HERE.parent / "config" / "task98_prod_science.json"
OVERLAY = Path("/mnt/data/ywj/task86_sft_grpo_20261018/runtime/recovery03/python_overlay")
PATCHED_TRAINER = OVERLAY / "transformers/trainer.py"
PATCHED_TRAINER_SHA256 = "5439ffe070b77685d77dc236356d0e8631c4ae0de4f0250f61ae5ef259aa1e88"
BASE_TRAINER_SHA256 = "59bfefda3c026dbf3c05ba1ff235ca2b9e044bc6c2c4f0603ac165218fd7812d"
TRANSFORMERS_PATCH_SHA256 = "8eed6017af279f169270889a13daecb4aac9a10178a16497db0d82e34660d9ee"
TRANSFORMERS_OVERLAY_SHA256 = "6baace54ec6cae370cd0074079a774edb9e11d3ed7ca864ad1891be2bb05d912"
WORLD_SIZE = 8
MAX_WALL_SECONDS = 4 * 60 * 60


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value).rstrip(b"\n")).hexdigest()


def register_applied_optimizer_step_hook(optimizer: Any, hook: Any) -> tuple[Any, dict[str, str]]:
    """Attach PyTorch's applied-step hook to the object that owns its registry.

    Accelerate 1.8.1 exposes ``register_step_post_hook`` on
    ``AcceleratedOptimizer``, but the wrapper does not initialize PyTorch's
    ``_optimizer_step_post_hooks`` registry. Its ``step`` method delegates to
    the wrapped torch optimizer, so register on that underlying optimizer.
    """
    hook_target = getattr(optimizer, "optimizer", None)
    if hook_target is None:
        hook_target = optimizer
    register_hook = getattr(hook_target, "register_step_post_hook", None)
    if not callable(register_hook):
        raise RuntimeError("Task98 optimizer lacks a non-invasive underlying post-step hook")
    handle = register_hook(hook)
    return handle, {
        "wrapper_type": f"{type(optimizer).__module__}.{type(optimizer).__qualname__}",
        "hook_target_type": f"{type(hook_target).__module__}.{type(hook_target).__qualname__}",
    }


def write_exclusive(path: Path, raw: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    dfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)
    return hashlib.sha256(raw).hexdigest()


def tree_identity(root: Path) -> dict[str, Any]:
    target = Path(root)
    if target.is_symlink() or not target.is_dir():
        raise ValueError("Task98 SFT artifact root must be a real directory")
    files = []
    for path in sorted(target.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"symlink in Task98 SFT artifact: {path}")
        if path.is_file():
            files.append({"path": path.relative_to(target).as_posix(),
                          "size_bytes": path.stat().st_size,
                          "sha256": sha256_file(path)})
    if not files:
        raise ValueError("Task98 SFT artifact tree is empty")
    return {"algorithm": "task98_sorted_sha256_file_inventory_v1",
            "tree_sha256": canonical_sha(files), "files": files,
            "bytes": sum(row["size_bytes"] for row in files)}


def validate_worker_inputs(*, claim_path: Path, adapter_root: Path,
                           events_path: Path, require_claim: bool = True) -> dict[str, Any]:
    claim_digest = os.environ.get("TASK98_PROD_TRAIN_CLAIM_SHA256")
    if require_claim and claim_digest != sha256_file(claim_path):
        raise PermissionError("SFT worker is not bound to the consumed Task98-PROD claim")
    if sha256_file(TASK98_CONFIG) != os.environ.get("TASK98_SFT_CONFIG_SHA256"):
        raise ValueError("Task98 SFT config changed after authorization")
    config = validate_task98_sft_config(TASK98_CONFIG)
    rows, identity = validate_task98_frozen_data(DATASET, DATA_MANIFEST)
    model = verify_m0_tree(M0_ROOT, M0_RECEIPT, M0_CONFIG)
    if (identity["dataset_sha256"], identity["manifest_sha256"], model["model_tree_sha256"],
            model["receipt_sha256"], model["config_sha256"]) != (
                DATASET_SHA256, MANIFEST_SHA256, M0_TREE_SHA256, M0_RECEIPT_SHA256, M0_CONFIG_SHA256):
        raise ValueError("Task98 worker frozen input identities differ from Task98 contract")
    if adapter_root.exists() or adapter_root.is_symlink() or events_path.exists() or events_path.is_symlink():
        raise FileExistsError("Task98 SFT output already exists; no resume/retry")
    dataset, loader = build_task98_training_dataset(rows, world_size=WORLD_SIZE)
    if (loader["real_examples"], loader["padding_rows"], loader["dataset_rows"], loader["action_tokens"]) != (265, 7, 272, 26654):
        raise ValueError("Task98 production Dataset/collator input identity mismatch")
    return {"dataset": identity, "m0": model, "loader": loader,
            "config_sha256": config["config_sha256"], "dataset_object": dataset}


def _append_event(path: Path, event: Mapping[str, Any]) -> None:
    raw = canonical_bytes(dict(event))
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, raw)
        os.fsync(fd)
    finally:
        os.close(fd)


def _parameter_digest(model: Any, torch: Any) -> dict[str, Any]:
    digest = hashlib.sha256()
    count = 0
    elements = 0
    for name, parameter in sorted(model.named_parameters(), key=lambda item: item[0]):
        if not parameter.requires_grad:
            continue
        local = parameter.detach().to(device="cpu").contiguous()
        digest.update(name.encode("utf-8") + b"\0")
        digest.update(str(local.dtype).encode() + b"\0")
        digest.update(local.view(torch.uint16).numpy().tobytes() if local.dtype == torch.bfloat16
                      else local.numpy().tobytes())
        count += 1
        elements += local.numel()
    return {"sha256": digest.hexdigest(), "trainable_tensor_count": count,
            "trainable_elements": elements}


def _validate_batch_audits(run_root: Path) -> dict[str, Any]:
    observed: dict[str, tuple[int, bool, int]] = {}
    per_rank: dict[str, int] = {}
    for rank in range(WORLD_SIZE):
        path = run_root / f"batch_audit.rank{rank}.jsonl"
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"missing Task98 per-rank batch audit: rank={rank}")
        count = 0
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            row = json.loads(line)
            count += 1
            ids = row.get("example_ids")
            weights = row.get("sample_weights")
            pads = row.get("padding_flags")
            tokens = row.get("action_token_counts")
            if not (isinstance(ids, list) and len(ids) > 0 and
                    len(ids) == len(weights) == len(pads) == len(tokens)):
                raise RuntimeError(f"malformed Task98 batch audit rank={rank} line={line_number}")
            for example_id, weight, padding, token_count in zip(ids, weights, pads, tokens):
                if not isinstance(example_id, str) or not example_id or example_id in observed:
                    raise RuntimeError("Task98 production DataLoader duplicated/missed row identity")
                if weight not in (0.0, 1.0) or bool(padding) != (weight == 0.0) or int(token_count) <= 0:
                    raise RuntimeError("Task98 production loss path changed padding weight or Action mask")
                observed[example_id] = (int(weight), bool(padding), int(token_count))
        per_rank[str(rank)] = count
        if count != 34:
            raise RuntimeError(f"Task98 Trainer rank {rank} did not receive 34 distinct training batches")
    positive = [item for item in observed.values() if item[0] == 1]
    padding = [item for item in observed.values() if item[0] == 0]
    if len(observed) != 272 or len(positive) != 265 or len(padding) != 7:
        raise RuntimeError("Task98 real Trainer did not consume exactly 265 positive + 7 zero-weight rows")
    positive_action_tokens = sum(item[2] for item in positive)
    padding_action_tokens = sum(item[2] for item in padding)
    if positive_action_tokens != 26654 or padding_action_tokens <= 0:
        raise RuntimeError("Task98 production batch audit differs from the frozen Action-token/padding contract")
    return {"unique_rows_seen": len(observed), "positive_rows": len(positive),
            "zero_weight_padding_rows": len(padding), "rank_batch_counts": per_rank,
            "action_tokens_seen": positive_action_tokens,
            "padding_rows_action_tokens_excluded_from_loss": padding_action_tokens}


def _validate_training_events(events_path: Path, expected_updates: int = 34) -> dict[str, Any]:
    rows = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line]
    plans = [row for row in rows if row.get("event") == "trainer_resolved_plan"]
    steps = [row for row in rows if row.get("event") == "optimizer_step_end"]
    applies = [row for row in rows if row.get("event") == "optimizer_step_applies"]
    before = [row for row in rows if row.get("event") == "parameters_before_train"]
    after = [row for row in rows if row.get("event") == "parameters_after_train"]
    logs = [row for row in rows if row.get("event") == "trainer_log"]
    if len(plans) != 1 or len(before) != 1 or len(after) != 1 or len(applies) != 1:
        raise RuntimeError("Task98 SFT event ledger lacks unique plan or parameter-boundary records")
    if [int(row.get("global_step", -1)) for row in steps] != list(range(1, expected_updates + 1)):
        raise RuntimeError("Task98 SFT optimizer-step callbacks are not exactly 1..34")
    apply_rows = applies[0].get("rank_apply_counts")
    if (not isinstance(apply_rows, list) or len(apply_rows) != WORLD_SIZE
            or {int(row.get("rank", -1)) for row in apply_rows} != set(range(WORLD_SIZE))
            or any(int(row.get("applied_steps", -1)) != expected_updates for row in apply_rows)):
        raise RuntimeError("Task98 actual optimizer.step post-hook counts are not exactly 34 on all eight ranks")
    if any(not isinstance(value, (int, float)) or not math.isfinite(float(value))
           for row in logs for value in row.get("logs", {}).values()
           if isinstance(value, (int, float))):
        raise RuntimeError("Task98 SFT trainer emitted a non-finite numeric metric")
    before_ranks = before[0].get("rank_digests")
    after_ranks = after[0].get("rank_digests")
    if not (isinstance(before_ranks, list) and isinstance(after_ranks, list)
            and len(before_ranks) == len(after_ranks) == WORLD_SIZE):
        raise RuntimeError("Task98 SFT parameter evidence does not aggregate all eight ranks")
    before_by_rank = {int(item["rank"]): item["sha256"] for item in before_ranks}
    after_by_rank = {int(item["rank"]): item["sha256"] for item in after_ranks}
    if set(before_by_rank) != set(range(WORLD_SIZE)) or set(after_by_rank) != set(range(WORLD_SIZE)):
        raise RuntimeError("Task98 SFT parameter evidence has an incomplete rank set")
    if not any(before_by_rank[rank] != after_by_rank[rank] for rank in range(WORLD_SIZE)):
        raise RuntimeError("Task98 SFT trainable parameter digests did not change on any rank")
    return {"optimizer_step_callback_count": len(steps),
            "optimizer_step_post_hook_count_per_rank": {str(row["rank"]): int(row["applied_steps"])
                                                         for row in apply_rows},
            "optimizer_steps": list(range(1, expected_updates + 1)),
            "finite_numeric_metrics": True, "parameter_evidence_ranks": WORLD_SIZE,
            "changed_rank_digest_count": sum(before_by_rank[r] != after_by_rank[r] for r in range(WORLD_SIZE)),
            "all_rank_nonzero_change_required": False}


def run_worker(*, claim_path: Path, run_root: Path) -> dict[str, Any]:
    rank = int(os.environ.get("RANK", "-1"))
    local_rank = int(os.environ.get("LOCAL_RANK", "-1"))
    world = int(os.environ.get("WORLD_SIZE", "0"))
    if world != WORLD_SIZE or not 0 <= rank < world or not 0 <= local_rank < WORLD_SIZE:
        raise RuntimeError(f"Task98 SFT requires 8 torchrun ranks: rank={rank}, local={local_rank}, world={world}")
    overlay = OVERLAY.resolve(strict=True)
    existing_pythonpath = os.environ.get("PYTHONPATH", "")
    isolated_pythonpath = os.pathsep.join((str(overlay), str(RUNTIME), str(TASK98_BATCH_RUNTIME)))
    os.environ["PYTHONPATH"] = isolated_pythonpath + (os.pathsep + existing_pythonpath if existing_pythonpath else "")
    os.environ.update({"PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1",
                       "TRANSFORMERS_OFFLINE": "1", "HF_HUB_OFFLINE": "1", "FSDP_VERSION": "1"})
    adapter_root = run_root / "adapter"
    events = run_root / "events.jsonl"
    inputs = validate_worker_inputs(claim_path=claim_path, adapter_root=adapter_root, events_path=events)

    import torch
    import torch.distributed as dist
    import transformers
    import transformers.trainer as trainer_module
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer, TrainerCallback, TrainingArguments

    trainer_path = Path(trainer_module.__file__).resolve(strict=True)
    if trainer_path != PATCHED_TRAINER.resolve(strict=True) or sha256_file(trainer_path) != PATCHED_TRAINER_SHA256:
        raise RuntimeError("Task98 worker imported an unbound Transformers/FSDP Trainer")
    base_trainer = transformers.Trainer
    from task98_sft_runtime import make_task98_trainer
    def batch_audit_sink(batch: Mapping[str, Any]) -> None:
        path = run_root / f"batch_audit.rank{rank}.jsonl"
        raw = canonical_bytes({"rank": rank, **dict(batch)})
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, raw)
            os.fsync(fd)
        finally:
            os.close(fd)

    Task98Trainer = make_task98_trainer(base_trainer, dist_module=dist,
                                        batch_audit_sink=batch_audit_sink)
    torch.cuda.set_device(local_rank)
    torch.manual_seed(17)
    torch.cuda.manual_seed_all(17)
    model = AutoModelForCausalLM.from_pretrained(
        str(M0_ROOT), local_files_only=True, trust_remote_code=False,
        torch_dtype=torch.bfloat16)
    model.config.use_cache = False
    model = get_peft_model(model, LoraConfig(
        r=8, lora_alpha=16, lora_dropout=0.0,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        bias="none", task_type=TaskType.CAUSAL_LM))
    trainable = [(name, p) for name, p in model.named_parameters() if p.requires_grad]
    if not trainable or any("lora_" not in name for name, _ in trainable):
        raise RuntimeError("Task98 SFT expected only LoRA parameters to be trainable")
    tokenizer = AutoTokenizer.from_pretrained(str(M0_ROOT), local_files_only=True,
                                               trust_remote_code=False, use_fast=True)
    config = json.loads(TASK98_CONFIG.read_text(encoding="utf-8"))
    args = TrainingArguments(
        output_dir=str(run_root / "trainer_state"), use_cpu=False,
        per_device_train_batch_size=1, gradient_accumulation_steps=1,
        num_train_epochs=1, max_steps=-1, learning_rate=5e-5,
        lr_scheduler_type="constant", warmup_steps=0, weight_decay=0.0,
        optim="adamw_torch", max_grad_norm=1.0, bf16=True,
        fsdp="full_shard auto_wrap",
        fsdp_config={"transformer_layer_cls_to_wrap": ["Qwen3DecoderLayer"],
                     "use_orig_params": True, "activation_checkpointing": True},
        gradient_checkpointing=False, ddp_find_unused_parameters=False,
        dataloader_drop_last=False, dataloader_num_workers=0,
        remove_unused_columns=False, save_strategy="no", logging_strategy="steps",
        logging_steps=1, report_to=[], seed=17, data_seed=17, disable_tqdm=True)
    tokenizer.padding_side = "right"
    from task98_sft_runtime import Task98ActionCollator, make_resolved_training_plan
    dataset = inputs["dataset_object"]
    collator = Task98ActionCollator(tokenizer.pad_token_id or tokenizer.eos_token_id)
    trainer = Task98Trainer(model=model, args=args, train_dataset=dataset,
                            data_collator=collator, processing_class=tokenizer)
    dataloader = trainer.get_train_dataloader()
    resolved = make_resolved_training_plan(trainer, dataloader)
    if (resolved["train_dataloader_steps"], resolved["optimizer_updates_per_epoch"],
            resolved["gradient_accumulation_steps"]) != (34, 34, 1):
        raise RuntimeError(f"Task98 actual HF Trainer loader/update plan differs from frozen contract: {resolved}")

    class Audit(TrainerCallback):
        def __init__(self) -> None:
            self.optimizer_apply_count = 0
            self.optimizer_post_hook = None
            self.optimizer_hook_identity: dict[str, str] = {}

        def _record_digest(self, model_obj: Any, event_name: str) -> None:
            local_record = {"rank": rank, **_parameter_digest(model_obj, torch)}
            gathered: list[Any] = [None] * world
            dist.all_gather_object(gathered, local_record)
            if rank == 0:
                _append_event(events, {"event": event_name, "global_step": int(trainer.state.global_step),
                                       "rank_digests": gathered})
        def on_train_begin(self, args, state, control, model=None, **kwargs):
            optimizer = trainer.optimizer

            def count_applied_optimizer_step(_optimizer, _args, _kwargs):
                self.optimizer_apply_count += 1

            self.optimizer_post_hook, self.optimizer_hook_identity = register_applied_optimizer_step_hook(
                optimizer, count_applied_optimizer_step)
            if rank == 0:
                _append_event(events, {"event": "trainer_resolved_plan", **resolved,
                                       "dataset_rows": 272, "real_examples": 265,
                                       "zero_weight_padding_rows": 7, "world_size": world,
                                       "optimizer_hook_identity": self.optimizer_hook_identity,
                                       "trainer_path": str(trainer_path),
                                       "trainer_sha256": PATCHED_TRAINER_SHA256,
                                       "task98_sft_config_sha256": inputs["config_sha256"]})
            self._record_digest(model or trainer.model, "parameters_before_train")
        def on_log(self, args, state, control, logs=None, **kwargs):
            if rank == 0 and logs:
                _append_event(events, {"event": "trainer_log", "global_step": int(state.global_step),
                                       "logs": {k: float(v) if isinstance(v, (int, float)) else str(v)
                                                 for k, v in logs.items()}})
        def on_step_end(self, args, state, control, **kwargs):
            if rank == 0:
                _append_event(events, {"event": "optimizer_step_end", "global_step": int(state.global_step)})
        def on_train_end(self, args, state, control, model=None, **kwargs):
            self._record_digest(model or trainer.model, "parameters_after_train")
            gathered: list[Any] = [None] * world
            dist.all_gather_object(gathered, {"rank": rank,
                                              "applied_steps": self.optimizer_apply_count})
            if self.optimizer_post_hook is not None:
                self.optimizer_post_hook.remove()
            if rank == 0:
                _append_event(events, {"event": "optimizer_step_applies",
                                       "rank_apply_counts": gathered,
                                       "source": "underlying_torch_optimizer.register_step_post_hook",
                                       "optimizer_hook_identity": self.optimizer_hook_identity})

    trainer.add_callback(Audit())
    started = time.monotonic()
    result = trainer.train(resume_from_checkpoint=False)
    updates = int(trainer.state.global_step)
    if updates != 34:
        raise RuntimeError(f"Task98 SFT must complete exactly 34 Trainer-resolved updates; got {updates}")
    if rank == 0:
        training_events = _validate_training_events(events, expected_updates=updates)
        _append_event(events, {"event": "batch_audit_summary", **_validate_batch_audits(run_root)})
    trainer.save_model(str(adapter_root))
    if rank == 0:
        tokenizer.save_pretrained(adapter_root)
        identity = tree_identity(adapter_root)
        receipt = {
            "schema": "task98_sft_receipt_v1", "status": "TASK98_SFT_COMPLETE",
            "source_commit": os.environ["TASK98_SOURCE_COMMIT"],
            "task98_sft_config_sha256": inputs["config_sha256"],
            "base_model_tree_sha256": M0_TREE_SHA256,
            "base_model_receipt_sha256": M0_RECEIPT_SHA256,
            "base_model_config_sha256": M0_CONFIG_SHA256,
            "dataset_sha256": DATASET_SHA256, "data_manifest_sha256": MANIFEST_SHA256,
            "real_action_examples": 265, "unique_rollouts": 48, "task_coverage": 10,
            "action_tokens": 26654, "padding_rows": 7,
            "optimizer_updates": updates,
            "optimizer_update_source": "installed_Transformers_Trainer_resolution",
            "training_event_summary": training_events,
            "batch_audit_summary": _validate_batch_audits(run_root),
            "resolved_trainer_plan": resolved,
            "adapter_root": str(adapter_root.resolve()),
            "adapter_tree_hash_algorithm": identity["algorithm"],
            "adapter_tree_sha256": identity["tree_sha256"],
            "adapter_files": identity["files"], "adapter_bytes": identity["bytes"],
            "training_metrics": result.metrics,
            "elapsed_seconds": time.monotonic() - started,
            "runtime": {"python": sys.version.split()[0], "torch": torch.__version__,
                        "transformers": transformers.__version__,
                        "trainer_path": str(trainer_path),
                        "trainer_sha256": PATCHED_TRAINER_SHA256,
                        "fsdp_patch_sha256": TRANSFORMERS_PATCH_SHA256,
                        "fsdp_overlay_inventory_sha256": TRANSFORMERS_OVERLAY_SHA256},
            "model_loads": world, "generation_requests": 0,
            "endpoint_evaluations": 0, "critic_calls": 0, "teacher_forwards": 0,
        }
        receipt_path = run_root / "TASK98_SFT_RECEIPT.json"
        write_exclusive(receipt_path, (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode())
        _append_event(events, {"event": "sft_receipt_written", "receipt_sha256": sha256_file(receipt_path),
                               "optimizer_updates": updates, "status": receipt["status"]})
    if dist.is_initialized():
        dist.barrier()
    return {"status": "TASK98_SFT_WORKER_COMPLETE", "global_step": updates,
            "rank": rank, "world_size": world, "elapsed_seconds": time.monotonic() - started}


def launch_sft_worker(*, claim_path: Path, run_root: Path,
                      claim_sha256: str, source_commit: str) -> dict[str, Any]:
    if sys.executable != str(PINNED_PYTHON):
        raise RuntimeError("Task98 SFT must use the pinned Task83 Python 3.12.14 environment")
    env = {key: value for key, value in os.environ.items()
           if not key.startswith("APPTAINERENV_") and
           key not in {"RAY_ADDRESS", "RAY_REDIS_ADDRESS", "RAY_JOB_ID"}}
    env.update({"TASK98_PROD_TRAIN_CLAIM_SHA256": claim_sha256,
                "TASK98_SFT_CONFIG_SHA256": sha256_file(TASK98_CONFIG),
                "TASK98_SOURCE_COMMIT": source_commit,
                "FSDP_VERSION": "1", "CUDA_VISIBLE_DEVICES": ",".join([
                    "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
                    "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
                    "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
                    "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
                    "GPU-c864a3c2-62de-9294-0351-07ac36735d4f",
                    "GPU-218deb0f-9e30-8fd0-a9e3-dd04e1962d7a",
                    "GPU-dcc8a9a9-80db-18d6-12fe-535337516dc7",
                    "GPU-5445fba8-bd1c-f11f-889b-280f85e7859c"]),
                "TRANSFORMERS_OFFLINE": "1", "HF_HUB_OFFLINE": "1",
                "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    env["PYTHONPATH"] = os.pathsep.join((str(OVERLAY), str(RUNTIME), str(TASK98_BATCH_RUNTIME)))
    command = [str(PINNED_PYTHON), "-m", "torch.distributed.run", "--standalone",
               "--nnodes=1", f"--nproc_per_node={WORLD_SIZE}", str(Path(__file__).resolve()),
               "--mode", "worker", "--claim", str(claim_path), "--run-root", str(run_root)]
    log_path = run_root / "logs" / "sft_torchrun.log"
    log_path.parent.mkdir(mode=0o700, parents=False, exist_ok=False)
    with log_path.open("xb", buffering=0) as log:
        child = subprocess.Popen(command, cwd=str(run_root), env=env,
                                 stdin=subprocess.DEVNULL, stdout=log,
                                 stderr=subprocess.STDOUT, shell=False,
                                 close_fds=True, start_new_session=True)
        try:
            rc = child.wait(timeout=MAX_WALL_SECONDS)
        except subprocess.TimeoutExpired:
            import signal
            os.killpg(child.pid, signal.SIGTERM)
            try:
                child.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
            os.fsync(log.fileno())
            raise TimeoutError("Task98 SFT exceeded four-hour cap; claim consumed, no retry")
        os.fsync(log.fileno())
    if rc != 0:
        raise RuntimeError(f"Task98 SFT worker failed ({rc}); claim consumed, no retry")
    receipt_path = run_root / "TASK98_SFT_RECEIPT.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt.get("status") != "TASK98_SFT_COMPLETE" or receipt.get("optimizer_updates") != 34:
        raise RuntimeError("Task98 SFT completion receipt failed exact count validation")
    return {"status": receipt["status"], "receipt_path": str(receipt_path),
            "receipt_sha256": sha256_file(receipt_path), "optimizer_updates": 34,
            "torchrun_log_sha256": sha256_file(log_path)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("validate-inputs", "worker"), required=True)
    parser.add_argument("--claim", type=Path, required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    args = parser.parse_args()
    if args.mode == "validate-inputs":
        report = validate_worker_inputs(claim_path=args.claim,
                                        adapter_root=args.run_root / "adapter",
                                        events_path=args.run_root / "events.jsonl",
                                        require_claim=False)
        report.pop("dataset_object", None)
        print(json.dumps(report, sort_keys=True, indent=2))
        return
    print(json.dumps(run_worker(claim_path=args.claim, run_root=args.run_root), sort_keys=True))


if __name__ == "__main__":
    main()
