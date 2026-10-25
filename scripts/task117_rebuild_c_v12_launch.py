#!/usr/bin/env python3
"""Create private v12 runtime directories and invoke its production Trainer path."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any


RUN_ID = "task117-rebuild-c-v12-seed17-five-updates"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
TASK_ROOT = Path("/mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates")
MANIFEST_NAME = "TASK117_REBUILD_C_V12_CONFIG_MANIFEST.json"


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
        raise ValueError("v12 checkout has no full execution commit")
    if subprocess.check_output(
        ["git", "-C", str(PROJECT_ROOT), "status", "--porcelain"], text=True
    ).strip():
        raise RuntimeError("v12 execution checkout must be clean")
    return commit


def _load_config(config_path: Path) -> dict[str, Any]:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    manifest_path = config_path.parent / MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    commit = _current_commit()
    task86 = config.get("task86")
    if not isinstance(task86, dict):
        raise ValueError("resolved config has no Task86 mapping")
    budget = task86.get("training_budget")
    runtime = task86.get("training_runtime")
    if not isinstance(budget, dict) or not isinstance(runtime, dict):
        raise ValueError("resolved config has no budget/runtime mappings")
    if (
        manifest.get("schema") != "task117_rebuild_c_v12_config_manifest_v1"
        or manifest.get("run_id") != RUN_ID
        or manifest.get("resolved_config_path") != str(config_path)
        or manifest.get("resolved_config_sha256") != _sha256(config_path)
        or manifest.get("execution_commit") != commit
        or manifest.get("entropy_metric_contract")
        != "sequence_parallel_full_sequence_entropy_diagnostic_v1"
    ):
        raise ValueError("v12 config does not match its independent manifest")
    if (
        budget.get("run_id") != RUN_ID
        or runtime.get("run_id") != RUN_ID
        or task86.get("execution_commit") != commit
        or task86.get("project_root") != str(PROJECT_ROOT)
        or PROJECT_ROOT != TASK_ROOT / f"code_{commit[:7]}"
    ):
        raise ValueError("v12 run identity is not bound to this execution checkout")
    if (
        int(runtime.get("max_optimizer_updates", -1)) != 5
        or int(runtime.get("max_rollouts", -1)) != 80
        or budget.get("expected_updates") != 5
        or budget.get("expected_rollouts") != 80
    ):
        raise ValueError("v12 must preserve the frozen 5-update / 80-rollout budget")
    if task86.get("model_path") != "/dev/shm/rlsd_task117_rebuild":
        raise ValueError("v12 must use the rebuilt Task117 model path")
    if task86.get("pythonpath_roots", [None])[0] != str(PROJECT_ROOT / "src"):
        raise ValueError("v12 PYTHONPATH must begin with this checkout's src directory")
    for key, value in (
        ("claim_created", False),
        ("gpu_used", False),
        ("model_loaded", False),
    ):
        if manifest.get(key) is not value:
            raise ValueError(f"v12 prelaunch manifest must record {key}=false")
    return config


def _token_context_summary(config: dict[str, Any]) -> dict[str, int | str]:
    task86 = config["task86"]
    trainer = config["trainer"]
    generator = config["generator"]
    critic = config["turn_credit"]["critic"]
    model_path = Path(trainer["policy"]["model"]["path"]).resolve(strict=True)
    if model_path != Path(task86["model_path"]).resolve(strict=True):
        raise ValueError("Student/Task86 initialization model paths differ")
    model_config = json.loads((model_path / "config.json").read_text(encoding="utf-8"))
    context_len = model_config.get("max_position_embeddings")
    if type(context_len) is not int or context_len < 1:
        raise ValueError("model config has no valid max_position_embeddings")
    student_input = int(generator.get("max_input_length", trainer["max_prompt_length"]))
    student_output = int(generator["sampling_params"]["max_generate_length"])
    teacher_input = int(trainer["max_prompt_length"])
    critic_input = int(critic.get("max_input_length", generator["max_input_length"]))
    critic_output = int(config["turn_credit"]["critic_max_output_tokens"])
    budgets = {
        "student_prompt_plus_action": student_input + student_output,
        "teacher_prompt_plus_sampled_action": teacher_input + student_output,
        "critic_prompt_plus_json_output": critic_input + critic_output,
    }
    if any(value > context_len for value in budgets.values()):
        raise ValueError(f"configured prompts/outputs exceed model context {context_len}: {budgets}")
    return {"model_context_tokens": context_len, **budgets}


def _ensure_runtime_directories(config: dict[str, Any]) -> list[dict[str, Any]]:
    runtime = config["task86"]["training_runtime"]
    paths = [Path(runtime[key]) for key in ("run_root", "ipc_parent", "tmp_parent")]
    resolved = [path.resolve(strict=False) for path in paths]
    if any(not path.is_absolute() or path.is_symlink() for path in paths):
        raise ValueError("v12 runtime directories must be absolute and not symlinks")
    if len(set(resolved)) != len(resolved):
        raise ValueError("v12 runtime directories must be distinct")
    for index, path in enumerate(resolved):
        if any(path in other.parents or other in path.parents for other in resolved[index + 1 :]):
            raise ValueError("v12 runtime paths must not contain one another")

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
    if config_path.parent != (TASK_ROOT / "artifacts").resolve(strict=False):
        raise ValueError("v12 resolved config is outside its independent artifact directory")
    config = _load_config(config_path)
    context = _token_context_summary(config)
    directories = _ensure_runtime_directories(config)
    print("TASK117_V12_CONTEXT=" + json.dumps(context, sort_keys=True), flush=True)
    print("TASK117_V12_RUNTIME_DIRECTORIES=" + json.dumps(directories, sort_keys=True), flush=True)
    print(
        "TASK117_V12_PREFLIGHT_FLAGS="
        + json.dumps({"claim_created": False, "gpu_used": False, "model_loaded": False}, sort_keys=True),
        flush=True,
    )

    pythonpath_roots = [
        str(Path(root).resolve(strict=True)) for root in config["task86"]["pythonpath_roots"]
    ]
    trainer = PROJECT_ROOT / "scripts" / "turn_credit_pilot_train.py"
    if not trainer.is_file():
        raise FileNotFoundError(f"v12 production Trainer is missing: {trainer}")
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
    completed = subprocess.run(argv, cwd=pythonpath_roots[2], env=env, check=False)
    if args.startup_check and completed.returncode == 0:
        print(
            "TASK117_V12_STARTUP_STATUS=PASS"
            " claim_created=false gpu_used=false model_loaded=false",
            flush=True,
        )
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
