#!/usr/bin/env python3
"""Generation-only mixed-reward smoke for the Task-14 turn-credit gate.

This uses the same instrumented generator as the pilot, but never constructs
policy/ref workers and never performs an optimizer update.  It verifies that a
real group of four Endless rollouts can produce a nonzero episode advantage
and that the returned action-mask/turn spans satisfy the provenance contract.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
from pathlib import Path

import ray
from omegaconf import OmegaConf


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
                "max_input_length": 8192,
                "max_num_batched_tokens": 4096,
                "max_num_seqs": 16,
                "gpu_memory_utilization": 0.65,
                "async_engine": True,
                "batched": False,
                "max_turns": 8,
                "use_conversation_multi_turn": True,
                "zero_reward_on_non_stop": False,
                "sampling_params": {
                    "max_generate_length": 512,
                    "temperature": 0.7,
                    "top_p": 0.95,
                    "min_p": 0.0,
                    "top_k": -1,
                    "stop": ["</command>"],
                    "include_stop_str_in_output": True,
                },
            },
            "trainer": {
                "seed": 13,
                "policy": {"model": {"path": model_path}},
                "placement": {"colocate_all": False},
            },
            "environment": {"skyrl_gym": {"max_env_workers": 8}},
        }
    )


@ray.remote(num_cpus=1)
def run_smoke(cfg, task_dirs: list[str], rollouts_per_task: int, output_path: str):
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
    from terminal_rlsd import build_trajectory_provenance
    from scripts.turn_credit_pilot_train import make_instrumented_generator

    register(id="endless", entry_point="train.sky_endless:SkyRLContainerEnv")
    tokenizer = AutoTokenizer.from_pretrained(
        cfg.trainer.policy.model.path, trust_remote_code=True, use_fast=True
    )
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id

    engines = create_ray_wrapped_inference_engines_from_config(cfg, None, tokenizer)
    client = InferenceEngineClient(engines)
    generator_cls = make_instrumented_generator(SkyRLGymGenerator)
    generator = generator_cls(
        generator_cfg=cfg.generator,
        skyrl_gym_cfg=cfg.environment.skyrl_gym,
        inference_engine_client=client,
        tokenizer=tokenizer,
        model_name=cfg.trainer.policy.model.path,
        condition="baseline",
        seed=int(cfg.trainer.seed),
        critic_client=None,
    )

    groups = []
    try:
        for task_dir_text in task_dirs:
            task_dir = Path(task_dir_text).resolve()
            task = json.loads((task_dir / "task.json").read_text(encoding="utf-8"))
            prompt = [
                {"role": "system", "content": SYSTEM_MESSAGE},
                {"role": "user", "content": USER_TEMPLATE.format(task_description=task["description"])},
            ]
            generator_input = {
                "prompts": [prompt for _ in range(rollouts_per_task)],
                "env_classes": ["endless"] * rollouts_per_task,
                "env_extras": [
                    {
                        "data_source": "endless",
                        "turn_credit_group_id": task_dir.name,
                        "extra_info": {
                            "task_dir": str(task_dir),
                            "task_id": task_dir.name,
                            "max_time": 600,
                            "max_output_length": 20000,
                            "verbose": False,
                        },
                    }
                    for _ in range(rollouts_per_task)
                ],
                "sampling_params": None,
            }
            output = asyncio.run(generator.generate(generator_input))
            rewards = [float(value) for value in output["rewards"]]
            mean = sum(rewards) / len(rewards)
            variance = sum((value - mean) ** 2 for value in rewards) / len(rewards)
            std = math.sqrt(variance)
            raw_advantages = [0.0 if std < 1e-6 else (value - mean) / (std + 1e-6) for value in rewards]
            records = []
            for row_index, (row, advantage) in enumerate(zip(output["turn_metadata"], raw_advantages)):
                record = build_trajectory_provenance(
                    task_id=row["task_id"],
                    rollout_id=row["rollout_id"],
                    group_id=row["group_id"],
                    seed=int(row["seed"]),
                    condition="baseline",
                    terminal_reward=float(row["reward"]),
                    trajectory_advantage=float(advantage),
                    response_token_ids=row["response_ids"],
                    loss_mask=row["loss_mask"],
                    termination_reason=row["stop_reason"],
                    action_texts=[turn.get("generated_action") for turn in row["turns"]],
                    environment_action_texts=[turn.get("environment_action") for turn in row["turns"]],
                    observation_texts=[
                        "\n".join(str(item.get("content", "")) for item in turn.get("observations", []))
                        for turn in row["turns"]
                    ],
                    metadata={"smoke_row": row_index},
                )
                records.append(record.to_dict())
            mixed = len(set(rewards)) > 1
            groups.append(
                {
                    "task_id": task_dir.name,
                    "rewards": rewards,
                    "raw_advantages": raw_advantages,
                    "mixed_reward": mixed,
                    "nonzero_advantage": any(abs(value) > 1e-8 for value in raw_advantages),
                    "trajectory_count": len(records),
                    "turn_counts": [len(row["turns"]) for row in output["turn_metadata"]],
                    "records": records,
                }
            )
            print(json.dumps({k: v for k, v in groups[-1].items() if k != "records"}, sort_keys=True), flush=True)
    finally:
        try:
            asyncio.run(client.teardown())
        except Exception as exc:
            print(f"MIXED_SMOKE_CLEANUP_WARNING {type(exc).__name__}: {exc}", flush=True)
        finally:
            for engine in engines:
                try:
                    ray.kill(engine.inference_engine_actor, no_restart=True)
                except Exception as exc:
                    print(f"MIXED_SMOKE_KILL_WARNING {type(exc).__name__}: {exc}", flush=True)
            if generator.env_executor is not None:
                generator.env_executor.shutdown(wait=True)

    payload = {
        "status": "PASS" if any(group["mixed_reward"] and group["nonzero_advantage"] for group in groups) else "FAIL",
        "task_count": len(groups),
        "rollouts_per_task": rollouts_per_task,
        "groups": groups,
        "optimizer_updates": 0,
    }
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--task-id", action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rollouts-per-task", type=int, default=4)
    args = parser.parse_args()
    cfg = make_config(args.model)
    task_dirs = [str((args.task_root / task_id).resolve()) for task_id in args.task_id]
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
        result = ray.get(run_smoke.remote(cfg, task_dirs, args.rollouts_per_task, str(args.output.resolve())))
    finally:
        ray.shutdown()
    print(json.dumps({"status": result["status"], "output": str(args.output.resolve())}, sort_keys=True))
    if result["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
