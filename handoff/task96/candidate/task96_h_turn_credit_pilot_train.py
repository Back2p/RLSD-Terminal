#!/usr/bin/env python3
"""Run the frozen Task95 M2-initialized Hindsight seed17/u5 arm.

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
import math
import os
from pathlib import Path
from typing import Any, Mapping, Sequence


TASK95_M2_POLICY_MODEL_ROOT = Path(
    "/mnt/data/ywj/task86_sft_grpo_20261018/models/m2_terminal_sft_recovery03"
)
TASK95_TASK16_CRITIC_MODEL_ROOT = Path(
    "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B"
)
TASK95_TASK16_CRITIC_HF_REPO_ID = "Qwen/Qwen3-8B"
TASK95_TASK16_CRITIC_HF_REVISION = "b968826d9c46dd6066d109eabc6255188de91218"


def _task96_cfg_path(cfg: Any, path: str) -> Any:
    """Read a dotted path from OmegaConf, mapping, or attribute-style config."""
    value = cfg
    for part in path.split("."):
        if isinstance(value, Mapping):
            if part not in value:
                raise RuntimeError(f"Task96 method identity missing config path {path!r}")
            value = value[part]
        else:
            try:
                value = getattr(value, part)
            except AttributeError as exc:
                raise RuntimeError(f"Task96 method identity missing config path {path!r}") from exc
    return value


def task96_assert_hindsight_method(cfg: Any, *, require_strict_gate: bool = False) -> str:
    """Fail closed unless both production config paths select Hindsight."""
    top_level = str(_task96_cfg_path(cfg, "turn_credit.condition"))
    nested = str(_task96_cfg_path(cfg, "trainer.turn_credit.condition"))
    if top_level != "hindsight" or nested != "hindsight" or top_level != nested:
        raise RuntimeError(
            "Task96 method identity mismatch: "
            f"top_level={top_level!r}, nested={nested!r}; expected both 'hindsight'"
        )
    if require_strict_gate and os.environ.get("TASK95_HINDSIGHT_STRICT_GATE") != "1":
        raise RuntimeError("Task96 strict pre-optimizer Hindsight gate is not enabled")
    return top_level


def _validate_task95_critic_hub_identity(repo_id: str, revision: str) -> None:
    if repo_id != TASK95_TASK16_CRITIC_HF_REPO_ID or revision != TASK95_TASK16_CRITIC_HF_REVISION:
        raise RuntimeError(
            "Task95 Task16 critic Hub identity differs from the frozen Qwen3-8B snapshot: "
            f"{repo_id}@{revision}"
        )


def _configure_task95_hindsight_critic_model(critic_cfg: Any) -> Path:
    """Keep the student/reference on M2 but pin the post-hoc critic to Task16's Qwen3 path."""
    student_path = Path(str(critic_cfg.trainer.policy.model.path)).resolve(strict=True)
    expected_student = TASK95_M2_POLICY_MODEL_ROOT.resolve(strict=True)
    if student_path != expected_student:
        raise RuntimeError(f"Task95 policy/reference is not the frozen M2 model: {student_path}")
    critic_cfg.trainer.policy.model.path = str(TASK95_TASK16_CRITIC_MODEL_ROOT.resolve(strict=True))
    critic_path = Path(str(critic_cfg.trainer.policy.model.path)).resolve(strict=True)
    if critic_path != TASK95_TASK16_CRITIC_MODEL_ROOT.resolve(strict=True):
        raise RuntimeError(f"Task95 critic is not bound to the Task16 frozen Qwen3 path: {critic_path}")
    expected_tree = os.environ.get("TASK95_HINDSIGHT_CRITIC_TREE_SHA256", "")
    expected_config = os.environ.get("TASK95_HINDSIGHT_CRITIC_CONFIG_SHA256", "")
    if len(expected_tree) != 64 or len(expected_config) != 64:
        raise RuntimeError("Task95 Task16 critic payload/config hashes are missing from the sealed runtime")
    return critic_path
from uuid import uuid4


HINDSIGHT_CRITIC_MAX_GENERATE_TOKENS = 1024
HINDSIGHT_CRITIC_BASE_MAX_INPUT_TOKENS = 8192


def _hindsight_critic_input_capacity(
    prompt_token_lengths: Sequence[int],
    supported_context_tokens: int,
) -> tuple[int, int]:
    """Return a non-truncating critic input budget and the observed prompt max.

    Critic prompts are complete-trajectory inputs, so the default 8192-token
    capacity may be raised to fit an actual prompt. The full 1024-token output
    reserve is kept intact; this helper never clips a prompt to fit.
    """

    context_limit = int(supported_context_tokens)
    if context_limit < HINDSIGHT_CRITIC_BASE_MAX_INPUT_TOKENS + HINDSIGHT_CRITIC_MAX_GENERATE_TOKENS:
        raise ValueError("Qwen3-8B context is too small for the frozen critic input/output reserve")
    normalized_lengths = [int(length) for length in prompt_token_lengths]
    if any(length < 0 for length in normalized_lengths):
        raise ValueError("critic prompt token lengths must be non-negative")
    maximum_prompt_tokens = max(normalized_lengths, default=0)
    required_input_tokens = max(HINDSIGHT_CRITIC_BASE_MAX_INPUT_TOKENS, maximum_prompt_tokens)
    maximum_input_tokens = context_limit - HINDSIGHT_CRITIC_MAX_GENERATE_TOKENS
    if required_input_tokens > maximum_input_tokens:
        raise RuntimeError(
            "frozen Hindsight critic prompt exceeds Qwen3-8B context after reserving "
            f"{HINDSIGHT_CRITIC_MAX_GENERATE_TOKENS} output tokens: "
            f"prompt={maximum_prompt_tokens}, max_input={maximum_input_tokens}"
        )
    return required_input_tokens, maximum_prompt_tokens


def _hindsight_critic_sampling_params(guided_decoding: Any) -> dict[str, Any]:
    """Keep the frozen decoding semantics and reserve full JSON capacity."""

    return {
        "max_tokens": HINDSIGHT_CRITIC_MAX_GENERATE_TOKENS,
        "temperature": 0.0,
        "top_p": 1.0,
        "top_k": -1,
        "min_p": 0.0,
        "min_tokens": 1,
        "skip_special_tokens": False,
        "guided_decoding": guided_decoding,
    }


def _hindsight_critic_schema_sha256(schema: Mapping[str, Any]) -> str:
    canonical = json.dumps(schema, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _hindsight_critic_schema(turn_count: int) -> dict[str, Any]:
    """The frozen strict JSON wire contract, parameterized by turn count."""

    count = int(turn_count)
    if count < 1 or count > 8:
        raise ValueError("Hindsight critic schema requires 1-8 turns")
    return {
        "type": "array",
        "minItems": count,
        "maxItems": count,
        "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["turn_index", "credit_score", "uncertainty"],
            "properties": {
                "turn_index": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": count - 1,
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


def _task95_hindsight_batch_gate_errors(records: Sequence[Any], diagnostics: Mapping[str, Any]) -> list[str]:
    """Fail closed on a malformed Hindsight batch before SkyRL can optimize it."""
    errors: list[str] = []
    if len(records) != 16:
        errors.append(f"expected 16 rollout rows, observed {len(records)}")
    rollout_ids = [str(getattr(record, "rollout_id", "")) for record in records]
    if any(not value for value in rollout_ids) or len(set(rollout_ids)) != len(rollout_ids):
        errors.append("rollout IDs are missing or duplicated")
    if int(diagnostics.get("critic_model_call_attempts", -1)) != len(records):
        errors.append("critic request count does not equal rollout row count")
    if int(diagnostics.get("critic_fallback_count", -1)) != 0:
        errors.append("critic fallback count is nonzero or missing")
    if float(diagnostics.get("critic_invalid_ratio", 1.0)) != 0.0:
        errors.append("critic invalid ratio is nonzero or missing")
    if not bool(diagnostics.get("nontrivial_turn_variation")):
        errors.append("batch has no nontrivial A_turn variation")
    if bool(diagnostics.get("all_advantages_zero")):
        errors.append("all episode advantages are zero; Hindsight cannot create actor signal")

    for row_index, record in enumerate(records):
        metadata = getattr(record, "metadata", {}) or {}
        turns = list(getattr(record, "turns", ()) or ())
        expected = len(turns)
        if not (1 <= expected <= 8):
            errors.append(f"row {row_index}: turn count outside frozen H8 range")
            continue
        if metadata.get("critic_valid") is not True or metadata.get("critic_parse_valid") is not True:
            errors.append(f"row {row_index}: critic output is not parse-valid")
        if metadata.get("critic_fallback_reason") not in (None, ""):
            errors.append(f"row {row_index}: critic fallback was used")
        if metadata.get("critic_expected_record_count") != expected:
            errors.append(f"row {row_index}: expected critic record count differs from turn count")
        if metadata.get("critic_actual_record_count") != expected:
            errors.append(f"row {row_index}: actual critic record count differs from turn count")
        if int(metadata.get("critic_model_call_attempts", 0)) != 1:
            errors.append(f"row {row_index}: expected exactly one critic request")
        if not metadata.get("critic_model_batch_id"):
            errors.append(f"row {row_index}: critic batch identity is absent")
        digest = str(metadata.get("critic_raw_response_sha256") or "")
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest.lower()):
            errors.append(f"row {row_index}: raw critic response SHA256 is absent or malformed")
        if int(metadata.get("critic_raw_response_byte_length") or 0) <= 0:
            errors.append(f"row {row_index}: raw critic response is empty")
        generated = metadata.get("critic_generated_token_count")
        requested = metadata.get("critic_request_max_tokens")
        if not isinstance(generated, int) or generated <= 0 or not isinstance(requested, int):
            errors.append(f"row {row_index}: critic token-count evidence is missing")
        elif generated > requested or requested != HINDSIGHT_CRITIC_MAX_GENERATE_TOKENS:
            errors.append(f"row {row_index}: critic output budget/count is inconsistent")
        if not isinstance(metadata.get("critic_finish_reason"), str) or not metadata.get("critic_finish_reason"):
            errors.append(f"row {row_index}: critic finish-reason evidence is absent")
        expected_schema_sha = _hindsight_critic_schema_sha256(_hindsight_critic_schema(expected))
        if metadata.get("critic_guided_decoding_schema_sha256") != expected_schema_sha:
            errors.append(f"row {row_index}: critic schema hash differs from the exact turn-count schema")
        scores = metadata.get("critic_scores")
        uncertainties = metadata.get("critic_uncertainties")
        if not isinstance(scores, list) or len(scores) != expected:
            errors.append(f"row {row_index}: critic score count differs from turn count")
        elif any(not _finite(value) or float(value) < -1.0 or float(value) > 1.0 for value in scores):
            errors.append(f"row {row_index}: critic score is non-finite or out of bounds")
        if not isinstance(uncertainties, list) or len(uncertainties) != expected:
            errors.append(f"row {row_index}: critic uncertainty count differs from turn count")
        elif any(not _finite(value) or float(value) < 0.0 or float(value) > 1.0 for value in uncertainties):
            errors.append(f"row {row_index}: critic uncertainty is non-finite or out of bounds")
        turn_indices = [getattr(turn, "turn_index", None) for turn in turns]
        if turn_indices != list(range(expected)):
            errors.append(f"row {row_index}: turn indices are not exact and ordered")
    return errors


def _hindsight_critic_preparse_evidence(
    *,
    row: Mapping[str, Any],
    turn_count: int,
    raw_response: Any,
    generated_token_count: int | None,
    request_max_tokens: int,
    finish_reason: Any,
    engine_stop_details: Any,
    schema_sha256: str,
    metadata_missing_fields: Sequence[str] = (),
) -> dict[str, Any]:
    """Build the durable record that must be fsynced before JSON parsing."""

    raw_text = str(raw_response)
    raw_bytes = raw_text.encode("utf-8")
    return {
        "event": "hindsight_critic_output_before_parse",
        "task_id": str(row.get("task_id", "")),
        "rollout_id": str(row.get("rollout_id", "")),
        "turn_count": int(turn_count),
        "raw_critic_response": raw_text,
        "raw_response_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "raw_response_byte_length": len(raw_bytes),
        "generated_token_count": (
            None if generated_token_count is None else int(generated_token_count)
        ),
        "request_max_tokens": int(request_max_tokens),
        "finish_reason": finish_reason,
        "engine_stop_details": engine_stop_details,
        "guided_decoding_schema_sha256": str(schema_sha256),
        "generation_metadata_complete": not bool(metadata_missing_fields),
        "generation_metadata_missing_fields": list(metadata_missing_fields),
    }


def _ids(value: Any) -> list[int]:
    if hasattr(value, "detach"):
        value = value.detach().cpu().tolist()
    return [int(item) for item in value]


def _finite(value: float) -> bool:
    return math.isfinite(float(value))


def _ensure_teacher_target_identity_metadata(training_input, generator_output) -> list[list[int]]:
    """Bind RLSD identity metadata to the exact sampled student response IDs.

    Some pinned/overlaid SkyRL converter variants build the teacher batch from
    response_ids but do not persist teacher_target_response_ids into
    TrainingInputBatch.metadata. The Monday adapter requires that identity
    provenance later in the policy worker.

    This helper is deliberately metadata-only: missing provenance is filled
    from the exact generator response IDs, while any real mismatch still
    fails closed.
    """
    expected = [[int(token) for token in row] for row in generator_output["response_ids"]]
    metadata = training_input.metadata
    if metadata is None:
        metadata = {}
        training_input.metadata = metadata
    attached = metadata.get("teacher_target_response_ids")
    if attached is None:
        metadata["teacher_target_response_ids"] = expected
        return expected
    normalized = [[int(token) for token in row] for row in attached]
    if normalized != expected:
        raise ValueError("teacher target IDs differ from student response IDs")
    metadata["teacher_target_response_ids"] = normalized
    return normalized

def _verify_worker_teacher_student_identity(experience) -> list[dict[str, Any]]:
    """Verify actual student/teacher target tensors against sampled response IDs.

    This runs inside the policy worker before the parent training_step, hence
    before teacher forward, backward, or optimizer_step.  It verifies both the
    metadata provenance and the concrete right-padded response regions used by
    SkyRL/Terminal-RLSD.
    """
    metadata = experience.metadata or {}
    target_rows = metadata.get("teacher_target_response_ids") or []
    turn_rows = metadata.get("turn_metadata") or []
    if len(target_rows) != len(turn_rows):
        raise ValueError("teacher target identity metadata does not align with turn metadata")
    if experience.teacher_sequences is None:
        raise ValueError("RLSD identity verification requires teacher_sequences")
    if experience.sequences is None:
        raise ValueError("RLSD identity verification requires student sequences")
    num_actions = int(experience.num_actions)
    if num_actions <= 0:
        raise ValueError("RLSD identity verification requires a positive response window")
    if int(experience.teacher_sequences.shape[0]) != len(target_rows):
        raise ValueError("teacher tensor batch does not align with target identity rows")
    if int(experience.sequences.shape[0]) != len(target_rows):
        raise ValueError("student tensor batch does not align with target identity rows")
    if int(experience.teacher_sequences.shape[1]) < num_actions:
        raise ValueError("teacher tensor is shorter than the response window")
    if int(experience.sequences.shape[1]) < num_actions:
        raise ValueError("student tensor is shorter than the response window")

    teacher_start = int(experience.teacher_sequences.shape[1]) - num_actions
    student_start = int(experience.sequences.shape[1]) - num_actions
    evidence_rows: list[dict[str, Any]] = []
    for row_index, (target_ids, turn_row) in enumerate(zip(target_rows, turn_rows)):
        sampled = [int(token) for token in turn_row["response_ids"]]
        target = [int(token) for token in target_ids]
        if target != sampled:
            raise ValueError("teacher target metadata differs from sampled student response IDs")
        if len(sampled) > num_actions:
            raise ValueError("sampled response exceeds the frozen response window")
        teacher_tensor_ids = [
            int(token)
            for token in experience.teacher_sequences[
                row_index, teacher_start : teacher_start + len(sampled)
            ].detach().cpu().tolist()
        ]
        student_tensor_ids = [
            int(token)
            for token in experience.sequences[
                row_index, student_start : student_start + len(sampled)
            ].detach().cpu().tolist()
        ]
        if teacher_tensor_ids != sampled:
            raise ValueError("teacher tensor target suffix differs from sampled student response IDs")
        if student_tensor_ids != sampled:
            raise ValueError("student tensor response region differs from sampled student response IDs")
        evidence_rows.append(
            {
                "task_id": str(turn_row.get("task_id", "")),
                "rollout_id": str(turn_row.get("rollout_id", "")),
                "response_token_count": len(sampled),
                "sampled_response_token_ids": sampled,
                "metadata_target_token_ids": target,
                "teacher_tensor_target_token_ids": teacher_tensor_ids,
                "student_tensor_response_token_ids": student_tensor_ids,
            }
        )
    return evidence_rows


class ActorLossMaskAttestationError(ValueError):
    """A pre-optimizer actor-mask check failed with its observed evidence."""

    def __init__(self, message: str, evidence: Mapping[str, Any] | None = None) -> None:
        super().__init__(message)
        self.evidence = dict(evidence or {})


def _verify_worker_actor_loss_mask(experience) -> dict[str, Any]:
    """Attest the actual SkyRL Experience masks against rollout provenance.

    SkyRL maps ``response_mask`` to ``Experience.action_mask`` and separately
    carries the policy ``loss_mask``.  The row-aligned ``turn_metadata`` was
    produced from the same rollout before SkyRL batching, so comparing the
    actual microbatch loss mask with that source detects row/slice drift.  The
    observation set is derived from response positions excluded by the
    rollout-provenance loss mask, not by using the actual mask as its own
    oracle.  This function is read-only with respect to all input tensors.
    """
    import torch

    failure_evidence: dict[str, Any] = {"row_attestations": []}

    def fail(message: str) -> None:
        raise ActorLossMaskAttestationError(message, failure_evidence)

    loss_mask = getattr(experience, "loss_mask", None)
    response_mask = getattr(experience, "action_mask", None)
    if response_mask is None:
        response_mask = getattr(experience, "response_mask", None)
    if loss_mask is None:
        fail("Experience.loss_mask is missing")
    if response_mask is None:
        fail("Experience response/action mask is missing")
    if not hasattr(loss_mask, "shape") or not hasattr(response_mask, "shape"):
        fail("Experience masks must be tensors")
    if tuple(loss_mask.shape) != tuple(response_mask.shape):
        failure_evidence["loss_mask_shape"] = list(loss_mask.shape)
        failure_evidence["response_mask_shape"] = list(response_mask.shape)
        fail("Experience loss_mask and response/action mask shapes differ")
    if len(loss_mask.shape) != 2:
        failure_evidence["mask_ndim"] = len(loss_mask.shape)
        fail("Experience masks must have [batch, response_length] shape")

    actual_loss = loss_mask.detach().to(device="cpu")
    actual_response = response_mask.detach().to(device="cpu")
    if not bool(torch.isfinite(actual_loss).all().item()):
        fail("Experience.loss_mask contains a non-finite value")
    if not bool(((actual_loss == 0) | (actual_loss == 1)).all().item()):
        fail("Experience.loss_mask must be binary")
    if not bool(((actual_response == 0) | (actual_response == 1)).all().item()):
        fail("Experience response/action mask must be binary")

    metadata = getattr(experience, "metadata", None) or {}
    turn_rows = metadata.get("turn_metadata") or []
    batch_rows = int(actual_loss.shape[0])
    response_width = int(actual_loss.shape[1])
    if len(turn_rows) != batch_rows:
        failure_evidence["batch_rows"] = batch_rows
        failure_evidence["turn_metadata_rows"] = len(turn_rows)
        fail("turn_metadata row count does not match the Experience microbatch")

    totals = {
        "response_token_count": 0,
        "action_loss_token_count": 0,
        "observation_nonaction_token_count": 0,
        "nonresponse_actor_loss_nonzero_count": 0,
        "observation_actor_loss_nonzero_count": 0,
        "max_abs_loss_mask_on_observation": 0.0,
    }
    all_rows_match = True
    row_attestations: list[dict[str, Any]] = []
    seen_rollouts: set[tuple[str, str]] = set()

    def mask_sha256(values: list[int]) -> str:
        payload = json.dumps(values, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    for row_index, turn_row in enumerate(turn_rows):
        if not isinstance(turn_row, Mapping):
            failure_evidence["row_index"] = row_index
            fail("turn_metadata row must be a mapping")
        task_id = str(turn_row.get("task_id", "")).strip()
        rollout_id = str(turn_row.get("rollout_id", "")).strip()
        if not task_id or not rollout_id:
            failure_evidence["row_index"] = row_index
            fail("turn_metadata row is missing task_id or rollout_id")
        rollout_key = (task_id, rollout_id)
        if rollout_key in seen_rollouts:
            failure_evidence["row_index"] = row_index
            failure_evidence["task_id"] = task_id
            failure_evidence["rollout_id"] = rollout_id
            fail("turn_metadata contains a duplicate task/rollout identity")
        seen_rollouts.add(rollout_key)
        response_ids = [int(value) for value in turn_row.get("response_ids", [])]
        source_loss_raw = list(turn_row.get("loss_mask", []))
        if any(value not in (0, 1) for value in source_loss_raw):
            failure_evidence["row_index"] = row_index
            fail("rollout-provenance loss mask must be binary")
        source_loss_values = [int(value) for value in source_loss_raw]
        if len(response_ids) != len(source_loss_values):
            failure_evidence["row_index"] = row_index
            failure_evidence["response_id_count"] = len(response_ids)
            failure_evidence["rollout_loss_mask_count"] = len(source_loss_values)
            fail("rollout response IDs and source loss mask lengths differ")
        if len(response_ids) > response_width:
            failure_evidence["row_index"] = row_index
            fail("rollout response exceeds the Experience response window")
        response_row = actual_response[row_index].to(dtype=torch.bool)
        actual_loss_row = actual_loss[row_index]
        actual_loss_nonzero = actual_loss_row != 0
        source_loss_row = torch.zeros(response_width, dtype=torch.bool)
        if source_loss_values:
            source_loss_row[: len(source_loss_values)] = torch.tensor(
                source_loss_values, dtype=torch.bool
            )
        expected_response_row = torch.zeros(response_width, dtype=torch.bool)
        if response_ids:
            expected_response_row[: len(response_ids)] = True

        row_response_count = int(response_row.sum().item())
        if row_response_count != len(response_ids) or not torch.equal(
            response_row, expected_response_row
        ):
            failure_evidence["row_index"] = row_index
            failure_evidence["observed_response_token_count"] = row_response_count
            failure_evidence["rollout_response_token_count"] = len(response_ids)
            fail("Experience response mask does not match the right-padded rollout response")

        # Use the carried rollout mask as the independent row-alignment
        # reference.  The actual worker loss mask is measured on these
        # provenance-defined observation positions before parent training.
        observation_mask = response_row & ~source_loss_row
        nonresponse_mask = ~response_row
        observation_nonzero = actual_loss_nonzero & observation_mask
        nonresponse_nonzero = actual_loss_nonzero & nonresponse_mask
        row_observation_count = int(observation_mask.sum().item())
        row_action_count = int(actual_loss_nonzero.sum().item())
        row_observation_nonzero = int(observation_nonzero.sum().item())
        row_nonresponse_nonzero = int(nonresponse_nonzero.sum().item())
        row_max_abs_observation = (
            float(actual_loss_row[observation_mask].abs().max().item())
            if row_observation_count
            else 0.0
        )
        source_matches_actual = torch.equal(actual_loss_nonzero, source_loss_row)
        all_rows_match = all_rows_match and source_matches_actual

        totals["response_token_count"] += row_response_count
        totals["action_loss_token_count"] += row_action_count
        totals["observation_nonaction_token_count"] += row_observation_count
        totals["nonresponse_actor_loss_nonzero_count"] += row_nonresponse_nonzero
        totals["observation_actor_loss_nonzero_count"] += row_observation_nonzero
        totals["max_abs_loss_mask_on_observation"] = max(
            totals["max_abs_loss_mask_on_observation"], row_max_abs_observation
        )
        row_attestations.append(
            {
                "task_id": task_id,
                "rollout_id": rollout_id,
                "response_token_count": row_response_count,
                "action_loss_token_count": row_action_count,
                "observation_nonaction_token_count": row_observation_count,
                "nonresponse_actor_loss_nonzero_count": row_nonresponse_nonzero,
                "observation_actor_loss_nonzero_count": row_observation_nonzero,
                "max_abs_loss_mask_on_observation": row_max_abs_observation,
                "rollout_loss_mask_matches_experience": source_matches_actual,
                "response_mask_sha256": mask_sha256(
                    [int(value) for value in actual_response[row_index].tolist()]
                ),
                "rollout_loss_mask_sha256": mask_sha256(
                    [int(value) for value in source_loss_row.tolist()]
                ),
                "experience_loss_mask_sha256": mask_sha256(
                    [int(value) for value in actual_loss_nonzero.tolist()]
                ),
                "observation_nonzero_indices": [
                    int(value) for value in observation_nonzero.nonzero().flatten().tolist()
                ],
                "nonresponse_nonzero_indices": [
                    int(value) for value in nonresponse_nonzero.nonzero().flatten().tolist()
                ],
            }
        )

    evidence = {
        "row_count": batch_rows,
        **totals,
        "experience_loss_mask_matches_rollout_metadata": all_rows_match,
        "row_attestations": row_attestations,
    }
    failure_evidence.update(evidence)
    if totals["nonresponse_actor_loss_nonzero_count"] != 0:
        fail("Experience.loss_mask enables actor loss outside response_mask")
    if totals["observation_actor_loss_nonzero_count"] != 0:
        fail("Experience.loss_mask enables actor loss on rollout observation/non-action positions")
    if totals["max_abs_loss_mask_on_observation"] != 0.0:
        fail("Experience.loss_mask is nonzero on rollout observation/non-action positions")
    if not all_rows_match:
        fail("Experience.loss_mask differs from row-aligned rollout provenance")
    return evidence


def _append_identity_evidence(path: str, event: Mapping[str, Any]) -> None:
    """Append one fsynced identity event safely across Ray policy ranks."""
    import fcntl

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(dict(event), sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    fd = os.open(str(destination), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        offset = 0
        while offset < len(payload):
            offset += os.write(fd, payload[offset:])
        os.fsync(fd)
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _paired_rollout_seed(seed: int, task_id: str, schedule_update: int, sample_index: int, turn_index: int) -> int:
    """Make rollout randomness invariant to method-specific engine lifetimes."""
    material = (
        f"formal-v23-monday-n36-rollout-v1|{int(seed)}|{task_id}|"
        f"{int(schedule_update)}|{int(sample_index)}|{int(turn_index)}"
    ).encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big") & 0x7FFFFFFF


async def _generate_with_exact_metadata(inference_engine_client, engine_input):
    """Call the frozen single vLLM engine without dropping exact metadata.

    SkyRL's ``InferenceEngineClient`` trajectory-routing helper rebuilds its
    return value with only ``responses`` and ``stop_reasons``.  The Monday
    pilot additionally requires exact token counts and finish metadata.  Its
    frozen config has one inference engine, so direct dispatch to that sole
    engine is equivalent to the client's modulo-one routing while preserving
    the engine's complete output mapping.
    """

    engines = getattr(inference_engine_client, "engines", None)
    if engines is None or len(engines) != 1:
        raise RuntimeError(
            "Monday pilot exact metadata passthrough requires exactly one inference engine"
        )

    prompt_token_ids = engine_input.get("prompt_token_ids")
    if prompt_token_ids is None or len(prompt_token_ids) != 1:
        raise RuntimeError("Monday pilot exact metadata passthrough requires one tokenized prompt")

    # Match the InferenceEngineInput that SkyRL's single-engine routing path
    # constructs: routing-only trajectory_ids are deliberately not forwarded.
    request = {
        "prompt_token_ids": prompt_token_ids,
        "sampling_params": engine_input.get("sampling_params"),
    }
    output = await engines[0].generate(request)
    if not isinstance(output, Mapping):
        raise RuntimeError("Monday pilot vLLM output is not a mapping")

    required = ("responses", "stop_reasons", "generated_token_counts", "engine_stop_details")
    for key in required:
        values = output.get(key)
        if not isinstance(values, Sequence) or isinstance(values, (str, bytes)) or len(values) != 1:
            raise RuntimeError(f"Monday pilot vLLM output lacks one exact {key} value")
    return output


def _critic_prompt(prompt: list[dict[str, str]], turns: list[dict[str, Any]], reward: float) -> list[dict[str, str]]:
    compact_turns = []
    for index, turn in enumerate(turns):
        observations = "\n".join(str(item.get("content", "")) for item in turn.get("observations", []))
        compact_turns.append(
            {
                "turn_index": index,
                "action": str(turn.get("environment_action") or turn.get("generated_action") or ""),
                "observation": observations,
            }
        )
    # Preserve the complete task statement seen by the post-hoc critic.
    # Oracle/guideline material is intentionally never included here.
    task_text = "\n".join(str(message.get("content", "")) for message in prompt)
    user = {
        "task": task_text,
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
        def __init__(
            self,
            *args,
            condition: str,
            seed: int,
            lifecycle_manager=None,
            accounting_path: str | None = None,
            **kwargs,
        ):
            super().__init__(*args, **kwargs)
            self.turn_credit_condition = condition
            self.turn_credit_seed = int(seed)
            self.lifecycle_manager = lifecycle_manager
            self.accounting_path = Path(accounting_path) if accounting_path else None
            self._pilot_counters = {
                "target_model_call_attempts": 0,
                "target_model_reward_rollouts": 0,
                "critic_model_call_attempts": 0,
                "critic_model_batch_attempts": 0,
            }

        def _write_pilot_accounting_event(self, event: dict[str, Any]) -> None:
            if self.accounting_path is None:
                return
            self.accounting_path.parent.mkdir(parents=True, exist_ok=True)
            with self.accounting_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, sort_keys=True) + "\n")
                handle.flush()
                os.fsync(handle.fileno())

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
            from skyrl_train.inference_engines.utils import get_sampling_params_for_backend
            from formal_v22_stage0a_action_format import (
                append_raw_before_env_step,
                parser_class,
                structured_generation_stop_cause,
            )
            from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE

            env_extras = copy.deepcopy(env_extras)
            extra_info = env_extras.get("extra_info") or {}
            task_id = str(extra_info.get("task_id") or Path(str(extra_info.get("task_dir", "unknown"))).name)
            schedule_update = int(extra_info.get("schedule_update", 0))
            if not task_id or schedule_update < 1:
                raise ValueError("pilot rollout requires frozen task_id and positive schedule_update metadata")
            base_runtime_text = extra_info.get("runtime_root")
            if isinstance(base_runtime_text, str) and base_runtime_text.strip():
                base_runtime_root = Path(base_runtime_text)
            elif self.accounting_path is not None:
                # Runtime artifacts must be isolated per run/method.  Derive
                # the root from the method-specific accounting ledger rather
                # than sharing a path embedded in the common task dataset.
                base_runtime_root = (
                    self.accounting_path.parent
                    / "runtime"
                    / f"update_{schedule_update:02d}"
                    / task_id
                )
            else:
                raise ValueError("pilot rollout requires a method-local runtime root")
            effective_seed = _paired_rollout_seed(
                self.turn_credit_seed, task_id, schedule_update, sample_index, 0
            )
            runtime_root = base_runtime_root / f"sample_{sample_index + 1:02d}"
            if runtime_root.exists():
                raise FileExistsError(f"refusing to reuse existing rollout runtime directory: {runtime_root}")
            extra_info["runtime_root"] = str(runtime_root)
            extra_info["rollout_slot"] = sample_index + 1
            extra_info["effective_seed"] = effective_seed
            extra_info["journal_path"] = str(runtime_root / "terminal_env_journal.jsonl")
            if sampling_params is None:
                base_sampling_params = get_sampling_params_for_backend(
                    self.generator_cfg.backend, self.generator_cfg.sampling_params
                )
            else:
                base_sampling_params = dict(sampling_params)

            env_extras["max_turns"] = self.max_turns
            if int(self.max_turns) != 8:
                raise RuntimeError(f"Monday pilot requires the frozen H8 horizon, got {self.max_turns}")
            env_config = self.skyrl_gym_cfg.get(env_class, {})
            env = skyrl_gym.make(env_class, env_config=env_config, extras=env_extras)
            trajectory_id = uuid4().hex
            done = False
            chat_history = copy.deepcopy(prompt)
            expected_system_prompt = [
                {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE},
                {"role": "user", "content": str(extra_info.get("task_instruction", ""))},
            ]
            if chat_history != expected_system_prompt:
                env.close()
                raise RuntimeError("student prompt differs from the frozen H8 system/task prompt")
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
            rollout_seeds: list[int] = []
            episode_cause = "max_turns_without_done"
            command_timeout_seen = False
            lifecycle_failures = 0
            runtime_root = Path(str(extra_info["runtime_root"]))
            raw_journal_path = runtime_root / "raw_assistant_outputs.jsonl"

            try:
                while not done and len(turn_records) < self.max_turns:
                    if len(input_ids) > max_input_length:
                        raise RuntimeError(
                            f"pre-generation prompt exceeds frozen H8 input budget: "
                            f"{len(input_ids)} > {max_input_length}"
                        )
                    turn_index = len(turn_records)
                    request_sampling_params = dict(base_sampling_params)
                    request_seed = _paired_rollout_seed(
                        self.turn_credit_seed, task_id, schedule_update, sample_index, turn_index
                    )
                    request_sampling_params["seed"] = request_seed
                    rollout_seeds.append(request_seed)
                    self._pilot_counters["target_model_call_attempts"] += 1
                    self._write_pilot_accounting_event(
                        {
                            "event": "target_model_generation_request_attempt",
                            "task_id": task_id,
                            "schedule_update": schedule_update,
                            "sample_index": int(sample_index),
                            "turn_index": turn_index,
                            "request_seed": request_seed,
                        }
                    )
                    # Freeze the prompt once with Qwen's Stage-0A current-thinking
                    # template.  Passing IDs avoids the vLLM engine re-rendering
                    # the messages with its own default template.
                    engine_input = InferenceEngineInput(
                        prompt_token_ids=[input_ids],
                        trajectory_ids=[trajectory_id],
                        sampling_params=request_sampling_params,
                    )
                    engine_output = await _generate_with_exact_metadata(
                        self.inference_engine_client, engine_input
                    )
                    generated_action = str(engine_output["responses"][0])
                    finish_reason = engine_output["stop_reasons"][0]
                    engine_details = engine_output["engine_stop_details"][0]
                    actual_tokens = int(engine_output["generated_token_counts"][0])
                    if actual_tokens < 0 or actual_tokens > int(max_tokens):
                        raise RuntimeError(f"invalid exact generated-token count: {actual_tokens}")

                    raw_record = {
                        "schema_version": "formal_v22_stage0a_raw_assistant_v1",
                        "trajectory_id": trajectory_id,
                        "turn_index": turn_index,
                        "raw_assistant_text": generated_action,
                        "raw_assistant_sha256": hashlib.sha256(generated_action.encode("utf-8")).hexdigest(),
                        "actual_generated_tokens": actual_tokens,
                        "raw_engine_finish_reason": finish_reason,
                        "engine_stop_details": engine_details,
                    }
                    pclass = parser_class(generated_action)
                    gen_cause = structured_generation_stop_cause(generated_action, finish_reason)

                    def step_once():
                        return env.step(generated_action)

                    if self.env_executor is not None:
                        env_step_output = await asyncio.get_running_loop().run_in_executor(
                            self.env_executor,
                            append_raw_before_env_step,
                            raw_journal_path,
                            raw_record,
                            step_once,
                        )
                    else:
                        env_step_output = append_raw_before_env_step(raw_journal_path, raw_record, step_once)
                    new_obs = env_step_output["observations"]
                    reward = float(env_step_output["reward"])
                    done = bool(env_step_output["done"])
                    command_timeout = bool(env_step_output.get("metadata", {}).get("command_timeout", False))
                    if env.turn_records:
                        command_timeout = command_timeout or bool(env.turn_records[-1].get("timed_out", False))
                    command_timeout_seen = command_timeout_seen or command_timeout
                    output = env_step_output.get("postprocessed_action") or generated_action
                    turn_records.append(
                        {
                            "turn_index": turn_index,
                            "generated_action": generated_action,
                            "environment_action": None if output == generated_action else str(output),
                            "observations": [dict(message) for message in new_obs],
                            "actual_generated_tokens": actual_tokens,
                            "raw_assistant_sha256": raw_record["raw_assistant_sha256"],
                            "raw_assistant_path": str(raw_journal_path),
                            "raw_engine_finish_reason": finish_reason,
                            "engine_stop_details": engine_details,
                            "structured_generation_stop_cause": gen_cause,
                            "parser_class": pclass,
                            "command_timeout": command_timeout,
                            "environment_done": done,
                            "environment_metadata": dict(env_step_output.get("metadata", {})),
                        }
                    )

                    chat_history, chat_end_index, _, input_ids = self._update_engine_input_chat_history(
                        chat_history, chat_end_index, [], input_ids, output, new_obs
                    )
                    if done:
                        episode_cause = "environment_done"
                        break
                    if len(input_ids) > max_input_length:
                        episode_cause = "conversation_context_limit"
                        reward, _ = env.finalize()
                        done = True
                        break

                if not done:
                    episode_cause = "max_turns_without_done"
                    reward, _ = env.finalize()
                    done = True
            except Exception:
                lifecycle_failures += 1
                raise
            finally:
                try:
                    env.close()
                except Exception:
                    lifecycle_failures += 1
                    raise

            if not turn_records:
                raise RuntimeError("real rollout produced no environment turns")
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

            group_id = str(env_extras.get("turn_credit_group_id") or extra_info.get("turn_credit_group_id") or task_id)
            row: dict[str, Any] = {
                "task_id": task_id,
                "rollout_id": trajectory_id,
                "group_id": group_id,
                "seed": self.turn_credit_seed,
                "schedule_update": schedule_update,
                "sample_index": int(sample_index),
                "rollout_sampling_seeds": rollout_seeds,
                "episode_termination_cause": episode_cause,
                "command_timeout_seen": command_timeout_seen,
                "unexplained_lifecycle_or_teardown_failures": lifecycle_failures,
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
                "critic_model_call_attempts": 0,
                "critic_model_batch_attempts": 0,
                "critic_prompt": _critic_prompt(prompt, turn_records, reward)
                if self.turn_credit_condition in ("hindsight", "hierarchical")
                else None,
            }
            self._pilot_counters["target_model_reward_rollouts"] += 1
            self._write_pilot_accounting_event(
                {
                    "event": "target_model_reward_rollout_completed",
                    "task_id": task_id,
                    "schedule_update": schedule_update,
                    "sample_index": int(sample_index),
                    "rollout_id": trajectory_id,
                    "turn_count": len(turn_records),
                    "reward": float(reward),
                }
            )
            return row

        async def generate(self, input_batch):
            prompts = input_batch["prompts"]
            env_classes = input_batch["env_classes"]
            env_extras = input_batch["env_extras"]
            sampling_params = input_batch.get("sampling_params")
            max_tokens = self.generator_cfg.sampling_params.max_generate_length
            max_input_length = self.generator_cfg.max_input_length
            sample_counts: dict[tuple[str, int], int] = {}
            sample_indices = []
            for env_extra in env_extras:
                extra_info = env_extra.get("extra_info") or {}
                task_id = str(extra_info.get("task_id") or Path(str(extra_info.get("task_dir", "unknown"))).name)
                schedule_update = int(extra_info.get("schedule_update", 0))
                key = (task_id, schedule_update)
                sample_indices.append(sample_counts.get(key, 0))
                sample_counts[key] = sample_counts.get(key, 0) + 1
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
            target_calls = sum(len(row["rollout_sampling_seeds"]) for row in rows)
            critic_calls = sum(int(row.get("critic_model_call_attempts", 0)) for row in rows)
            critic_batches = len(
                {row["critic_model_batch_id"] for row in rows if row.get("critic_model_batch_id")}
            )
            self._pilot_counters["critic_model_call_attempts"] += critic_calls
            self._pilot_counters["critic_model_batch_attempts"] += critic_batches
            metrics = {
                "generate/min_num_tokens": min(len(row["response_ids"]) for row in rows),
                "generate/max_num_tokens": max(len(row["response_ids"]) for row in rows),
                "generate/avg_num_tokens": sum(len(row["response_ids"]) for row in rows) / len(rows),
                "pilot/target_model_call_attempts": target_calls,
                "pilot/target_model_reward_rollouts": len(rows),
                "pilot/critic_model_call_attempts": critic_calls,
                "pilot/critic_model_batch_attempts": critic_batches,
                "pilot/target_model_call_attempts_cumulative": self._pilot_counters[
                    "target_model_call_attempts"
                ],
                "pilot/target_model_reward_rollouts_cumulative": self._pilot_counters[
                    "target_model_reward_rollouts"
                ],
                "pilot/critic_model_call_attempts_cumulative": self._pilot_counters[
                    "critic_model_call_attempts"
                ],
                "pilot/critic_model_batch_attempts_cumulative": self._pilot_counters[
                    "critic_model_batch_attempts"
                ],
            }
            self._write_pilot_accounting_event(
                {
                    "event": "rollout_batch_completed",
                    "condition": self.turn_credit_condition,
                    "target_model_call_attempts": target_calls,
                    "target_model_reward_rollouts": len(rows),
                    "critic_model_call_attempts": critic_calls,
                    "critic_model_batch_attempts": critic_batches,
                    "target_model_call_attempts_cumulative": self._pilot_counters[
                        "target_model_call_attempts"
                    ],
                    "target_model_reward_rollouts_cumulative": self._pilot_counters[
                        "target_model_reward_rollouts"
                    ],
                    "critic_model_call_attempts_cumulative": self._pilot_counters[
                        "critic_model_call_attempts"
                    ],
                    "critic_model_batch_attempts_cumulative": self._pilot_counters[
                        "critic_model_batch_attempts"
                    ],
                }
            )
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
                "rollout_metrics": metrics,
            }

    return InstrumentedGenerator


def install_pilot_vllm_actor() -> None:
    """Expose exact vLLM token-count/finish metadata without changing teardown."""

    import ray
    import skyrl_train.inference_engines.vllm.vllm_engine as vllm_module
    from formal_v22_stage0a_action_format import exact_engine_metadata

    base_class = vllm_module.VLLMInferenceEngine
    async_base_class = vllm_module.AsyncVLLMInferenceEngine

    class PilotVLLMInferenceEngine(base_class):
        def _postprocess_outputs(self, outputs):
            result = super()._postprocess_outputs(outputs)
            counts, details = exact_engine_metadata(outputs)
            result["generated_token_counts"] = counts
            result["engine_stop_details"] = details
            return result

    class PilotAsyncVLLMInferenceEngine(async_base_class):
        def _postprocess_outputs(self, outputs):
            result = super()._postprocess_outputs(outputs)
            counts, details = exact_engine_metadata(outputs)
            result["generated_token_counts"] = counts
            result["engine_stop_details"] = details
            return result

    vllm_module.VLLMRayActor = ray.remote(PilotVLLMInferenceEngine)
    vllm_module.AsyncVLLMRayActor = ray.remote(PilotAsyncVLLMInferenceEngine)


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

    def _cleanup_old_checkpoints(self):
        """Ledger the exact superseded run-local checkpoints before SkyRL removes them."""
        from pathlib import Path

        keep = int(self.cfg.trainer.max_ckpts_to_keep)
        if keep < 0:
            return super()._cleanup_old_checkpoints()
        root = Path(str(self.cfg.trainer.ckpt_path)).resolve()
        latest_file = root / "latest_ckpt_global_step.txt"
        current = root / f"global_step_{int(self.global_step)}"
        if not latest_file.is_file() or int(latest_file.read_text(encoding="utf-8").strip()) != int(self.global_step):
            raise RuntimeError("refusing checkpoint cleanup without a verified latest-step pointer")
        if not (current / "policy").is_dir() or not (current / "trainer_state.pt").is_file():
            raise RuntimeError("refusing checkpoint cleanup before the current resumable checkpoint is present")

        checkpoints = sorted(
            (
                path
                for path in root.glob("global_step_*")
                if path.is_dir()
                and path.name.removeprefix("global_step_").isdigit()
                and int(path.name.removeprefix("global_step_")) <= int(self.global_step)
            ),
            key=lambda path: int(path.name.removeprefix("global_step_")),
            reverse=True,
        )
        superseded = checkpoints[keep:]
        inventory = []
        for checkpoint in superseded:
            files = [
                {
                    "relative_path": item.relative_to(checkpoint).as_posix(),
                    "bytes": item.stat().st_size,
                }
                for item in sorted(checkpoint.rglob("*"))
                if item.is_file()
            ]
            inventory.append(
                {
                    "path": str(checkpoint),
                    "bytes": sum(item["bytes"] for item in files),
                    "file_count": len(files),
                    "file_inventory_sha256": hashlib.sha256(
                        json.dumps(files, sort_keys=True, separators=(",", ":")).encode("utf-8")
                    ).hexdigest(),
                }
            )
        if inventory:
            self._append_pilot_accounting_event(
                {
                    "event": "superseded_checkpoint_deletion_authorized",
                    "global_step": int(self.global_step),
                    "latest_checkpoint_verified": True,
                    "latest_step_pointer": str(latest_file),
                    "latest_checkpoint_path": str(current),
                    "retention_count": keep,
                    "exact_targets": inventory,
                }
            )
        super()._cleanup_old_checkpoints()
        remaining = [item["path"] for item in inventory if Path(item["path"]).exists()]
        if remaining:
            raise RuntimeError(f"checkpoint cleanup did not remove the exact ledgered targets: {remaining}")
        if inventory:
            self._append_pilot_accounting_event(
                {
                    "event": "superseded_checkpoint_deletion_completed",
                    "global_step": int(self.global_step),
                    "exact_paths": [item["path"] for item in inventory],
                }
            )

    def train(self):
        result = super().train()
        if bool(self.cfg.trainer.get("turn_credit", {}).get("save_final_export", False)):
            self.save_models()
            self._append_pilot_accounting_event(
                {
                    "event": "final_semantic_export_written",
                    "global_step": int(self.global_step),
                    "export_path": str(self.cfg.trainer.export_path),
                }
            )
        return result

    def convert_to_training_input(self, generator_output, uids, teacher_prompts=None, oracle_guidelines=None):
        condition = task96_assert_hindsight_method(self.cfg)
        training_input = super().convert_to_training_input(
            generator_output, uids, teacher_prompts=teacher_prompts, oracle_guidelines=oracle_guidelines
        )
        training_input.metadata["turn_metadata"] = generator_output.get("turn_metadata", [])
        training_input.metadata["turn_credit_condition"] = condition
        training_input.metadata["turn_credit_seed"] = int(self.cfg.trainer.seed)
        if str(self.cfg.turn_credit.condition) in ("pure_rlsd", "hierarchical"):
            if teacher_prompts is None or oracle_guidelines is None:
                raise ValueError("RLSD arm requires teacher prompts and frozen guidelines")
            _ensure_teacher_target_identity_metadata(training_input, generator_output)
            if str(self.cfg.turn_credit.condition) == "hierarchical":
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
        from terminal_rlsd import build_trajectory_provenance
        from terminal_rlsd.hindsight_credit import HindsightCreditConfig

        metadata = data.metadata.get("turn_metadata") or []
        condition = str(data.metadata.get("turn_credit_condition", "baseline"))
        if len(metadata) != int(data["advantages"].shape[0]):
            raise ValueError("turn provenance count does not match training batch")
        teacher_target_rows = data.metadata.get("teacher_target_response_ids")
        if condition in ("pure_rlsd", "hierarchical") and teacher_target_rows is None:
            raise ValueError(f"{condition} arm is missing teacher target identity metadata")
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
            if condition in ("pure_rlsd", "hierarchical"):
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
                    teacher_target_response_ids=(
                        response_ids if condition in ("pure_rlsd", "hierarchical") else None
                    ),
                    metadata={
                        "critic_valid": row.get("critic_valid"),
                        "critic_fallback_reason": row.get("critic_fallback_reason"),
                        "critic_scores": [turn.get("critic_score") for turn in row["turns"]],
                        "critic_uncertainties": [
                            float(item["uncertainty"]) for item in (row.get("critic_records") or [])
                        ],
                        "critic_parse_valid": row.get("critic_parse_valid"),
                        "critic_parse_error": row.get("critic_parse_error"),
                        "critic_expected_record_count": row.get("critic_expected_record_count"),
                        "critic_actual_record_count": row.get("critic_actual_record_count"),
                        "critic_raw_response_sha256": row.get("critic_raw_response_sha256"),
                        "critic_raw_response_byte_length": row.get("critic_raw_response_byte_length"),
                        "critic_generated_token_count": row.get("critic_generated_token_count"),
                        "critic_request_max_tokens": row.get("critic_request_max_tokens"),
                        "critic_finish_reason": row.get("critic_finish_reason"),
                        "critic_engine_stop_details": row.get("critic_engine_stop_details"),
                        "critic_guided_decoding_schema_sha256": row.get("critic_guided_decoding_schema_sha256"),
                        "target_model_call_attempts": len(row.get("rollout_sampling_seeds") or []),
                        "critic_model_call_attempts": int(row.get("critic_model_call_attempts", 0)),
                        "critic_model_batch_id": row.get("critic_model_batch_id"),
                        "schedule_update": row.get("schedule_update"),
                        "sample_index": row.get("sample_index"),
                        "rollout_sampling_seeds": row.get("rollout_sampling_seeds"),
                        "hierarchical_token_sign_source": "A_turn" if condition == "hierarchical" else None,
                    },
                )
            )

        if condition in ("grpo", "pure_rlsd"):
            turn_advantages = {
                (record.rollout_id, turn.turn_index): record.trajectory_advantage
                for record in records
                for turn in record.turns
            }
            diagnostics = {
                "condition": condition,
                "turn_count": sum(len(record.turns) for record in records),
                "nontrivial_turn_variation": False,
                "turn_advantage_range_mean": 0.0,
                "critic_fallback_count": 0,
            }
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
            turn_advantage_ranges = []
            for group_id in {record.group_id for record in records}:
                group_values = [
                    float(turn_advantages[(record.rollout_id, turn.turn_index)])
                    for record in records
                    if record.group_id == group_id
                    for turn in record.turns
                ]
                if group_values:
                    turn_advantage_ranges.append(max(group_values) - min(group_values))
            diagnostics = {
                "condition": condition,
                "turn_count": sum(len(record.turns) for record in records),
                "nontrivial_turn_variation": any(value > 1e-6 for value in turn_advantage_ranges),
                "critic_fallback_count": fallback_count,
                "critic_score_range_mean": sum(score_ranges) / max(1, len(score_ranges)),
                "turn_advantage_range_mean": sum(turn_advantage_ranges) / max(1, len(turn_advantage_ranges)),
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
                if condition in ("hindsight", "hierarchical"):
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
        diagnostics.update(
            {
                "target_model_call_attempts": sum(
                    len(row.get("rollout_sampling_seeds") or []) for row in metadata
                ),
                "target_model_reward_rollouts": len(metadata),
                "critic_model_call_attempts": sum(
                    int(row.get("critic_model_call_attempts", 0)) for row in metadata
                ),
                "critic_model_batch_attempts": len(
                    {row["critic_model_batch_id"] for row in metadata if row.get("critic_model_batch_id")}
                ),
                # This is an expectation only; actual counts are written at
                # the teacher model-call site in the pinned SkyRL worker.
                "teacher_forward_sequences_expected": len(records)
                if bool(self.cfg.trainer.get("terminal_rlsd", {}).get("enabled", False))
                else 0,
            }
        )
        data.metadata["turn_credit_diagnostics"] = dict(diagnostics)
        if condition == "hierarchical":
            data.metadata["turn_credit_records"] = [record.to_dict() for record in records]
            data.metadata["turn_credit_values"] = [
                [float(turn_advantages[(record.rollout_id, turn.turn_index)]) for turn in record.turns]
                for record in records
            ]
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
            handle.flush()
            os.fsync(handle.fileno())

    def compute_advantages_and_returns(self, data):
        condition = task96_assert_hindsight_method(self.cfg, require_strict_gate=True)
        metadata_condition = data.metadata.get("turn_credit_condition")
        if metadata_condition != condition:
            raise RuntimeError(
                "Task96 method identity mismatch before advantage/optimizer path: "
                f"training_metadata={metadata_condition!r}, configured={condition!r}"
            )
        data = super().compute_advantages_and_returns(data)
        data, records, diagnostics = self._apply_turn_credit(data)
        self._write_provenance(
            self.cfg.trainer.turn_credit.get("provenance_path"), records, diagnostics, self.global_step
        )
        if condition == "hindsight":
            # Provenance is already flushed and fsynced before this gate can
            # return or raise, and SkyRL calls this method before optimization.
            errors = _task95_hindsight_batch_gate_errors(records, diagnostics)
            self._append_pilot_accounting_event(
                {
                    "event": "task95_hindsight_pre_optimizer_gate_failed"
                    if errors
                    else "task95_hindsight_pre_optimizer_gate_passed",
                    "condition": condition,
                    "global_step": int(self.global_step),
                    "rollout_ids": [str(record.rollout_id) for record in records],
                    "critic_valid_rows": sum(
                        1 for record in records if (record.metadata or {}).get("critic_valid") is True
                    ),
                    "critic_fallback_count": int(diagnostics.get("critic_fallback_count", -1)),
                    "turn_credit_diagnostics": dict(diagnostics),
                    "errors": errors,
                    "optimizer_updates_before_gate": 0,
                }
            )
            if errors:
                raise RuntimeError("Task95 Hindsight pre-optimizer method gate failed: " + "; ".join(errors))
        return data

    def train_critic_and_policy(self, data):
        result = super().train_critic_and_policy(data)
        turn_rows = data.metadata.get("turn_metadata") or []
        condition = str(data.metadata.get("turn_credit_condition", "grpo"))
        diagnostics = data.metadata.get("turn_credit_diagnostics") or {}
        update_steps = result.get("policy_update_steps")
        if update_steps is None:
            self._append_pilot_accounting_event(
                {
                    "event": "optimizer_update_accounting_unknown",
                    "condition": condition,
                    "global_step": int(self.global_step),
                    "training_sequences": len(turn_rows),
                }
            )
            raise RuntimeError("SkyRL returned no optimizer-step count; accounting is not auditable")
        if int(round(float(update_steps))) != 1:
            raise RuntimeError(
                "Monday pilot requires exactly one optimizer update per frozen schedule batch; "
                f"SkyRL reported policy_update_steps={update_steps!r}"
            )
        terminal_rlsd_enabled = bool(self.cfg.trainer.get("terminal_rlsd", {}).get("enabled", False))
        if terminal_rlsd_enabled != (condition in ("pure_rlsd", "hierarchical")):
            raise RuntimeError(
                f"teacher-forward enablement does not match frozen arm {condition}: "
                f"enabled={terminal_rlsd_enabled}"
            )
        if condition == "hindsight" and not bool(diagnostics.get("nontrivial_turn_variation")):
            raise RuntimeError("HINDSIGHT method gate has no nontrivial turn-credit variation")
        if condition == "hierarchical" and not bool(diagnostics.get("nontrivial_turn_variation")):
            raise RuntimeError("HINDSIGHT_RLSD method gate has no nontrivial turn-credit variation")
        critic_calls = int(diagnostics.get("critic_model_call_attempts", 0))
        if condition in ("grpo", "pure_rlsd") and critic_calls != 0:
            raise RuntimeError(f"{condition} must not call the Hindsight critic; observed {critic_calls}")
        if condition in ("hindsight", "hierarchical") and critic_calls < len(turn_rows):
            raise RuntimeError(
                f"{condition} requires a completed post-hoc critic request for each rollout; "
                f"observed {critic_calls} for {len(turn_rows)} rollouts"
            )
        if condition == "grpo" and terminal_rlsd_enabled:
            raise RuntimeError("GRPO must not execute the RLSD teacher-token transform")
        if condition == "hindsight" and terminal_rlsd_enabled:
            raise RuntimeError("HINDSIGHT must not execute the RLSD teacher-token transform")
        if terminal_rlsd_enabled:
            identity_fields = (
                "terminal_rlsd/teacher_target_ids_equal_student",
                "terminal_rlsd/teacher_tensor_target_ids_equal_student",
                "terminal_rlsd/student_tensor_response_ids_equal_sampled",
                "terminal_rlsd/identity_verified_pre_optimizer",
            )
            missing_identity = [
                key
                for key in identity_fields
                if result.get(key) is None or float(result.get(key)) < 0.999999
            ]
            if missing_identity:
                raise RuntimeError(
                    "policy worker did not verify exact teacher/student target identity "
                    f"before optimizer update: {missing_identity}"
                )
            observation_zero = result.get("terminal_rlsd/observation_actor_loss_mask_zero")
            if observation_zero is None or float(observation_zero) < 0.999999:
                raise RuntimeError("RLSD observation/non-action positions did not remain zero-credit")
            actor_mask_verified = result.get("terminal_rlsd/actor_mask_verified_pre_optimizer")
            if actor_mask_verified is None or float(actor_mask_verified) < 0.999999:
                raise RuntimeError("RLSD actor-mask evidence was not verified before parent policy training")
            source_mask_match = result.get(
                "terminal_rlsd/experience_loss_mask_matches_rollout_metadata"
            )
            if source_mask_match is None or float(source_mask_match) < 0.999999:
                raise RuntimeError("RLSD Experience.loss_mask did not match row-aligned rollout provenance")
            observation_count = result.get("terminal_rlsd/observation_nonaction_token_count")
            if observation_count is None or float(observation_count) <= 0.0:
                raise RuntimeError("RLSD actor-mask gate observed no response observation/non-action tokens")
            for metric_name in (
                "terminal_rlsd/nonresponse_actor_loss_nonzero_count",
                "terminal_rlsd/observation_actor_loss_nonzero_count",
                "terminal_rlsd/max_abs_loss_mask_on_observation",
            ):
                metric_value = result.get(metric_name)
                if metric_value is None or float(metric_value) != 0.0:
                    raise RuntimeError(
                        "RLSD actor-mask evidence reports a nonzero or missing exclusion metric: "
                        f"{metric_name}={metric_value!r}"
                    )
            if condition in ("pure_rlsd", "hierarchical"):
                token_variation = result.get("terminal_rlsd/nontrivial_token_weight_variation")
                if token_variation is None or float(token_variation) <= 0.0:
                    raise RuntimeError(
                        f"{condition} gate has no observed nontrivial teacher-token reweighting"
                    )
            if condition == "hierarchical":
                token_advantage_variation = result.get("terminal_rlsd/nontrivial_token_variation")
                if token_advantage_variation is None or float(token_advantage_variation) <= 0.0:
                    raise RuntimeError("HINDSIGHT_RLSD gate has no nontrivial A_turn-signed token advantage variation")
                sign_source = result.get("terminal_rlsd/sign_source_A_turn")
                if sign_source is None or float(sign_source) < 0.999999:
                    raise RuntimeError("HINDSIGHT_RLSD token direction was not verified as A_turn")
        return result

    def _append_pilot_accounting_event(self, event: dict[str, Any]) -> None:
        path = Path(str(self.cfg.trainer.turn_credit.accounting_path))
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())


def build_experiment_classes():
    from skyrl_train.entrypoints.main_base import BasePPOExp, create_ray_wrapped_inference_engines_from_config
    from skyrl_train.inference_engines.inference_engine_client import InferenceEngineClient
    from skyrl_train.trainer import RayPPOTrainer
    from omegaconf import OmegaConf
    from formal_v22_stage0a_action_format import InstrumentedInferenceEngineClient

    class TurnCreditTrainer(TurnCreditTrainerMixin, RayPPOTrainer):
        pass

    class TurnCreditInferenceEngineClient(InstrumentedInferenceEngineClient, InferenceEngineClient):
        """Retain exact token metadata while preserving SkyRL weight-sync APIs."""

        pass

    generator_cls_holder: dict[str, Any] = {}

    class TurnCreditExp(BasePPOExp):
        """Task-14 experiment with sequential hindsight critic lifecycle.

        Arm C deliberately destroys the student vLLM actor/placement group
        before creating the frozen critic, then recreates the student engine
        before returning the batch to SkyRL.  This changes only resource
        lifetime, not the rollout, critic prompt, transform, or optimizer.
        """

        def get_tokenizer(self, padding_side="left"):
            from formal_v22_stage0a_action_format import ModeAwareTokenizer

            tokenizer = super().get_tokenizer(padding_side=padding_side)
            return ModeAwareTokenizer(tokenizer, "current_thinking")

        def get_train_dataset(self):
            # The Stage0A mode-aware tokenizer is a proxy around a fast
            # tokenizer.  The pinned BasePPOExp hard-codes eight dataset
            # filter workers; dill recursively probes this proxy before its
            # wrapped tokenizer is restored.  A single process preserves the
            # exact prompt/tokenization semantics and avoids that unsafe
            # serialization path for this four-row DEV gate and 36-row pilot.
            from skyrl_train.dataset.dataset import PromptDataset

            dataset = PromptDataset(
                self.cfg.data.train_data,
                self.tokenizer,
                self.cfg.trainer.max_prompt_length,
                num_workers=1,
            )
            if len(dataset) < int(self.cfg.trainer.train_batch_size):
                raise RuntimeError(
                    "Monday pilot training dataset is smaller than the frozen train batch: "
                    f"{len(dataset)} < {self.cfg.trainer.train_batch_size}"
                )
            return dataset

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
                critic_cfg.generator.inference_engine_tensor_parallel_size = int(
                    self.cfg.generator.inference_engine_tensor_parallel_size
                )
                critic_cfg.generator.gpu_memory_utilization = float(self.cfg.generator.gpu_memory_utilization)
                critic_cfg.generator.max_num_batched_tokens = 1024
                critic_cfg.generator.max_num_seqs = 4
                critic_cfg.generator.enforce_eager = True
                critic_cfg.generator.enable_prefix_caching = False
                rows_by_turn_count: dict[int, list[dict[str, Any]]] = defaultdict(list)
                for row in rows:
                    rows_by_turn_count[len(row["turns"])].append(row)
                prompt_ids_by_rollout: dict[str, list[int]] = {}
                for row in rows:
                    prompt_ids_by_rollout[str(row["rollout_id"])] = _ids(
                        self.tokenizer.apply_chat_template(
                            row["critic_prompt"],
                            add_generation_prompt=True,
                            tokenize=True,
                        )
                    )

                model_path = _configure_task95_hindsight_critic_model(critic_cfg)
                model_config_path = model_path / "config.json"
                model_config_bytes = model_config_path.read_bytes()
                model_config_sha = hashlib.sha256(model_config_bytes).hexdigest()
                expected_config_sha = os.environ["TASK95_HINDSIGHT_CRITIC_CONFIG_SHA256"]
                if model_config_sha != expected_config_sha:
                    raise RuntimeError(
                        "Task95 Task16 critic config changed after the sealed preflight: "
                        f"{model_config_sha} != {expected_config_sha}"
                    )
                model_config = json.loads(model_config_bytes.decode("utf-8"))
                if model_config.get("model_type") != "qwen3":
                    raise RuntimeError("Hindsight critic local model config is not Qwen3")
                critic_hub_repo_id = os.environ["TASK95_HINDSIGHT_CRITIC_HUB_REPO_ID"]
                critic_hub_revision = os.environ["TASK95_HINDSIGHT_CRITIC_HUB_REVISION"]
                _validate_task95_critic_hub_identity(critic_hub_repo_id, critic_hub_revision)
                supported_context_tokens = int(model_config["max_position_embeddings"])
                critic_input_capacity, maximum_prompt_tokens = _hindsight_critic_input_capacity(
                    [len(ids) for ids in prompt_ids_by_rollout.values()],
                    supported_context_tokens,
                )
                critic_cfg.generator.max_input_length = critic_input_capacity
                critic_cfg.generator.sampling_params.max_generate_length = (
                    HINDSIGHT_CRITIC_MAX_GENERATE_TOKENS
                )
                self._append_pilot_accounting_event(
                    {
                        "event": "hindsight_critic_context_budget_preflight",
                        "model_path": str(model_path),
                        "model_config_sha256": model_config_sha,
                        "model_tree_sha256": os.environ["TASK95_HINDSIGHT_CRITIC_TREE_SHA256"],
                        "hub_repo_id": critic_hub_repo_id,
                        "hub_revision": critic_hub_revision,
                        "policy_model_path": str(TASK95_M2_POLICY_MODEL_ROOT),
                        "critic_source_contract": "Task16 frozen Qwen3-8B path; student and KL reference remain M2",
                        "supported_context_tokens": supported_context_tokens,
                        "maximum_prompt_tokens": maximum_prompt_tokens,
                        "critic_max_input_length": critic_input_capacity,
                        "critic_max_generate_length": HINDSIGHT_CRITIC_MAX_GENERATE_TOKENS,
                    }
                )
                critic_pg = self._make_engine_pg(critic_cfg)
                critic_engines = create_ray_wrapped_inference_engines_from_config(
                    critic_cfg, critic_pg, self.tokenizer
                )
                critic_client = TurnCreditInferenceEngineClient(critic_engines)
                for turn_count, grouped_rows in rows_by_turn_count.items():
                    # The schema is identical to the frozen strict parser contract.
                    # Rows are grouped because each request batch must use the exact
                    # expected array length for its own completed trajectory.
                    critic_prompts = [prompt_ids_by_rollout[str(row["rollout_id"])] for row in grouped_rows]
                    if any(len(prompt_ids) > int(critic_cfg.generator.max_input_length) for prompt_ids in critic_prompts):
                        raise RuntimeError("Hindsight critic prompt exceeds the frozen context budget; refusing truncation")
                    critic_schema = _hindsight_critic_schema(turn_count)
                    request_sampling_params = _hindsight_critic_sampling_params(
                        GuidedDecodingParams(json=critic_schema)
                    )
                    critic_input = InferenceEngineInput(
                        prompt_token_ids=critic_prompts,
                        trajectory_ids=[f"critic-{row['rollout_id']}" for row in grouped_rows],
                        sampling_params=request_sampling_params,
                    )
                    batch_id = f"turn_count:{turn_count}"
                    for row in grouped_rows:
                        row["critic_model_call_attempts"] += 1
                        row["critic_model_batch_id"] = batch_id
                    self._append_pilot_accounting_event(
                        {
                            "event": "hindsight_critic_generation_request_attempt",
                            "turn_count": turn_count,
                            "prompt_count": len(grouped_rows),
                            "trajectory_ids": [row["rollout_id"] for row in grouped_rows],
                        }
                    )
                    critic_output = await critic_client.generate(critic_input)
                    self._append_pilot_accounting_event(
                        {
                            "event": "hindsight_critic_generation_batch_completed",
                            "turn_count": turn_count,
                            "prompt_count": len(grouped_rows),
                            "trajectory_ids": [row["rollout_id"] for row in grouped_rows],
                        }
                    )
                    output_fields = (
                        "responses",
                        "stop_reasons",
                        "generated_token_counts",
                        "engine_stop_details",
                    )
                    responses = critic_output.get("responses")
                    if (
                        not isinstance(responses, Sequence)
                        or isinstance(responses, (str, bytes))
                        or len(responses) != len(grouped_rows)
                    ):
                        raise RuntimeError("Hindsight critic output lacks exact per-row raw responses")
                    metadata_values: dict[str, Sequence[Any] | None] = {"responses": responses}
                    missing_fields: list[str] = []
                    for field in output_fields[1:]:
                        values = critic_output.get(field)
                        if (
                            not isinstance(values, Sequence)
                            or isinstance(values, (str, bytes))
                            or len(values) != len(grouped_rows)
                        ):
                            metadata_values[field] = None
                            missing_fields.append(field)
                        else:
                            metadata_values[field] = values
                    schema_sha256 = _hindsight_critic_schema_sha256(critic_schema)
                    request_max_tokens = int(request_sampling_params["max_tokens"])
                    for index, row in enumerate(grouped_rows):
                        response = critic_output["responses"][index]
                        raw_response = str(response)
                        generated_tokens = metadata_values["generated_token_counts"]
                        stop_reasons = metadata_values["stop_reasons"]
                        stop_details = metadata_values["engine_stop_details"]
                        generated_token_count = (
                            int(generated_tokens[index]) if generated_tokens is not None else None
                        )
                        finish_reason = stop_reasons[index] if stop_reasons is not None else None
                        engine_stop_details = stop_details[index] if stop_details is not None else None
                        raw_bytes = raw_response.encode("utf-8")
                        preparse_event = _hindsight_critic_preparse_evidence(
                            row=row,
                            turn_count=turn_count,
                            raw_response=raw_response,
                            generated_token_count=generated_token_count,
                            request_max_tokens=request_max_tokens,
                            finish_reason=finish_reason,
                            engine_stop_details=engine_stop_details,
                            schema_sha256=schema_sha256,
                            metadata_missing_fields=missing_fields,
                        )
                        self._append_pilot_accounting_event(preparse_event)
                    if missing_fields:
                        self._append_pilot_accounting_event(
                            {
                                "event": "hindsight_critic_generation_metadata_incomplete",
                                "turn_count": turn_count,
                                "prompt_count": len(grouped_rows),
                                "trajectory_ids": [row["rollout_id"] for row in grouped_rows],
                                "missing_fields": missing_fields,
                                "responses_persisted_before_failure": True,
                            }
                        )
                        raise RuntimeError(
                            "Hindsight critic generation metadata missing after raw response persistence: "
                            + ",".join(missing_fields)
                        )
                    for index, row in enumerate(grouped_rows):
                        raw_response = str(responses[index])
                        generated_token_count = int(metadata_values["generated_token_counts"][index])
                        finish_reason = metadata_values["stop_reasons"][index]
                        engine_stop_details = metadata_values["engine_stop_details"][index]
                        raw_bytes = raw_response.encode("utf-8")
                        row["critic_raw"] = raw_response.strip()
                        row["critic_raw_response_sha256"] = hashlib.sha256(raw_bytes).hexdigest()
                        row["critic_raw_response_byte_length"] = len(raw_bytes)
                        row["critic_generated_token_count"] = generated_token_count
                        row["critic_request_max_tokens"] = request_max_tokens
                        row["critic_finish_reason"] = finish_reason
                        row["critic_engine_stop_details"] = engine_stop_details
                        row["critic_guided_decoding_schema_sha256"] = schema_sha256
                        row["critic_expected_record_count"] = turn_count
                        row["critic_actual_record_count"] = None
                        row["critic_parse_valid"] = False
                        row["critic_parse_error"] = None
                        try:
                            row["critic_records"] = parse_hindsight_credit(
                                raw_response.strip(),
                                len(row["turns"]),
                                HindsightCreditConfig(beta=0.5, criticality_clip=1.0),
                            )
                            row["critic_actual_record_count"] = len(row["critic_records"])
                            row["critic_parse_valid"] = True
                            row["critic_parse_error"] = None
                            row["critic_valid"] = True
                        except Exception as exc:
                            row["critic_valid"] = False
                            row["critic_parse_valid"] = False
                            row["critic_parse_error"] = f"{type(exc).__name__}:{exc}"
                            row["critic_fallback_reason"] = row["critic_parse_error"]
                        self._append_pilot_accounting_event(
                            {
                                "event": "hindsight_critic_parse_completed",
                                "task_id": str(row["task_id"]),
                                "rollout_id": str(row["rollout_id"]),
                                "turn_count": turn_count,
                                "parse_valid": bool(row["critic_parse_valid"]),
                                "parse_error": row["critic_parse_error"],
                                "expected_record_count": turn_count,
                                "actual_record_count": row["critic_actual_record_count"],
                                "raw_response_sha256": row["critic_raw_response_sha256"],
                            }
                        )
            finally:
                await self._destroy_engine_bundle(critic_engines, critic_pg, "CRITIC")
                await self._restore_student_engines()

        def _append_pilot_accounting_event(self, event: dict[str, Any]) -> None:
            path = Path(str(self.cfg.trainer.turn_credit.accounting_path))
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, sort_keys=True) + "\n")
                handle.flush()
                os.fsync(handle.fileno())

        def _setup_trainer(self):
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

                def training_step(self, experience, global_step, local_step, accumulation_steps):
                    condition = task96_assert_hindsight_method(self.cfg, require_strict_gate=True)
                    terminal_rlsd_enabled = bool(
                        self.cfg.trainer.get("terminal_rlsd", {}).get("enabled", False)
                    )
                    identity_verified = False
                    actor_mask_evidence = None
                    if terminal_rlsd_enabled:
                        rows = _verify_worker_teacher_student_identity(experience)
                        accounting_path = self.cfg.trainer.get("turn_credit", {}).get("accounting_path")
                        if not accounting_path:
                            raise RuntimeError(
                                "RLSD worker identity verification requires an accounting_path"
                            )
                        import torch

                        _append_identity_evidence(
                            str(accounting_path),
                            {
                                "event": "teacher_student_identity_verified_pre_optimizer",
                                "condition": condition,
                                "global_step": int(global_step),
                                "local_microbatch_index": int(local_step),
                                "distributed_rank": int(torch.distributed.get_rank()),
                                "row_count": len(rows),
                                "teacher_target_ids_equal_student": True,
                                "teacher_tensor_target_ids_equal_student": True,
                                "student_tensor_response_ids_equal_sampled": True,
                                "rows": rows,
                            },
                        )
                        identity_verified = True
                        try:
                            actor_mask_evidence = _verify_worker_actor_loss_mask(experience)
                        except Exception as exc:
                            _append_identity_evidence(
                                str(accounting_path),
                                {
                                    "event": "actor_loss_mask_attestation_failed_pre_optimizer",
                                    "condition": condition,
                                    "global_step": int(global_step),
                                    "local_microbatch_index": int(local_step),
                                    "distributed_rank": int(torch.distributed.get_rank()),
                                    "error": str(exc),
                                    "evidence": getattr(exc, "evidence", {}),
                                },
                            )
                            raise
                        _append_identity_evidence(
                            str(accounting_path),
                            {
                                "event": "actor_loss_mask_verified_pre_optimizer",
                                "condition": condition,
                                "global_step": int(global_step),
                                "local_microbatch_index": int(local_step),
                                "distributed_rank": int(torch.distributed.get_rank()),
                                **actor_mask_evidence,
                            },
                        )

                    status = super().training_step(
                        experience,
                        global_step,
                        local_step,
                        accumulation_steps,
                    )
                    if terminal_rlsd_enabled:
                        if not identity_verified or actor_mask_evidence is None:
                            raise RuntimeError("RLSD worker reached parent training without pre-optimizer attestations")
                        status["terminal_rlsd/teacher_target_ids_equal_student"] = 1.0
                        status["terminal_rlsd/teacher_tensor_target_ids_equal_student"] = 1.0
                        status["terminal_rlsd/student_tensor_response_ids_equal_sampled"] = 1.0
                        status["terminal_rlsd/identity_verified_pre_optimizer"] = 1.0
                        status["terminal_rlsd/observation_actor_loss_mask_zero"] = 1.0
                        status["terminal_rlsd/actor_mask_verified_pre_optimizer"] = 1.0
                        status["terminal_rlsd/experience_loss_mask_matches_rollout_metadata"] = 1.0
                        status["terminal_rlsd/response_token_count"] = float(
                            actor_mask_evidence["response_token_count"]
                        )
                        status["terminal_rlsd/action_loss_token_count"] = float(
                            actor_mask_evidence["action_loss_token_count"]
                        )
                        status["terminal_rlsd/observation_nonaction_token_count"] = float(
                            actor_mask_evidence["observation_nonaction_token_count"]
                        )
                        status["terminal_rlsd/nonresponse_actor_loss_nonzero_count"] = float(
                            actor_mask_evidence["nonresponse_actor_loss_nonzero_count"]
                        )
                        status["terminal_rlsd/observation_actor_loss_nonzero_count"] = float(
                            actor_mask_evidence["observation_actor_loss_nonzero_count"]
                        )
                        status["terminal_rlsd/max_abs_loss_mask_on_observation"] = float(
                            actor_mask_evidence["max_abs_loss_mask_on_observation"]
                        )
                    return status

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
            self._student_client = TurnCreditInferenceEngineClient(self._student_engines)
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
            generator = generator_cls(
                generator_cfg=cfg.generator,
                skyrl_gym_cfg=cfg.environment.skyrl_gym,
                inference_engine_client=inference_engine_client,
                tokenizer=tokenizer,
                model_name=cfg.trainer.policy.model.path,
                condition=condition,
                seed=int(cfg.trainer.seed),
                lifecycle_manager=self if condition in ("hindsight", "hierarchical") else None,
                accounting_path=str(cfg.trainer.turn_credit.accounting_path),
            )
            if not generator.custom_chat_template:
                raise RuntimeError("Qwen3 Stage-0A assistant-token mask template is unavailable")
            if not bool(cfg.generator.use_conversation_multi_turn):
                raise RuntimeError("Monday pilot must preserve the H8 multi-turn tokenizer/mask path")
            return generator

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
    # Verify the same top-level path used by generator/trainer construction
    # and the nested path used by historical preflight/metadata before SkyRL
    # validates or initializes Ray. This is still model-free.
    task96_assert_hindsight_method(cfg, require_strict_gate=True)
    validate_cfg(cfg)
    initialize_ray(cfg)

    @ray.remote(num_cpus=1)
    def run(cfg):
        from skyrl_gym.envs import register
        from skyrl_gym.envs.registration import registry

        env_id = "termigen_formal_v23_h8_screen"
        env_entry = "n20_termigen_adapter:N20TermiGenSkyRLEnv"
        existing = registry.get(env_id)
        if existing is None:
            register(id=env_id, entry_point=env_entry)
        elif getattr(existing, "entry_point", None) != env_entry:
            raise RuntimeError(f"frozen H8 environment registry collision: {env_id}")
        install_pilot_vllm_actor()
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
