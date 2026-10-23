"""Task86 TRAIN10 schedule identity and per-rollout runtime wiring.

This module contains no Ray, model, tokenizer, or environment imports.  It is
safe to use for CPU contract checks and only derives identities/paths; it does
not create rollout directories or start an environment.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence


TASK86_ENV_ID = "termigen_formal_v23_h8_screen"
TASK86_ENV_ENTRY_POINT = "n20_termigen_adapter:N20TermiGenSkyRLEnv"
TASK86_HORIZON = 8
TASK86_ROLLOUTS_PER_PROMPT = 4


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def task117_model_tree_identity(root: str | Path) -> tuple[int, int, str]:
    """Reproduce Task117's path/size/file-SHA inventory digest, without loading weights."""

    base = Path(root)
    if base.is_symlink() or not base.is_dir():
        raise ValueError("Task117 model root must be a real directory")
    rows: list[dict[str, Any]] = []
    total_bytes = 0
    for current, directories, filenames in os.walk(base, followlinks=False):
        parent = Path(current)
        for name in directories:
            if (parent / name).is_symlink():
                raise ValueError("Task117 model tree may not contain symlink directories")
        for name in filenames:
            path = parent / name
            if path.is_symlink() or not path.is_file():
                raise ValueError("Task117 model tree may contain only regular files")
            size = path.stat().st_size
            total_bytes += size
            rows.append(
                {"path": path.relative_to(base).as_posix(), "size_bytes": size, "sha256": sha256_file(path)}
            )
    rows.sort(key=lambda row: row["path"])
    # Match Task117's frozen inventory contract exactly:
    # SHA256(canonical JSON(sorted inventory rows)), sorted keys, compact
    # separators, UTF-8, and no trailing newline.
    canonical = json.dumps(
        rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return len(rows), total_bytes, hashlib.sha256(canonical).hexdigest()


def paired_rollout_seed(
    seed: int,
    task_id: str,
    schedule_update: int,
    sample_index: int,
    turn_index: int,
) -> int:
    """Match Task86's deterministic per-task/update/sample/turn seed scheme."""

    if not isinstance(task_id, str) or not task_id:
        raise ValueError("task_id must be a non-empty string")
    values = (seed, schedule_update, sample_index, turn_index)
    if any(type(value) is not int for value in values):
        raise TypeError("seed, update, sample_index, and turn_index must be integers")
    if schedule_update < 1 or sample_index < 0 or turn_index < 0:
        raise ValueError("update must be positive; sample_index and turn_index must be non-negative")
    material = (
        f"formal-v23-monday-n36-rollout-v1|{seed}|{task_id}|"
        f"{schedule_update}|{sample_index}|{turn_index}"
    ).encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big") & 0x7FFFFFFF


def task86_sample_indices(
    env_extras: Sequence[Mapping[str, Any]],
    *,
    expected_per_prompt: int = TASK86_ROLLOUTS_PER_PROMPT,
    expected_task_count: int = 4,
    expected_update: int | None = None,
    expected_task_ids: Sequence[str] | None = None,
) -> list[int]:
    """Assign stable 0..N-1 indices to SkyRL's repeated schedule rows.

    SkyRL expands each prompt into ``n_samples_per_prompt`` adjacent records.
    The grouping key is the frozen ``(task_id, schedule_update)`` pair, so the
    assignment is independent of method-specific engine lifetimes.
    """

    if type(expected_per_prompt) is not int or expected_per_prompt < 1:
        raise ValueError("expected_per_prompt must be a positive integer")
    if type(expected_task_count) is not int or expected_task_count < 1:
        raise ValueError("expected_task_count must be a positive integer")
    counts: dict[tuple[str, int], int] = defaultdict(int)
    indices: list[int] = []
    observed_order: list[str] = []
    observed_updates: set[int] = set()
    for extras in env_extras:
        info = extras.get("extra_info")
        if not isinstance(info, Mapping):
            raise ValueError("Task86 rollout extras require an extra_info mapping")
        task_id = info.get("task_id")
        update = info.get("schedule_update")
        if not isinstance(task_id, str) or not task_id:
            raise ValueError("Task86 rollout extras require a non-empty task_id")
        if type(update) is not int or update < 1:
            raise ValueError("Task86 rollout extras require a positive integer schedule_update")
        observed_updates.add(update)
        if task_id not in observed_order:
            observed_order.append(task_id)
        key = (task_id, update)
        indices.append(counts[key])
        counts[key] += 1
    if not counts:
        raise ValueError("Task86 generator batch cannot be empty")
    if len(observed_updates) != 1:
        raise ValueError("one Task86 generator batch must belong to exactly one schedule update")
    actual_update = next(iter(observed_updates))
    if expected_update is not None and actual_update != expected_update:
        raise ValueError(f"Task86 schedule update mismatch: {actual_update} != {expected_update}")
    invalid = {key: count for key, count in counts.items() if count != expected_per_prompt}
    if invalid:
        raise ValueError(
            "Task86 expanded batch does not contain the frozen rollout count for every prompt: "
            f"{invalid}"
        )
    if expected_task_ids is not None and observed_order != list(expected_task_ids):
        raise ValueError("Task86 task order in the expanded generator batch differs from the frozen schedule")
    if len(observed_order) != expected_task_count:
        raise ValueError(
            f"Task86 update batch requires {expected_task_count} distinct tasks; found {len(observed_order)}"
        )
    return indices


def prepare_task86_env_extras(
    env_extras: Mapping[str, Any],
    *,
    runtime_root: str | Path,
    seed: int,
    sample_index: int,
    max_turns: int,
) -> tuple[dict[str, Any], int]:
    """Return per-rollout extras with a fresh run-local runtime root and seed."""

    if type(max_turns) is not int or max_turns != TASK86_HORIZON:
        raise ValueError(f"Task86 frozen environment requires H{TASK86_HORIZON}")
    if type(sample_index) is not int or not 0 <= sample_index < TASK86_ROLLOUTS_PER_PROMPT:
        raise ValueError("sample_index is outside the frozen Task86 rollout range")
    copied = copy.deepcopy(dict(env_extras))
    info = copied.get("extra_info")
    if not isinstance(info, dict):
        raise ValueError("Task86 rollout extras require a mutable extra_info mapping")
    task_id = info.get("task_id")
    update = info.get("schedule_update")
    if not isinstance(task_id, str) or not task_id:
        raise ValueError("Task86 rollout extras require a non-empty task_id")
    if type(update) is not int or update < 1:
        raise ValueError("Task86 rollout extras require a positive integer schedule_update")
    if info.get("runtime_root") not in (None, ""):
        raise ValueError("Task86 source rows must not provide a reusable runtime_root")

    # The frozen TRAIN parquet carries the privileged guideline for the
    # patched Trainer's separate teacher channel.  It must never reach the
    # student-facing environment adapter, even though the dataset row is also
    # used to construct env_extras.
    info.pop("oracle_guideline", None)

    rollout_root = Path(runtime_root) / f"update_{update:02d}" / task_id / f"sample_{sample_index + 1:02d}"
    if rollout_root.exists() or rollout_root.is_symlink():
        raise FileExistsError(f"refusing to reuse Task86 rollout runtime path: {rollout_root}")

    effective_seed = paired_rollout_seed(seed, task_id, update, sample_index, 0)
    info["runtime_root"] = str(rollout_root)
    info["rollout_slot"] = sample_index + 1
    info["effective_seed"] = effective_seed
    info["journal_path"] = str(rollout_root / "terminal_env_journal.jsonl")
    copied["max_turns"] = TASK86_HORIZON
    return copied, effective_seed


def register_task86_environment(
    *,
    registry: Any,
    register: Callable[..., Any],
) -> str:
    """Register the frozen Task86 adapter, rejecting registry collisions."""

    existing = registry.get(TASK86_ENV_ID)
    if existing is None:
        register(id=TASK86_ENV_ID, entry_point=TASK86_ENV_ENTRY_POINT)
    elif getattr(existing, "entry_point", None) != TASK86_ENV_ENTRY_POINT:
        raise RuntimeError(f"Task86 environment registry collision: {TASK86_ENV_ID}")
    return TASK86_ENV_ENTRY_POINT


def assert_task86_prompt(prompt: Any, task_instruction: str, system_message: str) -> None:
    """Require the exact frozen student prompt; privileged data stays separate."""

    expected = [
        {"role": "system", "content": system_message},
        {"role": "user", "content": task_instruction},
    ]
    if prompt != expected:
        raise ValueError("student prompt differs from the frozen Task86 H8 prompt")


def bind_task86_ray_runtime_env(
    runtime_env: Mapping[str, Any] | None,
    worker_env: Mapping[str, str],
) -> dict[str, Any]:
    """Merge the allowlisted driver environment into Ray workers fail-closed."""

    if runtime_env is not None and not isinstance(runtime_env, Mapping):
        raise TypeError("Ray runtime_env must be a mapping")
    bound = copy.deepcopy(dict(runtime_env or {}))
    if bound.get("working_dir") is not None:
        raise ValueError("Task159 forbids Ray working_dir upload; source roots are path-bound")
    current = bound.get("env_vars") or {}
    if not isinstance(current, Mapping):
        raise TypeError("Ray runtime_env.env_vars must be a mapping")
    merged = copy.deepcopy(dict(current))
    for key, value in worker_env.items():
        if not isinstance(key, str) or not isinstance(value, str) or not value:
            raise ValueError("Task159 Ray worker environment requires non-empty string entries")
        if key in merged and merged[key] != value:
            raise ValueError(f"Ray worker environment conflicts with frozen Task159 value: {key}")
        merged[key] = value
    bound["env_vars"] = merged
    return bound
