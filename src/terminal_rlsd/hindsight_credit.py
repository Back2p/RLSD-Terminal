"""Strict, bounded post-hoc turn-credit parsing and transformation.

The critic is an inference-only component.  Its output is deliberately kept
separate from the student rollout and is reduced to one bounded scalar per
environment turn before it can affect an actor loss.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class HindsightCreditConfig:
    beta: float = 0.5
    criticality_clip: float = 1.0
    score_min: float = -1.0
    score_max: float = 1.0
    uncertainty_min: float = 0.0
    uncertainty_max: float = 1.0
    eps: float = 1e-6

    def __post_init__(self) -> None:
        for name in ("beta", "criticality_clip", "score_min", "score_max", "uncertainty_min", "uncertainty_max", "eps"):
            if not math.isfinite(float(getattr(self, name))):
                raise ValueError(f"{name} must be finite")
        if self.beta < 0.0:
            raise ValueError("beta must be non-negative")
        if self.criticality_clip <= 0.0 or self.eps <= 0.0:
            raise ValueError("criticality_clip and eps must be positive")
        if self.score_min >= self.score_max:
            raise ValueError("score_min must be lower than score_max")
        if self.uncertainty_min > self.uncertainty_max:
            raise ValueError("uncertainty_min must not exceed uncertainty_max")


def parse_hindsight_credit(raw: str, expected_turn_count: int, config: HindsightCreditConfig) -> list[dict[str, float]]:
    """Parse exactly one strict JSON record for each ordered turn.

    The accepted wire format is a JSON array and nothing else.  Extra keys,
    duplicate/missing indices, non-finite numbers, and out-of-range values are
    rejected so the caller can apply the explicit episode-advantage fallback.
    """

    if expected_turn_count < 1:
        raise ValueError("expected_turn_count must be positive")
    value = json.loads(raw)
    if not isinstance(value, list) or len(value) != expected_turn_count:
        raise ValueError("critic output must be a JSON array with one record per turn")
    expected_keys = {"turn_index", "credit_score", "uncertainty"}
    result: list[dict[str, float]] = []
    seen: set[int] = set()
    for item in value:
        if not isinstance(item, dict) or set(item) != expected_keys:
            raise ValueError("critic record keys must be exactly turn_index, credit_score, uncertainty")
        turn_index = item["turn_index"]
        if isinstance(turn_index, bool) or not isinstance(turn_index, int):
            raise ValueError("turn_index must be an integer")
        if turn_index in seen or not 0 <= turn_index < expected_turn_count:
            raise ValueError("critic turn indices must be unique and contiguous")
        seen.add(turn_index)
        raw_score = item["credit_score"]
        raw_uncertainty = item["uncertainty"]
        if isinstance(raw_score, bool) or not isinstance(raw_score, (int, float)):
            raise ValueError("critic credit_score must be a JSON number")
        if isinstance(raw_uncertainty, bool) or not isinstance(raw_uncertainty, (int, float)):
            raise ValueError("critic uncertainty must be a JSON number")
        score = float(raw_score)
        uncertainty = float(raw_uncertainty)
        if not math.isfinite(score) or not config.score_min <= score <= config.score_max:
            raise ValueError("critic credit_score is non-finite or out of range")
        if not math.isfinite(uncertainty) or not config.uncertainty_min <= uncertainty <= config.uncertainty_max:
            raise ValueError("critic uncertainty is non-finite or out of range")
        result.append({"turn_index": float(turn_index), "credit_score": score, "uncertainty": uncertainty})
    result.sort(key=lambda row: int(row["turn_index"]))
    if [int(row["turn_index"]) for row in result] != list(range(expected_turn_count)):
        raise ValueError("critic turn indices must be contiguous and ordered")
    return result


def parse_hindsight_credit_response(
    response: Any,
    expected_turn_count: int,
    config: HindsightCreditConfig,
) -> dict[str, Any]:
    """Parse a production response without coercing its type or losing bytes.

    The strict wire parser remains the only authority for accepted scores. This
    wrapper records the actual response type and exact string/hash so a failed
    parse can be diagnosed after the rollout has ended. Only the same outer
    whitespace trimming used by the production caller is applied before JSON
    parsing.
    """

    response_type = f"{type(response).__module__}.{type(response).__qualname__}"
    if not isinstance(response, str):
        return {
            "response_type": response_type,
            "raw_response": None,
            "response_sha256": None,
            "parse_status": "INVALID",
            "parse_error_type": "TypeError",
            "parse_error": "Critic response must be a string",
            "records": None,
        }

    raw_response = response
    digest = hashlib.sha256(raw_response.encode("utf-8")).hexdigest()
    try:
        records = parse_hindsight_credit(raw_response.strip(), expected_turn_count, config)
    except Exception as exc:
        return {
            "response_type": response_type,
            "raw_response": raw_response,
            "response_sha256": digest,
            "parse_status": "INVALID",
            "parse_error_type": type(exc).__name__,
            "parse_error": str(exc),
            "records": None,
        }
    return {
        "response_type": response_type,
        "raw_response": raw_response,
        "response_sha256": digest,
        "parse_status": "VALID",
        "parse_error_type": None,
        "parse_error": None,
        "records": records,
    }


def estimate_hindsight_turn_credit(
    episode_advantages: Sequence[float],
    scores_by_trajectory: Mapping[str, Sequence[Mapping[str, float]]],
    trajectory_turn_counts: Mapping[str, int],
    config: HindsightCreditConfig,
) -> tuple[dict[tuple[str, int], float], dict[str, Any]]:
    """Apply the common outcome-preserving transform to valid critic scores.

    Invalid or missing records are fail-closed: the returned value for every
    turn is the original episode advantage and the diagnostic records a
    fallback.  ``episode_advantages`` is indexed by the sorted trajectory IDs
    supplied by ``scores_by_trajectory`` and is intentionally explicit at the
    call site to avoid accidental group reordering.
    """

    del trajectory_turn_counts  # counts are validated by the caller/parser
    trajectory_ids = list(scores_by_trajectory)
    if len(episode_advantages) != len(trajectory_ids):
        raise ValueError("episode_advantages and critic trajectories must have equal length")
    output: dict[tuple[str, int], float] = {}
    fallback_ids: list[str] = []
    for trajectory_id, episode_advantage in zip(trajectory_ids, episode_advantages):
        rows = scores_by_trajectory[trajectory_id]
        values = [float(row["credit_score"]) for row in rows]
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        std = math.sqrt(variance)
        for row in rows:
            turn_index = int(row["turn_index"])
            z = 0.0 if std < config.eps else (float(row["credit_score"]) - mean) / (std + config.eps)
            z = max(-config.criticality_clip, min(config.criticality_clip, z))
            value = float(episode_advantage) * (1.0 + config.beta * z)
            if not math.isfinite(value):
                fallback_ids.append(trajectory_id)
                break
            output[(trajectory_id, turn_index)] = value
        else:
            continue
        # Fail closed for the entire trajectory if one transformed value is invalid.
        for turn_index in range(len(rows)):
            output[(trajectory_id, turn_index)] = float(episode_advantage)

    return output, {
        "critic_trajectory_count": len(trajectory_ids),
        "critic_fallback_count": len(fallback_ids),
        "critic_fallback_trajectory_ids": fallback_ids,
        "critic_valid_ratio": 1.0 - len(fallback_ids) / max(1, len(trajectory_ids)),
        "critic_score_mean": (
            sum(float(row["credit_score"]) for rows in scores_by_trajectory.values() for row in rows)
            / max(1, sum(len(rows) for rows in scores_by_trajectory.values()))
        ),
        "critic_beta": config.beta,
        "critic_criticality_clip": config.criticality_clip,
    }


__all__ = [
    "HindsightCreditConfig",
    "parse_hindsight_credit",
    "parse_hindsight_credit_response",
    "estimate_hindsight_turn_credit",
]
