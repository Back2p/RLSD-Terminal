#!/usr/bin/env python3
"""Compare canonical and metadata-only evaluation views on a synthetic prompt."""

from __future__ import annotations

import argparse
import gc
import json
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


RUNS = (
    "baseline/seed_11",
    "rlsd/seed_11",
    "rlsd/seed_23",
    "baseline/seed_23",
    "baseline/seed_37",
    "rlsd/seed_37",
    "rlsd/seed_53",
    "baseline/seed_53",
    "baseline/seed_71",
    "rlsd/seed_71",
)


def load_forward(path: Path) -> tuple[torch.Tensor, int, str, list[int]]:
    tokenizer = AutoTokenizer.from_pretrained(
        str(path), local_files_only=True, trust_remote_code=True, use_fast=True
    )
    model = AutoModelForCausalLM.from_pretrained(
        str(path),
        local_files_only=True,
        trust_remote_code=True,
        use_safetensors=True,
        torch_dtype=torch.bfloat16,
        low_cpu_mem_usage=True,
        device_map="cpu",
    )
    model.eval()
    inputs = tokenizer("Synthetic compatibility probe: return only OK.", return_tensors="pt")
    with torch.inference_mode():
        logits = model(**inputs).logits.float().cpu()
        next_token = int(logits[0, -1].argmax().item())
        generated = model.generate(**inputs, max_new_tokens=1, do_sample=False)
    generated_ids = generated[0].tolist()
    model_name = type(model).__name__
    del model, tokenizer, inputs
    gc.collect()
    return logits, next_token, model_name, generated_ids


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    records: list[dict[str, object]] = []
    for rel in RUNS:
        canonical = (args.root / rel / "exports/global_step_20/policy").resolve()
        compat = (args.root / rel / "eval_compat/global_step_20/policy").resolve()
        canonical_logits, canonical_next, canonical_model, canonical_generated = load_forward(canonical)
        eval_logits, eval_next, eval_model, eval_generated = load_forward(compat)
        if canonical_logits.shape != eval_logits.shape:
            raise RuntimeError(f"logits shape mismatch for {rel}")
        max_abs_diff = float((canonical_logits - eval_logits).abs().max().item())
        if not torch.allclose(canonical_logits, eval_logits, atol=1e-5, rtol=1e-5):
            raise RuntimeError(f"logits mismatch for {rel}: max_abs_diff={max_abs_diff}")
        if canonical_next != eval_next or canonical_generated != eval_generated:
            raise RuntimeError(f"greedy generation mismatch for {rel}")
        records.append(
            {
                "run": rel,
                "status": "PASS",
                "canonical_model_class": canonical_model,
                "eval_model_class": eval_model,
                "logits_shape": list(canonical_logits.shape),
                "max_abs_logit_diff": max_abs_diff,
                "greedy_next_token": canonical_next,
                "generated_token_ids": canonical_generated,
            }
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(records, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "runs": len(records)}))


if __name__ == "__main__":
    main()
