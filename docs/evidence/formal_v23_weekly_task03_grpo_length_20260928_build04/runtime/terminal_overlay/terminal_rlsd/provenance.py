"""Auditable trajectory -> turn -> action-token provenance.

This module is deliberately independent of SkyRL, Ray, CUDA, and model
imports.  The server-side rollout adapter supplies the flattened response,
SkyRL loss mask, and optional per-token log-probabilities; this module then
checks and serializes the mapping used by turn-credit estimators.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import math
from typing import Any, Mapping, Sequence


def _finite(value: float) -> bool:
    return math.isfinite(float(value))


def _tuple_ints(values: Sequence[int]) -> tuple[int, ...]:
    return tuple(int(value) for value in values)


def _tuple_floats(values: Sequence[float] | None) -> tuple[float, ...] | None:
    if values is None:
        return None
    result = tuple(float(value) for value in values)
    if not all(_finite(value) for value in result):
        raise ValueError("log-probabilities must be finite")
    return result


@dataclass(frozen=True)
class TurnProvenance:
    """One environment turn and its non-overlapping response-token spans.

    ``observation_start:end`` is the gap after this action and before the
    next action (or the end of the response).  It may contain chat-template
    wrapper tokens as well as environment observation tokens; those tokens
    are explicitly non-credit-bearing because their loss-mask values are 0.
    """

    turn_index: int
    action_start: int
    action_end: int
    observation_start: int
    observation_end: int
    action_token_ids: tuple[int, ...]
    observation_token_ids: tuple[int, ...]
    action_text: str | None = None
    environment_action_text: str | None = None
    observation_text: str | None = None
    student_log_probs: tuple[float, ...] | None = None
    teacher_log_probs: tuple[float, ...] | None = None
    mean_nll: float | None = None
    teacher_delta_mean: float | None = None
    teacher_student_deltas: tuple[float, ...] | None = None
    raw_token_weights: tuple[float, ...] | None = None
    clipped_token_weights: tuple[float, ...] | None = None
    effective_multipliers: tuple[float, ...] | None = None
    token_advantages: tuple[float, ...] | None = None
    critic_score: float | None = None
    critic_z: float | None = None
    turn_advantage: float | None = None
    critic_fallback: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "turn_index": self.turn_index,
            "action_start": self.action_start,
            "action_end": self.action_end,
            "observation_start": self.observation_start,
            "observation_end": self.observation_end,
            "action_token_ids": list(self.action_token_ids),
            "observation_token_ids": list(self.observation_token_ids),
            "action_text": self.action_text,
            "environment_action_text": self.environment_action_text,
            "observation_text": self.observation_text,
            "student_log_probs": None if self.student_log_probs is None else list(self.student_log_probs),
            "teacher_log_probs": None if self.teacher_log_probs is None else list(self.teacher_log_probs),
            "mean_nll": self.mean_nll,
            "teacher_delta_mean": self.teacher_delta_mean,
            "teacher_student_deltas": None
            if self.teacher_student_deltas is None
            else list(self.teacher_student_deltas),
            "raw_token_weights": None if self.raw_token_weights is None else list(self.raw_token_weights),
            "clipped_token_weights": (
                None if self.clipped_token_weights is None else list(self.clipped_token_weights)
            ),
            "effective_multipliers": (
                None if self.effective_multipliers is None else list(self.effective_multipliers)
            ),
            "token_advantages": None if self.token_advantages is None else list(self.token_advantages),
            "critic_score": self.critic_score,
            "critic_z": self.critic_z,
            "turn_advantage": self.turn_advantage,
            "critic_fallback": self.critic_fallback,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TurnProvenance":
        return cls(
            turn_index=int(payload["turn_index"]),
            action_start=int(payload["action_start"]),
            action_end=int(payload["action_end"]),
            observation_start=int(payload["observation_start"]),
            observation_end=int(payload["observation_end"]),
            action_token_ids=_tuple_ints(payload["action_token_ids"]),
            observation_token_ids=_tuple_ints(payload["observation_token_ids"]),
            action_text=payload.get("action_text"),
            environment_action_text=payload.get("environment_action_text"),
            observation_text=payload.get("observation_text"),
            student_log_probs=_tuple_floats(payload.get("student_log_probs")),
            teacher_log_probs=_tuple_floats(payload.get("teacher_log_probs")),
            mean_nll=None if payload.get("mean_nll") is None else float(payload["mean_nll"]),
            teacher_delta_mean=(
                None if payload.get("teacher_delta_mean") is None else float(payload["teacher_delta_mean"])
            ),
            teacher_student_deltas=_tuple_floats(payload.get("teacher_student_deltas")),
            raw_token_weights=_tuple_floats(payload.get("raw_token_weights")),
            clipped_token_weights=_tuple_floats(payload.get("clipped_token_weights")),
            effective_multipliers=_tuple_floats(payload.get("effective_multipliers")),
            token_advantages=_tuple_floats(payload.get("token_advantages")),
            critic_score=None if payload.get("critic_score") is None else float(payload["critic_score"]),
            critic_z=None if payload.get("critic_z") is None else float(payload["critic_z"]),
            turn_advantage=(
                None if payload.get("turn_advantage") is None else float(payload["turn_advantage"])
            ),
            critic_fallback=bool(payload.get("critic_fallback", False)),
        )


@dataclass(frozen=True)
class TrajectoryProvenance:
    """Complete identifiers, outcome, flattened response, and turn mapping."""

    task_id: str
    rollout_id: str
    group_id: str
    seed: int | None
    condition: str
    terminal_reward: float
    trajectory_advantage: float
    response_token_ids: tuple[int, ...]
    loss_mask: tuple[int, ...]
    turns: tuple[TurnProvenance, ...]
    termination_reason: str
    prefix_start: int = 0
    prefix_end: int = 0
    teacher_target_response_ids: tuple[int, ...] | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "task_id": self.task_id,
            "rollout_id": self.rollout_id,
            "group_id": self.group_id,
            "seed": self.seed,
            "condition": self.condition,
            "terminal_reward": self.terminal_reward,
            "trajectory_advantage": self.trajectory_advantage,
            "response_token_ids": list(self.response_token_ids),
            "loss_mask": list(self.loss_mask),
            "prefix_start": self.prefix_start,
            "prefix_end": self.prefix_end,
            "turns": [turn.to_dict() for turn in self.turns],
            "termination_reason": self.termination_reason,
            "teacher_target_response_ids": (
                None if self.teacher_target_response_ids is None else list(self.teacher_target_response_ids)
            ),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TrajectoryProvenance":
        result = cls(
            task_id=str(payload["task_id"]),
            rollout_id=str(payload["rollout_id"]),
            group_id=str(payload["group_id"]),
            seed=None if payload.get("seed") is None else int(payload["seed"]),
            condition=str(payload["condition"]),
            terminal_reward=float(payload["terminal_reward"]),
            trajectory_advantage=float(payload["trajectory_advantage"]),
            response_token_ids=_tuple_ints(payload["response_token_ids"]),
            loss_mask=_tuple_ints(payload["loss_mask"]),
            turns=tuple(TurnProvenance.from_dict(row) for row in payload["turns"]),
            termination_reason=str(payload["termination_reason"]),
            prefix_start=int(payload.get("prefix_start", 0)),
            prefix_end=int(payload.get("prefix_end", 0)),
            teacher_target_response_ids=(
                None
                if payload.get("teacher_target_response_ids") is None
                else _tuple_ints(payload["teacher_target_response_ids"])
            ),
            metadata=dict(payload.get("metadata", {})),
        )
        validate_provenance(result)
        return result


def _action_runs(loss_mask: Sequence[int]) -> list[tuple[int, int]]:
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for index, value in enumerate(list(loss_mask) + [0]):
        is_action = int(value) == 1
        if is_action and start is None:
            start = index
        elif not is_action and start is not None:
            runs.append((start, index))
            start = None
        if int(value) not in (0, 1):
            raise ValueError("loss_mask must contain only 0/1 values")
    return runs


def assert_teacher_targets_equal(student_response_ids: Sequence[int], teacher_target_response_ids: Sequence[int]) -> None:
    """Fail closed if a teacher scores a response different from the student sample."""

    if list(map(int, student_response_ids)) != list(map(int, teacher_target_response_ids)):
        raise ValueError("teacher target response IDs differ from student response IDs")


def build_trajectory_provenance(
    *,
    task_id: str,
    rollout_id: str,
    group_id: str,
    seed: int | None,
    condition: str,
    terminal_reward: float,
    trajectory_advantage: float,
    response_token_ids: Sequence[int],
    loss_mask: Sequence[int],
    termination_reason: str,
    action_texts: Sequence[str | None] | None = None,
    environment_action_texts: Sequence[str | None] | None = None,
    observation_texts: Sequence[str | None] | None = None,
    student_log_probs: Sequence[float] | None = None,
    teacher_log_probs: Sequence[float] | None = None,
    teacher_target_response_ids: Sequence[int] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> TrajectoryProvenance:
    """Construct and validate a provenance record from a flattened response.

    Every contiguous ``loss_mask=1`` run is one action span.  The gap after an
    action is stored as that turn's observation/template span, which makes the
    flattened ordering reconstructable without granting credit to the gap.
    """

    response = _tuple_ints(response_token_ids)
    mask = _tuple_ints(loss_mask)
    if len(response) != len(mask):
        raise ValueError("response_token_ids and loss_mask must have equal length")
    if not _finite(terminal_reward) or not _finite(trajectory_advantage):
        raise ValueError("reward and trajectory advantage must be finite")
    runs = _action_runs(mask)
    first_action = runs[0][0] if runs else len(response)
    action_texts = list(action_texts or [])
    environment_action_texts = list(environment_action_texts or [])
    observation_texts = list(observation_texts or [])
    for values, name in (
        (action_texts, "action_texts"),
        (environment_action_texts, "environment_action_texts"),
        (observation_texts, "observation_texts"),
    ):
        if values and len(values) != len(runs):
            raise ValueError(f"{name} must have one entry per action span")
    for values, name in ((student_log_probs, "student_log_probs"), (teacher_log_probs, "teacher_log_probs")):
        if values is not None and len(values) != len(response):
            raise ValueError(f"{name} must cover the flattened response")
        if values is not None and not all(_finite(value) for value in values):
            raise ValueError(f"{name} must contain finite values")
    if teacher_target_response_ids is not None:
        assert_teacher_targets_equal(response, teacher_target_response_ids)

    turns: list[TurnProvenance] = []
    for turn_index, (action_start, action_end) in enumerate(runs):
        observation_start = action_end
        observation_end = runs[turn_index + 1][0] if turn_index + 1 < len(runs) else len(response)
        action_lp = None if student_log_probs is None else _tuple_floats(student_log_probs[action_start:action_end])
        teacher_lp = None if teacher_log_probs is None else _tuple_floats(teacher_log_probs[action_start:action_end])
        mean_nll = None if action_lp is None else -sum(action_lp) / max(1, len(action_lp))
        delta_mean = None
        teacher_deltas = None
        if action_lp is not None and teacher_lp is not None:
            teacher_deltas = tuple(t - s for t, s in zip(teacher_lp, action_lp))
            delta_mean = sum(teacher_deltas) / max(1, len(action_lp))
        turns.append(
            TurnProvenance(
                turn_index=turn_index,
                action_start=action_start,
                action_end=action_end,
                observation_start=observation_start,
                observation_end=observation_end,
                action_token_ids=response[action_start:action_end],
                observation_token_ids=response[observation_start:observation_end],
                action_text=action_texts[turn_index] if action_texts else None,
                environment_action_text=(
                    environment_action_texts[turn_index] if environment_action_texts else None
                ),
                observation_text=observation_texts[turn_index] if observation_texts else None,
                student_log_probs=action_lp,
                teacher_log_probs=teacher_lp,
                mean_nll=mean_nll,
                teacher_delta_mean=delta_mean,
                teacher_student_deltas=teacher_deltas,
            )
        )

    result = TrajectoryProvenance(
        task_id=str(task_id),
        rollout_id=str(rollout_id),
        group_id=str(group_id),
        seed=seed,
        condition=str(condition),
        terminal_reward=float(terminal_reward),
        trajectory_advantage=float(trajectory_advantage),
        response_token_ids=response,
        loss_mask=mask,
        turns=tuple(turns),
        termination_reason=str(termination_reason),
        prefix_start=0,
        prefix_end=first_action,
        teacher_target_response_ids=None
        if teacher_target_response_ids is None
        else _tuple_ints(teacher_target_response_ids),
        metadata=dict(metadata or {}),
    )
    validate_provenance(result)
    return result


def validate_provenance(record: TrajectoryProvenance) -> None:
    """Check all span, mask, ID, finite-value, and round-trip invariants."""

    response = record.response_token_ids
    mask = record.loss_mask
    if len(response) != len(mask):
        raise AssertionError("response and loss mask lengths differ")
    if record.prefix_start != 0 or not (0 <= record.prefix_end <= len(response)):
        raise AssertionError("invalid prefix span")
    expected_runs = _action_runs(mask)
    actual_runs = [(turn.action_start, turn.action_end) for turn in record.turns]
    if actual_runs != expected_runs:
        raise AssertionError(f"action spans do not exactly match loss_mask: {actual_runs} != {expected_runs}")
    previous_end = record.prefix_end
    reconstructed = list(response[: record.prefix_end])
    for expected_turn_index, turn in enumerate(record.turns):
        if turn.turn_index != expected_turn_index:
            raise AssertionError("turn indices are not contiguous and ordered")
        if not (0 <= turn.action_start < turn.action_end <= turn.observation_start <= turn.observation_end <= len(response)):
            raise AssertionError("invalid turn span ordering")
        if turn.action_start < previous_end:
            raise AssertionError("overlapping or unordered turn spans")
        if any(value != 1 for value in mask[turn.action_start : turn.action_end]):
            raise AssertionError("action span contains non-action token")
        if any(value != 0 for value in mask[turn.observation_start : turn.observation_end]):
            raise AssertionError("observation/template span contains action token")
        if list(turn.action_token_ids) != list(response[turn.action_start : turn.action_end]):
            raise AssertionError("stored action IDs do not match flattened response")
        if list(turn.observation_token_ids) != list(response[turn.observation_start : turn.observation_end]):
            raise AssertionError("stored observation IDs do not match flattened response")
        reconstructed.extend(response[turn.action_start : turn.action_end])
        reconstructed.extend(response[turn.observation_start : turn.observation_end])
        previous_end = turn.observation_end
        action_length = turn.action_end - turn.action_start
        if turn.student_log_probs is not None and len(turn.student_log_probs) != action_length:
            raise AssertionError("student log-prob span length mismatch")
        if turn.teacher_log_probs is not None and len(turn.teacher_log_probs) != action_length:
            raise AssertionError("teacher log-prob span length mismatch")
        for values, name in (
            (turn.teacher_student_deltas, "teacher-student delta"),
            (turn.raw_token_weights, "raw token weight"),
            (turn.clipped_token_weights, "clipped token weight"),
            (turn.effective_multipliers, "effective multiplier"),
            (turn.token_advantages, "token advantage"),
        ):
            if values is not None and len(values) != action_length:
                raise AssertionError(f"{name} span length mismatch")
        for value, name in (
            (turn.critic_score, "critic score"),
            (turn.critic_z, "critic z"),
            (turn.turn_advantage, "turn advantage"),
        ):
            if value is not None and not _finite(value):
                raise AssertionError(f"{name} must be finite")
    if reconstructed != list(response):
        raise AssertionError("action/observation spans do not reconstruct flattened response")
    if record.teacher_target_response_ids is not None:
        assert_teacher_targets_equal(response, record.teacher_target_response_ids)


def attach_token_credit_evidence(
    record: TrajectoryProvenance,
    evidence_by_turn: Mapping[int, Mapping[str, Any]],
) -> TrajectoryProvenance:
    """Return a record with derived token-credit arrays attached compactly."""

    updated_turns = []
    for turn in record.turns:
        evidence = evidence_by_turn.get(turn.turn_index)
        if evidence is None:
            raise ValueError(f"missing token-credit evidence for turn {turn.turn_index}")
        required = (
            "teacher_student_delta",
            "raw_token_weight",
            "clipped_token_weight",
            "effective_multiplier",
            "token_advantage",
        )
        missing = [key for key in required if key not in evidence or evidence[key] is None]
        if missing:
            raise ValueError(f"missing token-credit evidence fields for turn {turn.turn_index}: {missing}")
        updated_turns.append(
            replace(
                turn,
                teacher_student_deltas=_tuple_floats(evidence.get("teacher_student_delta")),
                raw_token_weights=_tuple_floats(evidence.get("raw_token_weight")),
                clipped_token_weights=_tuple_floats(evidence.get("clipped_token_weight")),
                effective_multipliers=_tuple_floats(evidence.get("effective_multiplier")),
                token_advantages=_tuple_floats(evidence.get("token_advantage")),
                critic_score=(
                    None if evidence.get("critic_score") is None else float(evidence["critic_score"])
                ),
                critic_z=None if evidence.get("critic_z") is None else float(evidence["critic_z"]),
                turn_advantage=(
                    None if evidence.get("turn_advantage") is None else float(evidence["turn_advantage"])
                ),
                critic_fallback=bool(evidence.get("critic_fallback", False)),
            )
        )
    result = replace(record, turns=tuple(updated_turns))
    validate_provenance(result)
    return result


__all__ = [
    "TrajectoryProvenance",
    "TurnProvenance",
    "assert_teacher_targets_equal",
    "attach_token_credit_evidence",
    "build_trajectory_provenance",
    "validate_provenance",
]
