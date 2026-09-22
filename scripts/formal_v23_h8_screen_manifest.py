#!/usr/bin/env python3
"""Build the immutable model-free H8 screening execution manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


DATASET_REVISION = "26ecf78458e7f756e4d06780d5fbf3dd78e91815"
SOURCE_COMMIT = "99f4c74b75faacf21e53d3dc01df170902e924cb"
SEED_BASE = 70000
ROLLOUTS_PER_TASK = 8


def sha256_json(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def effective_seed(rank: int, slot: int) -> int:
    return SEED_BASE + (rank - 1) * ROLLOUTS_PER_TASK + (slot - 1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--training-manifest", type=Path, required=True)
    parser.add_argument("--type-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    training = json.loads(args.training_manifest.read_text(encoding="utf-8"))
    typed = json.loads(args.type_manifest.read_text(encoding="utf-8"))
    source_records = training.get("records")
    type_records = typed.get("records")
    if not isinstance(source_records, list) or len(source_records) != 96:
        raise RuntimeError("training manifest must contain exactly 96 records")
    if not isinstance(type_records, list) or len(type_records) != 96:
        raise RuntimeError("type manifest must contain exactly 96 records")

    screening_tasks: list[dict[str, Any]] = []
    for rank, (record, type_record) in enumerate(zip(source_records, type_records), start=1):
        if record["task_id"] != type_record["task_id"]:
            raise RuntimeError(f"type/task mismatch at rank {rank}")
        task = {
            "screen_rank": rank,
            "boundary_role": "training_screen",
            "target_model_screening_allowed": True,
            "ordered_index": int(record["ordered_index"]),
            "qualified_rank": rank,
            "task_id": record["task_id"],
            "source_relative_task_path": record.get("source_relative_path", record["task_id"]),
            "task_tree_sha256": record["task_tree_sha256"],
            "primary_family": type_record["primary_family"],
            "type_record_sha256": sha256_json(type_record),
            "sif": {
                "path": record["sif"]["path"],
                "bytes": int(record["sif"]["bytes"]),
                "sha256": record["sif"]["sha256"],
            },
        }
        screening_tasks.append(task)

    rollout_keys: list[dict[str, Any]] = []
    for task in screening_tasks:
        rank = int(task["screen_rank"])
        for slot in range(1, ROLLOUTS_PER_TASK + 1):
            rollout_keys.append(
                {
                    "canonical_key": f"screen_rank_{rank:03d}_slot_{slot:02d}",
                    "screen_rank": rank,
                    "rollout_slot": slot,
                    "task_id": task["task_id"],
                    "ordered_index": task["ordered_index"],
                    "qualified_rank": task["qualified_rank"],
                    "task_tree_sha256": task["task_tree_sha256"],
                    "sif_sha256": task["sif"]["sha256"],
                    "sif_bytes": task["sif"]["bytes"],
                    "sif_server_path": task["sif"]["path"],
                    "effective_seed": effective_seed(rank, slot),
                }
            )

    payload = {
        "schema_version": "formal_v23_h8_diversity_screen_execution_manifest_v1",
        "status": "FORMAL_V23_H8_SCREEN_FROZEN_MODEL_FREE_768_KEYS",
        "dataset_revision": DATASET_REVISION,
        "source_commit": SOURCE_COMMIT,
        "formal_horizon": "H8",
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
        "screening_tasks": screening_tasks,
        "rollout_keys": rollout_keys,
        "seed_formula": "70000 + (screen_rank - 1) * 8 + (rollout_slot - 1)",
        "difficulty_bands": {
            "FLOOR": "0/8",
            "HARD_RESERVE": "1/8",
            "CORE_MIXED": "2..6/8",
            "NEAR_CEILING": "7..8/8",
        },
    }
    payload["canonical_manifest_sha256"] = sha256_json(payload)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "canonical_manifest_sha256": payload["canonical_manifest_sha256"], "tasks": 96, "rollout_keys": 768}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
