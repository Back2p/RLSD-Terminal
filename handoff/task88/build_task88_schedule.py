#!/usr/bin/env python3
"""Build a reward-independent Task88 GRPO schedule from frozen Task86 rows.

The input rows are reused only as prompt/environment records. No generated
trajectory is copied. The existing Task86 shuffle=True/seed=17 loader behavior
is simulated with the pinned StatefulDataLoader, and row placement is inverted
so each actual four-prompt optimizer batch matches the frozen four-task group.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


TASK86_ROOT = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
TASK86_BUNDLE = TASK86_ROOT / "recovery04_raychildfix"
TASK86_PREFLIGHT = TASK86_BUNDLE / "task86_grpo_preflight.py"
SCHEDULE_PATH = TASK86_ROOT / "manifests/TASK86_GRPO_SCHEDULE_RECOVERY03.json"
SPLIT_PATH = TASK86_ROOT / "manifests/task86_split_eval_manifest.json"
PARQUET_PATH = TASK86_ROOT / "data/grpo_train10_schedule_seed17_recovery03.parquet"
EXPECTED_SCHEDULE_CANONICAL = "43553bc1181a20fc638b754113db4a196b37e01fc054e2a1017e1e8ac374621d"
EXPECTED_PARQUET_SHA256 = "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c"
EXPECTED_SPLIT_SHA256 = "b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def write_exclusive(path: Path, raw: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return hashlib.sha256(raw).hexdigest()


def identity_collate(rows: list[dict[str, int]]) -> list[dict[str, int]]:
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arm", choices=("A", "B"), required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args()

    if not args.output_root.is_absolute() or not str(args.output_root).startswith("/mnt/data/ywj/task88_grpo_20261018/"):
        raise SystemExit("output root must be a new Task88-owned subdirectory")
    if not TASK86_PREFLIGHT.is_file():
        raise SystemExit("frozen Task86 preflight helper is absent")
    if not SCHEDULE_PATH.is_file() or not PARQUET_PATH.is_file() or not SPLIT_PATH.is_file():
        raise SystemExit("a required frozen Task86 schedule/split/parquet input is absent")
    if sha256_file(PARQUET_PATH) != EXPECTED_PARQUET_SHA256:
        raise SystemExit("frozen Task86 parquet SHA256 mismatch")
    if sha256_file(SPLIT_PATH) != EXPECTED_SPLIT_SHA256:
        raise SystemExit("frozen Task86 split SHA256 mismatch")

    schedule_bytes = SCHEDULE_PATH.read_bytes()
    schedule = json.loads(schedule_bytes)
    body = {key: value for key, value in schedule.items() if key != "canonical_sha256"}
    observed_canonical = canonical_sha(body)
    if schedule.get("canonical_sha256") != EXPECTED_SCHEDULE_CANONICAL or observed_canonical != EXPECTED_SCHEDULE_CANONICAL:
        raise SystemExit("frozen Task86 schedule canonical SHA mismatch")
    entries = schedule.get("entries")
    train_ids = schedule.get("task86_train_task_ids_in_frozen_order")
    if not isinstance(entries, list) or len(entries) != 20 or not isinstance(train_ids, list) or len(train_ids) != 10 or len(set(train_ids)) != 10:
        raise SystemExit("frozen Task86 schedule must bind 20 entries over 10 unique train IDs")

    sys.path.insert(0, str(TASK86_BUNDLE))
    import task86_grpo_preflight as pf
    import pyarrow as pa
    import pyarrow.parquet as pq
    import torch
    import torchdata
    from torchdata.stateful_dataloader import StatefulDataLoader

    split = json.loads(SPLIT_PATH.read_text(encoding="utf-8"))
    if split.get("train_task_ids") != train_ids:
        raise SystemExit("Task86 split and train schedule task order differ")
    heldout = set(split.get("heldout_eval_task_ids", []))
    if heldout.intersection(train_ids):
        raise SystemExit("frozen train IDs overlap Task86 heldout DEV IDs")

    table = pq.read_table(PARQUET_PATH)
    source_rows = table.to_pylist()
    if len(source_rows) != 20:
        raise SystemExit(f"frozen parquet has {len(source_rows)} rows, expected 20")
    for index, (row, entry) in enumerate(zip(source_rows, entries, strict=True)):
        extra = row.get("extra_info") or {}
        if extra.get("task_id") != entry.get("task_id"):
            raise SystemExit(f"Task86 source row {index} task ID differs from frozen schedule")
        if pf._task86_input_sha256(row) != entry.get("task_input_sha256"):
            raise SystemExit(f"Task86 source row {index} input identity differs from frozen schedule")

    by_task: dict[str, list[int]] = defaultdict(list)
    for index, entry in enumerate(entries):
        by_task[str(entry["task_id"])].append(index)
    if set(by_task) != set(train_ids) or any(len(by_task[task_id]) != 2 for task_id in train_ids):
        raise SystemExit("Task86 schedule must provide exactly two identical-input source rows per train task")

    updates = 15 if args.arm == "A" else 20
    repeats = updates // 5
    if updates % 5:
        raise SystemExit("Task88 extension must be an integer repeat of the frozen five-update block")
    desired_updates: list[list[str]] = []
    for update in range(1, updates + 1):
        base_update = ((update - 1) % 5) + 1
        group = [str(row["task_id"]) for row in entries if int(row["update"]) == base_update]
        if len(group) != 4 or len(set(group)) != 4:
            raise SystemExit(f"frozen Task86 base update {base_update} is not four distinct tasks")
        desired_updates.append(group)
    desired_flat = [task_id for group in desired_updates for task_id in group]
    expected_per_task = 2 * repeats
    if Counter(desired_flat) != Counter({task_id: expected_per_task for task_id in train_ids}):
        raise SystemExit("Task88 extension does not balance task occurrences evenly")

    # Determine the exact sampler order used by Task83 RayPPOTrainer.
    marker_data = [{"dataset_index": index} for index in range(len(desired_flat))]
    generator = torch.Generator()
    generator.manual_seed(int(schedule["seed"]))
    loader = StatefulDataLoader(
        marker_data,
        batch_size=4,
        shuffle=True,
        drop_last=True,
        generator=generator,
        num_workers=8,
        collate_fn=identity_collate,
    )
    permutation = [int(row["dataset_index"]) for batch in loader for row in batch]
    if len(permutation) != len(desired_flat) or sorted(permutation) != list(range(len(desired_flat))):
        raise SystemExit("StatefulDataLoader did not yield the expected single-epoch index permutation")

    task_source_cycle: Counter[str] = Counter()
    desired_source_indices: list[int] = []
    for task_id in desired_flat:
        candidates = by_task[task_id]
        choice = task_source_cycle[task_id] % len(candidates)
        desired_source_indices.append(candidates[choice])
        task_source_cycle[task_id] += 1

    # The Parquet's physical row order is inverted against the actual shuffled
    # index sequence, so the production loader emits the predeclared schedule.
    physical_source_indices: list[int | None] = [None] * len(desired_flat)
    for logical_position, dataset_index in enumerate(permutation):
        physical_source_indices[dataset_index] = desired_source_indices[logical_position]
    if any(index is None for index in physical_source_indices):
        raise SystemExit("incomplete physical row assignment")
    output_table = table.take(pa.array(physical_source_indices, type=pa.int64()))

    # Re-run the same loader over actual ordered Task86 prompt rows and prove
    # the observed per-update task IDs equal the frozen schedule exactly.
    physical_rows = output_table.to_pylist()
    actual_loader = StatefulDataLoader(
        physical_rows,
        batch_size=4,
        shuffle=True,
        drop_last=True,
        generator=(lambda g: (g.manual_seed(int(schedule["seed"])), g)[1])(torch.Generator()),
        num_workers=8,
        collate_fn=identity_collate,
    )
    actual_updates: list[list[str]] = []
    for batch in actual_loader:
        group = [str((row.get("extra_info") or {}).get("task_id")) for row in batch]
        actual_updates.append(group)
    if actual_updates != desired_updates:
        raise SystemExit("replayed Task86 StatefulDataLoader order differs from the Task88 frozen update schedule")
    if any(len(set(group)) != 4 for group in actual_updates):
        raise SystemExit("a Task88 optimizer batch contains duplicate task IDs")

    task_rows = {str(entry["task_id"]): entry for entry in entries}
    update_manifest = []
    for update, group in enumerate(desired_updates, start=1):
        row_start = (update - 1) * 4
        slots = []
        for within_batch, task_id in enumerate(group):
            logical_position = row_start + within_batch
            source_row = desired_source_indices[logical_position]
            frozen = task_rows[task_id]
            slots.append({
                "prompt_slot": within_batch,
                "dataset_physical_row": permutation[logical_position],
                "source_task86_parquet_row": source_row,
                "task_id": task_id,
                "task_input_sha256": frozen["task_input_sha256"],
                "sif_path": frozen["sif_path"],
                "sif_sha256": frozen["sif_sha256"],
                "fresh_rollouts": 4,
            })
        update_manifest.append({"update": update, "cycle": (update - 1) // 5 + 1, "task_ids_in_loader_order": group, "slots": slots})

    final_parquet = args.output_root / f"arm_{args.arm.lower()}_train.parquet"
    final_manifest = args.output_root / f"arm_{args.arm.lower()}_schedule.json"
    if final_parquet.exists() or final_manifest.exists():
        raise SystemExit("Task88 schedule outputs already exist; refusing overwrite")
    final_parquet.parent.mkdir(parents=True, exist_ok=True)
    temp_parquet = final_parquet.with_name(final_parquet.name + ".tmp")
    if temp_parquet.exists():
        raise SystemExit("Task88 temporary Parquet path already exists")
    pq.write_table(output_table, temp_parquet, compression="zstd")
    with temp_parquet.open("rb") as stream:
        os.fsync(stream.fileno())
    os.replace(temp_parquet, final_parquet)
    dir_fd = os.open(final_parquet.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)

    sif_checks = []
    for task_id in train_ids:
        entry = task_rows[task_id]
        path = Path(entry["sif_path"])
        observed = sha256_file(path) if path.is_file() else None
        if observed != entry["sif_sha256"]:
            raise SystemExit(f"frozen SIF identity failed for {task_id}: {observed}")
        sif_checks.append({"task_id": task_id, "path": str(path), "sha256": observed, "status": "PASS"})

    manifest: dict[str, Any] = {
        "schema": "task88-grpo-balanced-repeat-task86-schedule-v1",
        "arm": args.arm,
        "updates": updates,
        "prompt_rows": updates * 4,
        "rollouts_per_prompt": 4,
        "fresh_rollout_slots": updates * 16,
        "seed": int(schedule["seed"]),
        "task_ids_in_frozen_task86_order": train_ids,
        "task_input_sha256_by_id": {task_id: task_rows[task_id]["task_input_sha256"] for task_id in train_ids},
        "task_occurrences": {task_id: desired_flat.count(task_id) for task_id in train_ids},
        "schedule_rule": "repeat the frozen Task86 five-update/four-distinct-task block in order; each 5-update cycle contains each of the 10 train tasks exactly twice",
        "sampler_contract": {
            "class": "torchdata.stateful_dataloader.StatefulDataLoader",
            "trainer_source": "/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train/skyrl_train/trainer.py",
            "trainer_source_sha256": sha256_file(Path("/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train/skyrl_train/trainer.py")),
            "shuffle": True,
            "batch_size": 4,
            "drop_last": True,
            "num_workers": 8,
            "seed": int(schedule["seed"]),
            "torch_version": torch.__version__,
            "torchdata_version": torchdata.__version__,
            "exact_sampler_permutation": permutation,
            "actual_loader_replay_matches_frozen_groups": True,
        },
        "base_task86_inputs": {
            "schedule_file_sha256": hashlib.sha256(schedule_bytes).hexdigest(),
            "schedule_canonical_sha256": observed_canonical,
            "train_parquet_sha256": sha256_file(PARQUET_PATH),
            "split_manifest_sha256": sha256_file(SPLIT_PATH),
            "task_ids_sha256": canonical_sha(train_ids),
        },
        "output_parquet": str(final_parquet),
        "output_parquet_sha256": sha256_file(final_parquet),
        "output_row_count": len(physical_rows),
        "updates_schedule": update_manifest,
        "sif_checks": sif_checks,
        "model_calls": 0,
        "rollouts": 0,
        "optimizer_updates": 0,
        "endpoint_trajectories": 0,
    }
    manifest["canonical_sha256"] = canonical_sha(manifest)
    raw = (json.dumps(manifest, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    manifest_file_sha = write_exclusive(final_manifest, raw)
    print(json.dumps({
        "status": "TASK88_SCHEDULE_PREFLIGHT_PASS",
        "arm": args.arm,
        "updates": updates,
        "fresh_rollout_slots": updates * 16,
        "unique_tasks": len(train_ids),
        "task_occurrences": manifest["task_occurrences"],
        "manifest_path": str(final_manifest),
        "manifest_file_sha256": manifest_file_sha,
        "manifest_canonical_sha256": manifest["canonical_sha256"],
        "parquet_path": str(final_parquet),
        "parquet_sha256": manifest["output_parquet_sha256"],
        "sif_hashes": len(sif_checks),
        "model_calls": 0,
        "optimizer_updates": 0,
    }, sort_keys=True, indent=2), flush=True)


if __name__ == "__main__":
    main()
