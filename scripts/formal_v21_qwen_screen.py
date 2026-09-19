#!/usr/bin/env python3
"""Run the frozen Formal v2.1 read-only Qwen screening.

This runner deliberately contains no optimizer, backward, critic, teacher, or
guideline path. It processes one frozen rank/slot at a time so every slot has
an auditable seed and a fresh TermiGen episode.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
import tomllib
from typing import Any
from uuid import uuid4

SCREEN_SEED = 42
SOURCE_COMMIT = "03bddac74ada2fa344df0e93b4a3ace2034294d1"
ROLLOUTS_PER_CANDIDATE = 8
MAX_TURNS = 4
MAX_INPUT_LENGTH = 2048
MAX_GENERATED_PER_TURN = 256
APPTAINER_DEFAULT = "/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/bin/apptainer"


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def effective_seed(screen_rank: int, rollout_slot: int) -> int:
    return SCREEN_SEED + (screen_rank - 1) * ROLLOUTS_PER_CANDIDATE + (rollout_slot - 1)


def append_jsonl(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def load_rows(path: Path) -> dict[tuple[int, int], dict[str, Any]]:
    rows: dict[tuple[int, int], dict[str, Any]] = {}
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        key = (int(row["screen_rank"]), int(row["rollout_slot"]))
        if key in rows:
            raise RuntimeError(f"duplicate screening row for rank/slot {key}")
        if row.get("valid_outcome") is not True:
            raise RuntimeError(f"non-valid row cannot be resumed: {key}")
        rows[key] = row
    return rows


def load_task_timeouts(task_root: Path) -> tuple[float, float]:
    task_toml = task_root / "task.toml"
    if not task_toml.is_file():
        raise RuntimeError(f"frozen task metadata missing: {task_toml}")
    data = tomllib.loads(task_toml.read_text(encoding="utf-8"))
    try:
        agent_timeout = float(data["agent"]["timeout_sec"])
        verifier_timeout = float(data["verifier"]["timeout_sec"])
    except (KeyError, TypeError, ValueError) as exc:
        raise RuntimeError(f"malformed frozen timeout metadata: {task_toml}") from exc
    if not math.isfinite(agent_timeout) or agent_timeout <= 0:
        raise RuntimeError(f"invalid frozen agent timeout: {task_toml}")
    if not math.isfinite(verifier_timeout) or verifier_timeout <= 0:
        raise RuntimeError(f"invalid frozen verifier timeout: {task_toml}")
    return agent_timeout, verifier_timeout


def assert_sealed_232_checkpoint(rows: dict[tuple[int, int], dict[str, Any]]) -> None:
    if len(rows) != 232:
        return
    expected = {(rank, slot) for rank in range(1, 30) for slot in range(1, 9)}
    if set(rows) != expected:
        raise RuntimeError("232-row checkpoint is not exactly ranks 1..29 x slots 1..8")
    for (rank, slot), row in rows.items():
        expected_seed = effective_seed(rank, slot)
        if int(row.get("effective_seed", -1)) != expected_seed:
            raise RuntimeError(f"checkpoint seed mismatch at rank={rank} slot={slot}")
        if row.get("valid_outcome") is not True or row.get("verifier_reward") not in (0.0, 1.0):
            raise RuntimeError(f"checkpoint outcome mismatch at rank={rank} slot={slot}")
        if any(row.get(field) not in (0, False, None) for field in ("model_updates", "critic_calls", "teacher_calls")):
            raise RuntimeError(f"checkpoint scientific counter mismatch at rank={rank} slot={slot}")
        if row.get("guideline_used") is not False:
            raise RuntimeError(f"checkpoint guideline counter mismatch at rank={rank} slot={slot}")


def write_summary(path: Path, manifest: dict[str, Any], rows: dict[tuple[int, int], dict[str, Any]]) -> None:
    summary = []
    for candidate in manifest["candidates"]:
        rank = int(candidate["screen_rank"])
        candidate_rows = [
            rows[(rank, slot)]
            for slot in range(1, ROLLOUTS_PER_CANDIDATE + 1)
            if (rank, slot) in rows
        ]
        rewards = [row["verifier_reward"] for row in sorted(candidate_rows, key=lambda item: item["rollout_slot"])]
        successes = sum(1 for reward in rewards if reward == 1.0)
        summary.append(
            {
                "screen_rank": rank,
                "ordered_index": candidate["ordered_index"],
                "task_id": candidate["task_id"],
                "rollouts_completed": len(rewards),
                "rewards": rewards,
                "successes": successes if len(rewards) == ROLLOUTS_PER_CANDIDATE else None,
                "qualifier": (2 <= successes <= 6) if len(rewards) == ROLLOUTS_PER_CANDIDATE else None,
            }
        )
    path.write_text(json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def build_config(model_path: str):
    from omegaconf import OmegaConf

    return OmegaConf.create(
        {
            "generator": {
                "backend": "vllm",
                "run_engines_locally": True,
                "num_inference_engines": 1,
                "inference_engine_tensor_parallel_size": 4,
                "model_dtype": "bfloat16",
                "vllm_v1_disable_multiproc": True,
                "enable_prefix_caching": False,
                "enforce_eager": True,
                "max_input_length": MAX_INPUT_LENGTH,
                "max_num_batched_tokens": 1024,
                "max_num_seqs": 4,
                "gpu_memory_utilization": 0.40,
                "async_engine": True,
                "batched": False,
                "max_turns": MAX_TURNS,
                "use_conversation_multi_turn": True,
                "zero_reward_on_non_stop": False,
                "sampling_params": {
                    "max_generate_length": MAX_GENERATED_PER_TURN,
                    "temperature": 0.7,
                    "top_p": 0.95,
                    "min_p": 0.0,
                    "top_k": -1,
                    "stop": ["</command>"],
                    "include_stop_str_in_output": True,
                    "seed": SCREEN_SEED,
                },
            },
            "trainer": {
                "seed": SCREEN_SEED,
                "policy": {"model": {"path": model_path}},
                "placement": {"colocate_all": False},
            },
            "environment": {"skyrl_gym": {"max_env_workers": 1}},
        }
    )


def sampling_params(seed: int) -> dict[str, Any]:
    return {
        "max_tokens": MAX_GENERATED_PER_TURN,
        "temperature": 0.7,
        "top_p": 0.95,
        "min_p": 0.0,
        "top_k": -1,
        "stop": ["</command>"],
        "include_stop_str_in_output": True,
        "seed": seed,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--ordered-universe", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, default=Path(APPTAINER_DEFAULT))
    parser.add_argument("--start-rank", type=int, default=1)
    parser.add_argument("--end-rank", type=int, default=48)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if manifest["status"] != "TRAIN_SCREEN_WINDOW_FROZEN":
        raise SystemExit("frozen window status gate failed")
    candidates = {int(item["screen_rank"]): item for item in manifest["candidates"]}
    if sorted(candidates) != list(range(1, 49)):
        raise SystemExit("screen ranks are not exactly 1..48")
    universe = json.loads(args.ordered_universe.read_text(encoding="utf-8"))
    universe_by_index = {int(item["ordered_index"]): item for item in universe["ordered_candidates"]}
    for rank, candidate in candidates.items():
        if int(candidate["ordered_index"]) not in universe_by_index:
            raise SystemExit(f"ordered index missing from frozen universe: rank={rank}")
        if candidate["ordered_index"] < 14 or candidate["ordered_index"] > 61:
            raise SystemExit("blind identity entered screening input")
        sif = Path(candidate["sif"]["server_path"])
        if not sif.is_file() or sif.stat().st_size != candidate["sif"]["bytes"]:
            raise SystemExit(f"SIF existence/size gate failed: rank={rank} path={sif}")

    if not args.model.is_dir():
        raise SystemExit(f"model path missing: {args.model}")
    if not args.apptainer.is_file():
        raise SystemExit(f"Apptainer path missing: {args.apptainer}")
    args.output_root.mkdir(parents=True, exist_ok=True)
    ledger_path = args.output_root / "formal_v21_qwen_screening_rollouts.jsonl"
    summary_path = args.output_root / "formal_v21_qwen_screening_summary.json"
    events_path = args.output_root / "formal_v21_qwen_screening_events.jsonl"
    rows = load_rows(ledger_path)
    assert_sealed_232_checkpoint(rows)
    write_summary(summary_path, manifest, rows)

    if not (1 <= args.start_rank <= args.end_rank <= 48):
        raise SystemExit("invalid rank range")

    os.environ.setdefault("PYTHONHASHSEED", str(SCREEN_SEED))
    os.environ.update(
        {
            "VLLM_USE_V1": "1",
            "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
            "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
            "VLLM_USE_RAY_SPMD_WORKER": "1",
            "VLLM_USE_RAY_COMPILED_DAG": "0",
            "VLLM_RAY_PER_WORKER_GPUS": "1",
        }
    )

    import ray
    from skyrl_gym.envs import register
    from skyrl_train.entrypoints.main_base import create_ray_wrapped_inference_engines_from_config
    from skyrl_train.generators.skyrl_gym_generator import SkyRLGymGenerator
    from skyrl_train.inference_engines.inference_engine_client import InferenceEngineClient
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE
    from formal_v21_dev_integration_smoke import make_instrumented_generator
    from transformers import AutoTokenizer

    register(id="termigen_screen", entry_point="terminal_rlsd.termigen_skyrl_env:TermiGenSkyRLEnv")
    tokenizer = AutoTokenizer.from_pretrained(str(args.model), trust_remote_code=True, use_fast=True)
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id

    runtime_versions = {}
    for module_name in ("ray", "torch", "vllm"):
        module = __import__(module_name)
        runtime_versions[module_name] = getattr(module, "__version__", "unknown")
    cfg = build_config(str(args.model))
    sampling_config = {
        "max_tokens": MAX_GENERATED_PER_TURN,
        "temperature": 0.7,
        "top_p": 0.95,
        "min_p": 0.0,
        "top_k": -1,
        "stop": ["</command>"],
        "include_stop_str_in_output": True,
        "conversation_multi_turn": True,
    }
    sampling_config_id = canonical_sha(sampling_config)
    generator_cls = make_instrumented_generator(SkyRLGymGenerator)

    ray.init(
        runtime_env={
            "env_vars": {
                "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
                "VLLM_USE_V1": "1",
                "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
            }
        }
    )
    engines = []
    generator = None
    client = None
    try:
        engines = create_ray_wrapped_inference_engines_from_config(cfg, None, tokenizer)
        client = InferenceEngineClient(engines)
        generator = generator_cls(
            generator_cfg=cfg.generator,
            skyrl_gym_cfg=cfg.environment.skyrl_gym,
            inference_engine_client=client,
            tokenizer=tokenizer,
            model_name=str(args.model),
        )
        for rank in range(args.start_rank, args.end_rank + 1):
            candidate = candidates[rank]
            index = int(candidate["ordered_index"])
            universe_item = universe_by_index[index]
            task_root = args.source_root / universe_item["source_relative_task_path"]
            instruction_path = task_root / "instruction.md"
            tests_path = task_root / "tests"
            if not instruction_path.is_file() or not tests_path.is_dir():
                raise RuntimeError(f"task input missing for rank={rank}: {task_root}")
            instruction = instruction_path.read_text(encoding="utf-8").strip()
            agent_timeout_s, verifier_timeout_s = load_task_timeouts(task_root)
            for slot in range(1, ROLLOUTS_PER_CANDIDATE + 1):
                key = (rank, slot)
                if key in rows:
                    continue
                seed = effective_seed(rank, slot)
                rollout_id = f"formal-v21-r{rank:02d}-s{slot:02d}-{uuid4().hex}"
                runtime_root = args.output_root / "runtime" / f"rank_{rank:02d}_slot_{slot:02d}"
                journal_path = runtime_root / "turn_journal.jsonl"
                same_slot_replay = rank == 30 and slot == 1
                if same_slot_replay and events_path.exists():
                    for line in events_path.read_text(encoding="utf-8").splitlines():
                        if not line.strip():
                            continue
                        event = json.loads(line)
                        if (
                            event.get("event") == "same_slot_same_seed_replay_started"
                            and int(event.get("screen_rank", -1)) == rank
                            and int(event.get("rollout_slot", -1)) == slot
                        ):
                            raise RuntimeError(
                                "same-slot rank30/slot1 replay was already started without a valid row; "
                                "stop for Supervisor review"
                            )
                prompt = [
                    {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE},
                    {"role": "user", "content": instruction},
                ]
                extra = {
                    "data_source": "termigen_screen",
                    "extra_info": {
                        "task_id": candidate["task_id"],
                        "task_instruction": instruction,
                        "sif_path": candidate["sif"]["server_path"],
                        "tests_path": str(tests_path),
                        "runtime_root": str(runtime_root),
                        "apptainer_path": str(args.apptainer),
                        "source_commit": SOURCE_COMMIT,
                        "sif_sha256": candidate["sif"]["sha256"],
                        "agent_timeout_sec": agent_timeout_s,
                        "verifier_timeout_sec": verifier_timeout_s,
                        "journal_path": str(journal_path),
                        "screen_rank": rank,
                        "rollout_slot": slot,
                        "effective_seed": seed,
                        "same_slot_same_seed_infra_replay": same_slot_replay,
                    },
                    "max_turns": MAX_TURNS,
                }
                if same_slot_replay:
                    append_jsonl(
                        events_path,
                        {
                            "schema_version": "formal_v21_qwen_screening_event_v1",
                            "event": "same_slot_same_seed_replay_started",
                            "status": "INFRASTRUCTURE_RECOVERY_REPLAY",
                            "screen_rank": rank,
                            "rollout_slot": slot,
                            "effective_seed": seed,
                            "task_id": candidate["task_id"],
                            "reason": "rank30/slot1 Apptainer command/lifecycle hang; exact raw output unavailable",
                            "same_slot_same_seed_infra_replay": True,
                        },
                    )
                started = time.time()
                try:
                    generated = asyncio.run(
                        generator.generate(
                            {
                                "prompts": [copy.deepcopy(prompt)],
                                "env_classes": ["termigen_screen"],
                                "env_extras": [extra],
                                "sampling_params": sampling_params(seed),
                            }
                        )
                    )
                except Exception as exc:
                    append_jsonl(
                        events_path,
                        {
                            "schema_version": "formal_v21_qwen_screening_event_v1",
                            "status": "BLOCKED_SCREENING_OUTCOME_RECOVERY",
                            "screen_rank": rank,
                            "rollout_slot": slot,
                            "effective_seed": seed,
                            "stage": "generator_exception",
                            "detail": repr(exc),
                        },
                    )
                    raise RuntimeError(
                        f"screening stopped after generator exception at rank={rank} slot={slot}; "
                        "do not resample without Supervisor review"
                    ) from exc
                if len(generated.get("instrumentation", [])) != 1 or len(generated.get("rewards", [])) != 1:
                    raise RuntimeError(f"unexpected rollout cardinality at rank={rank} slot={slot}")
                instrumentation = generated["instrumentation"][0]
                reward = float(generated["rewards"][0])
                if not math.isfinite(reward) or reward not in (0.0, 1.0):
                    raise RuntimeError(f"invalid verifier reward at rank={rank} slot={slot}: {reward!r}")
                trajectory = {
                    "initial_prompt": instrumentation.get("initial_prompt"),
                    "turn_records": instrumentation.get("turn_records", []),
                    "response_ids_sha256": canonical_sha(instrumentation.get("response_ids", [])),
                    "loss_mask_sha256": canonical_sha(instrumentation.get("loss_mask", [])),
                    "prompt_ids_sha256": canonical_sha(instrumentation.get("prompt_ids", [])),
                    "termination_reason": instrumentation.get("stop_reason"),
                }
                row = {
                    "schema_version": "formal_v21_qwen_screening_rollout_v1",
                    "screen_rank": rank,
                    "ordered_index": index,
                    "task_id": candidate["task_id"],
                    "rollout_slot": slot,
                    "rollout_id": rollout_id,
                    "effective_seed": seed,
                    "seed_provenance": "42 + (screen_rank - 1) * 8 + (rollout_slot - 1)",
                    "source_commit": SOURCE_COMMIT,
                    "task_tree_sha256": candidate["task_tree_sha256"],
                    "dockerfile_sha256": candidate["dockerfile_sha256"],
                    "sif_sha256": candidate["sif"]["sha256"],
                    "agent_timeout_sec": agent_timeout_s,
                    "verifier_timeout_sec": verifier_timeout_s,
                    "same_slot_same_seed_infra_replay": same_slot_replay,
                    "model_path": str(args.model),
                    "runtime_versions": runtime_versions,
                    "sampling_config_id": sampling_config_id,
                    "fresh_episode_reset": True,
                    "student_phase_verifier_isolated": True,
                    "tests_exposed_to_student": False,
                    "guideline_used": False,
                    "critic_calls": 0,
                    "teacher_calls": 0,
                    "model_updates": 0,
                    "turn_count": len(instrumentation.get("turn_records", [])),
                    "termination_reason": instrumentation.get("stop_reason"),
                    "verifier_reward": reward,
                    "success": reward == 1.0,
                    "valid_outcome": True,
                    "trajectory_sha256": canonical_sha(trajectory),
                    "trajectory": trajectory,
                    "elapsed_seconds": time.time() - started,
                }
                append_jsonl(ledger_path, row)
                rows[key] = row
                write_summary(summary_path, manifest, rows)
                print(
                    json.dumps(
                        {
                            "screen_rank": rank,
                            "rollout_slot": slot,
                            "task_id": candidate["task_id"],
                            "reward": reward,
                            "completed_rows": len(rows),
                        },
                        sort_keys=True,
                    ),
                    flush=True,
                )
    finally:
        if generator is not None and generator.env_executor is not None:
            generator.env_executor.shutdown(wait=True)
        if client is not None:
            try:
                asyncio.run(client.teardown())
            except Exception:
                pass
        for engine in engines:
            try:
                ray.kill(engine.inference_engine_actor, no_restart=True)
            except Exception:
                pass
        ray.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
