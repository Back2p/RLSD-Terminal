#!/usr/bin/env python3
"""Freeze the exact first mixed-reward Task36 batch for Task39 Stage B.

This is model-free: it loads only the frozen dataset, tokenizer, and evidence
logs. It never imports/instantiates a causal model or touches CUDA.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import sys
from datetime import datetime, timezone
from typing import Any


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_json(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def hash_ints(values: list[int]) -> str:
    return hashlib.sha256(canonical_json(values)).hexdigest()


def tree_manifest(path: Path) -> list[dict[str, Any]]:
    """Hash every regular file and record symlink identity without following dirs."""
    entries: list[dict[str, Any]] = []
    for item in sorted(path.rglob("*")):
        relative = str(item.relative_to(path))
        if item.is_symlink():
            entry: dict[str, Any] = {
                "relative_path": relative,
                "kind": "symlink",
                "link_target": os.readlink(item),
            }
            if item.is_file():
                resolved = item.resolve(strict=True)
                entry["resolved_path"] = str(resolved)
                entry["size_bytes"] = resolved.stat().st_size
                entry["sha256"] = sha256_file(resolved)
            entries.append(entry)
        elif item.is_file():
            entries.append(
                {
                    "relative_path": relative,
                    "kind": "file",
                    "size_bytes": item.stat().st_size,
                    "sha256": sha256_file(item),
                }
            )
    return entries


def write_new_fsync(path: Path, payload: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        view = memoryview(payload)
        while view:
            written = os.write(fd, view)
            view = view[written:]
        os.fsync(fd)
    finally:
        os.close(fd)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task36-root", type=Path, required=True)
    parser.add_argument("--model-path", type=Path, required=True)
    parser.add_argument("--out-root", type=Path, required=True)
    args = parser.parse_args()

    # The exact Task36 tokenizer wrapper is CPU-only. Hide CUDA before importing
    # Transformers/PyTorch so this preparation cannot reserve a device.
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"

    root = args.task36_root.resolve(strict=True)
    model_path = args.model_path.resolve(strict=True)
    out_root = args.out_root.resolve(strict=True)
    if any(out_root.iterdir()):
        raise RuntimeError(f"Task39 output root must be empty: {out_root}")

    runtime = root / "runtime"
    overlay = runtime / "terminal_overlay"
    skyrl = root / "skyrl"
    sys.path[:0] = [str(runtime), str(overlay), str(skyrl)]

    import pyarrow.parquet as pq
    import torch
    from transformers import AutoTokenizer
    from formal_v22_stage0a_action_format import ModeAwareTokenizer
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE

    if torch.cuda.is_initialized():
        raise RuntimeError("model-free tokenizer stage unexpectedly initialized CUDA")

    config_path = root / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    assert config["trainer"]["policy"]["model"]["path"] == str(model_path)
    assert config["trainer"]["seed"] == 17
    assert config["trainer"]["algorithm"]["advantage_estimator"] == "grpo"
    assert config["trainer"]["algorithm"]["loss_reduction"] == "token_mean"
    assert config["trainer"]["algorithm"]["use_kl_loss"] is True
    assert config["trainer"]["algorithm"]["kl_loss_coef"] == 0.001
    assert config["generator"]["sampling_params"]["temperature"] == 0.7
    assert config["trainer"]["policy"]["sequence_parallel_size"] == 2
    assert config["generator"]["inference_engine_tensor_parallel_size"] == 4

    tokenizer = AutoTokenizer.from_pretrained(
        str(model_path), trust_remote_code=True, use_fast=True, local_files_only=True
    )
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id
    tokenizer = ModeAwareTokenizer(tokenizer, "current_thinking")

    parquet_path = root / "data/train_first40.parquet"
    provenance_path = root / "train/metrics/provenance.jsonl"
    rank_path = root / "train/metrics/task36_rank-1.jsonl"
    parquet_rows = pq.read_table(parquet_path).to_pylist()
    by_task = {str(row["extra_info"]["task_id"]): row for row in parquet_rows}
    assert len(parquet_rows) == 40 and len(by_task) == 20

    provenance_rows = [
        json.loads(line)
        for line in provenance_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    first_update = next(row for row in provenance_rows if int(row["global_step"]) == 1)
    trajectories = first_update["trajectories"]
    assert len(trajectories) == 16
    assert len({row["rollout_id"] for row in trajectories}) == 16

    rank_rows = [
        json.loads(line)
        for line in rank_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    rank_step1 = next(row for row in rank_rows if int(row["step"]) == 1)
    assert int(rank_step1["mixed_groups"]) == 2
    assert len(rank_step1["groups"]) == 4

    group_rows: dict[str, list[dict[str, Any]]] = {}
    for row in trajectories:
        group_rows.setdefault(str(row["group_id"]), []).append(row)
    assert len(group_rows) == 4 and all(len(rows) == 4 for rows in group_rows.values())
    recorded_groups: dict[str, dict[str, Any]] = {}
    for group in rank_step1["groups"]:
        group_tasks = [str(value) for value in group["tasks"]]
        assert len(group_tasks) == 4 and len(set(group_tasks)) == 1
        task_id = group_tasks[0]
        assert task_id not in recorded_groups, f"duplicate rank-ledger task group: {task_id}"
        recorded_groups[task_id] = group
    assert set(group_rows) == set(recorded_groups)
    source_schedule_updates = {
        int(row["metadata"]["schedule_update"]) for row in trajectories
    }
    assert len(source_schedule_updates) == 1
    source_schedule_update = source_schedule_updates.pop()

    frozen_rows: list[dict[str, Any]] = []
    for ordinal, trajectory in enumerate(trajectories):
        task_id = str(trajectory["task_id"])
        source_row = by_task[task_id]
        prompt = source_row["prompt"]
        extra = source_row["extra_info"]
        assert len(prompt) == 2
        assert prompt[0]["role"] == "system" and prompt[0]["content"] == ENDLESS_SYSTEM_MESSAGE
        assert prompt[1]["role"] == "user"
        assert prompt[1]["content"] == extra["task_instruction"]
        assert trajectory["condition"] == "grpo"
        assert int(trajectory["seed"]) == 17
        assert int(trajectory["metadata"]["schedule_update"]) == source_schedule_update
        assert int(trajectory["metadata"]["sample_index"]) == sum(
            1 for prior in trajectories[:ordinal]
            if str(prior["group_id"]) == str(trajectory["group_id"])
        )

        prompt_ids = [
            int(token)
            for token in tokenizer.apply_chat_template(
                prompt, add_generation_prompt=False, tokenize=True
            )
        ]
        response_ids = [int(token) for token in trajectory["response_token_ids"]]
        loss_mask = [int(value) for value in trajectory["loss_mask"]]
        assert len(response_ids) == len(loss_mask) and response_ids
        assert all(value in (0, 1) for value in loss_mask)

        old_log_probs: list[float | None] = [None] * len(response_ids)
        action_covered = [0] * len(response_ids)
        for turn in trajectory["turns"]:
            start, end = int(turn["action_start"]), int(turn["action_end"])
            action_ids = [int(token) for token in turn["action_token_ids"]]
            turn_log_probs = [float(value) for value in turn["student_log_probs"]]
            assert 0 <= start < end <= len(response_ids)
            assert response_ids[start:end] == action_ids
            assert len(action_ids) == len(turn_log_probs)
            assert all(math.isfinite(value) for value in turn_log_probs)
            for offset, log_prob in enumerate(turn_log_probs, start):
                assert action_covered[offset] == 0, "overlapping Task36 action spans"
                action_covered[offset] = 1
                old_log_probs[offset] = log_prob

        assert action_covered == loss_mask, "saved action spans do not exactly match loss_mask"
        assert sum(loss_mask) == sum(value is not None for value in old_log_probs)

        record = {
            "ordinal": ordinal,
            "rollout_id": str(trajectory["rollout_id"]),
            "task_id": task_id,
            "group_id": str(trajectory["group_id"]),
            "seed": int(trajectory["seed"]),
            "source_schedule_update": source_schedule_update,
            "source_global_step": 1,
            "sample_index": int(trajectory["metadata"]["sample_index"]),
            "reward": float(trajectory["terminal_reward"]),
            "trajectory_advantage": float(trajectory["trajectory_advantage"]),
            "prompt_messages_sha256": hashlib.sha256(canonical_json(prompt)).hexdigest(),
            "prompt_token_ids": prompt_ids,
            "prompt_token_ids_sha256": hash_ints(prompt_ids),
            "response_token_ids": response_ids,
            "response_token_ids_sha256": hash_ints(response_ids),
            "loss_mask": loss_mask,
            "loss_mask_sha256": hash_ints(loss_mask),
            "old_action_log_probs": old_log_probs,
            "action_token_count": sum(loss_mask),
            "turn_count": len(trajectory["turns"]),
        }
        sequence_ids = prompt_ids + response_ids
        record["sequence_token_count"] = len(sequence_ids)
        record["sequence_token_ids_sha256"] = hash_ints(sequence_ids)
        record["sequence_token_ids"] = sequence_ids
        frozen_rows.append(record)

    for group_id, rows in group_rows.items():
        expected = recorded_groups[group_id]
        rewards = [float(row["terminal_reward"]) for row in rows]
        assert rewards == [float(value) for value in expected["rewards"]]
        assert all(str(row["task_id"]) == group_id for row in rows)
        assert [str(row["task_id"]) for row in rows] == [str(x) for x in expected["tasks"]]

    source_paths = [
        parquet_path,
        provenance_path,
        rank_path,
        root / "train/metrics/optimizer_steps.jsonl",
        config_path,
        root / "runtime/turn_credit_pilot_train.py",
        root / "runtime/formal_v22_stage0a_action_format.py",
        root / "runtime/terminal_overlay/terminal_rlsd/termigen_skyrl_env.py",
        root / "runtime/terminal_overlay/terminal_rlsd/termigen_env.py",
        root / "skyrl/skyrl_train/workers/worker.py",
        root / "skyrl/skyrl_train/workers/fsdp/fsdp_worker.py",
        root / "skyrl/skyrl_train/training_batch.py",
        root / "skyrl/skyrl_train/dataset/preprocess.py",
        root / "skyrl/skyrl_train/distributed/fsdp_strategy.py",
        root / "skyrl/skyrl_train/models.py",
        root / "skyrl/skyrl_train/trainer.py",
        root / "common.py",
        Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04/runner/launch_task03.sh"),
        model_path / "config.json",
        model_path / "tokenizer_config.json",
        model_path / "tokenizer.json",
        Path(__file__).resolve(),
    ]
    missing_sources = [str(path) for path in source_paths if not path.is_file()]
    if missing_sources:
        raise FileNotFoundError(f"required Task39 source bindings missing: {missing_sources}")
    source_bindings = {
        str(path): {"size_bytes": path.stat().st_size, "sha256": sha256_file(path)}
        for path in source_paths
    }

    runtime_trees = {
        "task36_runtime": tree_manifest(root / "runtime"),
        "task36_skyrl_train": tree_manifest(root / "skyrl/skyrl_train"),
    }
    runtime_tree_hashes = {
        name: hashlib.sha256(canonical_json(entries)).hexdigest()
        for name, entries in runtime_trees.items()
    }

    model_files: list[dict[str, Any]] = []
    for path in sorted(model_path.rglob("*")):
        relative = path.relative_to(model_path)
        # Hugging Face local-download bookkeeping is not a model payload read
        # by from_pretrained(model_path). Keep this exclusion explicit below.
        if relative.parts and relative.parts[0] == ".cache":
            continue
        if path.is_file():
            model_files.append(
                {
                    "relative_path": str(relative),
                    "size_bytes": path.stat().st_size,
                    "sha256": sha256_file(path),
                }
            )
            print(f"HASHED_MODEL_FILE {path.name} {path.stat().st_size}", flush=True)
    model_tree_sha = hashlib.sha256(canonical_json(model_files)).hexdigest()
    model_total_bytes = sum(item["size_bytes"] for item in model_files)
    assert model_files and model_total_bytes > 10_000_000_000

    batch_payload = {
        "schema": "task39_stage_b_first_mixed_batch_v1",
        "selected_by": "earliest complete Task36 global_step with mixed-reward groups; endpoint values were not read",
        "task36_root": str(root),
        "model_path": str(model_path),
        "global_step": 1,
        "seed": 17,
        "condition": "grpo",
        "batch_rows": 16,
        "groups": [
            {
                "group_id": group_id,
                "task_id": group_id,
                "rank_ledger_uid": str(recorded_groups[group_id]["uid"]),
                "rollout_ids": [row["rollout_id"] for row in rows],
                "rewards": [float(row["terminal_reward"]) for row in rows],
                "trajectory_advantages": [float(row["trajectory_advantage"]) for row in rows],
                "mixed": len({float(row["terminal_reward"]) for row in rows}) > 1,
            }
            for group_id, rows in group_rows.items()
        ],
        "rows": frozen_rows,
        "original_training_profile": {
            "dp_size": 2,
            "sequence_parallel_size": 2,
            "policy_world_size": 4,
            "micro_train_batch_size_per_gpu": 1,
            "accumulation_steps": 8,
            "loss_reduction": "token_mean",
            "temperature": 0.7,
            "kl_loss_coef": 0.001,
            "use_kl_estimator_k3": True,
        },
        "source_bindings": source_bindings,
        "runtime_trees": runtime_trees,
        "runtime_tree_sha256": runtime_tree_hashes,
        "execution_environment": {
            "python_version": sys.version,
            "platform": platform.platform(),
            "torch_version": torch.__version__,
            "torch_cuda_version": torch.version.cuda,
            "transformers_version": __import__("transformers").__version__,
            "tokenizers_version": __import__("tokenizers").__version__,
            "pyarrow_version": __import__("pyarrow").__version__,
            "pythonpath": os.environ.get("PYTHONPATH", ""),
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "disk_free_bytes_at_freeze": shutil.disk_usage(out_root).free,
        },
        "model_tree": {
            "file_count": len(model_files),
            "total_bytes": model_total_bytes,
            "files": model_files,
            "canonical_tree_sha256": model_tree_sha,
            "excluded_paths": (
                [
                    {
                        "path": str(model_path / ".cache"),
                        "reason": "Hugging Face local-download bookkeeping; not a direct model/tokenizer payload consumed by from_pretrained(model_path)",
                        "directory_mode": oct((model_path / ".cache").stat().st_mode),
                        "owner_uid": (model_path / ".cache").stat().st_uid,
                        "owner_gid": (model_path / ".cache").stat().st_gid,
                        "known_unreadable_file": str(
                            model_path
                            / ".cache/huggingface/trees/b968826d9c46dd6066d109eabc6255188de91218.json"
                        ),
                        "known_unreadable_file_sha256": None,
                        "known_unreadable_file_reason": "PermissionError: root-owned mode 0600; excluded cache metadata is not passed to the local loader",
                    }
                ]
                if (model_path / ".cache").exists()
                else []
            ),
        },
        "counter_contract": {
            "new_generation_requests": 0,
            "new_optimizer_updates": 0,
            "new_critic_calls": 0,
            "new_teacher_forwards": 0,
            "new_endpoint_trajectories": 0,
            "new_policy_forwards": 0,
            "new_reference_forwards": 0,
        },
    }

    payload = canonical_json(batch_payload) + b"\n"
    digest = hashlib.sha256(payload).hexdigest()
    write_new_fsync(out_root / "stageB_first_mixed_batch.json", payload)
    write_new_fsync(out_root / "stageB_first_mixed_batch.sha256", (digest + "  stageB_first_mixed_batch.json\n").encode())
    summary = {
        "status": "TASK39_STAGE_B_INPUT_FREEZE_PASS",
        "manifest_sha256": digest,
        "batch_rows": 16,
        "group_count": len(group_rows),
        "mixed_group_count": int(rank_step1["mixed_groups"]),
        "total_action_tokens": sum(row["action_token_count"] for row in frozen_rows),
        "response_length_min_max": [
            min(len(row["response_token_ids"]) for row in frozen_rows),
            max(len(row["response_token_ids"]) for row in frozen_rows),
        ],
        "prompt_length_min_max": [
            min(len(row["prompt_token_ids"]) for row in frozen_rows),
            max(len(row["prompt_token_ids"]) for row in frozen_rows),
        ],
        "model_tree_sha256": model_tree_sha,
        "model_tree_bytes": model_total_bytes,
        "model_tree_file_count": len(model_files),
        "task36_runtime_file_count": len(runtime_trees["task36_runtime"]),
        "task36_runtime_tree_sha256": runtime_tree_hashes["task36_runtime"],
        "task36_skyrl_file_count": len(runtime_trees["task36_skyrl_train"]),
        "task36_skyrl_tree_sha256": runtime_tree_hashes["task36_skyrl_train"],
        "cuda_initialized": bool(torch.cuda.is_initialized()),
        "new_generation_requests": 0,
        "new_optimizer_updates": 0,
        "new_policy_forwards": 0,
        "new_reference_forwards": 0,
        "new_critic_calls": 0,
        "new_teacher_forwards": 0,
        "new_endpoint_trajectories": 0,
    }
    write_new_fsync(out_root / "stageB_input_freeze_status.json", canonical_json(summary) + b"\n")
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
