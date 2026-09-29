"""LR-HIGH contract shim imported by the byte-identical TASK03 trainer."""

from task04_optimizer_contract import (  # noqa: F401
    DISK_GUARD_BYTES,
    MILESTONE_STEPS,
    is_accumulation_boundary,
    milestone_save_action,
    optimizer_event,
    projected_remaining_bytes as _projected_remaining_bytes,
    validate_success_step_sequence,
)

FUTURE_ARM_PAIRS = 0


def projected_free_bytes(free_disk_bytes, completed):
    return int(free_disk_bytes) - _projected_remaining_bytes(completed, FUTURE_ARM_PAIRS)
