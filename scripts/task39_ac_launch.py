#!/usr/bin/env python3
"""Task39 production launcher: private dirs + exact Trainer startup/train argv."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TRAINER = PROJECT_ROOT / "scripts" / "turn_credit_pilot_train.py"


def _private_runtime_dirs(config: dict[str, Any]) -> list[dict[str, Any]]:
    runtime = config["task86"]["training_runtime"]
    paths = [Path(runtime[key]) for key in ("run_root", "ipc_parent", "tmp_parent")]
    resolved = [path.resolve(strict=False) for path in paths]
    if any(not path.is_absolute() or path.is_symlink() for path in paths):
        raise ValueError("Task39 runtime directories must be absolute non-symlink paths")
    if len(set(resolved)) != len(resolved):
        raise ValueError("Task39 runtime directories must be distinct")
    for index, path in enumerate(resolved):
        if any(path in other.parents or other in path.parents for other in resolved[index + 1 :]):
            raise ValueError("Task39 runtime directories must not contain one another")

    sys.path.insert(0, str(PROJECT_ROOT / "src"))
    from terminal_rlsd.task159_smoke import audit_private_runtime_directory

    records = []
    previous_umask = os.umask(0o077)
    try:
        for path in resolved:
            if not path.exists():
                path.mkdir(mode=0o700, parents=True, exist_ok=False)
            record = audit_private_runtime_directory(path)
            record["path"] = str(path)
            records.append(record)
    finally:
        os.umask(previous_umask)
    return records


def _context_budget(config: dict[str, Any]) -> dict[str, int]:
    model_path = Path(config["task86"]["model_path"]).resolve(strict=True)
    if Path(config["trainer"]["policy"]["model"]["path"]).resolve(strict=True) != model_path:
        raise RuntimeError("Task39 Student and Task86 model paths differ")
    model_cfg = json.loads((model_path / "config.json").read_text(encoding="utf-8"))
    context = model_cfg.get("max_position_embeddings")
    if type(context) is not int or context < 1:
        raise ValueError("Task39 R0 model config has no valid context length")
    generator = config["generator"]
    turn_credit = config["turn_credit"]
    trainer = config["trainer"]
    student_input = int(generator.get("max_input_length", trainer["max_prompt_length"]))
    student_output = int(generator["sampling_params"]["max_generate_length"])
    teacher_input = int(trainer["max_prompt_length"])
    critic_input = int(turn_credit["critic"].get("max_input_length", generator["max_input_length"]))
    critic_output = int(turn_credit["critic_max_output_tokens"])
    budgets = {
        "student_prompt_plus_action": student_input + student_output,
        "teacher_prompt_plus_sampled_action": teacher_input + student_output,
        "critic_prompt_plus_json_output": critic_input + critic_output,
    }
    if any(value > context for value in budgets.values()):
        raise ValueError(f"Task39 configured prompt/output budgets exceed model context={context}: {budgets}")
    return {"model_context_tokens": context, **budgets}


def launch(config_path: Path, *, mode: str) -> int:
    if mode not in {"startup-check", "train"}:
        raise ValueError("unknown Task39 launcher mode")
    config_path = config_path.resolve(strict=True)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if config.get("task39", {}).get("schema") != "task39_matched_ac_contract_v1":
        raise ValueError("Task39 launcher received a non-Task39 resolved config")
    if Path(config["task86"]["project_root"]).resolve(strict=True) != PROJECT_ROOT.resolve(strict=True):
        raise RuntimeError("Task39 config is bound to another execution checkout")
    if config["task86"]["execution_commit"] != subprocess.check_output(
        ["git", "-C", str(PROJECT_ROOT), "rev-parse", "HEAD"], text=True
    ).strip():
        raise RuntimeError("Task39 launcher checkout differs from its frozen execution commit")

    dirs = _private_runtime_dirs(config)
    context = _context_budget(config)
    roots = [str(Path(root).resolve(strict=True)) for root in config["task86"]["pythonpath_roots"]]
    if roots[0] != str((PROJECT_ROOT / "src").resolve(strict=True)):
        raise RuntimeError("Task39 PYTHONPATH does not start with the frozen checkout src")
    if Path.cwd().resolve(strict=True) != Path(roots[2]).resolve(strict=True):
        raise RuntimeError("Task39 launcher cwd differs from the frozen SkyRL checkout")
    if not TRAINER.is_file():
        raise FileNotFoundError(TRAINER)

    env = os.environ.copy()
    env.update(
        {
            "PYTHONPATH": os.pathsep.join(roots),
            "PYTHONUNBUFFERED": "1",
            "PYTHONNOUSERSITE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_HUB_OFFLINE": "1",
            "VLLM_USE_V1": "1",
            "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
            "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
            "VLLM_USE_RAY_SPMD_WORKER": "1",
            "VLLM_USE_RAY_COMPILED_DAG": "0",
            "VLLM_RAY_PER_WORKER_GPUS": "1",
        }
    )
    print("TASK39_CONTEXT_BUDGET=" + json.dumps(context, sort_keys=True), flush=True)
    print("TASK39_PRIVATE_RUNTIME_DIRECTORIES=" + json.dumps(dirs, sort_keys=True), flush=True)
    print(
        "TASK39_LAUNCH_FLAGS="
        + json.dumps({"mode": mode, "claim_created": False, "ray_started_by_launcher": False}, sort_keys=True),
        flush=True,
    )
    argv = [sys.executable, str(TRAINER)]
    if mode == "startup-check":
        argv.append("--startup-check")
    argv.extend(["--resolved-config", str(config_path)])
    completed = subprocess.run(argv, cwd=roots[2], env=env, check=False)
    return int(completed.returncode)


def main() -> None:
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--startup-check", action="store_true")
    modes.add_argument("--train", action="store_true")
    parser.add_argument("--resolved-config", type=Path, required=True)
    args = parser.parse_args()
    mode = "startup-check" if args.startup_check else "train"
    raise SystemExit(launch(args.resolved_config, mode=mode))


if __name__ == "__main__":
    main()
