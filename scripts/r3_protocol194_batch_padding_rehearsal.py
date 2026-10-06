"""Eight-rank CPU/Gloo proof of fixed-global-batch loss scaling; no Qwen/GPU."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import torch
import torch.distributed as dist

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from terminal_rlsd.r3_distributed_batch import expand_global_batch_for_world_size  # noqa: E402
from terminal_rlsd.r3_sft import global_token_loss_scale  # noqa: E402


ROWS = (
    ((1.0, 0.2), (0.5, -0.1)),
    ((-0.7, 0.3),),
    ((0.2, 0.4), (1.2, -0.5), (-0.3, 0.1)),
    ((0.9, 0.8), (0.4, -0.2)),
)
GLOBAL_BATCH = 4
WORLD_SIZE = 8
INITIAL_THETA = 0.37
LEARNING_RATE = 0.01


def main() -> int:
    dist.init_process_group(backend="gloo")
    rank = dist.get_rank()
    world_size = dist.get_world_size()
    if world_size != WORLD_SIZE or torch.cuda.is_initialized():
        raise RuntimeError("rehearsal requires eight CPU/Gloo workers and no CUDA")
    padded = expand_global_batch_for_world_size(
        tuple(range(GLOBAL_BATCH)), world_size=world_size, global_batch_size=GLOBAL_BATCH
    )
    rank_index = padded[rank]
    token_total = sum(len(row) for row in ROWS)
    parameter = torch.nn.Parameter(torch.tensor(INITIAL_THETA, dtype=torch.float64))
    local_loss = parameter * 0.0
    if rank_index is not None:
        for x, target in ROWS[rank_index]:
            local_loss = local_loss + (parameter * x - target).square()
    scaled_loss = local_loss * global_token_loss_scale(world_size, token_total)
    scaled_loss.backward()
    dist.all_reduce(parameter.grad, op=dist.ReduceOp.SUM)
    parameter.grad.div_(world_size)

    reference = torch.tensor(INITIAL_THETA, dtype=torch.float64, requires_grad=True)
    reference_loss = sum(
        (reference * x - target).square()
        for row in ROWS
        for x, target in row
    ) / token_total
    reference_loss.backward()
    grad_error = abs(float(parameter.grad.item() - reference.grad.item()))
    if grad_error > 1e-12:
        raise RuntimeError(f"8-rank global-token gradient differs: {grad_error}")

    optimizer = torch.optim.SGD([parameter], lr=LEARNING_RATE)
    optimizer.step()
    reference_after = INITIAL_THETA - LEARNING_RATE * float(reference.grad.item())
    parameter_error = abs(float(parameter.item()) - reference_after)
    if parameter_error > 1e-12:
        raise RuntimeError(f"synthetic optimizer update differs: {parameter_error}")

    local = {
        "rank": rank,
        "row_index": rank_index,
        "zero_loss_padding": rank_index is None,
        "local_active_tokens": 0 if rank_index is None else len(ROWS[rank_index]),
        "global_token_scale": global_token_loss_scale(world_size, token_total),
        "post_reduce_gradient": float(parameter.grad.item()),
        "gradient_error": grad_error,
        "updated_parameter": float(parameter.item()),
        "update_error": parameter_error,
    }
    gathered: list[dict[str, object] | None] = [None] * world_size
    dist.all_gather_object(gathered, local)
    if rank == 0:
        print(json.dumps({
            "status": "R3_PROTOCOL194_8RANK_GLOBAL_BATCH4_GLOO_REHEARSAL_PASS",
            "backend": "gloo",
            "cuda_initialized": torch.cuda.is_initialized(),
            "world_size": world_size,
            "effective_global_batch": GLOBAL_BATCH,
            "active_rows": sum(not bool(item["zero_loss_padding"]) for item in gathered if item),
            "zero_loss_rows": sum(bool(item["zero_loss_padding"]) for item in gathered if item),
            "total_active_tokens": token_total,
            "reference_gradient": float(reference.grad.item()),
            "maximum_gradient_error": max(float(item["gradient_error"]) for item in gathered if item),
            "reference_updated_parameter": reference_after,
            "maximum_update_error": max(float(item["update_error"]) for item in gathered if item),
            "ranks": gathered,
            "target_model_loads": 0,
            "target_model_forwards": 0,
            "generation_requests": 0,
            "target_optimizer_updates": 0,
            "endpoint_trajectories": 0,
        }, sort_keys=True))
    dist.barrier()
    dist.destroy_process_group()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
