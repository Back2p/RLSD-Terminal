"""Offline-only generalized slot validation for the prospective Task122 pool.

This imports Task121's strict key normalizer, but intentionally does not import
or execute any evaluator, task environment, Verifier, model, or GPU code.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Any

from task121_posthoc_validator import normalize_key


class Task122ContractError(ValueError):
    """Malformed prospective manifest or trajectory data."""


def build_ordered_slot_keys(
    task_ids: Iterable[str], seed_slot_order: Iterable[tuple[int, int]]
) -> list[tuple[str, int, int]]:
    """Build a deterministic task-major grid without consulting rewards."""
    tasks = list(task_ids)
    pairs = list(seed_slot_order)
    if not tasks or any(not isinstance(task, str) or not task for task in tasks):
        raise Task122ContractError("task_ids must be non-empty strings")
    if len(tasks) != len(set(tasks)):
        raise Task122ContractError("task_ids contain duplicates")
    if not pairs:
        raise Task122ContractError("seed_slot_order must not be empty")
    normalized_pairs: list[tuple[int, int]] = []
    for pair in pairs:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise Task122ContractError("each seed/slot entry must have length two")
        seed, slot = pair
        if type(seed) is not int or type(slot) is not int:
            raise Task122ContractError("seed and slot must be exact integers")
        normalized_pairs.append((seed, slot))
    if len(normalized_pairs) != len(set(normalized_pairs)):
        raise Task122ContractError("seed_slot_order contains duplicates")
    return [(task, seed, slot) for task in tasks for seed, slot in normalized_pairs]


def validate_key_order(
    expected_keys: Iterable[Any], observed_keys: Iterable[Any]
) -> list[tuple[str, int, int]]:
    """Normalize list/tuple key forms, then enforce exact ordered identity."""
    expected = [normalize_key(key) for key in expected_keys]
    observed = [normalize_key(key) for key in observed_keys]
    if not expected:
        raise Task122ContractError("expected key sequence must not be empty")
    if len(expected) != len(set(expected)):
        raise Task122ContractError("expected keys contain duplicates")
    if len(observed) != len(set(observed)):
        raise Task122ContractError("observed keys contain duplicates")
    if observed != expected:
        raise Task122ContractError("observed key/order mismatch")
    return expected


def validate_trajectory_jsonl(
    raw: bytes,
    *,
    expected_sha256: str,
    expected_keys: Iterable[Any],
) -> tuple[dict[tuple[str, int, int], int], dict[str, int]]:
    """Validate a hash-bound JSONL using any non-empty frozen slot grid.

    At most one leading ``file_created`` metadata record is allowed. It is not
    counted as a trajectory. Rewards must be binary integers (not bools).
    """
    actual_sha = hashlib.sha256(raw).hexdigest()
    if actual_sha != expected_sha256:
        raise Task122ContractError("trajectory file SHA256 mismatch")
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise Task122ContractError("trajectory JSONL is not UTF-8") from exc

    expected = [normalize_key(key) for key in expected_keys]
    if not expected or len(expected) != len(set(expected)):
        raise Task122ContractError("expected keys must be non-empty and unique")

    observed: list[tuple[str, int, int]] = []
    rewards: list[int] = []
    metadata_rows = 0
    nonblank_rows = 0
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        nonblank_rows += 1
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise Task122ContractError(f"invalid JSON at line {line_number}") from exc
        if not isinstance(row, dict):
            raise Task122ContractError(f"JSON row {line_number} is not an object")
        if row.get("event") == "file_created":
            if metadata_rows or observed:
                raise Task122ContractError(
                    "file_created metadata must appear at most once before trajectories"
                )
            metadata_rows += 1
            continue
        if "eval_seed" not in row or "eval_slot" not in row:
            raise Task122ContractError(f"unrecognized row at line {line_number}")
        key = normalize_key((row.get("task_id"), row.get("eval_seed"), row.get("eval_slot")))
        reward = row.get("reward")
        if type(reward) is not int or reward not in (0, 1):
            raise Task122ContractError(f"reward at line {line_number} is not a binary integer")
        observed.append(key)
        rewards.append(reward)

    validate_key_order(expected, observed)
    return dict(zip(observed, rewards, strict=True)), {
        "jsonl_nonblank_rows": nonblank_rows,
        "metadata_rows": metadata_rows,
        "trajectory_rows": len(observed),
        "successes": sum(rewards),
    }
