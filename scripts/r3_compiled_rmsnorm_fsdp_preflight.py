#!/usr/bin/env python3
"""Model-free four-rank FSDP/activation-checkpoint probe for compiled Qwen3 RMSNorm."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path


MODEL_DIR = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
WEIGHT_SHARD = MODEL_DIR / "model-00001-of-00005.safetensors"
WEIGHT_KEY = "model.layers.0.input_layernorm.weight"
SEQUENCE_LENGTHS = (3903, 5269)
HIDDEN_SIZE = 4096
MAX_OUTPUT_ABS_DIFF = 6e-4
MAX_OUTPUT_MEAN_ABS_DIFF = 1.5e-5
MAX_INPUT_GRAD_ABS_DIFF = 1e-10
MAX_WEIGHT_GRAD_ABS_DIFF = 1e-7


def main() -> None:
    import torch
    import torch.distributed as dist
    from safetensors import safe_open
    from torch.distributed.fsdp import (
        CPUOffload,
        FullyShardedDataParallel as FSDP,
        MixedPrecision,
        ShardingStrategy,
    )
    from torch.distributed.fsdp.wrap import transformer_auto_wrap_policy
    from torch.utils.checkpoint import checkpoint
    from transformers.models.qwen3.modeling_qwen3 import Qwen3RMSNorm
    from functools import partial

    if int(os.environ.get("WORLD_SIZE", "0")) != 4:
        raise RuntimeError("preflight must run with exactly four distributed ranks")
    rank = int(os.environ["RANK"])
    local_rank = int(os.environ["LOCAL_RANK"])
    torch.cuda.set_device(local_rank)
    dist.init_process_group(backend="nccl")

    with safe_open(WEIGHT_SHARD, framework="pt", device="cpu") as handle:
        source_weight = handle.get_tensor(WEIGHT_KEY).clone()
    if list(source_weight.shape) != [HIDDEN_SIZE] or source_weight.dtype != torch.bfloat16:
        raise RuntimeError("frozen Qwen3 RMSNorm tensor shape/dtype differs from the probe contract")
    weight_sha = hashlib.sha256(
        source_weight.contiguous().view(torch.uint8).numpy().tobytes()
    ).hexdigest()

    original_forward = Qwen3RMSNorm.forward
    compiled_forward = torch.compile(
        original_forward,
        fullgraph=True,
        dynamic=True,
    )

    numerical_results = []
    for sequence_length in SEQUENCE_LENGTHS:
        torch.manual_seed(7400 + rank * 10 + sequence_length)
        eager_norm = Qwen3RMSNorm(HIDDEN_SIZE, eps=1e-6).to(
            device=f"cuda:{local_rank}"
        )
        compiled_norm = Qwen3RMSNorm(HIDDEN_SIZE, eps=1e-6).to(
            device=f"cuda:{local_rank}"
        )
        with torch.no_grad():
            eager_norm.weight.copy_(source_weight)
            compiled_norm.weight.copy_(source_weight)
        eager_input = torch.randn(
            (1, sequence_length, HIDDEN_SIZE),
            device=f"cuda:{local_rank}", dtype=torch.bfloat16,
            requires_grad=True,
        )
        compiled_input = eager_input.detach().clone().requires_grad_(True)
        eager_output = original_forward(eager_norm, eager_input)
        compiled_output = compiled_forward(compiled_norm, compiled_input)
        eager_output.float().square().mean().backward()
        compiled_output.float().square().mean().backward()
        output_diff = (eager_output.float() - compiled_output.float()).abs()
        input_grad_diff = (eager_input.grad - compiled_input.grad).abs()
        weight_grad_diff = (eager_norm.weight.grad - compiled_norm.weight.grad).abs()
        measurements = {
            "sequence_length": sequence_length,
            "max_output_abs_diff": float(output_diff.max().item()),
            "mean_output_abs_diff": float(output_diff.mean().item()),
            "max_input_grad_abs_diff": float(input_grad_diff.max().item()),
            "max_weight_grad_abs_diff": float(weight_grad_diff.max().item()),
        }
        if (
            measurements["max_output_abs_diff"] > MAX_OUTPUT_ABS_DIFF
            or measurements["mean_output_abs_diff"] > MAX_OUTPUT_MEAN_ABS_DIFF
            or measurements["max_input_grad_abs_diff"] > MAX_INPUT_GRAD_ABS_DIFF
            or measurements["max_weight_grad_abs_diff"] > MAX_WEIGHT_GRAD_ABS_DIFF
        ):
            raise RuntimeError(f"compiled RMSNorm exceeded frozen numeric tolerance: {measurements}")
        numerical_results.append(measurements)
        del (
            eager_norm, compiled_norm, eager_input, compiled_input,
            eager_output, compiled_output, output_diff, input_grad_diff,
            weight_grad_diff,
        )
        torch.cuda.synchronize(local_rank)
        torch.cuda.empty_cache()

    Qwen3RMSNorm.forward = compiled_forward

    class NormProbeBlock(torch.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.input_layernorm = Qwen3RMSNorm(HIDDEN_SIZE, eps=1e-6)
            self.post_attention_layernorm = Qwen3RMSNorm(HIDDEN_SIZE, eps=1e-6)
            with torch.no_grad():
                self.input_layernorm.weight.copy_(source_weight.float() * (1.0 + rank * 1e-4))
                self.post_attention_layernorm.weight.copy_(source_weight.float() * (1.0 + rank * 1e-4))

        def forward(self, hidden_states: torch.Tensor) -> torch.Tensor:
            hidden_states = checkpoint(
                self.input_layernorm, hidden_states, use_reentrant=False
            )
            return checkpoint(
                self.post_attention_layernorm, hidden_states, use_reentrant=False
            )

    class NormProbe(torch.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.layers = torch.nn.ModuleList(
                NormProbeBlock() for _ in range(36)
            )

        def forward(self, hidden_states: torch.Tensor) -> torch.Tensor:
            for layer in self.layers:
                hidden_states = layer(hidden_states)
            return hidden_states

    torch._dynamo.reset()
    block_type = NormProbeBlock
    auto_wrap = partial(
        transformer_auto_wrap_policy,
        transformer_layer_cls={block_type},
    )

    model = FSDP(
        NormProbe(),
        auto_wrap_policy=auto_wrap,
        sharding_strategy=ShardingStrategy.FULL_SHARD,
        cpu_offload=CPUOffload(offload_params=True),
        mixed_precision=MixedPrecision(
            param_dtype=torch.bfloat16,
            reduce_dtype=torch.bfloat16,
            buffer_dtype=torch.bfloat16,
            keep_low_precision_grads=False,
        ),
        device_id=torch.cuda.current_device(),
        use_orig_params=True,
        limit_all_gathers=True,
    )

    rank_results = []
    for sequence_length in SEQUENCE_LENGTHS:
        torch.cuda.reset_peak_memory_stats(local_rank)
        torch.manual_seed(1800 + rank * 10 + sequence_length)
        hidden_states = torch.randn(
            (1, sequence_length, HIDDEN_SIZE),
            device=f"cuda:{local_rank}",
            dtype=torch.bfloat16,
            requires_grad=True,
        )
        output = model(hidden_states)
        if list(output.shape) != [1, sequence_length, HIDDEN_SIZE]:
            raise RuntimeError("FSDP RMSNorm probe returned an unexpected output shape")
        loss = output.float().square().mean()
        if not bool(torch.isfinite(loss).item()):
            raise RuntimeError("FSDP RMSNorm probe produced non-finite loss")
        loss.backward()
        if hidden_states.grad is None or not bool(torch.isfinite(hidden_states.grad).all().item()):
            raise RuntimeError("FSDP RMSNorm probe produced missing/non-finite input gradient")
        torch.cuda.synchronize(local_rank)
        rank_results.append(
            {
                "rank": rank,
                "local_rank": local_rank,
                "sequence_length": sequence_length,
                "probe_decoder_layers": 36,
                "rmsnorm_modules_per_layer": 2,
                "total_rmsnorm_modules": 72,
                "output_shape": list(output.shape),
                "loss_finite": True,
                "input_grad_finite": True,
                "peak_allocated_bytes": int(torch.cuda.max_memory_allocated(local_rank)),
                "optimizer_updates": 0,
                "full_model_loads": 0,
                "full_model_forward_calls": 0,
                "generation_requests": 0,
                "endpoint_trajectories": 0,
            }
        )
        model.zero_grad(set_to_none=True)
        del hidden_states, output, loss
        torch.cuda.empty_cache()

    dist.barrier()
    graph_count = int(torch._dynamo.utils.counters["stats"]["unique_graphs"])
    print(
        "R3_COMPILED_RMSNORM_FSDP_PREFLIGHT "
        + json.dumps(
            {
                "status": "R3_COMPILED_RMSNORM_FSDP_PREFLIGHT_PASS",
                "torch_version": torch.__version__,
                "transformers_version": __import__("importlib.metadata", fromlist=["version"])
                .version("transformers"),
                "rank": rank,
                "local_rank": local_rank,
                "world_size": int(os.environ["WORLD_SIZE"]),
                "compiled": True,
                "compile_fullgraph": True,
                "compile_dynamic": True,
                "attention_backend": "not used by this RMSNorm-only probe",
                "weight_key": WEIGHT_KEY,
                "weight_sha256": weight_sha,
                "sequence_lengths": list(SEQUENCE_LENGTHS),
                "probe_decoder_layers": 36,
                "rmsnorm_modules_per_layer": 2,
                "total_rmsnorm_modules": 72,
                "dynamo_unique_graphs": graph_count,
                "numeric_tolerances": {
                    "max_output_abs_diff": MAX_OUTPUT_ABS_DIFF,
                    "mean_output_abs_diff": MAX_OUTPUT_MEAN_ABS_DIFF,
                    "max_input_grad_abs_diff": MAX_INPUT_GRAD_ABS_DIFF,
                    "max_weight_grad_abs_diff": MAX_WEIGHT_GRAD_ABS_DIFF,
                },
                "numeric_results": numerical_results,
                "rank_results": rank_results,
                "model_loads": 0,
                "full_model_forward_calls": 0,
                "generation_requests": 0,
                "optimizer_updates": 0,
                "critic_calls": 0,
                "teacher_forwards": 0,
                "endpoint_trajectories": 0,
            },
            sort_keys=True,
        ),
        flush=True,
    )
    dist.destroy_process_group()


if __name__ == "__main__":
    main()
