"""Project-owned Terminal-RLSD primitives.

The package intentionally contains no SkyRL, Ray, CUDA, or model imports so
that correctness tests can run on a CPU-only workstation.
"""

from .advantages import build_terminal_rlsd_advantages
from .alignment import TeacherBatch, TeacherSequence, build_teacher_batch, build_teacher_sequence
from .provenance import (
    TrajectoryProvenance,
    TurnProvenance,
    attach_token_credit_evidence,
    assert_teacher_targets_equal,
    build_trajectory_provenance,
    validate_provenance,
)
from .turn_credit import TurnCreditConfig, estimate_turn_credit
from .hindsight_credit import (
    HindsightCreditConfig,
    estimate_hindsight_turn_credit,
    parse_hindsight_credit,
)
from .hierarchical_credit import (
    HierarchicalCreditConfig,
    build_hierarchical_terminal_rlsd_advantages,
)
from .termigen_env import StepResult, TermiGenSifEnv, VerifyResult

__all__ = [
    "TeacherBatch",
    "TeacherSequence",
    "build_teacher_batch",
    "build_teacher_sequence",
    "build_terminal_rlsd_advantages",
    "TrajectoryProvenance",
    "TurnProvenance",
    "attach_token_credit_evidence",
    "assert_teacher_targets_equal",
    "build_trajectory_provenance",
    "validate_provenance",
    "TurnCreditConfig",
    "estimate_turn_credit",
    "HindsightCreditConfig",
    "estimate_hindsight_turn_credit",
    "parse_hindsight_credit",
    "HierarchicalCreditConfig",
    "build_hierarchical_terminal_rlsd_advantages",
    "StepResult",
    "TermiGenSifEnv",
    "VerifyResult",
]
