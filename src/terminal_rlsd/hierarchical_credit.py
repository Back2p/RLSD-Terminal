"""Frozen Task-15 trajectory -> turn -> token credit composition."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Mapping, Sequence

import torch

from .provenance import TrajectoryProvenance


@dataclass(frozen=True)
class HierarchicalCreditConfig:
    """Task-15 coefficients; these are deliberately not tunable here."""

    beta: float = 0.5
    turn_clip: float = 1.0
    eps: float = 1e-6
    lam: float = 0.5
    token_clip: float = 0.2

    def __post_init__(self) -> None:
        for name in ("beta", "turn_clip", "eps", "lam", "token_clip"):
            value = float(getattr(self, name))
            if not math.isfinite(value):
                raise ValueError(f"{name} must be finite")
        if self.beta < 0.0:
            raise ValueError("beta must be non-negative")
        if self.turn_clip <= 0.0 or self.eps <= 0.0:
            raise ValueError("turn_clip and eps must be positive")
        if not 0.0 <= self.lam <= 1.0:
            raise ValueError("lam must be in [0, 1]")
        if self.token_clip < 0.0 or self.token_clip >= 1.0:
            raise ValueError("token_clip must be in [0, 1)")


def _finite_tensor(value: torch.Tensor) -> bool:
    return bool(torch.isfinite(value.detach()).all().item())


def _turn_value(
    turn_advantages: Mapping[tuple[str, int], float], record: TrajectoryProvenance, turn_index: int
) -> float:
    key = (record.rollout_id, turn_index)
    if key not in turn_advantages:
        raise ValueError(f"missing turn advantage for {key}")
    value = float(turn_advantages[key])
    if not math.isfinite(value):
        raise ValueError(f"non-finite turn advantage for {key}")
    return value


def build_hierarchical_terminal_rlsd_advantages(
    teacher_log_probs: torch.Tensor,
    student_log_probs: torch.Tensor,
    episode_advantages: torch.Tensor,
    loss_mask: torch.Tensor,
    provenance: Sequence[TrajectoryProvenance],
    turn_advantages: Mapping[tuple[str, int], float],
    config: HierarchicalCreditConfig | None = None,
) -> tuple[torch.Tensor, dict[str, Any]]:
    """Compose frozen hindsight turn credit with RLSD token refinement.

    ``turn_advantages`` must already be produced by the validated hindsight
    transform.  The token direction is *always* ``sign(A_turn)``.  Returned
    values are zero outside action spans so observations/templates cannot
    receive credit even if a caller accidentally inspects the tensor before
    applying the actor loss mask.
    """

    config = config or HierarchicalCreditConfig()
    if not (teacher_log_probs.shape == student_log_probs.shape == episode_advantages.shape == loss_mask.shape):
        raise ValueError("teacher, student, episode advantages, and loss mask must share shape [B, L]")
    if teacher_log_probs.ndim != 2 or len(provenance) != teacher_log_probs.shape[0]:
        raise ValueError("provenance must have one record per [B, L] row")
    if not all(_finite_tensor(value) for value in (teacher_log_probs, student_log_probs, episode_advantages)):
        raise ValueError("teacher, student, and episode advantages must be finite")

    result = torch.zeros_like(episode_advantages).detach()
    evidence: list[dict[str, Any]] = []
    changed_from_turn = 0
    action_tokens = 0
    changed_token_weights = 0
    nontrivial_turn = False
    nontrivial_token = False
    zero_turn_preserved = True
    ownership_pass = True
    target_ids_pass = True

    for row_index, record in enumerate(provenance):
        if record.teacher_target_response_ids is None:
            raise ValueError(f"missing teacher target IDs for rollout {record.rollout_id}")
        if list(record.response_token_ids) != list(record.teacher_target_response_ids):
            target_ids_pass = False
            raise ValueError(f"teacher target IDs differ from student response IDs for {record.rollout_id}")
        row_evidence: list[dict[str, Any]] = []
        for turn in record.turns:
            start, end = turn.action_start, turn.action_end
            if turn.teacher_log_probs is None or turn.student_log_probs is None:
                raise ValueError(f"missing teacher/student log-prob span for {(record.rollout_id, turn.turn_index)}")
            if any(int(value) != 1 for value in loss_mask[row_index, start:end].detach().cpu().tolist()):
                ownership_pass = False
                raise ValueError(f"action span is not loss-masked for {(record.rollout_id, turn.turn_index)}")
            turn_advantage = _turn_value(turn_advantages, record, turn.turn_index)
            episode_value = float(episode_advantages[row_index, start].detach().item())
            nontrivial_turn = nontrivial_turn or abs(turn_advantage - episode_value) > config.eps
            zero_turn_preserved = zero_turn_preserved and (
                abs(turn_advantage) > config.eps or not bool(torch.any(result[row_index, start:end] != 0).item())
            )

            delta = (teacher_log_probs[row_index, start:end] - student_log_probs[row_index, start:end]).detach()
            sign_turn = torch.sign(torch.tensor(turn_advantage, dtype=delta.dtype, device=delta.device))
            raw_weight = torch.exp(sign_turn * delta)
            raw_weight = torch.nan_to_num(
                raw_weight,
                nan=1.0,
                posinf=1.0 + config.token_clip,
                neginf=0.0,
            )
            clipped_weight = torch.clamp(
                raw_weight, min=1.0 - config.token_clip, max=1.0 + config.token_clip
            )
            changed_token_weights += int((torch.abs(clipped_weight - 1.0) > config.eps).sum().item())
            effective_multiplier = (1.0 - config.lam) + config.lam * clipped_weight
            token_values = torch.as_tensor(turn_advantage, dtype=delta.dtype, device=delta.device) * effective_multiplier
            if not _finite_tensor(token_values):
                raise ValueError(f"non-finite token advantage for {(record.rollout_id, turn.turn_index)}")
            result[row_index, start:end] = token_values.detach().to(result.dtype)
            action_tokens += end - start
            changed = torch.abs(token_values - turn_advantage) > config.eps
            changed_from_turn += int(changed.sum().item())
            nontrivial_token = nontrivial_token or bool(changed.any().item())
            if abs(turn_advantage) <= config.eps:
                zero_turn_preserved = zero_turn_preserved and bool(torch.all(token_values.abs() <= config.eps).item())

            row_evidence.append(
                {
                    "turn_index": turn.turn_index,
                    "action_start": start,
                    "action_end": end,
                    "teacher_student_delta": delta.detach().cpu().tolist(),
                    "raw_token_weight": raw_weight.detach().cpu().tolist(),
                    "clipped_token_weight": clipped_weight.detach().cpu().tolist(),
                    "effective_multiplier": effective_multiplier.detach().cpu().tolist(),
                    "turn_advantage": turn_advantage,
                    "token_advantage": token_values.detach().cpu().tolist(),
                    "sign_source": "A_turn",
                }
            )
        evidence.append({"rollout_id": record.rollout_id, "turns": row_evidence})

    if not _finite_tensor(result):
        raise ValueError("hierarchical token advantages are non-finite")
    non_action = loss_mask == 0
    observations_zero = bool(torch.all(result[non_action] == 0).item()) if bool(non_action.any().item()) else True
    return result, {
        "condition": "hindsight_turn_plus_rlsd_token",
        "beta": config.beta,
        "turn_clip": config.turn_clip,
        "eps": config.eps,
        "lambda": config.lam,
        "token_clip": config.token_clip,
        "sign_source": "A_turn",
        "teacher_detached": True,
        "teacher_target_ids_equal_student": target_ids_pass,
        "action_span_ownership_pass": ownership_pass,
        "observation_tokens_zero_credit": observations_zero,
        "finite_values": True,
        "zero_turn_preserved": zero_turn_preserved,
        "nontrivial_turn_variation": nontrivial_turn,
        "nontrivial_token_variation": nontrivial_token,
        "nontrivial_token_weight_variation": changed_token_weights > 0,
        "nontrivial_token_weight_fraction": changed_token_weights / max(1, action_tokens),
        "action_token_count": action_tokens,
        "changed_action_token_fraction": changed_from_turn / max(1, action_tokens),
        "token_evidence": evidence,
    }


__all__ = [
    "HierarchicalCreditConfig",
    "build_hierarchical_terminal_rlsd_advantages",
]
