"""Fail-closed contracts used only by the Task159-P2 one-update smoke.

This module is deliberately dependency-light so the action-mask, IPC-path and
update-budget contracts can be tested before importing Ray, vLLM or torch.
"""

from __future__ import annotations

import hashlib
import json
import os
import math
from pathlib import Path
from typing import Any, Mapping, Sequence


SMOKE_SCHEMA = "task159_p2_c_hierarchical_update1_v1"
SMOKE_RUN_ID = "task159-p2-c-smoke-seed17-update01"
P2R_E1_SMOKE_SCHEMA = "task159_p2r_e1_c_hierarchical_update1_v1"
P2R_E1_SMOKE_RUN_ID = "task159-p2r-e1-c-smoke-seed17-update01"
MAX_UNIX_SOCKET_PATH_BYTES = 100
TASK86_FIRST_UPDATE_TASK_IDS = (
    "task_000000_86043975",
    "task_000000_1ae11682",
    "task_000000_7a8866ec",
    "task_000000_d4f2a584",
)


def _flat_ids(values: Any) -> list[int]:
    if hasattr(values, "detach"):
        values = values.detach().cpu().tolist()
    elif hasattr(values, "tolist"):
        values = values.tolist()
    if not isinstance(values, (list, tuple)):
        raise TypeError("tokenizer output must be a token sequence")
    if len(values) == 1 and isinstance(values[0], (list, tuple)):
        values = values[0]
    if any(isinstance(value, (list, tuple)) for value in values):
        raise ValueError("tokenizer returned more than one sequence for a single rollout")
    return [int(value) for value in values]


def _mask_runs(mask: Sequence[int]) -> list[tuple[int, int]]:
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for index, value in enumerate([*mask, 0]):
        if value == 1 and start is None:
            start = index
        elif value == 0 and start is not None:
            runs.append((start, index))
            start = None
    return runs


def token_ids_sha256(token_ids: Sequence[int]) -> str:
    """Hash the exact ordered sampled token IDs using a canonical JSON encoding."""
    values = []
    for value in token_ids:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError("sampled token IDs must be integers, not booleans or coercible values")
        values.append(value)
    encoded = json.dumps(values, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


def encode_task86_action_response(
    tokenizer: Any,
    response_messages: Sequence[Mapping[str, Any]],
    *,
    custom_chat_template: str | None,
    use_conversation_multi_turn: bool,
    actual_response_ids: Sequence[int],
    sampled_action_token_ids: Sequence[Sequence[int]],
    expected_action_message_count: int,
    max_response_tokens: int,
) -> tuple[list[int], list[int]]:
    """Return the exact sampled suffix and assistant-only action mask.

    Task86 must use the frozen, generation-aware Qwen3 chat template in
    multi-turn mode. Re-tokenizing must reproduce the actual input suffix
    exactly; otherwise mask-to-token alignment is unproven and the rollout is
    rejected instead of falling back to an all-ones mask.
    """
    if not custom_chat_template or "{% generation" not in custom_chat_template:
        raise ValueError("Task86 requires the frozen generation-aware Qwen3 chat template")
    if use_conversation_multi_turn is not True:
        raise ValueError("Task86 requires conversation multi-turn generation for assistant masks")
    if not isinstance(response_messages, (list, tuple)) or not response_messages:
        raise ValueError("Task86 response messages must be a non-empty sequence")
    if type(expected_action_message_count) is not int or expected_action_message_count < 1:
        raise ValueError("Task86 requires a positive environment action count")
    if type(max_response_tokens) is not int or max_response_tokens < 1:
        raise ValueError("max_response_tokens must be a positive integer")

    roles = [message.get("role") for message in response_messages]
    if any(role not in ("assistant", "user", "system") for role in roles):
        raise ValueError("Task86 response contains an unreviewed chat role")
    assistant_count = sum(role == "assistant" for role in roles)
    if assistant_count != expected_action_message_count:
        raise ValueError(
            "Task86 assistant-message count differs from environment action count: "
            f"{assistant_count} != {expected_action_message_count}"
        )

    encoded = tokenizer.apply_chat_template(
        list(response_messages),
        chat_template=custom_chat_template,
        add_generation_prompt=False,
        return_dict=True,
        return_assistant_tokens_mask=True,
        tokenize=True,
    )
    if not isinstance(encoded, Mapping) or "input_ids" not in encoded or "assistant_masks" not in encoded:
        raise ValueError("Task86 tokenizer omitted input_ids or assistant_masks")
    response_ids = _flat_ids(encoded["input_ids"])
    raw_mask = _flat_ids(encoded["assistant_masks"])
    observed_ids = [int(value) for value in actual_response_ids]
    if response_ids != observed_ids:
        raise ValueError("Task86 retokenized response IDs differ from the actual generation suffix")
    if len(response_ids) != len(raw_mask):
        raise ValueError("Task86 assistant mask length differs from response token length")
    if any(value not in (0, 1) for value in raw_mask):
        raise ValueError("Task86 assistant mask contains a value other than 0 or 1")
    if not any(raw_mask):
        raise ValueError("Task86 assistant mask is empty; refusing the all-zero training mask")
    if len(_mask_runs(raw_mask)) != assistant_count:
        raise ValueError("Task86 assistant mask spans do not match the action-message count")
    if not any(value == 0 for value in raw_mask):
        raise ValueError("Task86 mask contains no non-action context tokens; role separation is unverified")

    action_runs = _mask_runs(raw_mask)
    if len(sampled_action_token_ids) != len(action_runs):
        raise ValueError("Task86 sampled-token response count differs from assistant action span count")
    loss_mask = list(raw_mask)
    for turn_index, ((start, end), sampled_ids) in enumerate(zip(action_runs, sampled_action_token_ids)):
        if not isinstance(sampled_ids, (list, tuple)) or not sampled_ids:
            raise ValueError(f"Task86 sampled token IDs are missing for action turn {turn_index}")
        normalized_sampled = []
        for value in sampled_ids:
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"Task86 sampled token IDs are invalid for action turn {turn_index}")
            normalized_sampled.append(value)
        observed_span = response_ids[start:end]
        if observed_span == normalized_sampled:
            continue

        # The frozen Task86 Qwen3 template places the structural assistant
        # terminator inside its `{% generation %}` block. In multi-turn
        # rollouts, however, SkyRL/vLLM stops on `</command>` or `</action>`;
        # the tokenizer adds `<|im_end|>` while rebuilding chat history. Keep
        # the full response IDs for context reconstruction, but do not train
        # on that template-added token. Accept only this exact one-token
        # suffix, after verifying its frozen tokenizer identity.
        if len(observed_span) == len(normalized_sampled) + 1 and observed_span[:-1] == normalized_sampled:
            convert_to_id = getattr(tokenizer, "convert_tokens_to_ids", None)
            convert_to_token = getattr(tokenizer, "convert_ids_to_tokens", None)
            terminator_id = convert_to_id("<|im_end|>") if callable(convert_to_id) else None
            eos_token_id = getattr(tokenizer, "eos_token_id", None)
            if (
                type(terminator_id) is not int
                or type(eos_token_id) is not int
                or terminator_id != eos_token_id
                or observed_span[-1] != terminator_id
                or not callable(convert_to_token)
                or convert_to_token(terminator_id) != "<|im_end|>"
            ):
                raise ValueError(
                    "Task86 assistant span has an extra token that is not the verified template-added <|im_end|>"
                )
            loss_mask[end - 1] = 0
            continue

        if observed_span != normalized_sampled:
            raise ValueError(
                "Task86 assistant action span differs from the original sampled vLLM token IDs "
                f"at turn {turn_index}"
            )

    if any(end > max_response_tokens for _, end in action_runs):
        raise ValueError("Task86 truncation would alter the sampled multi-turn action target")
    response_ids = response_ids[:max_response_tokens]
    loss_mask = loss_mask[:max_response_tokens]
    if not any(loss_mask):
        raise ValueError("Task86 truncation removed every assistant action token")
    return response_ids, loss_mask


def validate_short_ipc_plan(parent: str | os.PathLike[str]) -> dict[str, Any]:
    """Validate worst-case Ray/vLLM IPC names without creating directories."""
    root = Path(parent)
    if not root.is_absolute():
        raise ValueError("Task159 IPC parent must be absolute")
    session = "session_9999-12-31_23-59-59_999999_9999999999"
    ray_socket = root / "ray" / session / "sockets" / "plasma_store"
    vllm_ipc = f"ipc://{root}/{'f' * 36}"
    ray_bytes = len(os.fsencode(str(ray_socket)))
    vllm_bytes = len(os.fsencode(vllm_ipc))
    if max(ray_bytes, vllm_bytes) > MAX_UNIX_SOCKET_PATH_BYTES:
        raise ValueError(
            f"Task159 Ray/vLLM IPC path exceeds {MAX_UNIX_SOCKET_PATH_BYTES} bytes: "
            f"ray={ray_bytes}, vllm={vllm_bytes}"
        )
    return {
        "parent": str(root),
        "ray_temp_dir": str(root / "ray"),
        "ray_socket_worst_case_bytes": ray_bytes,
        "vllm_ipc_worst_case_bytes": vllm_bytes,
        "max_path_bytes": MAX_UNIX_SOCKET_PATH_BYTES,
    }


def audit_private_runtime_directory(path: str | os.PathLike[str], *, uid: int | None = None) -> dict[str, Any]:
    """Require an existing non-symlink directory owned by this user, mode 0700."""
    target = Path(path)
    if target.is_symlink() or not target.is_absolute() or not target.is_dir():
        raise ValueError(f"expected an existing absolute real directory: {target}")
    stat_result = target.stat(follow_symlinks=False)
    expected_uid = os.getuid() if uid is None else uid
    mode = stat_result.st_mode & 0o777
    if stat_result.st_uid != expected_uid or mode != 0o700:
        raise ValueError(
            f"runtime directory must be owned by uid {expected_uid} with mode 0700: "
            f"uid={stat_result.st_uid}, mode={mode:04o}"
        )
    return {"path": str(target.resolve(strict=True)), "uid": stat_result.st_uid, "mode": f"{mode:04o}"}


def build_task86_smoke_worker_env(
    *,
    base_env: Mapping[str, str],
    pythonpath_roots: Sequence[str | os.PathLike[str]],
    helper_root: str | os.PathLike[str],
    ipc_parent: str | os.PathLike[str],
    tmp_parent: str | os.PathLike[str],
    run_root: str | os.PathLike[str],
    gpu_ids: Sequence[int] = tuple(range(8)),
) -> dict[str, str]:
    """Build the explicit Task86 driver/Ray-worker environment for P2 only."""
    forbidden = sorted(key for key in base_env if key.startswith("APPTAINERENV_"))
    if forbidden:
        raise ValueError(f"ambient APPTAINERENV_* variables are forbidden: {forbidden}")
    stale = sorted(key for key in ("RAY_ADDRESS", "RAY_REDIS_ADDRESS", "RAY_JOB_ID") if base_env.get(key))
    if stale:
        raise ValueError(f"refusing to attach to an ambient Ray job: {stale}")
    if not gpu_ids or len(set(gpu_ids)) != len(gpu_ids) or any(type(gpu) is not int or gpu < 0 for gpu in gpu_ids):
        raise ValueError("GPU IDs must be a non-empty unique sequence of non-negative integers")

    roots = [Path(value) for value in pythonpath_roots]
    if not roots or any(not root.is_absolute() for root in roots) or len(roots) != len(set(roots)):
        raise ValueError("Task86 PYTHONPATH roots must be unique absolute paths")
    helper = Path(helper_root)
    if not helper.is_absolute():
        raise ValueError("Apptainer helper root must be absolute")
    run = Path(run_root)
    ipc = Path(ipc_parent)
    tmp = Path(tmp_parent)
    if not all(item.is_absolute() for item in (run, ipc, tmp)):
        raise ValueError("Task159 run, IPC and multiprocessing roots must be absolute")
    ipc_audit = validate_short_ipc_plan(ipc)

    path_entries = [
        helper / "bin",
        helper / "utils/bin",
        Path("/usr/bin"),
        Path("/bin"),
        *[Path(entry) for entry in str(base_env.get("PATH", "")).split(os.pathsep) if entry],
    ]
    path_value = os.pathsep.join(dict.fromkeys(str(item) for item in path_entries))
    ld_entries = [helper / "utils/lib", *[Path(entry) for entry in str(base_env.get("LD_LIBRARY_PATH", "")).split(os.pathsep) if entry]]
    ld_value = os.pathsep.join(dict.fromkeys(str(item) for item in ld_entries))
    py_path = os.pathsep.join(str(root) for root in roots)
    cache = run / "cache"
    env = {
        "PATH": path_value,
        "LD_LIBRARY_PATH": ld_value,
        "PYTHONPATH": py_path,
        "PYTHONUNBUFFERED": "1",
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_HUB_OFFLINE": "1",
        "HOME": str(run / "home"),
        "TMPDIR": str(tmp),
        "TEMP": str(tmp),
        "TMP": str(tmp),
        "XDG_CACHE_HOME": str(cache),
        "HF_HOME": str(cache / "huggingface"),
        "HF_HUB_CACHE": str(cache / "huggingface/hub"),
        "TRANSFORMERS_CACHE": str(cache / "huggingface/transformers"),
        "TORCH_HOME": str(cache / "torch"),
        "CUDA_CACHE_PATH": str(cache / "cuda"),
        "TORCH_EXTENSIONS_DIR": str(cache / "torch_extensions"),
        "TRITON_CACHE_DIR": str(cache / "triton"),
        "VLLM_CACHE_ROOT": str(cache / "vllm"),
        "APPTAINER_CACHEDIR": str(cache / "apptainer"),
        "APPTAINER_TMPDIR": str(cache / "apptainer_tmp"),
        "RAY_TMPDIR": str(ipc),
        "VLLM_RPC_BASE_PATH": str(ipc),
        "VLLM_USE_V1": "1",
        "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
        "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
        "VLLM_USE_RAY_SPMD_WORKER": "1",
        "VLLM_USE_RAY_COMPILED_DAG": "0",
        "VLLM_RAY_PER_WORKER_GPUS": "1",
    }
    if env["RAY_TMPDIR"] != env["VLLM_RPC_BASE_PATH"]:
        raise AssertionError("Ray and vLLM IPC roots must be identical")
    return env


def validate_single_update_budget(
    config: Mapping[str, Any],
    task_rows: Sequence[Mapping[str, Any]],
    *,
    expected_run_id: str = SMOKE_RUN_ID,
) -> dict[str, Any]:
    """Prove the resolved C smoke is exactly one Task86 update before launch."""
    task86 = config.get("task86")
    trainer = config.get("trainer")
    generator = config.get("generator")
    if not all(isinstance(value, Mapping) for value in (task86, trainer, generator)):
        raise ValueError("smoke config is missing task86/trainer/generator mappings")
    budget = task86.get("smoke_budget")
    expected_schema = {
        SMOKE_RUN_ID: SMOKE_SCHEMA,
        P2R_E1_SMOKE_RUN_ID: P2R_E1_SMOKE_SCHEMA,
    }.get(expected_run_id)
    if expected_schema is None:
        raise ValueError("smoke run identity is not registered in the frozen Task159 smoke contract")
    if not isinstance(budget, Mapping):
        raise ValueError("resolved config is not the matching versioned Task159 smoke config")
    if budget.get("run_id") != expected_run_id:
        raise ValueError("smoke run identity differs from the selected frozen profile")
    if budget.get("schema") != expected_schema:
        raise ValueError("resolved config is not the matching versioned Task159 smoke config")
    if task86.get("turn_representation_schema") != "task86_sampled_turn_v1":
        raise ValueError("Task86 smoke must use the frozen sampled-turn representation")
    runtime = task86.get("smoke_runtime")
    if not isinstance(runtime, Mapping) or runtime.get("run_id") != expected_run_id:
        raise ValueError("smoke runtime identity does not match the selected frozen profile")

    if len(task_rows) != 4:
        raise ValueError(f"single-update smoke requires exactly four frozen prompt rows, found {len(task_rows)}")
    rows = []
    for row in task_rows:
        info = row.get("extra_info")
        if not isinstance(info, Mapping) or type(info.get("schedule_update")) is not int:
            raise ValueError("smoke parquet row is missing a typed Task86 schedule identity")
        rows.append((str(info.get("task_id", "")), info["schedule_update"], info.get("oracle_guideline")))
    task_ids = tuple(task_id for task_id, update, _ in rows)
    if task_ids != TASK86_FIRST_UPDATE_TASK_IDS or any(update != 1 for _, update, _ in rows):
        raise ValueError("smoke parquet rows differ from the frozen ordered Task86 update 1")
    if len({task_id for task_id, _, _ in rows}) != 4:
        raise ValueError("smoke update must contain four distinct Task86 tasks")
    if any(not isinstance(guideline, str) or not guideline.strip() for _, _, guideline in rows):
        raise ValueError("a frozen TRAIN guideline is missing from the smoke rows")

    expected = {
        "expected_updates": 1,
        "expected_rollouts_per_arm": 16,
        "rollouts_per_prompt": 4,
    }
    for key, value in expected.items():
        if task86.get(key) != value or budget.get(key) != value:
            raise ValueError(f"Task86 smoke budget mismatch at {key}; expected {value}")
    if trainer.get("seed") != 17 or trainer.get("epochs") != 1 or trainer.get("train_batch_size") != 4:
        raise ValueError("smoke trainer seed/epoch/batch differs from the frozen first update")
    if trainer.get("update_epochs_per_batch") != 1:
        raise ValueError("smoke must execute one policy epoch per batch")
    if trainer.get("policy_mini_batch_size") != 4 or trainer.get("micro_train_batch_size_per_gpu") != 1:
        raise ValueError("smoke policy mini/micro batch differs from the validated update plan")
    if generator.get("n_samples_per_prompt") != 4 or generator.get("max_turns") != 8:
        raise ValueError("smoke rollout multiplicity or Task86 horizon differs from frozen settings")
    if config.get("data", {}).get("train_data") != [task86.get("training_parquet")]:
        raise ValueError("SkyRL train_data does not point to the exact smoke subset")
    if config.get("data", {}).get("val_data") != []:
        raise ValueError("the Task159-P2 smoke must not run evaluation data")
    if trainer.get("eval_before_train") is not False or trainer.get("eval_interval") != -1:
        raise ValueError("the Task159-P2 smoke must not execute DEV/evaluation rollouts")
    if trainer.get("turn_credit", {}).get("condition") != "hierarchical":
        raise ValueError("smoke must use the C-group hierarchical method")
    if trainer.get("terminal_rlsd", {}).get("enabled") is not True:
        raise ValueError("smoke must enable the production Terminal-RLSD worker path")
    if trainer.get("terminal_rlsd", {}).get("oracle_required") is not True:
        raise ValueError("smoke must require the frozen teacher-only guideline channel")
    if config.get("turn_credit", {}).get("condition") != "hierarchical":
        raise ValueError("top-level Hindsight condition must be hierarchical")
    if config.get("turn_credit", {}).get("critic_max_trajectory_requests") != 16:
        raise ValueError("smoke Critic budget must be capped at 16 trajectories")
    if budget.get("max_optimizer_steps_per_policy_rank") != 1:
        raise ValueError("smoke must fail closed before any second optimizer step per rank")
    if budget.get("critic_max_trajectory_requests") != 16:
        raise ValueError("smoke Critic request cap must be exactly 16 complete trajectories")
    if budget.get("student_generation_request_upper_bound") != 128:
        raise ValueError("smoke generation request bound must be 16 rollouts times the frozen H8 horizon")

    placement = trainer.get("placement", {})
    policy_workers = int(placement.get("policy_num_nodes", 0)) * int(placement.get("policy_num_gpus_per_node", 0))
    sequence_parallel_size = int(trainer.get("policy", {}).get("sequence_parallel_size", 0))
    if policy_workers != 4 or sequence_parallel_size != 2:
        raise ValueError("Task159-P2 smoke requires the frozen four-policy-worker / SP2 topology")
    if generator.get("num_inference_engines") != 1 or generator.get("inference_engine_tensor_parallel_size") != 4:
        raise ValueError("Task159-P2 smoke requires one student inference engine with TP4")
    runtime = task86.get("smoke_runtime")
    if not isinstance(runtime, Mapping) or list(runtime.get("gpu_ids", ())) != list(range(8)):
        raise ValueError("Task159-P2 must use the explicitly authorized full 8x4090 allocation")
    if policy_workers < 1 or sequence_parallel_size < 1 or policy_workers % sequence_parallel_size:
        raise ValueError("policy worker and sequence-parallel sizes do not produce integral data parallelism")
    dp_size = policy_workers // sequence_parallel_size
    n_samples = int(generator["n_samples_per_prompt"])
    local_samples = len(task_rows) * n_samples // dp_size
    mini_batch_per_gpu = int(trainer["policy_mini_batch_size"]) * n_samples // dp_size
    micro_batch = int(trainer["micro_train_batch_size_per_gpu"])
    if len(task_rows) * n_samples % dp_size or int(trainer["policy_mini_batch_size"]) * n_samples % dp_size:
        raise ValueError("smoke rollout/mini-batch counts are not divisible across policy data-parallel ranks")
    if micro_batch < 1 or mini_batch_per_gpu % micro_batch:
        raise ValueError("smoke accumulation steps are not integral")
    accumulation_steps = mini_batch_per_gpu // micro_batch
    local_micro_batches = local_samples // micro_batch
    if local_samples % micro_batch or local_micro_batches % accumulation_steps:
        raise ValueError("per-rank micro-batches do not form complete policy mini-batches")
    optimizer_steps_per_rank = (
        int(trainer["epochs"])
        * int(trainer["update_epochs_per_batch"])
        * (local_micro_batches // accumulation_steps)
    )
    if optimizer_steps_per_rank != 1:
        raise ValueError(f"resolved smoke config implies {optimizer_steps_per_rank} optimizer steps per rank, not one")
    if budget.get("expected_gradient_accumulation_steps") != accumulation_steps:
        raise ValueError(
            "smoke gradient-accumulation count differs from the validated policy minibatch plan"
        )

    return {
        "status": "TASK159_P2_ONE_UPDATE_BUDGET_PASS",
        "run_id": expected_run_id,
        "ordered_task_ids": list(task_ids),
        "prompt_rows": len(task_rows),
        "rollouts": len(task_rows) * n_samples,
        "max_student_generation_requests": len(task_rows) * n_samples * int(generator["max_turns"]),
        "max_critic_trajectory_requests": 16,
        "policy_worker_count": policy_workers,
        "data_parallel_size": dp_size,
        "sequence_parallel_size": sequence_parallel_size,
        "per_rank_sample_count": local_samples,
        "policy_mini_batch_per_gpu": mini_batch_per_gpu,
        "micro_batch_per_gpu": micro_batch,
        "gradient_accumulation_steps": accumulation_steps,
        "micro_batches_per_rank": local_micro_batches,
        "optimizer_steps_per_rank": optimizer_steps_per_rank,
        "global_optimizer_updates": 1,
        "evaluation_rollouts": 0,
    }


def validate_hindsight_update_signal(
    metadata: Sequence[Mapping[str, Any]],
    diagnostics: Mapping[str, Any],
    *,
    expected_rollouts: int = 16,
) -> dict[str, Any]:
    """Fail before policy optimization if the frozen smoke has no valid Hindsight signal."""
    if len(metadata) != expected_rollouts:
        raise ValueError(f"Task159-P2 requires {expected_rollouts} completed rollout records")
    for row_index, row in enumerate(metadata):
        turns = row.get("turns")
        records = row.get("critic_records")
        if row.get("critic_valid") is not True or not isinstance(turns, list) or not isinstance(records, list):
            raise ValueError(f"Task159-P2 Critic result {row_index} is invalid or used fallback")
        if len(turns) != len(records) or not turns:
            raise ValueError(f"Task159-P2 Critic result {row_index} does not cover every observed action turn")
        for turn_index, record in enumerate(records):
            if not isinstance(record, Mapping) or record.get("turn_index") != turn_index:
                raise ValueError(f"Task159-P2 Critic result {row_index} has an unbound turn index")
            score = record.get("credit_score")
            if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(float(score)):
                raise ValueError(f"Task159-P2 Critic result {row_index} has an invalid turn score")

    if int(diagnostics.get("critic_fallback_count", -1)) != 0:
        raise ValueError("Task159-P2 requires zero Critic fallback before the policy update")
    if float(diagnostics.get("critic_invalid_ratio", 1.0)) != 0.0:
        raise ValueError("Task159-P2 requires zero invalid Critic trajectories before the policy update")
    if diagnostics.get("all_advantages_zero") is not False:
        raise ValueError("Task159-P2 rollout group has no nonzero GRPO advantage signal")
    if not diagnostics.get("action_span_ownership_pass"):
        raise ValueError("Task159-P2 Action Loss Mask does not own every action span")
    changed_fraction = float(diagnostics.get("changed_action_token_fraction", 0.0))
    if not math.isfinite(changed_fraction) or changed_fraction <= 0.0:
        raise ValueError("Task159-P2 Hindsight did not change any action-token credit")
    return {
        "status": "TASK159_P2_HINDSIGHT_SIGNAL_PASS",
        "rollout_count": len(metadata),
        "critic_valid_count": len(metadata),
        "critic_fallback_count": 0,
        "changed_action_token_fraction": changed_fraction,
    }


def validate_rlsd_update_signal(train_status: Mapping[str, Any]) -> dict[str, float]:
    """Require live Worker metrics to show Teacher and token reweighting ran."""
    required_positive = (
        "terminal_rlsd/teacher_forward_time",
        "terminal_rlsd/delta_abs_mean",
        "terminal_rlsd/delta_nonzero_ratio",
        "terminal_rlsd/effective_weight_changed_ratio",
        "terminal_rlsd/effective_advantage_changed_ratio",
    )
    observed: dict[str, float] = {}
    for key in required_positive:
        value = train_status.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ValueError(f"Task159-P2 live Worker metrics are missing or invalid: {key}")
        if float(value) <= 0.0:
            raise ValueError(f"Task159-P2 live Teacher/RLSD signal is zero: {key}")
        observed[key] = float(value)
    action_ratio = train_status.get("terminal_rlsd/action_token_ratio")
    action_targets_only = train_status.get("task86/action_targets_only", 0.0)
    if (
        isinstance(action_ratio, bool)
        or not isinstance(action_ratio, (int, float))
        or not math.isfinite(float(action_ratio))
        or not 0.0 < float(action_ratio) <= 1.0
    ):
        raise ValueError("Task159 live Action Mask ratio must be in (0, 1]")
    if isinstance(action_targets_only, bool) or action_targets_only not in (0, 1, 0.0, 1.0):
        raise ValueError("Task159 Task86 action-target-only marker must be numeric 0/1")
    if float(action_ratio) == 1.0 and float(action_targets_only) != 1.0:
        raise ValueError("an all-action target matrix requires the explicit Task86 action_targets_only marker")
    if "policy_update_steps" not in train_status or abs(float(train_status["policy_update_steps"]) - 1.0) > 1e-8:
        raise ValueError("Task159-P2 production Worker did not report exactly one update")
    observed["terminal_rlsd/action_token_ratio"] = float(action_ratio)
    observed["task86/action_targets_only"] = float(action_targets_only)
    observed["policy_update_steps"] = float(train_status["policy_update_steps"])
    return observed


class ExactOptimizerStepGuard:
    """Wrap one rank-local optimizer method and reject an extra call before it runs."""

    def __init__(self, step_fn, *, max_steps: int, on_event=None):
        if type(max_steps) is not int or max_steps < 1:
            raise ValueError("optimizer-step limit must be a positive integer")
        self.step_fn = step_fn
        self.max_steps = max_steps
        self.on_event = on_event or (lambda attempt, status, error_type=None: None)
        self.attempts = 0
        self.completed = 0

    def __call__(self, *args, **kwargs):
        self.attempts += 1
        attempt = self.attempts
        if attempt > self.max_steps:
            self.on_event(attempt, "BLOCKED_BEFORE_OPTIMIZER_STEP", None)
            raise RuntimeError("Task159-P2 optimizer-step budget exceeded before optimizer invocation")
        self.on_event(attempt, "STARTED", None)
        try:
            result = self.step_fn(*args, **kwargs)
        except Exception as exc:
            self.on_event(attempt, "FAILED", type(exc).__name__)
            raise
        self.completed += 1
        self.on_event(attempt, "COMPLETED", None)
        return result
