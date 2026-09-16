"""Project-owned Terminal-RLSD primitives.

The package intentionally contains no SkyRL, Ray, CUDA, or model imports so
that correctness tests can run on a CPU-only workstation.
"""

from .advantages import build_terminal_rlsd_advantages
from .alignment import TeacherBatch, TeacherSequence, build_teacher_batch, build_teacher_sequence
from .provenance import (
    TrajectoryProvenance,
    TurnProvenance,
    assert_teacher_targets_equal,
    build_trajectory_provenance,
    validate_provenance,
)
from .turn_credit import TurnCreditConfig, estimate_turn_credit

__all__ = [
    "TeacherBatch",
    "TeacherSequence",
    "build_teacher_batch",
    "build_teacher_sequence",
    "build_terminal_rlsd_advantages",
    "TrajectoryProvenance",
    "TurnProvenance",
    "assert_teacher_targets_equal",
    "build_trajectory_provenance",
    "validate_provenance",
    "TurnCreditConfig",
    "estimate_turn_credit",
]
