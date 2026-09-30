#!/usr/bin/env python3
"""Build and audit the Protocol 166 LR-LOW recovery config.

Only operational output/run-label JSON pointers may differ from the frozen
LR-LOW config. This module is model-free and writes outputs exclusively.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
from typing import Any


EXPECTED_BASE_CONFIG_SHA256 = (
    "5225bcaabd8f142548d76e0f973d35263186b8d0008e7537af7f2bea276d343d"
)
RECOVERY_NAMESPACE = "lr_low_recovery166"
TASK04_ROOT = Path(
    "/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01"
)
ALLOWED_JSON_POINTERS = (
    "/trainer/ckpt_path",
    "/trainer/export_path",
    "/trainer/project_name",
    "/trainer/run_name",
    "/trainer/turn_credit/accounting_path",
    "/trainer/turn_credit/optimizer_event_path",
    "/trainer/turn_credit/provenance_path",
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _pointer(path: str, key: str) -> str:
    escaped = key.replace("~", "~0").replace("/", "~1")
    return f"{path}/{escaped}"


def json_pointer_diff(left: Any, right: Any, path: str = "") -> tuple[str, ...]:
    if isinstance(left, dict) and isinstance(right, dict):
        result: list[str] = []
        for key in sorted(set(left) | set(right)):
            child = _pointer(path, str(key))
            if key not in left or key not in right:
                result.append(child)
            else:
                result.extend(json_pointer_diff(left[key], right[key], child))
        return tuple(result)
    if isinstance(left, list) and isinstance(right, list):
        if len(left) != len(right):
            return (path or "/",)
        result = []
        for index, (old, new) in enumerate(zip(left, right)):
            result.extend(json_pointer_diff(old, new, f"{path}/{index}"))
        return tuple(result)
    return () if left == right else (path or "/",)


def _set_pointer(document: dict[str, Any], pointer: str, value: Any) -> None:
    parts = [part.replace("~1", "/").replace("~0", "~") for part in pointer.split("/")[1:]]
    node: Any = document
    for part in parts[:-1]:
        node = node[part]
    node[parts[-1]] = value


def expected_operational_values(root: Path = TASK04_ROOT) -> dict[str, str]:
    run = root / "runs" / RECOVERY_NAMESPACE
    return {
        "/trainer/ckpt_path": str(run / "checkpoints"),
        "/trainer/export_path": str(run / "exports"),
        "/trainer/project_name": "formal_v23_task04_grpo_lr_lr_low_recovery166",
        "/trainer/run_name": "task04_grpo_lr_lr_low_recovery166_seed17_u10",
        "/trainer/turn_credit/accounting_path": str(run / "metrics/accounting.jsonl"),
        "/trainer/turn_credit/optimizer_event_path": str(run / "metrics/optimizer_steps.jsonl"),
        "/trainer/turn_credit/provenance_path": str(run / "metrics/provenance.jsonl"),
    }


def build_recovery_config(base: dict[str, Any], root: Path = TASK04_ROOT) -> tuple[dict[str, Any], dict[str, Any]]:
    recovery = copy.deepcopy(base)
    values = expected_operational_values(root)
    for pointer, value in values.items():
        _set_pointer(recovery, pointer, value)

    observed = tuple(sorted(json_pointer_diff(base, recovery)))
    allowed = tuple(sorted(ALLOWED_JSON_POINTERS))
    if observed != allowed:
        raise ValueError(
            f"recovery config differs outside the exact operational allowlist: {observed}"
        )
    if recovery["trainer"]["policy"]["optimizer_config"]["lr"] != 5e-7:
        raise ValueError("LR-LOW scientific setting changed")
    if recovery["trainer"]["seed"] != 17:
        raise ValueError("seed17 scientific setting changed")
    if recovery["trainer"]["turn_credit"]["checkpoint_steps"] != [10]:
        raise ValueError("final-only U10 schedule changed")
    if recovery["data"]["train_data"] != base["data"]["train_data"]:
        raise ValueError("frozen training data path changed")
    if recovery["generator"]["max_turns"] != 8 or recovery["generator"]["n_samples_per_prompt"] != 4:
        raise ValueError("frozen H8/four-rollout settings changed")

    report = {
        "status": "TASK04_RECOVERY166_CONFIG_ALLOWLIST_PASS",
        "base_config_sha256": None,
        "recovery_config_sha256": None,
        "recovery_namespace": RECOVERY_NAMESPACE,
        "allowed_json_pointer_paths": list(allowed),
        "observed_json_pointer_diff": list(observed),
        "exact_allowlist_match": True,
        "scientific_identity": {
            "learning_rate": 5e-7,
            "seed": 17,
            "max_turns": 8,
            "rollouts_per_prompt": 4,
            "checkpoint_steps": [10],
            "train_data": recovery["data"]["train_data"],
        },
    }
    return recovery, report


def write_exclusive(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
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
    actual_base_sha = sha256_bytes(base_bytes)
    if actual_base_sha != EXPECTED_BASE_CONFIG_SHA256:
        raise SystemExit(f"frozen base config SHA mismatch: {actual_base_sha}")
    base = json.loads(base_bytes)
    recovery, report = build_recovery_config(base, args.task04_root)
    recovery_bytes = (json.dumps(recovery, sort_keys=True, indent=2) + "\n").encode()
    report["base_config_sha256"] = actual_base_sha
    report["recovery_config_sha256"] = sha256_bytes(recovery_bytes)
    report_bytes = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    write_exclusive(args.output_config, recovery_bytes)
    write_exclusive(args.output_diff, report_bytes)
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
