"""Screen a fixed pool of official Endless tasks with the pinned SkyRL runtime.

This is intentionally generation-only: it creates real SkyRL gym rollouts but
does not instantiate policy/ref workers or perform optimizer updates.  The
output is aggregate metadata only; raw conversations stay in memory.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections import Counter
from pathlib import Path

import ray
from omegaconf import OmegaConf


def make_config(model_path: str, max_turns: int, temperature: float):
    return OmegaConf.create(
        {
            "generator": {
                "backend": "vllm",
                "run_engines_locally": True,
                "num_inference_engines": 1,
                "inference_engine_tensor_parallel_size": 2,
                "model_dtype": "bfloat16",
                "vllm_v1_disable_multiproc": True,
                "enable_prefix_caching": True,
                "enforce_eager": False,
                "max_input_length": 8192,
                "max_num_batched_tokens": 4096,
                "max_num_seqs": 64,
                "gpu_memory_utilization": 0.8,
                "async_engine": True,
                "batched": False,
                "max_turns": max_turns,
                "use_conversation_multi_turn": True,
                "zero_reward_on_non_stop": False,
                "sampling_params": {
                    "max_generate_length": 512,
                    "temperature": temperature,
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


def summarize_response(tokenizer, response_ids: list[int], stop_reason: str, reward: float) -> tuple[int, int, str]:
    text = tokenizer.decode(response_ids, skip_special_tokens=False)
    commands = text.lower().count("</command>")
    done_actions = text.lower().count("<action>done")
    action_markers = commands + done_actions
    if stop_reason == "length":
        reason = "generation_length"
    elif reward > 0:
        reason = "verifier_success"
    elif action_markers == 0:
        reason = "invalid_action_or_no_action"
    else:
        reason = "verifier_failure_or_incomplete"
    return action_markers, len(response_ids), reason


@ray.remote(num_cpus=1)
def run_screen(cfg, task_dirs: list[str], rollouts_per_task: int, output_path: str):
    # This remote function is the only non-GPU driver.  The two GPU vLLM actor
    # is created by the pinned SkyRL factory below.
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
    tokenizer = AutoTokenizer.from_pretrained(
        cfg.trainer.policy.model.path, trust_remote_code=True, use_fast=True
    )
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
        model_name=cfg.trainer.policy.model.path,
    )

    results = []
    try:
        for task_dir_text in task_dirs:
            task_dir = Path(task_dir_text).resolve()
            task = json.loads((task_dir / "task.json").read_text(encoding="utf-8"))
            prompt = [
                {"role": "system", "content": SYSTEM_MESSAGE},
                {"role": "user", "content": USER_TEMPLATE.format(task_description=task["description"])},
            ]
            prompts = [prompt for _ in range(rollouts_per_task)]
            env_extras = [
                {
                    "data_source": "endless",
                    "extra_info": {
                        "task_dir": str(task_dir),
                        "max_time": 600,
                        "max_output_length": 20000,
                        "verbose": False,
                    },
                }
                for _ in range(rollouts_per_task)
            ]
            generator_input = {
                "prompts": prompts,
                "env_classes": ["endless"] * rollouts_per_task,
                "env_extras": env_extras,
                "sampling_params": None,
            }
            print(f"SCREEN {task_dir.name} n={rollouts_per_task}", flush=True)
            output = asyncio.run(generator.generate(generator_input))
            rewards = [float(value) for value in output["rewards"]]
            rollout_rows = []
            reason_counts = Counter()
            for response_ids, stop_reason, reward in zip(
                output["response_ids"], output["stop_reasons"], rewards
            ):
                turns, response_tokens, reason = summarize_response(
                    tokenizer, response_ids, stop_reason, reward
                )
                reason_counts[reason] += 1
                rollout_rows.append(
                    {
                        "reward": reward,
                        "stop_reason": stop_reason,
                        "action_markers": turns,
                        "response_tokens": response_tokens,
                        "reason": reason,
                    }
                )
            results.append(
                {
                    "task_id": task_dir.name,
                    "num_rollouts": len(rollout_rows),
                    "num_success": sum(row["reward"] > 0 for row in rollout_rows),
                    "success_rate": sum(row["reward"] > 0 for row in rollout_rows) / len(rollout_rows),
                    # The decoded response may contain repeated chat-template
                    # markers, so this is deliberately not presented as an
                    # exact environment-turn count.  The configured
                    # generator.max_turns is the authoritative cap.
                    "configured_max_turns": int(cfg.generator.max_turns),
                    "avg_action_markers": sum(row["action_markers"] for row in rollout_rows)
                    / len(rollout_rows),
                    "avg_response_tokens": sum(row["response_tokens"] for row in rollout_rows)
                    / len(rollout_rows),
                    "stop_reasons": dict(Counter(row["stop_reason"] for row in rollout_rows)),
                    "failure_reason_summary": dict(reason_counts),
                    "rollouts": rollout_rows,
                }
            )
            print(json.dumps(results[-1], sort_keys=True), flush=True)
    finally:
        try:
            # No weight-sync communicator is initialized in generation-only
            # screening.  The pinned vLLM teardown path assumes that it is,
            # so tolerate that known cleanup-only exception and then kill the
            # Ray actor that this process created.
            asyncio.run(client.teardown())
        except Exception as exc:  # pragma: no cover - depends on vLLM worker state
            print(f"SCREEN_CLEANUP_WARNING {type(exc).__name__}: {exc}", flush=True)
        finally:
            for engine in engines:
                try:
                    ray.kill(engine.inference_engine_actor, no_restart=True)
                except Exception as exc:  # pragma: no cover - best-effort owned actor cleanup
                    print(f"SCREEN_KILL_WARNING {type(exc).__name__}: {exc}", flush=True)
            if generator.env_executor is not None:
                generator.env_executor.shutdown(wait=True)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rollouts-per-task", type=int, default=4)
    parser.add_argument("--max-turns", type=int, default=8)
    parser.add_argument("--temperature", type=float, default=0.7)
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
    if not task_dirs:
        raise RuntimeError(f"no staged task SIFs under {args.task_root}")
    cfg = make_config(args.model, args.max_turns, args.temperature)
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
        rows = ray.get(run_screen.remote(cfg, task_dirs, args.rollouts_per_task, str(args.output.resolve())))
    finally:
        ray.shutdown()
    print(json.dumps({"tasks": len(rows), "output": str(args.output.resolve())}, sort_keys=True))


if __name__ == "__main__":
    main()
