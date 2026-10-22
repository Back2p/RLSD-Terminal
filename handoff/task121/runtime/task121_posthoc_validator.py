"""Versioned, offline-only validation helpers for Task121.

This module does not launch a model, evaluator, verifier, container, or GPU job.
It deliberately keeps Task120's frozen runner and evidence untouched.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Any


class Task121ValidationError(ValueError):
    """Raised when evaluation identity or trajectory data is malformed."""


def normalize_key(key: Any) -> tuple[str, int, int]:
    if not isinstance(key, (list, tuple)) or len(key) != 3:
        raise Task121ValidationError("Invalid evaluation key")
    task_id, seed, slot = key
    if not isinstance(task_id, str) or not task_id:
        raise Task121ValidationError("Invalid task_id")
    if type(seed) is not int or type(slot) is not int:
        raise Task121ValidationError("Invalid seed or slot")
    return task_id, seed, slot


def validate_key_contract(
    manifest_entries: Iterable[Mapping[str, Any]],
    helper_ordered_keys: Iterable[Any],
) -> list[tuple[str, int, int]]:
    """Normalize and cross-check the real manifest and frozen helper key lists."""
    manifest_keys = [
        normalize_key((row.get("task_id"), row.get("seed"), row.get("slot")))
        for row in manifest_entries
    ]
    helper_keys = [normalize_key(key) for key in helper_ordered_keys]
    if len(manifest_keys) != 40 or len(set(manifest_keys)) != 40:
        raise Task121ValidationError("Manifest must contain exactly 40 unique ordered keys")
    if helper_keys != manifest_keys:
        raise Task121ValidationError("Frozen helper keys do not match manifest order")
    return manifest_keys


def validate_trajectory_jsonl(
    raw: bytes,
    *,
    expected_sha256: str,
    expected_keys: Iterable[Any],
) -> tuple[dict[tuple[str, int, int], int], dict[str, int]]:
    """Validate a frozen JSONL file, filtering its single leading file metadata row."""
    actual_sha256 = hashlib.sha256(raw).hexdigest()
    if actual_sha256 != expected_sha256:
        raise Task121ValidationError("Trajectory file SHA256 mismatch")
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise Task121ValidationError("Trajectory file is not UTF-8") from exc

    expected = [normalize_key(key) for key in expected_keys]
    if len(expected) != 40 or len(set(expected)) != 40:
        raise Task121ValidationError("Expected keys must contain exactly 40 unique slots")

    observed: list[tuple[str, int, int]] = []
    rewards: list[int] = []
    metadata_rows = 0
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise Task121ValidationError(f"Invalid JSON at line {line_number}") from exc
        if not isinstance(row, dict):
            raise Task121ValidationError(f"JSON row {line_number} is not an object")
        if row.get("event") == "file_created":
            if metadata_rows or observed:
                raise Task121ValidationError("file_created metadata must appear at most once before trajectories")
            metadata_rows += 1
            continue
        if "eval_seed" not in row:
            raise Task121ValidationError(f"Unrecognized non-trajectory row at line {line_number}")
        key = normalize_key((row.get("task_id"), row.get("eval_seed"), row.get("eval_slot")))
        reward = row.get("reward")
        if type(reward) is not int or reward not in (0, 1):
            raise Task121ValidationError(f"Reward at line {line_number} is not a binary integer")
        observed.append(key)
        rewards.append(reward)

    if observed != expected:
        raise Task121ValidationError("Trajectory key/order mismatch")
    if len(set(observed)) != 40:
        raise Task121ValidationError("Trajectory keys contain duplicates")
    return dict(zip(observed, rewards, strict=True)), {
        "jsonl_rows": len([line for line in lines if line.strip()]),
        "metadata_rows": metadata_rows,
        "trajectory_rows": len(observed),
        "successes": sum(rewards),
    }
