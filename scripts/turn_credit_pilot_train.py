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
import json
import math
import os
from pathlib import Path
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


def make_instrumented_generator(base_cls):
    """Subclass the pinned generator without editing the upstream checkout."""

    class InstrumentedGenerator(base_cls):
        def __init__(self, *args, condition: str, seed: int, lifecycle_manager=None, **kwargs):
            super().__init__(*args, **kwargs)
            self.turn_credit_condition = condition
            self.turn_credit_seed = int(seed)
            self.lifecycle_manager = lifecycle_manager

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
                chat_history,
                add_generation_prompt=not self.use_conversation_multi_turn,
                tokenize=True,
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
                generated_action = engine_output["responses"][0]
                stop_reason = engine_output["stop_reasons"][0]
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

            extra_info = env_extras.get("extra_info") or {}
            task_id = str(extra_info.get("task_id") or Path(str(extra_info.get("task_dir", "unknown"))).name)
            group_id = str(env_extras.get("turn_credit_group_id") or extra_info.get("turn_credit_group_id") or task_id)
            row: dict[str, Any] = {
                "task_id": task_id,
                "rollout_id": trajectory_id,
                "group_id": group_id,
                "seed": self.turn_credit_seed,
                "condition": self.turn_credit_condition,
                "reward": float(reward),
                "response_ids": response_ids,
                "loss_mask": loss_mask,
                "turns": turn_records,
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
            tasks = [
                self.agent_loop(
                    prompt,
                    env_class,
                    env_extra,
                    max_tokens,
                    max_input_length,
                    sampling_params=sampling_params,
                )
                for prompt, env_class, env_extra in zip(prompts, env_classes, env_extras)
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
            }
        )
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
            self._student_client.engines = []
            await self._destroy_engine_bundle(old_engines, old_pg, "STUDENT")
            self._student_engines = []
            self._student_pg = None

            critic_engines = []
            critic_pg = None
            try:
                critic_cfg = OmegaConf.create(OmegaConf.to_container(self.cfg, resolve=True))
                critic_cfg.generator.num_inference_engines = 1
                critic_cfg.generator.inference_engine_tensor_parallel_size = 2
                critic_cfg.generator.gpu_memory_utilization = 0.45
                critic_cfg.generator.max_num_batched_tokens = 1024
                critic_cfg.generator.max_num_seqs = 4
                critic_cfg.generator.enforce_eager = True
                critic_cfg.generator.enable_prefix_caching = False
                # Engineering-only budget for the completed-trajectory critic.
                # Keep the frozen prompt and scoring transform unchanged; the
                # first smoke showed a 2437-token prompt against a 2176-token
                # temporary model limit.
                critic_cfg.generator.max_input_length = max(
                    4096, int(self.cfg.generator.max_input_length)
                )
                critic_cfg.generator.sampling_params.max_generate_length = 128
                critic_pg = self._make_engine_pg(critic_cfg)
                critic_engines = create_ray_wrapped_inference_engines_from_config(
                    critic_cfg, critic_pg, self.tokenizer
                )
                critic_client = InferenceEngineClient(critic_engines)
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
                            "max_tokens": max(32, min(128, turn_count * 32)),
                            "temperature": 0.0,
                            "top_p": 1.0,
                            "top_k": -1,
                            "min_p": 0.0,
                            "min_tokens": 1,
                            "skip_special_tokens": False,
                            "guided_decoding": GuidedDecodingParams(json=_critic_schema(turn_count)),
                        },
                    )
                    critic_output = await critic_client.generate(critic_input)
                    for row, response in zip(grouped_rows, critic_output["responses"]):
                        raw = str(response).strip()
                        row["critic_raw"] = raw
                        try:
                            row["critic_records"] = parse_hindsight_credit(
                                raw,
                                len(row["turns"]),
                                HindsightCreditConfig(beta=0.5, criticality_clip=1.0),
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
            generator_cls = generator_cls_holder.setdefault("class", make_instrumented_generator(SkyRLGymGenerator))
            return generator_cls(
                generator_cfg=cfg.generator,
                skyrl_gym_cfg=cfg.environment.skyrl_gym,
                inference_engine_client=inference_engine_client,
                tokenizer=tokenizer,
                model_name=cfg.trainer.policy.model.path,
                condition=condition,
                seed=int(cfg.trainer.seed),
                lifecycle_manager=self if condition in ("hindsight", "hierarchical") else None,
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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config-dir", required=False)
    parser.add_argument("--config-name", default="ppo_base_config")
    parser.add_argument("--resolved-config", required=False)
    parser.add_argument("overrides", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    import hydra
    import ray
    from omegaconf import OmegaConf
    from skyrl_gym.envs import register
    from skyrl_train.entrypoints.main_base import config_dir as _unused_config_dir
    from skyrl_train.utils import initialize_ray, validate_cfg

    del _unused_config_dir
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
    validate_cfg(cfg)
    initialize_ray(cfg)

    @ray.remote(num_cpus=1)
    def run(cfg):
        register(id="endless", entry_point="train.sky_endless:SkyRLContainerEnv")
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
