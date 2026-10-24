#!/usr/bin/env python3
"""Initialize private v7 runtime paths, then invoke the production Trainer."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any


EXPECTED_RUN_ID = "task117-rebuild-c-v7-seed17-five-updates"
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    task86 = config.get("task86")
    if not isinstance(task86, dict):
        raise ValueError("resolved config must contain a Task86 mapping")
    budget = task86.get("training_budget")
    runtime = task86.get("training_runtime")
    if not isinstance(budget, dict) or not isinstance(runtime, dict):
        raise ValueError("resolved config must contain Task86 budget and runtime mappings")
    if budget.get("run_id") != EXPECTED_RUN_ID or runtime.get("run_id") != EXPECTED_RUN_ID:
        raise ValueError("resolved config is not bound to the independent Task117 v7 run ID")
    if task86.get("project_root") != str(PROJECT_ROOT):
        raise ValueError("resolved config project_root does not match this v7 checkout")
    if int(runtime.get("max_optimizer_updates", -1)) != 5 or int(runtime.get("max_rollouts", -1)) != 80:
        raise ValueError("v7 runtime budget must remain capped at 5 updates / 80 rollouts")
    if config.get("turn_credit", {}).get("critic_max_output_tokens") != 256:
        raise ValueError("v7 Critic output budget must be 256 tokens")
    if config.get("turn_credit", {}).get("critic", {}).get("max_tokens_per_trajectory") != 256:
        raise ValueError("v7 per-trajectory Critic output budget must be 256 tokens")
    return config


def _ensure_runtime_directories(config: dict[str, Any]) -> list[dict[str, Any]]:
    runtime = config["task86"]["training_runtime"]
    paths = [Path(runtime[key]) for key in ("run_root", "ipc_parent", "tmp_parent")]
    if any(not path.is_absolute() for path in paths):
        raise ValueError("all v7 runtime directories must be absolute paths")
    if any(path.is_symlink() for path in paths):
        raise ValueError("refusing symlink runtime directory")
    resolved = [path.resolve(strict=False) for path in paths]
    if len(set(resolved)) != len(resolved):
        raise ValueError("v7 runtime directory paths must be distinct")
    for index, path in enumerate(resolved):
        if any(path in other.parents or other in path.parents for other in resolved[index + 1 :]):
            raise ValueError("v7 runtime directories must not contain one another")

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
    directory_records = _ensure_runtime_directories(config)
    print(
        "TASK117_REBUILD_C_V7_RUNTIME_DIRECTORIES="
        + json.dumps(directory_records, sort_keys=True),
        flush=True,
    )

    pythonpath_roots = [str(Path(root).resolve(strict=True)) for root in config["task86"]["pythonpath_roots"]]
    if not pythonpath_roots or Path(pythonpath_roots[0]) != (PROJECT_ROOT / "src").resolve(strict=True):
        raise ValueError("v7 PYTHONPATH must begin with this checkout's src directory")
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
