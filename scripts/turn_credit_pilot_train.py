#!/usr/bin/env python3
"""Run one real Task-16 turn-credit pilot condition/seed.

This is a small project overlay around the pinned SkyRL trainer.  It keeps
SkyRL's GRPO computation and policy-loss path intact, carrying only compact
turn metadata through the batch.  Arm A leaves the computed advantages
untouched; Arms B/C replace advantages only on contiguous action spans after
the original GRPO advantage has been computed.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import json
import importlib.util
import math
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Mapping, Sequence
from uuid import uuid4

def _ids(value: Any) -> list[int]:
    if hasattr(value, "detach"):
        value = value.detach().cpu().tolist()
    return [int(item) for item in value]


def _finite(value: float) -> bool:
    return math.isfinite(float(value))


def _critic_prompt(prompt: list[dict[str, str]], turns: list[dict[str, Any]], reward: float) -> list[dict[str, str]]:
    compact_turns = []
    for index, turn in enumerate(turns):
        observations = "\n".join(str(item.get("content", "")) for item in turn.get("observations", []))
        compact_turns.append(
            {
                "turn_index": index,
                "action": str(turn.get("environment_action") or turn.get("generated_action") or "")[:2400],
                "observation": observations[:2400],
            }
        )
    task_text = "\n".join(str(message.get("content", "")) for message in prompt)
    user = {
        "task": task_text[:4000],
        "turns": compact_turns,
        "terminal_verifier_reward": float(reward),
    }
    return [
        {
            "role": "system",
            "content": (
                "You are a frozen post-hoc credit assessor. Review the completed "
                "trajectory and assign bounded relative credit to each turn. "
                "Use the terminal outcome and observations only after completion. "
                "Return JSON array only, with exactly one object per turn and no "
                "markdown or explanation. Each object must have exactly these keys: "
                "turn_index (integer), credit_score (number in [-1,1]), "
                "uncertainty (number in [0,1])."
            ),
        },
        {"role": "user", "content": json.dumps(user, sort_keys=True)},
    ]


def make_instrumented_generator(base_cls, *, task86_config: Mapping[str, Any] | None = None):
    """Subclass the pinned generator without editing the upstream checkout."""

    class InstrumentedGenerator(base_cls):
        def __init__(
            self,
            *args,
            condition: str,
            seed: int,
            lifecycle_manager=None,
            task86_config: Mapping[str, Any] | None = None,
            **kwargs,
        ):
            super().__init__(*args, **kwargs)
            self.turn_credit_condition = condition
            self.turn_credit_seed = int(seed)
            self.lifecycle_manager = lifecycle_manager
            self.task86_config = dict(task86_config or {})

        async def agent_loop(
            self,
            prompt,
            env_class,
            env_extras,
            max_tokens,
            max_input_length,
            sampling_params=None,
            sample_index: int = 0,
        ):
            import skyrl_gym
            from skyrl_train.inference_engines.base import InferenceEngineInput

            working_extras = copy.deepcopy(dict(env_extras))
            extra_info = working_extras.get("extra_info") or {}
            task_id = str(extra_info.get("task_id") or Path(str(extra_info.get("task_dir", "unknown"))).name)
            schedule_update = extra_info.get("schedule_update")
            rollout_seed = None
            rollout_slot = None
            rollout_sampling_seeds: list[int] = []
            sampled_action_token_ids: list[list[int]] = []
            if self.task86_config:
                from terminal_rlsd.task86_wiring import (
                    TASK86_ENV_ID,
                    assert_task86_prompt,
                    paired_rollout_seed,
                    prepare_task86_env_extras,
                    register_task86_environment,
                )
                from skyrl_gym.envs import register
                from skyrl_gym.envs.registration import registry

                if env_class != TASK86_ENV_ID:
                    raise ValueError(f"Task86 rollout received an unexpected environment class: {env_class}")
                # Register in the exact process that will call skyrl_gym.make.
                # The driver/Ray experiment task also registers this adapter,
                # but generator placement can differ across SkyRL versions.
                register_task86_environment(registry=registry, register=register)
                if type(schedule_update) is not int or schedule_update < 1:
                    raise ValueError("Task86 rollout requires frozen schedule_update metadata")
                from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE

                system_sha256 = hashlib.sha256(ENDLESS_SYSTEM_MESSAGE.encode("utf-8")).hexdigest()
                if system_sha256 != self.task86_config["system_message_sha256"]:
                    raise RuntimeError("Task86 TermiGen system message differs from the frozen config identity")
                assert_task86_prompt(
                    prompt,
                    str(extra_info.get("task_instruction", "")),
                    ENDLESS_SYSTEM_MESSAGE,
                )
                working_extras, rollout_seed = prepare_task86_env_extras(
                    working_extras,
                    runtime_root=self.task86_config["runtime_root"],
                    seed=self.turn_credit_seed,
                    sample_index=sample_index,
                    max_turns=int(self.max_turns),
                )
                extra_info = working_extras["extra_info"]
                rollout_slot = int(extra_info["rollout_slot"])
                from skyrl_train.inference_engines.utils import get_sampling_params_for_backend

                base_sampling_params = (
                    get_sampling_params_for_backend(self.generator_cfg.backend, self.generator_cfg.sampling_params)
                    if sampling_params is None
                    else dict(sampling_params)
                )
            else:
                working_extras["max_turns"] = self.max_turns
                base_sampling_params = sampling_params
            env_config = self.skyrl_gym_cfg.get(env_class, {})
            env = skyrl_gym.make(env_class, env_config=env_config, extras=working_extras)
            trajectory_id = uuid4().hex
            done = False
            chat_history = copy.deepcopy(prompt)
            chat_end_index = len(chat_history)
            input_ids = []
            initial_prompt_length = 0
            turn_records: list[dict[str, Any]] = []
            stop_reason = "stop"
            reward = 0.0
            try:
                chat_history, _ = env.init(chat_history)
                input_ids = self.tokenizer.apply_chat_template(
                    chat_history,
                    add_generation_prompt=not self.use_conversation_multi_turn,
                    tokenize=True,
                )
                initial_prompt_length = len(input_ids)

                while not done and (
                    not self.task86_config or len(turn_records) < int(self.max_turns)
                ):
                    request_params = base_sampling_params
                    if self.task86_config:
                        from terminal_rlsd.task86_wiring import paired_rollout_seed

                        request_params = dict(base_sampling_params)
                        request_seed = paired_rollout_seed(
                            self.turn_credit_seed,
                            task_id,
                            int(schedule_update),
                            sample_index,
                            len(turn_records),
                        )
                        request_params["seed"] = request_seed
                        rollout_sampling_seeds.append(request_seed)
                    if self.use_conversation_multi_turn:
                        engine_input = InferenceEngineInput(
                            prompts=[chat_history],
                            trajectory_ids=[trajectory_id],
                            sampling_params=request_params,
                        )
                    else:
                        engine_input = InferenceEngineInput(
                            prompt_token_ids=[input_ids],
                            trajectory_ids=[trajectory_id],
                            sampling_params=request_params,
                        )
                    engine_output = await self.inference_engine_client.generate(engine_input)
                    generated_action = engine_output["responses"][0]
                    stop_reason = engine_output["stop_reasons"][0]
                    if self.task86_config:
                        response_token_ids = engine_output.get("response_token_ids")
                        if not isinstance(response_token_ids, list) or len(response_token_ids) != 1:
                            raise RuntimeError("Task86 VLLM call did not return one original sampled-token sequence")
                        sampled = response_token_ids[0]
                        if not isinstance(sampled, list) or not sampled:
                            raise RuntimeError("Task86 VLLM call returned empty original sampled-token IDs")
                        if any(isinstance(value, bool) or not isinstance(value, int) for value in sampled):
                            raise TypeError("Task86 original sampled-token IDs must be integers")
                        sampled_action_token_ids.append(list(sampled))
                    if self.env_executor is not None:
                        loop = asyncio.get_running_loop()
                        env_step_output = await loop.run_in_executor(self.env_executor, env.step, generated_action)
                    else:
                        env_step_output = env.step(generated_action)
                    new_obs = env_step_output["observations"]
                    reward = float(env_step_output["reward"])
                    done = bool(env_step_output["done"])
                    output = env_step_output.get("postprocessed_action") or generated_action
                    turn_records.append(
                        {
                            "turn_index": len(turn_records),
                            "sampling_seed": rollout_sampling_seeds[-1] if rollout_sampling_seeds else None,
                            "generated_action": str(generated_action),
                            "environment_action": None if output == generated_action else str(output),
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
                if self.task86_config and not done and hasattr(env, "finalize"):
                    reward, _ = env.finalize()
                    done = True
            finally:
                env.close()
            prompt_ids = _ids(input_ids[:initial_prompt_length])
            max_response_tokens = (
                max_tokens + max_input_length - initial_prompt_length if self.max_turns > 1 else max_tokens
            )
            if self.task86_config:
                from terminal_rlsd.task159_smoke import encode_task86_action_response
                from terminal_rlsd.task159_smoke import token_ids_sha256

                response_ids, loss_mask = encode_task86_action_response(
                    self.tokenizer,
                    chat_history[len(prompt) :],
                    custom_chat_template=self.custom_chat_template,
                    use_conversation_multi_turn=self.use_conversation_multi_turn,
                    actual_response_ids=_ids(input_ids[initial_prompt_length:]),
                    sampled_action_token_ids=sampled_action_token_ids,
                    expected_action_message_count=len(turn_records),
                    max_response_tokens=max_response_tokens,
                )
                if len(sampled_action_token_ids) != len(turn_records):
                    raise RuntimeError("Task86 sampled token sequence count differs from executed environment actions")
                sampled_action_token_id_sha256 = [token_ids_sha256(values) for values in sampled_action_token_ids]
                sampled_action_token_counts = [len(values) for values in sampled_action_token_ids]
            elif self.custom_chat_template and self.use_conversation_multi_turn:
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
                loss_mask = [1] * len(response_ids)
                if len(response_ids) > max_response_tokens:
                    stop_reason = "length"
                response_ids = response_ids[:max_response_tokens]
                loss_mask = loss_mask[:max_response_tokens]
            if not turn_records:
                raise RuntimeError("real rollout produced no environment turns")

            extra_info = working_extras.get("extra_info") or {}
            task_id = str(extra_info.get("task_id") or Path(str(extra_info.get("task_dir", "unknown"))).name)
            group_id = str(working_extras.get("turn_credit_group_id") or extra_info.get("turn_credit_group_id") or task_id)
            row: dict[str, Any] = {
                "task_id": task_id,
                "rollout_id": trajectory_id,
                "group_id": group_id,
                "seed": self.turn_credit_seed,
                "schedule_update": schedule_update,
                "sample_index": sample_index if self.task86_config else None,
                "rollout_slot": rollout_slot,
                "effective_seed": rollout_seed,
                "rollout_sampling_seeds": rollout_sampling_seeds,
                "condition": self.turn_credit_condition,
                "reward": float(reward),
                "response_ids": response_ids,
                "loss_mask": loss_mask,
                "turns": turn_records,
                "sampled_action_token_id_sha256": (
                    sampled_action_token_id_sha256 if self.task86_config else None
                ),
                "sampled_action_token_counts": sampled_action_token_counts if self.task86_config else None,
                "stop_reason": stop_reason,
                "critic_raw": None,
                "critic_records": None,
                "critic_valid": None,
                "critic_fallback_reason": None,
                "critic_prompt": _critic_prompt(prompt, turn_records, reward)
                if self.turn_credit_condition in ("hindsight", "hierarchical")
                else None,
            }
            return row

        async def generate(self, input_batch):
            prompts = input_batch["prompts"]
            env_classes = input_batch["env_classes"]
            env_extras = input_batch["env_extras"]
            sampling_params = input_batch.get("sampling_params")
            max_tokens = self.generator_cfg.sampling_params.max_generate_length
            max_input_length = self.generator_cfg.max_input_length
            if not (len(prompts) == len(env_classes) == len(env_extras)):
                raise ValueError("SkyRL generator input fields have different batch lengths")
            sample_indices = [0] * len(prompts)
            if self.task86_config:
                from terminal_rlsd.task86_wiring import TASK86_ENV_ID, task86_sample_indices

                if any(env_class != TASK86_ENV_ID for env_class in env_classes):
                    raise ValueError("Task86 batch contains an unexpected environment class")
                updates = {
                    int((extra.get("extra_info") or {}).get("schedule_update", 0))
                    for extra in env_extras
                }
                if len(updates) != 1:
                    raise ValueError("Task86 generator batch mixes schedule updates")
                update = next(iter(updates))
                expected_ids = self.task86_config["ordered_task_ids_by_update"].get(str(update))
                sample_indices = task86_sample_indices(
                    env_extras,
                    expected_per_prompt=int(self.task86_config["rollouts_per_prompt"]),
                    expected_update=update,
                    expected_task_ids=expected_ids,
                )
            tasks = [
                self.agent_loop(
                    prompt,
                    env_class,
                    env_extra,
                    max_tokens,
                    max_input_length,
                    sampling_params=sampling_params,
                    sample_index=sample_index,
                )
                for prompt, env_class, env_extra, sample_index in zip(
                    prompts, env_classes, env_extras, sample_indices
                )
            ]
            rows = await asyncio.gather(*tasks)
            if self.turn_credit_condition in ("hindsight", "hierarchical"):
                if self.lifecycle_manager is None:
                    raise RuntimeError("hindsight-based arm requires a sequential lifecycle manager")
                await self.lifecycle_manager.score_hindsight_rows(rows)
            return {
                "prompt_token_ids": [
                    _ids(self.tokenizer.apply_chat_template(prompt, add_generation_prompt=True, tokenize=True))
                    for prompt in prompts
                ],
                "response_ids": [row["response_ids"] for row in rows],
                "rewards": [float(row.get("reward", 0.0)) for row in rows],
                "loss_masks": [row["loss_mask"] for row in rows],
                "stop_reasons": [row["stop_reason"] for row in rows],
                "turn_metadata": rows,
                "rollout_metrics": None,
            }

    return InstrumentedGenerator


class TurnCreditTrainerMixin:
    """Add turn-factor application after SkyRL's unmodified GRPO calculation."""

    def build_dataloader(self, dataset, is_train=True):
        # The parquet itself is the frozen schedule.  Do not reshuffle it.
        from torchdata.stateful_dataloader import StatefulDataLoader
        import torch

        batch_size = self.cfg.trainer.train_batch_size if is_train else self.cfg.trainer.eval_batch_size
        seeded_generator = torch.Generator()
        seeded_generator.manual_seed(self.cfg.trainer.seed)
        dataloader = StatefulDataLoader(
            dataset,
            batch_size=batch_size,
            shuffle=False,
            collate_fn=dataset.collate_fn,
            num_workers=0,
            drop_last=True if is_train else False,
            generator=seeded_generator,
        )
        if is_train:
            self.total_training_steps = len(dataloader) * self.cfg.trainer.epochs
        return dataloader

    def convert_to_training_input(self, generator_output, uids, teacher_prompts=None, oracle_guidelines=None):
        training_input = super().convert_to_training_input(
            generator_output, uids, teacher_prompts=teacher_prompts, oracle_guidelines=oracle_guidelines
        )
        training_input.metadata["turn_metadata"] = generator_output.get("turn_metadata", [])
        training_input.metadata["turn_credit_condition"] = str(self.cfg.turn_credit.condition)
        training_input.metadata["turn_credit_seed"] = int(self.cfg.trainer.seed)
        if str(self.cfg.turn_credit.condition) == "hierarchical":
            if teacher_prompts is None or oracle_guidelines is None:
                raise ValueError("hierarchical arm requires teacher prompts and frozen guidelines")
            from terminal_rlsd.alignment import build_teacher_batch

            response_ids = generator_output["response_ids"]
            teacher_batch = build_teacher_batch(
                self.tokenizer, teacher_prompts, response_ids, oracle_guidelines
            )
            expected = [list(row) for row in response_ids]
            if teacher_batch.target_response_ids != expected:
                raise ValueError("teacher target IDs differ from student response IDs")
            training_input.metadata["teacher_target_response_ids"] = teacher_batch.target_response_ids
            training_input.metadata["hierarchical_token_sign_source"] = "A_turn"
        return training_input

    @staticmethod
    def _base_episode_advantages(data) -> list[float]:
        values = []
        for advantage_row, response_mask in zip(data["advantages"], data["response_mask"]):
            positions = response_mask.bool().nonzero(as_tuple=False).flatten()
            values.append(float(advantage_row[positions[0]].item()) if len(positions) else 0.0)
        return values

    def _apply_turn_credit(self, data):
        import torch
        from terminal_rlsd import (
            TurnCreditConfig,
            build_trajectory_provenance,
            estimate_turn_credit,
        )
        from terminal_rlsd.hindsight_credit import HindsightCreditConfig

        metadata = data.metadata.get("turn_metadata") or []
        condition = str(data.metadata.get("turn_credit_condition", "baseline"))
        if len(metadata) != int(data["advantages"].shape[0]):
            raise ValueError("turn provenance count does not match training batch")
        teacher_target_rows = data.metadata.get("teacher_target_response_ids")
        if condition == "hierarchical" and teacher_target_rows is None:
            raise ValueError("hierarchical arm is missing teacher target identity metadata")
        episode_advantages = self._base_episode_advantages(data)
        log_probs = data.get("action_log_probs")
        if log_probs is None:
            raise ValueError("turn credit requires student action log-probs")
        records = []
        for index, (row, episode_advantage) in enumerate(zip(metadata, episode_advantages)):
            response_ids = [int(value) for value in row["response_ids"]]
            loss_mask = [int(value) for value in row["loss_mask"]]
            row_log_probs = [float(value) for value in log_probs[index, : len(response_ids)].tolist()]
            if not all(_finite(value) for value in row_log_probs):
                raise ValueError("student action log-probs contain non-finite values")
            if condition == "hierarchical":
                target_row = [int(value) for value in teacher_target_rows[index]]
                if target_row != response_ids:
                    raise ValueError("teacher target IDs differ from student response IDs")
            critic_records = row.get("critic_records") or []
            if condition in ("hindsight", "hierarchical") and row.get("critic_valid"):
                for turn, critic in zip(row["turns"], critic_records):
                    turn["critic_score"] = float(critic["credit_score"])
            records.append(
                build_trajectory_provenance(
                    task_id=row["task_id"],
                    rollout_id=row["rollout_id"],
                    group_id=row["group_id"],
                    seed=int(row["seed"]),
                    condition=condition,
                    terminal_reward=float(data["custom_rewards"][index].sum().item()) if "custom_rewards" in data else 0.0,
                    trajectory_advantage=episode_advantage,
                    response_token_ids=response_ids,
                    loss_mask=loss_mask,
                    termination_reason=row["stop_reason"],
                    action_texts=[turn.get("generated_action") for turn in row["turns"]],
                    environment_action_texts=[turn.get("environment_action") for turn in row["turns"]],
                    observation_texts=[
                        "\n".join(str(item.get("content", "")) for item in turn.get("observations", []))
                        for turn in row["turns"]
                    ],
                    student_log_probs=row_log_probs,
                    teacher_target_response_ids=(response_ids if condition == "hierarchical" else None),
                    metadata={
                        "critic_valid": row.get("critic_valid"),
                        "critic_fallback_reason": row.get("critic_fallback_reason"),
                        "critic_scores": [turn.get("critic_score") for turn in row["turns"]],
                        "hierarchical_token_sign_source": "A_turn" if condition == "hierarchical" else None,
                        "sampled_action_token_id_sha256": row.get("sampled_action_token_id_sha256"),
                        "sampled_action_token_counts": row.get("sampled_action_token_counts"),
                    },
                )
            )

        if condition == "baseline":
            turn_advantages = {
                (record.rollout_id, turn.turn_index): record.trajectory_advantage
                for record in records
                for turn in record.turns
            }
            diagnostics = {
                "condition": "baseline",
                "turn_count": sum(len(record.turns) for record in records),
                "nontrivial_turn_variation": False,
                "critic_fallback_count": 0,
            }
        elif condition == "nll_turn":
            turn_advantages, diagnostics = estimate_turn_credit(
                log_probs,
                records,
                TurnCreditConfig(enabled=True, mix=0.5, criticality_clip=1.0, eps=1e-6),
            )
            diagnostics["condition"] = "nll_turn"
        elif condition in ("hindsight", "hierarchical"):
            # Reuse Task-13's exact bounded centered-normalized transform, but
            # substitute the validated post-hoc critic score for NLL.
            from collections import defaultdict

            groups = defaultdict(list)
            turn_advantages = {}
            fallback_count = 0
            for record in records:
                critic_valid = bool(record.metadata.get("critic_valid"))
                score_values = record.metadata.get("critic_scores", [])
                if not critic_valid:
                    # Invalid critic output is a trajectory-level explicit
                    # fallback.  Populate every turn before transforming any
                    # valid rows so no invalid trajectory can be dropped or
                    # accidentally normalized against another trajectory.
                    fallback_count += 1
                    for turn in record.turns:
                        turn_advantages[(record.rollout_id, turn.turn_index)] = record.trajectory_advantage
                    continue
                for turn in record.turns:
                    score = score_values[turn.turn_index] if turn.turn_index < len(score_values) else None
                    if score is not None and _finite(score):
                        groups[record.group_id].append((record, turn, float(score)))
                    else:
                        # A malformed per-turn score invalidates only this
                        # trajectory's estimator contribution.  Preserve the
                        # original episode advantage explicitly.
                        fallback_count += 1
                        turn_advantages[(record.rollout_id, turn.turn_index)] = record.trajectory_advantage
            score_ranges = []
            for group_rows in groups.values():
                if not group_rows:
                    continue
                values = [item[2] for item in group_rows]
                mean = sum(values) / len(values)
                variance = sum((value - mean) ** 2 for value in values) / len(values)
                std = variance**0.5
                score_ranges.append(max(values) - min(values))
                for record, turn, value in group_rows:
                    z = 0.0 if std < 1e-6 else max(-1.0, min(1.0, (value - mean) / (std + 1e-6)))
                    transformed = record.trajectory_advantage * (1.0 + 0.5 * z)
                    if not _finite(transformed):
                        transformed = record.trajectory_advantage
                        fallback_count += 1
                    turn_advantages[(record.rollout_id, turn.turn_index)] = transformed
            diagnostics = {
                "condition": condition,
                "turn_count": sum(len(record.turns) for record in records),
                "nontrivial_turn_variation": any(value > 1e-6 for value in score_ranges),
                "critic_fallback_count": fallback_count,
                "critic_score_range_mean": sum(score_ranges) / max(1, len(score_ranges)),
                "critic_invalid_ratio": sum(not bool(row.get("critic_valid")) for row in metadata) / max(1, len(metadata)),
            }
            maximum_invalid_ratio = float(self.cfg.turn_credit.get("max_critic_invalid_ratio", 0.05))
            if not 0.0 <= maximum_invalid_ratio < 1.0:
                raise ValueError("max_critic_invalid_ratio must be in [0, 1)")
            if diagnostics["critic_invalid_ratio"] > maximum_invalid_ratio:
                raise RuntimeError(
                    "Critic fallback ratio exceeds the frozen Task159 limit: "
                    f"{diagnostics['critic_invalid_ratio']:.6f} > {maximum_invalid_ratio:.6f}"
                )
            if condition == "hierarchical":
                diagnostics.update(
                    {
                        "token_refinement_expected": True,
                        "token_sign_source": "A_turn",
                        "teacher_target_ids_equal_student": True,
                    }
                )
        else:
            raise ValueError(f"unknown turn_credit condition: {condition}")

        advantages = data["advantages"]
        action_only_count = 0
        changed_count = 0
        total_action_tokens = 0
        for record_index, record in enumerate(records):
            for turn in record.turns:
                start, end = turn.action_start, turn.action_end
                total_action_tokens += end - start
                if condition != "baseline":
                    value = float(turn_advantages[(record.rollout_id, turn.turn_index)])
                    if abs(value - record.trajectory_advantage) > 1e-8:
                        changed_count += end - start
                    advantages[record_index, start:end] = value
                action_only_count += int(data["loss_mask"][record_index, start:end].sum().item() == end - start)

        diagnostics.update(
            {
                "action_token_count": total_action_tokens,
                "action_span_ownership_pass": action_only_count == sum(len(record.turns) for record in records),
                "changed_action_token_fraction": changed_count / max(1, total_action_tokens),
                "all_advantages_zero": all(abs(value) < 1e-8 for value in episode_advantages),
                "turn_credit_records": [
                    {
                        "task_id": record.task_id,
                        "rollout_id": record.rollout_id,
                        "turn_index": turn.turn_index,
                        "episode_advantage": float(record.trajectory_advantage),
                        "turn_advantage": float(turn_advantages[(record.rollout_id, turn.turn_index)]),
                        "critic_score": (
                            record.metadata.get("critic_scores", [])[turn.turn_index]
                            if turn.turn_index < len(record.metadata.get("critic_scores", []))
                            else None
                        ),
                        "action_token_count": int(turn.action_end - turn.action_start),
                    }
                    for record in records
                    for turn in record.turns
                ],
            }
        )
        if self.cfg.get("task86") is not None and not diagnostics["action_span_ownership_pass"]:
            raise RuntimeError("Task86 Action Loss Mask does not assign exactly one assistant span per environment turn")
        task86_cfg = self.cfg.get("task86")
        if task86_cfg is not None and task86_cfg.get("smoke_budget") is not None:
            from terminal_rlsd.task159_smoke import validate_hindsight_update_signal

            smoke_signal = validate_hindsight_update_signal(
                metadata,
                diagnostics,
                expected_rollouts=int(task86_cfg["smoke_budget"]["expected_rollouts_per_arm"]),
            )
            diagnostics["task159_p2_hindsight_signal_status"] = smoke_signal["status"]
        self.all_metrics.update({f"turn_credit/{key}": value for key, value in diagnostics.items() if isinstance(value, (int, float, bool))})
        return data, records, diagnostics

    @staticmethod
    def _write_provenance(path: str | None, records: Sequence[Any], diagnostics: Mapping[str, Any], step: int) -> None:
        if not path:
            return
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "global_step": int(step),
            "diagnostics": dict(diagnostics),
            "trajectories": [record.to_dict() for record in records],
        }
        with destination.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, sort_keys=True) + "\n")

    def compute_advantages_and_returns(self, data):
        data = super().compute_advantages_and_returns(data)
        data, records, diagnostics = self._apply_turn_credit(data)
        self._write_provenance(
            self.cfg.trainer.turn_credit.get("provenance_path"), records, diagnostics, self.global_step
        )
        return data


def build_experiment_classes():
    from skyrl_train.entrypoints.main_base import BasePPOExp, create_ray_wrapped_inference_engines_from_config
    from skyrl_train.inference_engines.inference_engine_client import InferenceEngineClient
    from skyrl_train.trainer import RayPPOTrainer
    from omegaconf import OmegaConf

    class TurnCreditTrainer(TurnCreditTrainerMixin, RayPPOTrainer):
        pass

    generator_cls_holder: dict[str, Any] = {}

    class TurnCreditExp(BasePPOExp):
        """Task-14 experiment with sequential hindsight critic lifecycle.

        Arm C deliberately destroys the student vLLM actor/placement group
        before creating the frozen critic, then recreates the student engine
        before returning the batch to SkyRL.  This changes only resource
        lifetime, not the rollout, critic prompt, transform, or optimizer.
        """

        def _make_engine_pg(self, cfg):
            from ray.util.placement_group import placement_group
            from skyrl_train.utils import get_ray_pg_ready_with_timeout

            bundles = [
                {"GPU": 1, "CPU": 1}
                for _ in range(
                    int(cfg.generator.num_inference_engines)
                    * int(cfg.generator.inference_engine_tensor_parallel_size)
                )
            ]
            pg = placement_group(bundles, strategy="PACK")
            get_ray_pg_ready_with_timeout(pg, timeout=180)
            return pg

        @staticmethod
        async def _destroy_engine_bundle(engines, pg, label: str) -> None:
            import ray
            from ray.util.placement_group import remove_placement_group

            if engines:
                try:
                    await InferenceEngineClient(engines).teardown()
                except Exception as exc:
                    print(f"TURN_CREDIT_{label}_TEARDOWN_WARNING {type(exc).__name__}: {exc}", flush=True)
                for engine in engines:
                    try:
                        ray.kill(engine.inference_engine_actor, no_restart=True)
                    except Exception as exc:
                        print(f"TURN_CREDIT_{label}_KILL_WARNING {type(exc).__name__}: {exc}", flush=True)
            if pg is not None:
                remove_placement_group(pg)
            await asyncio.sleep(2.0)

        def _create_student_engines(self):
            return create_ray_wrapped_inference_engines_from_config(
                self.cfg, self._student_pg, self.tokenizer
            )

        async def _restore_student_engines(self):
            import ray

            self._student_pg = self._make_engine_pg(self.cfg)
            self._student_engines = self._create_student_engines()
            self._student_client.engines = self._student_engines
            if self._lifecycle_trainer is not None:
                refs = self._lifecycle_trainer.policy_model.async_run_ray_method(
                    "pass_through", "init_weight_sync_state", self._student_client
                )
                await asyncio.to_thread(ray.get, refs)

        async def score_hindsight_rows(self, rows: list[dict[str, Any]]) -> None:
            """Score completed rollouts with a sequential, resource-reused critic."""

            from collections import defaultdict

            from skyrl_train.inference_engines.base import InferenceEngineInput
            from terminal_rlsd.hindsight_credit import HindsightCreditConfig, parse_hindsight_credit
            from vllm.sampling_params import GuidedDecodingParams

            def _critic_schema(turn_count: int) -> dict[str, Any]:
                """The already-frozen wire contract, enforced by vLLM decoding."""

                return {
                    "type": "array",
                    "minItems": turn_count,
                    "maxItems": turn_count,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["turn_index", "credit_score", "uncertainty"],
                        "properties": {
                            "turn_index": {
                                "type": "integer",
                                "minimum": 0,
                                "maximum": turn_count - 1,
                            },
                            "credit_score": {
                                "type": "number",
                                "minimum": -1.0,
                                "maximum": 1.0,
                            },
                            "uncertainty": {
                                "type": "number",
                                "minimum": 0.0,
                                "maximum": 1.0,
                            },
                        },
                    },
                }

            old_engines = self._student_engines
            old_pg = self._student_pg
            maximum_rows = int(self.cfg.turn_credit.get("critic_max_trajectory_requests", 80))
            rows_used = int(getattr(self, "_critic_trajectory_requests", 0))
            if maximum_rows < 1 or rows_used + len(rows) > maximum_rows:
                raise RuntimeError(
                    "Task159 Critic per-trajectory request budget would be exceeded: "
                    f"{rows_used + len(rows)} > {maximum_rows}"
                )
            # Count attempted trajectory scores before inference so an
            # exception cannot make a retry look like unused Critic budget.
            self._critic_trajectory_requests = rows_used + len(rows)
            self._student_client.engines = []
            await self._destroy_engine_bundle(old_engines, old_pg, "STUDENT")
            self._student_engines = []
            self._student_pg = None

            critic_engines = []
            critic_pg = None
            try:
                critic_cfg = OmegaConf.create(OmegaConf.to_container(self.cfg, resolve=True))
                critic_settings = self.cfg.turn_credit.get("critic", {})
                critic_cfg.generator.num_inference_engines = int(critic_settings.get("num_engines", 1))
                critic_cfg.generator.inference_engine_tensor_parallel_size = int(
                    critic_settings.get("tensor_parallel_size", 2)
                )
                critic_cfg.generator.gpu_memory_utilization = float(
                    critic_settings.get("gpu_memory_utilization", 0.45)
                )
                critic_cfg.generator.max_num_batched_tokens = int(
                    critic_settings.get("max_num_batched_tokens", 1024)
                )
                critic_cfg.generator.max_num_seqs = int(critic_settings.get("max_num_seqs", 4))
                critic_cfg.generator.enforce_eager = bool(critic_settings.get("enforce_eager", True))
                critic_cfg.generator.enable_prefix_caching = bool(
                    critic_settings.get("enable_prefix_caching", False)
                )
                # Engineering-only budget for the completed-trajectory critic.
                # Keep the frozen prompt and scoring transform unchanged; the
                # first smoke showed a 2437-token prompt against a 2176-token
                # temporary model limit.
                critic_cfg.generator.max_input_length = int(
                    critic_settings.get("max_input_length", max(4096, int(self.cfg.generator.max_input_length)))
                )
                critic_cfg.generator.sampling_params.max_generate_length = int(
                    self.cfg.turn_credit.get("critic_max_output_tokens", 128)
                )
                critic_pg = self._make_engine_pg(critic_cfg)
                critic_engines = create_ray_wrapped_inference_engines_from_config(
                    critic_cfg, critic_pg, self.tokenizer
                )
                critic_client = InferenceEngineClient(critic_engines)
                smoke_budget = self.cfg.task86.get("smoke_budget") if self.cfg.get("task86") is not None else None
                critic_event_path = None
                if smoke_budget is not None:
                    critic_event_path = (
                        Path(str(self.cfg.trainer.turn_credit.provenance_path)).parent
                        / "critic_events.jsonl"
                    )

                def write_critic_event(payload: Mapping[str, Any]) -> None:
                    if critic_event_path is None:
                        return
                    critic_event_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    with critic_event_path.open("a", encoding="utf-8") as event_file:
                        event_file.write(json.dumps(dict(payload), sort_keys=True) + "\n")
                        event_file.flush()
                        os.fsync(event_file.fileno())

                rows_by_turn_count: dict[int, list[dict[str, Any]]] = defaultdict(list)
                for row in rows:
                    rows_by_turn_count[len(row["turns"])].append(row)
                for turn_count, grouped_rows in rows_by_turn_count.items():
                    # The schema is identical to the frozen strict parser contract.
                    # Rows are grouped because each request batch must use the exact
                    # expected array length for its own completed trajectory.
                    critic_input = InferenceEngineInput(
                        prompts=[row["critic_prompt"] for row in grouped_rows],
                        trajectory_ids=[f"critic-{row['rollout_id']}" for row in grouped_rows],
                        sampling_params={
                            "max_tokens": max(
                                32,
                                min(
                                    int(self.cfg.turn_credit.get("critic_max_output_tokens", 128)),
                                    turn_count * 32,
                                ),
                            ),
                            "temperature": 0.0,
                            "top_p": 1.0,
                            "top_k": -1,
                            "min_p": 0.0,
                            "min_tokens": 1,
                            "skip_special_tokens": False,
                            "guided_decoding": GuidedDecodingParams(json=_critic_schema(turn_count)),
                        },
                    )
                    request_ids = [f"critic-{row['rollout_id']}" for row in grouped_rows]
                    write_critic_event(
                        {
                            "schema": "task159_p2_critic_request_v1",
                            "run_id": str(smoke_budget["run_id"]) if smoke_budget is not None else None,
                            "execution_commit": str(self.cfg.task86.execution_commit) if smoke_budget is not None else None,
                            "status": "STARTED",
                            "turn_count": int(turn_count),
                            "requested_trajectory_count": len(grouped_rows),
                            "trajectory_ids": request_ids,
                        }
                    )
                    try:
                        critic_output = await critic_client.generate(critic_input)
                    except Exception as exc:
                        write_critic_event(
                            {
                                "schema": "task159_p2_critic_request_v1",
                                "run_id": str(smoke_budget["run_id"]) if smoke_budget is not None else None,
                                "execution_commit": str(self.cfg.task86.execution_commit) if smoke_budget is not None else None,
                                "status": "FAILED",
                                "turn_count": int(turn_count),
                                "requested_trajectory_count": len(grouped_rows),
                                "trajectory_ids": request_ids,
                                "error_type": type(exc).__name__,
                            }
                        )
                        raise
                    if len(critic_output.get("responses", [])) != len(grouped_rows):
                        raise RuntimeError("Critic response count differs from the requested rollout count")
                    write_critic_event(
                        {
                            "schema": "task159_p2_critic_request_v1",
                            "run_id": str(smoke_budget["run_id"]) if smoke_budget is not None else None,
                            "execution_commit": str(self.cfg.task86.execution_commit) if smoke_budget is not None else None,
                            "status": "COMPLETED",
                            "turn_count": int(turn_count),
                            "requested_trajectory_count": len(grouped_rows),
                            "returned_trajectory_count": len(critic_output["responses"]),
                            "trajectory_ids": request_ids,
                        }
                    )
                    for row, response in zip(grouped_rows, critic_output["responses"]):
                        raw = str(response).strip()
                        row["critic_raw"] = raw
                        try:
                            row["critic_records"] = parse_hindsight_credit(
                                raw,
                                len(row["turns"]),
                                HindsightCreditConfig(
                                    beta=float(self.cfg.turn_credit.get("critic_beta", 0.5)),
                                    criticality_clip=float(
                                        self.cfg.turn_credit.get("critic_criticality_clip", 1.0)
                                    ),
                                ),
                            )
                            row["critic_valid"] = True
                        except Exception as exc:
                            row["critic_valid"] = False
                            row["critic_fallback_reason"] = f"{type(exc).__name__}:{exc}"
            finally:
                await self._destroy_engine_bundle(critic_engines, critic_pg, "CRITIC")
                await self._restore_student_engines()

        def _setup_trainer(self):
            if str(self.cfg.turn_credit.condition) not in ("hindsight", "hierarchical"):
                return super()._setup_trainer()

            from skyrl_train.entrypoints.main_base import create_ray_wrapped_inference_engines_from_config
            from skyrl_train.workers.fsdp.fsdp_worker import (
                CriticWorker,
                FSDPPolicyRayActorBase,
                RefWorker,
                RewardWorker,
            )
            import ray

            class TurnCreditPolicyWorker(FSDPPolicyRayActorBase):
                """Policy worker with fresh names for sequential sync groups.

                SkyRL's pinned worker hard-codes the process-group name
                ``skyrl``.  Arm C destroys and recreates inference workers
                between rollout and policy update, so a fresh group name is
                required after the old inference-side group has gone away.
                This changes only communication lifetime; the model and
                optimizer path remain the pinned implementation.
                """

                async def init_weight_sync_state(self, inference_engine_client):
                    import socket

                    import torch
                    from skyrl_train.distributed.utils import init_custom_process_group

                    assert inference_engine_client is not None
                    if torch.distributed.get_rank() == 0:
                        master_addr = ray._private.services.get_node_ip_address()
                        with socket.socket() as sock:
                            sock.bind(("", 0))
                            master_port = sock.getsockname()[1]

                        num_inference_engines = self.cfg.generator.num_inference_engines
                        tensor_parallel_size = self.cfg.generator.inference_engine_tensor_parallel_size
                        world_size = num_inference_engines * tensor_parallel_size + 1
                        backend = self.cfg.generator.weight_sync_backend
                        override_existing = (
                            False
                            if self.cfg.generator.override_existing_update_group == "disable"
                            else True
                        )
                        group_name = f"skyrl_turn_credit_{uuid4().hex}"
                        self._model_update_group_name = group_name
                        tasks = [
                            inference_engine_client.init_weight_update_communicator(
                                master_addr=master_addr,
                                master_port=master_port,
                                rank_offset=1,
                                world_size=world_size,
                                group_name=group_name,
                                backend=backend,
                                override_existing=override_existing,
                            ),
                            asyncio.to_thread(
                                init_custom_process_group,
                                backend=backend,
                                init_method=f"tcp://{master_addr}:{master_port}",
                                world_size=world_size,
                                rank=0,
                                group_name=group_name,
                            ),
                        ]
                        results = await asyncio.gather(*tasks)
                        self._model_update_group = results[-1]
                    torch.distributed.barrier()

                def _task159_p2_budget(self):
                    task86_config = self.cfg.get("task86")
                    if task86_config is None:
                        return None
                    return task86_config.get("smoke_budget")

                def _task159_p2_optimizer_step_guard(self):
                    budget = self._task159_p2_budget()
                    if budget is None:
                        return None
                    existing = getattr(self, "_task159_p2_optimizer_guard_state", None)
                    if existing is not None:
                        return existing

                    from terminal_rlsd.task159_smoke import ExactOptimizerStepGuard

                    import torch

                    rank = torch.distributed.get_rank() if torch.distributed.is_initialized() else 0
                    event_root = Path(str(self.cfg.trainer.terminal_rlsd.evidence_dir)) / "optimizer_step_events"
                    event_root.mkdir(mode=0o700, parents=True, exist_ok=True)
                    original = self.strategy.optimizer_step
                    maximum = int(budget["max_optimizer_steps_per_policy_rank"])
                    state = {
                        "rank": int(rank),
                        "event_root": event_root,
                        "training_microbatches": 0,
                        "teacher_no_grad_forwards": 0,
                    }
                    run_id = str(budget["run_id"])
                    execution_commit = str(self.cfg.task86.execution_commit)

                    def write_event(attempt: int, status: str, *, error_type: str | None = None) -> None:
                        destination = event_root / f"rank_{rank:02d}_attempt_{attempt:02d}_{status.lower()}.json"
                        payload = {
                            "schema": "task159_p2_optimizer_step_event_v1",
                            "run_id": run_id,
                            "execution_commit": execution_commit,
                            "rank": int(rank),
                            "attempt": attempt,
                            "status": status,
                            "error_type": error_type,
                        }
                        with destination.open("x", encoding="utf-8") as handle:
                            json.dump(payload, handle, sort_keys=True)
                            handle.write("\n")
                            handle.flush()
                            os.fsync(handle.fileno())

                    guard = ExactOptimizerStepGuard(
                        original,
                        max_steps=maximum,
                        on_event=lambda attempt, status, error_type=None: write_event(
                            attempt, status, error_type=error_type
                        ),
                    )
                    self.strategy.optimizer_step = guard
                    self._task159_p2_optimizer_guard_state = state
                    self._task159_p2_optimizer_guard = guard
                    return state

                def training_step(self, experience, global_step, local_step, accumulation_steps):
                    if self._task159_p2_budget() is not None:
                        state = self._task159_p2_optimizer_step_guard()
                        state["training_microbatches"] += 1
                        register_hook = getattr(self.model, "register_forward_pre_hook", None)
                        if not callable(register_hook):
                            raise RuntimeError("Task159-P2 cannot instrument the actual policy model forward")

                        def count_no_grad_model_forward(_module, _inputs):
                            import torch

                            if not torch.is_grad_enabled():
                                state["teacher_no_grad_forwards"] += 1

                        hook = register_hook(count_no_grad_model_forward)
                        try:
                            return super().training_step(experience, global_step, local_step, accumulation_steps)
                        finally:
                            hook.remove()
                    return super().training_step(experience, global_step, local_step, accumulation_steps)

                def ppo_train(self, train_data):
                    output = super().ppo_train(train_data)
                    budget = self._task159_p2_budget()
                    if budget is None:
                        return output
                    state = getattr(self, "_task159_p2_optimizer_guard_state", None)
                    guard = getattr(self, "_task159_p2_optimizer_guard", None)
                    expected = int(budget["max_optimizer_steps_per_policy_rank"])
                    expected_microbatches = int(budget["expected_gradient_accumulation_steps"])
                    if (
                        state is None
                        or guard is None
                        or guard.attempts != expected
                        or guard.completed != expected
                        or state["training_microbatches"] != expected_microbatches
                        or state["teacher_no_grad_forwards"] != expected_microbatches
                    ):
                        raise RuntimeError(
                            "Task159-P2 policy worker did not complete the frozen microbatch, no-grad Teacher, and optimizer-step budget"
                        )
                    train_status = (output.metadata or {}).get("train_status", {})
                    observed_updates = train_status.get("policy_update_steps")
                    if observed_updates is None or abs(float(observed_updates) - 1.0) > 1e-8:
                        raise RuntimeError(
                            f"Task159-P2 SkyRL policy_update_steps is not exactly one: {observed_updates}"
                        )
                    from terminal_rlsd.task159_smoke import validate_rlsd_update_signal

                    activation_metrics = validate_rlsd_update_signal(train_status)
                    rank_receipt = state["event_root"] / f"rank_{state['rank']:02d}_summary.json"
                    with rank_receipt.open("x", encoding="utf-8") as handle:
                        json.dump(
                            {
                                "schema": "task159_p2_optimizer_rank_summary_v1",
                                "run_id": str(budget["run_id"]),
                                "execution_commit": str(self.cfg.task86.execution_commit),
                                "rank": int(state["rank"]),
                                "attempts": int(guard.attempts),
                                "completed": int(guard.completed),
                                "training_microbatches": int(state["training_microbatches"]),
                                "teacher_forward_calls": int(state["teacher_no_grad_forwards"]),
                                "policy_update_steps": float(observed_updates),
                                "rlsd_activation_metrics": activation_metrics,
                            },
                            handle,
                            sort_keys=True,
                        )
                        handle.write("\n")
                        handle.flush()
                        os.fsync(handle.fileno())
                    return output

            TurnCreditPolicyWorkerRemote = ray.remote(num_gpus=1)(TurnCreditPolicyWorker)

            os.makedirs(self.cfg.trainer.export_path, exist_ok=True)
            os.makedirs(self.cfg.trainer.ckpt_path, exist_ok=True)
            tracker = self.get_tracker()
            self._student_pg = self._make_engine_pg(self.cfg)
            self._student_engines = self._create_student_engines()
            self._student_client = InferenceEngineClient(self._student_engines)
            self._lifecycle_trainer = None
            generator = self.get_generator(self.cfg, self.tokenizer, self._student_client)
            trainer = self.get_trainer(
                cfg=self.cfg,
                tracker=tracker,
                tokenizer=self.tokenizer,
                train_dataset=self.train_dataset,
                eval_dataset=self.eval_dataset,
                inference_engine_client=self._student_client,
                generator=generator,
                colocate_pg=self.colocate_pg,
            )
            trainer.build_models(TurnCreditPolicyWorkerRemote, CriticWorker, RefWorker, RewardWorker)
            self._lifecycle_trainer = trainer
            return trainer

        def get_generator(self, cfg, tokenizer, inference_engine_client):
            from skyrl_train.generators.skyrl_gym_generator import SkyRLGymGenerator

            condition = str(cfg.turn_credit.condition)
            configured_task86 = cfg.get("task86")
            task86_config = (
                OmegaConf.to_container(configured_task86, resolve=True)
                if configured_task86 is not None
                else None
            )
            generator_cls = generator_cls_holder.setdefault(
                "class", make_instrumented_generator(SkyRLGymGenerator, task86_config=task86_config)
            )
            return generator_cls(
                generator_cfg=cfg.generator,
                skyrl_gym_cfg=cfg.environment.skyrl_gym,
                inference_engine_client=inference_engine_client,
                tokenizer=tokenizer,
                model_name=cfg.trainer.policy.model.path,
                condition=condition,
                seed=int(cfg.trainer.seed),
                lifecycle_manager=self if condition in ("hindsight", "hierarchical") else None,
                task86_config=task86_config,
            )

        def get_trainer(self, cfg, tracker, tokenizer, train_dataset, eval_dataset, inference_engine_client, generator, colocate_pg):
            return TurnCreditTrainer(
                cfg=cfg,
                tracker=tracker,
                tokenizer=tokenizer,
                train_dataset=train_dataset,
                eval_dataset=eval_dataset,
                inference_engine_client=inference_engine_client,
                generator=generator,
                colocate_pg=colocate_pg,
            )

        def close_critic(self):
            if getattr(self, "_student_engines", None):
                try:
                    asyncio.run(
                        self._destroy_engine_bundle(self._student_engines, self._student_pg, "STUDENT_FINAL")
                    )
                except Exception as exc:
                    print(f"TURN_CREDIT_STUDENT_FINAL_CLEANUP_WARNING {type(exc).__name__}: {exc}", flush=True)

    return TurnCreditExp


def _configure_task86_process(task86_cfg: Mapping[str, Any]) -> dict[str, str]:
    """Apply the frozen driver/Ray import contract without importing a model."""

    from terminal_rlsd.task86_wiring import bind_task86_ray_runtime_env, sha256_file

    project_root = Path(task86_cfg["project_root"]).resolve(strict=True)
    expected_commit = str(task86_cfg["execution_commit"])
    if len(expected_commit) != 40 or any(ch not in "0123456789abcdef" for ch in expected_commit):
        raise ValueError("Task159 execution_commit must be a full lowercase Git SHA")
    actual_commit = subprocess.check_output(
        ["git", "-C", str(project_root), "rev-parse", "HEAD"], text=True
    ).strip()
    if actual_commit != expected_commit:
        raise RuntimeError(f"Task159 checkout identity mismatch: {actual_commit} != {expected_commit}")
    dirty = subprocess.check_output(
        ["git", "-C", str(project_root), "status", "--porcelain"], text=True
    ).strip()
    if dirty:
        raise RuntimeError("Task159 runner requires a clean, frozen execution checkout")

    roots = [Path(value).resolve(strict=True) for value in task86_cfg["pythonpath_roots"]]
    if not roots or roots[0] != (project_root / "src").resolve(strict=True):
        raise RuntimeError("Task159 project src must be the first frozen PYTHONPATH root")
    if len(set(roots)) != len(roots):
        raise RuntimeError("Task159 PYTHONPATH roots must be unique")
    for binding in task86_cfg["source_file_sha256"].values():
        source = Path(binding["path"]).resolve(strict=True)
        if sha256_file(source) != binding["sha256"]:
            raise RuntimeError(f"Task159 frozen source file SHA mismatch: {source.name}")

    pythonpath = os.pathsep.join(str(root) for root in roots)
    os.environ["PYTHONPATH"] = pythonpath
    os.environ["PYTHONUNBUFFERED"] = "1"
    os.environ["PYTHONNOUSERSITE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_OFFLINE"] = "1"
    # The first entries are exact frozen roots; site-packages and stdlib remain
    # available through the active Python interpreter's normal path entries.
    remaining = [entry for entry in sys.path if entry and Path(entry).resolve() not in roots]
    sys.path[:] = [*map(str, roots), *remaining]
    worker_env = {
        "PYTHONPATH": pythonpath,
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONUNBUFFERED": "1",
        "PYTHONNOUSERSITE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_HUB_OFFLINE": "1",
    }

    smoke_runtime = task86_cfg.get("smoke_runtime")
    smoke_budget = task86_cfg.get("smoke_budget")
    if smoke_runtime is not None or smoke_budget is not None:
        if not isinstance(smoke_runtime, Mapping) or not isinstance(smoke_budget, Mapping):
            raise ValueError("Task159-P2 requires both smoke_runtime and smoke_budget mappings")
        from terminal_rlsd.task159_smoke import (
            SMOKE_RUN_ID,
            audit_private_runtime_directory,
            build_task86_smoke_worker_env,
            validate_short_ipc_plan,
        )

        if smoke_runtime.get("run_id") != SMOKE_RUN_ID or smoke_budget.get("run_id") != SMOKE_RUN_ID:
            raise ValueError("Task159-P2 runtime and budget run IDs do not match the frozen identity")
        run_root = Path(str(smoke_runtime["run_root"]))
        ipc_parent = Path(str(smoke_runtime["ipc_parent"]))
        tmp_parent = Path(str(smoke_runtime["tmp_parent"]))
        helper_root = Path(str(smoke_runtime["apptainer_helper_root"]))
        for path in (run_root, ipc_parent, tmp_parent):
            audit_private_runtime_directory(path)
        ipc_audit = validate_short_ipc_plan(ipc_parent)
        if str(smoke_runtime.get("ray_temp_dir")) != ipc_audit["ray_temp_dir"]:
            raise RuntimeError("Task159-P2 configured Ray _temp_dir differs from the short IPC contract")
        for relative in ("bin/apptainer", "utils/bin", "utils/sbin", "utils/lib"):
            candidate = helper_root / relative
            if not candidate.exists() or candidate.is_symlink():
                raise FileNotFoundError(f"Task159-P2 frozen Apptainer helper component is missing: {candidate}")
        apptainer_binary = helper_root / "bin/apptainer"
        if not apptainer_binary.is_file() or not os.access(apptainer_binary, os.X_OK):
            raise PermissionError("Task159-P2 Apptainer helper is not executable")
        runtime_env = build_task86_smoke_worker_env(
            base_env=os.environ,
            pythonpath_roots=roots,
            helper_root=helper_root,
            ipc_parent=ipc_parent,
            tmp_parent=tmp_parent,
            run_root=run_root,
            gpu_ids=smoke_runtime.get("gpu_ids", tuple(range(8))),
        )
        os.environ.update(runtime_env)
        # The eight-device mask belongs only to the driver. Ray assigns a
        # narrower CUDA_VISIBLE_DEVICES mask to each GPU actor; forwarding the
        # complete mask through runtime_env would defeat that allocation.
        driver_cuda_visible_devices = ",".join(str(value) for value in smoke_runtime.get("gpu_ids", range(8)))
        os.environ["CUDA_VISIBLE_DEVICES"] = driver_cuda_visible_devices
        worker_env.update(runtime_env)

    return worker_env


def _bind_ray_init_to_task86(ray_module, worker_env: Mapping[str, str]) -> None:
    """Ensure the actual SkyRL initialize_ray call propagates source roots."""

    from terminal_rlsd.task86_wiring import bind_task86_ray_runtime_env

    current = ray_module.init
    if getattr(current, "__task159_bound__", False):
        if getattr(current, "__task159_worker_env__", None) != dict(worker_env):
            raise RuntimeError("Task159 ray.init was already bound to a different worker environment")
        return

    def bound_init(*args, **kwargs):
        kwargs = dict(kwargs)
        kwargs["runtime_env"] = bind_task86_ray_runtime_env(kwargs.get("runtime_env"), worker_env)
        ipc_parent = worker_env.get("RAY_TMPDIR")
        if ipc_parent:
            expected_temp = str(Path(ipc_parent) / "ray")
            existing_temp = kwargs.get("_temp_dir")
            if existing_temp is not None and os.fspath(existing_temp) != expected_temp:
                raise RuntimeError("SkyRL Ray _temp_dir conflicts with the Task159-P2 short IPC root")
            kwargs["_temp_dir"] = expected_temp
        return current(*args, **kwargs)

    bound_init.__task159_bound__ = True
    bound_init.__task159_original__ = current
    bound_init.__task159_worker_env__ = dict(worker_env)
    ray_module.init = bound_init


def _install_task86_model_template_override(task86_cfg: Mapping[str, Any]) -> dict[str, Any]:
    """Install Task86's exact-path Qwen3 selector fix in this process only."""

    from terminal_rlsd.task86_wiring import task117_model_tree_identity

    model_root = Path(task86_cfg["model_path"]).resolve(strict=True)
    count, total_bytes, observed_tree_sha = task117_model_tree_identity(model_root)
    expected = task86_cfg["model_identity"]
    if (count, total_bytes, observed_tree_sha) != (
        int(expected["file_count"]),
        int(expected["bytes"]),
        str(expected["tree_sha256"]),
    ):
        raise RuntimeError("Task159 Task117 model tree identity mismatch before model initialization")
    module_path = Path(task86_cfg["template_override_path"]).resolve(strict=True)
    spec = importlib.util.spec_from_file_location("task159_task86_template_override", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load frozen Task86 model template override")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.install_m2_qwen3_template_override(
        model_root=model_root,
        baseline_model_root=Path(task86_cfg["template_baseline_model_path"]),
        expected_model_tree_sha256=str(expected["tree_sha256"]),
        observed_model_tree_sha256=observed_tree_sha,
        expected_config_sha256=str(expected["config_sha256"]),
        expected_utils_sha256=str(task86_cfg["skyrl_template_sources"]["utils_sha256"]),
        expected_generator_sha256=str(task86_cfg["skyrl_template_sources"]["generator_sha256"]),
        expected_utils_path=Path(task86_cfg["skyrl_template_sources"]["utils_path"]),
        expected_generator_path=Path(task86_cfg["skyrl_template_sources"]["generator_path"]),
    )
    if result.get("status") != "TASK86_M2_QWEN3_TEMPLATE_OVERRIDE_INSTALLED":
        raise RuntimeError("Task86 model template override did not report its frozen success status")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config-dir", required=False)
    parser.add_argument("--config-name", default="ppo_base_config")
    parser.add_argument("--resolved-config", required=False)
    parser.add_argument("overrides", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    import hydra
    from omegaconf import OmegaConf
    os.environ.setdefault("VLLM_USE_V1", "1")
    os.environ.setdefault("VLLM_ENABLE_V1_MULTIPROCESSING", "0")
    os.environ.setdefault("VLLM_ALLOW_INSECURE_SERIALIZATION", "1")
    os.environ.setdefault("VLLM_USE_RAY_SPMD_WORKER", "1")
    os.environ.setdefault("VLLM_USE_RAY_COMPILED_DAG", "0")
    os.environ.setdefault("VLLM_RAY_PER_WORKER_GPUS", "1")

    if args.resolved_config:
        cfg = OmegaConf.load(str(Path(args.resolved_config).resolve()))
    else:
        if not args.config_dir:
            raise ValueError("either --resolved-config or --config-dir is required")
        # Hydra is used only to obtain the pinned SkyRL base config plus
        # explicit command-line overrides.  Resolved configs are preferred
        # for the Task-14 runs so the pre-training equivalence gate is exact.
        with hydra.initialize_config_dir(version_base=None, config_dir=str(Path(args.config_dir).resolve())):
            cfg = hydra.compose(config_name=args.config_name, overrides=args.overrides)
    task86_cfg = cfg.get("task86")
    worker_env = None
    if task86_cfg is not None:
        task86_plain = OmegaConf.to_container(task86_cfg, resolve=True)
        worker_env = _configure_task86_process(task86_plain)

    # Ray imports native runtime modules and reads IPC-related environment
    # variables during initialization, so Task159-P2 must configure its short
    # private roots before importing Ray itself.
    import ray

    if worker_env is not None:
        _bind_ray_init_to_task86(ray, worker_env)

    from skyrl_train.utils import initialize_ray, validate_cfg

    validate_cfg(cfg)
    initialize_ray(cfg)

    @ray.remote(num_cpus=1)
    def run(cfg):
        from omegaconf import OmegaConf

        configured_task86 = cfg.get("task86")
        if configured_task86 is None:
            from skyrl_gym.envs import register

            register(id="endless", entry_point="train.sky_endless:SkyRLContainerEnv")
        else:
            from skyrl_gym.envs import register
            from skyrl_gym.envs.registration import registry
            from terminal_rlsd.task86_wiring import TASK86_ENV_ID, register_task86_environment

            register_task86_environment(registry=registry, register=register)
            _install_task86_model_template_override(OmegaConf.to_container(configured_task86, resolve=True))
            if configured_task86.get("smoke_budget") is not None:
                from terminal_rlsd.task159_vllm_capture import install_task159_vllm_token_capture

                token_capture = install_task159_vllm_token_capture()
                if token_capture.get("status") != "TASK159_P2_RAW_TOKEN_CAPTURE_INSTALLED":
                    raise RuntimeError("Task159-P2 failed to install original sampled-token capture")
        exp_cls = build_experiment_classes()
        exp = exp_cls(cfg)
        try:
            exp.run()
        finally:
            exp.close_critic()

    try:
        ray.get(run.remote(cfg))
    finally:
        ray.shutdown()


if __name__ == "__main__":
    main()
