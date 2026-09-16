#!/usr/bin/env python3
"""Run the frozen student-only held-out evaluation for one final export.

One vLLM request contains the eight held-out tasks for a single evaluation
seed.  This preserves the required task-by-seed grid while avoiding any
teacher/oracle/optimizer code path.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
from typing import Any

import ray
from omegaconf import OmegaConf


EVAL_SEEDS = (101, 103, 107, 109, 113, 127, 131, 137)


def make_config(model_path: str):
    return OmegaConf.create(
        {
            "generator": {
                "backend": "vllm",
                "run_engines_locally": True,
                "num_inference_engines": 1,
                "inference_engine_tensor_parallel_size": 2,
                "model_dtype": "bfloat16",
                "vllm_v1_disable_multiproc": True,
                "enable_prefix_caching": False,
                "enforce_eager": True,
                "max_input_length": 2048,
                "max_num_batched_tokens": 4096,
                "max_num_seqs": 8,
                "gpu_memory_utilization": 0.4,
                "async_engine": True,
                "batched": False,
                "max_turns": 4,
                "use_conversation_multi_turn": True,
                "zero_reward_on_non_stop": False,
                "sampling_params": {
                    "max_generate_length": 256,
                    "temperature": 0.7,
                    "top_p": 0.95,
                    "min_p": 0.0,
                    "top_k": -1,
                    "stop": ["</command>"],
                    "include_stop_str_in_output": True,
                },
            },
            "trainer": {
                "seed": 42,
                "policy": {"model": {"path": model_path}},
                "placement": {"colocate_all": False},
            },
            "environment": {"skyrl_gym": {"max_env_workers": 8}},
        }
    )


def summarize_response(tokenizer, response_ids: list[int], stop_reason: str, reward: float) -> dict[str, Any]:
    text = tokenizer.decode(response_ids, skip_special_tokens=False)
    action_markers = text.lower().count("</command>") + text.lower().count("<action>done")
    if stop_reason == "length":
        reason = "generation_length"
    elif reward > 0:
        reason = "verifier_success"
    elif action_markers == 0:
        reason = "invalid_action_or_no_action"
    else:
        reason = "verifier_failure_or_incomplete"
    return {
        "reward": float(reward),
        "stop_reason": stop_reason,
        "action_markers": action_markers,
        "response_tokens": len(response_ids),
        "reason": reason,
    }


@ray.remote(num_cpus=1)
def run_eval(cfg, task_dirs: list[str], model_path: str, checkpoint_id: str) -> list[dict[str, Any]]:
    for key, value in {
        "VLLM_USE_V1": "1",
        "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
        "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
        "VLLM_USE_RAY_SPMD_WORKER": "1",
        "VLLM_USE_RAY_COMPILED_DAG": "0",
        "VLLM_RAY_PER_WORKER_GPUS": "1",
    }.items():
        os.environ[key] = value

    from transformers import AutoTokenizer
    from skyrl_gym.envs import register
    from skyrl_train.entrypoints.main_base import create_ray_wrapped_inference_engines_from_config
    from skyrl_train.generators.skyrl_gym_generator import SkyRLGymGenerator
    from skyrl_train.inference_engines.inference_engine_client import InferenceEngineClient
    from generator.sample_solutions import SYSTEM_MESSAGE, USER_TEMPLATE

    register(id="endless", entry_point="train.sky_endless:SkyRLContainerEnv")
    tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True, use_fast=True)
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id

    engines = create_ray_wrapped_inference_engines_from_config(cfg, None, tokenizer)
    client = InferenceEngineClient(engines)
    generator = SkyRLGymGenerator(
        generator_cfg=cfg.generator,
        skyrl_gym_cfg=cfg.environment.skyrl_gym,
        inference_engine_client=client,
        tokenizer=tokenizer,
        model_name=model_path,
    )

    task_records = []
    for task_dir_text in task_dirs:
        task_dir = Path(task_dir_text).resolve()
        task = json.loads((task_dir / "task.json").read_text(encoding="utf-8"))
        task_records.append(
            {
                "task_id": task_dir.name,
                "task_dir": str(task_dir),
                "prompt": [
                    {"role": "system", "content": SYSTEM_MESSAGE},
                    {"role": "user", "content": USER_TEMPLATE.format(task_description=task["description"])},
                ],
            }
        )

    results: list[dict[str, Any]] = []
    try:
        for evaluation_seed in EVAL_SEEDS:
            generator_input = {
                "prompts": [record["prompt"] for record in task_records],
                "env_classes": ["endless"] * len(task_records),
                "env_extras": [
                    {
                        "data_source": "endless",
                        "extra_info": {
                            "task_dir": record["task_dir"],
                            "task_id": record["task_id"],
                            "max_time": 600,
                            "max_output_length": 20000,
                            "verbose": False,
                        },
                    }
                    for record in task_records
                ],
                "sampling_params": {
                    "max_tokens": 256,
                    "min_tokens": 1,
                    "temperature": 0.7,
                    "top_p": 0.95,
                    "top_k": -1,
                    "min_p": 0.0,
                    "stop": ["</command>"],
                    "include_stop_str_in_output": True,
                    "skip_special_tokens": False,
                    "seed": evaluation_seed,
                },
            }
            print(f"EVAL seed={evaluation_seed} tasks={len(task_records)}", flush=True)
            output = asyncio.run(generator.generate(generator_input))
            for record, response_ids, stop_reason, reward in zip(
                task_records, output["response_ids"], output["stop_reasons"], output["rewards"]
            ):
                row = summarize_response(tokenizer, response_ids, stop_reason, float(reward))
                row.update(
                    {
                        "checkpoint_id": checkpoint_id,
                        "model_path": model_path,
                        "task_id": record["task_id"],
                        "eval_seed": evaluation_seed,
                    }
                )
                results.append(row)
            print(json.dumps(results[-len(task_records) :], sort_keys=True), flush=True)
    finally:
        try:
            asyncio.run(client.teardown())
        except Exception as exc:  # cleanup-only vLLM teardown warning
            print(f"EVAL_CLEANUP_WARNING {type(exc).__name__}: {exc}", flush=True)
        finally:
            for engine in engines:
                try:
                    ray.kill(engine.inference_engine_actor, no_restart=True)
                except Exception as exc:
                    print(f"EVAL_KILL_WARNING {type(exc).__name__}: {exc}", flush=True)
            if generator.env_executor is not None:
                generator.env_executor.shutdown(wait=True)
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--checkpoint-id", required=True)
    parser.add_argument("--task-id", action="append", default=None)
    args = parser.parse_args()

    task_dirs = sorted(
        str(path.resolve())
        for path in args.task_root.iterdir()
        if path.is_dir()
        and path.name.startswith("task_")
        and (args.task_id is None or path.name in args.task_id)
        and (path / "container.sif").is_file()
    )
    if len(task_dirs) != 8:
        raise RuntimeError(f"formal held-out evaluation requires exactly 8 staged tasks, got {len(task_dirs)}")
    cfg = make_config(args.model)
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
        rows = ray.get(run_eval.remote(cfg, task_dirs, str(Path(args.model).resolve()), args.checkpoint_id))
    finally:
        ray.shutdown()
    if len(rows) != 64:
        raise RuntimeError(f"formal held-out evaluation requires 64 trajectories per checkpoint, got {len(rows)}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rows, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "trajectories": len(rows), "output": str(args.output.resolve())}))


if __name__ == "__main__":
    main()
