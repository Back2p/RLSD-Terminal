"""Pure helpers for keeping an effective global batch fixed across more ranks."""

from __future__ import annotations

from typing import Sequence


def _exact_positive_int(value: object, *, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


def expand_global_batch_for_world_size(
    batch_indices: Sequence[int | None], *, world_size: int, global_batch_size: int
) -> tuple[int | None, ...]:
    """Append zero-loss rank slots without changing the real global batch.

    The original batch schedule remains ``global_batch_size`` rows. Additional
    distributed ranks receive ``None`` slots; callers must map those to a
    zero-loss example and exclude their labels from the global token count.
    Existing row order and any padding already present in the global batch are
    preserved exactly.
    """

    world_size = _exact_positive_int(world_size, name="world_size")
    global_batch_size = _exact_positive_int(global_batch_size, name="global_batch_size")
    if world_size < global_batch_size:
        raise ValueError("world_size cannot be smaller than the effective global batch")
    if len(batch_indices) != global_batch_size:
        raise ValueError("batch_indices length must equal the frozen global batch size")
    normalized: list[int | None] = []
    for index in batch_indices:
        if index is None:
            normalized.append(None)
        elif isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise ValueError("batch indices must be non-negative integers or None")
        else:
            normalized.append(index)
    return tuple(normalized + [None] * (world_size - global_batch_size))
