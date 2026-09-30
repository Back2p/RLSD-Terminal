"""TASK04 LR-LOW-only optimizer/checkpoint contract with a unique import name.

This module deliberately avoids the historical task03_optimizer_contract
module name so TASK03 frozen runtime cannot shadow TASK04 final-only
checkpoint schedule in the driver or Ray worker processes.
"""

from task04_optimizer_contract import (  # noqa: F401
    DISK_GUARD_BYTES,
    MILESTONE_STEPS,
    is_accumulation_boundary,
    milestone_save_action,
    optimizer_event,
    projected_remaining_bytes as _projected_remaining_bytes,
    validate_success_step_sequence,
)

FUTURE_ARM_PAIRS = 1


def projected_free_bytes(free_disk_bytes, completed):
    """Preserve the two-argument interface expected by the frozen TASK03 trainer."""
    return int(free_disk_bytes) - _projected_remaining_bytes(
        completed, FUTURE_ARM_PAIRS
    )
