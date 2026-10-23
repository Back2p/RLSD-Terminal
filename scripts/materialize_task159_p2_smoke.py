#!/usr/bin/env python3
"""Materialize the isolated first-update Task159-P2 config and frozen row subset.

CPU-only. This creates preclaim artifacts only; it never creates a run root,
Claim marker, Ray/IPC directory, model, checkpoint, or rollout.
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


P1_EXECUTION_COMMIT = "af6e2bfc192d080672000fe1eccd9ab1790a0906"
P1_C_CONFIG_SHA256 = "4e27ffc69f0751a9b8dbd7595b7b59ad6371ac42fdc94a950234eafcf0c7557a"
P1_MODEL_TREE_SHA256 = "56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e"
P1_MODEL_CONFIG_SHA256 = "434a5e1130330ca50d8f5bf89619f0931895b19039add18aa4f612bc6e596ca4"
TASK86_PARQUET_SHA256 = "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c"
TASK86_SCHEDULE_SHA256 = "85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94"
SMOKE_RUN_ID = "task159-p2-c-smoke-seed17-update01"
RUN_ROOT = Path("/mnt/data/ywj/task159_p2_c_smoke_20261024/canary-001")
IPC_PARENT = Path("/mnt/data/ywj/t159p2c24/i")
TMP_PARENT = Path("/mnt/data/ywj/t159p2c24/m")
HELPER_ROOT = Path("/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/x86_64")
TRAIN_PARQUET = Path(
    "/mnt/data/ywj/task86_sft_grpo_20261018/data/grpo_train10_schedule_seed17_recovery03.parquet"
)
SCHEDULE = Path(
    "/mnt/data/ywj/task86_sft_grpo_20261018/manifests/TASK86_GRPO_SCHEDULE_RECOVERY03.json"
)
MODEL_ROOT = Path("/mnt/data/ywj/task117_posthoc_cpu_merge_20261021/models/M2_POSTHOC_CANDIDATE")
ORDERED_TASK_IDS = (
    "task_000000_86043975",
    "task_000000_1ae11682",
    "task_000000_7a8866ec",
    "task_000000_d4f2a584",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def model_tree_identity(root: Path) -> tuple[int, int, str]:
    from terminal_rlsd.task86_wiring import task117_model_tree_identity

    return task117_model_tree_identity(root)


def _set_nested(mapping: dict[str, Any], dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    current = mapping
    for part in parts[:-1]:
        current = current[part]
    current[parts[-1]] = value


def _replace_run_root(value: Any, old_root: str, new_root: str) -> Any:
    if isinstance(value, dict):
        return {key: _replace_run_root(item, old_root, new_root) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace_run_root(item, old_root, new_root) for item in value]
    if isinstance(value, str) and value.startswith(old_root):
        return new_root + value[len(old_root) :]
    return value


def _clean_checkout(project_root: Path, execution_commit: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", execution_commit):
        raise ValueError("execution commit must be a full lowercase Git SHA")
    head = subprocess.check_output(["git", "-C", str(project_root), "rev-parse", "HEAD"], text=True).strip()
    dirty = subprocess.check_output(["git", "-C", str(project_root), "status", "--porcelain"], text=True).strip()
    if head != execution_commit or dirty:
        raise RuntimeError("P2 materialization requires the exact clean, committed Task159-P2 checkout")


def _read_update_one_subset(source: Path, output: Path) -> dict[str, Any]:
    import pyarrow as pa
    import pyarrow.parquet as pq

    if sha256_file(source) != TASK86_PARQUET_SHA256:
        raise RuntimeError("Task86 frozen TRAIN Parquet identity mismatch")
    if sha256_file(SCHEDULE) != TASK86_SCHEDULE_SHA256:
        raise RuntimeError("Task86 frozen schedule manifest identity mismatch")
    table = pq.read_table(source)
    records = table.select(["extra_info"]).to_pylist()
    indices = []
    found: list[str] = []
    for index, record in enumerate(records):
        extra = record.get("extra_info") or {}
        if extra.get("schedule_update") == 1:
            indices.append(index)
            found.append(extra.get("task_id"))
    if found != list(ORDERED_TASK_IDS):
        raise RuntimeError(f"Task86 update-one row identities differ from the frozen order: {found}")
    subset = table.take(pa.array(indices, type=pa.int64()))
    output.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"refusing to overwrite preclaim subset: {output}")
    pq.write_table(subset, output, compression="zstd")
    observed = pq.read_table(output)
    reread = observed.select(["extra_info"]).to_pylist()
    reread_ids = [entry["extra_info"]["task_id"] for entry in reread]
    reread_updates = [entry["extra_info"]["schedule_update"] for entry in reread]
    if reread_ids != list(ORDERED_TASK_IDS) or reread_updates != [1] * 4:
        raise RuntimeError("materialized Task86 update-one subset failed readback identity validation")
    return {
        "path": str(output),
        "sha256": sha256_file(output),
        "row_count": len(reread),
        "ordered_task_ids": reread_ids,
        "schedule_updates": reread_updates,
        "schema_sha256": hashlib.sha256(str(observed.schema).encode("utf-8")).hexdigest(),
        "source_parquet_sha256": TASK86_PARQUET_SHA256,
        "selection": "all and only frozen Task86 schedule_update=1 rows, original order",
        "guideline_text_in_manifest": False,
    }


def _update_source_bindings(config: dict[str, Any], project_root: Path) -> dict[str, str]:
    bindings = config["task86"]["source_file_sha256"]
    updated = {}
    for key, relative in (
        ("task159_runner", "scripts/turn_credit_pilot_train.py"),
        ("task159_wiring", "src/terminal_rlsd/task86_wiring.py"),
        ("task159_advantages", "src/terminal_rlsd/advantages.py"),
        ("task159_smoke", "src/terminal_rlsd/task159_smoke.py"),
        ("task159_vllm_capture", "src/terminal_rlsd/task159_vllm_capture.py"),
    ):
        path = project_root / relative
        bindings[key] = {"path": str(path.resolve(strict=True)), "sha256": sha256_file(path)}
        updated[key] = bindings[key]["sha256"]
    return updated


def materialize(*, project_root: Path, p1_config_path: Path, output_dir: Path, execution_commit: str) -> dict[str, Any]:
    project_root = project_root.resolve(strict=True)
    sys.path.insert(0, str(project_root / "src"))
    p1_config_path = p1_config_path.resolve(strict=True)
    output_dir = output_dir.resolve()
    _clean_checkout(project_root, execution_commit)
    if sha256_file(p1_config_path) != P1_C_CONFIG_SHA256:
        raise RuntimeError("frozen Task159-P1 hierarchical resolved config SHA mismatch")
    if sha256_file(SCHEDULE) != TASK86_SCHEDULE_SHA256:
        raise RuntimeError("Task86 schedule identity mismatch")
    if sha256_file(TRAIN_PARQUET) != TASK86_PARQUET_SHA256:
        raise RuntimeError("Task86 Parquet identity mismatch")
    file_count, total_bytes, model_sha = model_tree_identity(MODEL_ROOT)
    if (file_count, total_bytes, model_sha) != (14, 16_397_433_728, P1_MODEL_TREE_SHA256):
        raise RuntimeError("Task117 M2_POSTHOC_CANDIDATE tree identity mismatch")
    config = json.loads(p1_config_path.read_text(encoding="utf-8"))
    if config["task86"]["execution_commit"] != P1_EXECUTION_COMMIT:
        raise RuntimeError("P1 config does not identify the accepted Task159-P1 execution code")

    if output_dir.exists() or output_dir.is_symlink():
        raise FileExistsError(f"refusing to reuse an existing Task159-P2 preclaim artifact directory: {output_dir}")
    output_dir.mkdir(mode=0o700, parents=True)
    subset_path = output_dir / "task86_update1_four_train_rows.parquet"
    subset_identity = _read_update_one_subset(TRAIN_PARQUET, subset_path)

    old_run_root = "/mnt/data/ywj/task159_p1_seed17_20261024/runs/seed17/hierarchical"
    config = _replace_run_root(config, old_run_root, str(RUN_ROOT))
    config["data"]["train_data"] = [str(subset_path)]
    config["data"]["val_data"] = []
    config["trainer"].update(
        {
            "seed": 17,
            "epochs": 1,
            "train_batch_size": 4,
            "update_epochs_per_batch": 1,
            "policy_mini_batch_size": 4,
            "micro_train_batch_size_per_gpu": 1,
            "eval_before_train": False,
            "eval_interval": -1,
            "project_name": "task159_p2_c_smoke_seed17",
            "run_name": "task159_p2_c_hierarchical_seed17_update01",
            "resume_mode": "none",
            "resume_path": None,
        }
    )
    config["trainer"]["turn_credit"].update(
        {
            "condition": "hierarchical",
            "provenance_path": str(RUN_ROOT / "metrics/provenance.jsonl"),
            "accounting_path": str(RUN_ROOT / "metrics/accounting.jsonl"),
        }
    )
    config["trainer"]["terminal_rlsd"].update(
        {
            "enabled": True,
            "oracle_required": True,
            "evidence_dir": str(RUN_ROOT / "metrics/terminal_rlsd_evidence"),
        }
    )
    config["turn_credit"].update(
        {
            "condition": "hierarchical",
            "seed": 17,
            "max_critic_invalid_ratio": 0.0,
            "critic_max_trajectory_requests": 16,
        }
    )
    task86 = config["task86"]
    task86.update(
        {
            "schema": "task159_p2_c_hierarchical_update1_resolved_v1",
            "project_root": str(project_root),
            "execution_commit": execution_commit,
            "training_parquet": str(subset_path),
            "training_parquet_sha256": subset_identity["sha256"],
            "original_training_parquet_sha256": TASK86_PARQUET_SHA256,
            "schedule_manifest": str(SCHEDULE),
            "schedule_manifest_sha256": TASK86_SCHEDULE_SHA256,
            "ordered_task_ids_by_update": {"1": list(ORDERED_TASK_IDS)},
            "runtime_root": str(RUN_ROOT / "runtime"),
            "rollouts_per_prompt": 4,
            "expected_updates": 1,
            "expected_rollouts_per_arm": 16,
            "source_config_sha256": P1_C_CONFIG_SHA256,
            "smoke_budget": {
                "schema": "task159_p2_c_hierarchical_update1_v1",
                "run_id": SMOKE_RUN_ID,
                "expected_updates": 1,
                "expected_rollouts_per_arm": 16,
                "rollouts_per_prompt": 4,
                "max_optimizer_steps_per_policy_rank": 1,
                "expected_gradient_accumulation_steps": 8,
                "policy_workers": 4,
                "sequence_parallel_size": 2,
                "critic_max_trajectory_requests": 16,
                "student_generation_request_upper_bound": 128,
            },
            "smoke_runtime": {
                "run_id": SMOKE_RUN_ID,
                "run_root": str(RUN_ROOT),
                "ipc_parent": str(IPC_PARENT),
                "tmp_parent": str(TMP_PARENT),
                "ray_temp_dir": str(IPC_PARENT / "ray"),
                "apptainer_helper_root": str(HELPER_ROOT),
                "gpu_ids": list(range(8)),
            },
        }
    )
    selected_ids = set(ORDERED_TASK_IDS)
    all_guides = task86["oracle_guideline_source"]["unique_task_guideline_sha256"]
    task86["oracle_guideline_source"].update(
        {
            "row_matches": 8,
            "unique_task_guideline_sha256": {key: value for key, value in all_guides.items() if key in selected_ids},
            "student_prompt_contains_guideline": False,
            "subset_source_parquet_sha256": TASK86_PARQUET_SHA256,
        }
    )
    source_bindings = _update_source_bindings(config, project_root)

    config_path = output_dir / "TASK159_P2_C_SMOKE_RESOLVED.json"
    config_bytes = (json.dumps(config, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    with config_path.open("xb") as handle:
        handle.write(config_bytes)
        handle.flush()
    config_sha = hashlib.sha256(config_bytes).hexdigest()

    manifest = {
        "schema": "TASK159_P2_C_SMOKE_PRECLAIM_ARTIFACTS_V1",
        "status": "PRECLAIM_ARTIFACTS_MATERIALIZED_CPU_ONLY_NO_MODEL_LOAD",
        "execution_commit": execution_commit,
        "source_p1_execution_commit": P1_EXECUTION_COMMIT,
        "source_p1_c_config_sha256": P1_C_CONFIG_SHA256,
        "source_p1_config_path": str(p1_config_path),
        "resolved_config_path": str(config_path),
        "resolved_config_sha256": config_sha,
        "subset": subset_identity,
        "updated_local_source_sha256": source_bindings,
        "model": {
            "path": str(MODEL_ROOT),
            "file_count": file_count,
            "bytes": total_bytes,
            "tree_sha256": model_sha,
            "provenance_label": "M2_POSTHOC_CANDIDATE; not a standard completed SFT run",
        },
        "resource_authorization": {
            "full_machine_exclusive_authorization_received": True,
            "scope": "one Task159-P2 C-group one-update smoke, all 8x RTX 4090",
            "authority": "explicit user confirmation in the current conversation",
            "authorization_timestamp_utc": "not recorded during CPU-only materialization",
        },
        "side_effect_boundary": {
            "run_root_created": False,
            "ipc_directories_created": False,
            "claim_created": False,
            "one_shot_consumed": False,
            "ray_or_model_started": False,
        },
    }
    manifest_path = output_dir / "TASK159_P2_PRECLAIM_ARTIFACTS.json"
    with manifest_path.open("xb") as handle:
        handle.write((json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8"))
        handle.flush()
    sums_path = output_dir / "SHA256SUMS.txt"
    with sums_path.open("x", encoding="utf-8") as handle:
        for path in (subset_path, config_path, manifest_path):
            handle.write(f"{sha256_file(path)}  {path.name}\n")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument(
        "--p1-config",
        type=Path,
        default=Path(__file__).resolve().parents[1]
        / "configs/task159_seed17/TASK159_HIERARCHICAL_SEED17_RESOLVED.json",
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--execution-commit", required=True)
    args = parser.parse_args()
    # The materializer deliberately starts with CUDA hidden and does not import
    # Ray, vLLM, or torch before validating frozen file identities.
    os.umask(0o077)
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    print(
        json.dumps(
            materialize(
                project_root=args.project_root,
                p1_config_path=args.p1_config,
                output_dir=args.output_dir,
                execution_commit=args.execution_commit,
            ),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
