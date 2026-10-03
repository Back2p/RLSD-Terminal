#!/usr/bin/env python3
"""CPU-only equivalence probe for Qwen3 selective causal-LM logits.

This constructs a tiny randomly initialized Qwen3 model from config. It never
loads the frozen Qwen3-8B checkpoint, reads R3 examples, samples/generates,
updates parameters, or performs an endpoint evaluation.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path


EXPECTED_TRANSFORMERS = "4.53.0"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from r3_sft_selective_logits import selective_action_token_loss  # noqa: E402


def compare_case(*, empty_supervision: bool, bf16_autocast: bool) -> dict[str, object]:
    import torch
    import torch.nn.functional as F
    from transformers import Qwen3Config, __version__
    from transformers.models.qwen3.modeling_qwen3 import Qwen3ForCausalLM

    if __version__ != EXPECTED_TRANSFORMERS:
        raise RuntimeError(
            f"pinned Transformers mismatch: expected={EXPECTED_TRANSFORMERS}, observed={__version__}"
        )

    torch.manual_seed(187_051 + int(empty_supervision))
    config = Qwen3Config(
        vocab_size=67,
        hidden_size=32,
        intermediate_size=64,
        num_hidden_layers=2,
        num_attention_heads=4,
        num_key_value_heads=2,
        head_dim=8,
        max_position_embeddings=32,
        use_cache=False,
        tie_word_embeddings=False,
    )
    full_model = Qwen3ForCausalLM(config).float().eval()
    sparse_model = copy.deepcopy(full_model)
    input_ids = torch.tensor([[1, 4, 7, 9, 11, 13, 17, 19, 23]], dtype=torch.long)
    attention_mask = torch.ones_like(input_ids)

    # `targets` is the exact shifted-label tensor used by the trainer. Index j
    # addresses model hidden/logit position j, which predicts targets[:, j].
    if empty_supervision:
        targets = torch.full((1, input_ids.shape[1] - 1), -100, dtype=torch.long)
    else:
        targets = torch.tensor(
            [[-100, 7, -100, 11, 13, -100, 19, -100]], dtype=torch.long
        )
    active_positions = torch.nonzero(targets[0] != -100, as_tuple=False).flatten()
    if active_positions.numel() and not torch.equal(
        targets[0].index_select(0, active_positions),
        input_ids[0].index_select(0, active_positions + 1),
    ):
        raise AssertionError("synthetic active targets do not match causal next-token IDs")

    def autocast_context():
        return torch.autocast("cpu", dtype=torch.bfloat16, enabled=bf16_autocast)

    full_model.zero_grad(set_to_none=True)
    with autocast_context():
        full_output = full_model(input_ids=input_ids, attention_mask=attention_mask, use_cache=False)
        full_logits = full_output.logits[:, :-1, :].contiguous().float()
        full_loss = F.cross_entropy(
            full_logits.reshape(-1, full_logits.shape[-1]),
            targets.reshape(-1),
            ignore_index=-100,
            reduction="sum",
        )
    full_loss.backward()

    sparse_model.zero_grad(set_to_none=True)
    with autocast_context():
        sparse_loss, sparse_output, helper_positions = selective_action_token_loss(
            sparse_model,
            input_ids=input_ids,
            attention_mask=attention_mask,
            causal_targets=targets,
        )
    sparse_logits = sparse_output.logits.float()
    if not torch.equal(helper_positions, active_positions):
        raise AssertionError("training helper selected a different set of causal logit positions")
    sparse_loss.backward()

    reference_selected_logits = full_logits.index_select(1, active_positions)
    numeric_rtol, numeric_atol = (5e-3, 1e-4) if bf16_autocast else (1e-5, 1e-6)
    torch.testing.assert_close(
        sparse_logits, reference_selected_logits, rtol=numeric_rtol, atol=numeric_atol
    )
    torch.testing.assert_close(sparse_loss, full_loss, rtol=numeric_rtol, atol=numeric_atol)

    compared = 0
    max_gradient_abs_difference = 0.0
    for (full_name, full_parameter), (sparse_name, sparse_parameter) in zip(
        full_model.named_parameters(), sparse_model.named_parameters(), strict=True
    ):
        if full_name != sparse_name:
            raise AssertionError("model parameter order/name mismatch")
        full_gradient = full_parameter.grad
        sparse_gradient = sparse_parameter.grad
        if full_gradient is None or sparse_gradient is None:
            if full_gradient is not sparse_gradient:
                raise AssertionError(f"gradient-presence mismatch for {full_name}")
            continue
        difference = (full_gradient - sparse_gradient).abs().max().item()
        max_gradient_abs_difference = max(max_gradient_abs_difference, float(difference))
        torch.testing.assert_close(
            sparse_gradient, full_gradient, rtol=numeric_rtol, atol=numeric_atol
        )
        compared += 1

    return {
        "case": "empty_supervision" if empty_supervision else "mixed_action_labels",
        "compute_mode": "cpu_bf16_autocast" if bf16_autocast else "cpu_fp32",
        "sequence_positions": input_ids.shape[1] - 1,
        "active_action_tokens": int((targets != -100).sum().item()),
        "selected_logit_positions": active_positions.tolist(),
        "full_loss": float(full_loss.item()),
        "selective_loss": float(sparse_loss.item()),
        "compared_parameter_gradients": compared,
        "max_gradient_absolute_difference": max_gradient_abs_difference,
        "target_checkpoint_loaded": False,
        "generation_calls": 0,
        "optimizer_updates": 0,
        "endpoint_trajectories": 0,
    }


def main() -> None:
    import torch
    import transformers

    rows = [
        compare_case(empty_supervision=False, bf16_autocast=False),
        compare_case(empty_supervision=True, bf16_autocast=False),
        compare_case(empty_supervision=False, bf16_autocast=True),
        compare_case(empty_supervision=True, bf16_autocast=True),
    ]
    result = {
        "status": "R3_SELECTIVE_LOGITS_CPU_EQUIVALENCE_PASS",
        "transformers_version": transformers.__version__,
        "torch_version": torch.__version__,
        "device": "cpu",
        "synthetic_tiny_qwen3_forwards": 8,
        "cases": rows,
        "frozen_qwen3_8b_loaded": False,
        "training": False,
        "generation": False,
        "endpoint_evaluation": False,
    }
    print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
