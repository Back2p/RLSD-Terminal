"""Feature-flagged critic-free turn-credit prototype.

The estimator is a mechanism probe, not a causal-importance claim.  It uses
per-turn action NLL as an uncertainty/criticality proxy and keeps the original
trajectory advantage as the sole outcome signal.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from collections import defaultdict
from typing import Any, Mapping, Sequence

from .provenance import TrajectoryProvenance


@dataclass(frozen=True)
class TurnCreditConfig:
    enabled: bool = False
    mix: float = 0.5
    criticality_clip: float = 1.0
    eps: float = 1e-6

    def __post_init__(self) -> None:
        if not 0.0 <= self.mix <= 1.0:
            raise ValueError("mix must be in [0, 1]")
        if self.criticality_clip <= 0.0 or not math.isfinite(self.criticality_clip):
            raise ValueError("criticality_clip must be finite and positive")
        if self.eps <= 0.0 or not math.isfinite(self.eps):
            raise ValueError("eps must be finite and positive")


def estimate_turn_credit(
    batch: Mapping[str, Any] | None,
    provenance: Sequence[TrajectoryProvenance],
    config: TurnCreditConfig,
) -> tuple[dict[tuple[str, int], float], dict[str, Any]]:
    """Return ``(turn_advantages, diagnostics)`` keyed by rollout and turn.

    Disabled mode intentionally broadcasts the already-existing episode
    advantage and reports that fallback explicitly.  Enabled mode fails closed
    if a turn lacks student NLL; it never silently falls back to trajectory
    credit.  Groups are normalized together so a one-turn group or a group
    with homogeneous uncertainty receives zero turn residual.
    """

    del batch  # Reserved for future trainer tensors; provenance is authoritative here.
    if not provenance:
        raise ValueError("provenance cannot be empty")
    output: dict[tuple[str, int], float] = {}
    if not config.enabled:
        for record in provenance:
            for turn in record.turns:
                output[(record.rollout_id, turn.turn_index)] = float(record.trajectory_advantage)
        return output, {
            "feature_enabled": False,
            "fallback": "feature_disabled_episode_advantage_broadcast",
            "turn_count": sum(len(record.turns) for record in provenance),
            "nontrivial_turn_variation": False,
        }

    groups: dict[str, list[tuple[TrajectoryProvenance, int, float]]] = defaultdict(list)
    for record in provenance:
        for turn in record.turns:
            if turn.mean_nll is None or not math.isfinite(float(turn.mean_nll)):
                raise ValueError("enabled turn credit requires finite per-turn student mean_nll")
            groups[record.group_id].append((record, turn.turn_index, float(turn.mean_nll)))

    group_diags: dict[str, Any] = {}
    for group_id, rows in groups.items():
        values = [row[2] for row in rows]
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        std = math.sqrt(variance)
        z_values = [0.0 if std < config.eps else (value - mean) / (std + config.eps) for value in values]
        z_values = [max(-config.criticality_clip, min(config.criticality_clip, value)) for value in z_values]
        group_diags[group_id] = {
            "turn_count": len(rows),
            "mean_nll": mean,
            "std_nll": std,
            "homogeneous_criticality": std < config.eps,
            "all_advantages_zero": all(abs(row[0].trajectory_advantage) < config.eps for row in rows),
        }
        for (record, turn_index, _), z_value in zip(rows, z_values):
            advantage = float(record.trajectory_advantage)
            value = advantage * (1.0 + config.mix * z_value)
            if not math.isfinite(value):
                raise ValueError("turn advantage became non-finite")
            output[(record.rollout_id, turn_index)] = value

    values = list(output.values())
    variation = max(values) - min(values) if values else 0.0
    return output, {
        "feature_enabled": True,
        "fallback": None,
        "mix": config.mix,
        "criticality_clip": config.criticality_clip,
        "turn_count": len(values),
        "nontrivial_turn_variation": variation > config.eps,
        "turn_advantage_min": min(values) if values else None,
        "turn_advantage_max": max(values) if values else None,
        "turn_advantage_range": variation,
        "groups": group_diags,
    }


__all__ = ["TurnCreditConfig", "estimate_turn_credit"]
