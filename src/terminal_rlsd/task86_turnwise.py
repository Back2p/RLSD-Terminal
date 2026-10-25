"""Turn-local sampled-token records for Task86's multi-turn SkyRL path.

An Episode remains one SkyRL row for reward grouping and update scheduling.
Its sampled assistant completions are retained as separate TurnRecords so
each action is scored under the exact prompt token IDs sent to vLLM. The
packed model batch is a scoring/loss view only; it never changes Episode UIDs
or GRPO grouping.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from typing import Any


TURN_RECORD_SCHEMA = "task86_sampled_turn_v1"
TURN_BATCH_SCHEMA = "task86_episode_preserving_turn_batch_v1"
EPISODE_REWARD_CARRIER_SCHEMA = "task86_episode_reward_carrier_v1"
VLLM_SAMPLED_TOKEN_SOURCE = "task159_vllm_capture.response_token_ids"
VLLM_SAMPLED_TOKEN_SOURCE_V2 = "task159_vllm_capture.response_token_ids.v2"
SYNTHETIC_SAMPLED_TOKEN_SOURCE = "SYNTHETIC_TOKENIZER_FIXTURE"
TERMINATION_TOKEN_POLICY = "preserve_exact_returned_completion_ids_no_append_or_strip"
VLLM_TEXT_TOKEN_BINDING_SCHEMA = "task162_vllm_completion_text_token_pair_v1"


def make_episode_reward_carrier(eos_token_id: int) -> dict[str, Any]:
    """Create the one-token GRPO carrier; it is never an Actor target.

    SkyRL builds response_mask from response_ids, independently of loss_mask.
    The one-token response therefore carries the Episode-level GRPO advantage,
    while a zero loss_mask keeps the placeholder out of the legacy Actor path.
    The Task86 Actor path is separately built from TurnRecord.action_mask.
    """
    if isinstance(eos_token_id, bool) or not isinstance(eos_token_id, int) or eos_token_id < 0:
        raise ValueError("Episode reward carrier requires a non-negative integer EOS token ID")
    return {
        "schema": EPISODE_REWARD_CARRIER_SCHEMA,
        "response_ids": [eos_token_id],
        "response_mask": [1],
        "loss_mask": [0],
        "actor_target": False,
    }


def _strict_token_ids(values: Any, label: str) -> list[int]:
    if hasattr(values, "detach"):
        values = values.detach().cpu().tolist()
    elif hasattr(values, "tolist"):
        values = values.tolist()
    if not isinstance(values, (list, tuple)):
        raise TypeError(f"{label} must be a flat token ID sequence")
    if len(values) == 1 and isinstance(values[0], (list, tuple)):
        values = values[0]
    if any(isinstance(value, (list, tuple)) for value in values):
        raise ValueError(f"{label} must contain exactly one token sequence")
    result: list[int] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{label} must contain integer token IDs without coercion")
        result.append(value)
    return result


def token_ids_sha256(token_ids: Sequence[int]) -> str:
    normalized = _strict_token_ids(token_ids, "token_ids")
    canonical = json.dumps(normalized, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    return hashlib.sha256(canonical).hexdigest()


def generation_prompt_token_ids(tokenizer: Any, messages: Sequence[Mapping[str, Any]]) -> list[int]:
    """Mirror the pinned BaseVLLMInferenceEngine prompt preprocessing call."""
    if not isinstance(messages, (list, tuple)) or not messages:
        raise ValueError("sampling prompt messages must be a non-empty sequence")
    encoded = tokenizer.apply_chat_template(
        list(messages),
        add_generation_prompt=True,
        add_special_tokens=False,
        return_dict=True,
        tokenize=True,
    )
    if not isinstance(encoded, Mapping) or "input_ids" not in encoded:
        raise ValueError("pinned chat-template call did not return input_ids")
    token_ids = _strict_token_ids(encoded["input_ids"], "sampling_prompt_token_ids")
    if not token_ids:
        raise ValueError("sampling prompt token IDs cannot be empty")
    return token_ids


def make_turn_record(
    *,
    episode_id: str,
    task_id: str,
    turn_index: int,
    sampling_prompt_messages: Sequence[Mapping[str, Any]],
    sampling_prompt_token_ids: Sequence[int],
    sampled_action_token_ids: Sequence[int],
    sampled_token_source: str,
    generated_action: str,
    environment_action: str | None,
    observations: Sequence[Mapping[str, Any]],
    stop_reason: str,
    step_reward: float,
    returncode: int | None,
    timed_out: bool = False,
    completion_text_binding: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    if not episode_id or not task_id:
        raise ValueError("TurnRecord requires non-empty Episode and task identities")
    if type(turn_index) is not int or turn_index < 0:
        raise ValueError("turn_index must be a non-negative integer")
    if not isinstance(generated_action, str) or not generated_action:
        raise ValueError("generated_action must be the non-empty decoded vLLM completion")
    if not isinstance(stop_reason, str) or not stop_reason:
        raise ValueError("stop_reason must preserve the inference engine result")
    prompt = _strict_token_ids(sampling_prompt_token_ids, "sampling_prompt_token_ids")
    response = _strict_token_ids(sampled_action_token_ids, "sampled_action_token_ids")
    if not prompt or not response:
        raise ValueError("TurnRecord prompt and sampled completion IDs must be non-empty")
    if not math.isfinite(float(step_reward)):
        raise ValueError("step_reward must be finite")
    messages = [dict(message) for message in sampling_prompt_messages]
    if any(message.get("role") not in {"system", "user", "assistant"} for message in messages):
        raise ValueError("TurnRecord contains an unreviewed sampling prompt role")
    observation_rows = [dict(message) for message in observations]
    record = {
        "schema": TURN_RECORD_SCHEMA,
        "episode_id": episode_id,
        "task_id": task_id,
        "turn_index": turn_index,
        "sampling_prompt_messages": messages,
        "sampling_prompt_token_ids": prompt,
        "sampling_prompt_token_ids_sha256": token_ids_sha256(prompt),
        "sampled_action_token_ids": response,
        "sampled_action_token_ids_sha256": token_ids_sha256(response),
        "sampled_token_source": sampled_token_source,
        "termination_token_policy": TERMINATION_TOKEN_POLICY,
        # Every returned completion token was sampled by the Student. Chat
        # wrapper terminators and environment observations are not appended to
        # this target sequence.
        "action_mask": [1] * len(response),
        "generated_action": generated_action,
        "environment_action": environment_action,
        "observations": observation_rows,
        "stop_reason": stop_reason,
        "step_reward": float(step_reward),
        "returncode": returncode,
        "timed_out": bool(timed_out),
    }
    if completion_text_binding is not None:
        record["completion_text_binding"] = dict(completion_text_binding)
    validate_turn_record(record)
    return record


def validate_turn_sampling_binding(
    turn: Mapping[str, Any],
    *,
    request_prompt_token_ids: Sequence[int],
    engine_response_token_ids: Sequence[int],
) -> None:
    """Bind a TurnRecord to the exact prompt and raw completion returned by vLLM."""
    validate_turn_record(turn)
    prompt_ids = _strict_token_ids(request_prompt_token_ids, "request_prompt_token_ids")
    response_ids = _strict_token_ids(engine_response_token_ids, "engine_response_token_ids")
    if turn["sampling_prompt_token_ids"] != prompt_ids:
        raise ValueError("TurnRecord prompt IDs differ from the exact inference request IDs")
    if turn["sampled_action_token_ids"] != response_ids:
        raise ValueError("TurnRecord Action IDs differ from the raw inference-engine completion IDs")


def validate_decoded_action_binding(
    turn: Mapping[str, Any],
    *,
    tokenizer: Any,
    generated_action: str,
) -> None:
    """Require the text sent to the parser to decode from the sampled IDs."""
    validate_turn_record(turn)
    if not isinstance(generated_action, str) or not generated_action:
        raise ValueError("generated action text must be non-empty")
    decoded = tokenizer.decode(
        turn["sampled_action_token_ids"],
        skip_special_tokens=True,
        clean_up_tokenization_spaces=False,
    )
    if decoded != generated_action:
        raise ValueError("parser input text differs from decoding the original sampled Action IDs")


def validate_turn_score_binding(
    turn: Mapping[str, Any],
    *,
    score_field: str,
    prompt_field: str = "sampling_prompt_token_ids",
) -> None:
    """Bind cached old/reference scores to the exact Turn prompt and target IDs."""
    validate_turn_record(turn)
    prompt = _strict_token_ids(turn.get(prompt_field), prompt_field)
    target = _strict_token_ids(turn.get("sampled_action_token_ids"), "sampled_action_token_ids")
    score = turn.get(score_field)
    if not isinstance(score, list) or len(score) != len(target):
        raise ValueError(f"{score_field} must contain one score for each sampled Action token")
    if not all(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value)) for value in score):
        raise ValueError(f"{score_field} contains a non-finite or non-numeric score")
    binding = turn.get(f"{score_field}_binding")
    expected = {
        "prompt_token_ids_sha256": token_ids_sha256(prompt),
        "target_token_ids_sha256": token_ids_sha256(target),
        "prompt_field": prompt_field,
    }
    if binding != expected:
        raise ValueError(f"{score_field} is not bound to its exact prompt and sampled target IDs")


def episode_turn_ranges(episodes: Sequence[Mapping[str, Any]]) -> list[tuple[int, int]]:
    """Return the local Turn rows for each current Episode minibatch."""
    ranges = []
    cursor = 0
    for episode in episodes:
        validate_episode_turns(episode)
        end = cursor + len(episode["turns"])
        ranges.append((cursor, end))
        cursor = end
    return ranges


def redacted_turn_provenance(episodes: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Persist token identities and outcomes without raw prompts/actions/observations."""
    redacted = []
    for episode in episodes:
        validate_episode_turns(episode)
        turns = []
        for turn in episode["turns"]:
            observations = turn.get("observations", [])
            observation_bytes = json.dumps(
                observations, sort_keys=True, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
            prompt_bytes = json.dumps(
                turn["sampling_prompt_messages"],
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
            turns.append(
                {
                    "turn_index": int(turn["turn_index"]),
                    "sampling_prompt_token_ids_sha256": turn["sampling_prompt_token_ids_sha256"],
                    "sampling_prompt_message_sha256": hashlib.sha256(prompt_bytes).hexdigest(),
                    "sampled_action_token_ids_sha256": turn["sampled_action_token_ids_sha256"],
                    "sampled_action_token_count": len(turn["sampled_action_token_ids"]),
                    "sampled_token_source": turn["sampled_token_source"],
                    "termination_token_policy": turn["termination_token_policy"],
                    "action_mask_token_count": sum(turn["action_mask"]),
                    "observation_sha256": hashlib.sha256(observation_bytes).hexdigest(),
                    "stop_reason": turn["stop_reason"],
                    "step_reward": float(turn["step_reward"]),
                    "returncode": turn.get("returncode"),
                    "timed_out": bool(turn.get("timed_out", False)),
                    "critic_score": turn.get("critic_score"),
                    "turn_advantage": turn.get("turn_advantage"),
                    "old_action_log_probs_binding": turn.get("old_action_log_probs_binding"),
                    "reference_action_log_probs_binding": turn.get("reference_action_log_probs_binding"),
                }
            )
        redacted.append(
            {
                "turn_representation_schema": TURN_RECORD_SCHEMA,
                "task_id": episode["task_id"],
                "rollout_id": episode["rollout_id"],
                "group_id": episode.get("group_id"),
                "seed": episode.get("seed"),
                "schedule_update": episode.get("schedule_update"),
                "sample_index": episode.get("sample_index"),
                "rollout_slot": episode.get("rollout_slot"),
                "rollout_sampling_seeds": list(episode.get("rollout_sampling_seeds", [])),
                "terminal_reward": float(episode.get("reward", 0.0)),
                "stop_reason": episode.get("stop_reason"),
                "critic_valid": episode.get("critic_valid"),
                "critic_fallback_reason": episode.get("critic_fallback_reason"),
                "critic_scores": [turn.get("critic_score") for turn in episode["turns"]],
                "turns": turns,
            }
        )
    return redacted


def build_turn_position_receipt(
    episodes: Sequence[Mapping[str, Any]], packed: Mapping[str, Any]
) -> dict[str, Any]:
    """Validate and serialize the exact prompt/target/logprob positions used by Actor forward."""
    ranges = episode_turn_ranges(episodes)
    turn_count = sum(len(episode["turns"]) for episode in episodes)
    if packed.get("valid_turn_count") != turn_count:
        raise ValueError("Actor position receipt Turn count differs from the Episode metadata")
    positions = packed.get("position_spans")
    identities = packed.get("turn_identity_map")
    if not isinstance(positions, list) or len(positions) != turn_count:
        raise ValueError("Actor position spans are missing or have the wrong row count")
    if not isinstance(identities, list) or len(identities) != turn_count:
        raise ValueError("Actor Turn identity map is missing or has the wrong row count")
    turns = [turn for episode in episodes for turn in episode["turns"]]
    receipt_turns = []
    for row_index, turn in enumerate(turns):
        span = positions[row_index]
        identity = identities[row_index]
        target = _strict_token_ids(turn.get("sampled_action_token_ids"), "sampled_action_token_ids")
        start, end = span.get("action_target_positions", [None, None])
        logprob_start, logprob_end = span.get("action_logprob_positions", [None, None])
        if (
            identity.get("valid_turn") is not True
            or identity.get("target_token_ids_sha256") != turn.get("sampled_action_token_ids_sha256")
            or identity.get("prompt_token_ids_sha256") != turn.get("sampling_prompt_token_ids_sha256")
            or type(start) is not int
            or type(end) is not int
            or end - start != len(target)
            or (logprob_start, logprob_end) != (start - 1, end - 1)
            or span.get("valid_turn") is not True
        ):
            raise ValueError("Actor prompt/action position does not bind to the sampled TurnRecord")
        episode_index = identity.get("episode_index")
        turn_index = identity.get("turn_index")
        if type(episode_index) is not int or type(turn_index) is not int:
            raise ValueError("Actor position receipt is missing its Episode/Turn coordinates")
        if not (0 <= episode_index < len(episodes)) or not (0 <= turn_index < len(episodes[episode_index]["turns"])):
            raise ValueError("Actor position receipt has an out-of-range Episode/Turn coordinate")
        expected_turn = episodes[episode_index]["turns"][turn_index]
        if expected_turn is not turn:
            raise ValueError("Actor position receipt reordered a sampled Episode/Turn")
        receipt_turns.append(
            {
                "episode_index": episode_index,
                "episode_id": turn["episode_id"],
                "task_id": turn["task_id"],
                "turn_index": turn_index,
                "prompt_token_ids_sha256": turn["sampling_prompt_token_ids_sha256"],
                "prompt_token_count": len(turn["sampling_prompt_token_ids"]),
                "target_token_ids_sha256": turn["sampled_action_token_ids_sha256"],
                "target_token_count": len(target),
                "action_target_positions": [start, end],
                "action_logprob_positions": [logprob_start, logprob_end],
                "action_loss_token_count": len(target),
                "non_action_target_token_count": 0,
            }
        )
    return {
        "schema": "task86_actor_turn_position_receipt_v1",
        "valid_turn_count": turn_count,
        "episode_turn_ranges": [list(value) for value in ranges],
        "action_loss_token_count": sum(item["action_loss_token_count"] for item in receipt_turns),
        "non_action_target_token_count": 0,
        "turns": receipt_turns,
    }


def attach_teacher_guideline_context(
    episode: dict[str, Any],
    *,
    guideline: str,
    tokenizer: Any,
    guideline_prefix: str,
) -> None:
    """Attach a TRAIN-only Teacher context while preserving Student targets."""
    from copy import deepcopy

    validate_episode_turns(episode)
    if not isinstance(guideline, str) or not guideline.strip():
        raise ValueError("Teacher guideline must be a non-empty frozen TRAIN string")
    if not isinstance(guideline_prefix, str) or not guideline_prefix:
        raise ValueError("Teacher guideline prefix must be an explicit non-empty string")
    guideline = guideline.strip()
    for turn in episode["turns"]:
        student_text = "\n".join(
            str(message.get("content", "")) for message in turn["sampling_prompt_messages"]
        )
        if guideline in student_text or guideline_prefix in student_text:
            raise ValueError("privileged TRAIN guideline appears in the Student sampling prompt")
        teacher_messages = deepcopy(turn["sampling_prompt_messages"])
        teacher_messages.append({"role": "user", "content": guideline_prefix + guideline})
        teacher_prompt = generation_prompt_token_ids(tokenizer, teacher_messages)
        turn["teacher_prompt_token_ids"] = teacher_prompt
        turn["teacher_prompt_token_ids_sha256"] = token_ids_sha256(teacher_prompt)
        turn["teacher_target_response_ids"] = list(turn["sampled_action_token_ids"])
    validate_teacher_turn_targets(episode)


def validate_teacher_turn_targets(episode: Mapping[str, Any]) -> None:
    """Require Teacher target identity to be the unmodified Student sample."""
    validate_episode_turns(episode)
    for turn in episode["turns"]:
        prompt = _strict_token_ids(turn.get("teacher_prompt_token_ids"), "teacher_prompt_token_ids")
        if not prompt:
            raise ValueError("Teacher context is missing its prompt token IDs")
        if turn.get("teacher_prompt_token_ids_sha256") != token_ids_sha256(prompt):
            raise ValueError("Teacher prompt token hash mismatch")
        target = _strict_token_ids(turn.get("teacher_target_response_ids"), "teacher_target_response_ids")
        if target != turn["sampled_action_token_ids"]:
            raise ValueError("Teacher target IDs differ from the raw sampled Student Action IDs")


def validate_turn_record(record: Mapping[str, Any]) -> None:
    if record.get("schema") != TURN_RECORD_SCHEMA:
        raise ValueError("unknown Task86 TurnRecord schema")
    prompt_ids = _strict_token_ids(record.get("sampling_prompt_token_ids"), "sampling_prompt_token_ids")
    response_ids = _strict_token_ids(record.get("sampled_action_token_ids"), "sampled_action_token_ids")
    if not prompt_ids or not response_ids:
        raise ValueError("TurnRecord token sequences cannot be empty")
    if record.get("sampling_prompt_token_ids_sha256") != token_ids_sha256(prompt_ids):
        raise ValueError("TurnRecord prompt token hash mismatch")
    if record.get("sampled_action_token_ids_sha256") != token_ids_sha256(response_ids):
        raise ValueError("TurnRecord sampled action token hash mismatch")
    if record.get("sampled_token_source") not in {
        VLLM_SAMPLED_TOKEN_SOURCE,
        VLLM_SAMPLED_TOKEN_SOURCE_V2,
        SYNTHETIC_SAMPLED_TOKEN_SOURCE,
    }:
        raise ValueError("TurnRecord sampled token source is not a recognized real or synthetic source")
    if record.get("termination_token_policy") != TERMINATION_TOKEN_POLICY:
        raise ValueError("TurnRecord termination-token policy is not the frozen returned-ID policy")
    if record.get("action_mask") != [1] * len(response_ids):
        raise ValueError("TurnRecord action mask must cover exactly the original sampled completion")
    if not isinstance(record.get("episode_id"), str) or not record["episode_id"]:
        raise ValueError("TurnRecord is missing its Episode identity")
    if not isinstance(record.get("task_id"), str) or not record["task_id"]:
        raise ValueError("TurnRecord is missing its task identity")
    if type(record.get("turn_index")) is not int or record["turn_index"] < 0:
        raise ValueError("TurnRecord turn_index must be a non-negative integer")
    messages = record.get("sampling_prompt_messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("TurnRecord must retain the sampling-time prompt messages")
    if any(
        not isinstance(message, Mapping)
        or message.get("role") not in {"system", "user", "assistant"}
        or not isinstance(message.get("content"), str)
        for message in messages
    ):
        raise ValueError("TurnRecord prompt messages have an invalid role/content shape")
    if not isinstance(record.get("generated_action"), str) or not record["generated_action"]:
        raise ValueError("TurnRecord is missing decoded sampled action text")
    if not isinstance(record.get("stop_reason"), str) or not record["stop_reason"]:
        raise ValueError("TurnRecord is missing the inference stop reason")
    binding = record.get("completion_text_binding")
    if record.get("sampled_token_source") == VLLM_SAMPLED_TOKEN_SOURCE_V2 and not isinstance(binding, Mapping):
        raise ValueError("Task162 TurnRecord requires its versioned vLLM text/token binding")
    if binding is not None:
        if not isinstance(binding, Mapping) or binding.get("schema") != VLLM_TEXT_TOKEN_BINDING_SCHEMA:
            raise ValueError("TurnRecord vLLM text/token binding schema is unknown")
        if binding.get("request_prompt_token_ids_sha256") != token_ids_sha256(prompt_ids):
            raise ValueError("TurnRecord vLLM binding belongs to a different sampling prompt")
        if binding.get("sampled_action_token_ids_sha256") != token_ids_sha256(response_ids):
            raise ValueError("TurnRecord vLLM binding belongs to different sampled Action IDs")
        if binding.get("completion_text_sha256") != hashlib.sha256(
            record["generated_action"].encode("utf-8")
        ).hexdigest():
            raise ValueError("TurnRecord vLLM binding belongs to different parser input text")
        if binding.get("finish_reason") != record["stop_reason"]:
            raise ValueError("TurnRecord finish_reason differs from the captured completion")
        if binding.get("source") != "same_vllm_completion_output_object":
            raise ValueError("TurnRecord vLLM binding has an unrecognized text/token source")
        if binding.get("completion_index") != 0:
            raise ValueError("Task162 requires the single completion at output index zero")
        completion_class = binding.get("completion_class")
        if (
            not isinstance(completion_class, str)
            or not completion_class.startswith("vllm.")
            or not completion_class.endswith("CompletionOutput")
        ):
            raise ValueError("TurnRecord binding does not identify a production CompletionOutput")
        version = binding.get("vllm_version")
        if not isinstance(version, str) or not version or version == "SYNTHETIC_FIXTURE_ONLY":
            raise ValueError("TurnRecord binding has no production vLLM version")
        stop_value = binding.get("stop_reason")
        if stop_value is not None and (
            isinstance(stop_value, bool) or not isinstance(stop_value, (int, str))
        ):
            raise ValueError("TurnRecord binding stop_reason has an unsupported type")
        sampling_hash = binding.get("sampling_params_sha256")
        if not isinstance(sampling_hash, str) or len(sampling_hash) != 64 or any(
            char not in "0123456789abcdef" for char in sampling_hash
        ):
            raise ValueError("TurnRecord binding has an invalid sampling-parameter identity")
        binding_hash = binding.get("binding_sha256")
        unhashed_binding = {key: value for key, value in binding.items() if key != "binding_sha256"}
        canonical_binding = json.dumps(
            unhashed_binding, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("ascii")
        if not isinstance(binding_hash, str) or binding_hash != hashlib.sha256(canonical_binding).hexdigest():
            raise ValueError("TurnRecord vLLM binding hash mismatch")
    if "teacher_prompt_token_ids" in record or "teacher_target_response_ids" in record:
        teacher_prompt = _strict_token_ids(record.get("teacher_prompt_token_ids"), "teacher_prompt_token_ids")
        teacher_target = _strict_token_ids(record.get("teacher_target_response_ids"), "teacher_target_response_ids")
        if not teacher_prompt or teacher_target != response_ids:
            raise ValueError("Teacher context/target is incomplete or differs from raw sampled Action IDs")
        if record.get("teacher_prompt_token_ids_sha256") != token_ids_sha256(teacher_prompt):
            raise ValueError("Teacher prompt token hash mismatch")


def validate_episode_turns(episode: Mapping[str, Any]) -> None:
    turns = episode.get("turns")
    if not isinstance(turns, list) or not turns:
        raise ValueError("Task86 Episode must contain at least one sampled TurnRecord")
    episode_id = episode.get("rollout_id")
    task_id = episode.get("task_id")
    for index, turn in enumerate(turns):
        validate_turn_record(turn)
        if turn.get("episode_id") != episode_id or turn.get("task_id") != task_id:
            raise ValueError("TurnRecord identity differs from its enclosing Episode")
        if turn.get("turn_index") != index:
            raise ValueError("TurnRecord indices must be contiguous and ordered within the Episode")


def require_production_sampled_token_source(episodes: Sequence[Mapping[str, Any]]) -> None:
    """Prevent synthetic fixture IDs from crossing into a training batch.

    Both v1 and v2 are production capture sources.  The v2 source is used when
    the exact vLLM CompletionOutput text/token binding is enabled.
    """
    if not episodes:
        raise ValueError("production Task86 batch cannot be empty")
    production_sources = {VLLM_SAMPLED_TOKEN_SOURCE, VLLM_SAMPLED_TOKEN_SOURCE_V2}
    for episode in episodes:
        validate_episode_turns(episode)
        if any(turn.get("sampled_token_source") not in production_sources for turn in episode["turns"]):
            raise ValueError("Task86 production training refuses synthetic sampled-token provenance")


def pack_turnwise_examples(
    episodes: Sequence[Mapping[str, Any]],
    *,
    pad_token_id: int,
    prompt_field: str = "sampling_prompt_token_ids",
    response_field: str = "sampled_action_token_ids",
    dispatch_multiple: int = 1,
) -> dict[str, Any]:
    """Pack per-turn prompt/response pairs without changing Episode grouping.

    Prompts are left-padded and sampled completions right-padded, matching the
    pinned SkyRL training tensor layout. Only returned Student completion IDs
    occupy response targets; observations remain prompt context in later turns.
    """
    if isinstance(pad_token_id, bool) or not isinstance(pad_token_id, int):
        raise TypeError("pad_token_id must be an integer")
    if type(dispatch_multiple) is not int or dispatch_multiple < 1:
        raise ValueError("dispatch_multiple must be a positive integer")
    if not episodes:
        raise ValueError("cannot pack an empty Episode batch")
    flat: list[tuple[int, int, Mapping[str, Any], list[int], list[int]]] = []
    episode_ranges: list[tuple[int, int]] = []
    for episode_index, episode in enumerate(episodes):
        validate_episode_turns(episode)
        start = len(flat)
        for turn in episode["turns"]:
            prompt = _strict_token_ids(turn.get(prompt_field), prompt_field)
            response = _strict_token_ids(turn.get(response_field), response_field)
            if not prompt or not response:
                raise ValueError("packed turn prompt and response must be non-empty")
            if response_field == "sampled_action_token_ids":
                validate_turn_record(turn)
            flat.append((episode_index, int(turn["turn_index"]), turn, prompt, response))
        episode_ranges.append((start, len(flat)))
    if not flat:
        raise ValueError("turnwise model batch contains no sampled actions")

    return _pack_flat_turn_records(
        flat,
        episode_ranges=episode_ranges,
        pad_token_id=pad_token_id,
        prompt_field=prompt_field,
        dispatch_multiple=dispatch_multiple,
    )


def pack_turnwise_records(
    turn_records: Sequence[tuple[int, Mapping[str, Any]]],
    *,
    pad_token_id: int,
    prompt_field: str = "sampling_prompt_token_ids",
    response_field: str = "sampled_action_token_ids",
) -> dict[str, Any]:
    """Pack an ordered local TurnRecord microbatch with fresh local padding.

    ``turn_records`` entries are ``(episode_index, turn_record)`` pairs.  This
    is used for Teacher-only scoring, where a full Episode may span several
    microbatches; original Episode/Turn identities remain in the records and
    no global batch padding is materialized.
    """

    if isinstance(pad_token_id, bool) or not isinstance(pad_token_id, int):
        raise TypeError("pad_token_id must be an integer")
    if not turn_records:
        raise ValueError("cannot pack an empty TurnRecord microbatch")
    flat: list[tuple[int, int, Mapping[str, Any], list[int], list[int]]] = []
    for episode_index, turn in turn_records:
        if type(episode_index) is not int or episode_index < 0:
            raise ValueError("TurnRecord episode_index must be a non-negative integer")
        validate_turn_record(turn)
        prompt = _strict_token_ids(turn.get(prompt_field), prompt_field)
        response = _strict_token_ids(turn.get(response_field), response_field)
        if not prompt or not response:
            raise ValueError("packed turn prompt and response must be non-empty")
        flat.append((episode_index, int(turn["turn_index"]), turn, prompt, response))
    return _pack_flat_turn_records(
        flat,
        episode_ranges=[],
        pad_token_id=pad_token_id,
        prompt_field=prompt_field,
        dispatch_multiple=1,
    )


def _pack_flat_turn_records(
    flat: list[tuple[int, int, Mapping[str, Any], list[int], list[int]]],
    *,
    episode_ranges: list[tuple[int, int]],
    pad_token_id: int,
    prompt_field: str,
    dispatch_multiple: int,
) -> dict[str, Any]:
    valid_turn_count = len(flat)
    padding_row_count = (-valid_turn_count) % dispatch_multiple
    if padding_row_count:
        # MeshDispatch requires an exactly divisible batch. Duplicate a valid
        # context/target to avoid all-masked attention rows, but mark every
        # duplicate as non-loss padding and never attach its scores to a turn.
        flat.extend([flat[-1]] * padding_row_count)

    max_prompt = max(len(item[3]) for item in flat)
    max_response = max(len(item[4]) for item in flat)
    sequences: list[list[int]] = []
    attention_masks: list[list[int]] = []
    action_masks: list[list[int]] = []
    response_ids: list[list[int]] = []
    position_spans: list[dict[str, list[int]]] = []
    for row_index, (_, _, _, prompt, response) in enumerate(flat):
        prompt_pad = max_prompt - len(prompt)
        response_pad = max_response - len(response)
        sequences.append(
            [pad_token_id] * prompt_pad + prompt + response + [pad_token_id] * response_pad
        )
        attention_masks.append(
            [0] * prompt_pad + [1] * (len(prompt) + len(response)) + [0] * response_pad
        )
        is_valid = row_index < valid_turn_count
        action_masks.append(([1] * len(response) if is_valid else [0] * len(response)) + [0] * response_pad)
        response_ids.append(response + [pad_token_id] * response_pad)
        position_spans.append(
            {
                "prompt_token_positions": [prompt_pad, max_prompt],
                "action_target_positions": [max_prompt, max_prompt + len(response)] if is_valid else [max_prompt, max_prompt],
                "action_logprob_positions": [max_prompt - 1, max_prompt - 1 + len(response)] if is_valid else [max_prompt - 1, max_prompt - 1],
                "valid_turn": is_valid,
            }
        )
    return {
        "schema": TURN_BATCH_SCHEMA,
        "sequences": sequences,
        "attention_mask": attention_masks,
        "response_ids": response_ids,
        "loss_mask": action_masks,
        "response_length": max_response,
        "response_lengths": [len(item[4]) if index < valid_turn_count else 0 for index, item in enumerate(flat)],
        "episode_indices": [item[0] if index < valid_turn_count else -1 for index, item in enumerate(flat)],
        "turn_indices": [item[1] if index < valid_turn_count else -1 for index, item in enumerate(flat)],
        "episode_turn_ranges": episode_ranges,
        "position_spans": position_spans,
        "valid_turn_count": valid_turn_count,
        "padding_row_count": padding_row_count,
        "turn_identity_map": [
            {
                "episode_index": episode_index,
                "turn_index": turn_index,
                "prompt_token_ids_sha256": turn.get(f"{prompt_field}_sha256")
                if prompt_field == "sampling_prompt_token_ids"
                else turn.get("teacher_prompt_token_ids_sha256"),
                "target_token_ids_sha256": turn.get("sampled_action_token_ids_sha256"),
                "valid_turn": row_index < valid_turn_count,
            }
            for row_index, (episode_index, turn_index, turn, _, _) in enumerate(flat)
        ],
    }


def attach_turn_scores(
    episodes: Sequence[dict[str, Any]],
    scores: Sequence[Sequence[float]],
    *,
    field: str,
) -> None:
    """Attach right-padded forward results back to their exact turn records."""
    flat_turns = [turn for episode in episodes for turn in episode.get("turns", [])]
    if len(flat_turns) != len(scores):
        raise ValueError(f"turn score row count mismatch: {len(scores)} != {len(flat_turns)}")
    for turn, row in zip(flat_turns, scores):
        target_ids = _strict_token_ids(turn.get("sampled_action_token_ids"), "sampled_action_token_ids")
        values = [float(value) for value in row]
        if len(values) < len(target_ids):
            raise ValueError("turn score row is shorter than its sampled target")
        selected = values[: len(target_ids)]
        if not all(math.isfinite(value) for value in selected):
            raise ValueError("turn scores contain non-finite values")
        turn[field] = selected
        if field in {"old_action_log_probs", "reference_action_log_probs"}:
            turn[f"{field}_binding"] = {
                "prompt_token_ids_sha256": turn["sampling_prompt_token_ids_sha256"],
                "target_token_ids_sha256": turn["sampled_action_token_ids_sha256"],
                "prompt_field": "sampling_prompt_token_ids",
            }


def padded_turn_tensor_rows(
    episodes: Sequence[Mapping[str, Any]],
    *,
    field: str,
    pad_value: float = 0.0,
) -> tuple[list[list[float]], list[int]]:
    """Build response-aligned numeric rows for advantages/log-probabilities."""
    turns = [turn for episode in episodes for turn in episode.get("turns", [])]
    if not turns:
        raise ValueError("cannot create token rows without sampled turns")
    lengths = [len(_strict_token_ids(turn.get("sampled_action_token_ids"), "sampled_action_token_ids")) for turn in turns]
    maximum = max(lengths)
    rows: list[list[float]] = []
    for turn, length in zip(turns, lengths):
        values = turn.get(field)
        if not isinstance(values, (list, tuple)) or len(values) != length:
            raise ValueError(f"turn field {field!r} must have one value per sampled token")
        row = [float(value) for value in values]
        if not all(math.isfinite(value) for value in row):
            raise ValueError(f"turn field {field!r} contains non-finite values")
        rows.append(row + [float(pad_value)] * (maximum - length))
    return rows, lengths


def episode_mean_masked_kl(
    token_kl: Any,
    loss_mask: Any,
    episode_indices: Sequence[int],
    episode_count: int,
):
    """Match SkyRL's per-episode masked-mean KL reduction on turn-local rows."""
    import torch

    if token_kl.shape != loss_mask.shape or token_kl.shape[0] != len(episode_indices):
        raise ValueError("turnwise KL, mask, and Episode mapping shapes differ")
    episode_means = []
    for episode_index in range(episode_count):
        selected = [row for row, owner in enumerate(episode_indices) if owner == episode_index]
        if not selected:
            raise ValueError(f"Episode {episode_index} has no Action turns in the KL batch")
        values = token_kl[selected]
        mask = loss_mask[selected].to(dtype=values.dtype)
        count = mask.sum()
        if count.item() <= 0:
            raise ValueError(f"Episode {episode_index} has no scored Action tokens")
        episode_means.append((values * mask).sum() / count)
    return torch.stack(episode_means).mean()


def build_turn_advantage_tensor(episodes: Sequence[Mapping[str, Any]], *, pad_to: int, device: Any):
    """Broadcast each Turn's scalar credit only over its sampled Action IDs."""
    import torch

    rows: list[list[float]] = []
    for episode in episodes:
        for turn in episode.get("turns", []):
            response = _strict_token_ids(turn.get("sampled_action_token_ids"), "sampled_action_token_ids")
            value = turn.get("turn_advantage")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ValueError("each sampled turn must have a finite precomputed turn_advantage")
            if len(response) > pad_to:
                raise ValueError("turn action exceeds the packed response width")
            rows.append([float(value)] * len(response) + [0.0] * (pad_to - len(response)))
    if not rows:
        raise ValueError("cannot broadcast turn advantages for an empty Episode batch")
    return torch.tensor(rows, dtype=torch.float32, device=device)


def compute_turnwise_actor_objective(
    *,
    actor_loss_fn: Any,
    student_log_probs: Any,
    old_log_probs: Any,
    advantages: Any,
    loss_mask: Any,
    episode_indices: Sequence[int],
    episode_count: int,
    teacher_log_probs: Any | None = None,
    reference_log_probs: Any | None = None,
    terminal_rlsd_enabled: bool = False,
    rlsd_lambda: float = 0.5,
    rlsd_clip_range: float = 0.2,
    use_kl_loss: bool = False,
    use_kl_estimator_k3: bool = False,
) -> dict[str, Any]:
    """Use SkyRL's production PolicyLoss on turn-local action-token rows."""
    import torch

    if student_log_probs.shape != old_log_probs.shape or student_log_probs.shape != loss_mask.shape:
        raise ValueError("Student, old-policy and Action mask tensors must have identical [turn, token] shape")
    if advantages.shape != loss_mask.shape:
        raise ValueError("Turn advantages must align exactly with sampled Action token positions")
    action_mask = loss_mask.to(dtype=torch.bool)
    if not bool(torch.isfinite(loss_mask).all()) or not bool(((loss_mask == 0) | (loss_mask == 1)).all()):
        raise ValueError("Task86 Action loss mask must contain only finite zero/one values")
    if not bool(torch.isfinite(student_log_probs).all()):
        raise ValueError("Student log-probabilities contain non-finite values")
    if not bool(torch.isfinite(old_log_probs).all()):
        raise ValueError("old-policy log-probabilities contain non-finite values")
    if not bool(torch.isfinite(advantages).all()):
        raise ValueError("turn advantages contain non-finite values")
    if not bool(action_mask.any()):
        raise ValueError("Task86 turnwise Actor batch contains no sampled Action targets")

    pg_advantages = advantages
    rlsd_metrics: dict[str, float] = {}
    if terminal_rlsd_enabled:
        if teacher_log_probs is None:
            raise ValueError("hierarchical Task86 loss requires Teacher scores for every sampled Action token")
        if teacher_log_probs.shape != student_log_probs.shape:
            raise ValueError("Teacher and Student token-score tensors are not aligned")
        from .advantages import build_terminal_rlsd_advantages

        pg_advantages, rlsd_metrics = build_terminal_rlsd_advantages(
            teacher_log_probs=teacher_log_probs,
            student_log_probs=student_log_probs,
            advantages=advantages,
            loss_mask=loss_mask,
            lam=float(rlsd_lambda),
            clip_range=float(rlsd_clip_range),
        )
    elif teacher_log_probs is not None:
        raise ValueError("Teacher scores were supplied to a non-hierarchical Task86 condition")

    policy_loss, clip_ratio = actor_loss_fn(
        student_log_probs,
        old_log_probs,
        pg_advantages,
        loss_mask=loss_mask,
    )
    kl_loss = student_log_probs.new_zeros(())
    if use_kl_loss:
        if reference_log_probs is None or reference_log_probs.shape != student_log_probs.shape:
            raise ValueError("Task86 KL loss requires reference scores aligned to every sampled Action token")
        if use_kl_estimator_k3:
            diff = student_log_probs - reference_log_probs
            token_kl = torch.exp(-diff) - 1.0 + diff
        else:
            token_kl = student_log_probs - reference_log_probs
        kl_loss = episode_mean_masked_kl(token_kl, loss_mask, episode_indices, episode_count)
    elif reference_log_probs is not None:
        raise ValueError("reference scores were supplied while Task86 KL loss is disabled")
    return {
        "policy_loss": policy_loss,
        "clip_ratio": float(clip_ratio),
        "advantages_for_pg": pg_advantages,
        "kl_loss": kl_loss,
        "rlsd_metrics": rlsd_metrics,
    }


__all__ = [
    "EPISODE_REWARD_CARRIER_SCHEMA",
    "TURN_BATCH_SCHEMA",
    "TURN_RECORD_SCHEMA",
    "SYNTHETIC_SAMPLED_TOKEN_SOURCE",
    "TERMINATION_TOKEN_POLICY",
    "VLLM_SAMPLED_TOKEN_SOURCE",
    "attach_teacher_guideline_context",
    "attach_turn_scores",
    "build_turn_advantage_tensor",
    "build_turn_position_receipt",
    "compute_turnwise_actor_objective",
    "episode_mean_masked_kl",
    "episode_turn_ranges",
    "generation_prompt_token_ids",
    "make_turn_record",
    "make_episode_reward_carrier",
    "pack_turnwise_records",
    "pack_turnwise_examples",
    "padded_turn_tensor_rows",
    "redacted_turn_provenance",
    "require_production_sampled_token_source",
    "token_ids_sha256",
    "validate_decoded_action_binding",
    "validate_teacher_turn_targets",
    "validate_turn_sampling_binding",
    "validate_turn_score_binding",
    "validate_episode_turns",
    "validate_turn_record",
]
