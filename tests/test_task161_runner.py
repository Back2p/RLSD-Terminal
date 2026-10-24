from __future__ import annotations

import json
import os
import time

import pytest

from scripts import task161_c_train_runner as runner
from terminal_rlsd.task160_training import (
    TASK160_RUN_ID,
    TASK161_RUN_ID,
    TASK117_MODEL_TREE_SHA256,
    TASK86_SCHEDULE_SHA256,
)


def test_task161_runner_has_separate_identity_and_does_not_inspect_task160_markers(tmp_path, monkeypatch):
    task161_root = tmp_path / "task161" / "run"
    task160_claim = tmp_path / "task160" / "run" / "TASK160_C_CLAIM.json"
    task160_claim.parent.mkdir(parents=True)
    task160_claim.write_text('{"status":"CLAIM_CONSUMED"}', encoding="utf-8")
    monkeypatch.setattr(runner, "RUN_ROOT", task161_root)
    monkeypatch.setattr(runner, "AUTH_PATH", task161_root / "TASK161_GPU_AUTHORIZATION.json")
    monkeypatch.setattr(runner, "CLAIM_PATH", task161_root / "TASK161_C_CLAIM.json")
    monkeypatch.setattr(runner, "STARTED_PATH", task161_root / "RUN_STARTED.json")
    monkeypatch.setattr(runner, "CONSUMED_PATH", task161_root / "TASK161_C_ONE_SHOT_CONSUMED.json")
    monkeypatch.setattr(runner, "RESULT_PATH", task161_root / "TASK161_C_TRAINING_RESULT.json")

    runner._assert_task161_unconsumed()

    assert runner.TASK161_RUN_ID == TASK161_RUN_ID
    assert runner.TASK161_RUN_ID != TASK160_RUN_ID
    assert task160_claim.read_text(encoding="utf-8") == '{"status":"CLAIM_CONSUMED"}'
    assert not task161_root.exists()


def test_task161_manifest_accepts_only_the_exact_new_run_identity():
    config = {"task86": {"training_parquet_sha256": "p"}}
    manifest = {
        "schema": "TASK161_C_CONFIG_MANIFEST_V1",
        "status": "PREPARED_PENDING_SEPARATE_GPU_EXECUTION_RELEASE",
        "run_id": TASK161_RUN_ID,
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
    runner._validate_manifest(
        config, manifest, config_sha="b" * 64, expected_commit="a" * 40
    )
    manifest["run_id"] = TASK160_RUN_ID
    with pytest.raises(RuntimeError, match="run_id"):
        runner._validate_manifest(
            config, manifest, config_sha="b" * 64, expected_commit="a" * 40
        )


def test_task161_run_once_requires_a_separately_approved_exact_authorization(tmp_path):
    now = int(time.time())
    payload = {
        "schema": "TASK161_C_GPU_AUTHORIZATION_V1",
        "status": "APPROVED_FOR_ONE_FIVE_UPDATE_C_RUN",
        "authorization_id": "auth-test-1",
        "run_id": TASK161_RUN_ID,
        "authorized_by": "test-user",
        "authorization_source": "explicit test authorization fixture",
        "resource_basis": "test-only exclusive allocation fixture",
        "approved_at_unix": now - 1,
        "expires_at_unix": runner.TRAINING_DEADLINE_UNIX,
        "execution_commit": "a" * 40,
        "resolved_config_sha256": "b" * 64,
        "model_tree_sha256": TASK117_MODEL_TREE_SHA256,
        "task86_schedule_sha256": TASK86_SCHEDULE_SHA256,
        "gpu_indices": list(range(8)),
        "full_machine_exclusive_8x4090": True,
        "max_optimizer_updates": 5,
        "max_rollouts": 80,
        "scope": "single Task161-C five-update Hindsight+RLSD run; no A/B training",
        "execution_os_user": runner.pwd.getpwuid(os.getuid()).pw_name,
        "execution_uid": os.getuid(),
        "signature": "test-only fixture; not a production authorization",
    }
    path = tmp_path / "approved.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    path.chmod(0o600)

    validated = runner._validate_authorization(
        path, config_sha="b" * 64, expected_commit="a" * 40
    )
    assert validated["run_id"] == TASK161_RUN_ID

    payload["max_rollouts"] = 81
    path.write_text(json.dumps(payload), encoding="utf-8")
    path.chmod(0o600)
    with pytest.raises(RuntimeError, match="max_rollouts"):
        runner._validate_authorization(
            path, config_sha="b" * 64, expected_commit="a" * 40
        )
