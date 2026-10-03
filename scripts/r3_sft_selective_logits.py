"""Exact action-label causal loss using Qwen3's selective LM-head projection.

The model must expose the pinned Transformers ``logits_to_keep`` argument.
The trainer's per-rank batch is exactly one sequence; ``targets`` is already
causally shifted (labels[1:]), so active target index j selects hidden/logit
position j. The loss remains a summed cross-entropy over exactly those active
action labels; global token normalization stays in the caller.
"""

from __future__ import annotations

from typing import Any


def selective_action_token_loss(
    model: Any,
    *,
    input_ids: Any,
    attention_mask: Any,
    causal_targets: Any,
) -> tuple[Any, Any, Any]:
    import torch
    import torch.nn.functional as F

    if causal_targets.ndim != 2 or causal_targets.shape[0] != 1:
        raise ValueError("R3 selective loss requires one causal target row per FSDP rank")
    if input_ids.ndim != 2 or input_ids.shape[0] != 1:
        raise ValueError("R3 selective loss requires one input sequence per FSDP rank")
    if attention_mask.shape != input_ids.shape:
        raise ValueError("R3 attention mask and input sequence shapes differ")
    if causal_targets.shape[1] != input_ids.shape[1] - 1:
        raise ValueError("R3 shifted target length does not match causal input positions")

    active_positions = torch.nonzero(
        causal_targets[0] != -100, as_tuple=False
    ).flatten()
    output = model(
        input_ids=input_ids,
        attention_mask=attention_mask,
        use_cache=False,
        logits_to_keep=active_positions,
    )
    logits = output.logits
    if logits.ndim != 3 or logits.shape[:2] != (1, active_positions.numel()):
        raise RuntimeError(
            "pinned Qwen3 did not return one logit row for each selected action target"
        )
    selected_targets = causal_targets.index_select(1, active_positions)
    local_loss_sum = F.cross_entropy(
        logits.float().reshape(-1, logits.shape[-1]),
        selected_targets.reshape(-1),
        reduction="sum",
    )
    return local_loss_sum, output, active_positions
