#!/usr/bin/env python3
"""Freeze the already-authorized Task86 five-update GRPO input schedule.

This only reads the frozen Task83 parquet and Task86 split manifest. It never
reads reward outcomes, loads a model, imports torch, or runs an environment.
The generated parquet is a new Task86 derivative; the source parquet is never
modified.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
from typing import Any

FROZEN_SOURCE_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
FROZEN_SOURCE_PARQUET = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/"
    "training/seed17_n20_controlled_20260927/data/train20_seed17.parquet"
)
SPLIT_PATH = Path(__file__).with_name("task86_split_eval_manifest.json")
SPLIT_SHA256 = "b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e"
SOURCE_EXECUTION_MANIFEST_SHA256 = "c5d9770377fd320c9771a415905ae19ed49820a8f8b6d3f07c1c1d37df5bf3c4"
MERGE_RECEIPT = Path(
    "/mnt/data/ywj/task86_sft_grpo_20261018/status/TASK86_M2_RECOVERY03_MERGE_RECEIPT.json"
)
M2_MODEL_ROOT = Path(
    "/mnt/data/ywj/task86_sft_grpo_20261018/models/m2_terminal_sft_recovery03"
)
EXPECTED_TASK_SELECTION = (
    "for update u in 0..4, select train_task_ids[(2*u+j) mod 10] for j in 0..3; "
    "each train task occurs exactly twice"
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def canonical_sha256(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def schedule_ids(train_ids: list[str]) -> list[list[str]]:
    if len(train_ids) != 10 or len(set(train_ids)) != 10:
        raise ValueError("frozen Task86 GRPO schedule requires exactly 10 unique train IDs")
    return [[train_ids[(2 * update + j) % 10] for j in range(4)] for update in range(5)]


def task_input_identity(row: dict[str, Any]) -> str:
    extra = copy.deepcopy(row.get("extra_info") or {})
    # These fields label the repeated schedule row; they are not part of the
    # underlying task/environment input and are validated separately.
    extra.pop("schedule_update", None)
    extra.pop("pilot_schedule_row", None)
    identity = {
        "prompt": row.get("prompt"),
        "env_class": row.get("env_class"),
        "reward_spec": row.get("reward_spec"),
        "extra_info": extra,
    }
    return canonical_sha256(identity)


def build(source: Path, split_path: Path, output: Path, manifest_path: Path) -> dict[str, Any]:
    import pyarrow as pa
    import pyarrow.parquet as pq

    if sha256_file(source) != FROZEN_SOURCE_PARQUET_SHA256:
        raise ValueError("frozen Task83 source parquet SHA256 mismatch")
    if sha256_file(split_path) != SPLIT_SHA256:
        raise ValueError("frozen Task86 split manifest SHA256 mismatch")
    split = json.loads(split_path.read_text(encoding="utf-8"))
    schedule_contract = split["grpo_schedule"]
    if schedule_contract.get("updates") != 5 or schedule_contract.get("tasks_per_update") != 4:
        raise ValueError("Task86 frozen GRPO budget is not five updates × four tasks")
    if schedule_contract.get("rollouts_per_task") != 4 or schedule_contract.get("seed") != 17:
        raise ValueError("Task86 frozen GRPO rollout/seed contract changed")
    if schedule_contract.get("task_selection") != EXPECTED_TASK_SELECTION:
        raise ValueError("Task86 frozen reward-independent task-selection rule changed")

    train_ids = list(split["train_task_ids"])
    heldout_ids = list(split["heldout_eval_task_ids"])
    if len(set(train_ids) & set(heldout_ids)) != 0:
        raise ValueError("train/heldout task leakage")
    updates = schedule_ids(train_ids)
    table = pq.read_table(source)
    source_rows = table.to_pylist()
    rows_by_id: dict[str, dict[str, Any]] = {}
    for row in source_rows:
        task_id = (row.get("extra_info") or {}).get("task_id")
        if not isinstance(task_id, str) or task_id in rows_by_id:
            raise ValueError(f"source task ID is missing or non-unique: {task_id!r}")
        rows_by_id[task_id] = row
    if set(rows_by_id) != set(train_ids) | set(heldout_ids):
        raise ValueError("source Task83 rows do not exactly cover the frozen Task86 split")

    scheduled_rows: list[dict[str, Any]] = []
    schedule_entries: list[dict[str, Any]] = []
    identities: dict[str, str] = {}
    for update_index, task_group in enumerate(updates, start=1):
        for task_id in task_group:
            row = copy.deepcopy(rows_by_id[task_id])
            extra = row["extra_info"]
            extra["schedule_update"] = update_index
            extra["pilot_schedule_row"] = len(scheduled_rows)
            identities.setdefault(task_id, task_input_identity(row))
            if identities[task_id] != task_input_identity(row):
                raise ValueError(f"repeated task input identity changed for {task_id}")
            schedule_entries.append(
                {
                    "row_index": len(scheduled_rows),
                    "update": update_index,
                    "task_id": task_id,
                    "task_input_sha256": identities[task_id],
                    "sif_path": str((row.get("extra_info") or {}).get("sif_path", "")),
                    "sif_sha256": str((row.get("extra_info") or {}).get("sif_sha256", "")),
                    "rollouts": 4,
                    "fresh_environment_and_generation_required": True,
                }
            )
            scheduled_rows.append(row)
    if len(scheduled_rows) != 20 or len(schedule_entries) != 20:
        raise ValueError("derived Task86 GRPO input must have exactly 20 prompt rows")
    for update_index in range(1, 6):
        group = [x["task_id"] for x in schedule_entries if x["update"] == update_index]
        if len(group) != 4 or len(set(group)) != 4 or group != updates[update_index - 1]:
            raise ValueError(f"update {update_index} does not match the frozen four-distinct-task schedule")
    counts = {task_id: sum(task_id in group for group in updates) for task_id in train_ids}
    if any(count != 2 for count in counts.values()):
        raise ValueError("each Task86 train task must appear exactly twice")

    m2_receipt = json.loads(MERGE_RECEIPT.read_text(encoding="utf-8"))
    if m2_receipt.get("status") != "TASK86_M2_RECOVERY03_MERGE_COMPLETE":
        raise ValueError("M2 merge receipt is not complete")
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    if output.exists() or output.is_symlink() or manifest_path.exists() or manifest_path.is_symlink():
        raise FileExistsError("refusing to overwrite a Task86 schedule artifact")
    scheduled_table = pa.Table.from_pylist(scheduled_rows, schema=table.schema)
    temp_output = output.with_name(f".{output.name}.tmp-{os.getpid()}")
    temp_manifest = manifest_path.with_name(f".{manifest_path.name}.tmp-{os.getpid()}")
    if temp_output.exists() or temp_output.is_symlink() or temp_manifest.exists() or temp_manifest.is_symlink():
        raise FileExistsError("refusing to reuse a Task86 schedule temporary artifact")
    temp_output.touch(exist_ok=False)
    pq.write_table(scheduled_table, temp_output, compression="zstd")
    with temp_output.open("rb") as handle:
        os.fsync(handle.fileno())
    manifest = {
        "schema": "task86_grpo_schedule_v1",
        "issue": "https://github.com/Back2p/RLSD-Terminal/issues/1",
        "schedule_builder_sha256": sha256_file(Path(__file__).resolve()),
        "source_task83_parquet": str(source),
        "source_task83_parquet_sha256": FROZEN_SOURCE_PARQUET_SHA256,
        "source_task83_execution_manifest_sha256": SOURCE_EXECUTION_MANIFEST_SHA256,
        "task86_split_manifest_sha256": SPLIT_SHA256,
        "task86_train_task_ids_in_frozen_order": train_ids,
        "task86_heldout_task_ids": heldout_ids,
        "reward_independent_selection": True,
        "reward_values_read_for_selection": False,
        "schedule_rule": EXPECTED_TASK_SELECTION,
        "updates": 5,
        "tasks_per_update": 4,
        "rollouts_per_task": 4,
        "total_fresh_rollouts": 80,
        "optimizer_update_cap": 10,
        "rollout_cap": 160,
        "seed": 17,
        "derived_parquet_path": str(output),
        "derived_parquet_sha256": sha256_file(temp_output),
        "derived_parquet_rows": 20,
        "unique_train_task_count": 10,
        "task_occurrences": counts,
        "m2_model_tree_sha256": m2_receipt["merged_tree_inventory_sha256"],
        "m2_merge_receipt_sha256": sha256_file(MERGE_RECEIPT),
        "model_path": str(M2_MODEL_ROOT),
        "entries": schedule_entries,
        "execution_contract": {
            "dataloader": "frozen Task83 TurnCreditTrainerMixin reads parquet without shuffle",
            "per_update": "four distinct train tasks × four newly generated rollouts per task",
            "duplicate_task_rows": "each selected train task occurs in two distinct updates, never twice within one update",
            "heldout_ids_in_parquet": False,
            "source_parquet_modified": False,
        },
    }
    manifest["canonical_sha256"] = canonical_sha256(manifest)
    with temp_manifest.open("xb") as handle:
        handle.write((json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8"))
        handle.flush()
        os.fsync(handle.fileno())
    # Hard-link publication is exclusive: it cannot overwrite a path that
    # appeared after the initial absence check. A crash between the two links
    # leaves a detectable partial pair; the next run refuses it.
    os.link(temp_output, output)
    os.unlink(temp_output)
    os.link(temp_manifest, manifest_path)
    os.unlink(temp_manifest)
    for parent in {output.parent, manifest_path.parent}:
        fd = os.open(parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=FROZEN_SOURCE_PARQUET)
    parser.add_argument("--split", type=Path, default=SPLIT_PATH)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.source, args.split, args.output, args.manifest)
    print(json.dumps({k: result[k] for k in (
        "canonical_sha256", "derived_parquet_sha256", "derived_parquet_rows",
        "task86_train_task_ids_in_frozen_order", "task_occurrences", "m2_model_tree_sha256"
    )}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
