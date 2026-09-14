"""Project-owned Terminal-RLSD primitives.

The package intentionally contains no SkyRL, Ray, CUDA, or model imports so
that correctness tests can run on a CPU-only workstation.
"""

from .advantages import build_terminal_rlsd_advantages
from .alignment import TeacherBatch, TeacherSequence, build_teacher_batch, build_teacher_sequence

__all__ = [
    "TeacherBatch",
    "TeacherSequence",
    "build_teacher_batch",
    "build_teacher_sequence",
    "build_terminal_rlsd_advantages",
]
