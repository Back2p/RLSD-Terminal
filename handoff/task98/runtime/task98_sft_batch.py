"""Task98 frozen-data and even-shard planner; no model/GPU imports at import time."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

DATASET_SHA256 = "12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6"
MANIFEST_SHA256 = "f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8"
EXPECTED_EXAMPLES = 265
EXPECTED_ROLLOUTS = 48
EXPECTED_ACTION_TOKENS = 26654
EXPECTED_TASKS = 10
WORLD_SIZE = 8


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_frozen_dataset(dataset_path: Path, manifest_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if sha256_file(dataset_path) != DATASET_SHA256:
        raise ValueError("Task97 frozen dataset hash mismatch")
    if sha256_file(manifest_path) != MANIFEST_SHA256:
        raise ValueError("Task97 frozen manifest hash mismatch")
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if manifest.get("status") != "MODEL_FREE_SFT_DATA_PREFLIGHT_PASS":
        raise ValueError("frozen dataset manifest is not PASS")
    if (manifest.get("sft_successful_rollouts") != EXPECTED_ROLLOUTS
            or manifest.get("sft_action_examples") != EXPECTED_EXAMPLES
            or manifest.get("action_token_total") != EXPECTED_ACTION_TOKENS
            or manifest.get("task_coverage") != EXPECTED_TASKS
            or manifest.get("truncation") is not False
            or manifest.get("model_calls") != 0
            or manifest.get("model_loads") != 0
            or manifest.get("optimizer_updates") != 0
            or manifest.get("generation") != 0
            or manifest.get("evaluation") != 0):
        raise ValueError("frozen manifest fields differ from Task98 data contract")
    rows = [json.loads(line) for line in Path(dataset_path).read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(rows) != EXPECTED_EXAMPLES:
        raise ValueError(f"expected {EXPECTED_EXAMPLES} Action examples, got {len(rows)}")
    ids = [str(row.get("example_id", "")) for row in rows]
    rollouts = {str(row.get("rollout_id", "")) for row in rows}
    task_ids = {str(row.get("task_id", "")) for row in rows}
    if not all(ids) or len(set(ids)) != EXPECTED_EXAMPLES:
        raise ValueError("example IDs missing or duplicated")
    if len(rollouts) != EXPECTED_ROLLOUTS or len(task_ids) != EXPECTED_TASKS:
        raise ValueError("rollout/task coverage differs from frozen data contract")
    if task_ids != set(manifest.get("task_ids_in_dataset", [])):
        raise ValueError("dataset task IDs differ from frozen manifest")
    if task_ids & set(manifest.get("heldout_eval_task_ids_excluded", [])):
        raise ValueError("heldout DEV task leaked into SFT data")
    action_token_total = 0
    for row in rows:
        ids_row = row.get("input_ids") or []
        labels = row.get("labels") or []
        mask = row.get("action_loss_mask") or []
        attention = row.get("attention_mask") or []
        if not ids_row or not (len(ids_row) == len(labels) == len(mask) == len(attention)):
            raise ValueError(f"token/mask lengths do not align for {row.get('example_id')}")
        if any(int(bit) not in (0, 1) for bit in mask):
            raise ValueError("action mask must be binary")
        if any((int(label) != -100) != bool(bit) for label, bit in zip(labels, mask)):
            raise ValueError("labels are not exactly the frozen action mask")
        if not all(int(bit) == 1 for bit in attention):
            raise ValueError("unexpected pre-existing padding in a frozen example")
        count = sum(int(bit) for bit in mask)
        if count <= 0 or count != int(row.get("action_token_count", -1)):
            raise ValueError("empty or inconsistent Action span")
        action_token_total += count
    if action_token_total != EXPECTED_ACTION_TOKENS:
        raise ValueError("Action-token total differs from frozen manifest")
    return rows, {
        "dataset_sha256": DATASET_SHA256,
        "manifest_sha256": MANIFEST_SHA256,
        "examples": len(rows),
        "unique_rollouts": len(rollouts),
        "task_ids": sorted(task_ids),
        "action_tokens": action_token_total,
        "heldout_overlap": 0,
    }


def with_zero_weight_padding(rows: list[dict[str, Any]], world_size: int = WORLD_SIZE) -> list[dict[str, Any]]:
    if not rows or world_size <= 0:
        raise ValueError("nonempty rows and positive world size are required")
    example_ids = {str(row["example_id"]) for row in rows}
    padding_count = (-len(rows)) % world_size
    padded = [dict(row, task98_sample_weight=1.0, task98_padding=False) for row in rows]
    for index in range(padding_count):
        row = dict(rows[0])
        sentinel = f"__task98_zero_weight_padding_{index:02d}__"
        if sentinel in example_ids:
            raise ValueError("padding sentinel collides with a real example ID")
        row.update(example_id=sentinel, task98_sample_weight=0.0, task98_padding=True)
        padded.append(row)
    if len(padded) % world_size:
        raise AssertionError("padding planner did not produce divisible global batch rows")
    return padded


def replay_accelerate_shards(rows: list[dict[str, Any]], world_size: int = WORLD_SIZE,
                             seed: int = 17) -> list[list[list[int]]]:
    """Exercise Accelerate's actual BatchSamplerShard API without a model/GPU."""
    import torch
    from accelerate.data_loader import BatchSamplerShard
    from torch.utils.data import BatchSampler, RandomSampler

    result: list[list[list[int]]] = []
    for rank in range(world_size):
        generator = torch.Generator()
        generator.manual_seed(seed)
        sampler = RandomSampler(range(len(rows)), generator=generator)
        batches = BatchSampler(sampler, batch_size=1, drop_last=False)
        shard = BatchSamplerShard(batches, num_processes=world_size, process_index=rank,
                                  split_batches=False, even_batches=True)
        result.append([list(batch) for batch in shard])
    return result


def validate_shard_replay(rows: list[dict[str, Any]], shards: list[list[list[int]]],
                          world_size: int = WORLD_SIZE) -> dict[str, Any]:
    if len(shards) != world_size:
        raise ValueError("shard count differs from distributed world size")
    expected_updates = len(rows) // world_size
    if len(rows) % world_size:
        raise ValueError("rows must be padded to an exact multiple before sharding")
    if any(len(rank_rows) != expected_updates for rank_rows in shards):
        raise ValueError("rank-local batch/update counts differ")
    seen: list[int] = []
    active_by_update: list[int] = []
    for update in range(expected_updates):
        indices = [shards[rank][update][0] for rank in range(world_size)]
        if any(len(shards[rank][update]) != 1 for rank in range(world_size)):
            raise ValueError("per-device batch must remain one")
        weights = [float(rows[index]["task98_sample_weight"]) for index in indices]
        active_by_update.append(sum(weight > 0 for weight in weights))
        if not any(weight > 0 for weight in weights):
            raise ValueError(f"global update {update + 1} contains no active example")
    for rank_rows in shards:
        for batch in rank_rows:
            if len(batch) != 1:
                raise ValueError("unexpected local batch size")
            seen.extend(batch)
    if len(seen) != len(rows) or len(set(seen)) != len(rows):
        raise ValueError("sharding duplicated or dropped one or more rows")
    positive = [index for index in seen if float(rows[index]["task98_sample_weight"]) > 0]
    padding = [index for index in seen if float(rows[index]["task98_sample_weight"]) == 0]
    if len(positive) != EXPECTED_EXAMPLES or len(padding) != ((-EXPECTED_EXAMPLES) % world_size):
        raise ValueError("positive/padding row counts differ from the frozen policy")
    return {"world_size": world_size, "per_device_batch": 1,
            "rows_per_rank": expected_updates, "global_optimizer_updates": expected_updates,
            "positive_examples_once": len(positive), "zero_weight_padding_rows": len(padding),
            "active_examples_per_update": active_by_update, "all_steps_active": True}
