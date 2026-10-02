"""Model-free input/data primitives for the R3 text-reconstructed SFT diagnostic.

This module intentionally imports only the Python standard library and the
project's model-free provenance validator.  It does not read Parquet files,
load tokenizers/models, or write a training pack.  A future, separately
authorized adapter may pass explicitly projected candidate rows here.

The prefix serializer is shared by SFT construction and zero-update inference
so the two conditions cannot silently diverge in chat-template invocation.
This is a *new text-reconstructed diagnostic contract*, not proof of historical
prompt-token parity.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from operator import index as exact_integer
import random
from typing import Any, Callable, Mapping, Protocol, Sequence, TypeVar

from .provenance import TrajectoryProvenance, validate_provenance


GENERATION_MODE = "template_default_no_override"
PREFIX_ADD_GENERATION_PROMPT = False
LABEL_IGNORE_INDEX = -100


def canonical_sha(value: Any) -> str:
    """Hash a JSON value with the canonical serialization used by R3 manifests."""

    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )
    return hashlib.sha256(raw).hexdigest()


_PROMPT_ROLES = frozenset({"system", "user"})
_TRANSCRIPT_ROLES = frozenset({"system", "user", "assistant"})
_CANDIDATE_FIELDS = frozenset(
    {
        "task_id",
        "rollout_id",
        "schedule_update",
        "sample_index",
        "task_instruction",
        "prompt",
        "provenance",
    }
)
_REQUIRED_EXAMPLE_FIELDS = frozenset(
    {
        "input_ids",
        "attention_mask",
        "labels",
        "task_id",
        "rollout_id",
        "action_token_count",
        "prefix_length",
        "response_length",
    }
)
_GenerationResult = TypeVar("_GenerationResult")


class ChatTemplateTokenizer(Protocol):
    """Minimal tokenizer interface; no concrete Transformers import required."""

    def apply_chat_template(
        self,
        conversation: Sequence[Mapping[str, str]],
        *,
        tokenize: bool,
        add_generation_prompt: bool,
    ) -> Sequence[int]: ...


@dataclass(frozen=True)
class CandidateIdentity:
    """Frozen cross-check identity; order is significant."""

    task_id: str
    rollout_id: str
    schedule_update: int
    sample_index: int

    def __post_init__(self) -> None:
        _nonempty_text(self.task_id, name="task_id")
        _nonempty_text(self.rollout_id, name="rollout_id")
        if _exact_int(self.schedule_update, name="schedule_update") <= 0:
            raise ValueError("schedule_update must be positive")
        if _exact_int(self.sample_index, name="sample_index") < 0:
            raise ValueError("sample_index must be non-negative")


def _plain_int_list(values: Any, *, name: str) -> list[int]:
    if isinstance(values, (str, bytes)):
        raise TypeError(f"{name} must be a sequence of integer token IDs")
    try:
        raw_values = list(values)
        result = [exact_integer(value) for value in raw_values]
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be a sequence of integer token IDs") from exc
    if any(isinstance(value, bool) for value in raw_values):
        raise TypeError(f"{name} must not contain boolean values")
    return result


def _exact_int(value: Any, *, name: str) -> int:
    if isinstance(value, bool):
        raise TypeError(f"{name} must be an integer, not bool")
    try:
        return exact_integer(value)
    except TypeError as exc:
        raise TypeError(f"{name} must be an integer") from exc


def _nonempty_text(value: Any, *, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty string")
    return value


def deterministic_epoch_batches(
    example_count: int, *, seed: int, epoch_index: int, global_batch_size: int
) -> tuple[tuple[int | None, ...], ...]:
    """Return one deterministic epoch plan with explicit zero-loss pad slots."""

    example_count = _exact_int(example_count, name="example_count")
    seed = _exact_int(seed, name="seed")
    epoch_index = _exact_int(epoch_index, name="epoch_index")
    global_batch_size = _exact_int(global_batch_size, name="global_batch_size")
    if example_count <= 0 or epoch_index < 0 or global_batch_size <= 0:
        raise ValueError("epoch plan dimensions are invalid")
    order = list(range(example_count))
    random.Random(seed + epoch_index).shuffle(order)
    batches: list[tuple[int | None, ...]] = []
    for start in range(0, example_count, global_batch_size):
        real = order[start : start + global_batch_size]
        padded: list[int | None] = list(real)
        padded.extend([None] * (global_batch_size - len(real)))
        batches.append(tuple(padded))
    return tuple(batches)


def rank_training_arrays(
    examples: Sequence[Mapping[str, Any]], batch_indices: Sequence[int | None], rank: int
) -> dict[str, list[int]]:
    """Project one rank's arrays; a padded rank receives only ignored labels."""

    rank = _exact_int(rank, name="rank")
    if not examples or rank < 0 or rank >= len(batch_indices):
        raise ValueError("rank training batch is empty or rank is outside the batch")
    index = batch_indices[rank]
    if index is None:
        example = examples[0]
        input_ids = _plain_int_list(example["input_ids"], name="input_ids")
        attention_mask = _plain_int_list(example["attention_mask"], name="attention_mask")
        if len(input_ids) != len(attention_mask) or not input_ids:
            raise ValueError("zero-loss pad source arrays are empty or inconsistent")
        return {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
            "labels": [LABEL_IGNORE_INDEX] * len(input_ids),
        }
    index = _exact_int(index, name="batch example index")
    if index < 0 or index >= len(examples):
        raise IndexError("batch example index is outside the frozen training set")
    example = examples[index]
    input_ids = _plain_int_list(example["input_ids"], name="input_ids")
    attention_mask = _plain_int_list(example["attention_mask"], name="attention_mask")
    labels = _plain_int_list(example["labels"], name="labels")
    if not input_ids or len(input_ids) != len(attention_mask) or len(input_ids) != len(labels):
        raise ValueError("rank training arrays are empty or inconsistent")
    return {"input_ids": input_ids, "attention_mask": attention_mask, "labels": labels}


def causal_next_token_targets(labels: Sequence[int]) -> list[int]:
    """Apply the same one-position causal shift used by the SFT objective."""

    values = _plain_int_list(labels, name="labels")
    if len(values) < 2:
        raise ValueError("causal next-token targets require at least two labels")
    return values[1:]


def global_token_loss_scale(world_size: int, global_active_action_tokens: int) -> float:
    """Scale local summed loss so FSDP's rank-average yields a global token mean."""

    world_size = _exact_int(world_size, name="world_size")
    global_active_action_tokens = _exact_int(
        global_active_action_tokens, name="global_active_action_tokens"
    )
    if world_size <= 0 or global_active_action_tokens <= 0:
        raise ValueError("world size and global active action tokens must be positive")
    return world_size / global_active_action_tokens


def validate_prompt_messages(
    messages: Sequence[Mapping[str, Any]], task_instruction: str
) -> tuple[dict[str, str], ...]:
    """Enforce the R3 prompt allowlist and exact frozen task-instruction binding.

    Only ``system``/``user`` role and string ``content`` are accepted.  Exactly
    one user message is required and its content must equal task_instruction;
    hidden metadata, tool messages, assistant history, or appended privileged
    context fail closed.
    """

    if not isinstance(task_instruction, str) or not task_instruction:
        raise ValueError("task_instruction must be a non-empty string")
    if not isinstance(messages, Sequence) or isinstance(messages, (str, bytes)) or len(messages) != 2:
        raise ValueError("initial prompt must contain exactly system and user messages")

    normalized: list[dict[str, str]] = []
    user_contents: list[str] = []
    for index, message in enumerate(messages):
        if not isinstance(message, Mapping):
            raise TypeError(f"prompt message {index} must be a mapping")
        if set(message) != {"role", "content"}:
            raise ValueError(f"prompt message {index} has non-allowlisted fields")
        role = message["role"]
        content = message["content"]
        if role not in _PROMPT_ROLES:
            raise ValueError(f"prompt message {index} role is not allowlisted")
        if not isinstance(content, str):
            raise TypeError(f"prompt message {index} content must be a string")
        normalized.append({"role": role, "content": content})
        if role == "user":
            user_contents.append(content)

    if [message["role"] for message in normalized] != ["system", "user"]:
        raise ValueError("initial prompt roles must be system followed by user")
    if len(user_contents) != 1 or user_contents[0] != task_instruction:
        raise ValueError("user message content differs from frozen task_instruction")
    return tuple(normalized)


def validate_transcript_messages(
    messages: Sequence[Mapping[str, Any]], task_instruction: str
) -> tuple[dict[str, str], ...]:
    """Validate an inference transcript with generated actions and observations."""

    if not isinstance(task_instruction, str) or not task_instruction:
        raise ValueError("task_instruction must be a non-empty string")
    if not isinstance(messages, Sequence) or isinstance(messages, (str, bytes)) or len(messages) < 2:
        raise ValueError("transcript must include its initial system/user prompt")
    normalized: list[dict[str, str]] = []
    for index, message in enumerate(messages):
        if not isinstance(message, Mapping) or set(message) != {"role", "content"}:
            raise ValueError(f"transcript message {index} has non-allowlisted fields")
        role, content = message["role"], message["content"]
        if role not in _TRANSCRIPT_ROLES or not isinstance(content, str):
            raise ValueError(f"transcript message {index} has an invalid role or content")
        normalized.append({"role": role, "content": content})
    if normalized[0]["role"] != "system" or normalized[1] != {"role": "user", "content": task_instruction}:
        raise ValueError("transcript does not begin with the frozen system/user prompt")
    if (len(normalized) - 2) % 2:
        raise ValueError("transcript must end after an environment observation")
    for index, message in enumerate(normalized[2:], start=2):
        expected_role = "assistant" if (index - 2) % 2 == 0 else "user"
        if message["role"] != expected_role:
            raise ValueError(f"transcript message {index} breaks action/observation order")
    return tuple(normalized)


def serialize_prefix_ids(
    tokenizer: ChatTemplateTokenizer,
    messages: Sequence[Mapping[str, Any]],
    task_instruction: str,
) -> list[int]:
    """Serialize the single canonical prefix used by training and inference.

    The deliberate call contract is ``tokenize=True`` and
    ``add_generation_prompt=False`` with no thinking-mode override.  Returned
    IDs are copied into a plain list and never decoded/re-tokenized.
    """

    normalized = validate_prompt_messages(messages, task_instruction)
    token_ids = tokenizer.apply_chat_template(
        list(normalized), tokenize=True, add_generation_prompt=PREFIX_ADD_GENERATION_PROMPT
    )
    result = _plain_int_list(token_ids, name="serialized prefix")
    if not result:
        raise ValueError("serialized prefix must not be empty")
    return result


def serialize_inference_prefix(
    tokenizer: ChatTemplateTokenizer,
    messages: Sequence[Mapping[str, Any]],
    task_instruction: str,
) -> list[int]:
    """BASE/SFT evaluator entry point; delegates to the shared prefix helper."""

    normalized = validate_transcript_messages(messages, task_instruction)
    token_ids = tokenizer.apply_chat_template(
        list(normalized), tokenize=True, add_generation_prompt=PREFIX_ADD_GENERATION_PROMPT
    )
    result = _plain_int_list(token_ids, name="serialized inference prefix")
    if not result:
        raise ValueError("serialized inference prefix must not be empty")
    return result


def generate_from_shared_prefix(
    tokenizer: ChatTemplateTokenizer,
    generate_fn: Callable[..., _GenerationResult],
    messages: Sequence[Mapping[str, Any]],
    task_instruction: str,
    *,
    generation_kwargs: Mapping[str, Any],
) -> _GenerationResult:
    """Evaluator seam that sends only the shared, validated prefix to a generator.

    The concrete generation backend is dependency-injected, so CPU tests can
    assert request identity without importing or calling a model.  A production
    evaluator must supply the same frozen ``generation_kwargs`` for BASE/SFT.
    """

    prefix_ids = serialize_inference_prefix(tokenizer, messages, task_instruction)
    return generate_fn(tuple(prefix_ids), **dict(generation_kwargs))


def _coerce_provenance(value: Any) -> TrajectoryProvenance:
    if isinstance(value, TrajectoryProvenance):
        record = value
    elif isinstance(value, Mapping):
        record = TrajectoryProvenance.from_dict(value)
    else:
        raise TypeError("provenance must be a TrajectoryProvenance or serialized mapping")
    validate_provenance(record)
    return record


def serialize_sft_example(
    tokenizer: ChatTemplateTokenizer,
    *,
    task_id: str,
    rollout_id: str,
    task_instruction: str,
    prompt: Sequence[Mapping[str, Any]],
    provenance: TrajectoryProvenance | Mapping[str, Any],
    max_context_tokens: int,
) -> dict[str, Any]:
    """Build one in-memory action-only SFT row without leaking provenance.

    The raw response IDs and binary action mask are taken directly from the
    validated provenance record.  No text decoding, truncation, reward field,
    teacher field, or environment-private metadata is added to the result.
    """

    if isinstance(max_context_tokens, bool) or not isinstance(max_context_tokens, int) or max_context_tokens <= 0:
        raise ValueError("max_context_tokens must be a positive integer")
    task_id = _nonempty_text(task_id, name="task_id")
    rollout_id = _nonempty_text(rollout_id, name="rollout_id")
    record = _coerce_provenance(provenance)
    if record.task_id != task_id or record.rollout_id != rollout_id:
        raise ValueError("candidate identity differs from trajectory provenance")

    prefix_ids = serialize_prefix_ids(tokenizer, prompt, task_instruction)
    response_ids = list(record.response_token_ids)
    response_mask = list(record.loss_mask)
    if len(response_ids) != len(response_mask):
        raise ValueError("response token IDs and action mask length differ")
    if any(value not in (0, 1) for value in response_mask):
        raise ValueError("action mask must contain only 0/1 values")
    action_token_count = sum(response_mask)
    if action_token_count <= 0:
        raise ValueError("selected SFT response has no action-supervised tokens")

    input_ids = prefix_ids + response_ids
    if len(input_ids) > max_context_tokens:
        raise ValueError(
            f"serialized input length {len(input_ids)} exceeds context limit "
            f"{max_context_tokens}; no truncation allowed"
        )
    prefix_len = len(prefix_ids)
    labels = [LABEL_IGNORE_INDEX] * prefix_len + [
        token_id if is_action else LABEL_IGNORE_INDEX
        for token_id, is_action in zip(response_ids, response_mask)
    ]
    attention_mask = [1] * len(input_ids)
    if len(labels) != len(input_ids) or sum(label != LABEL_IGNORE_INDEX for label in labels) != action_token_count:
        raise AssertionError("constructed action-only label mask is inconsistent")

    # Keep audit identifiers out of model input and do not copy rewards,
    # teacher data, source paths, or the provenance metadata mapping.
    return {
        "task_id": task_id,
        "rollout_id": rollout_id,
        "input_ids": input_ids,
        "attention_mask": attention_mask,
        "labels": labels,
        "action_token_count": action_token_count,
        "prefix_length": prefix_len,
        "response_length": len(response_ids),
    }


def _identity_from_row(row: Mapping[str, Any]) -> CandidateIdentity:
    return CandidateIdentity(
        task_id=_nonempty_text(row["task_id"], name="task_id"),
        rollout_id=_nonempty_text(row["rollout_id"], name="rollout_id"),
        schedule_update=_exact_int(row["schedule_update"], name="schedule_update"),
        sample_index=_exact_int(row["sample_index"], name="sample_index"),
    )


def _validate_candidate_metadata(record: TrajectoryProvenance, identity: CandidateIdentity) -> None:
    if not isinstance(record.metadata, Mapping):
        raise ValueError("trajectory provenance metadata is missing")
    if record.metadata.get("schedule_update") != identity.schedule_update:
        raise ValueError("candidate schedule_update differs from provenance metadata")
    if record.metadata.get("sample_index") != identity.sample_index:
        raise ValueError("candidate sample_index differs from provenance metadata")


def project_candidate_row(
    task_row: Mapping[str, Any],
    *,
    identity: CandidateIdentity,
    provenance: TrajectoryProvenance | Mapping[str, Any],
) -> dict[str, Any]:
    """Project only the allowed task prompt fields plus frozen join identity.

    This adapter deliberately indexes only ``task_id``, ``task_instruction``
    and ``prompt`` from a source task row.  It never forwards other source-row
    fields (including nested ``extra_info``) into the projected candidate.
    The Parquet reader itself must still request an explicit column projection.
    """

    task_id = _nonempty_text(task_row["task_id"], name="task_id")
    task_instruction = task_row["task_instruction"]
    prompt = task_row["prompt"]
    if task_id != identity.task_id:
        raise ValueError("source task ID differs from frozen candidate identity")
    record = _coerce_provenance(provenance)
    if (record.task_id, record.rollout_id) != (identity.task_id, identity.rollout_id):
        raise ValueError("candidate identity differs from trajectory provenance")
    _validate_candidate_metadata(record, identity)
    return {
        "task_id": identity.task_id,
        "rollout_id": identity.rollout_id,
        "schedule_update": identity.schedule_update,
        "sample_index": identity.sample_index,
        "task_instruction": task_instruction,
        "prompt": prompt,
        "provenance": provenance,
    }


def validate_projected_candidate_rows(
    rows: Sequence[Mapping[str, Any]],
    expected: Sequence[CandidateIdentity],
) -> tuple[Mapping[str, Any], ...]:
    """Validate an exact projected candidate ledger before sample building.

    The caller must project only the seven declared top-level fields; this
    rejects accidental inclusion of whole Parquet rows (for example
    ``extra_info``, ``reward_spec`` or source/runtime fields).  Manifest order,
    task/rollout identity, update, and sample index must all match exactly.
    """

    if len(set(expected)) != len(expected):
        raise ValueError("expected candidate manifest contains duplicate identities")
    actual_identities: list[CandidateIdentity] = []
    normalized_rows: list[Mapping[str, Any]] = []
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            raise TypeError(f"candidate row {index} must be a mapping")
        if set(row) != _CANDIDATE_FIELDS:
            extra = sorted(set(row) - _CANDIDATE_FIELDS)
            missing = sorted(_CANDIDATE_FIELDS - set(row))
            raise ValueError(f"candidate row {index} projection mismatch; extra={extra}, missing={missing}")
        identity = _identity_from_row(row)
        validate_prompt_messages(row["prompt"], row["task_instruction"])
        record = _coerce_provenance(row["provenance"])
        if (identity.task_id, identity.rollout_id) != (record.task_id, record.rollout_id):
            raise ValueError(f"candidate row {index} identity differs from provenance")
        _validate_candidate_metadata(record, identity)
        actual_identities.append(identity)
        normalized_rows.append(row)

    if len(set(actual_identities)) != len(actual_identities):
        raise ValueError("candidate rows contain duplicate identities")
    if tuple(actual_identities) != tuple(expected):
        raise ValueError("candidate rows do not exactly match frozen manifest identity and order")
    return tuple(normalized_rows)


def build_projected_sft_examples(
    tokenizer: ChatTemplateTokenizer,
    rows: Sequence[Mapping[str, Any]],
    expected: Sequence[CandidateIdentity],
    *,
    max_context_tokens: int,
) -> tuple[dict[str, Any], ...]:
    """Validate an allowlisted projection and build examples in memory only."""

    validated = validate_projected_candidate_rows(rows, expected)
    return tuple(
        serialize_sft_example(
            tokenizer,
            task_id=str(row["task_id"]),
            rollout_id=str(row["rollout_id"]),
            task_instruction=str(row["task_instruction"]),
            prompt=row["prompt"],
            provenance=row["provenance"],
            max_context_tokens=max_context_tokens,
        )
        for row in validated
    )


def collate_action_only_batch(
    examples: Sequence[Mapping[str, Any]], *, pad_token_id: int
) -> dict[str, list[list[int]]]:
    """Right-pad model arrays without truncation or metadata propagation."""

    if not examples:
        raise ValueError("cannot collate an empty batch")
    if isinstance(pad_token_id, bool) or not isinstance(pad_token_id, int) or pad_token_id < 0:
        raise ValueError("pad_token_id must be a non-negative integer")
    max_len = 0
    normalized: list[tuple[list[int], list[int], list[int]]] = []
    for index, example in enumerate(examples):
        if not isinstance(example, Mapping) or not _REQUIRED_EXAMPLE_FIELDS.issubset(example):
            raise ValueError(f"example {index} is missing required training fields")
        input_ids = _plain_int_list(example["input_ids"], name="input_ids")
        attention = _plain_int_list(example["attention_mask"], name="attention_mask")
        labels = _plain_int_list(example["labels"], name="labels")
        if not input_ids or len(input_ids) != len(attention) or len(input_ids) != len(labels):
            raise ValueError(f"example {index} array lengths are empty or inconsistent")
        if any(value != 1 for value in attention):
            raise ValueError(f"example {index} must be unpadded before collation")
        prefix_length = _exact_int(example["prefix_length"], name="prefix_length")
        response_length = _exact_int(example["response_length"], name="response_length")
        if prefix_length < 0 or response_length <= 0 or prefix_length + response_length != len(input_ids):
            raise ValueError(f"example {index} prefix/response lengths are inconsistent")
        if any(label != LABEL_IGNORE_INDEX for label in labels[:prefix_length]):
            raise ValueError(f"example {index} prefix contains supervised labels")
        if any(
            label != LABEL_IGNORE_INDEX and label != input_ids[position]
            for position, label in enumerate(labels)
        ):
            raise ValueError(f"example {index} active labels differ from input token IDs")
        active_labels = [label for label in labels if label != LABEL_IGNORE_INDEX]
        if len(active_labels) != int(example["action_token_count"]):
            raise ValueError(f"example {index} action label count mismatch")
        normalized.append((input_ids, attention, labels))
        max_len = max(max_len, len(input_ids))

    batch_input_ids: list[list[int]] = []
    batch_attention: list[list[int]] = []
    batch_labels: list[list[int]] = []
    for input_ids, attention, labels in normalized:
        padding = max_len - len(input_ids)
        batch_input_ids.append(input_ids + [pad_token_id] * padding)
        batch_attention.append(attention + [0] * padding)
        batch_labels.append(labels + [LABEL_IGNORE_INDEX] * padding)
    return {
        "input_ids": batch_input_ids,
        "attention_mask": batch_attention,
        "labels": batch_labels,
    }


__all__ = [
    "CandidateIdentity",
    "GENERATION_MODE",
    "LABEL_IGNORE_INDEX",
    "PREFIX_ADD_GENERATION_PROMPT",
    "build_projected_sft_examples",
    "causal_next_token_targets",
    "collate_action_only_batch",
    "deterministic_epoch_batches",
    "generate_from_shared_prefix",
    "global_token_loss_scale",
    "project_candidate_row",
    "rank_training_arrays",
    "serialize_inference_prefix",
    "serialize_prefix_ids",
    "serialize_sft_example",
    "validate_projected_candidate_rows",
    "validate_prompt_messages",
]
