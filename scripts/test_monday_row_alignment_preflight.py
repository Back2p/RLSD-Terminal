#!/usr/bin/env python3
"""CPU-only 16->8->1 test against the active patched SkyRL TensorBatch class."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import torch


def _build_batch(TensorBatch, *, permute_target_metadata: bool = False):
    row_ids = list(range(16))
    response_rows = [[1000 + row, 2000 + row] for row in row_ids]
    turn_rows = [
        {
            "task_id": f"task-{row:02d}",
            "rollout_id": f"rollout-{row:02d}",
            "sample_id": f"sample-{row:02d}",
            "row_id": row,
            "response_ids": response_rows[row],
        }
        for row in row_ids
    ]
    target_rows = [list(tokens) for tokens in response_rows]
    if permute_target_metadata:
        target_rows = target_rows[1:] + target_rows[:1]

    batch = TensorBatch(
        {
            "sequences": torch.tensor(
                [[7000 + row, *response_rows[row]] for row in row_ids], dtype=torch.int64
            ),
            "teacher_sequences": torch.tensor(
                [[8000 + row, *response_rows[row]] for row in row_ids], dtype=torch.int64
            ),
            "attention_mask": torch.ones((16, 3), dtype=torch.int64),
            "teacher_attention_mask": torch.ones((16, 3), dtype=torch.int64),
        }
    )
    batch.metadata = {
        "uids": [f"uid-{row:02d}" for row in row_ids],
        "turn_metadata": turn_rows,
        "teacher_target_response_ids": target_rows,
        "turn_credit_records": [
            {"row_id": row, "turn_ids": [row * 10, row * 10 + 1]} for row in row_ids
        ],
        "turn_credit_values": [[float(row), float(row) + 0.5] for row in row_ids],
        "turn_credit_condition": "hierarchical",
        "turn_credit_seed": 17,
        # Same cardinality as the batch, but explicitly run-level and opaque.
        "run_notes": [f"run-note-{row:02d}" for row in row_ids],
        "response_length": 2,
    }
    return batch


def _assert_rows(batch, expected_rows: list[int], original, start: int, end: int):
    assert batch.batch_size == len(expected_rows)
    for key in ("sequences", "teacher_sequences", "attention_mask", "teacher_attention_mask"):
        assert torch.equal(batch[key], original[key][start:end]), f"tensor slice mismatch: {key}"
    metadata = batch.metadata
    assert metadata["uids"] == [f"uid-{row:02d}" for row in expected_rows]
    assert [row["row_id"] for row in metadata["turn_metadata"]] == expected_rows
    assert [row["row_id"] for row in metadata["turn_credit_records"]] == expected_rows
    assert metadata["turn_credit_values"] == [
        [float(row), float(row) + 0.5] for row in expected_rows
    ]
    expected_response = [[1000 + row, 2000 + row] for row in expected_rows]
    assert metadata["teacher_target_response_ids"] == expected_response
    assert metadata["turn_credit_condition"] == "hierarchical"
    assert metadata["turn_credit_seed"] == 17
    assert metadata["response_length"] == 2
    assert metadata["run_notes"] == [f"run-note-{row:02d}" for row in range(16)]


def _experience(microbatch):
    return SimpleNamespace(
        sequences=microbatch["sequences"],
        teacher_sequences=microbatch["teacher_sequences"],
        num_actions=2,
        metadata=microbatch.metadata,
    )


def _load_baseline_tensorbatch(training_batch_file: Path):
    spec = importlib.util.spec_from_file_location(
        "monday_baseline_training_batch", training_batch_file
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load baseline TensorBatch from {training_batch_file}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.TensorBatch


def _build_grpo_batch(TensorBatch):
    rows = list(range(16))
    batch = TensorBatch(
        {
            "sequences": torch.tensor(
                [[7000 + row, 1000 + row, 2000 + row] for row in rows], dtype=torch.int64
            ),
            "attention_mask": torch.ones((16, 3), dtype=torch.int64),
            "response_mask": torch.ones((16, 3), dtype=torch.int64),
            "custom_rewards": torch.arange(48, dtype=torch.float32).reshape(16, 3),
            "loss_mask": torch.ones((16, 3), dtype=torch.float32),
        }
    )
    batch.metadata = {
        "uids": [f"grpo-uid-{row:02d}" for row in rows],
        "response_length": 2,
        "avg_response_length": 2.0,
        "turn_credit_condition": "grpo",
        "run_notes": [f"run-note-{row:02d}" for row in rows],
    }
    return batch


def _assert_grpo_tensor_regression(BaselineTensorBatch, PatchedTensorBatch) -> None:
    baseline = _build_grpo_batch(BaselineTensorBatch)
    patched = _build_grpo_batch(PatchedTensorBatch)
    expected_start = 0
    for chunk_size in (8, 1):
        baseline_parents = baseline if isinstance(baseline, list) else [baseline]
        patched_parents = patched if isinstance(patched, list) else [patched]
        baseline_chunks = [
            child for parent in baseline_parents for child in parent.chunk(chunk_size)
        ]
        patched_chunks = [
            child for parent in patched_parents for child in parent.chunk(chunk_size)
        ]
        assert len(baseline_chunks) == len(patched_chunks)
        next_start = expected_start
        for before, after in zip(baseline_chunks, patched_chunks):
            assert set(before) == set(after)
            for key in before:
                assert torch.equal(before[key], after[key]), f"GRPO tensor changed: {key}"
            assert before.batch_size == after.batch_size
            assert after.metadata["uids"] == [
                f"grpo-uid-{row:02d}"
                for row in range(next_start, next_start + after.batch_size)
            ]
            assert after.metadata["run_notes"] == [
                f"run-note-{row:02d}" for row in range(16)
            ]
            assert after.metadata["response_length"] == 2
            assert after.metadata["avg_response_length"] == 2.0
            assert "teacher_sequences" not in after
            assert "teacher_target_response_ids" not in after.metadata
            assert "turn_credit_records" not in after.metadata
            assert "turn_credit_values" not in after.metadata
            next_start += after.batch_size
        baseline = baseline_chunks
        patched = patched_chunks
        expected_start = 0


def _check_frozen_grpo_config(config_path: Path, manifest_path: Path, expected_sha: str) -> str:
    config_bytes = config_path.read_bytes()
    actual_sha = hashlib.sha256(config_bytes).hexdigest()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    config = json.loads(config_bytes)
    assert actual_sha == expected_sha
    assert manifest["attempt_config"]["config_sha256"] == actual_sha
    assert manifest["attempt_config"]["config_sha256_expected"] == actual_sha
    assert manifest["method"] == "grpo"
    assert config["trainer"]["turn_credit"]["condition"] == "grpo"
    assert config["trainer"]["terminal_rlsd"]["enabled"] is False
    assert config["trainer"]["policy"]["sequence_parallel_size"] == 2
    assert config["generator"]["inference_engine_tensor_parallel_size"] == 4
    assert config["trainer"]["seed"] == 17
    assert config["trainer"]["resume_mode"] == "none"
    return actual_sha


def _ray_worker_import_probe(skyrl_root: Path, expected_module: Path, expected_sha: str, temp_dir: Path):
    import ray

    temp_dir.mkdir(parents=True, exist_ok=False)
    current_paths = [path for path in os.environ.get("PYTHONPATH", "").split(os.pathsep) if path]
    prefix = [str(skyrl_root)]
    os.environ["PYTHONPATH"] = os.pathsep.join(
        prefix + [path for path in current_paths if path not in prefix]
    )
    os.environ.pop("RAY_ADDRESS", None)

    @ray.remote(num_cpus=0.1)
    def imported_training_batch_identity():
        import hashlib
        import importlib
        from pathlib import Path

        module = importlib.import_module("skyrl_train.training_batch")
        module_path = Path(module.__file__).resolve()
        return {
            "module_path": str(module_path),
            "module_sha256": hashlib.sha256(module_path.read_bytes()).hexdigest(),
            "row_keys": sorted(module.MONDAY_ROW_ALIGNED_METADATA_KEYS),
        }

    try:
        ray.init(
            num_cpus=1,
            num_gpus=0,
            include_dashboard=False,
            log_to_driver=False,
            _temp_dir=str(temp_dir),
        )
        observed = ray.get(imported_training_batch_identity.remote())
    finally:
        if ray.is_initialized():
            ray.shutdown()

    assert Path(observed["module_path"]).resolve() == expected_module.resolve()
    assert observed["module_sha256"] == expected_sha
    return observed


def run(
    skyrl_root: Path,
    adapter_root: Path,
    baseline_training_batch: Path,
    grpo_config: Path,
    grpo_manifest: Path,
    expected_grpo_config_sha256: str,
    ray_temp_dir: Path,
) -> dict:
    sys.path.insert(0, str(adapter_root))
    sys.path.insert(0, str(skyrl_root))
    os.environ["PYTHONPATH"] = os.pathsep.join(
        [str(skyrl_root), str(adapter_root)]
        + [
            path
            for path in os.environ.get("PYTHONPATH", "").split(os.pathsep)
            if path and path not in {str(skyrl_root), str(adapter_root)}
        ]
    )
    training_batch = importlib.import_module("skyrl_train.training_batch")
    TensorBatch = training_batch.TensorBatch
    adapter = importlib.import_module("turn_credit_pilot_train")
    guard = adapter._verify_worker_teacher_student_identity

    imported_file = Path(training_batch.__file__).resolve()
    package_root = skyrl_root.resolve()
    if package_root not in imported_file.parents:
        raise AssertionError(f"TensorBatch imported outside expected overlay: {imported_file}")
    overlay_sha = hashlib.sha256(imported_file.read_bytes()).hexdigest()

    BaselineTensorBatch = _load_baseline_tensorbatch(baseline_training_batch)
    _assert_grpo_tensor_regression(BaselineTensorBatch, TensorBatch)
    grpo_config_sha = _check_frozen_grpo_config(
        grpo_config, grpo_manifest, expected_grpo_config_sha256
    )

    original = _build_batch(TensorBatch)
    shards = original.chunk(8)
    assert len(shards) == 2
    _assert_rows(shards[0], list(range(0, 8)), original, 0, 8)
    _assert_rows(shards[1], list(range(8, 16)), original, 8, 16)

    microbatch_count = 0
    for shard_index, shard in enumerate(shards):
        microbatches = shard.chunk(1)
        assert len(microbatches) == 8
        for local_index, microbatch in enumerate(microbatches):
            row = shard_index * 8 + local_index
            _assert_rows(microbatch, [row], original, row, row + 1)
            assert microbatch["sequences"].shape[0] == 1
            assert microbatch["teacher_sequences"].shape[0] == 1
            assert len(microbatch.metadata["turn_metadata"]) == 1
            assert len(microbatch.metadata["teacher_target_response_ids"]) == 1
            verified = guard(_experience(microbatch))
            assert len(verified) == 1
            assert verified[0]["task_id"] == f"task-{row:02d}"
            assert verified[0]["rollout_id"] == f"rollout-{row:02d}"
            assert verified[0]["sampled_response_token_ids"] == [1000 + row, 2000 + row]
            assert verified[0]["metadata_target_token_ids"] == [1000 + row, 2000 + row]
            assert verified[0]["teacher_tensor_target_token_ids"] == [1000 + row, 2000 + row]
            assert verified[0]["student_tensor_response_token_ids"] == [1000 + row, 2000 + row]
            microbatch_count += 1

    corrupted = _build_batch(TensorBatch, permute_target_metadata=True)
    first_corrupt = corrupted.chunk(8)[0].chunk(1)[0]
    try:
        guard(_experience(first_corrupt))
    except ValueError as exc:
        if "teacher target metadata differs from sampled student response IDs" not in str(exc):
            raise AssertionError(f"negative test failed for the wrong reason: {exc}") from exc
    else:
        raise AssertionError("deliberately permuted identity rows were accepted")

    ray_identity = _ray_worker_import_probe(
        skyrl_root, imported_file, overlay_sha, ray_temp_dir
    )
    return {
        "marker": "MONDAY_ROW_ALIGNMENT_16_TO_8_TO_1_PREFLIGHT_PASS",
        "tensorbatch_module": str(imported_file),
        "tensorbatch_module_sha256": overlay_sha,
        "ray_worker_tensorbatch_module": ray_identity["module_path"],
        "ray_worker_tensorbatch_module_sha256": ray_identity["module_sha256"],
        "dp_shards": 2,
        "rows_per_shard": 8,
        "microbatch_rows": 1,
        "microbatches_checked": microbatch_count,
        "row_metadata_keys_checked": [
            "uids",
            "turn_metadata",
            "teacher_target_response_ids",
            "turn_credit_records",
            "turn_credit_values",
        ],
        "run_level_metadata_preserved": [
            "turn_credit_condition",
            "turn_credit_seed",
            "response_length",
            "run_notes",
        ],
        "negative_misalignment": "REJECTED_BY_COMMON_WORKER_IDENTITY_GUARD",
        "grpo_tensor_regression": "PASS",
        "grpo_frozen_config_sha256": grpo_config_sha,
        "grpo_teacher_fields_consumed": 0,
        "grpo_critic_fields_consumed": 0,
        "grpo_optimizer_updates": 0,
        "model_calls": 0,
        "teacher_forwards": 0,
        "optimizer_updates": 0,
        "device": "cpu",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--skyrl-root", required=True, type=Path)
    parser.add_argument("--adapter-root", required=True, type=Path)
    parser.add_argument("--baseline-training-batch", required=True, type=Path)
    parser.add_argument("--grpo-config", required=True, type=Path)
    parser.add_argument("--grpo-manifest", required=True, type=Path)
    parser.add_argument("--expected-grpo-config-sha256", required=True)
    parser.add_argument("--ray-temp-dir", required=True, type=Path)
    parser.add_argument("--evidence-out", required=True, type=Path)
    args = parser.parse_args()
    result = run(
        args.skyrl_root,
        args.adapter_root,
        args.baseline_training_batch,
        args.grpo_config,
        args.grpo_manifest,
        args.expected_grpo_config_sha256,
        args.ray_temp_dir,
    )
    payload = (json.dumps(result, sort_keys=True) + "\n").encode("utf-8")
    args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(
        args.evidence_out,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
        0o644,
    )
    try:
        offset = 0
        while offset < len(payload):
            offset += os.write(fd, payload[offset:])
        os.fsync(fd)
    finally:
        os.close(fd)
    dir_fd = os.open(args.evidence_out.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    print(payload.decode("utf-8"), end="")
