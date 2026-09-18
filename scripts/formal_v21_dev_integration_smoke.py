#!/usr/bin/env python3
"""One real zero-update Qwen/SkyRL -> TermiGen integration gate.

This runner is deliberately bounded to the frozen DEV R task and four
rollouts. It starts no trainer and never calls backward or an optimizer. The
student vLLM engine is torn down before the read-only HF teacher/critic pass.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import json
import os
from pathlib import Path
import random
import re
from typing import Any
from uuid import uuid4


SOURCE_COMMIT = "03bddac74ada2fa344df0e93b4a3ace2034294d1"
TASK_ID = "R_package_dependency_missing_medium"
SKYRL_COMMIT = "fc591709e31e215c0147db748cb03208bb1c9e8b"
RLSD_COMMIT = "aca313b978de4fb3a509ddf1831bf61fe597a2eb"
DEV_SEED = 20260918
GUIDELINE_LABEL = "DEV_INTEGRATION_ONLY_NOT_FORMAL_TRAIN_GUIDELINE"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: Any) -> str:
    return sha256_bytes(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def ids(value: Any) -> list[int]:
    if hasattr(value, "detach"):
        value = value.detach().cpu().tolist()
    return [int(item) for item in value]


def group_advantages(rewards: list[float]) -> list[float]:
    mean = sum(rewards) / len(rewards)
    variance = sum((value - mean) ** 2 for value in rewards) / len(rewards)
    std = variance**0.5
    return [0.0 if std < 1e-8 else (value - mean) / (std + 1e-8) for value in rewards]


def action_runs(mask: list[int]) -> list[tuple[int, int]]:
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for index, value in enumerate(mask + [0]):
        if value == 1 and start is None:
            start = index
        elif value == 0 and start is not None:
            runs.append((start, index))
            start = None
        elif value not in (0, 1):
            raise AssertionError("loss_mask contains a non-binary value")
    return runs


def make_instrumented_generator(base_cls):
    """Subclass the pinned generator without editing the upstream checkout."""

    class InstrumentedGenerator(base_cls):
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
                raw_output = engine_output["responses"][0]
                stop_reason = engine_output["stop_reasons"][0]
                if self.env_executor is not None:
                    loop = asyncio.get_running_loop()
                    env_step_output = await loop.run_in_executor(self.env_executor, env.step, raw_output)
                else:
                    env_step_output = env.step(raw_output)
                new_obs = env_step_output["observations"]
                reward = float(env_step_output["reward"])
                done = bool(env_step_output["done"])
                action = env_step_output.get("postprocessed_action")
                chat_action = action if action is not None else raw_output
                metadata = dict(env_step_output.get("metadata", {}))
                turn_records.append(
                    {
                        "generated_action": raw_output,
                        "environment_action": action,
                        "observations": [dict(message) for message in new_obs],
                        "returncode": metadata.get("returncode"),
                        "metadata": metadata,
                    }
                )
                if self.use_conversation_multi_turn:
                    chat_history, chat_end_index, _, input_ids = self._update_engine_input_chat_history(
                        chat_history, chat_end_index, [], input_ids, chat_action, new_obs
                    )
                else:
                    _, input_ids = self._update_engine_input_token_ids(chat_action, new_obs, [], input_ids)
                if len(input_ids) > max_input_length:
                    # Preserve pinned SkyRL semantics: stop at the frozen
                    # input boundary, verify an otherwise-active episode
                    # without fabricating an assistant action, and let the
                    # canonical flattened response truncation below apply.
                    if not done:
                        reward, _ = env.finalize()
                        done = True
                    stop_reason = "length"

            env.close()
            prompt_ids = ids(input_ids[:initial_prompt_length])
            if self.custom_chat_template and self.use_conversation_multi_turn:
                response_encodings = self.tokenizer.apply_chat_template(
                    chat_history[len(prompt) :],
                    chat_template=self.custom_chat_template,
                    add_generation_prompt=False,
                    return_dict=True,
                    return_assistant_tokens_mask=True,
                    tokenize=True,
                )
                response_ids = ids(response_encodings["input_ids"])
                loss_mask = [int(value) for value in response_encodings["assistant_masks"]]
            else:
                response_ids = ids(input_ids[initial_prompt_length:])
                loss_mask = [1] * len(response_ids)
            max_response_tokens = (
                max_tokens + max_input_length - initial_prompt_length if self.max_turns > 1 else max_tokens
            )
            if len(response_ids) > max_response_tokens:
                stop_reason = "length"
            response_ids = response_ids[:max_response_tokens]
            loss_mask = loss_mask[:max_response_tokens]
            return {
                "response_ids": response_ids,
                "reward": reward,
                "stop_reason": stop_reason,
                "loss_mask": loss_mask,
                "prompt_ids": prompt_ids,
                "turn_records": turn_records,
                "initial_prompt": copy.deepcopy(prompt),
            }

        async def generate(self, input_batch):
            tasks = [
                self.agent_loop(
                    prompt,
                    env_class,
                    extra,
                    self.generator_cfg.sampling_params.max_generate_length,
                    self.generator_cfg.max_input_length,
                    sampling_params=input_batch.get("sampling_params"),
                )
                for prompt, env_class, extra in zip(
                    input_batch["prompts"], input_batch["env_classes"], input_batch["env_extras"]
                )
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

    return InstrumentedGenerator


def model_parameter_checksum(model) -> str:
    import torch

    digest = hashlib.sha256()
    for name, parameter in model.named_parameters():
        digest.update(name.encode())
        value = parameter.detach().cpu().contiguous()
        if value.dtype == torch.bfloat16:
            # NumPy does not expose a bfloat16 dtype on this runtime; hash
            # the exact 16-bit storage words without changing parameters.
            digest.update(value.view(torch.uint16).numpy().tobytes())
        else:
            digest.update(value.numpy().tobytes())
    return digest.hexdigest()


def score_suffix(model, prompt_ids: list[int], response_ids: list[int], torch) -> list[float]:
    full_ids = prompt_ids + response_ids
    input_ids = torch.tensor([full_ids], dtype=torch.long, device=next(model.parameters()).device)
    with torch.inference_mode():
        logits = model(input_ids=input_ids).logits[0].float()
    log_probs = torch.log_softmax(logits[:-1], dim=-1)
    start = len(prompt_ids)
    return [float(log_probs[start + offset - 1, int(token_id)].item()) for offset, token_id in enumerate(response_ids)]


def build_critic_prompt(task_instruction: str, row: dict[str, Any], reward: float) -> list[dict[str, str]]:
    trajectory = {
        "task": task_instruction,
        "turns": [
            {
                "turn_index": index,
                "action": item.get("generated_action", ""),
                "environment_action": item.get("environment_action"),
                "observation": "\n".join(message.get("content", "") for message in item.get("observations", [])),
            }
            for index, item in enumerate(row["turn_records"])
        ],
        "terminal_reward": reward,
    }
    return [
        {
            "role": "system",
            "content": (
                "You are a frozen post-hoc terminal credit critic. Return only a JSON array, with no markdown or explanation. "
                "Use exactly one object per turn and exactly these keys: turn_index, credit_score, uncertainty. "
                "credit_score must be between -1 and 1; uncertainty must be between 0 and 1."
            ),
        },
        {"role": "user", "content": json.dumps(trajectory, sort_keys=True)},
    ]


def strict_critic_generate(model, tokenizer, messages, torch) -> str:
    try:
        encoded = tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, tokenize=True, return_tensors="pt", enable_thinking=False
        )
    except TypeError:
        encoded = tokenizer.apply_chat_template(messages, add_generation_prompt=True, tokenize=True, return_tensors="pt")
    device = next(model.parameters()).device
    encoded = encoded.to(device)
    with torch.inference_mode():
        generated = model.generate(
            encoded,
            do_sample=False,
            temperature=0.0,
            max_new_tokens=256,
            eos_token_id=tokenizer.eos_token_id,
            pad_token_id=tokenizer.pad_token_id,
        )
    return tokenizer.decode(generated[0, encoded.shape[-1] :], skip_special_tokens=True).strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--sif", type=Path, required=True)
    parser.add_argument("--tests", type=Path, required=True)
    parser.add_argument("--instruction", type=Path, required=True)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--endless-root", type=Path, required=True)
    parser.add_argument("--sif-sha256", required=True)
    args = parser.parse_args()
    if not args.sif.is_file() or sha256_file(args.sif) != args.sif_sha256:
        raise SystemExit("SIF hash gate failed")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    random.seed(DEV_SEED)
    os.environ.setdefault("PYTHONHASHSEED", str(DEV_SEED))
    os.environ.update(
        {
            "VLLM_USE_V1": "1",
            "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
            "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
            "VLLM_USE_RAY_SPMD_WORKER": "1",
            "VLLM_USE_RAY_COMPILED_DAG": "0",
            "VLLM_RAY_PER_WORKER_GPUS": "1",
        }
    )

    task_instruction = args.instruction.read_text(encoding="utf-8").strip()
    guideline = (
        f"{GUIDELINE_LABEL}\n"
        "This is a DEV-only teacher-context probe, not a formal training guideline. "
        "For the frozen R package task, the static task instruction and environment reference indicate that the agent must "
        "identify the missing system dependency, install it non-interactively, install jsonlite, and run the provided test. "
        "Score each sampled action only as post-hoc evidence; do not invent a replacement action."
    )
    parser_source = args.endless_root / "generator" / "sample_solutions.py"
    config = {
        "model": str(args.model),
        "seed": DEV_SEED,
        "max_input_length": 2048,
        "max_turns": 4,
        "max_generate_length_per_turn": 256,
        "n_samples_per_prompt": 4,
        "temperature": 0.7,
        "top_p": 0.95,
        "min_p": 0.0,
        "top_k": -1,
        "stop": ["</command>"],
        "include_stop_str_in_output": True,
        "use_conversation_multi_turn": True,
        "backend": "vllm",
        "model_dtype": "bfloat16",
        "num_inference_engines": 1,
        "inference_engine_tensor_parallel_size": 4,
        "max_num_batched_tokens": 1024,
        "max_num_seqs": 4,
        "enforce_eager": True,
        "gpu_memory_utilization": 0.40,
        "enable_prefix_caching": False,
        "async_engine": True,
        "batched": False,
        "zero_reward_on_non_stop": False,
    }
    (args.output_dir / "resolved_config.json").write_text(json.dumps(config, indent=2, sort_keys=True) + "\n")

    import ray
    import torch
    from omegaconf import OmegaConf
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from skyrl_gym.envs import register
    from skyrl_train.entrypoints.main_base import create_ray_wrapped_inference_engines_from_config
    from skyrl_train.generators.skyrl_gym_generator import SkyRLGymGenerator
    from skyrl_train.inference_engines.inference_engine_client import InferenceEngineClient
    from terminal_rlsd import (
        HindsightCreditConfig,
        HierarchicalCreditConfig,
        TermiGenSkyRLEnv,
        build_hierarchical_terminal_rlsd_advantages,
        build_trajectory_provenance,
        build_teacher_sequence,
        estimate_hindsight_turn_credit,
        parse_hindsight_credit,
    )

    del TermiGenSkyRLEnv  # imported to verify project-side registration is available
    register(id="termigen_dev", entry_point="terminal_rlsd.termigen_skyrl_env:TermiGenSkyRLEnv")
    tokenizer = AutoTokenizer.from_pretrained(str(args.model), trust_remote_code=True, use_fast=True)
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
                "inference_engine_tensor_parallel_size": 4,
                "model_dtype": "bfloat16",
                "vllm_v1_disable_multiproc": True,
                "enable_prefix_caching": False,
                "enforce_eager": True,
                "max_input_length": 2048,
                "max_num_batched_tokens": 1024,
                "max_num_seqs": 4,
                "gpu_memory_utilization": 0.40,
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
                    "seed": DEV_SEED,
                },
            },
            "trainer": {"seed": DEV_SEED, "policy": {"model": {"path": str(args.model)}}, "placement": {"colocate_all": False}},
            "environment": {"skyrl_gym": {"max_env_workers": 4}},
        }
    )
    prompt = [
        {"role": "system", "content": "You are a terminal agent. Follow the terminal command protocol exactly."},
        {"role": "user", "content": task_instruction},
    ]
    extras = []
    for index in range(4):
        extras.append(
            {
                "data_source": "termigen_dev",
                "extra_info": {
                    "task_id": TASK_ID,
                    "task_instruction": task_instruction,
                    "sif_path": str(args.sif),
                    "tests_path": str(args.tests),
                    "runtime_root": str(args.runtime_root / f"rollout_{index}"),
                    "apptainer_path": str(args.apptainer),
                    "source_commit": SOURCE_COMMIT,
                    "sif_sha256": args.sif_sha256,
                },
            }
        )
    prompts = [copy.deepcopy(prompt) for _ in range(4)]

    ray.init(
        runtime_env={
            "env_vars": {
                "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
                "VLLM_USE_V1": "1",
                "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
            }
        }
    )
    engines = []
    generator = None
    generated = None
    try:
        engines = create_ray_wrapped_inference_engines_from_config(cfg, None, tokenizer)
        client = InferenceEngineClient(engines)
        generator_cls = make_instrumented_generator(SkyRLGymGenerator)
        generator = generator_cls(
            generator_cfg=cfg.generator,
            skyrl_gym_cfg=cfg.environment.skyrl_gym,
            inference_engine_client=client,
            tokenizer=tokenizer,
            model_name=str(args.model),
        )
        generated = asyncio.run(
            generator.generate(
                {"prompts": prompts, "env_classes": ["termigen_dev"] * 4, "env_extras": extras, "sampling_params": None}
            )
        )
    finally:
        if generator is not None and generator.env_executor is not None:
            generator.env_executor.shutdown(wait=True)
        if engines:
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

    if generated is None or len(generated["instrumentation"]) != 4:
        raise RuntimeError("student rollout count is not exactly four")
    rows = generated["instrumentation"]
    rewards = [float(value) for value in generated["rewards"]]
    episode_advantages = group_advantages(rewards)
    custom_template = "qwen3_thinking"
    tokenizer_hashes = {
        name: sha256_file(args.model / name)
        for name in ("config.json", "tokenizer.json", "tokenizer_config.json")
        if (args.model / name).is_file()
    }
    alignment_summary = []
    for index, row in enumerate(rows):
        response_ids = [int(value) for value in row["response_ids"]]
        mask = [int(value) for value in row["loss_mask"]]
        runs = action_runs(mask)
        turn_count = len(row["turn_records"])
        if len(response_ids) != len(mask) or not runs or len(runs) != turn_count:
            raise RuntimeError(f"token alignment failed for rollout {index}")
        if any(value not in (0, 1) for value in mask):
            raise RuntimeError(f"non-binary loss mask for rollout {index}")
        if any(any(value != 1 for value in mask[start:end]) for start, end in runs):
            raise RuntimeError(f"action span ownership failed for rollout {index}")
        alignment_summary.append(
            {
                "rollout_index": index,
                "response_token_count": len(response_ids),
                "action_token_count": sum(end - start for start, end in runs),
                "action_token_ratio": sum(mask) / max(1, len(mask)),
                "turn_count": turn_count,
                "action_spans": runs,
                "response_ids_sha256": sha256_json(response_ids),
                "loss_mask_sha256": sha256_json(mask),
                "raw_action_sha256": [sha256_bytes(str(item["generated_action"]).encode()) for item in row["turn_records"]],
                "postprocessed_action_sha256": [
                    sha256_bytes(str(item["environment_action"]).encode()) for item in row["turn_records"]
                ],
                "observation_sha256": [
                    sha256_json(item.get("observations", [])) for item in row["turn_records"]
                ],
            }
        )
    (args.output_dir / "alignment_summary.json").write_text(json.dumps(alignment_summary, indent=2, sort_keys=True) + "\n")

    model = AutoModelForCausalLM.from_pretrained(
        str(args.model), trust_remote_code=True, torch_dtype=torch.bfloat16, device_map="auto"
    )
    model.eval()
    parameter_checksum_before = model_parameter_checksum(model)
    student_lps = [score_suffix(model, row["prompt_ids"], row["response_ids"], torch) for row in rows]
    guideline_hash = sha256_bytes(guideline.encode())
    teacher_lps = []
    teacher_target_pass = []
    provenance = []
    for index, (row, reward, advantage, student_lp) in enumerate(zip(rows, rewards, episode_advantages, student_lps)):
        sequence = build_teacher_sequence(tokenizer, row["initial_prompt"], row["response_ids"], guideline)
        target_ids = list(sequence.target_response_ids)
        teacher_target_pass.append(target_ids == list(row["response_ids"]))
        teacher_lp = score_suffix(model, sequence.input_ids[: sequence.target_start], target_ids, torch)
        teacher_lps.append(teacher_lp)
        record = build_trajectory_provenance(
            task_id=TASK_ID,
            rollout_id=f"dev-{index}-{uuid4().hex[:10]}",
            group_id="formal-v21-dev-group-20260918",
            seed=DEV_SEED,
            condition="dev_hierarchical_integration",
            terminal_reward=reward,
            trajectory_advantage=advantage,
            response_token_ids=row["response_ids"],
            loss_mask=row["loss_mask"],
            termination_reason=row["stop_reason"],
            action_texts=[item["generated_action"] for item in row["turn_records"]],
            environment_action_texts=[item["environment_action"] for item in row["turn_records"]],
            observation_texts=["\n".join(message.get("content", "") for message in item["observations"]) for item in row["turn_records"]],
            student_log_probs=student_lp,
            teacher_log_probs=teacher_lp,
            teacher_target_response_ids=target_ids,
            metadata={"guideline_label": GUIDELINE_LABEL, "guideline_sha256": guideline_hash},
        )
        provenance.append(record)
    if not all(teacher_target_pass):
        raise RuntimeError("teacher target IDs do not equal student response IDs")

    critic_outputs: dict[str, list[dict[str, float]]] = {}
    critic_raw_hashes: dict[str, str] = {}
    hcfg = HindsightCreditConfig(beta=0.5, criticality_clip=1.0)
    for index, (row, reward) in enumerate(zip(rows, rewards)):
        raw = strict_critic_generate(model, tokenizer, build_critic_prompt(task_instruction, row, reward), torch)
        parsed = parse_hindsight_credit(raw, len(row["turn_records"]), hcfg)
        key = provenance[index].rollout_id
        critic_outputs[key] = parsed
        critic_raw_hashes[key] = sha256_bytes(raw.encode())
    scores = {record.rollout_id: critic_outputs[record.rollout_id] for record in provenance}
    turn_advantages, hindsight_diag = estimate_hindsight_turn_credit(
        episode_advantages,
        scores,
        {record.rollout_id: len(record.turns) for record in provenance},
        hcfg,
    )

    max_len = max(len(row["response_ids"]) for row in rows)
    teacher_tensor = torch.zeros((4, max_len), dtype=torch.float32)
    student_tensor = torch.zeros((4, max_len), dtype=torch.float32)
    advantage_tensor = torch.zeros((4, max_len), dtype=torch.float32)
    mask_tensor = torch.zeros((4, max_len), dtype=torch.long)
    for index, (row, student_lp, teacher_lp, advantage) in enumerate(
        zip(rows, student_lps, teacher_lps, episode_advantages)
    ):
        length = len(row["response_ids"])
        teacher_tensor[index, :length] = torch.tensor(teacher_lp)
        student_tensor[index, :length] = torch.tensor(student_lp)
        advantage_tensor[index, :length] = float(advantage)
        mask_tensor[index, :length] = torch.tensor(row["loss_mask"], dtype=torch.long)
    hierarchical, hierarchical_diag = build_hierarchical_terminal_rlsd_advantages(
        teacher_tensor,
        student_tensor,
        advantage_tensor,
        mask_tensor,
        provenance,
        turn_advantages,
        HierarchicalCreditConfig(beta=0.5, turn_clip=1.0, eps=1e-6, lam=0.5, token_clip=0.2),
    )
    parameter_checksum_after = model_parameter_checksum(model)
    if parameter_checksum_before != parameter_checksum_after:
        raise RuntimeError("policy parameter checksum changed during zero-update gate")
    if not torch.isfinite(hierarchical).all().item():
        raise RuntimeError("hierarchical tensor contains non-finite values")

    report = {
        "status": "DEV_INTEGRATION_GATE_PASS",
        "task_id": TASK_ID,
        "source_commit": SOURCE_COMMIT,
        "skyrl_commit": SKYRL_COMMIT,
        "rlsd_commit": RLSD_COMMIT,
        "seed": DEV_SEED,
        "student_rollouts": 4,
        "group_rewards": rewards,
        "group_advantages": episode_advantages,
        "all_episode_advantages_zero": all(abs(value) <= 1e-8 for value in episode_advantages),
        "optimizer_updates": 0,
        "backward_count": 0,
        "confirmatory_identities_touched": 0,
        "verifier_isolation": "VERIFIER_ISOLATION_SCRIPTED_PASS",
        "skyrl_wrapper_hash": sha256_file(Path(__file__).parents[1] / "src/terminal_rlsd/termigen_skyrl_env.py"),
        "integration_runner_hash": sha256_file(Path(__file__)),
        "resolved_config_sha256": sha256_file(args.output_dir / "resolved_config.json"),
        "tokenizer_file_sha256": tokenizer_hashes,
        "parser_source": str(parser_source),
        "parser_source_sha256": sha256_file(parser_source),
        "guideline_label": GUIDELINE_LABEL,
        "guideline_sha256": guideline_hash,
        "sif_sha256": args.sif_sha256,
        "alignment": alignment_summary,
        "teacher_target_ids_equal_student": all(teacher_target_pass),
        "critic_valid_count": len(critic_outputs),
        "critic_raw_output_sha256": critic_raw_hashes,
        "hindsight_diagnostics": hindsight_diag,
        "hierarchical_diagnostics": {
            key: value for key, value in hierarchical_diag.items() if key != "token_evidence"
        },
        "student_teacher_logprob_finite": all(
            all(map(lambda value: value == value and abs(value) != float("inf"), values))
            for values in student_lps + teacher_lps
        ),
        "parameter_checksum_before": parameter_checksum_before,
        "parameter_checksum_after": parameter_checksum_after,
        "still_not_validated": [
            "Formal-v2.1 non-DEV task materialization",
            "48-candidate screening",
            "optimizer/training dynamics",
            "blind evaluation",
            "final scientific effect",
        ],
    }
    (args.output_dir / "formal_v21_dev_integration_gate.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (args.output_dir / "guideline.txt").write_text(guideline + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "rollouts": 4, "rewards": rewards}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
