#!/usr/bin/env python3
"""Bounded real rollout -> sequential critic lifecycle smoke.

This is an engineering-only gate for Task 14 Arm C.  It performs one real
four-rollout Endless group with no optimizer update and verifies that the
student vLLM bundle can be destroyed, a frozen Qwen3-8B critic can score the
completed rows, and a fresh student bundle can be recreated afterward.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

import ray
from omegaconf import OmegaConf


@ray.remote(num_cpus=1)
def run_smoke(cfg, task_dir_text: str, output_path: str):
    runtime_root = "/mnt/data/ywj/rlsd_terminal_runtime08"
    helper_root = "/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/x86_64"
    smoke_root = "/mnt/data/ywj/turn_credit_pilot_v1/runs/sequential_smoke"
    os.environ["PATH"] = (
        f"{helper_root}/bin:{helper_root}/utils/bin:{helper_root}/utils/sbin:"
        + os.environ.get("PATH", "")
    )
    os.environ["LD_LIBRARY_PATH"] = (
        f"{helper_root}/utils/lib:" + os.environ.get("LD_LIBRARY_PATH", "")
    )
    os.environ["HOME"] = f"{smoke_root}/home"
    os.environ["TMPDIR"] = f"{smoke_root}/tmp"
    os.environ["APPTAINER_CACHEDIR"] = f"{smoke_root}/cache/apptainer"
    os.environ["APPTAINER_TMPDIR"] = f"{smoke_root}/cache/apptainer_tmp"
    os.environ["HF_HOME"] = f"{smoke_root}/cache/hf"
    os.environ["TORCH_HOME"] = f"{smoke_root}/cache/torch"
    for path in (
        os.environ["HOME"],
        os.environ["TMPDIR"],
        os.environ["APPTAINER_CACHEDIR"],
        os.environ["APPTAINER_TMPDIR"],
        os.environ["HF_HOME"],
        os.environ["TORCH_HOME"],
    ):
        Path(path).mkdir(parents=True, exist_ok=True)
    for key, value in {
        "VLLM_USE_V1": "1",
        "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
        "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
        "VLLM_USE_RAY_SPMD_WORKER": "1",
        "VLLM_USE_RAY_COMPILED_DAG": "0",
        "VLLM_RAY_PER_WORKER_GPUS": "1",
    }.items():
        os.environ[key] = value

    from transformers import AutoTokenizer
    from skyrl_gym.envs import register
    from skyrl_train.generators.skyrl_gym_generator import SkyRLGymGenerator
    from skyrl_train.inference_engines.inference_engine_client import InferenceEngineClient
    from generator.sample_solutions import SYSTEM_MESSAGE, USER_TEMPLATE
    from scripts.turn_credit_pilot_train import build_experiment_classes, make_instrumented_generator

    register(id="endless", entry_point="train.sky_endless:SkyRLContainerEnv")
    tokenizer = AutoTokenizer.from_pretrained(
        cfg.trainer.policy.model.path, trust_remote_code=True, use_fast=True
    )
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

    task_dir = Path(task_dir_text).resolve()
    task = json.loads((task_dir / "task.json").read_text(encoding="utf-8"))
    prompt = [
        {"role": "system", "content": SYSTEM_MESSAGE},
        {"role": "user", "content": USER_TEMPLATE.format(task_description=task["description"])},
    ]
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
    try:
        result = asyncio.run(
            generator.generate(
                {
                    "prompts": [prompt] * 4,
                    "env_classes": ["endless"] * 4,
                    "env_extras": [
                        {
                            "data_source": "endless",
                            "turn_credit_group_id": task_dir.name,
                            "extra_info": {
                                "task_dir": str(task_dir),
                                "task_id": task_dir.name,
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
        )
        rows = result["turn_metadata"]
        rewards = [float(value) for value in result["rewards"]]
        valid_count = sum(bool(row.get("critic_valid")) for row in rows)
        score_variations = []
        for row in rows:
            scores = [float(record["credit_score"]) for record in row.get("critic_records", [])]
            score_variations.append(max(scores) - min(scores) if scores else 0.0)
        nontrivial_turn_credit = any(value > 1e-6 for value in score_variations)
        payload = {
            "status": "PASS"
            if (
                len(rows) == 4
                and len(set(rewards)) > 1
                and valid_count == 4
                and nontrivial_turn_credit
            )
            else "FAIL",
            "task_id": task_dir.name,
            "rollout_count": len(rows),
            "rewards": rewards,
            "mixed_reward": len(set(rewards)) > 1,
            "critic_valid_count": valid_count,
            "critic_score_variations": score_variations,
            "nontrivial_turn_credit": nontrivial_turn_credit,
            "turn_counts": [len(row["turns"]) for row in rows],
            "optimizer_updates": 0,
            "lifecycle": "student_destroyed_then_critic_then_student_recreated",
        }
    finally:
        manager.close_critic()

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--resolved-config", type=Path, required=True)
    parser.add_argument("--task-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cfg = OmegaConf.load(str(args.resolved_config.resolve()))
    ray.init(
        runtime_env={
            "env_vars": {
                "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
                "VLLM_USE_V1": "1",
                "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
            }
        }
    )
    try:
        payload = ray.get(run_smoke.remote(cfg, str(args.task_dir.resolve()), str(args.output.resolve())))
    finally:
        ray.shutdown()
    print(json.dumps(payload, sort_keys=True))
    if payload["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
