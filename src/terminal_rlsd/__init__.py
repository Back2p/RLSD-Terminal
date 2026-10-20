"""Project-owned Terminal-RLSD primitives.

The package intentionally keeps tensor/model-dependent modules lazy.  The
environment adapter and provenance bridge must be importable in a minimal
Apptainer runtime that has no PyTorch, Ray, CUDA, or tokenizer installation.
Consumers that request RLSD tensor functions still receive the same public
symbols; those modules are imported only when requested.
"""

from importlib import import_module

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
from .termigen_env import (
    OuterLifecycleTimeoutError,
    StepResult,
    TermiGenSifEnv,
    VerifierContractError,
    VerifyResult,
)
from .termigen_skyrl_env import TermiGenSkyRLEnv, extract_terminal_action
from .interaction_recorder import (
    EpisodeIdentity,
    InteractionEvidenceRecorder,
    InteractionRecorderContractError,
    InteractionRecorderError,
    InteractionRecorderWriteError,
    sha256_json,
)


_LAZY_EXPORTS = {
    "TeacherBatch": (".alignment", "TeacherBatch"),
    "TeacherSequence": (".alignment", "TeacherSequence"),
    "build_teacher_batch": (".alignment", "build_teacher_batch"),
    "build_teacher_sequence": (".alignment", "build_teacher_sequence"),
    "build_terminal_rlsd_advantages": (".advantages", "build_terminal_rlsd_advantages"),
    "HierarchicalCreditConfig": (".hierarchical_credit", "HierarchicalCreditConfig"),
    "build_hierarchical_terminal_rlsd_advantages": (
        ".hierarchical_credit",
        "build_hierarchical_terminal_rlsd_advantages",
    ),
}


def __getattr__(name: str):
    """Load tensor-dependent exports only when a caller actually requests one."""

    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attribute = target
    value = getattr(import_module(module_name, __name__), attribute)
    globals()[name] = value
    return value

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
    "OuterLifecycleTimeoutError",
    "VerifierContractError",
    "VerifyResult",
    "TermiGenSkyRLEnv",
    "extract_terminal_action",
    "EpisodeIdentity",
    "InteractionEvidenceRecorder",
    "InteractionRecorderContractError",
    "InteractionRecorderError",
    "InteractionRecorderWriteError",
    "sha256_json",
]
