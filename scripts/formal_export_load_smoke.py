#!/usr/bin/env python3
"""CPU-only read-only load/forward smoke for completed formal exports."""

from __future__ import annotations

import argparse
import gc
import json
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


def check(path: Path) -> dict[str, object]:
    path = path.resolve()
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
    inputs = tokenizer("Return only: ok", return_tensors="pt")
    with torch.inference_mode():
        output = model(**inputs)
        generated = model.generate(**inputs, max_new_tokens=1, do_sample=False)
    expected_vocab = int(getattr(model.config, "vocab_size", output.logits.shape[-1]))
    if (
        output.logits.shape[0] != 1
        or output.logits.shape[1] != inputs["input_ids"].shape[1]
        or output.logits.shape[-1] != expected_vocab
    ):
        raise RuntimeError(f"unexpected logits shape for {path}: {tuple(output.logits.shape)}")
    if not torch.isfinite(output.logits).all().item():
        raise RuntimeError(f"non-finite logits for {path}")
    if generated.shape[0] != 1 or generated.shape[1] < inputs["input_ids"].shape[1]:
        raise RuntimeError(f"generation smoke failed for {path}")
    result = {
        "status": "PASS",
        "path": str(path),
        "tokenizer": type(tokenizer).__name__,
        "model": type(model).__name__,
        "logits_shape": list(output.logits.shape),
        "generated_tokens": int(generated.shape[1] - inputs["input_ids"].shape[1]),
    }
    del model, tokenizer, output, generated, inputs
    gc.collect()
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = [check(path) for path in args.path]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "exports": len(results)}))


if __name__ == "__main__":
    main()
