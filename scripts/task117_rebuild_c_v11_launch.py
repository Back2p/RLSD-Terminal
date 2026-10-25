#!/usr/bin/env python3
"""Prepare runtime directories and invoke the production v11 Trainer path."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any


EXPECTED_RUN_ID = "task117-rebuild-c-v11-seed17-five-updates"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
CRITIC_OUTPUT_TOKENS = 1024
TEACHER_MICROBATCH_SIZE = 1
STUDENT_BACKWARD_MICROBATCH_SIZE = 1
MANIFEST_NAME = "TASK117_REBUILD_C_V11_GATE_FIX_CONFIG_MANIFEST.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _current_commit() -> str:
    commit = subprocess.check_output(
        ["git", "-C", str(PROJECT_ROOT), "rev-parse", "HEAD"], text=True
    ).strip()
    if len(commit) != 40 or any(char not in "0123456789abcdef" for char in commit):
        raise ValueError("v11 checkout has no full execution commit")
    if subprocess.check_output(
        ["git", "-C", str(PROJECT_ROOT), "status", "--porcelain"], text=True
    ).strip():
        raise RuntimeError("v11 execution checkout must be clean")
    return commit


def _load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    manifest_path = path.parent / MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    config_sha = _sha256(path)
    if (
        manifest.get("schema") != "task117_rebuild_c_v11_gatefix_config_manifest_v1"
        or manifest.get("run_id") != EXPECTED_RUN_ID
        or manifest.get("resolved_config_path") != str(path)
        or manifest.get("resolved_config_sha256") != config_sha
        or manifest.get("teacher_progress_contract")
        != "teacher_scored_microbatch_plus_real_dummy_forward_counts_v1"
    ):
        raise ValueError("v11 resolved config does not match its frozen manifest")
    task86 = config.get("task86")
    if not isinstance(task86, dict):
        raise ValueError("resolved config must contain a Task86 mapping")
    budget = task86.get("training_budget")
    runtime = task86.get("training_runtime")
    if not isinstance(budget, dict) or not isinstance(runtime, dict):
        raise ValueError("resolved config must contain Task86 budget and runtime mappings")
    if budget.get("run_id") != EXPECTED_RUN_ID or runtime.get("run_id") != EXPECTED_RUN_ID:
        raise ValueError("resolved config is not bound to the independent Task117 v11 run ID")
    commit = _current_commit()
    if task86.get("execution_commit") != commit:
        raise ValueError("resolved config execution_commit differs from the v11 checkout")
    if manifest.get("execution_commit") != commit:
        raise ValueError("v11 manifest execution_commit differs from the v11 checkout")
    if task86.get("project_root") != str(PROJECT_ROOT):
        raise ValueError("resolved config project_root does not match this v11 checkout")
    if int(runtime.get("max_optimizer_updates", -1)) != 5 or int(runtime.get("max_rollouts", -1)) != 80:
        raise ValueError("v11 runtime budget must remain capped at 5 updates / 80 rollouts")
    credit = config.get("turn_credit", {})
    if credit.get("critic_max_output_tokens") != CRITIC_OUTPUT_TOKENS:
        raise ValueError("v11 Critic output budget must remain 1024 tokens")
    if credit.get("critic", {}).get("max_tokens_per_trajectory") != CRITIC_OUTPUT_TOKENS:
        raise ValueError("v11 per-trajectory Critic output budget must remain 1024 tokens")
    if credit.get("max_critic_invalid_ratio") != 0.05:
        raise ValueError("v11 must preserve the frozen 0.05 Critic-invalid threshold")
    if config.get("generator", {}).get("gpu_memory_utilization") != 0.4:
        raise ValueError("v11 Student GPU memory budget must remain 0.40")
    if credit.get("critic", {}).get("gpu_memory_utilization") != 0.5:
        raise ValueError("v11 Critic GPU memory budget must remain 0.50")
    rlsd = config.get("trainer", {}).get("terminal_rlsd", {})
    if (
        rlsd.get("enabled") is not True
        or rlsd.get("teacher_forward_microbatch_size") != TEACHER_MICROBATCH_SIZE
        or rlsd.get("student_backward_microbatch_size") != STUDENT_BACKWARD_MICROBATCH_SIZE
    ):
        raise ValueError("v11 must keep RLSD and one-Turn Teacher/Student chunks")
    if task86.get("model_path") != "/dev/shm/rlsd_task117_rebuild":
        raise ValueError("v11 must use the reconstructed Task117 model path")
    return config


def _token_context_summary(config: dict[str, Any]) -> dict[str, int | str]:
    task86 = config["task86"]
    trainer = config["trainer"]
    generator = config["generator"]
    critic = config["turn_credit"]["critic"]
    critic_output = int(config["turn_credit"]["critic_max_output_tokens"])
    student_output = int(generator["sampling_params"]["max_generate_length"])
    model_path = Path(trainer["policy"]["model"]["path"]).resolve(strict=True)
    if str(model_path) != str(Path(task86["model_path"]).resolve(strict=True)):
        raise ValueError("Task86, Student, Teacher and inference model paths are not aligned")
    model_config = json.loads((model_path / "config.json").read_text(encoding="utf-8"))
    context_len = model_config.get("max_position_embeddings")
    if type(context_len) is not int or context_len < 1:
        raise ValueError("model config has no valid max_position_embeddings")
    student_input = int(generator.get("max_input_length", trainer["max_prompt_length"]))
    teacher_input = int(trainer["max_prompt_length"])
    critic_input = int(critic.get("max_input_length", max(4096, int(generator["max_input_length"]))))
    used = {
        "student_prompt_plus_action": student_input + student_output,
        "teacher_prompt_plus_sampled_action": teacher_input + student_output,
        "critic_prompt_plus_json_output": critic_input + critic_output,
    }
    if any(total > context_len for total in used.values()):
        raise ValueError(f"configured prompt/output exceeds model context {context_len}: {used}")
    return {
        "model_path": str(model_path),
        "model_context_tokens": context_len,
        "student_output_tokens_per_turn": student_output,
        "critic_output_tokens_per_trajectory": critic_output,
        **used,
    }


def _ensure_runtime_directories(config: dict[str, Any]) -> list[dict[str, Any]]:
    runtime = config["task86"]["training_runtime"]
    paths = [Path(runtime[key]) for key in ("run_root", "ipc_parent", "tmp_parent")]
    if any(not path.is_absolute() for path in paths):
        raise ValueError("all v11 runtime directories must be absolute paths")
    if any(path.is_symlink() for path in paths):
        raise ValueError("refusing symlink runtime directory")
    resolved = [path.resolve(strict=False) for path in paths]
    if len(set(resolved)) != len(resolved):
        raise ValueError("v11 runtime directory paths must be distinct")
    for index, path in enumerate(resolved):
        if any(path in other.parents or other in path.parents for other in resolved[index + 1 :]):
            raise ValueError("v11 runtime directory paths must not contain one another")

    sys.path.insert(0, str(PROJECT_ROOT / "src"))
    from terminal_rlsd.task159_smoke import audit_private_runtime_directory

    records: list[dict[str, Any]] = []
    for path in resolved:
        if not path.exists():
            previous_umask = os.umask(0o077)
            try:
                path.mkdir(mode=0o700, parents=True, exist_ok=False)
            except FileExistsError:
                pass
            finally:
                os.umask(previous_umask)
        record = audit_private_runtime_directory(path)
        record["path"] = str(path)
        records.append(record)
    return records


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--startup-check", action="store_true")
    mode.add_argument("--train", action="store_true")
    parser.add_argument("--resolved-config", type=Path, required=True)
    args = parser.parse_args()

    config_path = args.resolved_config.resolve(strict=True)
    config = _load_config(config_path)
    context_summary = _token_context_summary(config)
    directory_records = _ensure_runtime_directories(config)
    print("TASK117_REBUILD_C_V11_CONTEXT_BUDGET=" + json.dumps(context_summary, sort_keys=True), flush=True)
    print("TASK117_REBUILD_C_V11_RUNTIME_DIRECTORIES=" + json.dumps(directory_records, sort_keys=True), flush=True)

    pythonpath_roots = [
        str(Path(root).resolve(strict=True)) for root in config["task86"]["pythonpath_roots"]
    ]
    if not pythonpath_roots or Path(pythonpath_roots[0]) != (PROJECT_ROOT / "src").resolve(strict=True):
        raise ValueError("v11 PYTHONPATH must begin with this checkout's src directory")
    trainer = PROJECT_ROOT / "scripts" / "turn_credit_pilot_train.py"
    if not trainer.is_file():
        raise FileNotFoundError(f"production Trainer entry is missing: {trainer}")

    env = os.environ.copy()
    env.update(
        {
            "PYTHONPATH": os.pathsep.join(pythonpath_roots),
            "PYTHONUNBUFFERED": "1",
            "PYTHONNOUSERSITE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_HUB_OFFLINE": "1",
        }
    )
    argv = [sys.executable, str(trainer)]
    if args.startup_check:
        argv.append("--startup-check")
    argv.extend(["--resolved-config", str(config_path)])
    return subprocess.run(argv, cwd=pythonpath_roots[2], env=env, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
