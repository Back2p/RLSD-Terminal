#!/usr/bin/env python3
"""Run one frozen Task-14 student-only evaluation checkpoint.

The evaluator deliberately does not import the turn-credit trainer or create an
optimizer.  It loads one final HF export through the pinned SkyRL/vLLM runtime,
runs the four frozen evaluation tasks once for each fixed evaluation seed, and
records verifier rewards plus minimal rollout provenance.

Canonical FSDP exports are never modified.  When their architecture metadata
contains the training-only ``FSDPQwen3ForCausalLM`` wrapper, an evaluation view
is created with symlinks for every large artifact and a copied config whose only
semantic change is ``architectures=["Qwen3ForCausalLM"]``.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any


DEFAULT_EVAL_SEEDS = (101, 103, 107, 109)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_eval_view(canonical: Path, view: Path) -> dict[str, Any]:
    """Create an auditable symlink view without duplicating model shards."""

    canonical = canonical.resolve()
    view = view.resolve()
    config_path = canonical / "config.json"
    if not canonical.is_dir() or not config_path.is_file():
        raise FileNotFoundError(f"invalid canonical export: {canonical}")

    source_config = json.loads(config_path.read_text(encoding="utf-8"))
    eval_config = dict(source_config)
    source_architectures = list(source_config.get("architectures") or [])
    eval_config["architectures"] = ["Qwen3ForCausalLM"]

    view.mkdir(parents=True, exist_ok=True)
    for source in canonical.iterdir():
        destination = view / source.name
        if source.name == "config.json":
            continue
        if destination.exists() or destination.is_symlink():
            if not destination.is_symlink() or destination.resolve() != source.resolve():
                raise RuntimeError(f"eval view collision: {destination}")
            continue
        destination.symlink_to(os.path.relpath(source, view))

    eval_config_path = view / "config.json"
    if eval_config_path.exists() and not eval_config_path.is_file():
        raise RuntimeError(f"invalid eval config path: {eval_config_path}")
    eval_config_path.write_text(json.dumps(eval_config, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    canonical_weight_hashes = {
        item.name: sha256(item)
        for item in sorted(canonical.glob("*.safetensors"))
        if item.is_file()
    }
    view_weight_hashes = {
        item.name: sha256(item)
        for item in sorted(view.glob("*.safetensors"))
        if item.is_file()
    }
    if canonical_weight_hashes != view_weight_hashes:
        raise RuntimeError("eval view weight identity gate failed")
    if {key: value for key, value in source_config.items() if key != "architectures"} != {
        key: value for key, value in eval_config.items() if key != "architectures"
    }:
        raise RuntimeError("eval view config diff gate failed")
    return {
        "canonical": str(canonical),
        "eval_view": str(view),
        "canonical_architectures": source_architectures,
        "eval_architectures": eval_config["architectures"],
        "canonical_config_sha256": sha256(config_path),
        "eval_config_sha256": sha256(eval_config_path),
        "weight_sha256": canonical_weight_hashes,
        "weight_identity_pass": True,
        "config_diff_only_architectures": True,
    }


def build_config(model_path: str):
    from omegaconf import OmegaConf

    cfg = OmegaConf.create(
        {
            "generator": {
                "backend": "vllm",
                "run_engines_locally": True,
                "num_inference_engines": 1,
                "inference_engine_tensor_parallel_size": 2,
                "model_dtype": "bfloat16",
                "vllm_v1_disable_multiproc": True,
                "enable_prefix_caching": False,
                "enforce_eager": True,
                "max_input_length": 2048,
                "max_num_batched_tokens": 1024,
                "max_num_seqs": 4,
                "gpu_memory_utilization": 0.4,
                "async_engine": True,
                "batched": False,
                "max_turns": 4,
                "use_conversation_multi_turn": True,
                "zero_reward_on_non_stop": False,
                "sampling_params": {
                    "max_generate_length": 256,
                    "temperature": 0.0,
                    "top_p": 1.0,
                    "min_p": 0.0,
                    "top_k": -1,
                    "stop": ["</command>"],
                    "include_stop_str_in_output": True,
                },
            },
            "trainer": {
                "seed": 101,
                "policy": {"model": {"path": model_path}},
                "placement": {"colocate_all": False},
            },
            "environment": {"skyrl_gym": {"max_env_workers": 2}},
        }
    )
    return cfg


def make_eval_prompts(task_root: Path, task_ids: list[str]):
    from generator.sample_solutions import SYSTEM_MESSAGE, USER_TEMPLATE

    prompts = []
    extras = []
    for task_id in task_ids:
        task_dir = (task_root / task_id).resolve()
        task = json.loads((task_dir / "task.json").read_text(encoding="utf-8"))
        prompts.append(
            [
                {"role": "system", "content": SYSTEM_MESSAGE},
                {"role": "user", "content": USER_TEMPLATE.format(task_description=task["description"])},
            ]
        )
        extras.append(
            {
                "data_source": "endless",
                "extra_info": {
                    "task_dir": str(task_dir),
                    "task_id": task_id,
                    "max_time": 600,
                    "max_output_length": 20000,
                    "verbose": False,
                },
            }
        )
    return prompts, extras


def run_checkpoint(
    *,
    model_path: Path,
    task_root: Path,
    task_ids: list[str],
    eval_seeds: list[int],
    ray_root: Path,
) -> list[dict[str, Any]]:
    import ray
    from transformers import AutoTokenizer
    from skyrl_gym.envs import register
    from skyrl_train.entrypoints.main_base import create_ray_wrapped_inference_engines_from_config
    from skyrl_train.generators.skyrl_gym_generator import SkyRLGymGenerator
    from skyrl_train.inference_engines.inference_engine_client import InferenceEngineClient
    from turn_credit_rollout_smoke import make_instrumented_generator

    register(id="endless", entry_point="train.sky_endless:SkyRLContainerEnv")
    tokenizer = AutoTokenizer.from_pretrained(str(model_path), trust_remote_code=True, use_fast=True)
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id
    cfg = build_config(str(model_path))
    prompts, extras = make_eval_prompts(task_root, task_ids)
    ray_root.mkdir(parents=True, exist_ok=True)
    os.environ["RAY_TMPDIR"] = str(ray_root)
    # SkyRL creates the Endless environment inside Ray workers.  Propagate the
    # user-space Apptainer and cache paths explicitly; a driver's shell PATH is
    # not guaranteed to be present in a Ray runtime environment.
    ray_env = {
        key: os.environ[key]
        for key in ("PATH", "LD_LIBRARY_PATH", "HOME", "TMPDIR", "APPTAINER_CACHEDIR", "APPTAINER_TMPDIR")
        if os.environ.get(key)
    }
    ray.init(
        _temp_dir=str(ray_root),
        include_dashboard=False,
        log_to_driver=True,
        runtime_env={"env_vars": ray_env},
    )
    engines = create_ray_wrapped_inference_engines_from_config(cfg, None, tokenizer)
    client = InferenceEngineClient(engines)
    generator_cls = make_instrumented_generator(SkyRLGymGenerator)
    generator = generator_cls(
        generator_cfg=cfg.generator,
        skyrl_gym_cfg=cfg.environment.skyrl_gym,
        inference_engine_client=client,
        tokenizer=tokenizer,
        model_name=str(model_path),
    )
    rows: list[dict[str, Any]] = []
    try:
        for eval_seed in eval_seeds:
            generated = asyncio.run(
                generator.generate(
                    {
                        "prompts": prompts,
                        "env_classes": ["endless"] * len(prompts),
                        "env_extras": extras,
                        "sampling_params": {
                            "max_tokens": 256,
                            "temperature": 0.0,
                            "top_p": 1.0,
                            "min_p": 0.0,
                            "top_k": -1,
                            "stop": ["</command>"],
                            "include_stop_str_in_output": True,
                            "seed": int(eval_seed),
                        },
                    }
                )
            )
            for task_id, row in zip(task_ids, generated["instrumentation"]):
                rows.append(
                    {
                        "task_id": task_id,
                        "eval_seed": int(eval_seed),
                        "reward": float(row["reward"]),
                        "stop_reason": row["stop_reason"],
                        "turn_count": len(row["turn_records"]),
                        "response_token_count": len(row["response_ids"]),
                    }
                )
    finally:
        try:
            asyncio.run(client.teardown())
        except Exception as exc:
            print(f"TASK14_EVAL_CLEANUP_WARNING {type(exc).__name__}: {exc}", flush=True)
        for engine in engines:
            try:
                ray.kill(engine.inference_engine_actor, no_restart=True)
            except Exception as exc:
                print(f"TASK14_EVAL_KILL_WARNING {type(exc).__name__}: {exc}", flush=True)
        if generator.env_executor is not None:
            generator.env_executor.shutdown(wait=True)
        ray.shutdown()
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--canonical-model", type=Path, required=True)
    parser.add_argument("--eval-view", type=Path, required=True)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--task", dest="tasks", action="append", required=True)
    parser.add_argument("--eval-seed", dest="eval_seeds", action="append", type=int)
    parser.add_argument("--label", required=True)
    parser.add_argument("--ray-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    eval_seeds = args.eval_seeds or list(DEFAULT_EVAL_SEEDS)
    if len(args.tasks) != 4 or len(eval_seeds) != 4:
        raise ValueError("Task-14 evaluation requires four tasks and four fixed evaluation seeds")
    for task_id in args.tasks:
        task_dir = args.task_root / task_id
        if not (task_dir / "container.sif").is_file():
            raise FileNotFoundError(task_dir / "container.sif")

    view_manifest = prepare_eval_view(args.canonical_model, args.eval_view)
    started = time.time()
    rows = run_checkpoint(
        model_path=args.eval_view,
        task_root=args.task_root,
        task_ids=args.tasks,
        eval_seeds=eval_seeds,
        ray_root=args.ray_root,
    )
    if len(rows) != 16:
        raise RuntimeError(f"expected 16 trajectories, got {len(rows)}")
    by_task = {
        task_id: {
            "n": sum(row["task_id"] == task_id for row in rows),
            "successes": sum(row["task_id"] == task_id and row["reward"] > 0 for row in rows),
        }
        for task_id in args.tasks
    }
    for value in by_task.values():
        value["success_rate"] = value["successes"] / value["n"]
    result = {
        "schema_version": 1,
        "status": "PASS",
        "label": args.label,
        "canonical_model": str(args.canonical_model.resolve()),
        "eval_view": str(args.eval_view.resolve()),
        "eval_seeds": eval_seeds,
        "tasks": args.tasks,
        "trajectories": len(rows),
        "optimizer_updates": 0,
        "critic_used": False,
        "oracle_used": False,
        "by_task": by_task,
        "task_averaged_success_rate": sum(value["success_rate"] for value in by_task.values()) / len(by_task),
        "rows": rows,
        "view_manifest": view_manifest,
        "wall_clock_seconds": time.time() - started,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "label": args.label, "trajectories": len(rows)}, sort_keys=True))


if __name__ == "__main__":
    main()
