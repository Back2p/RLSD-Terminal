#!/usr/bin/env python3
"""Freeze the shared first-three-update Task86 data and matched Task39 A/C configs.

This is a CPU-only preclaim materializer. It does not create Claims, runtime
directories, Ray state, model copies, rollouts, or checkpoints.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
V12_CONFIG = REPO_ROOT / "handoff/task35_20261026/evidence/raw/TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V12.json"
R0_MANIFEST = REPO_ROOT / "handoff/task36_20261026/R0_BYTE_IDENTITY_MANIFEST.json"
PREREG = REPO_ROOT / "docs/evidence/task39/task39_environment_preregistration.json"
EVAL_SIF_MANIFEST = REPO_ROOT / "docs/evidence/task39/task39_final_primary_sif_manifest_locked_v2.json"
TASK86_PARQUET = Path("/mnt/data/ywj/task86_sft_grpo_20261018/data/grpo_train10_schedule_seed17_recovery03.parquet")
TASK86_SCHEDULE = Path("/mnt/data/ywj/task86_sft_grpo_20261018/manifests/TASK86_GRPO_SCHEDULE_RECOVERY03.json")
TASK39_ROOT = Path("/mnt/data/ywj/task39_rebuilt_environment_20261026")
R0_ROOT = Path("/mnt/data/ywj/task36_r0_preservation_20261026/model")
V12_PROJECT_ROOT = Path("/mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/code_bfd3740")
R0_MANIFEST_SHA256 = "d724c0daa2a843e4a17e5ef3a41c55a04fc218b9448c47e9ab45463522b86ecd"
V12_CONFIG_SHA256 = "06121466acb433da61c5ca3678d4315401d6fb6d3959da7cb2deb9bf601b0a5b"
PREREGISTRATION_SHA256 = "e607715616a4e690a3634706f6f64f971035142e10f4991ff39bd084bedaa4af"
EVAL_SIF_MANIFEST_SHA256 = "aa4f19e4e54cbb8b804c23ddc0144ce564c9282f425859ea6b6705142d5f2e6e"
EVAL_SIF_INTERNAL_SHA256 = "9645504b857aba9cbbd69d8c75063ca35ca3ce684c8a6e2e488f5120fce60465"
SOURCE_PARQUET_SHA256 = "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c"
SOURCE_SCHEDULE_SHA256 = "85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94"
SCHEDULE_TASKS = {
    "1": ["task_000000_86043975", "task_000000_1ae11682", "task_000000_7a8866ec", "task_000000_d4f2a584"],
    "2": ["task_000000_7a8866ec", "task_000000_d4f2a584", "task_000000_15ad2bda", "task_000000_f4786414"],
    "3": ["task_000000_15ad2bda", "task_000000_f4786414", "task_000000_4ad2b6d1", "task_000000_99eebca3"],
}
TRAIN_SIF_BYTES = {
    "task_000000_86043975": ("d94c6967a3a704c721099dfb7244462cc2f9ab2ffc6e1a54110e4f098eeca1fe", 107_618_304),
    "task_000000_1ae11682": ("083d7d4285ecfaa7f17d6ff021a4c7bd184dffbf064ebe6f14fc4cee008bc2ee", 110_850_048),
    "task_000000_7a8866ec": ("bfca6d50bc20ebb7aa0daac8cf1403cc8afe3afcbf6ba352d4d06a87dfddef83", 53_067_776),
    "task_000000_d4f2a584": ("3761c062643a9f133b2826232ed535d5f6f955929808a8543b88c55ce16e521a", 104_980_480),
    "task_000000_15ad2bda": ("1bf4b43aebe51dd7b8b84e343ce83227bfb8116e907d020e5601c4d489fdd253", 49_573_888),
    "task_000000_f4786414": ("31299a8f94db4c0ddb932c7af18f80ff45f0d8dc64bd14e6c8bcd5da87895cf9", 49_573_888),
    "task_000000_4ad2b6d1": ("1fb0b4ec3f1efe3a0cba008463b1abe81382e6c49d83a8576a04622b8d739108", 49_582_080),
    "task_000000_99eebca3": ("8ccfd1a3cd059094b7cfc24b8029dfe83748f8891d76a4689b13cc7ec2c34497", 49_577_984),
}
SOURCE_BINDING_REPO_FILES = {
    "task159_advantages": "src/terminal_rlsd/advantages.py",
    "task159_runner": "scripts/turn_credit_pilot_train.py",
    "task159_smoke": "src/terminal_rlsd/task159_smoke.py",
    "task159_vllm_capture": "src/terminal_rlsd/task159_vllm_capture.py",
    "task159_wiring": "src/terminal_rlsd/task86_wiring.py",
    "task160_contract": "src/terminal_rlsd/task160_training.py",
    "task162_turnwise_contract": "src/terminal_rlsd/task86_turnwise.py",
    "task39_contract": "src/terminal_rlsd/task39_training.py",
    "task39_materializer": "scripts/task39_materialize_training.py",
    "task39_runner": "scripts/task39_ac_train_runner.py",
    "task39_launcher": "scripts/task39_ac_launch.py",
}
KEEP_EXTERNAL_BINDINGS = {
    "skyrl:skyrl_train/config/ppo_base_config.yaml",
    "skyrl:skyrl_train/dataset/replay_buffer.py",
    "skyrl:skyrl_train/generators/skyrl_gym_generator.py",
    "skyrl:skyrl_train/generators/utils.py",
    "skyrl:skyrl_train/trainer.py",
    "skyrl:skyrl_train/training_batch.py",
    "skyrl:skyrl_train/utils/ppo_utils.py",
    "skyrl:skyrl_train/workers/worker.py",
    "skyrl:skyrl_train/workers/worker_utils.py",
    "task86_n20_adapter",
    "task86_preflight",
    "task86_ray_child_hook",
    "task86_runner",
    "task86_template_override",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _write_new(path: Path, value: bytes, *, mode: int = 0o600) -> str:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "wb") as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())
    return _sha256_bytes(value)


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def _assert_clean_commit(project_root: Path, commit: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("execution commit must be a full lowercase SHA")
    head = subprocess.check_output(["git", "-C", str(project_root), "rev-parse", "HEAD"], text=True).strip()
    status = subprocess.check_output(["git", "-C", str(project_root), "status", "--porcelain"], text=True).strip()
    if head != commit or status:
        raise RuntimeError("Task39 materialization requires the exact clean execution checkout")


def _check_r0_manifest(path: Path) -> tuple[dict[str, Any], str]:
    observed_sha = sha256_file(path)
    if observed_sha != R0_MANIFEST_SHA256:
        raise RuntimeError(f"Task36 R0 manifest SHA mismatch: {observed_sha}")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    snapshot = manifest.get("snapshot_after_copy", {})
    rows = snapshot.get("files", [])
    if (
        manifest.get("schema") != "TASK36_R0_BYTE_IDENTITY_MANIFEST_V1"
        or manifest.get("snapshot_model_root") != str(R0_ROOT)
        or manifest.get("snapshot_matches_historical_task117_bytes") is not True
        or manifest.get("historical_expanded_sft_identity") != "UNPROVEN"
        or len(rows) != 14
        or sum(int(row["size_bytes"]) for row in rows) != 16_397_433_728
        or manifest.get("historical_task117_tree_sha256") != "56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e"
    ):
        raise RuntimeError("Task36 R0 manifest does not prove the frozen preserved-model lineage")
    return manifest, observed_sha


def _check_eval_environment(prereg_path: Path, manifest_path: Path) -> tuple[dict[str, Any], str, str]:
    prereg = json.loads(prereg_path.read_text(encoding="utf-8"))
    if sha256_file(prereg_path) != PREREGISTRATION_SHA256:
        raise RuntimeError("Task39 environment preregistration file SHA mismatch")
    manifest_sha = sha256_file(manifest_path)
    if manifest_sha != EVAL_SIF_MANIFEST_SHA256:
        raise RuntimeError("Task39 locked-v2 evaluation SIF manifest file SHA mismatch")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (
        prereg.get("schema") != "task39_environment_preregistration_v2"
        or prereg.get("status") != "ENVIRONMENT_BUILT_AND_LOCKED_FOR_MATCHED_AC"
        or prereg.get("comparison_label") != "NEW_REBUILT_ENV_OUTCOME_HELDOUT_NOT_STRICT_IDENTITY_BLIND"
        or prereg.get("final_primary_sif_build", {}).get("manifest_internal_sha256") != EVAL_SIF_INTERNAL_SHA256
        or manifest.get("schema") != "task39_new_primary_sif_manifest_v1"
        or manifest.get("manifest_sha256") != EVAL_SIF_INTERNAL_SHA256
        or manifest.get("task_count") != 16
        or manifest.get("test_sections_executed") is not False
        or manifest.get("training_or_evaluation_calls") != 0
    ):
        raise RuntimeError("Task39 evaluation SIF lock does not match the signed-off no-test build")
    prereg_ids = [item["task_id"] for item in prereg["source_dataset"]["primary_tasks"]]
    records = manifest.get("records", [])
    if len(records) != 16 or [record.get("task_id") for record in records] != prereg_ids:
        raise RuntimeError("Task39 locked SIF records differ from the preregistered primary-16 order")
    return prereg, manifest_sha, str(manifest["manifest_sha256"])


def _read_training_rows(parquet_path: Path, schedule_path: Path):
    import pyarrow as pa
    import pyarrow.parquet as pq

    if sha256_file(parquet_path) != SOURCE_PARQUET_SHA256:
        raise RuntimeError("Task86 source TRAIN10 Parquet SHA mismatch")
    if sha256_file(schedule_path) != SOURCE_SCHEDULE_SHA256:
        raise RuntimeError("Task86 source schedule SHA mismatch")
    schedule = json.loads(schedule_path.read_text(encoding="utf-8"))
    if schedule.get("derived_parquet_sha256") != SOURCE_PARQUET_SHA256 or schedule.get("seed") != 17:
        raise RuntimeError("Task86 schedule is not the frozen seed17 recovery03 schedule")
    table = pq.read_table(parquet_path)
    rows = table.select(["extra_info"]).to_pylist()
    primary = json.loads(PREREG.read_text(encoding="utf-8"))["source_dataset"]["primary_tasks"]
    eval_ids = {row["task_id"] for row in primary}
    selected_indices: list[int] = []
    observed: dict[str, list[str]] = {key: [] for key in SCHEDULE_TASKS}
    schedule_by_update_task = {
        (int(entry["update"]), entry["task_id"]): entry
        for entry in schedule["entries"]
        if int(entry["update"]) in (1, 2, 3)
    }
    selected_rows = []
    for index, record in enumerate(rows):
        info = record.get("extra_info") or {}
        update = info.get("schedule_update")
        if type(update) is int and update in (1, 2, 3):
            task_id = info.get("task_id")
            expected = schedule_by_update_task.get((update, task_id))
            if expected is None:
                raise RuntimeError(f"Task86 source row {index} is not in the frozen first-three schedule")
            if task_id in eval_ids:
                raise RuntimeError(f"Task39 TRAIN/EVAL task overlap detected: {task_id}")
            if info.get("sif_path") != expected.get("sif_path") or info.get("sif_sha256") != expected.get("sif_sha256"):
                raise RuntimeError(f"Task86 source row SIF identity differs from its schedule: {task_id}")
            selected_indices.append(index)
            observed[str(update)].append(task_id)
            selected_rows.append((index, update, task_id, info, expected))
    if observed != SCHEDULE_TASKS or len(selected_indices) != 12:
        raise RuntimeError(f"Task86 first-three schedule rows mismatch: {observed}")
    selected = table.take(pa.array(selected_indices, type=pa.int64()))
    return selected, selected_rows, schedule


def _make_schedule_manifest(selected_rows, schedule, parquet_sha: str) -> dict[str, Any]:
    entries = []
    for derived_index, (source_index, update, task_id, info, expected) in enumerate(selected_rows):
        entries.append(
            {
                "derived_row_index": derived_index,
                "source_row_index": source_index,
                "update": update,
                "task_id": task_id,
                "rollouts": 4,
                "sif_path": expected["sif_path"],
                "sif_sha256": expected["sif_sha256"],
                "task_input_sha256": expected.get("task_input_sha256"),
            }
        )
    return {
        "schema": "task39_first_three_task86_updates_schedule_v1",
        "status": "FROZEN_FOR_MATCHED_AC",
        "seed": 17,
        "source_schedule_sha256": SOURCE_SCHEDULE_SHA256,
        "source_parquet_sha256": SOURCE_PARQUET_SHA256,
        "derived_parquet_sha256": parquet_sha,
        "source_schedule_canonical_sha256": schedule.get("canonical_sha256"),
        "updates": 3,
        "rollouts_per_update": 16,
        "total_rollouts": 48,
        "tasks_per_update": 4,
        "rollouts_per_task": 4,
        "ordered_task_ids_by_update": copy.deepcopy(SCHEDULE_TASKS),
        "entries": entries,
        "guideline_text_in_manifest": False,
        "eval_pool_used_for_schedule": False,
    }


def _freeze_train_sifs(selected_rows) -> dict[str, Any]:
    unique: dict[str, tuple[str, str]] = {}
    for _, _, task_id, _, expected in selected_rows:
        current = (str(expected["sif_path"]), str(expected["sif_sha256"]))
        if task_id in unique and unique[task_id] != current:
            raise RuntimeError(f"Task86 schedule points one training task to multiple SIF identities: {task_id}")
        unique[task_id] = current
    if set(unique) != set(TRAIN_SIF_BYTES):
        raise RuntimeError("Task39 first-three updates do not resolve to the frozen eight training SIF identities")
    records = []
    for task_id in sorted(unique):
        path_value, expected_sha = unique[task_id]
        path = Path(path_value).resolve(strict=True)
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Task86 training SIF is not a regular file: {path}")
        expected_locked_sha, expected_bytes = TRAIN_SIF_BYTES[task_id]
        if expected_sha != expected_locked_sha or path.stat().st_size != expected_bytes:
            raise RuntimeError(f"Task86 training SIF differs from the Task39 prechecked identity: {task_id}")
        observed_sha = sha256_file(path)
        if observed_sha != expected_locked_sha:
            raise RuntimeError(f"Task86 training SIF content SHA mismatch: {task_id}")
        records.append(
            {
                "task_id": task_id,
                "path": str(path),
                "bytes": expected_bytes,
                "sha256": observed_sha,
                "source": "existing Task86 TRAIN SIF, exact frozen bytes; shared by both arms",
            }
        )
    return {
        "schema": "task39_shared_train_sif_manifest_v1",
        "status": "ALL_SELECTED_TRAIN_SIFS_MATCH_FROZEN_TASK86_BYTES",
        "record_count": len(records),
        "records": records,
        "same_for_both_arms": True,
    }


def _source_bindings(base: dict[str, Any], project_root: Path) -> dict[str, Any]:
    old = base["task86"]["source_file_sha256"]
    bindings: dict[str, Any] = {}
    for key in sorted(KEEP_EXTERNAL_BINDINGS):
        item = old.get(key)
        if not isinstance(item, dict):
            raise RuntimeError(f"V12 config is missing required frozen source binding: {key}")
        path = Path(item["path"]).resolve(strict=True)
        if sha256_file(path) != item["sha256"]:
            raise RuntimeError(f"External source identity changed since Task86 freeze: {path}")
        bindings[key] = {"path": str(path), "sha256": item["sha256"]}
    for key, relative in SOURCE_BINDING_REPO_FILES.items():
        path = (project_root / relative).resolve(strict=True)
        if not path.is_file():
            raise FileNotFoundError(path)
        bindings[key] = {"path": str(path), "sha256": sha256_file(path)}
    return bindings


def _arm_config(base, *, arm: str, project_root: Path, execution_commit: str,
                parquet_path: Path, parquet_sha: str, schedule_path: Path, schedule_sha: str,
                train_sif_sha: str, r0_manifest_sha: str, prereg_sha: str,
                eval_manifest_sha: str, output_root: Path):
    source_root = str((project_root / "src").resolve(strict=True))
    if source_root in sys.path:
        sys.path.remove(source_root)
    sys.path.insert(0, source_root)
    from terminal_rlsd.task39_training import (
        TASK39_BUDGET_SCHEMA,
        TASK39_CONTRACT_SCHEMA,
        TASK39_R0_BYTES,
        TASK39_R0_CONFIG_SHA256,
        TASK39_R0_FILE_COUNT,
        TASK39_R0_INDEX_SHA256,
        TASK39_R0_TREE_SHA256,
        TASK39_RUN_IDS,
        TASK39_ROLLOUTS,
        TASK39_ROLLOUTS_PER_UPDATE,
        TASK39_TASKS_PER_UPDATE,
        TASK39_UPDATES,
        TASK39_MICROBATCHES_PER_UPDATE,
        TASK39_UPDATE_TASKS,
    )

    run_id = TASK39_RUN_IDS[arm]
    runtime_token = "a39" if arm == "A" else "c39"
    run_root = output_root / "runs" / run_id
    runtime_root = run_root / "run" / "runtime"
    short_ipc = Path(f"/mnt/data/ywj/t39i/{runtime_token}")
    short_tmp = Path(f"/mnt/data/ywj/t39t/{runtime_token}")
    config = copy.deepcopy(base)
    old_run_root = "/mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/run"
    def replace_paths(value):
        if isinstance(value, dict):
            return {key: replace_paths(item) for key, item in value.items()}
        if isinstance(value, list):
            return [replace_paths(item) for item in value]
        if isinstance(value, str) and value.startswith(old_run_root):
            return str(run_root / "run") + value[len(old_run_root):]
        return value
    config = replace_paths(config)

    config["data"]["train_data"] = [str(parquet_path)]
    config["data"]["val_data"] = []
    config["trainer"].update(
        {
            "project_name": "task39_matched_ac_seed17",
            "run_name": run_id,
            "seed": 17,
            "epochs": 1,
            "train_batch_size": 4,
            "policy_mini_batch_size": 4,
            "micro_train_batch_size_per_gpu": 1,
            "update_epochs_per_batch": 1,
            "eval_before_train": False,
            "eval_interval": -1,
            "resume_mode": "none",
            "resume_path": None,
            "ckpt_path": str(run_root / "run" / "checkpoints"),
            "export_path": str(run_root / "run" / "exports"),
        }
    )
    config["trainer"]["policy"]["model"]["path"] = str(R0_ROOT)
    config["trainer"]["turn_credit"].update(
        {
            "condition": "baseline" if arm == "A" else "hierarchical",
            "provenance_path": str(run_root / "run" / "metrics" / "provenance.jsonl"),
            "accounting_path": str(run_root / "run" / "metrics" / "accounting.jsonl"),
        }
    )
    config["trainer"]["terminal_rlsd"].update(
        {
            "enabled": arm == "C",
            "oracle_required": arm == "C",
            "lambda": 0.5,
            "reweight_clip_range": 0.2,
            "teacher_forward_microbatch_size": 1,
            "student_backward_microbatch_size": 1,
            "evidence_dir": str(run_root / "run" / "metrics" / "terminal_rlsd_evidence"),
        }
    )
    config["turn_credit"].update(
        {
            "condition": "baseline" if arm == "A" else "hierarchical",
            "seed": 17,
            "critic_max_invalid_ratio": 0.05,
            "critic_max_trajectory_requests": TASK39_ROLLOUTS if arm == "C" else 0,
        }
    )

    task86 = config["task86"]
    task86.update(
        {
            "schema": "task39_matched_ac_task86_v1",
            "task39_arm": arm,
            "project_root": str(project_root),
            "execution_commit": execution_commit,
            "pythonpath_roots": [str(project_root / "src"), *task86["pythonpath_roots"][1:]],
            "model_path": str(R0_ROOT),
            "model_identity": {
                "identity_schema": "task39_preserved_r0_manifest_v1",
                "tree_sha256": TASK39_R0_TREE_SHA256,
                "file_count": TASK39_R0_FILE_COUNT,
                "bytes": TASK39_R0_BYTES,
                "config_sha256": TASK39_R0_CONFIG_SHA256,
                "index_sha256": TASK39_R0_INDEX_SHA256,
                "r0_manifest_sha256": r0_manifest_sha,
                "provenance_label": "Task36 preserved M0+Task115 adapter post-hoc candidate; historical expanded-SFT identity unproven",
                "historical_expanded_sft_identity": "UNPROVEN",
            },
            "training_parquet": str(parquet_path),
            "training_parquet_sha256": parquet_sha,
            "source_training_parquet_sha256": SOURCE_PARQUET_SHA256,
            "source_schedule_manifest_sha256": SOURCE_SCHEDULE_SHA256,
            "schedule_manifest_path": str(schedule_path),
            "schedule_manifest_sha256": schedule_sha,
            "ordered_task_ids_by_update": copy.deepcopy(TASK39_UPDATE_TASKS),
            "runtime_root": str(runtime_root),
            "rollouts_per_prompt": 4,
            "expected_updates": TASK39_UPDATES,
            "expected_rollouts_per_arm": TASK39_ROLLOUTS,
            "source_config_sha256": sha256_file(V12_CONFIG),
            "source_file_sha256": _source_bindings(base, project_root),
            "training_budget": {
                "schema": TASK39_BUDGET_SCHEMA,
                "run_id": run_id,
                "expected_updates": TASK39_UPDATES,
                "max_optimizer_steps_per_policy_rank": TASK39_UPDATES,
                "expected_rollouts": TASK39_ROLLOUTS,
                "expected_rollouts_per_update": TASK39_ROLLOUTS_PER_UPDATE,
                "expected_tasks_per_update": TASK39_TASKS_PER_UPDATE,
                "rollouts_per_prompt": 4,
                "expected_gradient_accumulation_steps_per_update": TASK39_MICROBATCHES_PER_UPDATE,
                "max_student_generation_requests": 384,
                "max_critic_trajectory_requests": TASK39_ROLLOUTS if arm == "C" else 0,
            },
            "training_runtime": {
                "schema": "task39_ac_training_runtime_v1",
                "run_id": run_id,
                "run_root": str(runtime_root),
                "ipc_parent": str(short_ipc),
                "tmp_parent": str(short_tmp),
                "ray_temp_dir": str(short_ipc / "ray"),
                "apptainer_helper_root": task86["training_runtime"]["apptainer_helper_root"],
                "gpu_ids": list(range(8)),
                "max_optimizer_updates": TASK39_UPDATES,
                "max_rollouts": TASK39_ROLLOUTS,
                "max_runtime_seconds": 28_800,
            },
        }
    )
    config["task86"]["oracle_guideline_source"].update(
        {
            "row_matches": 12,
            "student_prompt_contains_guideline": False,
            "training_schedule_source_parquet_sha256": SOURCE_PARQUET_SHA256,
            "derived_training_parquet_sha256": parquet_sha,
        }
    )
    selected_ids = set().union(*[set(v) for v in SCHEDULE_TASKS.values()])
    config["task86"]["oracle_guideline_source"]["unique_task_guideline_sha256"] = {
        key: value
        for key, value in config["task86"]["oracle_guideline_source"]["unique_task_guideline_sha256"].items()
        if key in selected_ids
    }
    config["task39"] = {
        "schema": TASK39_CONTRACT_SCHEMA,
        "arm": arm,
        "run_id": run_id,
        "comparison_label": "NEW_REBUILT_ENV_OUTCOME_HELDOUT_NOT_STRICT_IDENTITY_BLIND",
        "derived_parquet_sha256": parquet_sha,
        "schedule_manifest_sha256": schedule_sha,
        "environment_manifest_sha256": eval_manifest_sha,
        "preregistration_sha256": prereg_sha,
        "train_sif_manifest_sha256": train_sif_sha,
        "r0_manifest_sha256": r0_manifest_sha,
        "runtime_path_token": runtime_token,
        "attempt": 1,
    }
    # The new SIF lock is metadata only for training. The primary-16 images are
    # not opened or executed until both arm checkpoints have been frozen.
    config["task39"]["evaluation_sif_manifest_internal_sha256"] = EVAL_SIF_INTERNAL_SHA256
    return config


def materialize(*, project_root: Path, execution_commit: str, output_dir: Path,
                source_config: Path = V12_CONFIG, r0_manifest: Path = R0_MANIFEST,
                preregistration: Path = PREREG, eval_sif_manifest: Path = EVAL_SIF_MANIFEST,
                source_parquet: Path = TASK86_PARQUET, source_schedule: Path = TASK86_SCHEDULE) -> dict[str, Any]:
    project_root = project_root.resolve(strict=True)
    _assert_clean_commit(project_root, execution_commit)
    for required in ("task39_ac_train_runner.py", "task39_ac_launch.py"):
        if not (project_root / "scripts" / required).is_file():
            raise FileNotFoundError(f"required Task39 production entry is not present: {required}")
    source_config = source_config.resolve(strict=True)
    source_hash = sha256_file(source_config)
    if source_hash != V12_CONFIG_SHA256:
        raise RuntimeError("Task39 source V12 resolved config SHA mismatch")
    r0, r0_sha = _check_r0_manifest(r0_manifest.resolve(strict=True))
    prereg, eval_sif_sha, eval_internal = _check_eval_environment(
        preregistration.resolve(strict=True), eval_sif_manifest.resolve(strict=True)
    )
    if eval_internal != EVAL_SIF_INTERNAL_SHA256:
        raise RuntimeError("Task39 eval SIF internal identity changed")
    if not R0_ROOT.is_dir() or (R0_ROOT / "config.json").is_symlink():
        raise RuntimeError("preserved Task36 R0 model directory is missing or unsafe")
    base = json.loads(source_config.read_text(encoding="utf-8"))
    if base.get("task86", {}).get("model_identity", {}).get("source_task117_tree_sha256") != "56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e":
        raise RuntimeError("V12 source config is not derived from the Task36-preserved R0 lineage")

    selected, selected_rows, schedule = _read_training_rows(source_parquet.resolve(strict=True), source_schedule.resolve(strict=True))
    output_dir = output_dir.resolve()
    if output_dir.exists() or output_dir.is_symlink():
        raise FileExistsError(f"refusing to overwrite Task39 frozen preclaim artifacts: {output_dir}")
    output_dir.mkdir(mode=0o700, parents=True)
    parquet_path = output_dir / "task39_train_first3_updates.parquet"
    import pyarrow.parquet as pq

    pq.write_table(selected, parquet_path, compression="zstd")
    reread = pq.read_table(parquet_path, columns=["extra_info"]).to_pylist()
    derived_sha = sha256_file(parquet_path)
    observed_groups = {str(update): [] for update in range(1, 4)}
    for row in reread:
        info = row["extra_info"]
        observed_groups[str(info["schedule_update"])].append(info["task_id"])
    if observed_groups != SCHEDULE_TASKS or len(reread) != 12:
        raise RuntimeError("Task39 derived TRAIN Parquet failed exact row-order readback")

    train_sifs = _freeze_train_sifs(selected_rows)
    train_sif_bytes = _json_bytes(train_sifs)
    train_sif_sha = _write_new(output_dir / "task39_train_sif_manifest.json", train_sif_bytes)
    schedule_manifest = _make_schedule_manifest(selected_rows, schedule, derived_sha)
    schedule_bytes = _json_bytes(schedule_manifest)
    schedule_path = output_dir / "task39_schedule_manifest.json"
    schedule_sha = _write_new(schedule_path, schedule_bytes)
    prereg_sha = sha256_file(preregistration.resolve(strict=True))
    configs = {}
    config_sha = {}
    for arm in ("A", "C"):
        config = _arm_config(
            base,
            arm=arm,
            project_root=project_root,
            execution_commit=execution_commit,
            parquet_path=parquet_path,
            parquet_sha=derived_sha,
            schedule_path=schedule_path,
            schedule_sha=schedule_sha,
            train_sif_sha=train_sif_sha,
            r0_manifest_sha=r0_sha,
            prereg_sha=prereg_sha,
            eval_manifest_sha=eval_sif_sha,
            output_root=TASK39_ROOT,
        )
        configs[arm] = config

    from terminal_rlsd.task39_training import assert_task39_matched_arm_configs

    diff_check = assert_task39_matched_arm_configs(configs["A"], configs["C"])
    written_configs = {}
    for arm in ("A", "C"):
        run_id = configs[arm]["task39"]["run_id"]
        path = output_dir / f"{run_id}_RESOLVED.json"
        raw = _json_bytes(configs[arm])
        config_sha[arm] = _write_new(path, raw)
        written_configs[arm] = {"path": str(path), "sha256": config_sha[arm]}

    manifest = {
        "schema": "task39_matched_ac_preclaim_artifact_manifest_v1",
        "status": "CPU_MATERIALIZED_NO_CLAIM_NO_GPU",
        "execution_commit": execution_commit,
        "source_v12_config_sha256": source_hash,
        "source_task86_parquet_sha256": SOURCE_PARQUET_SHA256,
        "source_task86_parquet_path": str(source_parquet.resolve(strict=True)),
        "source_task86_schedule_sha256": SOURCE_SCHEDULE_SHA256,
        "source_task86_schedule_path": str(source_schedule.resolve(strict=True)),
        "derived_task39_parquet": {"path": str(parquet_path), "sha256": derived_sha, "rows": 12},
        "derived_schedule": {"path": str(schedule_path), "sha256": schedule_sha, "updates": 3, "rollouts": 48},
        "train_sif_manifest": {"path": str(output_dir / "task39_train_sif_manifest.json"), "sha256": train_sif_sha, "tasks": 8},
        "r0_identity": {
            "path": str(R0_ROOT),
            "manifest_path": str(r0_manifest.resolve()),
            "manifest_sha256": r0_sha,
            "tree_sha256": r0["historical_task117_tree_sha256"],
            "historical_expanded_sft_identity": "UNPROVEN",
        },
        "new_eval_environment": {
            "preregistration_path": str(preregistration.resolve(strict=True)),
            "preregistration_sha256": prereg_sha,
            "sif_manifest_path": str(eval_sif_manifest.resolve()),
            "sif_manifest_file_sha256": eval_sif_sha,
            "sif_manifest_internal_sha256": eval_internal,
            "primary_tasks": 16,
            "test_sections_executed": False,
        },
        "matched_arm_configurations": written_configs,
        "matched_arm_diff": diff_check,
        "gpu_claim_created": False,
        "gpu_training_started": False,
        "heldout_task_content_read": False,
        "sif_environment_tested": False,
        "decision_boundary": "a fresh explicit current eight-GPU resource authorization is required before any training Claim",
    }
    manifest_path = output_dir / "TASK39_AC_PRECLAIM_MANIFEST.json"
    manifest_sha = _write_new(manifest_path, _json_bytes(manifest))
    return {**manifest, "manifest_path": str(manifest_path), "manifest_sha256": manifest_sha}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--execution-commit", required=True)
    parser.add_argument("--output-dir", type=Path, default=TASK39_ROOT / "training_protocol_locked_v1")
    parser.add_argument("--source-config", type=Path, default=V12_CONFIG)
    parser.add_argument("--r0-manifest", type=Path, default=R0_MANIFEST)
    parser.add_argument("--preregistration", type=Path, default=PREREG)
    parser.add_argument("--eval-sif-manifest", type=Path, default=EVAL_SIF_MANIFEST)
    parser.add_argument("--source-parquet", type=Path, default=TASK86_PARQUET)
    parser.add_argument("--source-schedule", type=Path, default=TASK86_SCHEDULE)
    args = parser.parse_args()
    result = materialize(
        project_root=args.project_root,
        execution_commit=args.execution_commit,
        output_dir=args.output_dir,
        source_config=args.source_config,
        r0_manifest=args.r0_manifest,
        preregistration=args.preregistration,
        eval_sif_manifest=args.eval_sif_manifest,
        source_parquet=args.source_parquet,
        source_schedule=args.source_schedule,
    )
    print("TASK39_PRECLAIM_MATERIALIZATION=" + json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
