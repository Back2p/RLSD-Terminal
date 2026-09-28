"""Small stdlib-only contracts for TASK03's optimizer and checkpoint evidence.

This module deliberately contains no SkyRL, torch, Ray, or model imports so the
critical accounting/checkpoint schedule can be regression-tested on CPU.
"""

from __future__ import annotations

import math
from typing import Any, Iterable


MILESTONE_STEPS = (5, 10, 20)
TASK03_CHECKPOINT_EXPORT_PAIR_ESTIMATE_BYTES = 131_071_000_000
TASK04_WORST_CASE_RAW_ESTIMATE_BYTES = 262_200_000_000
TASK03_TASK04_TOTAL_PROJECTED_BYTES = 819_300_000_000
DISK_GUARD_BYTES = 1_100_000_000_000


def projected_remaining_bytes(completed_task03_steps: Iterable[int]) -> int:
    """Conservative disk reservation for unsaved TASK03 pairs plus TASK04."""
    completed = tuple(sorted(int(step) for step in completed_task03_steps))
    if len(set(completed)) != len(completed) or any(step not in MILESTONE_STEPS for step in completed):
        raise ValueError(f"unexpected completed TASK03 checkpoint set: {completed}")
    if completed != MILESTONE_STEPS[: len(completed)]:
        raise ValueError(f"TASK03 checkpoint completions are not a prefix of the frozen schedule: {completed}")
    remaining_pairs = len(set(MILESTONE_STEPS) - set(completed))
    raw = remaining_pairs * TASK03_CHECKPOINT_EXPORT_PAIR_ESTIMATE_BYTES + TASK04_WORST_CASE_RAW_ESTIMATE_BYTES
    projected = (raw * 5 + 3) // 4
    return max(TASK03_TASK04_TOTAL_PROJECTED_BYTES if remaining_pairs == 3 else 0, projected)


def projected_free_bytes(free_disk_bytes: int, completed_task03_steps: Iterable[int]) -> int:
    """Free bytes after reserving all remaining TASK03/TASK04 outputs."""
    return int(free_disk_bytes) - projected_remaining_bytes(completed_task03_steps)


def disk_guard_passes(free_disk_bytes: int, completed_task03_steps: Iterable[int]) -> bool:
    """Require the remaining plan plus contingency to preserve the hard guard."""
    return projected_free_bytes(free_disk_bytes, completed_task03_steps) >= DISK_GUARD_BYTES


def is_accumulation_boundary(local_step: int, accumulation_steps: int) -> bool:
    if local_step < 0:
        raise ValueError("local_step must be non-negative")
    if accumulation_steps < 1:
        raise ValueError("accumulation_steps must be positive")
    return (local_step + 1) % accumulation_steps == 0


def _scalar(value: Any) -> float:
    """Normalize Python/numpy/torch scalar-like values without importing them."""
    if hasattr(value, "detach"):
        value = value.detach()
    if hasattr(value, "numel") and callable(value.numel) and value.numel() != 1:
        raise ValueError("raw_grad_norm must contain exactly one scalar")
    if hasattr(value, "item") and callable(value.item):
        value = value.item()
    return float(value)


def optimizer_event(
    *,
    global_step: int,
    local_step: int,
    accumulation_steps: int,
    distributed_rank: int,
    raw_grad_norm: Any,
) -> dict[str, Any] | None:
    """Return exactly one rank-0 event after a completed accumulation window.

    The caller must append/fsync a non-null result. A finite norm is required
    for a success event. Missing/non-finite norms return a failure event, which
    the caller must persist before raising.
    """
    if global_step < 1:
        raise ValueError("global_step is 1-indexed and must be positive")
    if distributed_rank < 0:
        raise ValueError("distributed_rank must be non-negative")
    if not is_accumulation_boundary(local_step, accumulation_steps):
        return None
    if distributed_rank != 0:
        return None

    common = {
        "global_step": int(global_step),
        "local_microbatch_index": int(local_step),
        "accumulation_steps": int(accumulation_steps),
        "distributed_rank": int(distributed_rank),
    }
    try:
        norm = _scalar(raw_grad_norm)
    except (TypeError, ValueError, OverflowError) as exc:
        return {
            "event": "optimizer_step_failed_attestation",
            **common,
            "raw_grad_norm": None,
            "finite": False,
            "error": f"{type(exc).__name__}:{exc}",
        }
    return {
        "event": "optimizer_step_success" if math.isfinite(norm) else "optimizer_step_failed_attestation",
        **common,
        "raw_grad_norm": norm,
        "finite": math.isfinite(norm),
    }


def validate_success_step_sequence(events: Iterable[dict[str, Any]], through_step: int) -> list[int]:
    """Require exactly one finite success event for each completed step 1..N."""
    if through_step < 0:
        raise ValueError("through_step must be non-negative")
    steps: list[int] = []
    for event in events:
        if event.get("event") != "optimizer_step_success":
            continue
        step = int(event["global_step"])
        if event.get("distributed_rank") != 0 or event.get("finite") is not True:
            raise ValueError(f"invalid optimizer success event at step {step}")
        if not math.isfinite(float(event["raw_grad_norm"])):
            raise ValueError(f"non-finite raw_grad_norm at step {step}")
        steps.append(step)
    steps.sort()
    expected = list(range(1, through_step + 1))
    if steps != expected:
        raise ValueError(f"optimizer event sequence mismatch: expected {expected}, found {steps}")
    return steps


def milestone_save_action(
    *,
    global_step: int,
    existing_checkpoint_steps: Iterable[int],
    existing_export_steps: Iterable[int],
) -> tuple[int, ...]:
    """Validate the pre-save state and return the exact next retained steps."""
    existing_ckpt = tuple(sorted(int(x) for x in existing_checkpoint_steps))
    existing_export = tuple(sorted(int(x) for x in existing_export_steps))
    previous = tuple(step for step in MILESTONE_STEPS if step < global_step)
    if existing_ckpt != previous or existing_export != previous:
        raise ValueError(
            "unexpected checkpoint/export set before save: "
            f"expected {previous}, checkpoints={existing_ckpt}, exports={existing_export}"
        )
    if global_step not in MILESTONE_STEPS:
        return existing_ckpt
    return previous + (global_step,)
