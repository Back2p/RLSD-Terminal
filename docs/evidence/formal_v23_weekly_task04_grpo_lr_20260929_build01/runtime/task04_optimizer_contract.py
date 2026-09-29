"""CPU-only TASK04 checkpoint and optimizer-evidence contract.

This is a compatibility dependency for the frozen TASK03 trainer source. It
does not import SkyRL, Ray, torch, or model code. Per-arm disk reservations are
bound by the small arm-local ``task03_optimizer_contract.py`` shims.
"""

from __future__ import annotations

import math
from typing import Any, Iterable


MILESTONE_STEPS = (10,)
CHECKPOINT_EXPORT_PAIR_ESTIMATE_BYTES = 131_071_000_000
COMPATIBILITY_EXPORT_ESTIMATE_BYTES = 32_779_000_000
DISK_GUARD_BYTES = 1_100_000_000_000


def _completed_steps(values: Iterable[int]) -> tuple[int, ...]:
    completed = tuple(sorted(int(value) for value in values))
    if len(set(completed)) != len(completed) or any(value not in MILESTONE_STEPS for value in completed):
        raise ValueError(f"unexpected completed TASK04 checkpoint set: {completed}")
    if completed != MILESTONE_STEPS[: len(completed)]:
        raise ValueError(f"TASK04 checkpoint completions are not a prefix: {completed}")
    return completed


def projected_remaining_bytes(completed: Iterable[int], future_arm_pairs: int) -> int:
    """Reserve this arm's unsaved U10 pair/copy and later arm pairs/copies."""
    completed_steps = _completed_steps(completed)
    if isinstance(future_arm_pairs, bool) or int(future_arm_pairs) not in (0, 1):
        raise ValueError("future_arm_pairs must be 0 or 1")
    remaining_current_pairs = len(set(MILESTONE_STEPS) - set(completed_steps))
    remaining_pairs = remaining_current_pairs + int(future_arm_pairs)
    # Each candidate arm retains one final compatibility export in addition
    # to its resumable checkpoint + raw HF export pair. The current arm's copy
    # is still pending at every call made by the frozen trainer; later arms
    # each need their own copy as well.
    remaining_compatibility_exports = 1 + int(future_arm_pairs)
    raw_bytes = (
        remaining_pairs * CHECKPOINT_EXPORT_PAIR_ESTIMATE_BYTES
        + remaining_compatibility_exports * COMPATIBILITY_EXPORT_ESTIMATE_BYTES
    )
    return (raw_bytes * 5 + 3) // 4


def projected_free_bytes(free_disk_bytes: int, completed: Iterable[int], future_arm_pairs: int) -> int:
    return int(free_disk_bytes) - projected_remaining_bytes(completed, future_arm_pairs)


def is_accumulation_boundary(local_step: int, accumulation_steps: int) -> bool:
    if local_step < 0:
        raise ValueError("local_step must be non-negative")
    if accumulation_steps < 1:
        raise ValueError("accumulation_steps must be positive")
    return (local_step + 1) % accumulation_steps == 0


def _scalar(value: Any) -> float:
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
    """Mirror TASK03's independent post-step attestation semantics."""
    if global_step < 1:
        raise ValueError("global_step is 1-indexed and must be positive")
    if distributed_rank < 0:
        raise ValueError("distributed_rank must be non-negative")
    if not is_accumulation_boundary(local_step, accumulation_steps) or distributed_rank != 0:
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
    checkpoints = tuple(sorted(int(value) for value in existing_checkpoint_steps))
    exports = tuple(sorted(int(value) for value in existing_export_steps))
    previous = tuple(value for value in MILESTONE_STEPS if value < global_step)
    if checkpoints != previous or exports != previous:
        raise ValueError(
            "unexpected checkpoint/export set before save: "
            f"expected={previous}, checkpoints={checkpoints}, exports={exports}"
        )
    if global_step not in MILESTONE_STEPS:
        return checkpoints
    return previous + (global_step,)
