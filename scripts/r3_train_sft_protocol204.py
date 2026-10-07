#!/usr/bin/env python3
"""Protocol204 adapter over the frozen selected19 action-only SFT loop."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import random
import time
from datetime import datetime, timezone
from typing import Any


def train(
    trainer: Any,
    *,
    run_root: Path,
    endpoint_root: Path,
    status_root: Path,
    dispatch_evidence: dict[str, Any],
    execution_binding_sha256: str,
) -> None:
    """Run the exact frozen P197 numerical loop under a P204 one-shot claim."""
    manifest, rows = trainer.load_data()
    execution_binding = trainer.load_protocol197_execution_binding(manifest)
    runtime = trainer.runtime_identity()
    observed_base_evidence = trainer.verify_base_endpoint_evidence()
    base_summary = json.loads(trainer.BASE_ENDPOINT_SUMMARY.read_text(encoding="utf-8"))
    base_seal = json.loads(trainer.BASE_ENDPOINT_SEAL.read_text(encoding="utf-8"))
    if (
        base_summary.get("scope") != "R3_TEXT_RECONSTRUCTED_N20_IN_POOL_PAIRED_ENDPOINT"
        or base_summary.get("status") != "R3_BASE_QWEN3_8B_ZERO_UPDATE_EVAL_COMPLETE"
        or base_summary.get("completed_trajectories") != 40
        or base_summary.get("target_trajectories") != 40
        or base_summary.get("evaluation_manifest_sha256") != trainer.sha_file(trainer.ENDPOINT_MANIFEST)
        or base_summary.get("optimizer_updates") != 0
        or base_summary.get("critic_calls") != 0
        or base_summary.get("teacher_forwards") != 0
        or base_summary.get("runtime_failure_count") != 0
        or not isinstance(base_summary.get("success_count"), int)
        or not 0 <= base_summary.get("success_count", -1) <= 40
        or base_seal.get("status") != "R3_PAIRED_ENDPOINT_40_OF_40_VALIDATED"
        or base_seal.get("condition") != "R3_BASE_QWEN3_8B_ZERO_UPDATE"
        or base_seal.get("paired_manifest_sha256") != trainer.sha_file(trainer.ENDPOINT_MANIFEST)
        or base_seal.get("summary_sha256") != trainer.sha_file(trainer.BASE_ENDPOINT_SUMMARY)
        or base_seal.get("trajectories_sha256") != observed_base_evidence["trajectories"]
        or base_seal.get("assistant_outputs_sha256") != observed_base_evidence["assistant_outputs"]
        or base_seal.get("success_count") != base_summary.get("success_count")
        or base_seal.get("model_calls") != base_summary.get("model_calls")
        or base_seal.get("runtime_identity") != runtime
    ):
        raise RuntimeError("Protocol204 frozen paired BASE endpoint completion contract failed")
    if endpoint_root.exists() or endpoint_root.is_symlink():
        raise FileExistsError(f"Protocol204 endpoint root already exists; refusing resume: {endpoint_root}")

    import torch
    import torch.distributed as dist
    from torch.distributed.fsdp import (
        FullyShardedDataParallel as FSDP,
        StateDictType,
        FullStateDictConfig,
    )
    from transformers import AutoModelForCausalLM, AutoTokenizer

    local_rank = int(os.environ["LOCAL_RANK"])
    world_size = int(os.environ["WORLD_SIZE"])
    if world_size != trainer.EXPECTED_WORLD_SIZE:
        raise RuntimeError(
            f"Protocol204 requires 8 ranks for effective global batch 4, got {world_size}"
        )
    torch.cuda.set_device(local_rank)
    dist.init_process_group(backend="nccl")
    rank = dist.get_rank()
    torch.manual_seed(trainer.SEED + rank)
    random.seed(trainer.SEED + rank)

    def initialize_run_root(root: Path) -> None:
        (root / "metrics").mkdir()
        (root / "exports").mkdir()
        trainer.write_new_json(
            root / "RUN_STARTED.json",
            {
                "status": "R3_SFT_RUN_STARTED",
                "protocol": "Protocol204",
                "protocol204_training_dispatch_evidence": dispatch_evidence,
                "started_utc": datetime.now(timezone.utc).isoformat(),
                "host": __import__("socket").gethostname(),
                "base_commit": manifest["base_commit"],
                "r3_execution_commit": manifest["r3_execution_commit"],
                "runtime_identity": runtime,
                "training_manifest_sha256": trainer.sha_file(trainer.MANIFEST),
                "protocol197_execution_manifest_sha256": trainer.sha_file(trainer.PROTOCOL197_EXECUTION_MANIFEST),
                "protocol197_execution_manifest_canonical_sha256": trainer.canonical_sha(execution_binding),
                "protocol204_execution_binding_sha256": execution_binding_sha256,
                "training_jsonl_sha256": trainer.sha_file(trainer.JSONL),
                "model_config_sha256": manifest["model_config_sha256"],
                "model_inventory_sha256": trainer.sha_file(trainer.MODEL_INVENTORY),
                "base_endpoint_evidence_sha256": observed_base_evidence,
                "world_size": world_size,
                "effective_global_batch": trainer.GLOBAL_BATCH,
                "zero_loss_padding_rank_indices": list(range(trainer.GLOBAL_BATCH, trainer.EXPECTED_WORLD_SIZE)),
                "seed": trainer.SEED,
                "training_config": trainer.TRAINING_CONFIG,
                "target_optimizer_updates": trainer.EPOCHS * ((len(rows) + trainer.GLOBAL_BATCH - 1) // trainer.GLOBAL_BATCH),
                "generation_requests": 0,
                "critic_calls": 0,
                "teacher_forwards": 0,
                "endpoint_trajectories": 0,
            },
        )

    trainer.claim_shared_run_root(run_root, rank=rank, distributed=dist, initialize_root=initialize_run_root)
    tokenizer = AutoTokenizer.from_pretrained(
        str(trainer.MODEL_DIR), local_files_only=True, trust_remote_code=False
    )
    fsdp_model, wrap_inventory = trainer.load_and_wrap_qwen3_for_protocol196(
        AutoModelForCausalLM,
        trainer.MODEL_DIR,
        torch_module=torch,
        device_id=torch.cuda.current_device(),
    )
    if wrap_inventory != {
        "qwen3_decoder_layers": 36,
        "qwen3_attention_units": 36,
        "qwen3_mlp_units": 36,
        "wrap_class_names": ["Qwen3Attention", "Qwen3MLP"],
    }:
        raise RuntimeError(f"Protocol204 wrapped Qwen3 unit inventory mismatch: {wrap_inventory}")
    optimizer = torch.optim.AdamW(
        fsdp_model.parameters(),
        lr=trainer.LEARNING_RATE,
        betas=(0.9, 0.999),
        eps=1e-8,
        weight_decay=0.0,
        foreach=False,
    )
    events_path = run_root / "metrics/update_metrics.jsonl"
    update_index = 0
    started = time.monotonic()
    for epoch in range(trainer.EPOCHS):
        batches = trainer.deterministic_epoch_batches(
            len(rows), seed=trainer.SEED, epoch_index=epoch, global_batch_size=trainer.GLOBAL_BATCH
        )
        for batch in batches:
            real_count = sum(index is not None for index in batch)
            expanded_batch = trainer.expand_global_batch_for_world_size(
                batch,
                world_size=world_size,
                global_batch_size=trainer.GLOBAL_BATCH,
            )
            arrays = trainer.rank_training_arrays(rows, expanded_batch, rank)
            input_ids = arrays["input_ids"]
            input_tensor = torch.tensor([input_ids], dtype=torch.long, device=f"cuda:{local_rank}")
            targets = torch.tensor(
                [trainer.causal_next_token_targets(arrays["labels"])],
                dtype=torch.long,
                device=f"cuda:{local_rank}",
            )
            attention = torch.tensor(
                [arrays["attention_mask"]], dtype=torch.long, device=f"cuda:{local_rank}"
            )
            token_count = (targets != -100).sum(dtype=torch.long)
            global_tokens = token_count.clone()
            dist.all_reduce(global_tokens, op=dist.ReduceOp.SUM)
            if int(global_tokens.item()) <= 0:
                raise RuntimeError("effective batch contains no active action labels")

            optimizer.zero_grad(set_to_none=True)
            local_loss_sum, output, selective_positions = trainer.selective_action_token_loss(
                fsdp_model,
                input_ids=input_tensor,
                attention_mask=attention,
                causal_targets=targets,
            )
            loss_scale = trainer.global_token_loss_scale(world_size, int(global_tokens.item()))
            loss = local_loss_sum * loss_scale
            if not torch.isfinite(loss):
                raise RuntimeError("non-finite R3 SFT loss")
            loss.backward()
            raw_grad_norm = FSDP.clip_grad_norm_(fsdp_model.parameters(), trainer.MAX_GRAD_NORM)
            if not torch.isfinite(raw_grad_norm):
                raise RuntimeError("non-finite R3 SFT pre-clip gradient norm")
            optimizer.step()
            update_index += 1
            optimizer_state_dtypes = set()
            for state in optimizer.state.values():
                for key in ("exp_avg", "exp_avg_sq"):
                    value = state.get(key)
                    if value is not None:
                        optimizer_state_dtypes.add(str(value.dtype))
            if not optimizer_state_dtypes or optimizer_state_dtypes != {"torch.float32"}:
                raise RuntimeError(
                    f"R3 optimizer moments must be FP32, observed={sorted(optimizer_state_dtypes)}"
                )

            loss_sum_all = local_loss_sum.detach().clone()
            dist.all_reduce(loss_sum_all, op=dist.ReduceOp.SUM)
            if rank == 0:
                record = {
                    "event": "optimizer_update_complete",
                    "protocol": "Protocol204",
                    "update": update_index,
                    "epoch": epoch + 1,
                    "batch_in_epoch": (update_index - 1) % len(batches) + 1,
                    "real_examples": real_count,
                    "distributed_zero_loss_pad_rows": world_size - real_count,
                    "protocol197_added_zero_loss_ranks": world_size - trainer.GLOBAL_BATCH,
                    "preexisting_final_batch_padding_slots": trainer.GLOBAL_BATCH - real_count,
                    "active_action_tokens": int(global_tokens.item()),
                    "local_selective_logit_positions_rank0": int(selective_positions.numel()),
                    "global_loss_normalization": "sum_all_rank_action_tokens",
                    "local_rank_loss_scale": loss_scale,
                    "mean_action_token_loss": float((loss_sum_all / global_tokens).item()),
                    "raw_gradient_norm_before_clip": float(raw_grad_norm.item()),
                    "clip_threshold": trainer.MAX_GRAD_NORM,
                    "clip_applied": float(raw_grad_norm.item()) > trainer.MAX_GRAD_NORM,
                    "elapsed_sec": time.monotonic() - started,
                    "optimizer_updates": update_index,
                    "parameter_and_optimizer_state_dtype": "float32",
                    "forward_backward_compute_dtype": "bfloat16",
                    "generation_requests": 0,
                    "critic_calls": 0,
                    "teacher_forwards": 0,
                }
                fd = os.open(events_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
                with os.fdopen(fd, "a", encoding="utf-8") as handle:
                    handle.write(json.dumps(record, sort_keys=True) + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
            del output, selective_positions, targets, local_loss_sum, loss, input_tensor, attention
            dist.barrier()

    if update_index != 15:
        raise RuntimeError(f"expected 15 R3 optimizer updates, recorded {update_index}")
    update_rows = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line]
    if len(update_rows) != 15 or [row.get("update") for row in update_rows] != list(range(1, 16)):
        raise RuntimeError("durable R3 update ledger is not exactly 15 ordered optimizer updates")
    if sum(int(row["active_action_tokens"]) for row in update_rows) != 48087:
        raise RuntimeError("observed R3 action-label presentations differ from the frozen 48,087 budget")
    if any(not math.isfinite(float(row["mean_action_token_loss"])) for row in update_rows):
        raise RuntimeError("R3 update ledger contains a non-finite loss")
    dist.barrier()
    with FSDP.state_dict_type(
        fsdp_model,
        StateDictType.FULL_STATE_DICT,
        FullStateDictConfig(offload_to_cpu=True, rank0_only=True),
    ):
        full_state = fsdp_model.state_dict()
    dist.barrier()
    if rank == 0:
        export_dir = run_root / "exports/final_sft"
        export_dir.mkdir(parents=True, exist_ok=False)
        fsdp_model.module.save_pretrained(
            export_dir,
            state_dict=full_state,
            safe_serialization=True,
            max_shard_size="4GB",
        )
        tokenizer.save_pretrained(export_dir)
        export_files = []
        for path in sorted(path for path in export_dir.rglob("*") if path.is_file()):
            export_files.append(
                {
                    "path": path.relative_to(export_dir).as_posix(),
                    "bytes": path.stat().st_size,
                    "sha256": trainer.sha_file(path),
                }
            )
        export_record = {
            "status": "R3_SFT_FINAL_EXPORT_COMPLETE",
            "protocol": "Protocol204",
            "export_path": str(export_dir),
            "export_files": export_files,
            "optimizer_updates": update_index,
            "examples": len(rows),
            "action_label_token_presentations": sum(row["action_token_count"] for row in rows) * trainer.EPOCHS,
            "base_model_path": str(trainer.MODEL_DIR),
            "base_model_config_sha256": manifest["model_config_sha256"],
            "base_model_inventory_sha256": trainer.sha_file(trainer.MODEL_INVENTORY),
            "training_config": trainer.TRAINING_CONFIG,
            "training_manifest_sha256": trainer.sha_file(trainer.MANIFEST),
            "protocol197_execution_manifest_sha256": trainer.sha_file(trainer.PROTOCOL197_EXECUTION_MANIFEST),
            "protocol197_execution_manifest_canonical_sha256": trainer.canonical_sha(execution_binding),
            "protocol204_execution_binding_sha256": execution_binding_sha256,
            "r3_execution_commit": manifest["r3_execution_commit"],
            "runtime_identity": runtime,
            "training_jsonl_sha256": trainer.sha_file(trainer.JSONL),
            "model_calls": 0,
            "generation_requests": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
            "wall_seconds": time.monotonic() - started,
        }
        if not (export_dir / "model.safetensors.index.json").is_file():
            raise RuntimeError("final SFT export lacks safetensors index")
        trainer.write_new_json(run_root / "exports/final_export_manifest.json", export_record)
        trainer.write_new_json(
            run_root / "RUN_COMPLETE.json",
            {**export_record, "status": "R3_SFT_15_UPDATES_COMPLETE"},
        )
        print(json.dumps(export_record, sort_keys=True), flush=True)
    dist.barrier()
    dist.destroy_process_group()
