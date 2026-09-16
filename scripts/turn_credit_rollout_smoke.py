#!/usr/bin/env python3
"""Bounded real Endless rollout with project-side turn provenance.

This script intentionally does generation only.  It subclasses the pinned
SkyRL generator to retain the per-step chat history that the public generator
output flattens, then performs one read-only Transformers forward to obtain
student action-token log-probabilities for the critic-free mechanism probe.
No optimizer, trainer, teacher, or formal-v2 task selection is involved.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import os
from pathlib import Path
from typing import Any
from uuid import uuid4


def _ids(value: Any) -> list[int]:
    if hasattr(value, "detach"):
        value = value.detach().cpu().tolist()
    return [int(item) for item in value]


def _texts(messages: list[dict[str, str]]) -> str:
    return "\n".join(str(message.get("content", "")) for message in messages)


def _group_advantages(rewards: list[float]) -> list[float]:
    if not rewards:
        return []
    mean = sum(rewards) / len(rewards)
    variance = sum((reward - mean) ** 2 for reward in rewards) / len(rewards)
    std = variance**0.5
    return [0.0 if std < 1e-8 else (reward - mean) / (std + 1e-8) for reward in rewards]


def make_instrumented_generator(base_cls):
    """Build a subclass without modifying the pinned SkyRL checkout."""

    class _InstrumentedGenerator(base_cls):
        async def agent_loop(self, prompt, env_class, env_extras, max_tokens, max_input_length, sampling_params=None):
            import skyrl_gym
            from skyrl_train.inference_engines.base import InferenceEngineInput

            env_extras["max_turns"] = self.max_turns
            env_config = self.skyrl_gym_cfg.get(env_class, {})
            env = skyrl_gym.make(env_class, env_config=env_config, extras=env_extras)
            trajectory_id = uuid4().hex
            done = False
            chat_history = copy.deepcopy(prompt)
            chat_end_index = len(chat_history)
            chat_history, _ = env.init(chat_history)
            input_ids = self.tokenizer.apply_chat_template(
                chat_history, add_generation_prompt=not self.use_conversation_multi_turn, tokenize=True
            )
            initial_prompt_length = len(input_ids)
            turn_records: list[dict[str, Any]] = []
            stop_reason = "stop"
            reward = 0.0

            while not done:
                if self.use_conversation_multi_turn:
                    engine_input = InferenceEngineInput(
                        prompts=[chat_history], trajectory_ids=[trajectory_id], sampling_params=sampling_params
                    )
                else:
                    engine_input = InferenceEngineInput(
                        prompt_token_ids=[input_ids], trajectory_ids=[trajectory_id], sampling_params=sampling_params
                    )
                engine_output = await self.inference_engine_client.generate(engine_input)
                output = engine_output["responses"][0]
                stop_reason = engine_output["stop_reasons"][0]
                if self.env_executor is not None:
                    loop = asyncio.get_running_loop()
                    env_step_output = await loop.run_in_executor(self.env_executor, env.step, output)
                else:
                    env_step_output = env.step(output)
                new_obs = env_step_output["observations"]
                reward = float(env_step_output["reward"])
                done = bool(env_step_output["done"])
                generated_action = output
                environment_action = env_step_output.get("postprocessed_action")
                if environment_action is not None:
                    output = environment_action
                turn_records.append(
                    {
                        "generated_action": generated_action,
                        "environment_action": environment_action,
                        "observations": [dict(message) for message in new_obs],
                    }
                )

                if self.use_conversation_multi_turn:
                    chat_history, chat_end_index, _, input_ids = self._update_engine_input_chat_history(
                        chat_history, chat_end_index, [], input_ids, output, new_obs
                    )
                else:
                    _, input_ids = self._update_engine_input_token_ids(output, new_obs, [], input_ids)
                if len(input_ids) > max_input_length:
                    stop_reason = "length"
                    break

            env.close()
            prompt_ids = _ids(input_ids[:initial_prompt_length])
            if self.custom_chat_template and self.use_conversation_multi_turn:
                response_encodings = self.tokenizer.apply_chat_template(
                    chat_history[len(prompt) :],
                    chat_template=self.custom_chat_template,
                    add_generation_prompt=False,
                    return_dict=True,
                    return_assistant_tokens_mask=True,
                    tokenize=True,
                )
                response_ids = _ids(response_encodings["input_ids"])
                loss_mask = [int(value) for value in response_encodings["assistant_masks"]]
            else:
                response_ids = _ids(input_ids[initial_prompt_length:])
                loss_mask = [int(value) for value in ([0] * 0)]
                if not self.use_conversation_multi_turn:
                    # The bounded smoke is configured for Qwen3 custom masks;
                    # retain a conservative fallback for a non-custom model.
                    loss_mask = [1] * len(response_ids)
            max_response_tokens = (
                max_tokens + max_input_length - initial_prompt_length if self.max_turns > 1 else max_tokens
            )
            if len(response_ids) > max_response_tokens:
                stop_reason = "length"
            response_ids = response_ids[:max_response_tokens]
            loss_mask = loss_mask[:max_response_tokens]
            if not turn_records:
                raise RuntimeError("real rollout produced no environment turns")
            return {
                "response_ids": response_ids,
                "reward": reward,
                "stop_reason": stop_reason,
                "loss_mask": loss_mask,
                "prompt_ids": prompt_ids,
                "turn_records": turn_records,
            }

        async def generate(self, input_batch):
            prompts = input_batch["prompts"]
            env_classes = input_batch["env_classes"]
            env_extras = input_batch["env_extras"]
            sampling_params = input_batch.get("sampling_params")
            max_tokens = self.generator_cfg.sampling_params.max_generate_length
            max_input_length = self.generator_cfg.max_input_length
            tasks = [
                self.agent_loop(
                    prompt,
                    env_class,
                    extra,
                    max_tokens,
                    max_input_length,
                    sampling_params=sampling_params,
                )
                for prompt, env_class, extra in zip(prompts, env_classes, env_extras)
            ]
            rows = await asyncio.gather(*tasks)
            return {
                "prompt_token_ids": [row["prompt_ids"] for row in rows],
                "response_ids": [row["response_ids"] for row in rows],
                "rewards": [row["reward"] for row in rows],
                "loss_masks": [row["loss_mask"] for row in rows],
                "stop_reasons": [row["stop_reason"] for row in rows],
                "instrumentation": rows,
            }

    return _InstrumentedGenerator


def score_student_log_probs(rows: list[dict[str, Any]], model_path: str) -> list[list[float]]:
    """Score the sampled response tokens with one read-only HF forward."""

    import torch
    from transformers import AutoModelForCausalLM

    model = AutoModelForCausalLM.from_pretrained(
        model_path, trust_remote_code=True, torch_dtype=torch.bfloat16, device_map="cuda"
    )
    model.eval()
    scored: list[list[float]] = []
    with torch.inference_mode():
        for row in rows:
            full_ids = row["prompt_ids"] + row["response_ids"]
            input_ids = torch.tensor([full_ids], dtype=torch.long, device="cuda")
            logits = model(input_ids=input_ids).logits[0]
            log_probs = torch.log_softmax(logits[:-1].float(), dim=-1)
            response_start = len(row["prompt_ids"])
            values = []
            for offset, token_id in enumerate(row["response_ids"]):
                position = response_start + offset
                values.append(float(log_probs[position - 1, int(token_id)].item()))
            scored.append(values)
    del model
    return scored


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rollouts-per-task", type=int, default=2)
    parser.add_argument("--max-turns", type=int, default=4)
    args = parser.parse_args()
    if args.rollouts_per_task < 2:
        raise ValueError("use at least two rollouts so group-relative advantages are auditable")
    task_dir = (args.task_root / args.task_id).resolve()
    if not (task_dir / "container.sif").is_file():
        raise FileNotFoundError(task_dir / "container.sif")

    # Import heavyweight runtime dependencies only on the server.
    import ray
    from omegaconf import OmegaConf
    from transformers import AutoTokenizer
    from skyrl_gym.envs import register
    from skyrl_train.entrypoints.main_base import create_ray_wrapped_inference_engines_from_config
    from skyrl_train.generators.skyrl_gym_generator import SkyRLGymGenerator
    from skyrl_train.inference_engines.inference_engine_client import InferenceEngineClient
    from generator.sample_solutions import SYSTEM_MESSAGE, USER_TEMPLATE
    from terminal_rlsd import TurnCreditConfig, build_trajectory_provenance, estimate_turn_credit

    for key, value in {
        "VLLM_USE_V1": "1",
        "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
        "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
        "VLLM_USE_RAY_SPMD_WORKER": "1",
        "VLLM_USE_RAY_COMPILED_DAG": "0",
        "VLLM_RAY_PER_WORKER_GPUS": "1",
    }.items():
        os.environ[key] = value
    register(id="endless", entry_point="train.sky_endless:SkyRLContainerEnv")
    tokenizer = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True, use_fast=True)
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id
    cfg = OmegaConf.create(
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
                "max_input_length": 4096,
                "max_num_batched_tokens": 2048,
                "max_num_seqs": 4,
                # Keep the bounded smoke below the startup free-memory gate;
                # this is a runtime resource budget, not a training setting.
                "gpu_memory_utilization": 0.55,
                "async_engine": True,
                "batched": False,
                "max_turns": args.max_turns,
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
            "trainer": {"seed": 13013, "policy": {"model": {"path": args.model}}, "placement": {"colocate_all": False}},
            "environment": {"skyrl_gym": {"max_env_workers": 2}},
        }
    )
    task = json.loads((task_dir / "task.json").read_text(encoding="utf-8"))
    prompt = [
        {"role": "system", "content": SYSTEM_MESSAGE},
        {"role": "user", "content": USER_TEMPLATE.format(task_description=task["description"])},
    ]
    prompts = [prompt for _ in range(args.rollouts_per_task)]
    extras = [
        {
            "data_source": "endless",
            "extra_info": {
                "task_dir": str(task_dir),
                "task_id": args.task_id,
                "max_time": 600,
                "max_output_length": 12000,
                "verbose": False,
            },
        }
        for _ in range(args.rollouts_per_task)
    ]
    ray.init(
        runtime_env={
            "env_vars": {
                "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
                "VLLM_USE_V1": "1",
                "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
            }
        }
    )
    engines = create_ray_wrapped_inference_engines_from_config(cfg, None, tokenizer)
    client = InferenceEngineClient(engines)
    generator_cls = make_instrumented_generator(SkyRLGymGenerator)
    generator = generator_cls(
        generator_cfg=cfg.generator,
        skyrl_gym_cfg=cfg.environment.skyrl_gym,
        inference_engine_client=client,
        tokenizer=tokenizer,
        model_name=args.model,
    )
    try:
        generated = asyncio.run(
            generator.generate(
                {
                    "prompts": prompts,
                    "env_classes": ["endless"] * len(prompts),
                    "env_extras": extras,
                    "sampling_params": None,
                }
            )
        )
    finally:
        try:
            asyncio.run(client.teardown())
        except Exception as exc:
            print(f"TASK13_CLEANUP_WARNING {type(exc).__name__}: {exc}", flush=True)
        for engine in engines:
            try:
                ray.kill(engine.inference_engine_actor, no_restart=True)
            except Exception as exc:
                print(f"TASK13_KILL_WARNING {type(exc).__name__}: {exc}", flush=True)
        if generator.env_executor is not None:
            generator.env_executor.shutdown(wait=True)
        ray.shutdown()

    raw_rows = generated["instrumentation"]
    student_log_probs = score_student_log_probs(raw_rows, args.model)
    rewards = [float(value) for value in generated["rewards"]]
    advantages = _group_advantages(rewards)
    provenance = []
    for index, (row, reward, advantage, log_probs) in enumerate(
        zip(raw_rows, rewards, advantages, student_log_probs)
    ):
        record = build_trajectory_provenance(
            task_id=args.task_id,
            rollout_id=f"task13-{index}-{uuid4().hex[:12]}",
            group_id=f"task13-group-{args.task_id}",
            seed=13013,
            condition="bounded_smoke",
            terminal_reward=reward,
            trajectory_advantage=advantage,
            response_token_ids=row["response_ids"],
            loss_mask=row["loss_mask"],
            termination_reason=row["stop_reason"],
            action_texts=[item["generated_action"] for item in row["turn_records"]],
            environment_action_texts=[item["environment_action"] for item in row["turn_records"]],
            observation_texts=[_texts(item["observations"]) for item in row["turn_records"]],
            student_log_probs=log_probs,
            teacher_target_response_ids=row["response_ids"],
            metadata={"prompt_token_count": len(row["prompt_ids"]), "teacher_scored": False},
        )
        provenance.append(record)
    turn_advantages, diagnostics = estimate_turn_credit(
        None, provenance, TurnCreditConfig(enabled=True, mix=0.5, criticality_clip=1.0)
    )
    rows = []
    for record in provenance:
        for turn in record.turns:
            rows.append(
                {
                    "rollout_id": record.rollout_id,
                    "terminal_reward": record.terminal_reward,
                    "trajectory_advantage": record.trajectory_advantage,
                    "turn": turn.turn_index,
                    "action_summary": (turn.action_text or "").replace("\n", " ")[:240],
                    "token_span": [turn.action_start, turn.action_end],
                    "mean_nll": turn.mean_nll,
                    "candidate_turn_credit": turn_advantages[(record.rollout_id, turn.turn_index)],
                    "teacher_delta_mean": turn.teacher_delta_mean,
                }
            )
    payload = {
        "schema_version": 1,
        "task_id": args.task_id,
        "rollouts": len(provenance),
        "real_multi_turn": any(len(record.turns) > 1 for record in provenance),
        "teacher_forward_performed": False,
        "optimizer_updates": 0,
        "student_logprob_forward": True,
        "group_rewards": rewards,
        "provenance": [record.to_dict() for record in provenance],
        "turn_table": rows,
        "estimator_diagnostics": diagnostics,
        "environment": {
            "YWJ_ROOT": "/mnt/data/ywj",
            "project_root": "/mnt/data/ywj/rlsd_terminal_runtime08/project",
            "model_path": args.model,
            "gpu_ids": os.environ.get("CUDA_VISIBLE_DEVICES", "unspecified"),
            "cache_root": os.environ.get("HF_HOME"),
            "tmp_root": os.environ.get("TMPDIR"),
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "output": str(args.output), "turns": len(rows), "real_multi_turn": payload["real_multi_turn"]}, sort_keys=True))


if __name__ == "__main__":
    main()
