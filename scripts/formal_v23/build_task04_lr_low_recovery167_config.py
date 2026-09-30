#!/usr/bin/env python3
"""Build the Protocol 167 LOW config with operational-only path changes."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from build_task04_lr_low_recovery166_config import (
    ALLOWED_JSON_POINTERS,
    EXPECTED_BASE_CONFIG_SHA256,
    json_pointer_diff,
)


RECOVERY_NAMESPACE = "lr_low_recovery167"
TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def expected_operational_values(root: Path = TASK04_ROOT) -> dict[str, str]:
    run = root / "runs" / RECOVERY_NAMESPACE
    return {
        "/trainer/ckpt_path": str(run / "checkpoints"),
        "/trainer/export_path": str(run / "exports"),
        "/trainer/project_name": "formal_v23_task04_grpo_lr_lr_low_recovery167",
        "/trainer/run_name": "task04_grpo_lr_lr_low_recovery167_seed17_u10",
        "/trainer/turn_credit/accounting_path": str(run / "metrics/accounting.jsonl"),
        "/trainer/turn_credit/optimizer_event_path": str(run / "metrics/optimizer_steps.jsonl"),
        "/trainer/turn_credit/provenance_path": str(run / "metrics/provenance.jsonl"),
    }


def build_recovery_config(base: dict[str, Any], root: Path = TASK04_ROOT) -> tuple[dict[str, Any], dict[str, Any]]:
    recovery = copy.deepcopy(base)
    for pointer, value in expected_operational_values(root).items():
        parts = [part.replace("~1", "/").replace("~0", "~") for part in pointer.split("/")[1:]]
        node: Any = recovery
        for part in parts[:-1]:
            node = node[part]
        node[parts[-1]] = value

    observed = tuple(sorted(json_pointer_diff(base, recovery)))
    allowed = tuple(sorted(ALLOWED_JSON_POINTERS))
    if observed != allowed:
        raise ValueError(f"recovery config diff is not the exact operational allowlist: {observed}")
    if recovery["trainer"]["policy"]["optimizer_config"]["lr"] != 5e-7:
        raise ValueError("frozen LR changed")
    if recovery["trainer"]["seed"] != 17:
        raise ValueError("frozen seed changed")
    if recovery["trainer"]["turn_credit"]["checkpoint_steps"] != [10]:
        raise ValueError("final-only U10 checkpoint schedule changed")
    if recovery["data"]["train_data"] != base["data"]["train_data"]:
        raise ValueError("training data changed")
    if recovery["generator"]["max_turns"] != 8 or recovery["generator"]["n_samples_per_prompt"] != 4:
        raise ValueError("H8/four-rollout config changed")

    report = {
        "status": "TASK04_RECOVERY167_CONFIG_ALLOWLIST_PASS",
        "protocol": 167,
        "base_config_sha256": None,
        "recovery_config_sha256": None,
        "recovery_namespace": RECOVERY_NAMESPACE,
        "allowed_json_pointer_paths": list(allowed),
        "observed_json_pointer_diff": list(observed),
        "exact_allowlist_match": True,
        "scientific_identity": {
            "model_path": recovery["trainer"]["policy"]["model"]["path"],
            "learning_rate": recovery["trainer"]["policy"]["optimizer_config"]["lr"],
            "seed": recovery["trainer"]["seed"],
            "max_turns": recovery["generator"]["max_turns"],
            "rollouts_per_prompt": recovery["generator"]["n_samples_per_prompt"],
            "checkpoint_steps": recovery["trainer"]["turn_credit"]["checkpoint_steps"],
            "train_data": recovery["data"]["train_data"],
            "optimizer": recovery["trainer"]["policy"]["optimizer_config"],
            "sampling": recovery["generator"],
        },
    }
    return recovery, report


def write_exclusive(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    dirfd = os.open(path.parent, os.O_RDONLY)
    os.fsync(dirfd)
    os.close(dirfd)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-config", type=Path, required=True)
    parser.add_argument("--output-config", type=Path, required=True)
    parser.add_argument("--output-diff", type=Path, required=True)
    parser.add_argument("--task04-root", type=Path, default=TASK04_ROOT)
    args = parser.parse_args()
    base_bytes = args.base_config.read_bytes()
    if sha256_bytes(base_bytes) != EXPECTED_BASE_CONFIG_SHA256:
        raise SystemExit("frozen base LR-LOW config SHA mismatch")
    recovery, report = build_recovery_config(json.loads(base_bytes), args.task04_root)
    config_bytes = (json.dumps(recovery, sort_keys=True, indent=2) + "\n").encode()
    report["base_config_sha256"] = sha256_bytes(base_bytes)
    report["recovery_config_sha256"] = sha256_bytes(config_bytes)
    diff_bytes = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    write_exclusive(args.output_config, config_bytes)
    write_exclusive(args.output_diff, diff_bytes)
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
