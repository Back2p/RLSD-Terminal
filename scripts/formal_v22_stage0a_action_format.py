#!/usr/bin/env python3
"""Formal v2.2 Stage 0A action-format / token-budget calibration.

This is a read-only DEV runner.  It intentionally owns only the inference
instrumentation needed for Stage 0A: the pinned SkyRL generator semantics are
kept, while a runner-local vLLM actor subclass exposes the actual generated
token count before SkyRL's narrow inference-engine interface drops it.

The script does not import teacher, critic, optimizer, or training code.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import sys
try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 server venv
    import tomli as tomllib
from typing import Any, Iterable
from uuid import uuid4


CONTEXT_LIMIT = 40960
SAFETY_MARGIN = 256
HORIZON = 4
GENERATION_BUDGETS = (256, 512, 1024, 2048)
SEED_BASE = 42
TASKS_PER_CELL = 12
ROLLOUTS_PER_TASK = 4
EXPECTED_ROLLOUTS_PER_CELL = TASKS_PER_CELL * ROLLOUTS_PER_TASK
SOURCE_COMMIT = "03bddac74ada2fa344df0e93b4a3ace2034294d1"
APPTAINER_DEFAULT = "/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/bin/apptainer"
RAY_TMPDIR = "/mnt/data/ywj/fv22rt"
THINKING_MODES = {"current_thinking": None, "thinking_on": True, "thinking_off": False}


def thinking_mode_enabled(thinking_mode: str) -> bool | None:
    """Return the native Qwen template flag for a frozen mode."""

    if thinking_mode not in THINKING_MODES:
        raise ValueError(f"unsupported thinking mode: {thinking_mode}")
    return THINKING_MODES[thinking_mode]


class ModeAwareTokenizer:
    """Proxy that applies one native Qwen thinking mode to every template call."""

    def __init__(self, tokenizer: Any, thinking_mode: str):
        self._tokenizer = tokenizer
        self.thinking_mode = thinking_mode
        self.enable_thinking = thinking_mode_enabled(thinking_mode)

    def apply_chat_template(self, *args, **kwargs):
        if self.enable_thinking is not None:
            if "enable_thinking" in kwargs and kwargs["enable_thinking"] != self.enable_thinking:
                raise ValueError("conflicting enable_thinking value for mode-aware tokenizer")
            kwargs["enable_thinking"] = self.enable_thinking
        return self._tokenizer.apply_chat_template(*args, **kwargs)

    def __getattr__(self, name):
        # Ray/cloudpickle may probe special methods (for example
        # ``__setstate__``) before restoring instance attributes.  Do not let
        # that probe recurse back through ``__getattr__`` while ``_tokenizer``
        # is not present yet.
        try:
            tokenizer = object.__getattribute__(self, "_tokenizer")
        except AttributeError:
            raise AttributeError(name) from None
        return getattr(tokenizer, name)


def mode_aware_engine_input(prompt_token_ids: list[int], trajectory_id: str, sampling: dict[str, Any]) -> dict[str, Any]:
    """Build an input that prevents pinned SkyRL from silently re-rendering prompts."""

    return {
        "prompts": None,
        "prompt_token_ids": [prompt_token_ids],
        "trajectory_ids": [trajectory_id],
        "sampling_params": sampling,
    }


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def file_sha256(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                return digest.hexdigest()
            digest.update(chunk)


def generation_input_budget(generation_budget: int) -> int:
    if generation_budget not in GENERATION_BUDGETS:
        raise ValueError(f"unsupported Stage 0A generation budget: {generation_budget}")
    return CONTEXT_LIMIT - generation_budget - SAFETY_MARGIN


def effective_seed(dev_index_zero_based: int, budget_index_zero_based: int, rollout_slot_one_based: int) -> int:
    if not 0 <= dev_index_zero_based < TASKS_PER_CELL:
        raise ValueError("DEV task index out of range")
    if not 0 <= budget_index_zero_based < len(GENERATION_BUDGETS):
        raise ValueError("budget index out of range")
    if not 1 <= rollout_slot_one_based <= ROLLOUTS_PER_TASK:
        raise ValueError("rollout slot out of range")
    return SEED_BASE + (
        ((dev_index_zero_based * ROLLOUTS_PER_TASK) + budget_index_zero_based) * ROLLOUTS_PER_TASK
    ) + (rollout_slot_one_based - 1)


def parser_class(response: str) -> str:
    # Import lazily so unit tests do not need SkyRL installed.
    from terminal_rlsd.termigen_skyrl_env import extract_terminal_action

    action = extract_terminal_action(response)
    action_type = action.get("type")
    if action_type == "command":
        return "valid_command"
    if action_type == "done":
        return "valid_done"
    return "parser_invalid"


def structured_generation_stop_cause(response: str, raw_finish_reason: Any) -> str:
    """Map vLLM's raw finish information to the frozen Stage 0A taxonomy."""

    text = str(response)
    finish = str(raw_finish_reason or "").lower()
    if "</action>" in text.lower():
        return "stop_string_done"
    if "</command>" in text.lower():
        return "stop_string_command"
    if finish in {"length", "max_tokens", "max_length"}:
        return "generation_max_tokens"
    # vLLM's generic "stop" without a returned stop marker is an EOS-like
    # termination for this audit; the raw finish reason is retained as well.
    if finish in {"stop", "eos", "eos_token", ""}:
        return "model_eos"
    return "model_eos"


def near_generation_cap(actual_generated_tokens: int, generation_budget: int) -> bool:
    return int(actual_generated_tokens) >= math.ceil(0.95 * generation_budget)


def sampling_params(seed: int, generation_budget: int) -> dict[str, Any]:
    return {
        "max_tokens": int(generation_budget),
        "temperature": 0.7,
        "top_p": 0.95,
        "min_p": 0.0,
        "top_k": -1,
        "stop": ["</command>", "</action>"],
        "include_stop_str_in_output": True,
        "seed": int(seed),
    }


def append_jsonl(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def exact_engine_metadata(outputs: Iterable[Any]) -> tuple[list[int], list[dict[str, Any]]]:
    """Extract exact vLLM token counts and stop metadata, fail-closed."""

    counts: list[int] = []
    details: list[dict[str, Any]] = []
    for output in outputs:
        if not getattr(output, "outputs", None):
            raise RuntimeError("Stage 0A vLLM output has no completion")
        completion = output.outputs[0]
        token_ids = getattr(completion, "token_ids", None)
        if token_ids is None:
            raise RuntimeError("Stage 0A exact engine token count unavailable")
        counts.append(len(token_ids))
        details.append(
            {
                "finish_reason": getattr(completion, "finish_reason", None),
                "stop_reason": getattr(completion, "stop_reason", None),
            }
        )
    return counts, details


def append_raw_before_env_step(journal_path: Path, raw_record: dict[str, Any], env_step):
    """Seal one raw turn with append/flush/fsync before invoking env.step."""

    append_jsonl(journal_path, raw_record)
    return env_step()


def write_fsync_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, sort_keys=True, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def load_ledger(path: Path) -> dict[tuple[int, int, int], dict[str, Any]]:
    rows: dict[tuple[int, int, int], dict[str, Any]] = {}
    if not path.exists():
        return rows
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        key = (int(row["generation_budget"]), int(row["dev_index"]), int(row["rollout_slot"]))
        if key in rows:
            raise RuntimeError(f"duplicate Stage 0A ledger row at line {line_number}: {key}")
        if row.get("row_status") != "COMPLETE":
            raise RuntimeError(f"incomplete row cannot be silently resumed: {key}")
        rows[key] = row
    return rows


def load_blocked_keys(path: Path) -> set[tuple[int, int, int]]:
    blocked: set[tuple[int, int, int]] = set()
    if not path.exists():
        return blocked
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event.get("event") != "rollout_blocked":
            continue
        blocked.add((int(event["generation_budget"]), int(event["dev_index"]), int(event["rollout_slot"])))
    return blocked


def replay_started_count(path: Path, key: tuple[int, int, int]) -> int:
    if not path.exists():
        return 0
    count = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        event_key = (
            int(event.get("generation_budget", -1)),
            int(event.get("dev_index", -1)),
            int(event.get("rollout_slot", -1)),
        )
        if event_key == key and event.get("event") == "approved_replay_started":
            count += 1
    return count


def approve_replay_start(
    events_path: Path,
    key: tuple[int, int, int],
    *,
    allow_approved_replay: bool,
    affected_key: tuple[int, int, int] = (256, 0, 1),
) -> bool:
    """Return whether the one Supervisor-approved replay may start."""

    blocked_keys = load_blocked_keys(events_path)
    if key not in blocked_keys:
        return False
    if key != affected_key:
        raise RuntimeError(f"only the approved affected key may be replayed: {key}")
    count = replay_started_count(events_path, key)
    if count >= 1:
        raise RuntimeError(f"approved replay already started for {key}; second replay forbidden")
    if not allow_approved_replay:
        raise RuntimeError(f"blocked key requires Supervisor-approved replay flag: {key}")
    return True


def load_task_timeouts(task_root: Path) -> tuple[float, float]:
    task_toml = task_root / "task.toml"
    if not task_toml.is_file():
        raise RuntimeError(f"frozen task metadata missing: {task_toml}")
    data = tomllib.loads(task_toml.read_text(encoding="utf-8"))
    try:
        agent_timeout = float(data["agent"]["timeout_sec"])
        verifier_timeout = float(data["verifier"]["timeout_sec"])
    except (KeyError, TypeError, ValueError) as exc:
        raise RuntimeError(f"malformed frozen timeout metadata: {task_toml}") from exc
    if not math.isfinite(agent_timeout) or agent_timeout <= 0:
        raise RuntimeError(f"invalid frozen agent timeout: {task_toml}")
    if not math.isfinite(verifier_timeout) or verifier_timeout <= 0:
        raise RuntimeError(f"invalid frozen verifier timeout: {task_toml}")
    return agent_timeout, verifier_timeout


def _all_complete(rows: dict[tuple[int, int, int], dict[str, Any]], generation_budget: int) -> bool:
    return all(
        (generation_budget, dev_index, slot) in rows
        for dev_index in range(TASKS_PER_CELL)
        for slot in range(1, ROLLOUTS_PER_TASK + 1)
    )


def budget_gate(rows: Iterable[dict[str, Any]], generation_budget: int) -> dict[str, Any]:
    cell = [row for row in rows if int(row["generation_budget"]) == generation_budget]
    rollouts = len(cell)
    all_turns = sum(len(row.get("turns", [])) for row in cell)
    parser_invalid_turns = sum(
        1
        for row in cell
        for turn in row.get("turns", [])
        if turn.get("parser_class") == "parser_invalid"
    )
    near_cap_turns = sum(
        1
        for row in cell
        for turn in row.get("turns", [])
        if bool(turn.get("near_cap"))
    )
    fully_parser_valid = sum(
        1
        for row in cell
        if row.get("fully_parser_valid") is True
    )
    command_timeout_rollouts = sum(1 for row in cell if row.get("command_timeout_seen") is True)
    lifecycle_failures = sum(int(row.get("unexplained_lifecycle_or_teardown_failures", 0)) for row in cell)
    parser_invalid_fraction = parser_invalid_turns / all_turns if all_turns else 1.0
    near_cap_fraction = near_cap_turns / all_turns if all_turns else 1.0
    fully_valid_fraction = fully_parser_valid / rollouts if rollouts else 0.0
    timeout_fraction = command_timeout_rollouts / EXPECTED_ROLLOUTS_PER_CELL
    gate = {
        "generation_budget": generation_budget,
        "expected_rollouts": EXPECTED_ROLLOUTS_PER_CELL,
        "completed_rollouts": rollouts,
        "all_model_turns": all_turns,
        "fully_parser_valid_rollouts": fully_parser_valid,
        "fully_parser_valid_fraction": fully_valid_fraction,
        "parser_invalid_turns": parser_invalid_turns,
        "parser_invalid_turn_fraction": parser_invalid_fraction,
        "near_cap_turns": near_cap_turns,
        "near_cap_turn_fraction": near_cap_fraction,
        "command_timeout_rollouts": command_timeout_rollouts,
        "command_timeout_rollout_fraction": timeout_fraction,
        "unexplained_lifecycle_or_teardown_failures": lifecycle_failures,
        "thresholds": {
            "fully_parser_valid_rollout_fraction_min": 0.80,
            "parser_invalid_turn_fraction_max": 0.20,
            "near_generation_cap_turn_fraction_max": 0.20,
            "command_timeout_rollout_fraction_max": 0.05,
            "unexplained_lifecycle_or_teardown_failures_max": 0,
        },
        "pass": bool(
            rollouts == EXPECTED_ROLLOUTS_PER_CELL
            and fully_valid_fraction >= 0.80
            and parser_invalid_fraction <= 0.20
            and near_cap_fraction <= 0.20
            and timeout_fraction <= 0.05
            and lifecycle_failures == 0
        ),
        "reward_used_for_selection": False,
    }
    return gate


def build_config(model_path: str, generation_budget: int, thinking_mode: str = "current_thinking"):
    from omegaconf import OmegaConf

    thinking_mode_enabled(thinking_mode)
    return OmegaConf.create(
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
                "max_input_length": generation_input_budget(generation_budget),
                "max_num_batched_tokens": 4096,
                "max_num_seqs": 4,
                "gpu_memory_utilization": 0.40,
                "async_engine": True,
                "batched": False,
                "max_turns": HORIZON,
                "use_conversation_multi_turn": True,
                "thinking_mode": thinking_mode,
                "zero_reward_on_non_stop": False,
                "sampling_params": {
                    "max_generate_length": generation_budget,
                    "temperature": 0.7,
                    "top_p": 0.95,
                    "min_p": 0.0,
                    "top_k": -1,
                    "stop": ["</command>", "</action>"],
                    "include_stop_str_in_output": True,
                    "seed": SEED_BASE,
                },
            },
            "trainer": {
                "seed": SEED_BASE,
                "policy": {"model": {"path": model_path}},
                "placement": {"colocate_all": False},
            },
            "environment": {"skyrl_gym": {"max_env_workers": 1}},
        }
    )


def install_instrumented_vllm_actor():
    """Patch only the actor class used by the pinned SkyRL factory.

    The patch is runner-local and exposes vLLM ``CompletionOutput.token_ids``
    and raw finish metadata.  It does not alter sampling or model behavior.
    """

    import ray
    import skyrl_train.inference_engines.vllm.vllm_engine as vllm_module

    base_class = vllm_module.VLLMInferenceEngine

    class Stage0AVLLMInferenceEngine(base_class):
        async def _destroy_weights_update_group(self):
            # Stage 0A/0A.1 is inference-only and never creates a trainer
            # weight-update process group.  Pinned SkyRL 2.44 unconditionally
            # RPCs destroy_weights_update_group during teardown, while the
            # injected WorkerWrap method assumes the attribute exists.  Keep
            # inference-only teardown local and side-effect free.
            return None

        def _postprocess_outputs(self, outputs):
            result = super()._postprocess_outputs(outputs)
            counts, details = exact_engine_metadata(outputs)
            result["generated_token_counts"] = counts
            result["engine_stop_details"] = details
            return result

    async_base_class = vllm_module.AsyncVLLMInferenceEngine

    class Stage0AAsyncVLLMInferenceEngine(async_base_class):
        async def _destroy_weights_update_group(self):
            # See the synchronous inference-only actor above.  No optimizer
            # or weight-update communicator exists in this runner.
            return None

        def _postprocess_outputs(self, outputs):
            result = super()._postprocess_outputs(outputs)
            counts, details = exact_engine_metadata(outputs)
            result["generated_token_counts"] = counts
            result["engine_stop_details"] = details
            return result

    vllm_module.VLLMRayActor = ray.remote(Stage0AVLLMInferenceEngine)
    vllm_module.AsyncVLLMRayActor = ray.remote(Stage0AAsyncVLLMInferenceEngine)


def _preserve_engine_fields(result: dict[str, Any], indices: list[int], size: int) -> dict[str, Any]:
    return {
        "responses": [result["responses"][i] for i in range(size)],
        "stop_reasons": [result["stop_reasons"][i] for i in range(size)],
        "generated_token_counts": [result["generated_token_counts"][i] for i in range(size)],
        "engine_stop_details": [result["engine_stop_details"][i] for i in range(size)],
    }


class InstrumentedInferenceEngineClient:
    """Trajectory-routing client preserving the runner-local engine fields."""

    def __init__(self, engines):
        self.engines = engines

    async def generate(self, input_batch):
        prompts = input_batch.get("prompts")
        prompt_token_ids = input_batch.get("prompt_token_ids")
        trajectory_ids = input_batch.get("trajectory_ids")
        sampling = input_batch.get("sampling_params")
        if (prompts is None and prompt_token_ids is None) or (prompts is not None and prompt_token_ids is not None):
            raise ValueError("exactly one of prompts or prompt_token_ids is required")
        values = prompts if prompts is not None else prompt_token_ids
        if trajectory_ids is None:
            groups = {index: list(range(len(values)))}
        else:
            groups: dict[int, list[int]] = {}
            for index, trajectory_id in enumerate(trajectory_ids):
                engine_index = abs(hash(str(trajectory_id))) % len(self.engines)
                groups.setdefault(engine_index, []).append(index)
        results = []
        for engine_index, indices in groups.items():
            request = {
                "prompts": [values[i] for i in indices] if prompts is not None else None,
                "prompt_token_ids": [values[i] for i in indices] if prompt_token_ids is not None else None,
                "sampling_params": sampling,
            }
            results.append((indices, await self.engines[engine_index].generate(request)))
        merged = [None] * len(values)
        for indices, result in results:
            for local_index, original_index in enumerate(indices):
                merged[original_index] = {
                    "response": result["responses"][local_index],
                    "stop_reason": result["stop_reasons"][local_index],
                    "generated_token_count": result["generated_token_counts"][local_index],
                    "engine_stop_details": result["engine_stop_details"][local_index],
                }
        return {
            "responses": [item["response"] for item in merged],
            "stop_reasons": [item["stop_reason"] for item in merged],
            "generated_token_counts": [item["generated_token_count"] for item in merged],
            "engine_stop_details": [item["engine_stop_details"] for item in merged],
        }

    async def teardown(self):
        return await asyncio.gather(*(engine.teardown() for engine in self.engines))


class Stage0AGenerator:
    """SkyRL multi-turn generator with append-only Stage 0A instrumentation."""

    def __init__(
        self,
        base_generator,
        inference_engine_client,
        generation_budget: int,
        max_input_length: int,
        thinking_mode: str = "current_thinking",
    ):
        self.base = base_generator
        self.inference_engine_client = inference_engine_client
        self.generation_budget = generation_budget
        self.max_input_length = max_input_length
        self.thinking_mode = thinking_mode
        # SkyRL's pinned engine re-renders chat messages unless prompt_token_ids
        # are supplied.  This proxy also makes SkyRL's history/mask helper use
        # the same native mode for every template call.
        self.base.tokenizer = ModeAwareTokenizer(self.base.tokenizer, thinking_mode)

    async def agent_loop(self, prompt, env_class, env_extras, sampling):
        import skyrl_gym
        from skyrl_train.inference_engines.base import InferenceEngineInput

        env_extras["max_turns"] = HORIZON
        info = env_extras["extra_info"]
        runtime_root = Path(info["runtime_root"])
        receipt_capture = None
        capture_identity = info.get("task150_capture_identity")
        if capture_identity is not None:
            try:
                from handoff.task150.runtime.task150_producer_capture import Task150ProducerCapture
            except ModuleNotFoundError:
                repo_root = Path(__file__).resolve().parents[1]
                if str(repo_root) not in sys.path:
                    sys.path.insert(0, str(repo_root))
                from handoff.task150.runtime.task150_producer_capture import Task150ProducerCapture
            capture_root = runtime_root / "task150_capture"
            receipt_capture = Task150ProducerCapture.create(capture_root, capture_identity)
            info["task150_capture_root"] = str(capture_root)
            info["task150_capture_identity"] = dict(capture_identity)
        env_config = self.base.skyrl_gym_cfg.get(env_class, {})
        env = skyrl_gym.make(env_class, env_config=env_config, extras=env_extras)
        trajectory_id = uuid4().hex
        chat_history = copy.deepcopy(prompt)
        chat_end_index = len(chat_history)
        chat_history, _ = env.init(chat_history)
        input_ids = self.base.tokenizer.apply_chat_template(
            chat_history,
            add_generation_prompt=not self.base.use_conversation_multi_turn,
            tokenize=True,
        )
        initial_prompt_length = len(input_ids)
        turns: list[dict[str, Any]] = []
        reward = 0.0
        episode_cause = "max_turns_without_done"
        lifecycle_failures = 0
        command_timeout_seen = False
        done = False

        raw_journal_path = runtime_root / "raw_assistant_outputs.jsonl"

        try:
            while not done and len(turns) < HORIZON:
                # Pass already mode-rendered IDs so pinned SkyRL does not
                # silently re-render with its default thinking mode.
                engine_input = InferenceEngineInput(**mode_aware_engine_input(input_ids, trajectory_id, sampling))
                turn_index = len(turns)
                request_id = f"{trajectory_id}_{turn_index}"
                if receipt_capture is not None:
                    receipt_capture.record_generation_request(
                        request_id,
                        input_ids=input_ids,
                        chat_history=chat_history,
                        sampling=sampling,
                        observation_refs=receipt_capture.observation_refs(),
                    )
                engine_output = await self.inference_engine_client.generate(engine_input)
                raw_output = str(engine_output["responses"][0])
                raw_finish_reason = engine_output["stop_reasons"][0]
                engine_details = engine_output["engine_stop_details"][0]
                actual_count = int(engine_output["generated_token_counts"][0])
                if actual_count < 0 or actual_count > self.generation_budget:
                    raise RuntimeError(f"invalid exact generated token count: {actual_count}")

                if receipt_capture is not None:
                    receipt_capture.record_generation_response(request_id, raw_output)
                raw_record = {
                    "schema_version": "formal_v22_stage0a_raw_assistant_v1",
                    "trajectory_id": trajectory_id,
                    "turn_index": turn_index,
                    "raw_assistant_text": raw_output,
                    "raw_assistant_sha256": hashlib.sha256(raw_output.encode("utf-8")).hexdigest(),
                    "actual_generated_tokens": actual_count,
                    "raw_engine_finish_reason": raw_finish_reason,
                    "engine_stop_details": engine_details,
                }
                pclass = parser_class(raw_output)
                gen_cause = structured_generation_stop_cause(raw_output, raw_finish_reason)
                turn_info = {
                    "turn_index": turn_index,
                    "raw_assistant_sha256": raw_record["raw_assistant_sha256"],
                    "raw_assistant_path": str(raw_journal_path),
                    "think_open": "<think>" in raw_output.lower(),
                    "think_closed": "</think>" in raw_output.lower(),
                    "actual_generated_tokens": actual_count,
                    "token_count_source": "vllm_completion_output.token_ids",
                    "configured_generation_budget": self.generation_budget,
                    "near_cap": near_generation_cap(actual_count, self.generation_budget),
                    "raw_engine_finish_reason": raw_finish_reason,
                    "engine_stop_details": engine_details,
                    "structured_generation_stop_cause": gen_cause,
                    "parser_class": pclass,
                }

                if self.base.env_executor is not None:
                    env_step_output = await asyncio.get_running_loop().run_in_executor(
                        self.base.env_executor,
                        append_raw_before_env_step,
                        raw_journal_path,
                        raw_record,
                        lambda: env.step(raw_output),
                    )
                else:
                    env_step_output = append_raw_before_env_step(
                        raw_journal_path,
                        raw_record,
                        lambda: env.step(raw_output),
                    )
                new_obs = env_step_output["observations"]
                reward = float(env_step_output["reward"])
                done = bool(env_step_output["done"])
                command_timeout = bool(env_step_output.get("metadata", {}).get("command_timeout", False))
                command_timeout = command_timeout or bool(env.turn_records[-1].get("timed_out", False))
                command_timeout_seen = command_timeout_seen or command_timeout
                output_for_history = env_step_output.get("postprocessed_action") or raw_output
                turn_info.update(
                    {
                        "environment_done": done,
                        "command_timeout": command_timeout,
                        "environment_metadata": dict(env_step_output.get("metadata", {})),
                        "postprocessed_action_sha256": hashlib.sha256(
                            str(output_for_history).encode("utf-8")
                        ).hexdigest(),
                    }
                )
                turns.append(turn_info)

                chat_history, chat_end_index, _, input_ids = self.base._update_engine_input_chat_history(
                    chat_history,
                    chat_end_index,
                    [],
                    input_ids,
                    output_for_history,
                    new_obs,
                )

                if done:
                    episode_cause = "environment_done"
                    break
                if len(input_ids) > self.max_input_length:
                    episode_cause = "conversation_context_limit"
                    try:
                        reward, _ = env.finalize()
                        done = True
                    except Exception:
                        lifecycle_failures += 1
                        raise

            if not done:
                episode_cause = "max_turns_without_done"
                try:
                    reward, _ = env.finalize()
                    done = True
                except Exception:
                    lifecycle_failures += 1
                    raise
        except Exception:
            lifecycle_failures += 1
            raise
        finally:
            try:
                env.close()
            except Exception:
                lifecycle_failures += 1
                raise

        prompt_ids = list(input_ids[:initial_prompt_length])
        if receipt_capture is not None:
            verifier_path = receipt_capture.root / "artifacts/verifier/result.json"
            verifier_artifact = None
            if verifier_path.is_file() and not verifier_path.is_symlink():
                verifier_artifact = {
                    "path": "artifacts/verifier/result.json",
                    "sha256": hashlib.sha256(verifier_path.read_bytes()).hexdigest(),
                }
            receipt_capture.finalize(
                rollout_id=trajectory_id, reward=reward,
                verifier_artifact=verifier_artifact,
            )
        if self.base.custom_chat_template and self.base.use_conversation_multi_turn:
            response_encodings = self.base.tokenizer.apply_chat_template(
                chat_history[len(prompt) :],
                chat_template=self.base.custom_chat_template,
                add_generation_prompt=False,
                return_dict=True,
                return_assistant_tokens_mask=True,
                tokenize=True,
            )
            response_ids = [int(item) for item in response_encodings["input_ids"]]
            loss_mask = [int(item) for item in response_encodings["assistant_masks"]]
        else:
            response_ids = [int(item) for item in input_ids[initial_prompt_length:]]
            loss_mask = [1] * len(response_ids)
        max_response_tokens = self.generation_budget + self.max_input_length - initial_prompt_length
        response_ids = response_ids[:max_response_tokens]
        loss_mask = loss_mask[:max_response_tokens]
        parser_valid = all(turn["parser_class"] in {"valid_command", "valid_done"} for turn in turns)
        return {
            "rollout_id": trajectory_id,
            "thinking_mode": self.thinking_mode,
            "reward": reward,
            "turns": turns,
            "fully_parser_valid": parser_valid,
            "command_timeout_seen": command_timeout_seen,
            "unexplained_lifecycle_or_teardown_failures": lifecycle_failures,
            "episode_termination_cause": episode_cause,
            "response_ids_sha256": canonical_sha(response_ids),
            "loss_mask_sha256": canonical_sha(loss_mask),
            "prompt_ids_sha256": canonical_sha(prompt_ids),
            "response_token_count": len(response_ids),
        }


def _load_tasks(manifest_path: Path) -> list[dict[str, Any]]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("status") != "STAGE0A_DEV_RUNTIME_READY_FOR_SUPERVISOR":
        raise RuntimeError("Stage 0A runtime manifest status gate failed")
    tasks = manifest.get("tasks")
    if not isinstance(tasks, list) or len(tasks) != TASKS_PER_CELL:
        raise RuntimeError("Stage 0A manifest must contain exactly 12 tasks")
    if len({item["task_id"] for item in tasks}) != TASKS_PER_CELL:
        raise RuntimeError("Stage 0A manifest task identities are not unique")
    return tasks


def _runtime_versions() -> dict[str, str]:
    versions: dict[str, str] = {}
    for module_name in ("ray", "torch", "vllm", "transformers"):
        module = __import__(module_name)
        versions[module_name] = str(getattr(module, "__version__", "unknown"))
    return versions


async def _run_budget(args, cfg, generator, client, tasks, budget_index, rows, events, allow_approved_replay):
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE

    generation_budget = GENERATION_BUDGETS[budget_index]
    for dev_index, task in enumerate(tasks):
        task_root = args.source_root / task["source_relative_path"]
        instruction_path = task_root / "instruction.md"
        if not instruction_path.is_file():
            raise RuntimeError(f"frozen instruction missing: {instruction_path}")
        instruction = instruction_path.read_text(encoding="utf-8").strip()
        agent_timeout_s, verifier_timeout_s = load_task_timeouts(task_root)
        for slot in range(1, ROLLOUTS_PER_TASK + 1):
            key = (generation_budget, dev_index, slot)
            if key in rows:
                continue
            seed = effective_seed(dev_index, budget_index, slot)
            replay_this_slot = False
            if key in events:
                replay_this_slot = approve_replay_start(
                    args.events_path,
                    key,
                    allow_approved_replay=allow_approved_replay,
                )
                if replay_this_slot:
                    append_jsonl(
                        args.events_path,
                        {
                            "schema_version": "formal_v22_stage0a_event_v1",
                            "event": "approved_replay_started",
                            "status": "SUPERVISOR_APPROVED_SAME_SLOT_REPLAY",
                            "generation_budget": generation_budget,
                            "budget_index": budget_index,
                            "dev_index": dev_index,
                            "rollout_slot": slot,
                            "effective_seed": seed,
                            "task_id": task["task_id"],
                            "same_slot_same_seed_infra_replay": True,
                            "replay_ordinal": 1,
                            "original_request_aborted_before_evidence_boundary": True,
                            "parent_incident_commit": "6f8864cb8d76b0ed3bf3c205c5a45a8a7cc52e2f",
                            "repaired_runner_sha": file_sha256(Path(__file__).resolve()),
                        },
                    )
                else:
                    raise RuntimeError(f"blocked slot cannot be resampled: {key}")
            runtime_root = args.output_root / f"budget_{generation_budget}" / f"task_{dev_index:02d}" / f"slot_{slot:02d}"
            extra = {
                "extra_info": {
                    "task_id": task["task_id"],
                    "task_instruction": instruction,
                    "sif_path": task["sif"]["path"],
                    "tests_path": str(task_root / "tests"),
                    "runtime_root": str(runtime_root),
                    "apptainer_path": str(args.apptainer),
                    "source_commit": SOURCE_COMMIT,
                    "sif_sha256": task["sif"]["sha256"],
                    "agent_timeout_sec": agent_timeout_s,
                    "verifier_timeout_sec": verifier_timeout_s,
                    "generation_budget": generation_budget,
                    "dev_index": dev_index,
                    "rollout_slot": slot,
                    "effective_seed": seed,
                    "thinking_mode": args.thinking_mode,
                    "same_slot_same_seed_infra_replay": replay_this_slot,
                    "replay_ordinal": 1 if replay_this_slot else 0,
                    "original_request_aborted_before_evidence_boundary": replay_this_slot,
                    "parent_incident_commit": "6f8864cb8d76b0ed3bf3c205c5a45a8a7cc52e2f" if replay_this_slot else None,
                    "repaired_runner_sha": file_sha256(Path(__file__).resolve()) if replay_this_slot else None,
                },
                "max_turns": HORIZON,
            }
            prompt = [
                {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE},
                {"role": "user", "content": instruction},
            ]
            started_at = datetime.now(timezone.utc).isoformat()
            try:
                result = await generator.agent_loop(
                    prompt,
                    "termigen_stage0a",
                    extra,
                    sampling_params(seed, generation_budget),
                )
            except Exception as exc:
                append_jsonl(
                    args.events_path,
                    {
                        "schema_version": "formal_v22_stage0a_event_v1",
                        "event": "rollout_blocked",
                        "status": "BLOCKED_STAGE0A_INFRA",
                        "generation_budget": generation_budget,
                        "budget_index": budget_index,
                        "dev_index": dev_index,
                        "rollout_slot": slot,
                        "effective_seed": seed,
                        "task_id": task["task_id"],
                        "started_at_utc": started_at,
                        "detail": repr(exc),
                    },
                )
                raise RuntimeError(
                    f"Stage 0A stopped at budget={generation_budget} dev_index={dev_index} slot={slot}; "
                    "the slot is not eligible for resampling"
                ) from exc
            row = {
                "schema_version": "formal_v22_stage0a_rollout_v1",
                "row_status": "COMPLETE",
                "generation_budget": generation_budget,
                "budget_index": budget_index,
                "max_input_length": generation_input_budget(generation_budget),
                "thinking_mode": args.thinking_mode,
                "dev_index": dev_index,
                "task_id": task["task_id"],
                "task_source_relative_path": task["source_relative_path"],
                "rollout_slot": slot,
                "effective_seed": seed,
                "sampling_params": sampling_params(seed, generation_budget),
                "sif_sha256": task["sif"]["sha256"],
                "runtime_versions": _runtime_versions(),
                "model_calls": 1,
                "optimizer_updates": 0,
                "teacher_forwards": 0,
                "critic_calls": 0,
                "guideline_used": False,
                "blind_evaluation_trajectories": 0,
                "same_slot_same_seed_infra_replay": replay_this_slot,
                "replay_ordinal": 1 if replay_this_slot else 0,
                "original_request_aborted_before_evidence_boundary": replay_this_slot,
                "parent_incident_commit": "6f8864cb8d76b0ed3bf3c205c5a45a8a7cc52e2f" if replay_this_slot else None,
                "repaired_runner_sha": file_sha256(Path(__file__).resolve()) if replay_this_slot else None,
                "started_at_utc": started_at,
                "completed_at_utc": datetime.now(timezone.utc).isoformat(),
                **result,
            }
            append_jsonl(args.ledger_path, row)
            rows[key] = row
    return budget_gate(rows.values(), generation_budget)


def _create_engines(cfg, tokenizer):
    from skyrl_train.entrypoints.main_base import create_ray_wrapped_inference_engines_from_config

    return create_ray_wrapped_inference_engines_from_config(cfg, None, tokenizer)


def run(args) -> int:
    os.environ.setdefault("PYTHONHASHSEED", str(SEED_BASE))
    os.environ.update(
        {
            "VLLM_USE_V1": "1",
            "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
            "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
            "VLLM_USE_RAY_SPMD_WORKER": "1",
            "VLLM_USE_RAY_COMPILED_DAG": "0",
            "VLLM_RAY_PER_WORKER_GPUS": "1",
            # Keep Ray's Unix socket path below Linux's AF_UNIX limit.  This is
            # a project-owned YWJ path, not a system/global Ray directory.
            "RAY_TMPDIR": RAY_TMPDIR,
        }
    )
    args.output_root.mkdir(parents=True, exist_ok=True)
    args.ledger_path = args.output_root / "formal_v22_stage0a_rollouts.jsonl"
    args.events_path = args.output_root / "formal_v22_stage0a_events.jsonl"
    args.summary_path = args.output_root / "formal_v22_stage0a_budget_summary.json"
    rows = load_ledger(args.ledger_path)
    blocked = load_blocked_keys(args.events_path)
    affected_key = (256, 0, 1)
    amendment_path = args.repo_root / "docs/evidence/formal_v22/formal_v22_stage0a_engineering_amendment_001.json"
    amendment = json.loads(amendment_path.read_text(encoding="utf-8"))
    if args.allow_approved_replay:
        if amendment.get("status") != "SUPERVISOR_APPROVED_PENDING_REPLAY":
            raise RuntimeError("approved replay flag requires the committed Supervisor pending-replay amendment")
        if amendment.get("replay_count_allowed") != 1 or amendment.get("same_slot") is not True:
            raise RuntimeError("replay amendment does not authorize exactly one same-slot replay")
        if amendment.get("same_seed") != 42 or amendment.get("prior_valid_outcome_exists") is not False:
            raise RuntimeError("replay amendment identity gate failed")
    if affected_key in blocked and affected_key not in rows and not args.allow_approved_replay:
        raise RuntimeError("blocked affected slot requires the explicit one-time approved replay flag")
    tasks = _load_tasks(args.manifest)
    summaries: list[dict[str, Any]] = []
    selected: dict[str, Any] | None = None

    import ray
    from skyrl_gym.envs import register
    from skyrl_train.generators.skyrl_gym_generator import SkyRLGymGenerator
    from transformers import AutoTokenizer
    from terminal_rlsd.termigen_skyrl_env import TermiGenSkyRLEnv

    register(id="termigen_stage0a", entry_point="terminal_rlsd.termigen_skyrl_env:TermiGenSkyRLEnv")
    tokenizer = AutoTokenizer.from_pretrained(str(args.model), trust_remote_code=True, use_fast=True)
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id

    for budget_index, generation_budget in enumerate(GENERATION_BUDGETS):
        if _all_complete(rows, generation_budget):
            gate = budget_gate(rows.values(), generation_budget)
            summaries.append(gate)
            if gate["pass"]:
                selected = {
                    "generation_budget": generation_budget,
                    "budget_index": budget_index,
                    "max_input_length": generation_input_budget(generation_budget),
                    "selection_rule": "smallest budget whose five engineering gates pass",
                    "reward_used_for_selection": False,
                }
                break
            continue

        cfg = build_config(str(args.model), generation_budget, args.thinking_mode)
        ray.init(
            runtime_env={
                "env_vars": {
                    "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
                    "VLLM_USE_V1": "1",
                    "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
                    "PYTHONPATH": str(args.repo_root / "src"),
                }
            },
            ignore_reinit_error=True,
        )
        engines = []
        client = None
        try:
            install_instrumented_vllm_actor()
            engines = _create_engines(cfg, tokenizer)
            client = InstrumentedInferenceEngineClient(engines)
            base_generator = SkyRLGymGenerator(
                generator_cfg=cfg.generator,
                skyrl_gym_cfg=cfg.environment.skyrl_gym,
                inference_engine_client=client,
                tokenizer=tokenizer,
                model_name=str(args.model),
            )
            generator = Stage0AGenerator(
                base_generator,
                client,
                generation_budget,
                generation_input_budget(generation_budget),
                args.thinking_mode,
            )
            gate = asyncio.run(
                _run_budget(args, cfg, generator, client, tasks, budget_index, rows, blocked, args.allow_approved_replay)
            )
        finally:
            if client is not None:
                try:
                    asyncio.run(client.teardown())
                except Exception:
                    pass
            try:
                ray.shutdown()
            except Exception:
                pass

        summaries.append(gate)
        write_fsync_json(args.summary_path, {"schema_version": "formal_v22_stage0a_budget_summary_v1", "cells": summaries})
        if gate["pass"]:
            selected = {
                "generation_budget": generation_budget,
                "budget_index": budget_index,
                "max_input_length": generation_input_budget(generation_budget),
                "selection_rule": "smallest budget whose five engineering gates pass",
                "reward_used_for_selection": False,
            }
            write_fsync_json(
                args.output_root / "formal_v22_stage0a_selected_scaffold.json",
                {
                    "schema_version": "formal_v22_stage0a_selected_scaffold_v1",
                    "status": "STAGE0A_SCAFFOLD_SELECTED",
                    **selected,
                },
            )
            break

    if selected is None:
        write_fsync_json(
            args.output_root / "formal_v22_stage0a_selected_scaffold.json",
            {
                "schema_version": "formal_v22_stage0a_selected_scaffold_v1",
                "status": "BLOCKED_ACTION_FORMAT_GATE",
                "selected": None,
            },
        )
    if not args.summary_path.exists():
        write_fsync_json(args.summary_path, {"schema_version": "formal_v22_stage0a_budget_summary_v1", "cells": summaries})
    print(json.dumps({"status": "STAGE0A_SCAFFOLD_SELECTED" if selected else "BLOCKED_ACTION_FORMAT_GATE", "selected": selected, "cells": summaries}, indent=2, sort_keys=True))
    return 0


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, default=Path(APPTAINER_DEFAULT))
    parser.add_argument("--allow-approved-replay", action="store_true")
    parser.add_argument(
        "--thinking-mode",
        choices=tuple(THINKING_MODES),
        default="current_thinking",
        help="Native Qwen chat-template mode; Stage 0A.1 uses thinking_on/off.",
    )
    return parser


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    raise SystemExit(run(build_arg_parser().parse_args()))
