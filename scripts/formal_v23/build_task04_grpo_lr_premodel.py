#!/usr/bin/env python3
"""Build immutable model-free TASK04 GRPO LR inputs from sealed TASK03 bytes."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import uuid
from pathlib import Path
from typing import Any


TASK03_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04")
TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
N20_ROOT = Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927")
MODEL_ROOT = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")

FROZEN_SOURCES = {
    "resolved_config": ("configs/task03_resolved.json", "2a2b777056df69a0763490f51dd14803de30b6620d666d6b6679e167bf2bf7d3"),
    "train_parquet": ("data/task03_train_seed17_schedule20001_20020.parquet", "7d7a2ecc1f86b893f4615656745dda47e6dcc13af10bc6c12e78caea173fe993"),
    "training_schedule": ("manifests/task03_training_schedule.json", "bcd749501f15d3bedfcc7b8a77a3f4a416e1599faac0674a88fac49ef9e403d4"),
    "rollout_seed_map": ("manifests/task03_rollout_seed_map.json", "df11628ac9430e4b0b481d60211f16b822a03d33a6949bd42fd6e81cdcea7c91"),
    "task03_premodel_manifest": ("manifests/task03_premodel_manifest.json", "924665ae364442cbfef457b6d62763aa7368df900a93a66953f6c07d0e561a11"),
    "evaluation_manifest": ("manifests/task03_eval_manifest.json", "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864"),
    "n20_training_parquet": (None, "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"),
    "base_model_config": (None, "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"),
    "trainer_source": ("runtime/turn_credit_pilot_train.py", "fbd06f09062680a70f6a5f98b5d339978ae6343bc4138a1348a45f45909a456d"),
    "evaluator_source": ("runtime/task03_eval.py", "f93b649863b0c9707d64cb61b7ddfdeade274ffd2c3ff5159d5dfb75d8db0476"),
    "environment_adapter": ("runtime/n20_termigen_adapter.py", "f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051"),
}

ALLOWED_CONFIG_DIFFS = {
    "/data/train_data/0",
    "/trainer/ckpt_path",
    "/trainer/export_path",
    "/trainer/project_name",
    "/trainer/run_name",
    "/trainer/policy/optimizer_config/lr",
    "/trainer/turn_credit/accounting_path",
    "/trainer/turn_credit/optimizer_event_path",
    "/trainer/turn_credit/provenance_path",
    "/trainer/turn_credit/checkpoint_steps",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def diff_paths(left: Any, right: Any, path: str = "") -> set[str]:
    if isinstance(left, dict) and isinstance(right, dict):
        if left.keys() != right.keys():
            return {path or "/"}
        output: set[str] = set()
        for key in sorted(left):
            output |= diff_paths(left[key], right[key], f"{path}/{key}")
        return output
    if isinstance(left, list) and isinstance(right, list):
        if len(left) != len(right):
            return {path or "/"}
        output: set[str] = set()
        for index, (old, new) in enumerate(zip(left, right)):
            output |= diff_paths(old, new, f"{path}/{index}")
        return output
    return set() if left == right else {path or "/"}


def derive_schedule(source: dict[str, Any]) -> dict[str, Any]:
    batches = list(source["batches"][:10])
    if len(batches) != 10 or [item["protocol_update"] for item in batches] != list(range(1, 11)):
        raise RuntimeError("TASK03 frozen schedule does not have an exact first-ten prefix")
    if any(item.get("tasks_per_update") != 4 or item.get("rollouts_per_task") != 4 or item.get("trajectory_count") != 16 for item in batches):
        raise RuntimeError("first-ten update schedule differs from 4 tasks x 4 fresh rollouts")
    return {
        **source,
        "schema_version": "formal_v23_task04_grpo_lr_first10_schedule_v1",
        "protocol_updates": 10,
        "batches": batches,
        "total_task_presentations": 40,
        "total_canonical_training_trajectories": 160,
        "checkpoint_export_steps": [10],
        "source_schedule_sha256": FROZEN_SOURCES["training_schedule"][1],
    }


def derive_seed_map(source: dict[str, Any]) -> dict[str, Any]:
    entries = [entry for entry in source["entries"] if int(entry["protocol_update"]) <= 10]
    if len(entries) != 1280:
        raise RuntimeError(f"first-ten rollout seed map must have 1,280 entries, found {len(entries)}")
    seeds = [int(entry["request_seed"]) for entry in entries]
    if len(set(seeds)) != len(seeds):
        raise RuntimeError("first-ten rollout request seeds collide")
    if any(int(entry["trainer_seed"]) != 17 for entry in entries):
        raise RuntimeError("first-ten rollout seed map changed trainer seed")
    return {
        "schema_version": "formal_v23_task04_grpo_lr_first10_seed_map_v1",
        "source_seed_map_sha256": FROZEN_SOURCES["rollout_seed_map"][1],
        "source_seed_formula": source["seed_formula"],
        "trainer_seed": 17,
        "protocol_updates": 10,
        "schedule_update_namespaces": list(range(20001, 20011)),
        "entry_count": len(entries),
        "unique_seed_count": len(set(seeds)),
        "source_collision_audit": source["collision_audit"],
        "entries": entries,
    }


def derive_pythonpath_order(task04_root: Path, arm: str, source_order: list[str]) -> list[str]:
    if arm not in {"lr_low", "lr_high"}:
        raise ValueError(f"unknown TASK04 arm for runtime import plan: {arm}")
    if not source_order or len(source_order) != len(set(source_order)):
        raise RuntimeError("frozen TASK03 runtime import order is empty or contains duplicates")
    common_runtime = str(task04_root / "runtime")
    arm_runtime = str(task04_root / "runtime" / arm)
    effective_order = [arm_runtime, common_runtime, *source_order]
    if len(effective_order) != len(set(effective_order)):
        raise RuntimeError("TASK04 runtime import order contains a duplicate path")
    return effective_order


def verify_model_file_identity(model_root: Path, frozen_model: dict[str, Any]) -> list[dict[str, Any]]:
    """Verify every loader-relevant model file pinned by the TASK03 manifest.

    The upstream model directory contains non-loader sidecars in addition to
    the 12 frozen inputs, so this deliberately verifies the manifest's exact
    input inventory rather than rejecting harmless README/license/cache
    entries. Unexpected model-weight candidates are rejected to prevent a
    shadow checkpoint from silently changing the selected model.
    """
    expected_path = frozen_model.get("path")
    expected_realpath = frozen_model.get("realpath")
    if not isinstance(expected_path, str) or not isinstance(expected_realpath, str):
        raise RuntimeError("frozen TASK03 model path/realpath is missing")
    if model_root.as_posix() != expected_path:
        raise RuntimeError(f"model path differs from frozen TASK03 identity: {model_root}")
    if model_root.is_symlink() or not model_root.is_dir():
        raise RuntimeError("frozen Qwen3-8B root is missing, not a directory, or a symlink")
    actual_realpath = model_root.resolve(strict=True).as_posix()
    if actual_realpath != expected_realpath:
        raise RuntimeError(f"model realpath differs from frozen TASK03 identity: {actual_realpath}")

    frozen_files = frozen_model.get("files")
    if not isinstance(frozen_files, dict) or len(frozen_files) != 12:
        raise RuntimeError("TASK03 model manifest must pin exactly the 12 loader input files")
    expected_names = set(frozen_files)
    loader_candidate_suffixes = (
        ".safetensors", ".bin", ".pt", ".pth", ".gguf", ".json", ".txt", ".model"
    )
    actual_loader_candidates = {
        path.name
        for path in model_root.iterdir()
        if path.is_file() and path.name.endswith(loader_candidate_suffixes)
    }
    expected_loader_candidates = {
        name for name in expected_names
        if name.endswith(loader_candidate_suffixes)
    }
    if actual_loader_candidates != expected_loader_candidates:
        raise RuntimeError(
            "model loader-input inventory differs from frozen TASK03 manifest: "
            f"actual={sorted(actual_loader_candidates)} expected={sorted(expected_loader_candidates)}"
        )

    verified = []
    for name in sorted(frozen_files):
        relative = Path(name)
        if relative.is_absolute() or len(relative.parts) != 1 or name in {".", ".."}:
            raise RuntimeError(f"invalid model manifest filename: {name!r}")
        record = frozen_files[name]
        if not isinstance(record, dict):
            raise RuntimeError(f"invalid model file record for {name}")
        path = model_root / name
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"frozen model input is missing or is a symlink: {path}")
        if record.get("path") != path.as_posix():
            raise RuntimeError(f"frozen model path record differs for {name}")
        size = path.stat().st_size
        if size != record.get("bytes"):
            raise RuntimeError(f"frozen model byte size differs for {name}: {size}")
        digest = sha256_file(path)
        if digest != record.get("sha256"):
            raise RuntimeError(f"frozen model SHA256 differs for {name}: {digest}")
        verified.append({"path": path.as_posix(), "bytes": size, "sha256": digest})
    return verified


def write_new(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    fsync_dir(path.parent)


def write_json_new(path: Path, value: Any) -> None:
    payload = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    write_new(path, payload)


def fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def ensure_parent_directory(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def make_arm_config(base: dict[str, Any], task04_root: Path, arm: str, lr: float) -> dict[str, Any]:
    config = json.loads(json.dumps(base))
    run = task04_root / "runs" / arm
    config["data"]["train_data"] = [str(task04_root / "data/task04_train_seed17_first10.parquet")]
    config["trainer"]["ckpt_path"] = str(run / "checkpoints")
    config["trainer"]["export_path"] = str(run / "exports")
    config["trainer"]["project_name"] = f"formal_v23_task04_grpo_lr_{arm}"
    config["trainer"]["run_name"] = f"task04_grpo_lr_{arm}_seed17_u10"
    config["trainer"]["policy"]["optimizer_config"]["lr"] = lr
    config["trainer"]["turn_credit"]["accounting_path"] = str(run / "metrics/accounting.jsonl")
    config["trainer"]["turn_credit"]["optimizer_event_path"] = str(run / "metrics/optimizer_steps.jsonl")
    config["trainer"]["turn_credit"]["provenance_path"] = str(run / "metrics/provenance.jsonl")
    config["trainer"]["turn_credit"]["checkpoint_steps"] = [10]
    paths = diff_paths(base, config)
    if paths != ALLOWED_CONFIG_DIFFS:
        raise RuntimeError(f"resolved config diff differs from frozen allowlist: {sorted(paths)}")
    if config["trainer"]["turn_credit"]["save_final_export"] is not False:
        raise RuntimeError("final duplicate export must remain disabled")
    if config["trainer"]["ckpt_interval"] != -1 or config["trainer"]["hf_save_interval"] != -1:
        raise RuntimeError("ordinary periodic checkpoint/export must remain disabled")
    if config["trainer"]["max_ckpts_to_keep"] != 3:
        raise RuntimeError("frozen retention setting changed")
    if config["trainer"]["epochs"] != 1 or config["trainer"]["train_batch_size"] != 4:
        raise RuntimeError("10-update dataloader geometry changed")
    return config


def build(task03_root: Path, task04_root: Path, n20_root: Path, model_root: Path) -> dict[str, Any]:
    if task04_root.exists() or task04_root.is_symlink():
        raise RuntimeError(f"TASK04 output root already exists; refusing overwrite: {task04_root}")
    if not task04_root.parent.is_dir():
        raise RuntimeError(f"TASK04 parent is missing: {task04_root.parent}")

    source_paths = {
        key: task03_root / relative
        for key, (relative, _) in FROZEN_SOURCES.items()
        if relative is not None
    }
    source_paths["n20_training_parquet"] = n20_root / "data/train20_seed17.parquet"
    source_paths["base_model_config"] = model_root / "config.json"
    for key, path in source_paths.items():
        expected = FROZEN_SOURCES[key][1]
        actual = sha256_file(path)
        if actual != expected:
            raise RuntimeError(f"frozen source SHA256 mismatch for {key}: {actual}")

    import pyarrow.parquet as pq

    source_parquet = source_paths["train_parquet"]
    source_table = pq.read_table(source_parquet)
    if source_table.num_rows != 80:
        raise RuntimeError(f"TASK03 source training Parquet must have 80 rows, found {source_table.num_rows}")
    rows = source_table.to_pylist()
    prefix_rows = rows[:40]
    if [int(row["extra_info"]["schedule_update"]) for row in prefix_rows] != [value for value in range(20001, 20011) for _ in range(4)]:
        raise RuntimeError("first 40 Parquet rows are not exactly source schedule updates 20001-20010")

    schedule = json.loads(source_paths["training_schedule"].read_text(encoding="utf-8"))
    seed_map = json.loads(source_paths["rollout_seed_map"].read_text(encoding="utf-8"))
    task03_premodel = json.loads(source_paths["task03_premodel_manifest"].read_text(encoding="utf-8"))
    model_file_identity = verify_model_file_identity(
        model_root, task03_premodel["source_inputs"]["model"]
    )
    source_pythonpath_order = task03_premodel["effective_runtime_import_plan"]["pythonpath_order"]
    if len(source_pythonpath_order) != 8 or len(set(source_pythonpath_order)) != 8:
        raise RuntimeError("pinned TASK03 runtime import plan is incomplete or duplicated")
    task04_schedule = derive_schedule(schedule)
    task04_seed_map = derive_seed_map(seed_map)
    expected_by_update = {int(batch["schedule_update_namespace"]): batch["task_ids"] for batch in task04_schedule["batches"]}
    row_manifest = []
    for index, row in enumerate(prefix_rows):
        info = row["extra_info"]
        update = int(info["schedule_update"])
        if int(info["seed"]) != 17 or info["task_id"] not in expected_by_update[update]:
            raise RuntimeError(f"task/seed mismatch in first-ten source row {index}")
        row_manifest.append({
            "row_index": index,
            "protocol_update": update - 20000,
            "schedule_update_namespace": update,
            "task_id": info["task_id"],
            "canonical_row_sha256": canonical_sha(row),
            "student_prompt_sha256": canonical_sha(row["prompt"]),
            "source_task_tree_sha256": info["task_tree_sha256"],
            "source_sif_sha256": info["sif_sha256"],
            "oracle_guideline_sha256": hashlib.sha256(info["oracle_guideline"].encode("utf-8")).hexdigest(),
        })
    for update, expected_ids in expected_by_update.items():
        observed_ids = [row["extra_info"]["task_id"] for row in prefix_rows if int(row["extra_info"]["schedule_update"]) == update]
        if observed_ids != expected_ids:
            raise RuntimeError(f"update {update} task order mismatch: {observed_ids}")

    base_config = json.loads(source_paths["resolved_config"].read_text(encoding="utf-8"))
    arms = {
        "lr_low": make_arm_config(base_config, task04_root, "lr_low", 5e-7),
        "lr_high": make_arm_config(base_config, task04_root, "lr_high", 2e-6),
    }
    staging_root = task04_root.parent / f".{task04_root.name}.staging-{uuid.uuid4().hex}"
    staging_root.mkdir(mode=0o755)
    try:
        data_path = staging_root / "data/task04_train_seed17_first10.parquet"
        table = source_table.slice(0, 40)
        ensure_parent_directory(data_path)
        pq.write_table(table, data_path, compression="zstd", version="2.6")
        with data_path.open("rb") as stream:
            os.fsync(stream.fileno())
        fsync_dir(data_path.parent)
        written_rows = pq.read_table(data_path).to_pylist()
        if [canonical_sha(row) for row in written_rows] != [canonical_sha(row) for row in prefix_rows]:
            raise RuntimeError("derived Parquet decoded rows differ from the exact source first-40 rows")

        write_json_new(staging_root / "configs/lr_low_resolved.json", arms["lr_low"])
        write_json_new(staging_root / "configs/lr_high_resolved.json", arms["lr_high"])
        write_json_new(staging_root / "manifests/task04_training_schedule.json", task04_schedule)
        write_json_new(staging_root / "manifests/task04_rollout_seed_map.json", task04_seed_map)
        write_json_new(staging_root / "manifests/task04_train_rows_manifest.json", {
            "status": "TASK04_FIRST10_ROWS_DERIVED_FROM_FROZEN_TASK03_PARQUET",
            "source_parquet_sha256": FROZEN_SOURCES["train_parquet"][1],
            "derived_parquet_sha256": sha256_file(data_path),
            "row_count": len(row_manifest),
            "protocol_updates": 10,
            "rows": row_manifest,
        })

        files = []
        for path in sorted(item for item in staging_root.rglob("*") if item.is_file()):
            files.append({
                "path": path.relative_to(staging_root).as_posix(),
                "size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            })
        manifest = {
            "status": "TASK04_MODEL_FREE_INPUTS_BUILT_NO_MODEL_AUTHORIZATION",
            "protocol": 164,
            "task04_root": str(task04_root),
            "task03_root": str(task03_root),
            "n20_root": str(n20_root),
            "model_root": str(model_root),
            "source_hashes": {key: FROZEN_SOURCES[key][1] for key in source_paths},
            "frozen_model_file_identity": model_file_identity,
            "source_runtime_pythonpath_order": source_pythonpath_order,
            "arm_runtime_pythonpath_order": {
                arm: derive_pythonpath_order(task04_root, arm, source_pythonpath_order)
                for arm in ("lr_low", "lr_high")
            },
            "source_row_count": 80,
            "derived_row_indices": [0, 39],
            "derived_row_count": 40,
            "updates": 10,
            "tasks_per_update": 4,
            "rollouts_per_task": 4,
            "canonical_training_trajectories_per_arm": 160,
            "seed_map_entries": len(task04_seed_map["entries"]),
            "seed_map_unique_request_seeds": task04_seed_map["unique_seed_count"],
            "config_diff_allowlist": sorted(ALLOWED_CONFIG_DIFFS),
            "config_diff_paths": {
                arm: sorted(diff_paths(base_config, config)) for arm, config in arms.items()
            },
            "checkpoint_steps": [10],
            "endpoint_manifest_sha256": FROZEN_SOURCES["evaluation_manifest"][1],
            "optimizer_updates_at_build": 0,
            "model_calls_at_build": 0,
            "critic_calls_at_build": 0,
            "teacher_forwards_at_build": 0,
            "files_excluding_this_manifest": files,
            "builder_sha256": sha256_file(Path(__file__).resolve()),
        }
        write_json_new(staging_root / "manifests/task04_premodel_manifest.json", manifest)
        fsync_dir(staging_root)
        if task04_root.exists() or task04_root.is_symlink():
            raise RuntimeError("TASK04 output root appeared during build; refusing rename/overwrite")
        os.rename(staging_root, task04_root)
        fsync_dir(task04_root.parent)
    except BaseException:
        # Preserve the failed staging directory for audit; never clean or retry.
        raise
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task03-root", type=Path, default=TASK03_ROOT)
    parser.add_argument("--task04-root", type=Path, default=TASK04_ROOT)
    parser.add_argument("--n20-root", type=Path, default=N20_ROOT)
    parser.add_argument("--model-root", type=Path, default=MODEL_ROOT)
    args = parser.parse_args()
    result = build(args.task03_root, args.task04_root, args.n20_root, args.model_root)
    print(json.dumps({
        "status": result["status"],
        "task04_root": result["task04_root"],
        "derived_rows": result["derived_row_count"],
        "seed_map_entries": result["seed_map_entries"],
        "arms": result["config_diff_paths"],
        "model_calls": result["model_calls_at_build"],
    }, sort_keys=True))


if __name__ == "__main__":
    main()
