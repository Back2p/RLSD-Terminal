"""Task39 matched A/C training contracts.

This module is intentionally dependency-light so configuration and update
contracts can be checked without importing Ray, vLLM, CUDA, or model weights.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import json
import math
from pathlib import Path
from typing import Any


TASK39_BUDGET_SCHEMA = "task39_ac_training_budget_v1"
TASK39_CONTRACT_SCHEMA = "task39_matched_ac_contract_v1"
TASK39_RUN_IDS = {
    "A": "task39-a-grpo-seed17-three-updates",
    "C": "task39-c-hindsight-rlsd-seed17-three-updates",
}
TASK39_UPDATES = 3
TASK39_ROLLOUTS = 48
TASK39_ROLLOUTS_PER_UPDATE = 16
TASK39_TASKS_PER_UPDATE = 4
TASK39_ROLLOUTS_PER_PROMPT = 4
TASK39_MICROBATCHES_PER_UPDATE = 8
TASK39_R0_TREE_SHA256 = "56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e"
TASK39_R0_FILE_COUNT = 14
TASK39_R0_BYTES = 16_397_433_728
TASK39_R0_CONFIG_SHA256 = "434a5e1130330ca50d8f5bf89619f0931895b19039add18aa4f612bc6e596ca4"
TASK39_R0_INDEX_SHA256 = "e7e4bdc58d3302c97357f27979b270987dd620cf0cd9b1c130e3a51c9d64df95"
TASK39_R0_MANIFEST_SHA256 = "d724c0daa2a843e4a17e5ef3a41c55a04fc218b9448c47e9ab45463522b86ecd"
TASK39_R0_PATH = "/mnt/data/ywj/task36_r0_preservation_20261026/model"
TASK39_PARQUET_SOURCE_SHA256 = "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c"
TASK39_SCHEDULE_SOURCE_SHA256 = "85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94"
TASK39_UPDATE_TASKS = {
    "1": [
        "task_000000_86043975",
        "task_000000_1ae11682",
        "task_000000_7a8866ec",
        "task_000000_d4f2a584",
    ],
    "2": [
        "task_000000_7a8866ec",
        "task_000000_d4f2a584",
        "task_000000_15ad2bda",
        "task_000000_f4786414",
    ],
    "3": [
        "task_000000_15ad2bda",
        "task_000000_f4786414",
        "task_000000_4ad2b6d1",
        "task_000000_99eebca3",
    ],
}


def _sha256_file(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_task39_training_contract(
    config: Mapping[str, Any],
    task_rows: Sequence[Mapping[str, Any]],
    *,
    expected_run_id: str,
) -> dict[str, Any]:
    """Validate one immutable Task39 arm and its first-three-update rows."""
    task39 = config.get("task39")
    task86 = config.get("task86")
    trainer = config.get("trainer")
    generator = config.get("generator")
    data = config.get("data")
    turn_credit = config.get("turn_credit")
    if not all(isinstance(item, Mapping) for item in (task39, task86, trainer, generator, data, turn_credit)):
        raise ValueError("Task39 config is missing a required mapping")

    arm = task39.get("arm")
    if arm not in TASK39_RUN_IDS or expected_run_id != TASK39_RUN_IDS[arm]:
        raise ValueError("Task39 arm/run identity is not an authorized A or C identity")
    if task39.get("schema") != TASK39_CONTRACT_SCHEMA:
        raise ValueError("Task39 contract schema mismatch")
    budget = task86.get("training_budget")
    runtime = task86.get("training_runtime")
    if not isinstance(budget, Mapping) or not isinstance(runtime, Mapping):
        raise ValueError("Task39 requires frozen training_budget and training_runtime mappings")
    if budget.get("schema") != TASK39_BUDGET_SCHEMA:
        raise ValueError("Task39 training budget schema mismatch")
    if budget.get("run_id") != expected_run_id or runtime.get("run_id") != expected_run_id:
        raise ValueError("Task39 budget/runtime run identities differ")
    if task39.get("run_id") != expected_run_id or task39.get("arm") != arm:
        raise ValueError("Task39 top-level identity differs from its frozen budget")
    if task86.get("task39_arm") != arm:
        raise ValueError("Task39 Task86 process arm does not match the registered arm")

    expected_budget = {
        "expected_updates": TASK39_UPDATES,
        "max_optimizer_steps_per_policy_rank": TASK39_UPDATES,
        "expected_rollouts": TASK39_ROLLOUTS,
        "expected_rollouts_per_update": TASK39_ROLLOUTS_PER_UPDATE,
        "expected_tasks_per_update": TASK39_TASKS_PER_UPDATE,
        "rollouts_per_prompt": TASK39_ROLLOUTS_PER_PROMPT,
        "expected_gradient_accumulation_steps_per_update": TASK39_MICROBATCHES_PER_UPDATE,
        "max_student_generation_requests": 384,
        "max_critic_trajectory_requests": TASK39_ROLLOUTS if arm == "C" else 0,
    }
    for key, expected in expected_budget.items():
        if budget.get(key) != expected:
            raise ValueError(f"Task39 frozen budget mismatch at {key}: expected {expected}")
    if runtime.get("max_optimizer_updates") != TASK39_UPDATES or runtime.get("max_rollouts") != TASK39_ROLLOUTS:
        raise ValueError("Task39 runtime caps differ from the three-update, 48-rollout protocol")
    if runtime.get("gpu_ids") != list(range(8)):
        raise ValueError("Task39 requires the explicitly authorized eight-GPU allocation")

    path_token = task39.get("runtime_path_token")
    if not isinstance(path_token, str) or not path_token or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789" for ch in path_token):
        raise ValueError("Task39 short runtime path token is missing or unsafe")
    for key in ("run_root", "ipc_parent", "tmp_parent", "ray_temp_dir"):
        value = runtime.get(key)
        if not isinstance(value, str) or not value:
            raise ValueError(f"Task39 runtime path is missing: {key}")
        token_required = expected_run_id if key == "run_root" else path_token
        if token_required not in value:
            raise ValueError(f"Task39 runtime path must be independent and contain its identity token: {key}")
    if runtime.get("ray_temp_dir") != f"{runtime['ipc_parent'].rstrip('/')}/ray":
        raise ValueError("Task39 Ray temporary path differs from its short IPC parent")

    model_identity = task86.get("model_identity")
    if not isinstance(model_identity, Mapping):
        raise ValueError("Task39 R0 identity is missing")
    if (
        task86.get("model_path") != TASK39_R0_PATH
        or trainer.get("policy", {}).get("model", {}).get("path") != TASK39_R0_PATH
        or model_identity.get("tree_sha256") != TASK39_R0_TREE_SHA256
        or model_identity.get("file_count") != TASK39_R0_FILE_COUNT
        or model_identity.get("bytes") != TASK39_R0_BYTES
        or model_identity.get("config_sha256") != TASK39_R0_CONFIG_SHA256
        or model_identity.get("index_sha256") != TASK39_R0_INDEX_SHA256
        or model_identity.get("identity_schema") != "task39_preserved_r0_manifest_v1"
        or model_identity.get("r0_manifest_sha256") != TASK39_R0_MANIFEST_SHA256
        or model_identity.get("provenance_label")
        != "Task36 preserved M0+Task115 adapter post-hoc candidate; historical expanded-SFT identity unproven"
    ):
        raise ValueError("Task39 initialization differs from the preserved Task36 R0")

    if task86.get("training_parquet_sha256") != task39.get("derived_parquet_sha256"):
        raise ValueError("Task39 training Parquet identity differs from its derived schedule manifest")
    if task86.get("source_training_parquet_sha256") != TASK39_PARQUET_SOURCE_SHA256:
        raise ValueError("Task39 source TRAIN10 Parquet identity changed")
    if task86.get("source_schedule_manifest_sha256") != TASK39_SCHEDULE_SOURCE_SHA256:
        raise ValueError("Task39 source Task86 schedule identity changed")
    if task86.get("turn_representation_schema") != "task86_sampled_turn_v1":
        raise ValueError("Task39 must use the shared sampled-turn representation")
    if task86.get("token_text_binding_schema") != "task162_vllm_completion_text_token_pair_v1":
        raise ValueError("Task39 requires the Task162 exact sampled token/text binding")
    if task86.get("ordered_task_ids_by_update") != TASK39_UPDATE_TASKS:
        raise ValueError("Task39 update groups are not the frozen first three Task86 groups")
    if task86.get("expected_updates") != TASK39_UPDATES or task86.get("expected_rollouts_per_arm") != TASK39_ROLLOUTS:
        raise ValueError("Task39 top-level Task86 budget differs from the frozen protocol")

    if len(task_rows) != 12:
        raise ValueError(f"Task39 requires exactly 12 prompt rows for 48 rollouts, found {len(task_rows)}")
    observed: dict[str, list[str]] = {str(update): [] for update in range(1, TASK39_UPDATES + 1)}
    for row in task_rows:
        extra = row.get("extra_info")
        if not isinstance(extra, Mapping):
            raise ValueError("Task39 TRAIN row is missing extra_info")
        update = extra.get("schedule_update")
        task_id = extra.get("task_id")
        if type(update) is not int or str(update) not in observed:
            raise ValueError("Task39 TRAIN row is outside the frozen first three update groups")
        if not isinstance(task_id, str) or not task_id:
            raise ValueError("Task39 TRAIN row is missing task identity")
        if not isinstance(extra.get("oracle_guideline"), str) or not extra["oracle_guideline"].strip():
            raise ValueError("Task39 frozen TRAIN-only guideline is missing")
        observed[str(update)].append(task_id)
        if "n_samples" in row and row.get("n_samples") != TASK39_ROLLOUTS_PER_PROMPT:
            raise ValueError("Task39 Parquet prompt row changed its frozen four-rollout multiplicity")
    if observed != TASK39_UPDATE_TASKS:
        raise ValueError("Task39 Parquet rows differ from the frozen first-three-update schedule")
    if list(data.get("train_data", [])) != [task86.get("training_parquet")] or data.get("val_data") != []:
        raise ValueError("Task39 must use only the frozen TRAIN10-derived Parquet")

    expected_trainer = {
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
    }
    for key, expected in expected_trainer.items():
        if trainer.get(key) != expected:
            raise ValueError(f"Task39 trainer setting changed at {key}")
    if trainer.get("algorithm", {}).get("loss_reduction") != "token_mean":
        raise ValueError("Task39 Actor loss reduction must remain token_mean")
    if trainer.get("algorithm", {}).get("advantage_estimator") != "grpo":
        raise ValueError("Task39 must preserve GRPO Episode-group normalization in both arms")
    if generator.get("n_samples_per_prompt") != 4 or generator.get("max_turns") != 8:
        raise ValueError("Task39 rollout multiplicity or H8 horizon changed")
    if generator.get("sampling_params", {}).get("max_generate_length") != 4096:
        raise ValueError("Task39 Student output budget differs from the frozen 4096-token cap")

    expected_condition = "baseline" if arm == "A" else "hierarchical"
    expected_rlsd = arm == "C"
    if (
        turn_credit.get("condition") != expected_condition
        or trainer.get("turn_credit", {}).get("condition") != expected_condition
        or trainer.get("terminal_rlsd", {}).get("enabled") is not expected_rlsd
    ):
        raise ValueError("Task39 method selector differs from the registered A/C arm")
    if expected_rlsd:
        if (
            trainer.get("terminal_rlsd", {}).get("oracle_required") is not True
            or trainer.get("terminal_rlsd", {}).get("lambda") != 0.5
            or trainer.get("terminal_rlsd", {}).get("reweight_clip_range") != 0.2
            or turn_credit.get("critic_max_output_tokens") != 1024
            or turn_credit.get("max_critic_invalid_ratio") != 0.05
        ):
            raise ValueError("Task39 C Hindsight/RLSD contract changed")
    else:
        if trainer.get("terminal_rlsd", {}).get("oracle_required") is not False:
            raise ValueError("Task39 A must not enable the Teacher-only oracle channel")
    if not isinstance(task86.get("execution_commit"), str) or len(task86["execution_commit"]) != 40:
        raise ValueError("Task39 execution commit must be a full Git SHA")
    if not isinstance(task39.get("environment_manifest_sha256"), str) or len(task39["environment_manifest_sha256"]) != 64:
        raise ValueError("Task39 new environment manifest SHA is missing")
    if not isinstance(task39.get("schedule_manifest_sha256"), str) or len(task39["schedule_manifest_sha256"]) != 64:
        raise ValueError("Task39 derived schedule manifest SHA is missing")

    return {
        "schema": "TASK39_MATCHED_AC_TRAINING_CONTRACT_CHECK_V1",
        "status": "PASS",
        "run_id": expected_run_id,
        "arm": arm,
        "updates": TASK39_UPDATES,
        "prompt_rows": len(task_rows),
        "rollouts": TASK39_ROLLOUTS,
        "tasks_per_update": TASK39_TASKS_PER_UPDATE,
        "rollouts_per_task": TASK39_ROLLOUTS_PER_PROMPT,
        "dev_data_used": False,
        "teacher_enabled": expected_rlsd,
    }


def validate_task39_pre_update_signal(
    arm: str,
    metadata: Sequence[Mapping[str, Any]],
    diagnostics: Mapping[str, Any],
    *,
    expected_rollouts: int = TASK39_ROLLOUTS_PER_UPDATE,
) -> dict[str, Any]:
    """Validate rollout/credit contracts without outcome-dependent early stopping.

    A zero-variance reward batch is a real experimental observation, not an
    execution error. The fixed A/C protocol must consume the same scheduled
    updates; report zero Episode signal explicitly and let the frozen Actor
    objective run without inventing advantages or credit changes.
    """
    if arm not in TASK39_RUN_IDS:
        raise ValueError("unknown Task39 arm")
    if len(metadata) != expected_rollouts:
        raise ValueError(f"Task39 update requires {expected_rollouts} completed rollouts")
    if type(diagnostics.get("all_advantages_zero")) is not bool:
        raise ValueError("Task39 must record whether Episode-level GRPO advantages are all zero")
    all_zero = diagnostics["all_advantages_zero"]
    if diagnostics.get("action_span_ownership_pass") is not True:
        raise RuntimeError("Task39 Action Loss Mask does not own the sampled Action spans")
    changed_fraction = diagnostics.get("changed_action_token_fraction", 0.0)
    if (
        isinstance(changed_fraction, bool)
        or not isinstance(changed_fraction, (int, float))
        or not math.isfinite(float(changed_fraction))
        or not 0.0 <= float(changed_fraction) <= 1.0
    ):
        raise ValueError("Task39 changed Action-token fraction must be a finite value in [0, 1]")
    if arm == "C":
        if diagnostics.get("teacher_target_ids_equal_student") is not True:
            raise RuntimeError("Task39 C Teacher targets are not bound to the raw Student Action IDs")
        if int(diagnostics.get("critic_fallback_count", -1)) != 0:
            raise RuntimeError("Task39 C Critic fallback prevents a valid Hindsight update")
        if float(diagnostics.get("critic_invalid_ratio", 1.0)) > 0.05:
            raise RuntimeError("Task39 C Critic invalid ratio exceeds the frozen 5% ceiling")
        if not all_zero and float(changed_fraction) <= 0.0:
            raise RuntimeError("Task39 C Hindsight produced no changed Action-token credit")
        for index, row in enumerate(metadata):
            turns = row.get("turns")
            records = row.get("critic_records")
            if row.get("critic_valid") is not True or not isinstance(turns, list) or not isinstance(records, list):
                raise RuntimeError(f"Task39 C Critic result {index} is invalid or fell back")
            if len(turns) != len(records) or not turns:
                raise RuntimeError(f"Task39 C Critic result {index} does not cover all turns")
            for turn_index, record in enumerate(records):
                score = record.get("credit_score") if isinstance(record, Mapping) else None
                if (
                    not isinstance(record, Mapping)
                    or record.get("turn_index") != turn_index
                    or isinstance(score, bool)
                    or not isinstance(score, (int, float))
                    or not math.isfinite(float(score))
                ):
                    raise RuntimeError(f"Task39 C Critic result {index} has an invalid indexed numeric score")
    return {
        "status": (
            "TASK39_ZERO_EPISODE_ADVANTAGE_OBSERVED"
            if all_zero
            else "TASK39_PRE_UPDATE_SIGNAL_PASS"
        ),
        "arm": arm,
        "rollout_count": len(metadata),
        "all_advantages_zero": all_zero,
        "action_span_ownership_pass": True,
        "critic_fallback_count": int(diagnostics.get("critic_fallback_count", 0)),
        "changed_action_token_fraction": float(changed_fraction),
    }


def validate_task39_update_progress(
    *,
    arm: str,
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
) -> dict[str, int | str]:
    if arm not in TASK39_RUN_IDS:
        raise ValueError("unknown Task39 arm")
    if (
        type(global_step) is not int
        or type(max_updates) is not int
        or max_updates != TASK39_UPDATES
        or not 1 <= global_step <= max_updates
    ):
        raise ValueError("Task39 global update is outside the frozen three-update range")
    if microbatches_per_update != TASK39_MICROBATCHES_PER_UPDATE:
        raise ValueError("Task39 gradient-accumulation/microbatch contract changed")
    if completed_optimizer_steps != global_step or attempted_optimizer_steps != global_step:
        raise ValueError("Task39 optimizer-step count is missing, duplicated, or out of sequence")
    expected_microbatches = global_step * microbatches_per_update
    if training_microbatches != expected_microbatches:
        raise ValueError("Task39 training-microbatch count differs from completed updates")
    values = (teacher_scored_training_microbatches, teacher_no_grad_forwards, teacher_real_forward_calls, teacher_dummy_forward_calls)
    if any(type(value) is not int or value < 0 for value in values):
        raise ValueError("Task39 Teacher counters must be non-negative integers")
    if arm == "A":
        if any(values):
            raise ValueError("Task39 ordinary GRPO A arm unexpectedly invoked the Teacher")
    else:
        if teacher_scored_training_microbatches != expected_microbatches:
            raise ValueError("Task39 C Teacher-scored microbatches differ from the training count")
        if teacher_real_forward_calls < teacher_scored_training_microbatches:
            raise ValueError("Task39 C real Teacher forwards are insufficient")
        if teacher_no_grad_forwards != teacher_real_forward_calls + teacher_dummy_forward_calls:
            raise ValueError("Task39 C Teacher real/dummy calls do not reconcile with observed no-grad forwards")
    return {
        "arm": arm,
        "global_step": global_step,
        "completed_optimizer_steps": completed_optimizer_steps,
        "training_microbatches": training_microbatches,
        "teacher_scored_training_microbatches": teacher_scored_training_microbatches,
        "teacher_no_grad_forwards": teacher_no_grad_forwards,
        "teacher_real_forward_calls": teacher_real_forward_calls,
        "teacher_dummy_forward_calls": teacher_dummy_forward_calls,
    }


def validate_task39_post_update_signal(
    arm: str, train_status: Mapping[str, Any]
) -> dict[str, float]:
    """Validate the common Actor update receipt; C adds the RLSD receipt upstream."""
    if arm not in TASK39_RUN_IDS:
        raise ValueError("unknown Task39 arm")
    update_steps = train_status.get("policy_update_steps")
    if isinstance(update_steps, bool) or not isinstance(update_steps, (int, float)) or abs(float(update_steps) - 1.0) > 1e-8:
        raise ValueError("Task39 production Worker did not report exactly one Policy update")
    action_count = train_status.get("task86/action_token_count")
    if isinstance(action_count, bool) or not isinstance(action_count, (int, float)) or float(action_count) <= 0:
        raise ValueError("Task39 production Worker reported no Actor Action tokens")
    action_targets_only = train_status.get("task86/action_targets_only")
    if isinstance(action_targets_only, bool) or action_targets_only not in (1, 1.0):
        raise ValueError("Task39 production Worker did not attest action-only Actor targets")
    loss = train_status.get("policy_loss")
    if isinstance(loss, bool) or not isinstance(loss, (int, float)) or not math.isfinite(float(loss)):
        raise ValueError("Task39 production Worker policy loss is missing or non-finite")
    return {
        "policy_update_steps": float(update_steps),
        "action_token_count": float(action_count),
        "action_targets_only": 1.0,
        "policy_loss": float(loss),
    }


def validate_task39_update_gate_receipt(
    receipt: Mapping[str, Any], *, run_id: str, execution_commit: str, rank: int, update: int
) -> None:
    """Validate the post-update gate receipt; checkpoint durability is separate."""
    if (
        receipt.get("schema") != "task39_ac_update_gate_v1"
        or receipt.get("run_id") != run_id
        or receipt.get("execution_commit") != execution_commit
        or receipt.get("rank") != rank
        or receipt.get("global_step") != update
        or receipt.get("status") != "UPDATE_SIGNAL_PASS"
        or receipt.get("gate_receipt_fsynced") is not True
    ):
        raise RuntimeError("Task39 prior-update receipt identity or status is invalid")


def validate_task39_prior_update_persisted(
    *, event_root: str | Path, checkpoint_root: str | Path, run_id: str, execution_commit: str, rank: int, update: int,
) -> None:
    if type(update) is not int or update <= 1:
        raise ValueError("Task39 prior-update validation is only valid before update 2 or later")
    gate_path = Path(event_root) / f"rank_{rank:02d}_update_{update - 1:02d}_gate.json"
    if not gate_path.is_file():
        raise RuntimeError("Task39 cannot continue before the prior update gate is durable")
    receipt = json.loads(gate_path.read_text(encoding="utf-8"))
    validate_task39_update_gate_receipt(
        receipt,
        run_id=run_id,
        execution_commit=execution_commit,
        rank=rank,
        update=update - 1,
    )
    checkpoint = Path(checkpoint_root) / f"global_step_{update - 1}"
    if not checkpoint.is_dir() or not any(path.is_file() for path in checkpoint.rglob("*")):
        raise RuntimeError("Task39 cannot continue before the previous optimizer checkpoint is durable")


def assert_task39_matched_arm_configs(
    config_a: Mapping[str, Any], config_c: Mapping[str, Any]
) -> dict[str, Any]:
    """Require A/C to differ only in run identity/paths and registered method switches."""
    import copy

    a = copy.deepcopy(dict(config_a))
    c = copy.deepcopy(dict(config_c))

    permitted_fields = {
        ("task39", "arm"),
        ("task39", "run_id"),
        ("task39", "runtime_path_token"),
        ("task86", "task39_arm"),
        ("task86", "training_budget", "run_id"),
        ("task86", "training_budget", "max_critic_trajectory_requests"),
        ("task86", "training_runtime", "run_id"),
        ("task86", "training_runtime", "run_root"),
        ("task86", "training_runtime", "ipc_parent"),
        ("task86", "training_runtime", "tmp_parent"),
        ("task86", "training_runtime", "ray_temp_dir"),
        ("trainer", "run_name"),
        ("trainer", "turn_credit", "condition"),
        ("trainer", "terminal_rlsd", "enabled"),
        ("trainer", "terminal_rlsd", "oracle_required"),
        ("turn_credit", "condition"),
        ("turn_credit", "critic_max_trajectory_requests"),
    }

    def scrub(value: Any, key_path: tuple[str, ...] = ()) -> Any:
        if isinstance(value, dict):
            return {
                key: scrub(item, (*key_path, str(key)))
                for key, item in value.items()
                if key_path + (str(key),) not in permitted_fields
            }
        if isinstance(value, list):
            return [scrub(item, key_path) for item in value]
        if isinstance(value, str) and "/runs/" in value:
            return value.split("/runs/", 1)[0] + "/runs/<ARM_RUN_ROOT>" + value.split("/runs/", 1)[1].split("/", 1)[-1]
        return value

    a_scrubbed = scrub(a)
    c_scrubbed = scrub(c)
    if a_scrubbed != c_scrubbed:
        raise ValueError("Task39 A/C configs differ outside the registered method and isolated run identity")
    return {
        "schema": "TASK39_MATCHED_ARM_DIFF_CHECK_V1",
        "status": "PASS",
        "permitted_method_difference": [
            "A uses Episode GRPO baseline without Critic/Teacher",
            "C uses Hindsight Turn Credit and RLSD Teacher weighting",
        ],
        "shared_initialization_and_schedule": True,
    }
