#!/usr/bin/env python3
"""Formal v2.2 Stage 0A.1 paired thinking-mode inference.

This runner executes only the Supervisor-authorized action-format ablation:
thinking_on versus thinking_off, both at G=4096.  It reuses the audited
Stage0AGenerator and instrumented SkyRL/vLLM path, but owns the paired seed
schedule and the two-cell ledger so that no old Stage 0A budget rows can be
silently mixed into this experiment.
"""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(REPO_ROOT / "src"))

from formal_v22_stage0a_action_format import (  # noqa: E402
    CONTEXT_LIMIT,
    HORIZON,
    ModeAwareTokenizer,
    InstrumentedInferenceEngineClient,
    Stage0AGenerator,
    _create_engines,
    _load_tasks,
    _runtime_versions,
    append_jsonl,
    file_sha256,
    install_instrumented_vllm_actor,
    load_task_timeouts,
    sampling_params,
    write_fsync_json,
)


GENERATION_BUDGET = 4096
SAFETY_MARGIN = 256
MAX_INPUT_LENGTH = CONTEXT_LIMIT - GENERATION_BUDGET - SAFETY_MARGIN
TASKS_PER_CELL = 12
ROLLOUTS_PER_TASK = 4
EXPECTED_ROLLOUTS_PER_CELL = TASKS_PER_CELL * ROLLOUTS_PER_TASK
PAIRED_SEEDS = (42, 43, 44, 45)
MODES = ("thinking_on", "thinking_off")
ENV_ID = "termigen_stage0a1"
ENV_ENTRY_POINT = "terminal_rlsd.termigen_skyrl_env:TermiGenSkyRLEnv"
PROTOCOL_COMMIT = "4b857af3c5f2bd4b95b9e6b11b26a34813f52029"


def paired_seed(dev_index: int, rollout_slot: int) -> int:
    if not 0 <= dev_index < TASKS_PER_CELL:
        raise ValueError("DEV task index out of range")
    if not 1 <= rollout_slot <= ROLLOUTS_PER_TASK:
        raise ValueError("rollout slot out of range")
    return PAIRED_SEEDS[rollout_slot - 1]


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def mode_config(mode: str) -> dict[str, Any]:
    if mode not in MODES:
        raise ValueError(f"unsupported Stage 0A.1 mode: {mode}")
    return {
        "cell_id": f"{mode}_g4096",
        "thinking_mode": mode,
        "native_enable_thinking": mode == "thinking_on",
        "generation_budget": GENERATION_BUDGET,
        "max_input_length": MAX_INPUT_LENGTH,
        "context_formula": "40960 - 4096 - 256 = 36608",
        "horizon": HORIZON,
        "seed_values": list(PAIRED_SEEDS),
        "temperature": 0.7,
        "top_p": 0.95,
        "min_p": 0.0,
        "top_k": -1,
        "stop": ["</command>", "</action>"],
        "include_stop_str_in_output": True,
    }


def register_stage0a1_environment(registry: dict[str, Any], register_fn) -> str:
    """Register the frozen env once, or safely reuse the identical spec."""

    existing = registry.get(ENV_ID)
    if existing is None:
        register_fn(id=ENV_ID, entry_point=ENV_ENTRY_POINT)
        return "registered"
    if getattr(existing, "entry_point", None) != ENV_ENTRY_POINT:
        raise RuntimeError(
            f"environment id {ENV_ID!r} is already bound to a different entry point: "
            f"{getattr(existing, 'entry_point', None)!r}"
        )
    return "reused"


def build_ablation_config(model_path: str, mode: str):
    """Build the frozen Stage 0A.1 vLLM config without old budget gating."""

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
                "max_num_batched_tokens": 4096,
                "max_num_seqs": 4,
                "gpu_memory_utilization": 0.40,
                "async_engine": True,
                "batched": False,
                "max_turns": HORIZON,
                "use_conversation_multi_turn": True,
                "thinking_mode": mode,
                "zero_reward_on_non_stop": False,
                "sampling_params": {
                    "max_generate_length": GENERATION_BUDGET,
                    "temperature": 0.7,
                    "top_p": 0.95,
                    "min_p": 0.0,
                    "top_k": -1,
                    "stop": ["</command>", "</action>"],
                    "include_stop_str_in_output": True,
                    "seed": 42,
                },
            },
            "trainer": {
                "seed": 42,
                "policy": {"model": {"path": model_path}},
                "placement": {"colocate_all": False},
            },
            "environment": {"skyrl_gym": {"max_env_workers": 1}},
        }
    )


def load_rows(path: Path) -> dict[tuple[str, int, int], dict[str, Any]]:
    rows: dict[tuple[str, int, int], dict[str, Any]] = {}
    if not path.exists():
        return rows
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        key = (str(row["thinking_mode"]), int(row["dev_index"]), int(row["rollout_slot"]))
        if key in rows:
            raise RuntimeError(f"duplicate Stage 0A.1 ledger row at line {line_number}: {key}")
        if row.get("row_status") != "COMPLETE":
            raise RuntimeError(f"incomplete row cannot be resumed: {key}")
        rows[key] = row
    return rows


def _turn_metric_counts(cell_rows: list[dict[str, Any]]) -> dict[str, Any]:
    turns = [turn for row in cell_rows for turn in row.get("turns", [])]
    parser_counts = Counter(str(turn.get("parser_class", "unknown")) for turn in turns)
    finish_counts = Counter(str(turn.get("raw_engine_finish_reason", "unknown")) for turn in turns)
    stop_cause_counts = Counter(str(turn.get("structured_generation_stop_cause", "unknown")) for turn in turns)
    think_open = 0
    think_closed = 0
    unfinished_think = 0
    for turn in turns:
        raw_sha = turn.get("raw_assistant_sha256")
        raw_text = turn.get("raw_assistant_text")
        # Raw text is normally preserved in the per-rollout journal.  Keep the
        # ledger compact and use the explicit boolean fields when available.
        if "think_open" in turn:
            opened = bool(turn["think_open"])
            closed = bool(turn.get("think_closed"))
            think_open += int(opened)
            think_closed += int(opened and closed)
            unfinished_think += int(opened and not closed)
        elif isinstance(raw_text, str):
            opened = "<think>" in raw_text.lower()
            closed = "</think>" in raw_text.lower()
            think_open += int(opened)
            think_closed += int(opened and closed)
            unfinished_think += int(opened and not closed)
        else:
            # Raw text lives in raw_assistant_outputs.jsonl; the report will
            # be augmented from that journal by finalize_stage0a1.py if needed.
            _ = raw_sha
    total_turns = len(turns)
    near_cap = sum(int(bool(turn.get("near_cap"))) for turn in turns)
    invalid = parser_counts.get("parser_invalid", 0)
    command_timeouts = sum(int(bool(row.get("command_timeout_seen"))) for row in cell_rows)
    lifecycle_failures = sum(int(row.get("unexplained_lifecycle_or_teardown_failures", 0)) for row in cell_rows)
    rewards = [float(row.get("reward", 0.0)) for row in cell_rows]
    fully_valid = sum(int(row.get("fully_parser_valid") is True) for row in cell_rows)
    return {
        "completed_rollouts": len(cell_rows),
        "expected_rollouts": EXPECTED_ROLLOUTS_PER_CELL,
        "all_model_turns": total_turns,
        "fully_parser_valid_rollouts": fully_valid,
        "fully_parser_valid_fraction": fully_valid / len(cell_rows) if cell_rows else 0.0,
        "parser_class_counts": dict(sorted(parser_counts.items())),
        "parser_invalid_turns": invalid,
        "parser_invalid_turn_fraction": invalid / total_turns if total_turns else 1.0,
        "finish_reason_counts": dict(sorted(finish_counts.items())),
        "structured_stop_cause_counts": dict(sorted(stop_cause_counts.items())),
        "near_cap_turns": near_cap,
        "near_cap_turn_fraction": near_cap / total_turns if total_turns else 1.0,
        "think_open_turns": think_open,
        "think_closed_turns": think_closed,
        "unfinished_thinking_turns": unfinished_think,
        "think_closure_rate": think_closed / think_open if think_open else 1.0,
        "command_timeout_rollouts": command_timeouts,
        "command_timeout_rollout_fraction": command_timeouts / EXPECTED_ROLLOUTS_PER_CELL,
        "unexplained_lifecycle_or_teardown_failures": lifecycle_failures,
        "reward_summary": {
            "sum": sum(rewards),
            "mean": sum(rewards) / len(rewards) if rewards else 0.0,
            "nonzero_rollouts": sum(int(value != 0.0) for value in rewards),
        },
    }


def cell_gate(cell_rows: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    metrics = _turn_metric_counts(cell_rows)
    pass_gate = bool(
        metrics["completed_rollouts"] == EXPECTED_ROLLOUTS_PER_CELL
        and metrics["fully_parser_valid_fraction"] >= 0.80
        and metrics["parser_invalid_turn_fraction"] <= 0.20
        and metrics["near_cap_turn_fraction"] <= 0.20
        and metrics["command_timeout_rollout_fraction"] <= 0.05
        and metrics["unexplained_lifecycle_or_teardown_failures"] == 0
    )
    return {
        "cell_id": f"{mode}_g4096",
        "thinking_mode": mode,
        "generation_budget": GENERATION_BUDGET,
        "thresholds": {
            "fully_parser_valid_rollout_fraction_min": 0.80,
            "parser_invalid_turn_fraction_max": 0.20,
            "near_generation_cap_turn_fraction_max": 0.20,
            "command_timeout_rollout_fraction_max": 0.05,
            "unexplained_lifecycle_or_teardown_failures_max": 0,
        },
        "pass": pass_gate,
        "reward_used_for_selection": False,
        **metrics,
    }


def _build_execution_manifest(args: argparse.Namespace, tasks: list[dict[str, Any]]) -> dict[str, Any]:
    runner_path = Path(__file__).resolve()
    base_runner = REPO_ROOT / "scripts/formal_v22_stage0a_action_format.py"
    return {
        "schema_version": "formal_v22_stage0a1_execution_manifest_v1",
        "status": "FROZEN_BEFORE_FIRST_INFERENCE",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "protocol_commit": PROTOCOL_COMMIT,
        "repo_head": args.repo_commit,
        "runner_path": str(runner_path.relative_to(REPO_ROOT)),
        "runner_sha256": file_sha256(runner_path),
        "audited_base_runner_path": str(base_runner.relative_to(REPO_ROOT)),
        "audited_base_runner_sha256": file_sha256(base_runner),
        "model_path": str(args.model),
        "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        "tokenizer_config_sha256": "d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101",
        "chat_template_sha256": "a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8",
        "task_count": len(tasks),
        "task_order": [task["task_id"] for task in tasks],
        "task_manifest_sha256": file_sha256(args.manifest),
        "modes": [mode_config(mode) for mode in MODES],
        "paired_seed_formula": "42 + rollout_slot_one_based - 1",
        "rollouts_per_cell": EXPECTED_ROLLOUTS_PER_CELL,
        "total_primary_rollouts": EXPECTED_ROLLOUTS_PER_CELL * len(MODES),
        "qwen_inference_before_manifest": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "reward_used_for_selection": False,
        "no_resampling_after_model_request": True,
    }


async def _run_cell(args: argparse.Namespace, mode: str, tasks: list[dict[str, Any]], rows: dict[tuple[str, int, int], dict[str, Any]]) -> None:
    import ray
    from skyrl_train.generators.skyrl_gym_generator import SkyRLGymGenerator
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(args.model), trust_remote_code=True, use_fast=True)
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.pad_token_id = tokenizer.eos_token_id

    cfg = build_ablation_config(str(args.model), mode)
    ray.init(
        runtime_env={
            "env_vars": {
                "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
                "VLLM_USE_V1": "1",
                "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
                "PYTHONPATH": str(REPO_ROOT / "src"),
            }
        },
        ignore_reinit_error=True,
    )
    engines = []
    client = None
    try:
        install_instrumented_vllm_actor()
        engines = _create_engines(cfg, tokenizer)
        client = InstrumentedInferenceEngineClient(engines)
        base_generator = SkyRLGymGenerator(
            generator_cfg=cfg.generator,
            skyrl_gym_cfg=cfg.environment.skyrl_gym,
            inference_engine_client=client,
            tokenizer=tokenizer,
            model_name=str(args.model),
        )
        generator = Stage0AGenerator(
            base_generator,
            client,
            GENERATION_BUDGET,
            MAX_INPUT_LENGTH,
            mode,
        )
        from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE

        for dev_index, task in enumerate(tasks):
            task_root = args.source_root / task["source_relative_path"]
            instruction = (task_root / "instruction.md").read_text(encoding="utf-8").strip()
            agent_timeout_s, verifier_timeout_s = load_task_timeouts(task_root)
            for slot in range(1, ROLLOUTS_PER_TASK + 1):
                key = (mode, dev_index, slot)
                if key in rows:
                    continue
                seed = paired_seed(dev_index, slot)
                runtime_root = args.output_root / mode / f"task_{dev_index:02d}" / f"slot_{slot:02d}"
                extra = {
                    "extra_info": {
                        "task_id": task["task_id"],
                        "task_instruction": instruction,
                        "sif_path": task["sif"]["path"],
                        "tests_path": str(task_root / "tests"),
                        "runtime_root": str(runtime_root),
                        "apptainer_path": str(args.apptainer),
                        "source_commit": "03bddac74ada2fa344df0e93b4a3ace2034294d1",
                        "sif_sha256": task["sif"]["sha256"],
                        "agent_timeout_sec": agent_timeout_s,
                        "verifier_timeout_sec": verifier_timeout_s,
                        "generation_budget": GENERATION_BUDGET,
                        "max_input_length": MAX_INPUT_LENGTH,
                        "dev_index": dev_index,
                        "rollout_slot": slot,
                        "effective_seed": seed,
                        "thinking_mode": mode,
                        "cell_id": f"{mode}_g4096",
                    },
                    "max_turns": HORIZON,
                }
                prompt = [
                    {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE},
                    {"role": "user", "content": instruction},
                ]
                started_at = datetime.now(timezone.utc).isoformat()
                try:
                    result = await generator.agent_loop(
                        prompt,
                        "termigen_stage0a1",
                        extra,
                        sampling_params(seed, GENERATION_BUDGET),
                    )
                except Exception as exc:
                    append_jsonl(
                        args.events_path,
                        {
                            "schema_version": "formal_v22_stage0a1_event_v1",
                            "event": "rollout_blocked",
                            "status": "BLOCKED_STAGE0A1_INFRA",
                            "thinking_mode": mode,
                            "dev_index": dev_index,
                            "rollout_slot": slot,
                            "effective_seed": seed,
                            "task_id": task["task_id"],
                            "started_at_utc": started_at,
                            "detail": repr(exc),
                        },
                    )
                    raise RuntimeError(
                        f"Stage 0A.1 stopped at mode={mode} dev_index={dev_index} slot={slot}; "
                        "the slot is not eligible for resampling"
                    ) from exc
                row = {
                    "schema_version": "formal_v22_stage0a1_rollout_v1",
                    "row_status": "COMPLETE",
                    "cell_id": f"{mode}_g4096",
                    "thinking_mode": mode,
                    "generation_budget": GENERATION_BUDGET,
                    "max_input_length": MAX_INPUT_LENGTH,
                    "dev_index": dev_index,
                    "task_id": task["task_id"],
                    "task_source_relative_path": task["source_relative_path"],
                    "rollout_slot": slot,
                    "effective_seed": seed,
                    "sampling_params": sampling_params(seed, GENERATION_BUDGET),
                    "sif_sha256": task["sif"]["sha256"],
                    "runtime_versions": _runtime_versions(),
                    "model_calls": 1,
                    "optimizer_updates": 0,
                    "teacher_forwards": 0,
                    "critic_calls": 0,
                    "guideline_used": False,
                    "blind_evaluation_trajectories": 0,
                    "started_at_utc": started_at,
                    "completed_at_utc": datetime.now(timezone.utc).isoformat(),
                    **result,
                }
                append_jsonl(args.ledger_path, row)
                rows[key] = row
    finally:
        if client is not None:
            try:
                await client.teardown()
            except Exception:
                pass
        try:
            ray.shutdown()
        except Exception:
            pass


def _write_summary(args: argparse.Namespace, rows: dict[tuple[str, int, int], dict[str, Any]], manifest: dict[str, Any]) -> dict[str, Any]:
    cells = [cell_gate([row for key, row in rows.items() if key[0] == mode], mode) for mode in MODES]
    complete = all(cell["completed_rollouts"] == EXPECTED_ROLLOUTS_PER_CELL for cell in cells)
    result = {
        "schema_version": "formal_v22_stage0a1_result_v1",
        "status": "STAGE0A1_COMPLETE" if complete else "BLOCKED_STAGE0A1_INCOMPLETE",
        "protocol_commit": PROTOCOL_COMMIT,
        "manifest_sha256": canonical_sha(manifest),
        "primary_rollouts": len(rows),
        "expected_primary_rollouts": EXPECTED_ROLLOUTS_PER_CELL * len(MODES),
        "cells": cells,
        "training_started": False,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "reward_used_for_selection": False,
        "secondary_g8192_authorized": False,
    }
    write_fsync_json(args.summary_path, result)
    return result


async def run_async(args: argparse.Namespace) -> dict[str, Any]:
    args.output_root.mkdir(parents=True, exist_ok=True)
    args.ledger_path = args.output_root / "formal_v22_stage0a1_rollouts.jsonl"
    args.events_path = args.output_root / "formal_v22_stage0a1_events.jsonl"
    args.manifest_path = args.output_root / "formal_v22_stage0a1_execution_manifest.json"
    args.summary_path = args.output_root / "formal_v22_stage0a1_summary.json"
    tasks = _load_tasks(args.manifest)
    rows = load_rows(args.ledger_path)
    if not args.manifest_path.exists():
        manifest = _build_execution_manifest(args, tasks)
        write_fsync_json(args.manifest_path, manifest)
    manifest = json.loads(args.manifest_path.read_text(encoding="utf-8"))
    if manifest.get("status") != "FROZEN_BEFORE_FIRST_INFERENCE":
        raise RuntimeError("execution manifest is not frozen")
    from skyrl_gym.envs import register
    from skyrl_gym.envs.registration import registry

    registration_status = register_stage0a1_environment(registry, register)
    modes = (args.only_mode,) if args.only_mode else MODES
    for mode in modes:
        await _run_cell(args, mode, tasks, rows)
        _write_summary(args, rows, manifest)
    result = _write_summary(args, rows, manifest)
    result["environment_registration"] = registration_status
    write_fsync_json(args.summary_path, result)
    return result


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--repo-commit", required=True)
    parser.add_argument("--only-mode", choices=MODES, default=None)
    return parser


if __name__ == "__main__":
    args = build_arg_parser().parse_args()
    os.environ.update(
        {
            "VLLM_USE_V1": "1",
            "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
            "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
            "VLLM_USE_RAY_SPMD_WORKER": "1",
            "VLLM_USE_RAY_COMPILED_DAG": "0",
            "VLLM_RAY_PER_WORKER_GPUS": "1",
            "RAY_TMPDIR": "/mnt/data/ywj/fv22rt",
        }
    )
    result = asyncio.run(run_async(args))
    print(json.dumps(result, indent=2, sort_keys=True))
