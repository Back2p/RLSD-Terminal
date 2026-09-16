#!/usr/bin/env python3
"""Task-15 real rollout + frozen critic + teacher/student zero-update smoke."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
from pathlib import Path


TASK15_ROOT = Path("/mnt/data/ywj/turn_credit_pilot_v1/runs/task15_zero_update")
RAY_TEMP_ROOT = Path("/mnt/data/ywj/t15ray")
HELPER_ROOT = Path("/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/x86_64")
UPSTREAM_ROOT = Path("/mnt/data/ywj/rlsd_terminal_runtime08/tmp/endless-terminals-upstream")


def _group_advantages(rewards: list[float]) -> list[float]:
    mean = sum(rewards) / max(1, len(rewards))
    variance = sum((value - mean) ** 2 for value in rewards) / max(1, len(rewards))
    std = math.sqrt(variance)
    return [0.0 if std < 1e-8 else (value - mean) / (std + 1e-8) for value in rewards]


def _hindsight_turn_advantages(rows: list[dict], episode_advantages: list[float]) -> dict[tuple[str, int], float]:
    return _hindsight_turn_credit(rows, episode_advantages)[0]


def _hindsight_turn_credit(
    rows: list[dict], episode_advantages: list[float]
) -> tuple[dict[tuple[str, int], float], dict[tuple[str, int], dict[str, float | bool]]]:
    values = [
        float(item["credit_score"])
        for row in rows
        for item in (row.get("critic_records") or [])
    ]
    if not values:
        raise ValueError("hindsight critic returned no scores")
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    std = math.sqrt(variance)
    result: dict[tuple[str, int], float] = {}
    details: dict[tuple[str, int], dict[str, float | bool]] = {}
    for row, episode_advantage in zip(rows, episode_advantages):
        for item in row["critic_records"]:
            score = float(item["credit_score"])
            z = 0.0 if std < 1e-6 else max(-1.0, min(1.0, (score - mean) / (std + 1e-6)))
            value = episode_advantage * (1.0 + 0.5 * z)
            if not math.isfinite(value):
                raise ValueError("non-finite hindsight turn advantage")
            result[(row["rollout_id"], int(item["turn_index"]))] = value
            details[(row["rollout_id"], int(item["turn_index"]))] = {
                "critic_score": score,
                "critic_z": z,
                "turn_advantage": value,
                "critic_fallback": False,
            }
    return result, details


def _score_log_probs(model, input_ids: list[int], response_ids: list[int], device) -> list[float]:
    import torch

    values = []
    with torch.inference_mode():
        tensor = torch.tensor([input_ids], dtype=torch.long, device=device)
        logits = model(input_ids=tensor).logits[0]
        log_probs = torch.log_softmax(logits[:-1].float(), dim=-1)
        response_start = len(input_ids) - len(response_ids)
        for offset, token_id in enumerate(response_ids):
            values.append(float(log_probs[response_start + offset - 1, int(token_id)].item()))
    return values


def _compact_record(record: dict) -> dict:
    compact = dict(record)
    compact["turns"] = []
    for turn in record["turns"]:
        row = dict(turn)
        for key in ("action_text", "environment_action_text", "observation_text"):
            row.pop(key, None)
        compact["turns"].append(row)
    compact.pop("metadata", None)
    return compact


def _configure_userspace() -> None:
    smoke_root = TASK15_ROOT
    project_root = Path(__file__).resolve().parents[1]
    env = {
        "PATH": ":".join(
            [str(HELPER_ROOT / "bin"), str(HELPER_ROOT / "utils/bin"), str(HELPER_ROOT / "utils/sbin"), os.environ.get("PATH", "")]
        ),
        "LD_LIBRARY_PATH": f"{HELPER_ROOT / 'utils/lib'}:{os.environ.get('LD_LIBRARY_PATH', '')}",
        "HOME": str(smoke_root / "home"),
        "TMPDIR": str(smoke_root / "tmp"),
        "RAY_TMPDIR": str(RAY_TEMP_ROOT),
        "APPTAINER_CACHEDIR": str(smoke_root / "cache/apptainer"),
        "APPTAINER_TMPDIR": str(smoke_root / "tmp/apptainer"),
        "HF_HOME": str(smoke_root / "cache/huggingface"),
        "TORCH_HOME": str(smoke_root / "cache/torch"),
        "TRANSFORMERS_CACHE": str(smoke_root / "cache/huggingface/transformers"),
        "XDG_CACHE_HOME": str(smoke_root / "cache"),
        "PYTHONPATH": ":".join(
            [str(project_root), str(project_root / "src"), str(UPSTREAM_ROOT), os.environ.get("PYTHONPATH", "")]
        ),
        "VLLM_USE_V1": "1",
        "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
        "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
        "VLLM_USE_RAY_SPMD_WORKER": "1",
        "VLLM_USE_RAY_COMPILED_DAG": "0",
        "VLLM_RAY_PER_WORKER_GPUS": "1",
    }
    for key, value in env.items():
        os.environ[key] = value
    for key in ("HOME", "TMPDIR", "RAY_TMPDIR", "APPTAINER_CACHEDIR", "APPTAINER_TMPDIR", "HF_HOME", "TORCH_HOME", "TRANSFORMERS_CACHE", "XDG_CACHE_HOME"):
        Path(os.environ[key]).mkdir(parents=True, exist_ok=True)


async def _run_real_smoke(cfg, task_ids: list[str], task_root: Path, output_path: Path) -> dict:
    import ray
    from omegaconf import OmegaConf
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from skyrl_gym.envs import register
    from skyrl_train.generators.skyrl_gym_generator import SkyRLGymGenerator
    from skyrl_train.inference_engines.inference_engine_client import InferenceEngineClient
    from generator.sample_solutions import SYSTEM_MESSAGE, USER_TEMPLATE
    from scripts.turn_credit_pilot_train import build_experiment_classes, make_instrumented_generator
    from terminal_rlsd import (
        HierarchicalCreditConfig,
        attach_token_credit_evidence,
        build_hierarchical_terminal_rlsd_advantages,
        build_trajectory_provenance,
    )
    from terminal_rlsd.alignment import build_teacher_sequence

    register(id="endless", entry_point="train.sky_endless:SkyRLContainerEnv")
    tokenizer = AutoTokenizer.from_pretrained(cfg.trainer.policy.model.path, trust_remote_code=True, use_fast=True)
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id

    exp_cls = build_experiment_classes()
    manager = object.__new__(exp_cls)
    manager.cfg = cfg
    manager.tokenizer = tokenizer
    manager._lifecycle_trainer = None
    manager._student_pg = manager._make_engine_pg(cfg)
    manager._student_engines = manager._create_student_engines()
    manager._student_client = InferenceEngineClient(manager._student_engines)
    generator_cls = make_instrumented_generator(SkyRLGymGenerator)
    generator = generator_cls(
        generator_cfg=cfg.generator,
        skyrl_gym_cfg=cfg.environment.skyrl_gym,
        inference_engine_client=manager._student_client,
        tokenizer=tokenizer,
        model_name=cfg.trainer.policy.model.path,
        condition="hindsight",
        seed=int(cfg.trainer.seed),
        lifecycle_manager=manager,
    )

    selected = None
    attempted: list[dict] = []
    try:
        for task_id in task_ids:
            task_dir = task_root / task_id
            task = json.loads((task_dir / "task.json").read_text(encoding="utf-8"))
            prompt = [
                {"role": "system", "content": SYSTEM_MESSAGE},
                {"role": "user", "content": USER_TEMPLATE.format(task_description=task["description"])},
            ]
            result = await generator.generate(
                {
                    "prompts": [prompt] * 4,
                    "env_classes": ["endless"] * 4,
                    "env_extras": [
                        {
                            "data_source": "endless",
                            "turn_credit_group_id": task_id,
                            "extra_info": {
                                "task_dir": str(task_dir),
                                "task_id": task_id,
                                "max_time": 600,
                                "max_output_length": 20000,
                                "verbose": False,
                            },
                        }
                        for _ in range(4)
                    ],
                    "sampling_params": None,
                }
            )
            rewards = [float(value) for value in result["rewards"]]
            attempt = {"task_id": task_id, "rewards": rewards, "mixed_reward": len(set(rewards)) > 1}
            attempted.append(attempt)
            if attempt["mixed_reward"]:
                selected = (task_id, task, prompt, result)
                break
        if selected is None:
            return {
                "status": "FAIL",
                "failure": "bounded smoke candidates were homogeneous",
                "attempted": attempted,
                "optimizer_updates": 0,
            }

        task_id, task, prompt, result = selected
        rows = result["turn_metadata"]
        rewards = [float(value) for value in result["rewards"]]
        episode_advantages = _group_advantages(rewards)
    finally:
        # This function already owns a running event loop.  The public
        # close_critic() helper is intentionally synchronous and calls
        # asyncio.run(), so use its underlying async teardown directly here.
        if getattr(manager, "_student_engines", None):
            await manager._destroy_engine_bundle(
                manager._student_engines,
                manager._student_pg,
                "STUDENT_FINAL",
            )
            manager._student_engines = []
            manager._student_pg = None

    # The student and critic engines are gone before the real HF teacher/student
    # forward.  This keeps the preflight within a small, explicit GPU lifetime.
    import torch

    model = AutoModelForCausalLM.from_pretrained(
        cfg.trainer.policy.model.path,
        trust_remote_code=True,
        torch_dtype=torch.bfloat16,
        device_map="cuda",
    )
    model.eval()
    device = next(model.parameters()).device
    records = []
    for row_index, row in enumerate(rows):
        prompt_ids = [int(value) for value in tokenizer.apply_chat_template(prompt, add_generation_prompt=True, tokenize=True)]
        response_ids = [int(value) for value in row["response_ids"]]
        student_input = prompt_ids + response_ids
        student_log_probs = _score_log_probs(model, student_input, response_ids, device)
        teacher_sequence = build_teacher_sequence(tokenizer, prompt, response_ids, str(task["truth"]))
        teacher_log_probs = _score_log_probs(model, teacher_sequence.input_ids, response_ids, device)
        records.append(
            build_trajectory_provenance(
                task_id=row["task_id"],
                rollout_id=row["rollout_id"],
                group_id=row["group_id"],
                seed=int(row["seed"]),
                condition="hierarchical",
                terminal_reward=float(row["reward"]),
                trajectory_advantage=float(episode_advantages[row_index]),
                response_token_ids=response_ids,
                loss_mask=[int(value) for value in row["loss_mask"]],
                termination_reason=row["stop_reason"],
                action_texts=[turn.get("generated_action") for turn in row["turns"]],
                environment_action_texts=[turn.get("environment_action") for turn in row["turns"]],
                observation_texts=[
                    "\n".join(str(item.get("content", "")) for item in turn.get("observations", []))
                    for turn in row["turns"]
                ],
                student_log_probs=student_log_probs,
                teacher_log_probs=teacher_log_probs,
                teacher_target_response_ids=response_ids,
            )
        )
    del model
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    scores, credit_details = _hindsight_turn_credit(rows, episode_advantages)
    evidence_records = []
    aggregate_diagnostics = []
    for record_index, record in enumerate(records):
        response_len = len(record.response_token_ids)
        # Build a full response-aligned tensor from the compact turn spans.
        teacher_row = torch.zeros((1, response_len), dtype=torch.float32)
        student_row = torch.zeros((1, response_len), dtype=torch.float32)
        for turn in record.turns:
            teacher_row[0, turn.action_start:turn.action_end] = torch.tensor(turn.teacher_log_probs or ())
            student_row[0, turn.action_start:turn.action_end] = torch.tensor(turn.student_log_probs or ())
        episode_row = torch.full((1, response_len), float(record.trajectory_advantage))
        mask_row = torch.tensor([list(record.loss_mask)], dtype=torch.float32)
        token_advantages, diagnostics = build_hierarchical_terminal_rlsd_advantages(
            teacher_row,
            student_row,
            episode_row,
            mask_row,
            [record],
            scores,
            HierarchicalCreditConfig(),
        )
        evidence = diagnostics["token_evidence"][0]["turns"]
        evidence_by_turn = {int(item["turn_index"]): item for item in evidence}
        for turn_index, item in evidence_by_turn.items():
            item.update(credit_details[(record.rollout_id, turn_index)])
        evidence_record = attach_token_credit_evidence(record, evidence_by_turn)
        evidence_records.append(_compact_record(evidence_record.to_dict()))
        aggregate_diagnostics.append({key: value for key, value in diagnostics.items() if key != "token_evidence"})

    payload = {
        "status": "PASS"
        if (
            len(rows) == 4
            and len(set(rewards)) > 1
            and all(row.get("critic_valid") is True for row in rows)
            and all(item["teacher_target_ids_equal_student"] for item in aggregate_diagnostics)
            and any(item["nontrivial_turn_variation"] for item in aggregate_diagnostics)
            and any(item["nontrivial_token_variation"] for item in aggregate_diagnostics)
            and all(item["finite_values"] for item in aggregate_diagnostics)
        )
        else "FAIL",
        "task_id": task_id,
        "attempted": attempted,
        "rewards": rewards,
        "episode_advantages": episode_advantages,
        "turn_counts": [len(row["turns"]) for row in rows],
        "critic_valid_count": sum(bool(row.get("critic_valid")) for row in rows),
        "diagnostics": aggregate_diagnostics,
        "provenance": evidence_records,
        "teacher_forward": "Qwen3-8B HF inference_mode, privileged guideline teacher-only",
        "optimizer_updates": 0,
        "student_rollout_policy_exposed_to_hindsight": False,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload


def _run_smoke_remote(cfg, task_ids: list[str], task_root: str, output_path: str) -> dict:
    """Ray sync wrapper so the async lifecycle is awaited in the worker."""

    return asyncio.run(_run_real_smoke(cfg, task_ids, Path(task_root), Path(output_path)))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--resolved-config", type=Path, required=True)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--task-id", action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if len(args.task_id) > 2:
        raise ValueError("Task-15 preflight allows at most two predeclared smoke candidates")
    _configure_userspace()
    from omegaconf import OmegaConf
    import ray

    cfg = OmegaConf.load(str(args.resolved_config.resolve()))
    ray.init(
        _temp_dir=str(RAY_TEMP_ROOT),
        include_dashboard=False,
        runtime_env={
            "env_vars": {
                key: os.environ[key]
                for key in ("PATH", "LD_LIBRARY_PATH", "HOME", "TMPDIR", "RAY_TMPDIR", "APPTAINER_CACHEDIR", "APPTAINER_TMPDIR", "HF_HOME", "TORCH_HOME", "TRANSFORMERS_CACHE", "XDG_CACHE_HOME", "PYTHONPATH")
            }
        },
    )
    try:
        payload = ray.get(
            ray.remote(num_cpus=1, num_gpus=1)(_run_smoke_remote).remote(
                cfg,
                args.task_id,
                str(args.task_root.resolve()),
                str(args.output.resolve()),
            )
        )
    finally:
        ray.shutdown()
    print(json.dumps({"status": payload["status"], "output": str(args.output.resolve()), "optimizer_updates": 0}, sort_keys=True))
    if payload["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
