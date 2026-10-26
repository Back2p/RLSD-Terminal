from __future__ import annotations

import copy
import json

import pytest

from terminal_rlsd.task39_training import (
    TASK39_BUDGET_SCHEMA,
    TASK39_CONTRACT_SCHEMA,
    TASK39_PARQUET_SOURCE_SHA256,
    TASK39_R0_BYTES,
    TASK39_R0_CONFIG_SHA256,
    TASK39_R0_FILE_COUNT,
    TASK39_R0_INDEX_SHA256,
    TASK39_R0_MANIFEST_SHA256,
    TASK39_R0_PATH,
    TASK39_R0_TREE_SHA256,
    TASK39_ROLLOUTS,
    TASK39_ROLLOUTS_PER_PROMPT,
    TASK39_RUN_IDS,
    TASK39_SCHEDULE_SOURCE_SHA256,
    TASK39_UPDATE_TASKS,
    TASK39_UPDATES,
    validate_task39_post_update_signal,
    validate_task39_pre_update_signal,
    validate_task39_prior_update_persisted,
    validate_task39_training_contract,
    validate_task39_update_progress,
    assert_task39_matched_arm_configs,
)


def _task_rows():
    return [
        {
            "extra_info": {
                "schedule_update": int(update),
                "task_id": task_id,
                "oracle_guideline": f"TRAIN guideline for {task_id}",
            }
        }
        for update, task_ids in TASK39_UPDATE_TASKS.items()
        for task_id in task_ids
    ]


def _config(arm: str):
    run_id = TASK39_RUN_IDS[arm]
    runtime_token = "a26" if arm == "A" else "c26"
    ipc = f"/mnt/data/ywj/t39i/{runtime_token}"
    budget = {
        "schema": TASK39_BUDGET_SCHEMA,
        "run_id": run_id,
        "expected_updates": 3,
        "max_optimizer_steps_per_policy_rank": 3,
        "expected_rollouts": 48,
        "expected_rollouts_per_update": 16,
        "expected_tasks_per_update": 4,
        "rollouts_per_prompt": 4,
        "expected_gradient_accumulation_steps_per_update": 8,
        "max_student_generation_requests": 384,
        "max_critic_trajectory_requests": 48 if arm == "C" else 0,
    }
    rlsd = {
        "enabled": arm == "C",
        "oracle_required": arm == "C",
        "lambda": 0.5,
        "reweight_clip_range": 0.2,
    }
    identity = {
        "identity_schema": "task39_preserved_r0_manifest_v1",
        "tree_sha256": TASK39_R0_TREE_SHA256,
        "file_count": TASK39_R0_FILE_COUNT,
        "bytes": TASK39_R0_BYTES,
        "config_sha256": TASK39_R0_CONFIG_SHA256,
        "index_sha256": TASK39_R0_INDEX_SHA256,
        "r0_manifest_sha256": TASK39_R0_MANIFEST_SHA256,
        "provenance_label": "Task36 preserved M0+Task115 adapter post-hoc candidate; historical expanded-SFT identity unproven",
    }
    return {
        "task39": {
            "schema": TASK39_CONTRACT_SCHEMA,
            "arm": arm,
            "run_id": run_id,
            "derived_parquet_sha256": "b" * 64,
            "environment_manifest_sha256": "c" * 64,
            "schedule_manifest_sha256": "d" * 64,
            "runtime_path_token": runtime_token,
        },
        "task86": {
            "task39_arm": arm,
            "training_budget": budget,
            "training_runtime": {
                "run_id": run_id,
                "max_optimizer_updates": 3,
                "max_rollouts": 48,
                "gpu_ids": list(range(8)),
                "run_root": f"/mnt/data/ywj/{run_id}/run",
                "ipc_parent": ipc,
                "tmp_parent": f"/mnt/data/ywj/t39t/{runtime_token}",
                "ray_temp_dir": f"{ipc}/ray",
            },
            "model_path": TASK39_R0_PATH,
            "model_identity": identity,
            "training_parquet": "/data/task39_train.parquet",
            "training_parquet_sha256": "b" * 64,
            "source_training_parquet_sha256": TASK39_PARQUET_SOURCE_SHA256,
            "source_schedule_manifest_sha256": TASK39_SCHEDULE_SOURCE_SHA256,
            "turn_representation_schema": "task86_sampled_turn_v1",
            "token_text_binding_schema": "task162_vllm_completion_text_token_pair_v1",
            "ordered_task_ids_by_update": copy.deepcopy(TASK39_UPDATE_TASKS),
            "expected_updates": 3,
            "expected_rollouts_per_arm": 48,
            "execution_commit": "e" * 40,
        },
        "trainer": {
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
            "algorithm": {"loss_reduction": "token_mean", "advantage_estimator": "grpo"},
            "policy": {"model": {"path": TASK39_R0_PATH}},
            "turn_credit": {"condition": "baseline" if arm == "A" else "hierarchical"},
            "terminal_rlsd": rlsd,
        },
        "generator": {
            "n_samples_per_prompt": TASK39_ROLLOUTS_PER_PROMPT,
            "max_turns": 8,
            "sampling_params": {"max_generate_length": 4096},
        },
        "data": {"train_data": ["/data/task39_train.parquet"], "val_data": []},
        "turn_credit": {
            "condition": "baseline" if arm == "A" else "hierarchical",
            "critic_max_output_tokens": 1024,
            "max_critic_invalid_ratio": 0.05,
        },
    }


@pytest.mark.parametrize("arm", ["A", "C"])
def test_task39_training_contract_accepts_registered_matched_arm(arm):
    result = validate_task39_training_contract(
        _config(arm), _task_rows(), expected_run_id=TASK39_RUN_IDS[arm]
    )
    assert result["status"] == "PASS"
    assert result["rollouts"] == TASK39_ROLLOUTS
    assert result["teacher_enabled"] is (arm == "C")


@pytest.mark.parametrize(
    ("arm", "mutation"),
    [
        ("A", lambda cfg: cfg["task86"]["training_budget"].update(run_id="task39-a-other")),
        ("C", lambda cfg: cfg["task86"]["training_budget"].update(expected_updates=5)),
        ("C", lambda cfg: cfg["task86"].update(ordered_task_ids_by_update={"1": []})),
        ("A", lambda cfg: cfg["task86"]["model_identity"].update(tree_sha256="f" * 64)),
    ],
)
def test_task39_training_contract_rejects_identity_budget_schedule_or_model_drift(arm, mutation):
    config = _config(arm)
    mutation(config)
    with pytest.raises(ValueError):
        validate_task39_training_contract(
            config, _task_rows(), expected_run_id=TASK39_RUN_IDS[arm]
        )


def test_task39_training_contract_rejects_missing_or_extra_schedule_rows():
    config = _config("A")
    with pytest.raises(ValueError, match="exactly 12"):
        validate_task39_training_contract(config, _task_rows()[:-1], expected_run_id=TASK39_RUN_IDS["A"])
    rows = _task_rows()
    rows[-1]["extra_info"]["task_id"] = "unregistered-task"
    with pytest.raises(ValueError, match="frozen first-three-update"):
        validate_task39_training_contract(config, rows, expected_run_id=TASK39_RUN_IDS["A"])


def test_task39_a_c_configs_only_differ_in_registered_arm_switches():
    a = _config("A")
    c = _config("C")
    a["task86"]["training_runtime"].update(
        run_root=f"/mnt/data/ywj/{TASK39_RUN_IDS['A']}/run",
        tmp_parent="/mnt/data/ywj/t39t/a26",
    )
    c["task86"]["training_runtime"].update(
        run_root=f"/mnt/data/ywj/{TASK39_RUN_IDS['C']}/run",
        tmp_parent="/mnt/data/ywj/t39t/c26",
    )
    assert_task39_matched_arm_configs(a, c)
    c["trainer"]["optimizer_config"] = {"lr": 2e-6}
    with pytest.raises(ValueError, match="differ outside"):
        assert_task39_matched_arm_configs(a, c)


def test_task39_pre_update_gate_distinguishes_grpo_from_hindsight_rlsd():
    rows = [{"turns": []} for _ in range(16)]
    common = {
        "all_advantages_zero": False,
        "action_span_ownership_pass": True,
        "changed_action_token_fraction": 0.0,
        "critic_fallback_count": 0,
    }
    assert validate_task39_pre_update_signal("A", rows, common)["status"].endswith("PASS")

    critic_rows = [
        {
            "critic_valid": True,
            "turns": [{"sampled_action_token_ids": [10]}],
            "critic_records": [{"turn_index": 0, "credit_score": 0.25}],
        }
        for _ in range(16)
    ]
    c_diagnostics = {
        **common,
        "teacher_target_ids_equal_student": True,
        "critic_fallback_count": 0,
        "critic_invalid_ratio": 0.0,
        "changed_action_token_fraction": 0.125,
    }
    assert validate_task39_pre_update_signal("C", critic_rows, c_diagnostics)["status"].endswith("PASS")
    with pytest.raises(RuntimeError, match="fallback"):
        validate_task39_pre_update_signal(
            "C", critic_rows, {**c_diagnostics, "critic_fallback_count": 1}
        )
    with pytest.raises(RuntimeError, match="Teacher targets"):
        validate_task39_pre_update_signal(
            "C", critic_rows, {**c_diagnostics, "teacher_target_ids_equal_student": False}
        )


@pytest.mark.parametrize("arm", ["A", "C"])
def test_task39_zero_advantage_batch_is_recorded_without_budget_dependent_abort(arm):
    metadata = [{"turns": []} for _ in range(16)]
    diagnostics = {
        "all_advantages_zero": True,
        "action_span_ownership_pass": True,
        "changed_action_token_fraction": 0.0,
        "critic_fallback_count": 0,
    }
    if arm == "C":
        metadata = [
            {
                "critic_valid": True,
                "turns": [{"sampled_action_token_ids": [10]}],
                "critic_records": [{"turn_index": 0, "credit_score": 0.25}],
            }
            for _ in range(16)
        ]
        diagnostics.update(
            {
                "teacher_target_ids_equal_student": True,
                "critic_invalid_ratio": 0.0,
            }
        )
    result = validate_task39_pre_update_signal(arm, metadata, diagnostics)
    assert result["status"] == "TASK39_ZERO_EPISODE_ADVANTAGE_OBSERVED"
    assert result["all_advantages_zero"] is True
    assert result["changed_action_token_fraction"] == 0.0


def test_task39_nonzero_episode_signal_still_requires_c_turn_credit_change():
    metadata = [
        {
            "critic_valid": True,
            "turns": [{"sampled_action_token_ids": [10]}],
            "critic_records": [{"turn_index": 0, "credit_score": 0.25}],
        }
        for _ in range(16)
    ]
    diagnostics = {
        "all_advantages_zero": False,
        "action_span_ownership_pass": True,
        "changed_action_token_fraction": 0.0,
        "critic_fallback_count": 0,
        "critic_invalid_ratio": 0.0,
        "teacher_target_ids_equal_student": True,
    }
    with pytest.raises(RuntimeError, match="changed Action-token credit"):
        validate_task39_pre_update_signal("C", metadata, diagnostics)


def test_task39_update_progress_accounts_for_teacher_calls_as_calls_not_microbatches():
    common = dict(
        global_step=1,
        max_updates=3,
        completed_optimizer_steps=1,
        attempted_optimizer_steps=1,
        training_microbatches=8,
        microbatches_per_update=8,
    )
    a = validate_task39_update_progress(
        arm="A",
        teacher_scored_training_microbatches=0,
        teacher_no_grad_forwards=0,
        teacher_real_forward_calls=0,
        teacher_dummy_forward_calls=0,
        **common,
    )
    assert a["training_microbatches"] == 8
    c = validate_task39_update_progress(
        arm="C",
        teacher_scored_training_microbatches=8,
        teacher_no_grad_forwards=24,
        teacher_real_forward_calls=20,
        teacher_dummy_forward_calls=4,
        **common,
    )
    assert c["teacher_no_grad_forwards"] == 24
    with pytest.raises(ValueError, match="unexpectedly invoked"):
        validate_task39_update_progress(
            arm="A",
            teacher_scored_training_microbatches=1,
            teacher_no_grad_forwards=1,
            teacher_real_forward_calls=1,
            teacher_dummy_forward_calls=0,
            **common,
        )


def test_task39_post_update_signal_requires_real_action_only_actor_receipt():
    receipt = {
        "policy_update_steps": 1.0,
        "task86/action_token_count": 64,
        "task86/action_targets_only": 1.0,
        "policy_loss": -0.2,
    }
    assert validate_task39_post_update_signal("A", receipt)["policy_update_steps"] == 1.0
    with pytest.raises(ValueError, match="Action tokens"):
        validate_task39_post_update_signal(
            "C", {**receipt, "task86/action_token_count": 0}
        )


def test_task39_prior_update_receipt_must_be_durable_and_checkpoint_present(tmp_path):
    event_root = tmp_path / "events"
    checkpoint_root = tmp_path / "checkpoints"
    event_root.mkdir()
    checkpoint = checkpoint_root / "global_step_1"
    checkpoint.mkdir(parents=True)
    (checkpoint / "model.pt").write_bytes(b"checkpoint")
    receipt = {
        "schema": "task39_ac_update_gate_v1",
        "run_id": TASK39_RUN_IDS["A"],
        "execution_commit": "e" * 40,
        "rank": 0,
        "global_step": 1,
        "status": "UPDATE_SIGNAL_PASS",
        "gate_receipt_fsynced": True,
    }
    (event_root / "rank_00_update_01_gate.json").write_text(json.dumps(receipt))
    validate_task39_prior_update_persisted(
        event_root=event_root,
        checkpoint_root=checkpoint_root,
        run_id=TASK39_RUN_IDS["A"],
        execution_commit="e" * 40,
        rank=0,
        update=2,
    )
    receipt["gate_receipt_fsynced"] = False
    (event_root / "rank_00_update_01_gate.json").write_text(json.dumps(receipt))
    with pytest.raises(RuntimeError, match="identity or status"):
        validate_task39_prior_update_persisted(
            event_root=event_root,
            checkpoint_root=checkpoint_root,
            run_id=TASK39_RUN_IDS["A"],
            execution_commit="e" * 40,
            rank=0,
            update=2,
        )
