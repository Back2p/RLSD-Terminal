#!/usr/bin/env python3
"""vLLM-only synthetic smoke; it never creates an Endless environment or reward."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    import vllm

    llm = vllm.LLM(
        model=str(args.model.resolve()),
        tensor_parallel_size=2,
        dtype="bfloat16",
        gpu_memory_utilization=0.4,
        enforce_eager=True,
        max_model_len=2048,
        trust_remote_code=True,
        disable_log_stats=True,
    )
    sampling = vllm.SamplingParams(temperature=0.0, top_p=1.0, max_tokens=4)
    outputs = llm.generate(
        ["Synthetic vLLM compatibility probe. Reply with OK."], sampling, use_tqdm=False
    )
    if len(outputs) != 1 or not outputs[0].outputs:
        raise RuntimeError("vLLM synthetic generation returned no output")
    result = {
        "status": "PASS",
        "vllm_version": getattr(vllm, "__version__", "unknown"),
        "model": str(args.model.resolve()),
        "prompt_kind": "synthetic_non_heldout",
        "generated_token_count": len(outputs[0].outputs[0].token_ids),
        "reward_or_environment_used": False,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
