#!/usr/bin/env python3
"""DEV-only same-seed Qwen restart determinism check.

This script makes two fresh vLLM/Ray lifecycles and performs one direct
non-environment generation per lifecycle.  It never calls a verifier and does
not write a formal screening ledger.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any


DEV_TASK_ID = "R_package_dependency_missing_medium"
DEV_SEED = 274


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def build_prompt(instruction: str) -> list[dict[str, str]]:
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE

    return [
        {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE},
        {"role": "user", "content": instruction},
    ]


def run_lifecycle(model_path: Path, prompt: list[dict[str, str]], seed: int) -> str:
    import ray
    from transformers import AutoTokenizer
    from skyrl_train.entrypoints.main_base import create_ray_wrapped_inference_engines_from_config
    from skyrl_train.inference_engines.base import InferenceEngineInput
    from skyrl_train.inference_engines.inference_engine_client import InferenceEngineClient

    from formal_v21_qwen_screen import build_config, sampling_params

    tokenizer = AutoTokenizer.from_pretrained(str(model_path), trust_remote_code=True, use_fast=True)
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id
    cfg = build_config(str(model_path))
    engines = []
    client = None
    ray.init(
        runtime_env={
            "env_vars": {
                "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
                "VLLM_USE_V1": "1",
                "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
            }
        }
    )
    try:
        engines = create_ray_wrapped_inference_engines_from_config(cfg, None, tokenizer)
        client = InferenceEngineClient(engines)

        async def generate() -> str:
            result = await client.generate(
                InferenceEngineInput(
                    prompts=[prompt],
                    trajectory_ids=["formal-v21-dev-timeout-replay"],
                    sampling_params=sampling_params(seed),
                )
            )
            return str(result["responses"][0])

        return asyncio.run(generate())
    finally:
        if client is not None:
            try:
                asyncio.run(client.teardown())
            except Exception:
                pass
        for engine in engines:
            try:
                ray.kill(engine.inference_engine_actor, no_restart=True)
            except Exception:
                pass
        ray.shutdown()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--instruction", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    instruction = args.instruction.read_text(encoding="utf-8").strip()
    prompt = build_prompt(instruction)
    outputs = [run_lifecycle(args.model, prompt, DEV_SEED) for _ in range(2)]
    hashes = [sha256_text(value) for value in outputs]
    report: dict[str, Any] = {
        "status": "DEV_DETERMINISTIC_REPLAY_PASS" if outputs[0] == outputs[1] else "BLOCKED_SCREENING_REPLAY_NONDETERMINISTIC",
        "task_id": DEV_TASK_ID,
        "formal_screening_identity_touched": 0,
        "verifier_called": False,
        "training_started": False,
        "effective_seed": DEV_SEED,
        "lifecycle_count": 2,
        "first_assistant_output_sha256": hashes,
        "first_assistant_output_bytes": [len(value.encode("utf-8")) for value in outputs],
        "byte_for_byte_equal": outputs[0] == outputs[1],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"] == "DEV_DETERMINISTIC_REPLAY_PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
