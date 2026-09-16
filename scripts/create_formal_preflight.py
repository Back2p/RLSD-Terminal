#!/usr/bin/env python3
"""Capture the non-outcome Task 11 preflight evidence on the server."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def command(argv: list[str]) -> str:
    try:
        return subprocess.check_output(argv, text=True, stderr=subprocess.STDOUT).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        return f"COMMAND_FAILED: {exc}"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    files = [
        args.project / "data/formal_train_tasks.jsonl",
        args.project / "data/formal_heldout_tasks.jsonl",
        args.project / "data/formal_oracle_guidelines.jsonl",
        args.project / "data/formal_training_schedule.json",
        args.project / "experiments/formal_poc_v1/baseline_config.json",
        args.project / "experiments/formal_poc_v1/rlsd_config.json",
        args.project / "scripts/analyze_formal_poc.py",
        args.project / "scripts/check_formal_config_equivalence.py",
        args.project / "scripts/make_formal_training_dataset.py",
        args.project / "scripts/formal_eval_rollouts.py",
    ]
    missing = [str(path) for path in files if not path.is_file()]
    if missing:
        raise FileNotFoundError("preflight files missing: " + ", ".join(missing))

    train = read_jsonl(args.project / "data/formal_train_tasks.jsonl")
    heldout = read_jsonl(args.project / "data/formal_heldout_tasks.jsonl")
    oracle = read_jsonl(args.project / "data/formal_oracle_guidelines.jsonl")
    schedule = json.loads((args.project / "data/formal_training_schedule.json").read_text())
    train_ids = {row["task_id"] for row in train}
    heldout_ids = {row["task_id"] for row in heldout}
    assert len(train_ids) == 6 and len(heldout_ids) == 8 and not train_ids & heldout_ids
    assert {row["task_id"] for row in oracle} == train_ids
    for seed in schedule["seeds"]:
        rows = schedule["schedules"][str(seed)]
        assert len(rows) == 20
        assert all(len(row["task_ids"]) == 4 and len(set(row["task_ids"])) == 4 for row in rows)
        assert all(set(row["task_ids"]) <= train_ids for row in rows)

    versions: dict[str, Any] = {
        "python": command([os.sys.executable, "--version"]),
        "ray": None,
        "torch": None,
        "vllm": None,
    }
    import ray
    import torch
    import vllm

    versions.update({"ray": ray.__version__, "torch": torch.__version__, "vllm": vllm.__version__})
    tokenizer_info: dict[str, Any]
    try:
        from transformers import AutoTokenizer

        tokenizer = AutoTokenizer.from_pretrained(str(args.model), trust_remote_code=True, use_fast=True)
        tokenizer_info = {
            "name_or_path": tokenizer.name_or_path,
            "class": type(tokenizer).__name__,
            "vocab_size": len(tokenizer),
            "chat_template_present": tokenizer.chat_template is not None,
            "pad_token_id": tokenizer.pad_token_id,
            "eos_token_id": tokenizer.eos_token_id,
        }
    except Exception as exc:  # pragma: no cover - environment-specific diagnostics
        tokenizer_info = {"error": f"{type(exc).__name__}: {exc}"}

    payload = {
        "status": "PASS",
        "repo_head": command(["git", "rev-parse", "HEAD"]) if (args.project / ".git").exists() else "copied_runtime_project",
        "files_sha256": {str(path.relative_to(args.project)): sha256(path) for path in files},
        "versions": versions,
        "tokenizer": tokenizer_info,
        "model_path": str(args.model),
        "model_exists": args.model.is_dir(),
        "task_counts": {"train": len(train_ids), "heldout": len(heldout_ids), "staged": len(list((args.root / "tasks").glob("task_*")))},
        "schedule_seeds": schedule["seeds"],
        "gpu_list": command(["nvidia-smi", "-L"]),
        "gpu_memory_snapshot": command(
            ["nvidia-smi", "--query-gpu=index,memory.used,memory.total", "--format=csv,noheader,nounits"]
        ),
        "user_process_snapshot": command(["ps", "-eo", "user,pid,stat,etime,cmd"]),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "output": str(args.output.resolve())}, sort_keys=True))


if __name__ == "__main__":
    main()
