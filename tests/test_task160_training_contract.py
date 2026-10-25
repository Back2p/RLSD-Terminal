from __future__ import annotations

import copy

import pytest

from terminal_rlsd.task160_training import (
    TASK160_BUDGET_SCHEMA,
    TASK160_RUN_ID,
    TASK161_RUN_ID,
    TASK162_RUN_ID,
    TASK117_REBUILD_RUN_ID,
    TASK117_REBUILD_MODEL_PATH,
    TASK117_REBUILD_INDEX_SHA256,
    TASK117_REBUILD_FILE_COUNT,
    TASK117_REBUILD_TOTAL_BYTES,
    TASK117_MODEL_CONFIG_SHA256,
    TASK117_MODEL_PATH,
    TASK117_MODEL_TREE_SHA256,
    TASK86_SCHEDULE_SHA256,
    TASK86_TRAIN_PARQUET_SHA256,
    is_supported_task160_c_training_run_id,
    validate_task160_c_training_contract,
    validate_task160_update_progress,
    validate_prior_update_persisted,
)


def _fixture():
    task_ids = {
        "1": ["t01", "t02", "t03", "t04"],
        "2": ["t05", "t06", "t07", "t08"],
        "3": ["t09", "t10", "t11", "t12"],
        "4": ["t13", "t14", "t15", "t16"],
        "5": ["t17", "t18", "t19", "t20"],
    }
    config = {
        "task86": {
            "execution_commit": "a" * 40,
            "training_parquet": "/mnt/data/ywj/task86_sft_grpo_20261018/data/grpo_train10_schedule_seed17_recovery03.parquet",
            "training_parquet_sha256": TASK86_TRAIN_PARQUET_SHA256,
            "schedule_manifest": "/mnt/data/ywj/task86_sft_grpo_20261018/manifests/TASK86_GRPO_SCHEDULE_RECOVERY03.json",
            "schedule_manifest_sha256": TASK86_SCHEDULE_SHA256,
            "model_path": TASK117_MODEL_PATH,
            "model_identity": {
                "tree_sha256": TASK117_MODEL_TREE_SHA256,
                "config_sha256": TASK117_MODEL_CONFIG_SHA256,
                "provenance_label": "M2_POSTHOC_CANDIDATE; Task115/117 post-hoc artifact, not a standard completed SFT run",
            },
            "expected_updates": 5,
            "expected_rollouts_per_arm": 80,
            "rollouts_per_prompt": 4,
            "turn_representation_schema": "task86_sampled_turn_v1",
            "ordered_task_ids_by_update": task_ids,
            "training_budget": {
                "schema": TASK160_BUDGET_SCHEMA,
                "run_id": TASK160_RUN_ID,
                "expected_updates": 5,
                "max_optimizer_steps_per_policy_rank": 5,
                "expected_rollouts": 80,
                "expected_rollouts_per_update": 16,
                "expected_tasks_per_update": 4,
                "rollouts_per_prompt": 4,
                "expected_gradient_accumulation_steps_per_update": 8,
                "max_critic_trajectory_requests": 80,
                "max_student_generation_requests": 640,
            },
            "training_runtime": {
                "run_id": TASK160_RUN_ID,
                "max_optimizer_updates": 5,
                "max_rollouts": 80,
                "gpu_ids": list(range(8)),
                "run_root": "/mnt/data/ywj/task160_test/run/runtime",
                "ipc_parent": "/mnt/data/ywj/t160i",
                "tmp_parent": "/mnt/data/ywj/t160m",
                "ray_temp_dir": "/mnt/data/ywj/t160i/ray",
                "apptainer_helper_root": "/mnt/data/ywj/helper",
                "max_runtime_seconds": 3600,
            },
        },
        "trainer": {
            "seed": 17,
            "epochs": 1,
            "train_batch_size": 4,
            "update_epochs_per_batch": 1,
            "policy_mini_batch_size": 4,
            "micro_train_batch_size_per_gpu": 1,
            "ckpt_interval": 1,
            "eval_before_train": False,
            "eval_interval": -1,
            "turn_credit": {"condition": "hierarchical"},
            "terminal_rlsd": {
                "enabled": True,
                "oracle_required": True,
                "lambda": 0.5,
                "reweight_clip_range": 0.2,
            },
            "policy": {"model": {"path": TASK117_MODEL_PATH}},
            "algorithm": {"loss_reduction": "token_mean"},
            "resume_mode": "none",
            "resume_path": None,
            "hf_save_interval": 5,
        },
        "generator": {"n_samples_per_prompt": 4, "max_turns": 8},
        "turn_credit": {
            "condition": "hierarchical",
            "critic_max_trajectory_requests": 80,
        },
        "data": {
            "train_data": ["/mnt/data/ywj/task86_sft_grpo_20261018/data/grpo_train10_schedule_seed17_recovery03.parquet"],
            "val_data": [],
        },
    }
    rows = [
        {
            "extra_info": {
                "schedule_update": int(update),
                "task_id": task_id,
                "oracle_guideline": f"frozen training-only guideline {task_id}",
            }
        }
        for update, update_ids in task_ids.items()
        for task_id in update_ids
    ]
    return config, rows


def test_task160_five_update_training_contract_passes():
    config, rows = _fixture()
    result = validate_task160_c_training_contract(config, rows)
    assert result["status"] == "PASS"
    assert result["updates"] == 5
    assert result["rollouts"] == 80


def test_task161_uses_independent_run_id_with_frozen_five_update_contract():
    config, rows = _fixture()
    config["task86"]["training_budget"]["run_id"] = TASK161_RUN_ID
    config["task86"]["training_runtime"]["run_id"] = TASK161_RUN_ID

    result = validate_task160_c_training_contract(config, rows, expected_run_id=TASK161_RUN_ID)

    assert result["status"] == "PASS"
    assert result["schema"] == "TASK161_C_TRAINING_CONTRACT_CHECK_V1"
    assert result["run_id"] == TASK161_RUN_ID

    config["task86"]["training_runtime"]["run_id"] = TASK160_RUN_ID
    with pytest.raises(ValueError, match="run identity mismatch"):
        validate_task160_c_training_contract(config, rows, expected_run_id=TASK161_RUN_ID)


def _set_rebuilt_model_identity(config):
    config["task86"]["token_text_binding_schema"] = "task162_vllm_completion_text_token_pair_v1"
    config["task86"]["model_path"] = TASK117_REBUILD_MODEL_PATH
    config["task86"]["model_identity"] = {
        "identity_schema": "task117_cpu_rebuild_metadata_v1",
        "tree_sha256": None,
        "config_sha256": TASK117_MODEL_CONFIG_SHA256,
        "index_sha256": TASK117_REBUILD_INDEX_SHA256,
        "file_count": TASK117_REBUILD_FILE_COUNT,
        "bytes": TASK117_REBUILD_TOTAL_BYTES,
        "source_task117_tree_sha256": TASK117_MODEL_TREE_SHA256,
        "provenance_label": (
            "M2_POSTHOC_CANDIDATE; Task115/117 post-hoc artifact, "
            "not a standard completed SFT run"
        ),
    }
    config["trainer"]["policy"]["model"]["path"] = TASK117_REBUILD_MODEL_PATH


def test_task117_rebuild_config_uses_metadata_identity_without_claiming_weight_hash():
    config, rows = _fixture()
    config["task86"]["training_budget"]["run_id"] = TASK117_REBUILD_RUN_ID
    config["task86"]["training_runtime"]["run_id"] = TASK117_REBUILD_RUN_ID
    _set_rebuilt_model_identity(config)

    result = validate_task160_c_training_contract(
        config, rows, expected_run_id=TASK117_REBUILD_RUN_ID
    )
    assert result["status"] == "PASS"
    assert result["schema"] == "TASK117_REBUILD_C_TRAINING_CONTRACT_CHECK_V1"
    assert result["rollouts"] == 80

    config["task86"]["model_identity"]["tree_sha256"] = TASK117_MODEL_TREE_SHA256
    with pytest.raises(ValueError, match="metadata identity"):
        validate_task160_c_training_contract(
            config, rows, expected_run_id=TASK117_REBUILD_RUN_ID
        )


def test_task162_historical_run_id_keeps_its_token_binding_contract():
    config, rows = _fixture()
    config["task86"]["training_budget"]["run_id"] = TASK162_RUN_ID
    config["task86"]["training_runtime"]["run_id"] = TASK162_RUN_ID
    config["task86"]["token_text_binding_schema"] = "task162_vllm_completion_text_token_pair_v1"

    result = validate_task160_c_training_contract(
        config, rows, expected_run_id=TASK162_RUN_ID
    )

    assert result["status"] == "PASS"
    assert result["schema"] == "TASK162_C_TRAINING_CONTRACT_CHECK_V1"


def test_task117_rebuild_v3_series_run_id_passes_with_independent_root():
    config, rows = _fixture()
    run_id = "task117-rebuild-c-v3-seed17-five-updates"
    config["task86"]["training_budget"]["run_id"] = run_id
    config["task86"]["training_runtime"]["run_id"] = run_id
    config["task86"]["training_runtime"]["run_root"] = (
        f"/mnt/data/ywj/{run_id}/run/runtime"
    )
    _set_rebuilt_model_identity(config)

    result = validate_task160_c_training_contract(config, rows, expected_run_id=run_id)

    assert result["status"] == "PASS"
    assert result["schema"] == "TASK117_REBUILD_C_TRAINING_CONTRACT_CHECK_V1"
    assert result["run_id"] == run_id
    assert is_supported_task160_c_training_run_id(run_id)

    config["task86"]["token_text_binding_schema"] = None
    with pytest.raises(ValueError, match="versioned vLLM completion text/token binding"):
        validate_task160_c_training_contract(config, rows, expected_run_id=run_id)


@pytest.mark.parametrize(
    "run_id",
    [
        "",
        "task117-rebuild-c-v2-seed17-five-updates",
        "task117-rebuild-c-v3-seed41-five-updates",
    ],
)
def test_task117_rebuild_run_id_rejects_consumed_or_unfrozen_identity(run_id):
    config, rows = _fixture()
    config["task86"]["training_budget"]["run_id"] = run_id
    config["task86"]["training_runtime"]["run_id"] = run_id

    assert not is_supported_task160_c_training_run_id(run_id)
    with pytest.raises(ValueError, match="unsupported frozen Task86 C-group run identity"):
        validate_task160_c_training_contract(config, rows, expected_run_id=run_id)


def test_task117_rebuild_v3_run_root_must_bind_new_run_id():
    config, rows = _fixture()
    run_id = "task117-rebuild-c-v3-seed17-five-updates"
    config["task86"]["training_budget"]["run_id"] = run_id
    config["task86"]["training_runtime"]["run_id"] = run_id
    config["task86"]["training_runtime"]["run_root"] = (
        "/mnt/data/ywj/task117-rebuild-c-v2-seed17-five-updates/run/runtime"
    )
    _set_rebuilt_model_identity(config)

    with pytest.raises(ValueError, match="independent run_id"):
        validate_task160_c_training_contract(config, rows, expected_run_id=run_id)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda c, r: c["task86"].update({"expected_updates": 1}),
        lambda c, r: c["task86"]["training_budget"].update({"max_optimizer_steps_per_policy_rank": 6}),
        lambda c, r: c["task86"].update({"smoke_budget": {"run_id": "old"}}),
        lambda c, r: c["task86"]["training_runtime"].update({"gpu_ids": [0]}),
        lambda c, r: c["trainer"].update({"eval_interval": 1}),
        lambda c, r: r.pop(),
        lambda c, r: r[0]["extra_info"].update({"oracle_guideline": ""}),
        lambda c, r: r[0]["extra_info"].update({"task_id": "unfrozen"}),
    ],
)
def test_task160_contract_rejects_budget_or_schedule_drift(mutate):
    config, rows = _fixture()
    config, rows = copy.deepcopy(config), copy.deepcopy(rows)
    mutate(config, rows)
    with pytest.raises(ValueError):
        validate_task160_c_training_contract(config, rows)


def test_task160_per_update_progress_is_contiguous_and_bounded():
    for step in range(1, 6):
        result = validate_task160_update_progress(
            global_step=step,
            max_updates=5,
            completed_optimizer_steps=step,
            attempted_optimizer_steps=step,
            training_microbatches=step * 8,
            teacher_scored_training_microbatches=step * 8,
            teacher_no_grad_forwards=step * 32,
            teacher_real_forward_calls=step * 24,
            teacher_dummy_forward_calls=step * 8,
            microbatches_per_update=8,
        )
        assert result["global_step"] == step
        assert result["teacher_scored_training_microbatches"] == step * 8
        assert result["teacher_real_forward_calls"] == step * 24
        assert result["teacher_dummy_forward_calls"] == step * 8
    with pytest.raises(ValueError, match="outside the frozen update range"):
        validate_task160_update_progress(
            global_step=6,
            max_updates=5,
            completed_optimizer_steps=6,
            attempted_optimizer_steps=6,
            training_microbatches=48,
            teacher_scored_training_microbatches=48,
            teacher_no_grad_forwards=192,
            teacher_real_forward_calls=144,
            teacher_dummy_forward_calls=48,
            microbatches_per_update=8,
        )


def test_task160_per_update_progress_rejects_missing_scoring_or_inconsistent_calls():
    common = {
        "global_step": 1,
        "max_updates": 5,
        "completed_optimizer_steps": 1,
        "attempted_optimizer_steps": 1,
        "training_microbatches": 8,
        "teacher_scored_training_microbatches": 8,
        "teacher_no_grad_forwards": 32,
        "teacher_real_forward_calls": 24,
        "teacher_dummy_forward_calls": 8,
        "microbatches_per_update": 8,
    }
    with pytest.raises(ValueError, match="Teacher-scored microbatch"):
        validate_task160_update_progress(
            **(common | {"teacher_scored_training_microbatches": 7})
        )
    with pytest.raises(ValueError, match="real Teacher forward calls are insufficient"):
        validate_task160_update_progress(
            **(common | {"teacher_real_forward_calls": 7, "teacher_dummy_forward_calls": 25})
        )
    with pytest.raises(ValueError, match="observed no-grad model calls"):
        validate_task160_update_progress(
            **(common | {"teacher_no_grad_forwards": 31})
        )


def test_task160_next_update_requires_durable_prior_gate_and_checkpoint(tmp_path):
    import json

    event_root = tmp_path / "events"
    checkpoint_root = tmp_path / "checkpoints"
    gate_root = event_root / "optimizer_step_events"
    gate_root.mkdir(parents=True)
    previous_checkpoint = checkpoint_root / "global_step_1" / "policy"
    previous_checkpoint.mkdir(parents=True)
    (previous_checkpoint / "state.bin").write_bytes(b"checkpoint fixture")
    gate = gate_root / "rank_00_update_01_gate.json"
    gate.write_text(
        json.dumps(
            {
                "schema": "task160_c_update_gate_receipt_v1",
                "run_id": TASK160_RUN_ID,
                "execution_commit": "a" * 40,
                "rank": 0,
                "global_step": 1,
                "status": "UPDATE_SIGNAL_PASS",
                "progress": {"completed_optimizer_steps": 1},
                "durable_before_next_update": True,
            }
        ),
        encoding="utf-8",
    )
    validate_prior_update_persisted(
        event_root=gate_root,
        checkpoint_root=checkpoint_root,
        run_id=TASK160_RUN_ID,
        execution_commit="a" * 40,
        rank=0,
        update=2,
    )
    with pytest.raises(RuntimeError, match="identity or status"):
        validate_prior_update_persisted(
            event_root=gate_root,
            checkpoint_root=checkpoint_root,
            run_id="wrong-run",
            execution_commit="a" * 40,
            rank=0,
            update=2,
        )
    with pytest.raises(RuntimeError, match="prior optimizer checkpoint"):
        validate_prior_update_persisted(
            event_root=gate_root,
            checkpoint_root=tmp_path / "missing-checkpoints",
            run_id=TASK160_RUN_ID,
            execution_commit="a" * 40,
            rank=0,
            update=2,
        )
    with pytest.raises(ValueError, match="missing, duplicated, or out of sequence"):
        validate_task160_update_progress(
            global_step=2,
            max_updates=5,
            completed_optimizer_steps=1,
            attempted_optimizer_steps=1,
            training_microbatches=16,
            teacher_scored_training_microbatches=16,
            teacher_no_grad_forwards=64,
            teacher_real_forward_calls=48,
            teacher_dummy_forward_calls=16,
            microbatches_per_update=8,
        )
