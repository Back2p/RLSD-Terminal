"""Fail-closed contracts for the bounded Task160 C-group training run."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import re
import json
from pathlib import Path
from typing import Any


TASK160_RUN_ID = "task160-c-hindsight-rlsd-seed17-five-updates"
TASK161_RUN_ID = "task161-c-hindsight-rlsd-seed17-five-updates"
TASK162_RUN_ID = "task162-c-hindsight-rlsd-seed17-five-updates"
TASK117_REBUILD_RUN_ID = "task117-rebuild-c-hindsight-rlsd-seed17-five-updates"
TASK117_REBUILD_C_VERSIONED_RUN_ID = re.compile(
    r"^task117-rebuild-c-v(?P<version>[1-9][0-9]*)-seed17-five-updates$"
)
TASK160_BUDGET_SCHEMA = "task160_c_training_budget_v1"
TASK86_TURN_SCHEMA = "task86_sampled_turn_v1"
TASK162_TEXT_TOKEN_BINDING_SCHEMA = "task162_vllm_completion_text_token_pair_v1"
TASK117_MODEL_PATH = "/mnt/data/ywj/task117_posthoc_cpu_merge_20261021/models/M2_POSTHOC_CANDIDATE"
TASK117_REBUILD_MODEL_PATH = "/dev/shm/rlsd_task117_rebuild"
TASK117_MODEL_TREE_SHA256 = "56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e"
TASK117_MODEL_CONFIG_SHA256 = "434a5e1130330ca50d8f5bf89619f0931895b19039add18aa4f612bc6e596ca4"
TASK117_REBUILD_INDEX_SHA256 = "e7e4bdc58d3302c97357f27979b270987dd620cf0cd9b1c130e3a51c9d64df95"
TASK117_REBUILD_FILE_COUNT = 14
TASK117_REBUILD_TOTAL_BYTES = 16_397_433_728
TASK86_TRAIN_PARQUET_SHA256 = "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c"
TASK86_SCHEDULE_SHA256 = "85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94"


def is_task117_rebuild_c_run_id(run_id: Any) -> bool:
    """Recognize the legacy rebuild ID and fresh versioned rebuild runs.

    v2 was attempted and sealed; only v3 and later identities are eligible for
    this series contract. The version is encoded in the identity, avoiding a
    growing per-run allowlist.
    """
    if run_id == TASK117_REBUILD_RUN_ID:
        return True
    if not isinstance(run_id, str):
        return False
    match = TASK117_REBUILD_C_VERSIONED_RUN_ID.fullmatch(run_id)
    return match is not None and int(match.group("version")) >= 3


def is_supported_task160_c_training_run_id(run_id: Any) -> bool:
    if not isinstance(run_id, str) or not run_id.strip():
        return False
    return run_id in {TASK160_RUN_ID, TASK161_RUN_ID, TASK162_RUN_ID} or is_task117_rebuild_c_run_id(
        run_id
    )


def validate_task160_c_training_contract(
    config: Mapping[str, Any],
    task_rows: Sequence[Mapping[str, Any]],
    *,
    expected_run_id: str = TASK160_RUN_ID,
) -> dict[str, Any]:
    """Validate the frozen five-update C run without loading a model or CUDA."""
    task86 = config.get("task86")
    trainer = config.get("trainer")
    generator = config.get("generator")
    data = config.get("data")
    turn_credit = config.get("turn_credit")
    if not all(isinstance(value, Mapping) for value in (task86, trainer, generator, data, turn_credit)):
        raise ValueError("Task160 config requires task86/trainer/generator/data/turn_credit mappings")

    budget = task86.get("training_budget")
    runtime = task86.get("training_runtime")
    if not isinstance(budget, Mapping) or not isinstance(runtime, Mapping):
        raise ValueError("Task160 requires versioned training_budget and training_runtime mappings")
    if task86.get("smoke_budget") is not None or task86.get("smoke_runtime") is not None:
        raise ValueError("Task160 must not reuse the consumed one-update smoke contract")
    if budget.get("schema") != TASK160_BUDGET_SCHEMA:
        raise ValueError("Task160 training budget schema mismatch")
    if not is_supported_task160_c_training_run_id(expected_run_id):
        raise ValueError("unsupported frozen Task86 C-group run identity")
    if budget.get("run_id") != expected_run_id or runtime.get("run_id") != expected_run_id:
        raise ValueError("Task86 C-group run identity mismatch")

    expected_values = {
        "expected_updates": 5,
        "max_optimizer_steps_per_policy_rank": 5,
        "expected_rollouts": 80,
        "expected_rollouts_per_update": 16,
        "expected_tasks_per_update": 4,
        "rollouts_per_prompt": 4,
        "expected_gradient_accumulation_steps_per_update": 8,
        "max_critic_trajectory_requests": 80,
        "max_student_generation_requests": 640,
    }
    for key, expected in expected_values.items():
        if budget.get(key) != expected:
            raise ValueError(f"Task160 frozen budget mismatch at {key}: expected {expected}")
    if task86.get("expected_updates") != 5 or task86.get("expected_rollouts_per_arm") != 80:
        raise ValueError("Task86 schedule does not match the five-update, 80-rollout contract")
    if task86.get("rollouts_per_prompt") != 4 or task86.get("turn_representation_schema") != TASK86_TURN_SCHEMA:
        raise ValueError("Task86 sampled-turn representation or rollout multiplicity changed")
    is_rebuild_run = is_task117_rebuild_c_run_id(expected_run_id)
    if expected_run_id == TASK162_RUN_ID or is_rebuild_run:
        if task86.get("token_text_binding_schema") != TASK162_TEXT_TOKEN_BINDING_SCHEMA:
            raise ValueError(
                "Task162 and Task117 rebuild runs require the versioned "
                "vLLM completion text/token binding"
            )
    elif task86.get("token_text_binding_schema") is not None:
        raise ValueError("Task160/161 must retain their frozen v1 vLLM token/text contract")
    if task86.get("training_parquet_sha256") != TASK86_TRAIN_PARQUET_SHA256:
        raise ValueError("Task160 TRAIN10 parquet identity changed")
    if task86.get("schedule_manifest_sha256") != TASK86_SCHEDULE_SHA256:
        raise ValueError("Task160 TRAIN10 schedule identity changed")
    model_identity = task86.get("model_identity")
    if not isinstance(model_identity, Mapping):
        raise ValueError("Task160 is missing the frozen Task117 model identity")
    provenance = "M2_POSTHOC_CANDIDATE; Task115/117 post-hoc artifact, not a standard completed SFT run"
    if is_rebuild_run:
        if task86.get("model_path") != TASK117_REBUILD_MODEL_PATH:
            raise ValueError("rebuilt Task117 run must use the independent /dev/shm model path")
        if (
            model_identity.get("identity_schema") != "task117_cpu_rebuild_metadata_v1"
            or model_identity.get("tree_sha256") is not None
            or model_identity.get("config_sha256") != TASK117_MODEL_CONFIG_SHA256
            or model_identity.get("index_sha256") != TASK117_REBUILD_INDEX_SHA256
            or model_identity.get("file_count") != TASK117_REBUILD_FILE_COUNT
            or model_identity.get("bytes") != TASK117_REBUILD_TOTAL_BYTES
            or model_identity.get("source_task117_tree_sha256") != TASK117_MODEL_TREE_SHA256
            or model_identity.get("provenance_label") != provenance
        ):
            raise ValueError("rebuilt Task117 metadata identity or provenance label changed")
        expected_model_path = TASK117_REBUILD_MODEL_PATH
    else:
        if task86.get("model_path") != TASK117_MODEL_PATH:
            raise ValueError("Task160 Student/Teacher model path differs from the frozen Task117 artifact")
        if (
            model_identity.get("tree_sha256") != TASK117_MODEL_TREE_SHA256
            or model_identity.get("config_sha256") != TASK117_MODEL_CONFIG_SHA256
            or model_identity.get("provenance_label") != provenance
        ):
            raise ValueError("Task160 Task117 model identity or provenance label changed")
        expected_model_path = TASK117_MODEL_PATH
    if trainer.get("policy", {}).get("model", {}).get("path") != expected_model_path:
        raise ValueError("Task160 Trainer model path differs from the configured initialization")
    if not isinstance(task86.get("execution_commit"), str) or not re.fullmatch(
        r"[0-9a-f]{40}", task86["execution_commit"]
    ):
        raise ValueError("Task160 execution commit identity is malformed")

    ordered = task86.get("ordered_task_ids_by_update")
    if not isinstance(ordered, Mapping) or set(ordered) != {"1", "2", "3", "4", "5"}:
        raise ValueError("Task160 must contain exactly five frozen update schedules")
    for update in range(1, 6):
        task_ids = ordered[str(update)]
        if not isinstance(task_ids, list) or len(task_ids) != 4 or len(set(task_ids)) != 4:
            raise ValueError(f"Task160 update {update} must contain four unique frozen tasks")

    if len(task_rows) != 20:
        raise ValueError(f"Task160 requires 20 frozen TRAIN10 rows, found {len(task_rows)}")
    observed_by_update: dict[int, list[str]] = {update: [] for update in range(1, 6)}
    for row in task_rows:
        info = row.get("extra_info")
        if not isinstance(info, Mapping):
            raise ValueError("Task160 TRAIN row is missing extra_info")
        update = info.get("schedule_update")
        task_id = info.get("task_id")
        guideline = info.get("oracle_guideline")
        if type(update) is not int or update not in observed_by_update:
            raise ValueError("Task160 TRAIN row has an invalid frozen schedule_update")
        if not isinstance(task_id, str) or not task_id:
            raise ValueError("Task160 TRAIN row has no task identity")
        if not isinstance(guideline, str) or not guideline.strip():
            raise ValueError("Task160 TRAIN-only oracle guideline is missing")
        observed_by_update[update].append(task_id)
    for update in range(1, 6):
        if observed_by_update[update] != list(ordered[str(update)]):
            raise ValueError(f"Task160 TRAIN rows differ from frozen update {update} order")

    if list(data.get("train_data", [])) != [task86.get("training_parquet")]:
        raise ValueError("Task160 train_data does not point to the frozen TRAIN10 parquet")
    if data.get("val_data") != []:
        raise ValueError("Task160 training must not use DEV/evaluation data")

    expected_trainer = {
        "seed": 17,
        "epochs": 1,
        "train_batch_size": 4,
        "update_epochs_per_batch": 1,
        "policy_mini_batch_size": 4,
        "micro_train_batch_size_per_gpu": 1,
        "ckpt_interval": 1,
        "eval_before_train": False,
        "eval_interval": -1,
    }
    for key, expected in expected_trainer.items():
        if trainer.get(key) != expected:
            raise ValueError(f"Task160 trainer setting changed at {key}")
    if generator.get("n_samples_per_prompt") != 4 or generator.get("max_turns") != 8:
        raise ValueError("Task160 rollout multiplicity or Task86 turn horizon changed")
    if trainer.get("turn_credit", {}).get("condition") != "hierarchical":
        raise ValueError("Task160 must use the frozen C-group Hindsight condition")
    if (
        turn_credit.get("condition") != "hierarchical"
        or turn_credit.get("critic_max_trajectory_requests") != 80
        or budget.get("max_critic_trajectory_requests") != 80
    ):
        raise ValueError("Task160 Critic request ceiling must be 80 trajectories")
    if trainer.get("terminal_rlsd", {}).get("enabled") is not True:
        raise ValueError("Task160 must enable the production RLSD Actor path")
    if trainer.get("terminal_rlsd", {}).get("oracle_required") is not True:
        raise ValueError("Task160 must require the frozen TRAIN-only guideline channel")
    if trainer.get("terminal_rlsd", {}).get("lambda") != 0.5:
        raise ValueError("Task160 RLSD lambda differs from the frozen C-group setting")
    if trainer.get("terminal_rlsd", {}).get("reweight_clip_range") != 0.2:
        raise ValueError("Task160 RLSD clipping differs from the frozen C-group setting")
    if trainer.get("algorithm", {}).get("loss_reduction") != "token_mean":
        raise ValueError("Task160 must preserve the frozen token_mean Actor loss")
    if trainer.get("resume_mode") != "none" or trainer.get("resume_path") is not None:
        raise ValueError("Task160 must initialize independently from the frozen Task117 weights")
    if trainer.get("hf_save_interval") != 5:
        raise ValueError("Task160 must export the fifth-update HF model artifact")

    if runtime.get("max_optimizer_updates") != 5 or runtime.get("max_rollouts") != 80:
        raise ValueError("Task160 runtime limits differ from the frozen training budget")
    if runtime.get("gpu_ids") != list(range(8)):
        raise ValueError("Task160 must use the explicitly authorized eight-GPU allocation")
    for key in ("run_root", "ipc_parent", "tmp_parent", "ray_temp_dir", "apptainer_helper_root"):
        value = runtime.get(key)
        if not isinstance(value, str) or not value.startswith("/"):
            raise ValueError(f"Task160 runtime path is missing or not absolute: {key}")
    if is_rebuild_run and expected_run_id != TASK117_REBUILD_RUN_ID:
        if expected_run_id not in runtime["run_root"]:
            raise ValueError("versioned Task117 rebuild run_root must include its independent run_id")
    if runtime.get("ray_temp_dir") != f"{runtime['ipc_parent'].rstrip('/')}/ray":
        raise ValueError("Task160 Ray temporary directory differs from the short IPC root")
    if runtime.get("max_runtime_seconds", 0) < 60:
        raise ValueError("Task160 runtime timeout is missing")

    result_schema = (
        "TASK117_REBUILD_C_TRAINING_CONTRACT_CHECK_V1"
        if is_rebuild_run
        else {
            TASK160_RUN_ID: "TASK160_C_TRAINING_CONTRACT_CHECK_V1",
            TASK161_RUN_ID: "TASK161_C_TRAINING_CONTRACT_CHECK_V1",
            TASK162_RUN_ID: "TASK162_C_TRAINING_CONTRACT_CHECK_V1",
        }[expected_run_id]
    )
    return {
        "schema": result_schema,
        "status": "PASS",
        "run_id": expected_run_id,
        "updates": 5,
        "train_rows": len(task_rows),
        "rollouts": 80,
        "tasks_per_update": 4,
        "rollouts_per_task": 4,
        "student_generation_request_upper_bound": 640,
        "dev_data_used": False,
    }


def validate_task160_update_progress(
    *,
    global_step: int,
    max_updates: int,
    completed_optimizer_steps: int,
    attempted_optimizer_steps: int,
    training_microbatches: int,
    teacher_scored_training_microbatches: int,
    teacher_no_grad_forwards: int,
    teacher_real_forward_calls: int,
    teacher_dummy_forward_calls: int,
    microbatches_per_update: int,
) -> dict[str, int]:
    """Validate logical Teacher scoring batches separately from model calls.

    A v11 Teacher forward is chunked by TurnRecord, so one logical training
    microbatch may invoke the model many times. Distributed ranks may also
    issue dummy no-grad forwards to keep FSDP collectives aligned. The gate
    therefore checks completed scoring batches and independently reconciles
    observed real/dummy model calls with the no-grad forward hook.
    """
    if type(global_step) is not int or not 1 <= global_step <= max_updates:
        raise ValueError("Task160 global_step is outside the frozen update range")
    if completed_optimizer_steps != global_step or attempted_optimizer_steps != global_step:
        raise ValueError("Task160 optimizer-step count is missing, duplicated, or out of sequence")
    expected_microbatches = global_step * microbatches_per_update
    if training_microbatches != expected_microbatches:
        raise ValueError("Task160 training microbatch count differs from completed updates")
    if teacher_scored_training_microbatches != expected_microbatches:
        raise ValueError(
            "Task160 completed Teacher-scored microbatch count differs from training microbatches"
        )
    counters = {
        "teacher_no_grad_forwards": teacher_no_grad_forwards,
        "teacher_real_forward_calls": teacher_real_forward_calls,
        "teacher_dummy_forward_calls": teacher_dummy_forward_calls,
    }
    if any(type(value) is not int or value < 0 for value in counters.values()):
        raise ValueError("Task160 Teacher forward counters must be non-negative integers")
    if teacher_real_forward_calls < teacher_scored_training_microbatches:
        raise ValueError(
            "Task160 real Teacher forward calls are insufficient for completed scoring microbatches"
        )
    if teacher_no_grad_forwards != teacher_real_forward_calls + teacher_dummy_forward_calls:
        raise ValueError(
            "Task160 observed no-grad model calls differ from real plus distributed dummy Teacher calls"
        )
    return {
        "global_step": global_step,
        "completed_optimizer_steps": completed_optimizer_steps,
        "training_microbatches": training_microbatches,
        "teacher_scored_training_microbatches": teacher_scored_training_microbatches,
        "teacher_no_grad_forwards": teacher_no_grad_forwards,
        "teacher_real_forward_calls": teacher_real_forward_calls,
        "teacher_dummy_forward_calls": teacher_dummy_forward_calls,
    }


def validate_prior_update_persisted(
    *, event_root: str | Path, checkpoint_root: str | Path, run_id: str, execution_commit: str, rank: int, update: int
) -> None:
    """Require the previous rank-local gate and checkpoint before a later update."""
    if type(update) is not int or update <= 1:
        raise ValueError("Task160 prior-update validation is only valid before update 2 or later")
    gate_path = Path(event_root) / f"rank_{rank:02d}_update_{update - 1:02d}_gate.json"
    if not gate_path.is_file():
        raise RuntimeError("Task160 cannot continue before the prior update gate is durable")
    receipt = json.loads(gate_path.read_text(encoding="utf-8"))
    if (
        receipt.get("schema") != "task160_c_update_gate_receipt_v1"
        or receipt.get("run_id") != run_id
        or receipt.get("execution_commit") != execution_commit
        or receipt.get("rank") != rank
        or receipt.get("global_step") != update - 1
        or receipt.get("status") != "UPDATE_SIGNAL_PASS"
        or receipt.get("durable_before_next_update") is not True
    ):
        raise RuntimeError("Task160 prior-update gate identity or status is invalid")
    progress = receipt.get("progress")
    if not isinstance(progress, dict) or progress.get("completed_optimizer_steps") != update - 1:
        raise RuntimeError("Task160 prior-update gate progress is incomplete")
    checkpoint = Path(checkpoint_root) / f"global_step_{update - 1}"
    if not checkpoint.is_dir() or not any(path.is_file() for path in checkpoint.rglob("*")):
        raise RuntimeError("Task160 cannot continue before the prior optimizer checkpoint is durable")
