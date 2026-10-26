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
import importlib
import json
import importlib.util
import math
import os
from functools import partial
from pathlib import Path
import subprocess
import sys
import time
from typing import Any, Callable, Mapping, Sequence
from uuid import uuid4


def _append_private_jsonl(path: str | Path, payload: Mapping[str, Any]) -> None:
    """Append one durable diagnostic record with private file permissions."""

    destination = Path(path)
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if destination.is_symlink():
        raise RuntimeError(f"refusing symlink diagnostic file: {destination}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(destination, flags, 0o600)
    with os.fdopen(descriptor, "a", encoding="utf-8") as handle:
        os.fchmod(handle.fileno(), 0o600)
        handle.write(json.dumps(dict(payload), sort_keys=True, allow_nan=False))
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def _record_critic_response(
    row: dict[str, Any],
    response: Any,
    *,
    expected_turn_count: int,
    config: Any,
    requested_max_tokens: int,
    stop_reason: Any,
    diagnostic_path: str | Path | None,
    run_id: str,
    execution_commit: str,
) -> dict[str, Any]:
    """Use the strict parser and durably record each Critic result immediately."""

    from terminal_rlsd.hindsight_credit import parse_hindsight_credit_response

    parsed = parse_hindsight_credit_response(response, expected_turn_count, config)
    if stop_reason is not None and not isinstance(stop_reason, str):
        stop_reason = str(stop_reason)
    row["critic_raw"] = parsed["raw_response"]
    row["critic_response_sha256"] = parsed["response_sha256"]
    row["critic_response_type"] = parsed["response_type"]
    row["critic_stop_reason"] = stop_reason
    row["critic_records"] = parsed["records"]
    row["critic_valid"] = parsed["parse_status"] == "VALID"
    row["critic_fallback_reason"] = (
        None
        if row["critic_valid"]
        else f"{parsed['parse_error_type']}:{parsed['parse_error']}"
    )
    if diagnostic_path is not None:
        _append_private_jsonl(
            diagnostic_path,
            {
                "schema": "task117_critic_response_diagnostic_v1",
                "run_id": run_id,
                "execution_commit": execution_commit,
                "rollout_id": str(row["rollout_id"]),
                "turn_count": expected_turn_count,
                "requested_max_tokens": requested_max_tokens,
                "response_type": parsed["response_type"],
                "response_sha256": parsed["response_sha256"],
                "stop_reason": stop_reason,
                "raw_response": parsed["raw_response"],
                "parse_status": parsed["parse_status"],
                "parse_error_type": parsed["parse_error_type"],
                "parse_error": parsed["parse_error"],
                "turn_credits": parsed["records"],
                # The fallback is applied later, when Episode-level GRPO
                # advantages are available. This event records that state.
                "fallback_applied": False,
                "fallback_pending": parsed["parse_status"] != "VALID",
            },
        )
    return parsed


def _critic_output_token_budget(turn_count: int, configured_max_tokens: int) -> int:
    """Apply the configured per-trajectory ceiling without a turn-count heuristic.

    The Critic emits one structured JSON record per turn.  A fixed token budget
    per turn can truncate otherwise valid JSON (especially for one-turn rows),
    so the configured ceiling is available to every trajectory.  The model
    may still stop earlier; the ceiling is not a request to fill the budget.
    """

    if type(turn_count) is not int or turn_count < 1:
        raise ValueError("Critic turn_count must be a positive integer")
    if type(configured_max_tokens) is not int or configured_max_tokens < 1:
        raise ValueError("Critic output-token ceiling must be a positive integer")
    return configured_max_tokens


def _task86_run_budget(task86_config: Mapping[str, Any] | None) -> Mapping[str, Any] | None:
    if task86_config is None:
        return None
    smoke_budget = task86_config.get("smoke_budget")
    training_budget = task86_config.get("training_budget")
    if smoke_budget is not None and training_budget is not None:
        raise ValueError("Task86 cannot combine a historical smoke and a bounded training budget")
    budget = training_budget if training_budget is not None else smoke_budget
    return budget if isinstance(budget, Mapping) else None


def _task86_run_runtime(task86_config: Mapping[str, Any] | None) -> Mapping[str, Any] | None:
    if task86_config is None:
        return None
    smoke_runtime = task86_config.get("smoke_runtime")
    training_runtime = task86_config.get("training_runtime")
    if smoke_runtime is not None and training_runtime is not None:
        raise ValueError("Task86 cannot combine the historical smoke and Task160 runtime identities")
    runtime = training_runtime if training_runtime is not None else smoke_runtime
    return runtime if isinstance(runtime, Mapping) else None


def _task86_step_after_token_binding(
    env_step,
    engine_output: Mapping[str, Any],
    *,
    expected_parser_text: str,
    request_prompt_token_ids: Sequence[int],
    request_sampling_params: Mapping[str, Any],
    tokenizer: Any,
    token_text_binding_schema: str | None,
):
    """Validate the exact parser input/Student target pair before env.step."""
    responses = engine_output.get("responses")
    token_rows = engine_output.get("response_token_ids")
    if not isinstance(responses, list) or len(responses) != 1 or not isinstance(responses[0], str):
        raise ValueError("Task86 requires exactly one captured vLLM response text")
    if not isinstance(token_rows, list) or len(token_rows) != 1:
        raise ValueError("Task86 requires exactly one original vLLM completion-token sequence")
    action_text = responses[0]
    if action_text != expected_parser_text:
        raise ValueError("parser input differs from the exact captured vLLM completion text")
    sampled_ids = token_rows[0]
    binding = None
    if token_text_binding_schema is not None:
        from terminal_rlsd.task159_vllm_capture import (
            VLLM_TEXT_TOKEN_BINDING_SCHEMA,
            validate_vllm_completion_binding,
        )

        if token_text_binding_schema != VLLM_TEXT_TOKEN_BINDING_SCHEMA:
            raise ValueError("Task86 token/text binding schema is not recognized")
        binding = validate_vllm_completion_binding(
            engine_output,
            response_index=0,
            generated_action=action_text,
            sampled_action_token_ids=sampled_ids,
            request_prompt_token_ids=request_prompt_token_ids,
            request_sampling_params=request_sampling_params,
        )
    else:
        if not isinstance(sampled_ids, list) or not sampled_ids:
            raise ValueError("Task86 vLLM completion token IDs are missing")
        if any(isinstance(item, bool) or not isinstance(item, int) for item in sampled_ids):
            raise TypeError("Task86 vLLM completion token IDs must be integers")
        decoded = tokenizer.decode(
            sampled_ids,
            skip_special_tokens=True,
            clean_up_tokenization_spaces=False,
        )
        if decoded != action_text:
            raise ValueError("parser input text differs from decoding the original sampled Action IDs")
    # No parser-normalized command is substituted here.  TermiGen receives
    # the exact completion.text paired by the capture contract; it returns a
    # separate postprocessed action for execution/history.
    return binding, env_step(action_text)


def _task86_mesh_dp_size(actor_group: Any, *, label: str) -> int:
    """Return the pinned mesh's actual data-parallel size, not its cardinality."""
    actor_infos = getattr(actor_group, "actor_infos", None)
    if not actor_infos:
        raise RuntimeError(f"Task86 {label} group has no pinned mesh identity")
    sizes: list[int] = []
    for info in actor_infos:
        raw_size = getattr(getattr(info, "rank", None), "dp_size", None)
        if isinstance(raw_size, bool):
            raise RuntimeError(f"Task86 {label} group has an invalid data-parallel size")
        try:
            size = int(raw_size)
        except (TypeError, ValueError) as exc:
            raise RuntimeError(f"Task86 {label} group has an invalid data-parallel size") from exc
        if size < 1 or str(raw_size) != str(size):
            raise RuntimeError(f"Task86 {label} group has an invalid data-parallel size")
        sizes.append(size)
    if len(set(sizes)) != 1:
        raise RuntimeError(f"Task86 {label} group has inconsistent data-parallel mesh sizes")
    return sizes[0]


def _task86_git_subprocess_env(
    task86_config: Mapping[str, Any], *, base_env: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Return a private Git environment without the Apptainer helper libraries.

    The helper's ``utils/lib`` is required by Apptainer processes, but must not
    shadow the system libraries used by the host Git executable.  This only
    changes the child environment; the Trainer/worker environment is preserved.
    """

    env = dict(os.environ if base_env is None else base_env)
    runtime = _task86_run_runtime(task86_config)
    if runtime is None:
        return env
    helper_root = Path(str(runtime["apptainer_helper_root"])).resolve(strict=False)
    helper_lib = (helper_root / "utils/lib").resolve(strict=False)

    def normalized_path(value: str) -> Path | None:
        if not value:
            return None
        try:
            return Path(value).resolve(strict=False)
        except (OSError, RuntimeError):
            return None

    ld_entries = env.get("LD_LIBRARY_PATH")
    if ld_entries is not None:
        kept = [
            entry
            for entry in ld_entries.split(os.pathsep)
            if normalized_path(entry) != helper_lib
        ]
        if kept:
            env["LD_LIBRARY_PATH"] = os.pathsep.join(kept)
        else:
            env.pop("LD_LIBRARY_PATH", None)
    return env


def _task86_expected_rollouts_in_update(task86_config: Mapping[str, Any]) -> int:
    budget = _task86_run_budget(task86_config)
    if budget is None:
        return int(task86_config.get("expected_rollouts_per_arm", 0))
    if budget.get("schema") == "task160_c_training_budget_v1":
        return int(budget["expected_rollouts_per_update"])
    if budget.get("schema") == "task39_ac_training_budget_v1":
        return int(budget["expected_rollouts_per_update"])
    return int(budget["expected_rollouts_per_arm"])


def _write_durable_json_exclusive(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(dict(payload), handle, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def _ids(value: Any) -> list[int]:
    if hasattr(value, "detach"):
        value = value.detach().cpu().tolist()
    return [int(item) for item in value]


def _finite(value: float) -> bool:
    return math.isfinite(float(value))


def _task86_teacher_forward(
    model: Any,
    sequences: Any,
    num_actions: int,
    *,
    attention_mask: Any,
    temperature: float,
) -> tuple[Any, float]:
    """Run the production no-grad Teacher forward and measure its duration."""

    import torch

    started = time.perf_counter()
    with torch.no_grad(), torch.autocast(
        dtype=torch.bfloat16,
        device_type=sequences.device.type,
        enabled=sequences.device.type in {"cpu", "cuda"},
    ):
        scores = model(
            sequences,
            num_actions,
            attention_mask=attention_mask,
            temperature=temperature,
            return_output=False,
        )
    return scores, time.perf_counter() - started


def _task86_distributed_teacher_rounds(local_turn_count: int, microbatch_size: int) -> tuple[int, int]:
    """Agree on Teacher FSDP forward-call count before any model collective."""

    import torch

    if type(local_turn_count) is not int or local_turn_count < 0:
        raise ValueError("local Teacher TurnRecord count must be a non-negative integer")
    if type(microbatch_size) is not int or microbatch_size < 1:
        raise ValueError("Teacher microbatch size must be a positive integer")
    local_rounds = (local_turn_count + microbatch_size - 1) // microbatch_size
    if torch.distributed.is_available() and torch.distributed.is_initialized():
        backend = str(torch.distributed.get_backend()).lower()
        collective_device = (
            torch.device("cuda", torch.cuda.current_device())
            if "nccl" in backend
            else torch.device("cpu")
        )
        counts = torch.tensor(
            [local_rounds, local_turn_count], dtype=torch.int64, device=collective_device
        )
        torch.distributed.all_reduce(counts, op=torch.distributed.ReduceOp.MAX)
        global_rounds = int(counts[0].item())
        global_max_turns = int(counts[1].item())
        if global_max_turns < 1:
            raise RuntimeError("all FSDP ranks have an empty Teacher TurnRecord batch")
        return global_rounds, max(0, global_rounds - local_rounds)
    if local_turn_count < 1:
        raise ValueError("Teacher forward requires at least one local TurnRecord")
    return local_rounds, 0


def _task86_teacher_forward_chunked(
    model: Any,
    episodes: Sequence[Mapping[str, Any]],
    *,
    pad_token_id: int,
    temperature: float,
    microbatch_size: int = 1,
    device: Any | None = None,
) -> tuple[Any, float, dict[str, Any]]:
    """Score exact Teacher prompts/Student targets in locally repadded chunks."""

    import torch
    from terminal_rlsd.task86_turnwise import (
        pack_turnwise_records,
        validate_episode_turns,
        validate_teacher_turn_targets,
    )

    records: list[tuple[int, Mapping[str, Any]]] = []
    prompt_lengths: list[int] = []
    action_lengths: list[int] = []
    for episode_index, episode in enumerate(episodes):
        validate_episode_turns(episode)
        validate_teacher_turn_targets(episode)
        for turn in episode["turns"]:
            if turn["teacher_target_response_ids"] != turn["sampled_action_token_ids"]:
                raise ValueError("Teacher target differs from raw sampled Student Action IDs")
            records.append((episode_index, turn))
            prompt_lengths.append(len(turn["teacher_prompt_token_ids"]))
            action_lengths.append(len(turn["sampled_action_token_ids"]))
    if not records:
        raise ValueError("Teacher forward received no TurnRecords")

    forward_rounds, dummy_forward_calls = _task86_distributed_teacher_rounds(
        len(records), microbatch_size
    )
    if device is None:
        device = next(model.parameters()).device
    else:
        device = torch.device(device)
    score_rows: list[list[float]] = []
    elapsed = 0.0
    padded_tokens = 0
    attended_tokens = 0
    forward_calls = 0

    for round_index in range(forward_rounds):
        start = round_index * microbatch_size
        chunk = records[start : start + microbatch_size]
        if chunk:
            packed = pack_turnwise_records(
                chunk,
                pad_token_id=int(pad_token_id),
                prompt_field="teacher_prompt_token_ids",
            )
            sequences = torch.tensor(packed["sequences"], dtype=torch.long, device=device)
            attention_mask = torch.tensor(
                packed["attention_mask"], dtype=torch.long, device=device
            )
            num_actions = int(packed["response_length"])
            lengths = packed["response_lengths"]
            padded_tokens += int(sequences.numel())
            attended_tokens += int(attention_mask.sum().item())
        else:
            # A rank with fewer real chunks still enters every FSDP forward
            # collective. This short, all-valid placeholder is never scored or
            # attached to a TurnRecord.
            sequences = torch.tensor(
                [[int(pad_token_id), int(pad_token_id)]],
                dtype=torch.long,
                device=device,
            )
            attention_mask = torch.ones_like(sequences)
            num_actions = 1
            lengths = []
            padded_tokens += int(sequences.numel())
            attended_tokens += int(attention_mask.sum().item())

        output, call_elapsed = _task86_teacher_forward(
            model,
            sequences,
            num_actions,
            attention_mask=attention_mask,
            temperature=temperature,
        )
        elapsed += call_elapsed
        forward_calls += 1
        if output.ndim != 2 or output.shape != (sequences.shape[0], num_actions):
            raise RuntimeError(
                "Teacher forward scores do not match the locally padded Action target batch"
            )
        if chunk:
            cpu_output = output.detach().to(device="cpu", dtype=torch.float32)
            for row_index, response_length in enumerate(lengths):
                score_rows.append(
                    cpu_output[row_index, : int(response_length)].tolist()
                )
        del output, sequences, attention_mask
        if chunk:
            del packed, cpu_output

    if len(score_rows) != len(records):
        raise RuntimeError(
            f"Teacher score rows lost TurnRecord order/count: {len(score_rows)} != {len(records)}"
        )
    max_action_length = max(action_lengths)
    scores = torch.zeros(
        (len(records), max_action_length), dtype=torch.float32, device=device
    )
    for row_index, values in enumerate(score_rows):
        scores[row_index, : len(values)] = torch.tensor(
            values, dtype=torch.float32, device=device
        )
    diagnostics = {
        "turn_count": len(records),
        "forward_calls": forward_calls,
        "real_forward_calls": forward_calls - dummy_forward_calls,
        "dummy_forward_calls": dummy_forward_calls,
        "microbatch_size": microbatch_size,
        "max_prompt_length": max(prompt_lengths),
        "max_action_length": max_action_length,
        "padding_ratio": (
            0.0
            if padded_tokens == 0
            else 1.0 - attended_tokens / padded_tokens
        ),
    }
    return scores, elapsed, diagnostics


def _task86_cuda_memory_snapshot(device: Any) -> dict[str, int] | None:
    import torch

    if getattr(device, "type", None) != "cuda" or not torch.cuda.is_available():
        return None
    torch.cuda.synchronize(device)
    return {
        "allocated_bytes": int(torch.cuda.memory_allocated(device)),
        "reserved_bytes": int(torch.cuda.memory_reserved(device)),
        "peak_allocated_bytes": int(torch.cuda.max_memory_allocated(device)),
        "peak_reserved_bytes": int(torch.cuda.max_memory_reserved(device)),
    }


def _task86_teacher_then_student_forward(
    model: Any,
    episodes: Sequence[Mapping[str, Any]],
    student_sequences: Any,
    student_attention_mask: Any,
    num_actions: int,
    *,
    pad_token_id: int,
    temperature: float,
    terminal_rlsd_enabled: bool,
    teacher_microbatch_size: int = 1,
) -> tuple[Any, Any, Any, float, dict[str, Any]]:
    """Production Worker forward order: no-grad Teacher, then graph Student."""

    import torch

    device = student_sequences.device
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(device)
    teacher_before = _task86_cuda_memory_snapshot(device)
    teacher_log_probs = None
    teacher_forward_time = 0.0
    teacher_diagnostics: dict[str, Any] = {
        "turn_count": 0,
        "forward_calls": 0,
        "dummy_forward_calls": 0,
        "microbatch_size": teacher_microbatch_size,
        "max_prompt_length": 0,
        "max_action_length": 0,
        "padding_ratio": 0.0,
    }
    if terminal_rlsd_enabled:
        teacher_log_probs, teacher_forward_time, teacher_diagnostics = (
            _task86_teacher_forward_chunked(
                model,
                episodes,
                pad_token_id=pad_token_id,
                temperature=temperature,
                microbatch_size=teacher_microbatch_size,
                device=device,
            )
        )
    teacher_after = _task86_cuda_memory_snapshot(device)

    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(device)
    student_before = _task86_cuda_memory_snapshot(device)
    with torch.autocast(
        dtype=torch.bfloat16,
        device_type=device.type,
        enabled=device.type in {"cpu", "cuda"},
    ):
        student_log_probs, student_output = model(
            student_sequences,
            num_actions,
            attention_mask=student_attention_mask,
            temperature=temperature,
            return_output=True,
            compute_entropy=True,
        )
    student_after = _task86_cuda_memory_snapshot(device)
    if student_log_probs.shape != (student_sequences.shape[0], num_actions):
        raise RuntimeError(
            "actual Task86 Student forward returned scores outside the sampled Action target matrix"
        )
    diagnostics = {
        "teacher": {"before": teacher_before, "after": teacher_after, **teacher_diagnostics},
        "student": {
            "before": student_before,
            "after": student_after,
            "turn_count": int(student_sequences.shape[0]),
            "max_prompt_length": int(student_sequences.shape[1] - num_actions),
            "padding_ratio": 0.0
            if student_sequences.numel() == 0
            else 1.0 - float(student_attention_mask.sum().item()) / student_sequences.numel(),
        },
    }
    return student_log_probs, student_output, teacher_log_probs, teacher_forward_time, diagnostics


def _task86_distributed_student_rounds(
    local_turn_count: int, microbatch_size: int, *, device: Any
) -> tuple[int, int]:
    """Ensure every distributed policy rank enters the same forward/backward rounds."""

    import torch

    if type(local_turn_count) is not int or local_turn_count < 0:
        raise ValueError("local Student TurnRecord count must be a non-negative integer")
    if type(microbatch_size) is not int or microbatch_size < 1:
        raise ValueError("Student backward microbatch size must be a positive integer")
    local_rounds = (local_turn_count + microbatch_size - 1) // microbatch_size
    if torch.distributed.is_available() and torch.distributed.is_initialized():
        backend = str(torch.distributed.get_backend()).lower()
        collective_device = (
            torch.device(device)
            if "nccl" in backend
            else torch.device("cpu")
        )
        rounds = torch.tensor([local_rounds], dtype=torch.int64, device=collective_device)
        torch.distributed.all_reduce(rounds, op=torch.distributed.ReduceOp.MAX)
        global_rounds = int(rounds.item())
        if global_rounds < 1:
            raise RuntimeError("all policy ranks have an empty Student TurnRecord batch")
        return global_rounds, max(0, global_rounds - local_rounds)
    if local_turn_count < 1:
        raise ValueError("Student forward/backward requires at least one local TurnRecord")
    return local_rounds, 0


def _task86_aligned_action_entropy(
    output: Any,
    sequences: Any,
    num_actions: int,
    *,
    action_mask: Any,
    entropy_fn: Callable[..., Any],
) -> tuple[Any | None, dict[str, Any]]:
    """Return exact full-vocabulary entropy for the sampled Action positions.

    SkyRL's sequence-parallel Actor returns ``output["logits"]`` as the local
    sequence shard, while its ``output["entropy"]`` path gathers per-position
    entropy back to the original padded sequence.  Prefer that already aligned
    metric.  Recompute from logits only when they cover the complete input
    sequence; never crop or pad a partial shard to match the Action mask.
    Entropy is diagnostic-only and does not participate in the Actor objective.
    """

    import torch

    if sequences.ndim != 2:
        raise ValueError("Student sequences must have batch and sequence dimensions")
    if type(num_actions) is not int or num_actions < 1:
        raise ValueError("Student Action token count must be a positive integer")
    expected_shape = (int(sequences.shape[0]), num_actions)
    if tuple(action_mask.shape) != expected_shape:
        raise ValueError("Student Action mask shape differs from the exact sequence/target span")
    action_start = int(sequences.shape[1]) - num_actions - 1
    if action_start < 0:
        raise ValueError("Student Action target span exceeds its full input sequence")

    def field(name: str) -> Any | None:
        if isinstance(output, Mapping):
            return output.get(name)
        try:
            return output[name]
        except (KeyError, IndexError, TypeError, AttributeError):
            return getattr(output, name, None)

    output_entropy = field("entropy")
    if torch.is_tensor(output_entropy) and tuple(output_entropy.shape) == tuple(sequences.shape):
        action_entropy = output_entropy[:, action_start:-1].detach()
        source = "model_gathered_full_sequence_entropy"
    else:
        logits = field("logits")
        if (
            torch.is_tensor(logits)
            and logits.ndim == 3
            and int(logits.shape[0]) == expected_shape[0]
            and int(logits.shape[1]) == int(sequences.shape[1])
        ):
            action_logits = logits[:, action_start:-1, :]
            action_entropy = entropy_fn(action_logits, requires_grad=False).detach()
            del action_logits
            source = "full_sequence_logits"
        else:
            if torch.is_tensor(output_entropy):
                reason = (
                    "returned_entropy_not_full_sequence:"
                    f"shape={tuple(output_entropy.shape)},expected={tuple(sequences.shape)}"
                )
            elif torch.is_tensor(logits):
                reason = (
                    "actor_logits_not_full_sequence:"
                    f"shape={tuple(logits.shape)},expected_batch_sequence="
                    f"{(expected_shape[0], int(sequences.shape[1]))}"
                )
            else:
                reason = "actor_output_has_no_entropy_or_logits_tensor"
            return None, {"status": "UNAVAILABLE", "source": None, "reason": reason}

    if tuple(action_entropy.shape) != expected_shape:
        actual_shape = tuple(action_entropy.shape)
        return None, {
            "status": "UNAVAILABLE",
            "source": source,
            "reason": f"aligned_action_entropy_shape_mismatch:{actual_shape}!={expected_shape}",
        }
    return action_entropy, {"status": "AVAILABLE", "source": source, "reason": None}


def _task86_student_status_metrics(student_result: Mapping[str, Any]) -> dict[str, float]:
    """Build numeric tracker metrics without serializing unavailable entropy as zero/None."""

    available = student_result.get("entropy_metric_available") is True
    metrics = {
        "task86/policy_entropy_available": 1.0 if available else 0.0,
        "task86/policy_entropy_unavailable_chunks": float(
            student_result.get("entropy_unavailable_chunks", 0)
        ),
    }
    if available:
        value = student_result.get("policy_entropy")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ValueError("available Task86 policy entropy must be a finite numeric metric")
        metrics["policy_entropy"] = float(value)
    return metrics


def _task86_student_chunked_backward(
    model: Any,
    episodes: Sequence[Mapping[str, Any]],
    *,
    actor_loss_fn: Any,
    old_log_probs: Any,
    advantages: Any,
    loss_mask: Any,
    teacher_log_probs: Any | None,
    reference_log_probs: Any | None,
    terminal_rlsd_enabled: bool,
    rlsd_lambda: float,
    rlsd_clip_range: float,
    use_kl_loss: bool,
    use_kl_estimator_k3: bool,
    kl_loss_coef: float,
    loss_reduction: str,
    accumulation_steps: int,
    backward_fn: Callable[[Any], None],
    entropy_fn: Callable[..., Any],
    pad_token_id: int,
    temperature: float,
    microbatch_size: int = 1,
    device: Any | None = None,
    autocast_enabled: bool = True,
    on_chunk: Callable[[Mapping[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Run the production Student objective and backward in locally padded chunks.

    Each chunk's token-mean PolicyLoss is weighted by its share of the complete
    rank-local Action-token count. Episode-mean KL is accumulated by each
    Episode's full Action-token denominator, so chunk boundaries do not change
    either reduction. Raw sampled IDs remain the only model targets.
    """

    import torch
    from terminal_rlsd.task86_turnwise import (
        compute_turnwise_actor_objective,
        pack_turnwise_records,
        validate_episode_turns,
    )

    if loss_reduction != "token_mean":
        raise ValueError("Task86 chunked backward currently preserves token_mean only")
    if type(accumulation_steps) is not int or accumulation_steps < 1:
        raise ValueError("gradient accumulation steps must be a positive integer")
    if type(microbatch_size) is not int or microbatch_size not in (1, 2):
        raise ValueError("Task86 Student backward microbatch size must be 1 or 2")
    if not episodes:
        raise ValueError("Task86 Student backward received no Episodes")

    records: list[tuple[int, Mapping[str, Any]]] = []
    for episode_index, episode in enumerate(episodes):
        validate_episode_turns(episode)
        records.extend((episode_index, turn) for turn in episode["turns"])
    if not records:
        raise ValueError("Task86 Student backward received no TurnRecords")
    row_count = len(records)
    if loss_mask.ndim != 2 or loss_mask.shape[0] != row_count:
        raise ValueError("Student Action mask rows do not match the ordered TurnRecords")
    if old_log_probs.shape != loss_mask.shape or advantages.shape != loss_mask.shape:
        raise ValueError("old-policy scores, Turn advantages, and Action masks must align")
    if terminal_rlsd_enabled:
        if teacher_log_probs is None or teacher_log_probs.shape != loss_mask.shape:
            raise ValueError("RLSD Teacher scores must align with every sampled Action token")
    elif teacher_log_probs is not None:
        raise ValueError("Teacher scores were supplied to a non-RLSD Task86 condition")
    if use_kl_loss:
        if reference_log_probs is None or reference_log_probs.shape != loss_mask.shape:
            raise ValueError("Reference scores must align with every sampled Action token")
    elif reference_log_probs is not None:
        raise ValueError("Reference scores were supplied while Task86 KL loss is disabled")

    if device is None:
        device = loss_mask.device
    device = torch.device(device)
    if loss_mask.device != device:
        raise ValueError("Student loss tensors and model execution device differ")
    total_action_tokens = int(loss_mask.sum().item())
    if total_action_tokens < 1:
        raise ValueError("Task86 Student batch contains no Action tokens")

    owner_indices = [episode_index for episode_index, _ in records]
    episode_action_tokens = [0] * len(episodes)
    for row_index, episode_index in enumerate(owner_indices):
        episode_action_tokens[episode_index] += int(loss_mask[row_index].sum().item())
    if any(count < 1 for count in episode_action_tokens):
        raise ValueError("every rank-local Episode must contribute Action tokens")

    local_rounds = (row_count + microbatch_size - 1) // microbatch_size
    forward_rounds, dummy_forward_calls = _task86_distributed_student_rounds(
        row_count, microbatch_size, device=device
    )
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(device)
    memory_before = _task86_cuda_memory_snapshot(device)
    batch_peak_allocated = (
        int(memory_before["allocated_bytes"]) if memory_before is not None else 0
    )
    batch_peak_reserved = (
        int(memory_before["reserved_bytes"]) if memory_before is not None else 0
    )

    total_policy_loss = 0.0
    total_kl_loss = 0.0
    weighted_clip_ratio = 0.0
    weighted_entropy = 0.0
    entropy_action_tokens = 0
    entropy_unavailable_chunks: list[dict[str, Any]] = []
    rlsd_metric_numerators: dict[str, float] = {}
    metric_action_tokens = 0
    padded_tokens = 0
    attended_tokens = 0
    max_prompt_length = 0
    max_action_length = 0
    forward_calls = 0

    for round_index in range(forward_rounds):
        first = round_index * microbatch_size
        chunk_records = records[first : first + microbatch_size]
        if not chunk_records:
            if device.type == "cuda":
                torch.cuda.reset_peak_memory_stats(device)
            dummy_memory_before = _task86_cuda_memory_snapshot(device)
            dummy_sequences = torch.tensor(
                [[int(pad_token_id), int(pad_token_id)]], dtype=torch.long, device=device
            )
            dummy_attention = torch.ones_like(dummy_sequences)
            dummy_scores = None
            dummy_output = None
            dummy_loss = None
            dummy_after_forward = None
            dummy_after_backward = None
            dummy_failure_phase = "forward"
            dummy_event: dict[str, Any] = {
                "chunk_index": round_index,
                "dummy": True,
                "status": "INCOMPLETE",
                "turn_count": 0,
                "memory": {"before_forward": dummy_memory_before},
            }
            try:
                with torch.autocast(
                    dtype=torch.bfloat16,
                    device_type=device.type,
                    enabled=autocast_enabled and device.type in {"cpu", "cuda"},
                ):
                    dummy_scores, dummy_output = model(
                        dummy_sequences,
                        1,
                        attention_mask=dummy_attention,
                        temperature=temperature,
                        return_output=True,
                        compute_entropy=True,
                    )
                dummy_after_forward = _task86_cuda_memory_snapshot(device)
                dummy_loss = dummy_scores.sum() * 0.0 / accumulation_steps
                dummy_failure_phase = "backward"
                backward_fn(dummy_loss)
                dummy_after_backward = _task86_cuda_memory_snapshot(device)
                dummy_event["status"] = "SUCCESS"
                forward_calls += 1
            except Exception as exc:
                dummy_event.update(
                    {
                        "status": "FAILED",
                        "failure_phase": dummy_failure_phase,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                    }
                )
                raise
            finally:
                del dummy_loss, dummy_scores, dummy_output, dummy_sequences, dummy_attention
                try:
                    dummy_after_release = _task86_cuda_memory_snapshot(device)
                except Exception as exc:
                    dummy_after_release = None
                    dummy_event["diagnostic_error"] = (
                        f"{type(exc).__name__}:{exc}"
                    )
                dummy_event["memory"].update(
                    {
                        "after_forward": dummy_after_forward,
                        "after_backward": dummy_after_backward,
                        "after_release": dummy_after_release,
                    }
                )
                for snapshot in (
                    dummy_memory_before,
                    dummy_after_forward,
                    dummy_after_backward,
                    dummy_after_release,
                ):
                    if snapshot is not None:
                        batch_peak_allocated = max(
                            batch_peak_allocated,
                            int(snapshot["peak_allocated_bytes"]),
                        )
                        batch_peak_reserved = max(
                            batch_peak_reserved,
                            int(snapshot["peak_reserved_bytes"]),
                        )
                if on_chunk is not None:
                    try:
                        on_chunk(dummy_event)
                    except Exception:
                        if dummy_event["status"] != "FAILED":
                            raise
            continue

        if device.type == "cuda":
            torch.cuda.reset_peak_memory_stats(device)
        chunk_memory_before = _task86_cuda_memory_snapshot(device)
        packed = pack_turnwise_records(
            chunk_records,
            pad_token_id=int(pad_token_id),
            prompt_field="sampling_prompt_token_ids",
        )
        sequences = torch.tensor(packed["sequences"], dtype=torch.long, device=device)
        attention_mask = torch.tensor(packed["attention_mask"], dtype=torch.long, device=device)
        chunk_mask = torch.tensor(packed["loss_mask"], dtype=loss_mask.dtype, device=device)
        num_actions = int(packed["response_length"])
        row_indices = list(range(first, first + len(chunk_records)))
        index_tensor = torch.tensor(row_indices, dtype=torch.long, device=device)
        old_chunk = old_log_probs.index_select(0, index_tensor)[:, :num_actions]
        advantage_chunk = advantages.index_select(0, index_tensor)[:, :num_actions]
        selected_full_mask = loss_mask.index_select(0, index_tensor)[:, :num_actions]
        if not torch.equal(chunk_mask, selected_full_mask):
            raise RuntimeError("local Student repadding changed an Action mask or target position")
        teacher_chunk = (
            teacher_log_probs.index_select(0, index_tensor)[:, :num_actions]
            if terminal_rlsd_enabled
            else None
        )
        reference_chunk = (
            reference_log_probs.index_select(0, index_tensor)[:, :num_actions]
            if use_kl_loss
            else None
        )
        chunk_owners = [episode_index for episode_index, _ in chunk_records]
        active_tokens = int(chunk_mask.sum().item())
        if active_tokens < 1:
            raise ValueError("a real Student microbatch contains no Action targets")

        chunk_loss = None
        objective = None
        student_scores = None
        output = None
        kl_component = None
        policy_component = None
        difference = None
        token_kl = None
        row_sum = None
        chunk_entropy = None
        action_entropy = None
        chunk_memory_after_forward = None
        chunk_memory_after_backward = None
        failure_phase = "forward"
        chunk_event: dict[str, Any] = {
            "chunk_index": round_index,
            "dummy": False,
            "status": "INCOMPLETE",
            "turn_count": len(chunk_records),
            "max_prompt_length": max(
                len(turn["sampling_prompt_token_ids"]) for _, turn in chunk_records
            ),
            "max_action_length": max(len(turn["sampled_action_token_ids"]) for _, turn in chunk_records),
            "active_action_tokens": active_tokens,
            "padded_sequence_tokens": int(sequences.numel()),
            "attended_sequence_tokens": int(attention_mask.sum().item()),
            "padding_ratio": 1.0 - float(attention_mask.sum().item()) / max(1, sequences.numel()),
            "memory": {"before_forward": chunk_memory_before},
        }
        try:
            with torch.autocast(
                dtype=torch.bfloat16,
                device_type=device.type,
                enabled=autocast_enabled and device.type in {"cpu", "cuda"},
            ):
                student_scores, output = model(
                    sequences,
                    num_actions,
                    attention_mask=attention_mask,
                    temperature=temperature,
                    return_output=True,
                    compute_entropy=True,
                )
            chunk_memory_after_forward = _task86_cuda_memory_snapshot(device)
            failure_phase = "objective"
            if student_scores.shape != chunk_mask.shape:
                raise RuntimeError("chunked Student scores do not align with sampled Action IDs")
            objective = compute_turnwise_actor_objective(
                actor_loss_fn=actor_loss_fn,
                student_log_probs=student_scores,
                old_log_probs=old_chunk,
                advantages=advantage_chunk,
                loss_mask=chunk_mask,
                episode_indices=chunk_owners,
                episode_count=len(episodes),
                teacher_log_probs=teacher_chunk,
                terminal_rlsd_enabled=terminal_rlsd_enabled,
                rlsd_lambda=rlsd_lambda,
                rlsd_clip_range=rlsd_clip_range,
                use_kl_loss=False,
            )
            policy_component = objective["policy_loss"] * (
                active_tokens / total_action_tokens
            )
            kl_component = student_scores.new_zeros(())
            if use_kl_loss:
                difference = student_scores - reference_chunk
                if use_kl_estimator_k3:
                    token_kl = torch.exp(-difference) - 1.0 + difference
                else:
                    token_kl = difference
                for row_index, episode_index in enumerate(chunk_owners):
                    row_sum = (token_kl[row_index] * chunk_mask[row_index]).sum()
                    kl_component = kl_component + (
                        row_sum / episode_action_tokens[episode_index] / len(episodes)
                    )
            chunk_loss = (
                policy_component + kl_component * kl_loss_coef
            ) / accumulation_steps

            action_entropy, entropy_diagnostic = _task86_aligned_action_entropy(
                output,
                sequences,
                num_actions,
                action_mask=chunk_mask,
                entropy_fn=entropy_fn,
            )
            chunk_event["entropy_metric"] = {
                **entropy_diagnostic,
                "action_token_count": active_tokens if action_entropy is not None else 0,
            }
            if action_entropy is None:
                entropy_unavailable_chunks.append(
                    {
                        "chunk_index": round_index,
                        "reason": entropy_diagnostic["reason"],
                    }
                )
            else:
                chunk_entropy = (action_entropy * chunk_mask).sum() / active_tokens
            del output

            total_policy_loss += float(objective["policy_loss"].detach().item()) * (
                active_tokens / total_action_tokens
            )
            total_kl_loss += float(kl_component.detach().item())
            weighted_clip_ratio += float(objective["clip_ratio"]) * active_tokens
            if chunk_entropy is not None:
                weighted_entropy += float(chunk_entropy.detach().item()) * active_tokens
                entropy_action_tokens += active_tokens
            for key, value in objective["rlsd_metrics"].items():
                if key != "action_token_ratio":
                    rlsd_metric_numerators[key] = (
                        rlsd_metric_numerators.get(key, 0.0)
                        + float(value) * active_tokens
                    )
            metric_action_tokens += active_tokens
            padded_tokens += int(sequences.numel())
            attended_tokens += int(attention_mask.sum().item())
            max_prompt_length = max(
                max_prompt_length,
                max(len(turn["sampling_prompt_token_ids"]) for _, turn in chunk_records),
            )
            max_action_length = max(max_action_length, max(packed["response_lengths"]))
            forward_calls += 1

            failure_phase = "backward"
            backward_fn(chunk_loss)
            chunk_memory_after_backward = _task86_cuda_memory_snapshot(device)
            chunk_event["status"] = "SUCCESS"
        except Exception as exc:
            chunk_event.update(
                {
                    "status": "FAILED",
                    "failure_phase": failure_phase,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                }
            )
            raise
        finally:
            # No graph/output/logit from this chunk may survive into the next
            # Student forward. Backward has already consumed this chunk graph.
            chunk_loss = None
            objective = None
            student_scores = None
            output = None
            old_chunk = None
            advantage_chunk = None
            selected_full_mask = None
            teacher_chunk = None
            reference_chunk = None
            kl_component = None
            policy_component = None
            difference = None
            token_kl = None
            row_sum = None
            chunk_entropy = None
            action_entropy = None
            sequences = None
            attention_mask = None
            chunk_mask = None
            packed = None
            index_tensor = None
            try:
                chunk_memory_after_release = _task86_cuda_memory_snapshot(device)
            except Exception as exc:
                chunk_memory_after_release = None
                chunk_event["diagnostic_error"] = f"{type(exc).__name__}:{exc}"
            chunk_event["memory"].update(
                {
                    "after_forward": chunk_memory_after_forward,
                    "after_backward": chunk_memory_after_backward,
                    "after_release": chunk_memory_after_release,
                }
            )
            for snapshot in (
                chunk_memory_before,
                chunk_memory_after_forward,
                chunk_memory_after_backward,
                chunk_memory_after_release,
            ):
                if snapshot is not None:
                    batch_peak_allocated = max(
                        batch_peak_allocated,
                        int(snapshot["peak_allocated_bytes"]),
                    )
                    batch_peak_reserved = max(
                        batch_peak_reserved,
                        int(snapshot["peak_reserved_bytes"]),
                    )
            if on_chunk is not None:
                try:
                    on_chunk(chunk_event)
                except Exception:
                    if chunk_event["status"] != "FAILED":
                        raise

    if device.type == "cuda":
        torch.cuda.synchronize(device)
    memory_after = _task86_cuda_memory_snapshot(device)
    if memory_after is not None:
        memory_after["peak_allocated_bytes"] = batch_peak_allocated
        memory_after["peak_reserved_bytes"] = batch_peak_reserved
    rlsd_metrics = {
        key: value / max(1, metric_action_tokens)
        for key, value in rlsd_metric_numerators.items()
    }
    if terminal_rlsd_enabled:
        rlsd_metrics["action_token_ratio"] = total_action_tokens / max(
            1, row_count * int(loss_mask.shape[1])
        )
    entropy_metric_available = (
        not entropy_unavailable_chunks and entropy_action_tokens == total_action_tokens
    )
    return {
        "policy_loss": total_policy_loss,
        "kl_loss": total_kl_loss,
        "clip_ratio": weighted_clip_ratio / total_action_tokens,
        "policy_entropy": (
            weighted_entropy / total_action_tokens if entropy_metric_available else None
        ),
        "entropy_metric_available": entropy_metric_available,
        "entropy_unavailable_chunks": len(entropy_unavailable_chunks),
        "entropy_unavailable_reasons": entropy_unavailable_chunks,
        "rlsd_metrics": rlsd_metrics,
        "diagnostics": {
            "before": memory_before,
            "after": memory_after,
            "turn_count": row_count,
            "forward_calls": forward_calls,
            "dummy_forward_calls": dummy_forward_calls,
            "local_chunk_count": local_rounds,
            "global_chunk_count": forward_rounds,
            "microbatch_size": microbatch_size,
            "max_prompt_length": max_prompt_length,
            "max_action_length": max_action_length,
            "padding_ratio": (
                0.0 if padded_tokens == 0 else 1.0 - attended_tokens / padded_tokens
            ),
        },
    }


def _task159_run_guarded_training_step(worker, step_fn, *args, **kwargs):
    """Run one production worker step under the frozen smoke instrumentation.

    Task86 uses a custom sampled-turn Actor path, so its override must pass
    through this exact wrapper just like the pinned SkyRL training path.  The
    guard is installed before the callback can reach ``optimizer_step``.
    """

    if worker._task159_p2_budget() is None:
        return step_fn(*args, **kwargs)
    state = worker._task159_p2_optimizer_step_guard()
    state["training_microbatches"] += 1
    register_hook = getattr(worker.model, "register_forward_pre_hook", None)
    if not callable(register_hook):
        raise RuntimeError("Task159-P2 cannot instrument the actual policy model forward")

    def count_no_grad_model_forward(_module, _inputs):
        import torch

        if not torch.is_grad_enabled():
            state["teacher_no_grad_forwards"] += 1

    hook = register_hook(count_no_grad_model_forward)
    try:
        return step_fn(*args, **kwargs)
    finally:
        hook.remove()


def _task159_record_task86_teacher_progress(
    state: dict[str, Any], diagnostics: Mapping[str, Any]
) -> None:
    """Record one completed logical scoring batch and its real/dummy calls."""

    forward_calls = diagnostics.get("forward_calls")
    real_forward_calls = diagnostics.get("real_forward_calls")
    dummy_forward_calls = diagnostics.get("dummy_forward_calls")
    turn_count = diagnostics.get("turn_count")
    values = (forward_calls, real_forward_calls, dummy_forward_calls, turn_count)
    if any(type(value) is not int or value < 0 for value in values):
        raise ValueError("Task160 Teacher diagnostics must contain non-negative integer counts")
    if (
        turn_count < 1
        or real_forward_calls < 1
        or forward_calls != real_forward_calls + dummy_forward_calls
    ):
        raise RuntimeError("Task160 Teacher diagnostics do not prove a completed real scoring batch")
    state["teacher_scored_training_microbatches"] += 1
    state["teacher_real_forward_calls"] += real_forward_calls
    state["teacher_dummy_forward_calls"] += dummy_forward_calls


def _task159_run_task86_turnwise_training_step(
    worker, experience, global_step, local_step, accumulation_steps
):
    """Production Task86 dispatch, including its one-update smoke guard."""

    return _task159_run_guarded_training_step(
        worker,
        worker._task86_turnwise_training_step,
        experience,
        global_step,
        local_step,
        accumulation_steps,
    )


def _task159_install_optimizer_step_guard(worker):
    """Install the real rank-local optimizer guard exactly once per worker."""

    budget = worker._task159_p2_budget()
    if budget is None:
        return None
    existing = getattr(worker, "_task159_p2_optimizer_guard_state", None)
    if existing is not None:
        return existing

    from terminal_rlsd.task159_smoke import ExactOptimizerStepGuard

    import torch

    rank = torch.distributed.get_rank() if torch.distributed.is_initialized() else 0
    event_root = Path(str(worker.cfg.trainer.terminal_rlsd.evidence_dir)) / "optimizer_step_events"
    event_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    original = worker.strategy.optimizer_step
    maximum = int(budget["max_optimizer_steps_per_policy_rank"])
    state = {
        "rank": int(rank),
        "event_root": event_root,
        "training_microbatches": 0,
        "teacher_no_grad_forwards": 0,
        "teacher_scored_training_microbatches": 0,
        "teacher_real_forward_calls": 0,
        "teacher_dummy_forward_calls": 0,
    }
    run_id = str(budget["run_id"])
    execution_commit = str(worker.cfg.task86.execution_commit)

    def write_event(attempt: int, status: str, *, error_type: str | None = None) -> None:
        destination = event_root / f"rank_{rank:02d}_attempt_{attempt:02d}_{status.lower()}.json"
        schema = (
            "task39_ac_optimizer_step_event_v1"
            if budget.get("schema") == "task39_ac_training_budget_v1"
            else "task159_p2_optimizer_step_event_v1"
        )
        payload = {
            "schema": schema,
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
    worker.strategy.optimizer_step = guard
    worker._task159_p2_optimizer_guard_state = state
    worker._task159_p2_optimizer_guard = guard
    return state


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
            initial_sampling_prompt_ids: list[int] = []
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
                if self.task86_config:
                    from terminal_rlsd.task86_turnwise import generation_prompt_token_ids

                    initial_sampling_prompt_ids = generation_prompt_token_ids(self.tokenizer, chat_history)
                    initial_prompt_length = len(initial_sampling_prompt_ids)
                else:
                    initial_prompt_length = len(input_ids)

                while not done and (
                    not self.task86_config or len(turn_records) < int(self.max_turns)
                ):
                    sampling_prompt_messages = copy.deepcopy(chat_history)
                    sampling_prompt_ids = None
                    if self.task86_config:
                        from terminal_rlsd.task86_turnwise import generation_prompt_token_ids

                        # This is exactly the tokenization performed by the
                        # pinned BaseVLLMInferenceEngine. Pass these IDs to
                        # vLLM directly and retain them for the later Actor
                        # forward; never reconstruct this prompt from action
                        # text after TermiGen has normalized it.
                        sampling_prompt_ids = generation_prompt_token_ids(
                            self.tokenizer, sampling_prompt_messages
                        )
                        if len(sampling_prompt_ids) > max_input_length:
                            stop_reason = "length"
                            break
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
                    if self.task86_config:
                        engine_input = InferenceEngineInput(
                            prompt_token_ids=[sampling_prompt_ids],
                            trajectory_ids=[trajectory_id],
                            sampling_params=request_params,
                        )
                    elif self.use_conversation_multi_turn:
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
                    turn_stop_reason = engine_output["stop_reasons"][0]
                    stop_reason = turn_stop_reason
                    sampled_ids_for_turn = None
                    if self.task86_config:
                        response_token_ids = engine_output.get("response_token_ids")
                        if not isinstance(response_token_ids, list) or len(response_token_ids) != 1:
                            raise RuntimeError("Task86 VLLM call did not return one original sampled-token sequence")
                        sampled = response_token_ids[0]
                        if not isinstance(sampled, list) or not sampled:
                            raise RuntimeError("Task86 VLLM call returned empty original sampled-token IDs")
                        if any(isinstance(value, bool) or not isinstance(value, int) for value in sampled):
                            raise TypeError("Task86 original sampled-token IDs must be integers")
                        sampled_ids_for_turn = list(sampled)
                        sampled_action_token_ids.append(sampled_ids_for_turn)
                    completion_text_binding = None
                    if self.task86_config:
                        binding_schema = self.task86_config.get("token_text_binding_schema")
                        if self.env_executor is not None:
                            loop = asyncio.get_running_loop()
                            step_call = partial(
                                _task86_step_after_token_binding,
                                env.step,
                                engine_output,
                                expected_parser_text=generated_action,
                                request_prompt_token_ids=sampling_prompt_ids,
                                request_sampling_params=request_params,
                                tokenizer=self.tokenizer,
                                token_text_binding_schema=binding_schema,
                            )
                            completion_text_binding, env_step_output = await loop.run_in_executor(
                                self.env_executor, step_call
                            )
                        else:
                            completion_text_binding, env_step_output = _task86_step_after_token_binding(
                                env.step,
                                engine_output,
                                expected_parser_text=generated_action,
                                request_prompt_token_ids=sampling_prompt_ids,
                                request_sampling_params=request_params,
                                tokenizer=self.tokenizer,
                                token_text_binding_schema=binding_schema,
                            )
                    elif self.env_executor is not None:
                        loop = asyncio.get_running_loop()
                        env_step_output = await loop.run_in_executor(self.env_executor, env.step, generated_action)
                    else:
                        env_step_output = env.step(generated_action)
                    new_obs = env_step_output["observations"]
                    reward = float(env_step_output["reward"])
                    done = bool(env_step_output["done"])
                    output = env_step_output.get("postprocessed_action") or generated_action
                    if self.task86_config:
                        from terminal_rlsd.task86_turnwise import (
                            make_turn_record,
                            validate_turn_sampling_binding,
                            VLLM_SAMPLED_TOKEN_SOURCE,
                            VLLM_SAMPLED_TOKEN_SOURCE_V2,
                        )

                        environment_turn = getattr(env, "turn_records", [])
                        environment_turn = environment_turn[-1] if environment_turn else {}
                        turn_record = make_turn_record(
                            episode_id=trajectory_id,
                            task_id=task_id,
                            turn_index=len(turn_records),
                            sampling_prompt_messages=sampling_prompt_messages,
                            sampling_prompt_token_ids=sampling_prompt_ids,
                            sampled_action_token_ids=sampled_ids_for_turn,
                            sampled_token_source=(
                                VLLM_SAMPLED_TOKEN_SOURCE_V2
                                if completion_text_binding is not None
                                else VLLM_SAMPLED_TOKEN_SOURCE
                            ),
                            generated_action=str(generated_action),
                            environment_action=(
                                None if output == generated_action else str(output)
                            ),
                            observations=[dict(message) for message in new_obs],
                            stop_reason=str(turn_stop_reason),
                            step_reward=float(env_step_output["reward"]),
                            returncode=(
                                env_step_output.get("metadata", {}).get("returncode")
                                if isinstance(env_step_output.get("metadata"), Mapping)
                                else None
                            ),
                            timed_out=bool(environment_turn.get("timed_out", False)),
                            completion_text_binding=completion_text_binding,
                        )
                        validate_turn_sampling_binding(
                            turn_record,
                            request_prompt_token_ids=sampling_prompt_ids,
                            engine_response_token_ids=sampled_ids_for_turn,
                        )
                        turn_record["sampling_seed"] = (
                            rollout_sampling_seeds[-1] if rollout_sampling_seeds else None
                        )
                        turn_records.append(turn_record)
                    else:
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
                if len(sampled_action_token_ids) != len(turn_records):
                    raise RuntimeError("Task86 sampled token sequence count differs from executed environment actions")
                from terminal_rlsd.task86_turnwise import validate_episode_turns

                episode_for_validation = {
                    "rollout_id": trajectory_id,
                    "task_id": task_id,
                    "turns": turn_records,
                }
                validate_episode_turns(episode_for_validation)
                # SkyRL's GRPO table remains one row per Episode. Response
                # length creates its active response_mask; this placeholder's
                # zero loss_mask keeps it out of Actor loss. The custom Task86
                # worker scores only TurnRecord action masks.
                sentinel_id = getattr(self.tokenizer, "eos_token_id", None)
                if isinstance(sentinel_id, bool) or not isinstance(sentinel_id, int):
                    raise RuntimeError("Task86 requires the frozen tokenizer EOS ID for the Episode sentinel")
                from terminal_rlsd.task86_turnwise import make_episode_reward_carrier

                episode_carrier = make_episode_reward_carrier(sentinel_id)
                response_ids = episode_carrier["response_ids"]
                loss_mask = episode_carrier["loss_mask"]
                sampled_action_token_id_sha256 = [
                    turn["sampled_action_token_ids_sha256"] for turn in turn_records
                ]
                sampled_action_token_counts = [
                    len(turn["sampled_action_token_ids"]) for turn in turn_records
                ]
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
                "initial_sampling_prompt_token_ids": initial_sampling_prompt_ids,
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
                "turn_representation_schema": (
                    "task86_sampled_turn_v1" if self.task86_config else None
                ),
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
            turn_representation_schema = None
            if self.task86_config:
                turn_representation_schema = str(
                    self.task86_config.get("turn_representation_schema", "")
                )
                if not turn_representation_schema:
                    raise ValueError("Task86 generator requires a configured turn representation schema")
                if any(
                    not isinstance(row, Mapping)
                    or row.get("turn_representation_schema") != turn_representation_schema
                    for row in rows
                ):
                    raise ValueError("Task86 Episode rows do not share the configured turn representation schema")
            if self.turn_credit_condition in ("hindsight", "hierarchical"):
                if self.lifecycle_manager is None:
                    raise RuntimeError("hindsight-based arm requires a sequential lifecycle manager")
                await self.lifecycle_manager.score_hindsight_rows(rows)
            generator_output = {
                "prompt_token_ids": [
                    row["initial_sampling_prompt_token_ids"]
                    if self.task86_config
                    else _ids(self.tokenizer.apply_chat_template(prompt, add_generation_prompt=True, tokenize=True))
                    for row, prompt in zip(rows, prompts)
                ],
                "response_ids": [row["response_ids"] for row in rows],
                "rewards": [float(row.get("reward", 0.0)) for row in rows],
                "loss_masks": [row["loss_mask"] for row in rows],
                "stop_reasons": [row["stop_reason"] for row in rows],
                "turn_metadata": rows,
                "rollout_metrics": None,
            }
            if self.task86_config:
                generator_output["turn_representation_schema"] = turn_representation_schema
            return generator_output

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
        task86_cfg = self.cfg.get("task86")
        task86_turnwise = task86_cfg is not None
        if task86_turnwise:
            from terminal_rlsd.task86_turnwise import TURN_RECORD_SCHEMA

            expected_schema = str(task86_cfg.get("turn_representation_schema", ""))
            if expected_schema != TURN_RECORD_SCHEMA:
                raise RuntimeError(
                    "Task86 requires a versioned turnwise config; the frozen P1 configuration "
                    "must remain unchanged and cannot silently enter this execution path"
                )
            if generator_output.get("turn_representation_schema") != expected_schema:
                raise ValueError("Task86 generator output schema differs from the resolved config")
            episodes = generator_output.get("turn_metadata")
            if not isinstance(episodes, list) or not episodes:
                raise ValueError("Task86 generator output must contain a non-empty Episode metadata list")
            if any(
                not isinstance(episode, Mapping)
                or episode.get("turn_representation_schema") != expected_schema
                for episode in episodes
            ):
                raise ValueError("Task86 Episode metadata schema differs from the resolved config")
            # The pinned batch continues to carry one masked sentinel row per
            # Episode for the frozen GRPO reward/group contract. Privileged
            # teacher inputs are constructed per sampled TurnRecord below.
            training_input = super().convert_to_training_input(
                generator_output, uids, teacher_prompts=None, oracle_guidelines=None
            )
            response_mask = training_input.get("response_mask")
            loss_mask = training_input.get("loss_mask")
            expected_shape = (training_input.batch_size, 1)
            if (
                response_mask is None
                or tuple(response_mask.shape) != expected_shape
                or not bool(response_mask.bool().all())
                or loss_mask is None
                or tuple(loss_mask.shape) != expected_shape
                or bool(loss_mask.bool().any())
            ):
                raise ValueError(
                    "Task86 Episode carrier must be visible to GRPO response_mask and masked from Actor loss_mask"
                )
        else:
            training_input = super().convert_to_training_input(
                generator_output, uids, teacher_prompts=teacher_prompts, oracle_guidelines=oracle_guidelines
            )
        training_input.metadata["turn_metadata"] = generator_output.get("turn_metadata", [])
        training_input.metadata["turn_credit_condition"] = str(self.cfg.turn_credit.condition)
        training_input.metadata["turn_credit_seed"] = int(self.cfg.trainer.seed)
        if task86_turnwise:
            from terminal_rlsd.task86_turnwise import (
                attach_teacher_guideline_context,
                require_production_sampled_token_source,
                validate_episode_turns,
            )

            episodes = training_input.metadata["turn_metadata"]
            if len(episodes) != training_input.batch_size:
                raise ValueError("Task86 Episode metadata count differs from the GRPO batch row count")
            for episode in episodes:
                validate_episode_turns(episode)
            require_production_sampled_token_source(episodes)
            training_input.metadata["turn_representation_schema"] = expected_schema
            training_input.metadata["episode_reward_carrier_schema"] = "task86_episode_reward_carrier_v1"
            training_input.metadata["avg_response_length"] = sum(
                sum(len(turn["sampled_action_token_ids"]) for turn in episode["turns"])
                for episode in episodes
            ) / len(episodes)

            if str(self.cfg.turn_credit.condition) == "hierarchical":
                if oracle_guidelines is None or len(oracle_guidelines) != len(episodes):
                    raise ValueError("Task86 hierarchical arm requires one frozen TRAIN guideline per Episode")
                from terminal_rlsd.alignment import ORACLE_GUIDELINE_PREFIX

                for episode, guideline in zip(episodes, oracle_guidelines):
                    # Keep the prompt hash and raw sampled target attached by
                    # the shared production helper.  Hand-building these
                    # fields here previously omitted the prompt hash, causing
                    # the first real turnwise pack to fail closed.
                    attach_teacher_guideline_context(
                        episode,
                        guideline=guideline,
                        tokenizer=self.tokenizer,
                        guideline_prefix=ORACLE_GUIDELINE_PREFIX,
                    )
            return training_input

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
    def _task86_turn_forward_batch(
        episodes,
        *,
        pad_token_id,
        prompt_field="sampling_prompt_token_ids",
        dispatch_multiple=1,
    ):
        import torch
        from skyrl_train.training_batch import TrainingInputBatch
        from terminal_rlsd.task86_turnwise import pack_turnwise_examples

        packed = pack_turnwise_examples(
            episodes,
            pad_token_id=int(pad_token_id),
            prompt_field=prompt_field,
            dispatch_multiple=int(dispatch_multiple),
        )
        batch = TrainingInputBatch(
            {
                "sequences": torch.tensor(packed["sequences"], dtype=torch.long),
                "attention_mask": torch.tensor(packed["attention_mask"], dtype=torch.long),
            }
        )
        batch.metadata = {"response_length": int(packed["response_length"])}
        return batch, packed

    def _task86_group_forward(self, actor_group, turn_batch, *, colocated):
        import ray
        from skyrl_train.distributed.dispatch import concatenate_outputs_after_mesh_dispatch

        if actor_group is None:
            raise RuntimeError("Task86 turn scoring requires the configured SkyRL actor group")
        dp_size = _task86_mesh_dp_size(actor_group, label="score")
        if int(turn_batch.batch_size) % dp_size:
            raise ValueError("Task86 turn score batch was not padded for pinned MeshDispatch")
        if colocated:
            actor_group.backload_to_gpu()
        try:
            refs = actor_group.async_run_ray_method("mesh", "forward", data=turn_batch)
            results = ray.get(refs)
            output = concatenate_outputs_after_mesh_dispatch(actor_group.actor_infos, results)["output"]
            if output.ndim < 1 or output.shape[0] != int(turn_batch.batch_size):
                raise RuntimeError("Task86 score mesh returned a row count inconsistent with dispatched TurnRecords")
            return output
        finally:
            if colocated:
                actor_group.offload_to_cpu()
                ray.get(actor_group.async_run_ray_method("pass_through", "empty_cache"))

    def fwd_logprobs_values_reward(self, training_input):
        task86_cfg = self.cfg.get("task86")
        if task86_cfg is None:
            return super().fwd_logprobs_values_reward(training_input)
        if str(task86_cfg.get("turn_representation_schema", "")) != "task86_sampled_turn_v1":
            raise RuntimeError("Task86 training config is missing the frozen turnwise representation schema")

        # Preserve the pinned critic/reward/value plumbing and its placement
        # rules for the Episode-level GRPO row. These placeholder log-probs
        # are explicitly non-authoritative and are overwritten only after
        # actual Turn-local forwards have completed.
        training_input = super().fwd_logprobs_values_reward(training_input)
        episodes = training_input.metadata.get("turn_metadata") or []
        if len(episodes) != training_input.batch_size:
            raise ValueError("Task86 TurnRecord rows do not match the Episode-level GRPO batch")
        policy_group = self.policy_model
        policy_dp = _task86_mesh_dp_size(policy_group, label="policy score")
        turn_batch, packed = self._task86_turn_forward_batch(
            episodes,
            pad_token_id=self.tokenizer.pad_token_id,
            dispatch_multiple=policy_dp,
        )
        placement = self.cfg.trainer.placement
        student_output = self._task86_group_forward(
            policy_group,
            turn_batch,
            colocated=bool(placement.colocate_all),
        )
        student_rows = student_output[: packed["valid_turn_count"]].detach().cpu().tolist()
        from terminal_rlsd.task86_turnwise import attach_turn_scores

        attach_turn_scores(episodes, student_rows, field="old_action_log_probs")

        reference_rows = None
        if bool(self.cfg.trainer.algorithm.use_kl_loss or self.cfg.trainer.algorithm.use_kl_in_reward):
            if self.ref_model is None:
                raise RuntimeError("Task86 KL contract requires the frozen SkyRL reference model")
            reference_group = self.ref_model
            reference_dp = _task86_mesh_dp_size(reference_group, label="reference score")
            reference_batch, reference_packed = self._task86_turn_forward_batch(
                episodes,
                pad_token_id=self.tokenizer.pad_token_id,
                dispatch_multiple=reference_dp,
            )
            if reference_packed["turn_identity_map"][: reference_packed["valid_turn_count"]] != packed[
                "turn_identity_map"
            ][: packed["valid_turn_count"]]:
                raise RuntimeError("Task86 reference scoring Turn identities differ from Student scoring")
            reference_output = self._task86_group_forward(
                reference_group,
                reference_batch,
                colocated=bool(placement.colocate_all or placement.colocate_policy_ref),
            )
            reference_rows = reference_output[: reference_packed["valid_turn_count"]].detach().cpu().tolist()
            attach_turn_scores(episodes, reference_rows, field="reference_action_log_probs")

        # The sentinel exists only to carry the Episode reward through the
        # pinned GRPO implementation. Fail closed if any downstream consumer
        # attempts to use its model scores.
        import torch

        training_input["action_log_probs"] = torch.zeros_like(training_input["action_log_probs"])
        if training_input.get("base_action_log_probs") is not None:
            training_input["base_action_log_probs"] = torch.zeros_like(
                training_input["base_action_log_probs"]
            )
        training_input.metadata["turnwise_old_policy_rows"] = len(student_rows)
        training_input.metadata["turnwise_reference_rows"] = 0 if reference_rows is None else len(reference_rows)
        training_input.metadata["turnwise_episode_ranges"] = packed["episode_turn_ranges"]
        training_input.metadata["turnwise_score_padding_rows"] = int(packed["padding_row_count"])
        return training_input

    @staticmethod
    def _base_episode_advantages(data) -> list[float]:
        values = []
        for advantage_row, response_mask in zip(data["advantages"], data["response_mask"]):
            positions = response_mask.bool().nonzero(as_tuple=False).flatten()
            values.append(float(advantage_row[positions[0]].item()) if len(positions) else 0.0)
        return values

    def _apply_task86_turn_credit(self, data):
        from collections import defaultdict

        episodes = data.metadata.get("turn_metadata") or []
        if len(episodes) != int(data["advantages"].shape[0]):
            raise ValueError("Task86 turn provenance count does not match Episode-level GRPO rows")
        response_mask = data.get("response_mask")
        if (
            data.metadata.get("episode_reward_carrier_schema")
            != "task86_episode_reward_carrier_v1"
            or response_mask is None
            or response_mask.ndim != 2
            or tuple(response_mask.shape) != (len(episodes), 1)
            or not bool(response_mask.bool().all())
        ):
            raise ValueError(
                "Task86 Episode-level GRPO advantages require one active reward-carrier token per Episode"
            )
        condition = str(data.metadata.get("turn_credit_condition", "baseline"))
        if condition not in {"baseline", "hindsight", "hierarchical"}:
            raise ValueError(f"Task86 does not allow turn-credit condition {condition!r}")
        episode_advantages = self._base_episode_advantages(data)
        all_turns: list[tuple[int, dict[str, Any], float]] = []
        group_rows: dict[str, list[tuple[int, dict[str, Any], float, float]]] = defaultdict(list)
        fallback_count = 0
        invalid_episodes = 0
        for episode_index, (episode, episode_advantage) in enumerate(zip(episodes, episode_advantages)):
            from terminal_rlsd.task86_turnwise import validate_episode_turns

            validate_episode_turns(episode)
            turns = episode["turns"]
            if condition in {"hindsight", "hierarchical"}:
                critic_records = episode.get("critic_records")
                if episode.get("critic_valid") is not True or not isinstance(critic_records, list):
                    fallback_count += len(turns)
                    invalid_episodes += 1
                    for turn in turns:
                        turn["episode_advantage"] = float(episode_advantage)
                        turn["turn_advantage"] = float(episode_advantage)
                        turn["critic_fallback"] = True
                        all_turns.append((episode_index, turn, float(episode_advantage)))
                    continue
                if len(critic_records) != len(turns):
                    raise ValueError("Hindsight output count differs from sampled TurnRecord count")
                for turn_index, (turn, critic) in enumerate(zip(turns, critic_records)):
                    if critic.get("turn_index") != turn_index:
                        raise ValueError("Hindsight Turn index does not match the sampled action identity")
                    score = critic.get("credit_score")
                    if isinstance(score, bool) or not isinstance(score, (int, float)) or not _finite(score):
                        raise ValueError("Hindsight returned a non-finite or non-numeric Turn score")
                    uncertainty = critic.get("uncertainty")
                    if (
                        isinstance(uncertainty, bool)
                        or not isinstance(uncertainty, (int, float))
                        or not _finite(uncertainty)
                        or not 0.0 <= float(uncertainty) <= 1.0
                    ):
                        raise ValueError("Hindsight returned an invalid Turn uncertainty")
                    turn["critic_score"] = float(score)
                    turn["critic_uncertainty"] = float(uncertainty)
                    turn["episode_advantage"] = float(episode_advantage)
                    turn["critic_fallback"] = False
                    group_rows[str(episode.get("group_id"))].append(
                        (episode_index, turn, float(episode_advantage), float(score))
                    )
                    all_turns.append((episode_index, turn, float(episode_advantage)))
            else:
                for turn in turns:
                    turn["episode_advantage"] = float(episode_advantage)
                    turn["turn_advantage"] = float(episode_advantage)
                    turn["critic_fallback"] = False
                    all_turns.append((episode_index, turn, float(episode_advantage)))

        score_ranges: list[float] = []
        if condition in {"hindsight", "hierarchical"}:
            for rows in group_rows.values():
                scores = [row[3] for row in rows]
                mean = sum(scores) / len(scores)
                variance = sum((value - mean) ** 2 for value in scores) / len(scores)
                std = variance**0.5
                score_ranges.append(max(scores) - min(scores))
                for _, turn, episode_advantage, score in rows:
                    z_score = 0.0 if std < 1e-6 else max(-1.0, min(1.0, (score - mean) / (std + 1e-6)))
                    turn_advantage = episode_advantage * (1.0 + 0.5 * z_score)
                    if not _finite(turn_advantage):
                        raise ValueError("Task86 Hindsight Turn advantage became non-finite")
                    turn["critic_z"] = float(z_score)
                    turn["turn_advantage"] = float(turn_advantage)
            for _, turn, episode_advantage in all_turns:
                if turn.get("critic_fallback"):
                    turn["turn_advantage"] = float(episode_advantage)

        total_action_tokens = 0
        changed_action_tokens = 0
        for _, turn, episode_advantage in all_turns:
            token_count = len(turn["sampled_action_token_ids"])
            total_action_tokens += token_count
            if abs(float(turn["turn_advantage"]) - episode_advantage) > 1e-8:
                changed_action_tokens += token_count
            if condition == "hierarchical":
                target = turn.get("teacher_target_response_ids")
                if target != turn["sampled_action_token_ids"]:
                    raise ValueError("Task86 Teacher target IDs differ from original Student sampled IDs")

        total_turns = sum(len(episode["turns"]) for episode in episodes)
        diagnostics = {
            "condition": condition,
            "episode_count": len(episodes),
            "turn_count": total_turns,
            "action_token_count": total_action_tokens,
            "nontrivial_turn_variation": any(value > 1e-6 for value in score_ranges),
            "critic_fallback_count": fallback_count,
            "critic_invalid_ratio": invalid_episodes / max(1, len(episodes)),
            "critic_score_range_mean": sum(score_ranges) / max(1, len(score_ranges)),
            "all_advantages_zero": all(abs(value) < 1e-8 for value in episode_advantages),
            "changed_action_token_fraction": changed_action_tokens / max(1, total_action_tokens),
            "action_span_ownership_pass": all(
                turn.get("action_mask") == [1] * len(turn["sampled_action_token_ids"])
                for episode in episodes
                for turn in episode["turns"]
            ),
            "episode_grouping_preserved": len(episodes) == int(data["advantages"].shape[0]),
            "teacher_target_ids_equal_student": condition != "hierarchical"
            or all(
                turn.get("teacher_target_response_ids") == turn["sampled_action_token_ids"]
                for episode in episodes
                for turn in episode["turns"]
            ),
        }
        maximum_invalid_ratio = float(self.cfg.turn_credit.get("max_critic_invalid_ratio", 0.05))
        data.metadata["turn_credit_records"] = [
            [
                {
                    "turn_index": int(turn["turn_index"]),
                    "sampled_action_token_ids_sha256": turn["sampled_action_token_ids_sha256"],
                    "action_token_count": len(turn["sampled_action_token_ids"]),
                    "episode_advantage": float(turn["episode_advantage"]),
                    "turn_advantage": float(turn["turn_advantage"]),
                    "critic_score": turn.get("critic_score"),
                    "critic_uncertainty": turn.get("critic_uncertainty"),
                    "critic_fallback": bool(turn.get("critic_fallback", False)),
                }
                for turn in episode["turns"]
            ]
            for episode in episodes
        ]
        if _task86_run_budget(self.cfg.get("task86")) is not None:
            provenance_path = Path(str(self.cfg.trainer.turn_credit.provenance_path))
            diagnostic_rows = []
            for episode in episodes:
                turn_rows = []
                for turn in episode["turns"]:
                    turn_rows.append(
                        {
                            "turn_index": int(turn["turn_index"]),
                            "sampled_action_token_ids_sha256": turn[
                                "sampled_action_token_ids_sha256"
                            ],
                            "action_token_count": len(turn["sampled_action_token_ids"]),
                            "credit_score": turn.get("critic_score"),
                            "uncertainty": turn.get("critic_uncertainty"),
                            "critic_z": turn.get("critic_z"),
                            "episode_advantage": float(turn["episode_advantage"]),
                            "turn_advantage": float(turn["turn_advantage"]),
                            "fallback_applied": bool(turn.get("critic_fallback", False)),
                            "fallback_reason": episode.get("critic_fallback_reason"),
                        }
                    )
                diagnostic_rows.append(
                    {
                        "rollout_id": str(episode.get("rollout_id", "")),
                        "turn_count": len(episode["turns"]),
                        "parse_status": "VALID"
                        if episode.get("critic_valid") is True
                        else "INVALID",
                        "response_sha256": episode.get("critic_response_sha256"),
                        "response_type": episode.get("critic_response_type"),
                        "stop_reason": episode.get("critic_stop_reason"),
                        "fallback_applied": any(
                            bool(turn.get("critic_fallback", False)) for turn in episode["turns"]
                        ),
                        "fallback_reason": episode.get("critic_fallback_reason"),
                        "turns": turn_rows,
                    }
                )
            _append_private_jsonl(
                provenance_path.parent / "turn_credit_diagnostics.jsonl",
                {
                    "schema": "task117_hindsight_turn_credit_batch_v1",
                    "run_id": str(_task86_run_budget(self.cfg.get("task86"))["run_id"]),
                    "execution_commit": str(self.cfg.get("task86").get("execution_commit")),
                    "quality_gate_status": "BLOCKED"
                    if condition in {"hindsight", "hierarchical"}
                    and diagnostics["critic_invalid_ratio"] > maximum_invalid_ratio
                    else "PASS",
                    "critic_invalid_ratio": diagnostics["critic_invalid_ratio"],
                    "max_critic_invalid_ratio": maximum_invalid_ratio,
                    "episode_count": len(episodes),
                    "episodes": diagnostic_rows,
                },
            )
        if condition in {"hindsight", "hierarchical"} and diagnostics["critic_invalid_ratio"] > maximum_invalid_ratio:
            raise RuntimeError(
                "Task86 Critic fallback ratio exceeds the frozen limit: "
                f"{diagnostics['critic_invalid_ratio']:.6f} > {maximum_invalid_ratio:.6f}"
            )

        self.all_metrics.update(
            {
                f"turn_credit/{key}": value
                for key, value in diagnostics.items()
                if isinstance(value, (int, float, bool))
            }
        )
        task86_cfg = self.cfg.get("task86")
        run_budget = _task86_run_budget(task86_cfg)
        if run_budget is not None and run_budget.get("schema") == "task39_ac_training_budget_v1":
            from terminal_rlsd.task39_training import validate_task39_pre_update_signal

            signal = validate_task39_pre_update_signal(
                str(self.cfg.task86.get("task39_arm")),
                episodes,
                diagnostics,
                expected_rollouts=_task86_expected_rollouts_in_update(task86_cfg),
            )
            diagnostics["task39_pre_update_signal_status"] = signal["status"]
        elif run_budget is not None:
            from terminal_rlsd.task159_smoke import validate_hindsight_update_signal

            smoke_signal = validate_hindsight_update_signal(
                episodes,
                diagnostics,
                expected_rollouts=_task86_expected_rollouts_in_update(task86_cfg),
            )
            diagnostics["task159_p2_hindsight_signal_status"] = smoke_signal["status"]
        return data, diagnostics

    def _apply_turn_credit(self, data):
        task86_cfg = self.cfg.get("task86")
        if task86_cfg is not None:
            if str(task86_cfg.get("turn_representation_schema", "")) != "task86_sampled_turn_v1":
                raise RuntimeError("Task86 turnwise policy received an unversioned training representation")
            return self._apply_task86_turn_credit(data)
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
        run_budget = _task86_run_budget(task86_cfg)
        if run_budget is not None and run_budget.get("schema") == "task39_ac_training_budget_v1":
            from terminal_rlsd.task39_training import validate_task39_pre_update_signal

            signal = validate_task39_pre_update_signal(
                str(self.cfg.task86.get("task39_arm")),
                metadata,
                diagnostics,
                expected_rollouts=_task86_expected_rollouts_in_update(task86_cfg),
            )
            diagnostics["task39_pre_update_signal_status"] = signal["status"]
        elif run_budget is not None:
            from terminal_rlsd.task159_smoke import validate_hindsight_update_signal

            smoke_signal = validate_hindsight_update_signal(
                metadata,
                diagnostics,
                expected_rollouts=_task86_expected_rollouts_in_update(task86_cfg),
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
        task86_cfg = self.cfg.get("task86")
        if task86_cfg is not None:
            data, diagnostics = self._apply_turn_credit(data)
            destination = self.cfg.trainer.turn_credit.get("provenance_path")
            if destination:
                from terminal_rlsd.task86_turnwise import redacted_turn_provenance

                path = Path(destination)
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8") as handle:
                    handle.write(
                        json.dumps(
                            {
                                "schema": "task86_turnwise_credit_provenance_v1",
                                "global_step": int(self.global_step),
                                "diagnostics": diagnostics,
                                "episodes": redacted_turn_provenance(
                                    data.metadata.get("turn_metadata", [])
                                ),
                                "turn_credit_records": data.metadata.get("turn_credit_records", []),
                            },
                            sort_keys=True,
                        )
                        + "\n"
                    )
                    handle.flush()
                    os.fsync(handle.fileno())
        else:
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
            from terminal_rlsd.hindsight_credit import HindsightCreditConfig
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
                    self.cfg.turn_credit.get("critic_max_output_tokens", 256)
                )
                critic_pg = self._make_engine_pg(critic_cfg)
                critic_engines = create_ray_wrapped_inference_engines_from_config(
                    critic_cfg, critic_pg, self.tokenizer
                )
                critic_client = InferenceEngineClient(critic_engines)
                run_budget = _task86_run_budget(self.cfg.get("task86"))
                critic_event_path = None
                if run_budget is not None:
                    critic_event_path = (
                        Path(str(self.cfg.trainer.turn_credit.provenance_path)).parent
                        / "critic_events.jsonl"
                    )

                def write_critic_event(payload: Mapping[str, Any]) -> None:
                    if critic_event_path is None:
                        return
                    _append_private_jsonl(critic_event_path, payload)

                critic_response_path = (
                    critic_event_path.parent / "critic_response_diagnostics.jsonl"
                    if critic_event_path is not None
                    else None
                )

                rows_by_turn_count: dict[int, list[dict[str, Any]]] = defaultdict(list)
                for row in rows:
                    rows_by_turn_count[len(row["turns"])].append(row)
                for turn_count, grouped_rows in rows_by_turn_count.items():
                    # The schema is identical to the frozen strict parser contract.
                    # Rows are grouped because each request batch must use the exact
                    # expected array length for its own completed trajectory.
                    requested_max_tokens = _critic_output_token_budget(
                        turn_count,
                        int(self.cfg.turn_credit.get("critic_max_output_tokens", 256)),
                    )
                    critic_input = InferenceEngineInput(
                        prompts=[row["critic_prompt"] for row in grouped_rows],
                        trajectory_ids=[f"critic-{row['rollout_id']}" for row in grouped_rows],
                        sampling_params={
                            "max_tokens": requested_max_tokens,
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
                            "run_id": str(run_budget["run_id"]) if run_budget is not None else None,
                            "execution_commit": str(self.cfg.task86.execution_commit) if run_budget is not None else None,
                            "status": "STARTED",
                            "turn_count": int(turn_count),
                            "requested_max_tokens": requested_max_tokens,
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
                                "run_id": str(run_budget["run_id"]) if run_budget is not None else None,
                                "execution_commit": str(self.cfg.task86.execution_commit) if run_budget is not None else None,
                                "status": "FAILED",
                                "turn_count": int(turn_count),
                                "requested_trajectory_count": len(grouped_rows),
                                "trajectory_ids": request_ids,
                                "error_type": type(exc).__name__,
                            }
                        )
                        raise
                    if not isinstance(critic_output, Mapping):
                        raise RuntimeError("Critic inference output must be a mapping")
                    responses = critic_output.get("responses")
                    if not isinstance(responses, list):
                        raise RuntimeError("Critic inference output responses must be a list")
                    stop_reasons = critic_output.get("stop_reasons")
                    if not isinstance(stop_reasons, list) or len(stop_reasons) != len(responses):
                        stop_reasons = [None] * len(responses)
                    write_critic_event(
                        {
                            "schema": "task159_p2_critic_request_v1",
                            "run_id": str(run_budget["run_id"]) if run_budget is not None else None,
                            "execution_commit": str(self.cfg.task86.execution_commit) if run_budget is not None else None,
                            "status": "COMPLETED",
                            "turn_count": int(turn_count),
                            "requested_trajectory_count": len(grouped_rows),
                            "returned_trajectory_count": len(responses),
                            "trajectory_ids": request_ids,
                        }
                    )
                    for index, row in enumerate(grouped_rows):
                        response = responses[index] if index < len(responses) else None
                        _record_critic_response(
                            row,
                            response,
                            expected_turn_count=len(row["turns"]),
                            config=HindsightCreditConfig(
                                beta=float(self.cfg.turn_credit.get("critic_beta", 0.5)),
                                criticality_clip=float(
                                    self.cfg.turn_credit.get("critic_criticality_clip", 1.0)
                                ),
                            ),
                            requested_max_tokens=requested_max_tokens,
                            stop_reason=(
                                stop_reasons[index] if index < len(stop_reasons) else None
                            ),
                            diagnostic_path=critic_response_path,
                            run_id=str(run_budget["run_id"])
                            if run_budget is not None
                            else "unbounded",
                            execution_commit=str(self.cfg.task86.execution_commit)
                            if run_budget is not None
                            else "unbound",
                        )
                    if len(responses) != len(grouped_rows):
                        raise RuntimeError(
                            "Critic response count differs from request; per-rollout diagnostics were persisted"
                        )
            finally:
                await self._destroy_engine_bundle(critic_engines, critic_pg, "CRITIC")
                await self._restore_student_engines()

        def _setup_trainer(self):
            task86_cfg = self.cfg.get("task86")
            if task86_cfg is not None and str(task86_cfg.get("turn_representation_schema", "")) != "task86_sampled_turn_v1":
                raise RuntimeError("Task86 requires the frozen P2R turnwise training representation")
            if task86_cfg is not None and str(self.cfg.trainer.algorithm.loss_reduction) != "token_mean":
                raise RuntimeError(
                    "Task86 P2R currently preserves the frozen Task159-P1 Actor objective only with token_mean reduction"
                )
            condition = str(self.cfg.turn_credit.condition)
            if task86_cfg is None and condition not in ("hindsight", "hierarchical"):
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
                    return _task86_run_budget(task86_config)

                def _task159_p2_optimizer_step_guard(self):
                    return _task159_install_optimizer_step_guard(self)

                def training_step(self, experience, global_step, local_step, accumulation_steps):
                    if self.cfg.get("task86") is not None:
                        return _task159_run_task86_turnwise_training_step(
                            self, experience, global_step, local_step, accumulation_steps
                        )
                    if self._task159_p2_budget() is not None:
                        return _task159_run_guarded_training_step(
                            self,
                            super().training_step,
                            experience,
                            global_step,
                            local_step,
                            accumulation_steps,
                        )
                    return super().training_step(experience, global_step, local_step, accumulation_steps)

                def _task86_turnwise_training_step(self, experience, global_step, local_step, accumulation_steps):
                    import torch
                    from terminal_rlsd.task86_turnwise import (
                        build_turn_position_receipt,
                        build_turn_advantage_tensor,
                        pack_turnwise_examples,
                        padded_turn_tensor_rows,
                    )

                    self.model.train()
                    experience.to_device(torch.cuda.current_device())
                    metadata = experience.metadata or {}
                    if metadata.get("turn_representation_schema") != "task86_sampled_turn_v1":
                        raise RuntimeError("Task86 Actor worker received a non-turnwise Episode batch")
                    episodes = metadata.get("turn_metadata")
                    if not isinstance(episodes, list) or len(episodes) != int(experience.sequences.shape[0]):
                        raise ValueError("Task86 Actor worker lost the original Episode row grouping")
                    packed = pack_turnwise_examples(
                        episodes,
                        pad_token_id=int(self.model.model.config.pad_token_id),
                    )
                    if packed["valid_turn_count"] != sum(len(episode["turns"]) for episode in episodes):
                        raise ValueError("Task86 Actor packer changed the number of sampled TurnRecords")
                    if packed["padding_row_count"] != 0:
                        raise RuntimeError("Task86 Actor loss batch must not contain mesh-dispatch-only padding rows")
                    from terminal_rlsd.task86_turnwise import validate_turn_score_binding

                    for episode in episodes:
                        for turn in episode["turns"]:
                            validate_turn_score_binding(
                                turn,
                                score_field="old_action_log_probs",
                            )
                    device = torch.device("cuda", torch.cuda.current_device())
                    loss_mask = torch.tensor(packed["loss_mask"], dtype=torch.float32, device=device)
                    num_actions = int(packed["response_length"])
                    old_rows, old_lengths = padded_turn_tensor_rows(
                        episodes,
                        field="old_action_log_probs",
                    )
                    if old_lengths != packed["response_lengths"]:
                        raise ValueError("old-policy log-probability rows do not match sampled Action token lengths")
                    old_log_probs = torch.tensor(old_rows, dtype=torch.float32, device=device)
                    advantages = build_turn_advantage_tensor(
                        episodes,
                        pad_to=num_actions,
                        device=device,
                    )
                    if old_log_probs.shape != loss_mask.shape or advantages.shape != loss_mask.shape:
                        raise ValueError("Task86 old-policy, Advantage and Action-mask tensors lost token alignment")

                    terminal_rlsd_cfg = self.cfg.trainer.get("terminal_rlsd", {})
                    terminal_rlsd_enabled = bool(terminal_rlsd_cfg.get("enabled", False))
                    teacher_microbatch_size = int(
                        terminal_rlsd_cfg.get("teacher_forward_microbatch_size", 1)
                    )
                    if teacher_microbatch_size not in (1, 2):
                        raise ValueError("Task86 Teacher forward microbatch size must be 1 or 2")
                    flat_turns = [turn for episode in episodes for turn in episode["turns"]]
                    student_targets = [
                        row[:length]
                        for row, length in zip(
                            packed["response_ids"], packed["response_lengths"], strict=True
                        )
                    ]
                    sampled_targets = [
                        list(turn["sampled_action_token_ids"]) for turn in flat_turns
                    ]
                    teacher_targets = (
                        [list(turn["teacher_target_response_ids"]) for turn in flat_turns]
                        if terminal_rlsd_enabled
                        else sampled_targets
                    )
                    if student_targets != sampled_targets or teacher_targets != sampled_targets:
                        raise ValueError(
                            "Student and Teacher targets do not exactly match the raw sampled Action IDs"
                        )

                    if device.type == "cuda":
                        torch.cuda.reset_peak_memory_stats(device)
                    teacher_memory_before = _task86_cuda_memory_snapshot(device)
                    teacher_log_probs = None
                    teacher_forward_time = 0.0
                    teacher_diagnostics = {
                        "turn_count": 0,
                        "forward_calls": 0,
                        "real_forward_calls": 0,
                        "dummy_forward_calls": 0,
                        "microbatch_size": teacher_microbatch_size,
                        "max_prompt_length": 0,
                        "max_action_length": 0,
                        "padding_ratio": 0.0,
                    }
                    if terminal_rlsd_enabled:
                        teacher_log_probs, teacher_forward_time, teacher_diagnostics = (
                            _task86_teacher_forward_chunked(
                                self.model,
                                episodes,
                                pad_token_id=int(self.model.model.config.pad_token_id),
                                temperature=float(self.cfg.generator.sampling_params.temperature),
                                microbatch_size=teacher_microbatch_size,
                                device=device,
                            )
                        )
                    run_budget = _task86_run_budget(self.cfg.task86)
                    if (
                        run_budget is not None
                        and run_budget.get("schema")
                        in {"task160_c_training_budget_v1", "task39_ac_training_budget_v1"}
                        and bool(terminal_rlsd_enabled)
                    ):
                        progress_state = getattr(
                            self, "_task159_p2_optimizer_guard_state", None
                        )
                        if progress_state is None:
                            raise RuntimeError(
                                "bounded Task86 Teacher progress guard state is missing on the production worker"
                            )
                        _task159_record_task86_teacher_progress(
                            progress_state, teacher_diagnostics
                        )
                    teacher_memory_after = _task86_cuda_memory_snapshot(device)
                    position_receipt = build_turn_position_receipt(episodes, packed)
                    receipt_root = Path(
                        str(self.cfg.trainer.terminal_rlsd.evidence_dir)
                    ) / "actor_turn_positions"
                    receipt_root.mkdir(mode=0o700, parents=True, exist_ok=True)
                    rank = (
                        int(torch.distributed.get_rank())
                        if torch.distributed.is_available() and torch.distributed.is_initialized()
                        else 0
                    )
                    run_budget = _task86_run_budget(self.cfg.task86)
                    position_receipt.update(
                        {
                            "run_id": str(run_budget["run_id"])
                            if run_budget is not None
                            else "task159-p2r-engineering",
                            "execution_commit": str(self.cfg.task86.execution_commit),
                            "rank": rank,
                            "global_step": int(global_step),
                            "local_step": int(local_step),
                            "schema": "task86_actor_turn_position_receipt_v1",
                        }
                    )
                    position_path = receipt_root / (
                        f"rank_{rank:02d}_global_{int(global_step):06d}_local_{int(local_step):06d}.json"
                    )
                    with position_path.open("x", encoding="utf-8") as handle:
                        json.dump(position_receipt, handle, sort_keys=True)
                        handle.write("\n")
                        handle.flush()
                        os.fsync(handle.fileno())
                    reference_log_probs = None
                    use_kl_loss = bool(self.cfg.trainer.algorithm.use_kl_loss)
                    if use_kl_loss:
                        reference_rows, reference_lengths = padded_turn_tensor_rows(
                            episodes,
                            field="reference_action_log_probs",
                        )
                        if reference_lengths != packed["response_lengths"]:
                            raise ValueError("Reference scores do not align with sampled Action token lengths")
                        for episode in episodes:
                            for turn in episode["turns"]:
                                validate_turn_score_binding(
                                    turn,
                                    score_field="reference_action_log_probs",
                                )
                        reference_log_probs = torch.tensor(reference_rows, dtype=torch.float32, device=device)

                    from skyrl_train.utils.torch_utils import chunked_entropy_from_logits

                    student_microbatch_size = int(
                        terminal_rlsd_cfg.get("student_backward_microbatch_size", 1)
                    )
                    student_chunk_memory_path = (
                        Path(str(self.cfg.trainer.terminal_rlsd.evidence_dir))
                        / "student_chunk_memory"
                        / f"rank_{rank:02d}.jsonl"
                    )

                    def record_student_chunk(payload: Mapping[str, Any]) -> None:
                        _append_private_jsonl(
                            student_chunk_memory_path,
                            {
                                "schema": "task117_v12_student_chunk_memory_v1",
                                "run_id": str(run_budget["run_id"])
                                if run_budget is not None
                                else "task159-p2r-engineering",
                                "execution_commit": str(self.cfg.task86.execution_commit),
                                "rank": rank,
                                "global_step": int(global_step),
                                "local_step": int(local_step),
                                "device": str(device),
                                **dict(payload),
                            },
                        )

                    def backward_student_chunk(loss: Any) -> None:
                        self.strategy.backward(
                            loss, self.model, self.optimizer
                        )

                    student_result = _task86_student_chunked_backward(
                        self.model,
                        episodes,
                        actor_loss_fn=self.actor_loss_fn,
                        old_log_probs=old_log_probs,
                        advantages=advantages,
                        loss_mask=loss_mask,
                        teacher_log_probs=teacher_log_probs,
                        reference_log_probs=reference_log_probs,
                        terminal_rlsd_enabled=terminal_rlsd_enabled,
                        rlsd_lambda=float(terminal_rlsd_cfg.get("lambda", 0.5)),
                        rlsd_clip_range=float(
                            terminal_rlsd_cfg.get("reweight_clip_range", 0.2)
                        ),
                        use_kl_loss=use_kl_loss,
                        use_kl_estimator_k3=bool(
                            self.cfg.trainer.algorithm.use_kl_estimator_k3
                        ),
                        kl_loss_coef=float(self.cfg.trainer.algorithm.kl_loss_coef),
                        loss_reduction=str(self.cfg.trainer.algorithm.loss_reduction),
                        accumulation_steps=int(accumulation_steps),
                        backward_fn=backward_student_chunk,
                        entropy_fn=chunked_entropy_from_logits,
                        pad_token_id=int(self.model.model.config.pad_token_id),
                        temperature=float(self.cfg.generator.sampling_params.temperature),
                        microbatch_size=student_microbatch_size,
                        device=device,
                        on_chunk=record_student_chunk,
                    )
                    del teacher_log_probs
                    actor_loss = student_result["policy_loss"]
                    kl_loss = student_result["kl_loss"]
                    rlsd_metrics = student_result["rlsd_metrics"]
                    forward_memory_diagnostics = {
                        "teacher": {
                            "before": teacher_memory_before,
                            "after": teacher_memory_after,
                            **teacher_diagnostics,
                        },
                        "student": student_result["diagnostics"],
                    }
                    memory_diagnostics_path = (
                        Path(str(self.cfg.trainer.terminal_rlsd.evidence_dir))
                        / "teacher_student_memory"
                        / f"rank_{rank:02d}.jsonl"
                    )
                    _append_private_jsonl(
                        memory_diagnostics_path,
                        {
                            "schema": "task117_v12_teacher_student_memory_v1",
                            "run_id": str(run_budget["run_id"])
                            if run_budget is not None
                            else "task159-p2r-engineering",
                            "execution_commit": str(self.cfg.task86.execution_commit),
                            "rank": rank,
                            "global_step": int(global_step),
                            "local_step": int(local_step),
                            "device": str(device),
                            "teacher": forward_memory_diagnostics["teacher"],
                            "student": forward_memory_diagnostics["student"],
                        },
                    )

                    grad_norm = None
                    if (local_step + 1) % accumulation_steps == 0:
                        grad_norm = self.strategy.optimizer_step(
                            self.optimizer, self.model, self.scheduler, name="actor"
                        )
                        if grad_norm is not None:
                            grad_norm = grad_norm.detach().cpu().item()
                    if self.record_memory:
                        self.save_memory_snapshot(global_step, local_step)

                    status = {
                        "policy_loss": actor_loss,
                        "policy_lr": self.scheduler.get_last_lr()[0],
                        "ppo_clip_ratio": student_result["clip_ratio"],
                        "response_length": float(sum(packed["response_lengths"]) / max(1, len(episodes))),
                        "task86/episode_count": len(episodes),
                        "task86/turn_count": len(packed["turn_indices"]),
                        "task86/action_token_count": int(loss_mask.sum().item()),
                        "task86/action_targets_only": 1.0,
                    }
                    status.update(_task86_student_status_metrics(student_result))
                    if terminal_rlsd_enabled:
                        for key, value in rlsd_metrics.items():
                            status[f"terminal_rlsd/{key}"] = value
                        status["terminal_rlsd/missing_oracle_ratio"] = float(
                            metadata.get("terminal_rlsd_missing_oracle_ratio", 0.0)
                        )
                        status["terminal_rlsd/teacher_forward_time"] = teacher_forward_time
                    if use_kl_loss:
                        status["policy_kl"] = kl_loss
                    if grad_norm is not None:
                        status["raw_grad_norm"] = grad_norm
                    for key, value in experience.info.items():
                        if key == "kl":
                            status[key] = kl_loss if use_kl_loss else 0.0
                        else:
                            status[key] = value.mean().item() if isinstance(value, torch.Tensor) else value
                    return status

                def ppo_train(self, train_data):
                    budget = self._task159_p2_budget()
                    task160_update = None
                    task39_update = None
                    if budget is not None and budget.get("schema") == "task39_ac_training_budget_v1":
                        task39_update = int((train_data.metadata or {}).get("global_step", -1))
                        maximum = int(budget["expected_updates"])
                        if not 1 <= task39_update <= maximum:
                            raise RuntimeError(
                                f"Task39 refuses policy update {task39_update}; frozen maximum is {maximum}"
                            )
                        if task39_update > 1:
                            state = getattr(self, "_task159_p2_optimizer_guard_state", None)
                            if state is None:
                                raise RuntimeError("Task39 previous-update guard state is missing")
                            from terminal_rlsd.task39_training import validate_task39_prior_update_persisted

                            validate_task39_prior_update_persisted(
                                event_root=Path(state["event_root"]),
                                checkpoint_root=Path(str(self.cfg.trainer.ckpt_path)),
                                run_id=str(budget["run_id"]),
                                execution_commit=str(self.cfg.task86.execution_commit),
                                rank=int(state["rank"]),
                                update=task39_update,
                            )
                    if budget is not None and budget.get("schema") == "task160_c_training_budget_v1":
                        task160_update = int((train_data.metadata or {}).get("global_step", -1))
                        maximum = int(budget["expected_updates"])
                        if not 1 <= task160_update <= maximum:
                            raise RuntimeError(
                                f"Task160 refuses policy update {task160_update}; frozen maximum is {maximum}"
                            )
                        if task160_update > 1:
                            state = getattr(self, "_task159_p2_optimizer_guard_state", None)
                            if state is None:
                                raise RuntimeError("Task160 previous-update guard state is missing")
                            from terminal_rlsd.task160_training import validate_prior_update_persisted

                            validate_prior_update_persisted(
                                event_root=Path(state["event_root"]),
                                checkpoint_root=Path(str(self.cfg.trainer.ckpt_path)),
                                run_id=str(budget["run_id"]),
                                execution_commit=str(self.cfg.task86.execution_commit),
                                rank=int(state["rank"]),
                                update=task160_update,
                            )
                    output = super().ppo_train(train_data)
                    if budget is None:
                        return output
                    state = getattr(self, "_task159_p2_optimizer_guard_state", None)
                    guard = getattr(self, "_task159_p2_optimizer_guard", None)
                    train_status = (output.metadata or {}).get("train_status", {})
                    if budget.get("schema") == "task39_ac_training_budget_v1":
                        from terminal_rlsd.task39_training import (
                            validate_task39_post_update_signal,
                            validate_task39_update_progress,
                        )

                        if state is None or guard is None:
                            raise RuntimeError("Task39 optimizer-step guard was not installed on the production worker")
                        arm = str(self.cfg.get("task39", {}).get("arm"))
                        update = int(train_data.metadata.get("global_step", -1))
                        progress = validate_task39_update_progress(
                            arm=arm,
                            global_step=update,
                            max_updates=int(budget["expected_updates"]),
                            completed_optimizer_steps=int(guard.completed),
                            attempted_optimizer_steps=int(guard.attempts),
                            training_microbatches=int(state["training_microbatches"]),
                            teacher_scored_training_microbatches=int(
                                state["teacher_scored_training_microbatches"]
                            ),
                            teacher_no_grad_forwards=int(state["teacher_no_grad_forwards"]),
                            teacher_real_forward_calls=int(state["teacher_real_forward_calls"]),
                            teacher_dummy_forward_calls=int(state["teacher_dummy_forward_calls"]),
                            microbatches_per_update=int(
                                budget["expected_gradient_accumulation_steps_per_update"]
                            ),
                        )
                        common_signal = validate_task39_post_update_signal(arm, train_status)
                        rlsd_signal = None
                        if arm == "C":
                            from terminal_rlsd.task159_smoke import validate_rlsd_update_signal

                            rlsd_signal = validate_rlsd_update_signal(train_status)
                        update_receipt = {
                            "schema": "task39_ac_update_gate_v1",
                            "run_id": str(budget["run_id"]),
                            "execution_commit": str(self.cfg.task86.execution_commit),
                            "arm": arm,
                            "rank": int(state["rank"]),
                            "global_step": update,
                            "status": "UPDATE_SIGNAL_PASS",
                            "optimizer_step_attempts": int(guard.attempts),
                            "optimizer_steps_completed": int(guard.completed),
                            "progress": progress,
                            "actor_signal": common_signal,
                            "rlsd_activation_metrics": rlsd_signal,
                            "gate_receipt_fsynced": True,
                        }
                        _write_durable_json_exclusive(
                            state["event_root"] / f"rank_{state['rank']:02d}_update_{update:02d}_gate.json",
                            update_receipt,
                        )
                        if update == int(budget["expected_updates"]):
                            _write_durable_json_exclusive(
                                state["event_root"] / f"rank_{state['rank']:02d}_summary.json",
                                {
                                    "schema": "task39_ac_optimizer_rank_summary_v1",
                                    "run_id": str(budget["run_id"]),
                                    "execution_commit": str(self.cfg.task86.execution_commit),
                                    "arm": arm,
                                    "rank": int(state["rank"]),
                                    "expected_updates": int(budget["expected_updates"]),
                                    "attempts": int(guard.attempts),
                                    "completed": int(guard.completed),
                                    "training_microbatches": int(state["training_microbatches"]),
                                    "teacher_scored_training_microbatches": int(
                                        state["teacher_scored_training_microbatches"]
                                    ),
                                    "teacher_no_grad_forwards": int(state["teacher_no_grad_forwards"]),
                                    "teacher_real_forward_calls": int(state["teacher_real_forward_calls"]),
                                    "teacher_dummy_forward_calls": int(state["teacher_dummy_forward_calls"]),
                                    "last_actor_signal": common_signal,
                                    "last_rlsd_signal": rlsd_signal,
                                    "all_update_gate_receipts": int(budget["expected_updates"]),
                                },
                            )
                        return output
                    if budget.get("schema") == "task160_c_training_budget_v1":
                        from terminal_rlsd.task159_smoke import validate_rlsd_update_signal
                        from terminal_rlsd.task160_training import validate_task160_update_progress

                        update = int(train_data.metadata.get("global_step", -1))
                        microbatches_per_update = int(
                            budget["expected_gradient_accumulation_steps_per_update"]
                        )
                        if state is None or guard is None:
                            raise RuntimeError("Task160 optimizer-step guard was not installed on the production worker")
                        progress = validate_task160_update_progress(
                            global_step=update,
                            max_updates=int(budget["expected_updates"]),
                            completed_optimizer_steps=int(guard.completed),
                            attempted_optimizer_steps=int(guard.attempts),
                            training_microbatches=int(state["training_microbatches"]),
                            teacher_scored_training_microbatches=int(
                                state["teacher_scored_training_microbatches"]
                            ),
                            teacher_no_grad_forwards=int(state["teacher_no_grad_forwards"]),
                            teacher_real_forward_calls=int(
                                state["teacher_real_forward_calls"]
                            ),
                            teacher_dummy_forward_calls=int(
                                state["teacher_dummy_forward_calls"]
                            ),
                            microbatches_per_update=microbatches_per_update,
                        )
                        observed_updates = train_status.get("policy_update_steps")
                        if observed_updates is None or abs(float(observed_updates) - 1.0) > 1e-8:
                            raise RuntimeError(
                                f"Task160 update {update} did not report exactly one Policy update: {observed_updates}"
                            )
                        activation_metrics = validate_rlsd_update_signal(train_status)
                        update_receipt = {
                            "schema": "task160_c_update_gate_receipt_v1",
                            "run_id": str(budget["run_id"]),
                            "execution_commit": str(self.cfg.task86.execution_commit),
                            "rank": int(state["rank"]),
                            "global_step": update,
                            "status": "UPDATE_SIGNAL_PASS",
                            "progress": progress,
                            "rlsd_activation_metrics": activation_metrics,
                            "hindsight_pre_optimizer_gate": "PASS",
                            "durable_before_next_update": True,
                        }
                        _write_durable_json_exclusive(
                            state["event_root"] / f"rank_{state['rank']:02d}_update_{update:02d}_gate.json",
                            update_receipt,
                        )
                        if update == int(budget["expected_updates"]):
                            _write_durable_json_exclusive(
                                state["event_root"] / f"rank_{state['rank']:02d}_summary.json",
                                {
                                    "schema": "task160_c_optimizer_rank_summary_v1",
                                    "run_id": str(budget["run_id"]),
                                    "execution_commit": str(self.cfg.task86.execution_commit),
                                    "rank": int(state["rank"]),
                                    "expected_updates": int(budget["expected_updates"]),
                                    "attempts": int(guard.attempts),
                                    "completed": int(guard.completed),
                                    "training_microbatches": int(state["training_microbatches"]),
                                    "teacher_scored_training_microbatches": int(
                                        state["teacher_scored_training_microbatches"]
                                    ),
                                    "teacher_forward_calls": int(state["teacher_no_grad_forwards"]),
                                    "teacher_real_forward_calls": int(
                                        state["teacher_real_forward_calls"]
                                    ),
                                    "teacher_dummy_forward_calls": int(
                                        state["teacher_dummy_forward_calls"]
                                    ),
                                    "final_update_signal": activation_metrics,
                                    "all_update_gate_receipts": int(budget["expected_updates"]),
                                },
                            )
                        return output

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
    git_env = _task86_git_subprocess_env(task86_cfg)
    actual_commit = subprocess.check_output(
        ["git", "-C", str(project_root), "rev-parse", "HEAD"], text=True, env=git_env
    ).strip()
    if actual_commit != expected_commit:
        raise RuntimeError(f"Task159 checkout identity mismatch: {actual_commit} != {expected_commit}")
    dirty = subprocess.check_output(
        ["git", "-C", str(project_root), "status", "--porcelain"], text=True, env=git_env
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

    run_runtime = _task86_run_runtime(task86_cfg)
    run_budget = _task86_run_budget(task86_cfg)
    if run_runtime is not None or run_budget is not None:
        if not isinstance(run_runtime, Mapping) or not isinstance(run_budget, Mapping):
            raise ValueError("Task86 bounded execution requires a matching runtime and budget mapping")
        from terminal_rlsd.task159_smoke import (
            audit_private_runtime_directory,
            build_task86_smoke_worker_env,
            validate_short_ipc_plan,
        )

        configured_run_id = str(run_budget.get("run_id", ""))
        if not configured_run_id or run_runtime.get("run_id") != configured_run_id:
            raise ValueError("Task86 runtime and optimizer budget run IDs do not match")
        run_root = Path(str(run_runtime["run_root"]))
        ipc_parent = Path(str(run_runtime["ipc_parent"]))
        tmp_parent = Path(str(run_runtime["tmp_parent"]))
        helper_root = Path(str(run_runtime["apptainer_helper_root"]))
        for path in (run_root, ipc_parent, tmp_parent):
            audit_private_runtime_directory(path)
        ipc_audit = validate_short_ipc_plan(ipc_parent)
        if str(run_runtime.get("ray_temp_dir")) != ipc_audit["ray_temp_dir"]:
            raise RuntimeError("Task86 configured Ray _temp_dir differs from the short IPC contract")
        for relative in ("bin/apptainer", "utils/bin", "utils/lib"):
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
            gpu_ids=run_runtime.get("gpu_ids", tuple(range(8))),
        )
        os.environ.update(runtime_env)
        # The eight-device mask belongs only to the driver. Ray assigns a
        # narrower CUDA_VISIBLE_DEVICES mask to each GPU actor; forwarding the
        # complete mask through runtime_env would defeat that allocation.
        driver_cuda_visible_devices = ",".join(str(value) for value in run_runtime.get("gpu_ids", range(8)))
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


def _install_task86_rebuilt_model_template_override(
    task86_cfg: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate a frozen Task117/R0 artifact, then scope the Qwen3 template fix."""
    from terminal_rlsd.task86_wiring import sha256_file
    from terminal_rlsd.task160_training import (
        TASK117_REBUILD_FILE_COUNT,
        TASK117_REBUILD_INDEX_SHA256,
        TASK117_REBUILD_MODEL_PATH,
        TASK117_REBUILD_TOTAL_BYTES,
        TASK117_MODEL_CONFIG_SHA256,
    )

    identity = task86_cfg["model_identity"]
    is_task39_r0 = identity.get("identity_schema") == "task39_preserved_r0_manifest_v1"
    expected_root = (
        Path("/mnt/data/ywj/task36_r0_preservation_20261026/model")
        if is_task39_r0
        else Path(TASK117_REBUILD_MODEL_PATH)
    )
    root = Path(task86_cfg["model_path"]).resolve(strict=True)
    if root != expected_root or root.is_symlink():
        raise RuntimeError("Task117/R0 model path differs from its frozen non-symlink artifact")
    if not is_task39_r0 and identity.get("identity_schema") != "task117_cpu_rebuild_metadata_v1":
        raise RuntimeError("Task117/R0 model identity schema is not a supported frozen format")
    if is_task39_r0:
        from terminal_rlsd.task86_wiring import task117_model_tree_identity
        from terminal_rlsd.task39_training import (
            TASK39_R0_BYTES,
            TASK39_R0_FILE_COUNT,
            TASK39_R0_TREE_SHA256,
        )

        observed = task117_model_tree_identity(root)
        if observed != (TASK39_R0_FILE_COUNT, TASK39_R0_BYTES, TASK39_R0_TREE_SHA256):
            raise RuntimeError("Task39 R0 full model-tree identity differs from the preserved manifest")
        if identity.get("tree_sha256") != observed[2]:
            raise RuntimeError("Task39 config R0 tree identity differs from the observed model")
    config_path = root / "config.json"
    index_path = root / "model.safetensors.index.json"
    if sha256_file(config_path) != TASK117_MODEL_CONFIG_SHA256:
        raise RuntimeError("rebuilt Task117 config differs from the verified Qwen3 config")
    if sha256_file(index_path) != TASK117_REBUILD_INDEX_SHA256:
        raise RuntimeError("rebuilt Task117 shard index differs from the loaded artifact")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if config.get("model_type") != "qwen3" or config.get("num_hidden_layers") != 36:
        raise RuntimeError("rebuilt model is not the expected Qwen3-8B architecture")

    index = json.loads(index_path.read_text(encoding="utf-8"))
    weight_map = index.get("weight_map")
    if not isinstance(weight_map, dict) or not weight_map:
        raise RuntimeError("rebuilt model index has no weight map")
    shard_names = sorted(set(weight_map.values()))
    if len(shard_names) != 4 or any(Path(name).name != name for name in shard_names):
        raise RuntimeError("rebuilt model index has an unexpected shard layout")
    expected_sizes = {
        "model-00001-of-00004.safetensors": 4_902_257_696,
        "model-00002-of-00004.safetensors": 4_915_960_368,
        "model-00003-of-00004.safetensors": 4_983_068_496,
        "model-00004-of-00004.safetensors": 1_580_230_264,
    }
    shard_sizes: dict[str, int] = {}
    for name in shard_names:
        shard = root / name
        if shard.is_symlink() or not shard.is_file():
            raise RuntimeError(f"rebuilt model shard is missing or unsafe: {name}")
        shard_sizes[name] = shard.stat().st_size
        if expected_sizes.get(name) != shard_sizes[name]:
            raise RuntimeError(f"rebuilt model shard size differs from the loaded artifact: {name}")
    entries = list(root.rglob("*"))
    files = [path for path in entries if path.is_file()]
    if any(path.is_symlink() for path in entries):
        raise RuntimeError("rebuilt model contains a symlink")
    observed_bytes = sum(path.stat().st_size for path in files)
    if len(files) != TASK117_REBUILD_FILE_COUNT or observed_bytes != TASK117_REBUILD_TOTAL_BYTES:
        raise RuntimeError("rebuilt model file inventory differs from the loaded artifact")
    if not is_task39_r0 and identity.get("tree_sha256") is not None:
        raise RuntimeError("rebuilt RAM artifact must not claim a recomputed tree hash")

    module_path = Path(task86_cfg["template_override_path"]).resolve(strict=True)
    spec = importlib.util.spec_from_file_location("task159_task86_rebuilt_template_override", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load frozen Task86 template override helper")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    utils = importlib.import_module("skyrl_train.generators.utils")
    generator = importlib.import_module("skyrl_train.generators.skyrl_gym_generator")
    utils_path = Path(utils.__file__).resolve(strict=True)
    generator_path = Path(generator.__file__).resolve(strict=True)
    sources = task86_cfg["skyrl_template_sources"]
    if (
        utils_path != Path(sources["utils_path"]).resolve(strict=True)
        or generator_path != Path(sources["generator_path"]).resolve(strict=True)
        or sha256_file(utils_path) != sources["utils_sha256"]
        or sha256_file(generator_path) != sources["generator_sha256"]
    ):
        raise RuntimeError("rebuilt model template selector sources differ from the frozen runtime")
    original = utils.get_custom_chat_template
    if original is not generator.get_custom_chat_template:
        raise RuntimeError("SkyRL template selector aliases differ")
    templates = getattr(utils, "CUSTOM_CHAT_TEMPLATES", None)
    if not isinstance(templates, dict) or not isinstance(templates.get("qwen3_thinking"), str):
        raise RuntimeError("the frozen Qwen3 chat template is unavailable")
    qwen3_template = templates["qwen3_thinking"]
    baseline = Path(task86_cfg["template_baseline_model_path"]).resolve(strict=True)
    if original(str(baseline)) != qwen3_template:
        raise RuntimeError("baseline M0 no longer selects the frozen Qwen3 template")
    before = original(str(root))
    if before is None:
        selector = module.make_path_scoped_selector(
            original, model_root=root, qwen3_template=qwen3_template
        )
        utils.get_custom_chat_template = selector
        generator.get_custom_chat_template = selector
    elif before != qwen3_template:
        raise RuntimeError("rebuilt model path selects an unexpected chat template")
    if (
        utils.get_custom_chat_template(str(root)) != qwen3_template
        or generator.get_custom_chat_template(str(root)) != qwen3_template
    ):
        raise RuntimeError("rebuilt model did not resolve to the frozen Qwen3 chat template")
    return {
        "status": "TASK86_REBUILT_QWEN3_TEMPLATE_READY",
        "model_path": str(root),
        "identity_mode": (
            "task36_preserved_r0_full_tree_sha256"
            if is_task39_r0
            else "small_config_index_and_file_metadata; no weight-tree hashing"
        ),
        "file_count": len(files),
        "bytes": observed_bytes,
        "weight_shards": shard_sizes,
        "same_template_bytes_as_m0": True,
        "forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
    }


def _install_task86_model_template_override(task86_cfg: Mapping[str, Any]) -> dict[str, Any]:
    """Install Task86's exact-path Qwen3 selector fix in this process only."""

    if task86_cfg.get("model_identity", {}).get("identity_schema") == "task117_cpu_rebuild_metadata_v1":
        return _install_task86_rebuilt_model_template_override(task86_cfg)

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


def _load_cli_config(args, *, omega_conf=None):
    """Load a resolved config without importing Hydra.

    Hydra is needed only for the config-dir composition path. The frozen
    Task159 smoke supplies a materialized resolved config, so that path must
    not require Hydra to be installed.
    """
    if omega_conf is None:
        from omegaconf import OmegaConf as omega_conf

    if args.resolved_config:
        return omega_conf.load(str(Path(args.resolved_config).resolve()))
    if not args.config_dir:
        raise ValueError("either --resolved-config or --config-dir is required")

    import hydra

    with hydra.initialize_config_dir(version_base=None, config_dir=str(Path(args.config_dir).resolve())):
        return hydra.compose(config_name=args.config_name, overrides=args.overrides)


def _trainer_startup_check(cfg, *, config_path: Path, omega_conf) -> dict[str, Any]:
    """Import and validate production startup dependencies without training."""
    task86_cfg = cfg.get("task86")
    task86_process_configured = False
    if task86_cfg is not None:
        task86_plain = omega_conf.to_container(task86_cfg, resolve=True)
        expected_pythonpath = os.pathsep.join(
            str(Path(root).resolve(strict=True)) for root in task86_plain["pythonpath_roots"]
        )
        if os.environ.get("PYTHONPATH") != expected_pythonpath:
            raise RuntimeError("startup-check PYTHONPATH differs from the frozen Task86 roots")
        expected_cwd = Path(task86_plain["pythonpath_roots"][2]).resolve(strict=True)
        if Path.cwd().resolve(strict=True) != expected_cwd:
            raise RuntimeError("startup-check cwd differs from the production Trainer cwd")

        # Follow the same Task86 production setup used by main() before its
        # first Ray import.  This includes the exact Git identity check under a
        # child-only environment with the Apptainer helper library removed.
        worker_env = _configure_task86_process(task86_plain)
        if worker_env.get("PYTHONPATH") != expected_pythonpath:
            raise RuntimeError("startup-check production process setup changed the frozen PYTHONPATH")
        task86_process_configured = True

    # Match the real Trainer's pre-Ray imports and validation, then import the
    # Task86 registration/capture and Trainer class path without starting Ray.
    import ray

    if ray.is_initialized():
        raise RuntimeError("startup-check unexpectedly began with an initialized Ray runtime")
    from skyrl_train.utils import validate_cfg

    validate_cfg(cfg)
    if task86_cfg is not None:
        from skyrl_gym.envs import register
        from skyrl_gym.envs.registration import registry
        from terminal_rlsd.task86_wiring import register_task86_environment
        from terminal_rlsd.task159_vllm_capture import install_task159_vllm_token_capture

        register_task86_environment(registry=registry, register=register)
        capture = install_task159_vllm_token_capture()
        if (
            capture.get("status") != "TASK159_P2_RAW_TOKEN_CAPTURE_INSTALLED"
            or capture.get("ray_initialized") is not False
            or capture.get("model_weights_loaded") is not False
        ):
            raise RuntimeError("startup-check could not install the frozen token-capture adapter")

    build_experiment_classes()
    import torch

    ray_initialized = bool(ray.is_initialized())
    cuda_initialized = bool(torch.cuda.is_initialized())
    if ray_initialized or cuda_initialized:
        raise RuntimeError(
            "startup-check must not initialize Ray or CUDA "
            f"(ray={ray_initialized}, cuda={cuda_initialized})"
        )

    config_path = config_path.resolve(strict=True)
    return {
        "schema": "TASK159_TRAINER_STARTUP_CHECK_V1",
        "status": "PASS",
        "resolved_config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "python_executable": os.path.abspath(sys.executable),
        "cwd": str(Path.cwd().resolve(strict=True)),
        "hydra_required_for_resolved_config": False,
        "task86_production_process_configured": task86_process_configured,
        "git_child_ld_library_path_excludes_apptainer_helper": task86_process_configured,
        "ray_initialized": ray_initialized,
        "cuda_initialized": cuda_initialized,
        "model_loaded": False,
        "trainer_instantiated": False,
    }


def _validate_task160_resolved_config(cfg, *, omega_conf) -> dict[str, Any] | None:
    task86_cfg = cfg.get("task86")
    if task86_cfg is None:
        return None
    task86_plain = omega_conf.to_container(task86_cfg, resolve=True)
    budget = task86_plain.get("training_budget")
    if not isinstance(budget, Mapping):
        return None
    if budget.get("schema") == "task39_ac_training_budget_v1":
        from terminal_rlsd.task39_training import (
            TASK39_RUN_IDS,
            _sha256_file,
            validate_task39_training_contract,
        )

        run_id = budget.get("run_id")
        if run_id not in TASK39_RUN_IDS.values():
            raise ValueError("bounded Task86 config has an unknown Task39 run identity")
        parquet_path = Path(str(task86_plain["training_parquet"])).resolve(strict=True)
        expected_parquet_sha = str(task86_plain.get("training_parquet_sha256", ""))
        observed_parquet_sha = _sha256_file(parquet_path)
        if observed_parquet_sha != expected_parquet_sha:
            raise ValueError("Task39 derived training Parquet SHA256 differs from the frozen config")

        import pyarrow.parquet as pq

        rows = pq.read_table(str(parquet_path), columns=["extra_info"]).to_pylist()
        return validate_task39_training_contract(
            omega_conf.to_container(cfg, resolve=True), rows, expected_run_id=str(run_id)
        )
    if budget.get("schema") != "task160_c_training_budget_v1":
        return None
    from terminal_rlsd.task160_training import (
        is_supported_task160_c_training_run_id,
        validate_task160_c_training_contract,
    )

    run_id = budget.get("run_id")
    if not is_supported_task160_c_training_run_id(run_id):
        raise ValueError("bounded Task86 config has an unknown frozen run identity")
    runtime = task86_plain.get("training_runtime")
    if not isinstance(runtime, Mapping) or runtime.get("run_id") != run_id:
        raise ValueError("bounded Task86 budget/runtime run identities differ")

    import pyarrow.parquet as pq

    rows = pq.read_table(
        str(task86_plain["training_parquet"]), columns=["extra_info"]
    ).to_pylist()

    return validate_task160_c_training_contract(
        omega_conf.to_container(cfg, resolve=True), rows, expected_run_id=str(run_id)
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config-dir", required=False)
    parser.add_argument("--config-name", default="ppo_base_config")
    parser.add_argument("--resolved-config", required=False)
    parser.add_argument("--startup-check", action="store_true")
    parser.add_argument("overrides", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    os.environ.setdefault("VLLM_USE_V1", "1")
    os.environ.setdefault("VLLM_ENABLE_V1_MULTIPROCESSING", "0")
    os.environ.setdefault("VLLM_ALLOW_INSECURE_SERIALIZATION", "1")
    os.environ.setdefault("VLLM_USE_RAY_SPMD_WORKER", "1")
    os.environ.setdefault("VLLM_USE_RAY_COMPILED_DAG", "0")
    os.environ.setdefault("VLLM_RAY_PER_WORKER_GPUS", "1")

    from omegaconf import OmegaConf

    if args.startup_check and not args.resolved_config:
        raise ValueError("--startup-check requires --resolved-config")
    cfg = _load_cli_config(args, omega_conf=OmegaConf)
    bounded_contract = _validate_task160_resolved_config(cfg, omega_conf=OmegaConf)
    if args.startup_check:
        result = _trainer_startup_check(
            cfg,
            config_path=Path(args.resolved_config),
            omega_conf=OmegaConf,
        )
        if bounded_contract is not None:
            if bounded_contract.get("schema") == "TASK39_MATCHED_AC_TRAINING_CONTRACT_CHECK_V1":
                result["task39_training_contract"] = bounded_contract
            else:
                result["task160_training_contract"] = bounded_contract
        print("TASK159_TRAINER_STARTUP_CHECK=" + json.dumps(result, sort_keys=True), flush=True)
        return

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
            if _task86_run_budget(configured_task86) is not None:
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
