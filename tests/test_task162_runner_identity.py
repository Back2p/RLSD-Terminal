from __future__ import annotations

import json
import hashlib
import os
import time
from pathlib import Path

import pytest

from scripts import task162_c_train_runner as runner
from terminal_rlsd.task160_training import (
    TASK160_RUN_ID,
    TASK161_RUN_ID,
    TASK162_RUN_ID,
    TASK117_MODEL_TREE_SHA256,
    TASK86_SCHEDULE_SHA256,
)


def test_task162_run_identity_is_independent_of_task160_and_task161(tmp_path, monkeypatch):
    task161_claim = tmp_path / "task161" / "run" / "TASK161_C_CLAIM.json"
    task161_claim.parent.mkdir(parents=True)
    task161_claim.write_text('{"status":"CLAIM_CONSUMED"}', encoding="utf-8")
    run_root = tmp_path / "task162" / "run"
    monkeypatch.setattr(runner, "RUN_ROOT", run_root)
    monkeypatch.setattr(runner, "AUTH_PATH", run_root / "TASK162_GPU_AUTHORIZATION.json")
    monkeypatch.setattr(runner, "CLAIM_PATH", run_root / "TASK162_C_CLAIM.json")
    monkeypatch.setattr(runner, "STARTED_PATH", run_root / "RUN_STARTED.json")
    monkeypatch.setattr(runner, "CONSUMED_PATH", run_root / "TASK162_C_ONE_SHOT_CONSUMED.json")
    monkeypatch.setattr(runner, "RESULT_PATH", run_root / "TASK162_C_TRAINING_RESULT.json")

    runner._assert_task162_unconsumed()

    assert runner.TASK162_RUN_ID == TASK162_RUN_ID
    assert TASK162_RUN_ID not in {TASK160_RUN_ID, TASK161_RUN_ID}
    assert task161_claim.read_text(encoding="utf-8") == '{"status":"CLAIM_CONSUMED"}'
    assert not run_root.exists()


def test_task162_manifest_rejects_task161_identity():
    config = {"task86": {"training_parquet_sha256": "p"}}
    manifest = {
        "schema": "TASK162_C_CONFIG_MANIFEST_V1",
        "status": "PREPARED_PENDING_SEPARATE_GPU_EXECUTION_RELEASE",
        "run_id": TASK162_RUN_ID,
        "execution_commit": "a" * 40,
        "resolved_config_sha256": "b" * 64,
        "model_tree_sha256": TASK117_MODEL_TREE_SHA256,
        "task86_schedule_sha256": TASK86_SCHEDULE_SHA256,
        "task86_train_parquet_sha256": "p",
        "expected_updates": 5,
        "max_rollouts": 80,
        "planned_run_root": str(runner.RUN_ROOT),
        "planned_claim_path": str(runner.CLAIM_PATH),
        "planned_run_started_path": str(runner.STARTED_PATH),
        "planned_one_shot_marker_path": str(runner.CONSUMED_PATH),
        "claim_created": False,
        "run_started": False,
        "one_shot_consumed": False,
        "gpu_started": False,
    }
    runner._validate_manifest(config, manifest, config_sha="b" * 64, expected_commit="a" * 40)
    manifest["run_id"] = TASK161_RUN_ID
    with pytest.raises(RuntimeError, match="run_id"):
        runner._validate_manifest(config, manifest, config_sha="b" * 64, expected_commit="a" * 40)


def test_task162_authorization_contract_is_namespaced_and_bounded(tmp_path, monkeypatch):
    now = int(time.time())
    deadline = now + 3600
    monkeypatch.setattr(runner, "TRAINING_DEADLINE_UNIX", deadline)
    payload = {
        "schema": "TASK162_C_GPU_AUTHORIZATION_V1",
        "status": "APPROVED_FOR_ONE_FIVE_UPDATE_C_RUN",
        "authorization_id": "test-only-task162-auth",
        "run_id": TASK162_RUN_ID,
        "authorized_by": "fixture only",
        "authorization_source": "test fixture; not an execution authorization",
        "resource_basis": "test fixture only",
        "approved_at_unix": now - 1,
        "expires_at_unix": deadline,
        "execution_commit": "a" * 40,
        "resolved_config_sha256": "b" * 64,
        "model_tree_sha256": TASK117_MODEL_TREE_SHA256,
        "task86_schedule_sha256": TASK86_SCHEDULE_SHA256,
        "gpu_indices": list(range(8)),
        "full_machine_exclusive_8x4090": True,
        "max_optimizer_updates": 5,
        "max_rollouts": 80,
        "scope": "single Task162-C five-update Hindsight+RLSD run; no A/B training",
        "execution_os_user": runner.pwd.getpwuid(os.getuid()).pw_name,
        "execution_uid": os.getuid(),
        "signature": "test-only fixture; not a production authorization",
    }
    path = tmp_path / "task162-auth.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    path.chmod(0o600)
    assert runner._validate_authorization(path, config_sha="b" * 64, expected_commit="a" * 40)["run_id"] == TASK162_RUN_ID

    payload["run_id"] = TASK161_RUN_ID
    path.write_text(json.dumps(payload), encoding="utf-8")
    path.chmod(0o600)
    with pytest.raises(RuntimeError, match="run_id"):
        runner._validate_authorization(path, config_sha="b" * 64, expected_commit="a" * 40)


def test_task162_model_preflight_checks_shard_metadata_without_reading_weights(tmp_path, monkeypatch):
    model = tmp_path / "model"
    model.mkdir()
    config_bytes = b'{"model_type":"qwen3"}'
    (model / "config.json").write_bytes(config_bytes)
    shard_name = "model-00001-of-00001.safetensors"
    shard_bytes = b"synthetic-weight-bytes"
    (model / shard_name).write_bytes(shard_bytes)
    (model / "model.safetensors.index.json").write_text(
        json.dumps({"weight_map": {"weight": shard_name}}), encoding="utf-8"
    )
    (model / "tokenizer.json").write_text("{}", encoding="utf-8")
    expected_bytes = sum(path.stat().st_size for path in model.iterdir() if path.is_file())
    monkeypatch.setattr(runner, "TASK117_MODEL_PATH", str(model))
    original_open = Path.open

    def reject_weight_content_read(path, *args, **kwargs):
        if path.name.endswith(".safetensors"):
            raise AssertionError("preflight must not read model weight contents")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", reject_weight_content_read)
    result = runner._check_task117_metadata({
        "task86": {
            "model_path": str(model),
            "model_identity": {
                "tree_sha256": "frozen-declared-sha",
                "config_sha256": hashlib.sha256(config_bytes).hexdigest(),
                "file_count": 4,
                "bytes": expected_bytes,
                "provenance_label": "synthetic fixture",
            },
        }
    })
    assert result["tree_sha256_recomputed"] is False
    assert result["declared_tree_sha256"] == "frozen-declared-sha"
    assert result["weight_shards"][shard_name] == len(shard_bytes)
