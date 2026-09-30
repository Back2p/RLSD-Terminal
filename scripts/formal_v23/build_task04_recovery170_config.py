#!/usr/bin/env python3
"""Mechanically derive the Protocol170 V5 operational config (stdlib-only)."""

from __future__ import annotations

import argparse
import copy
import json
import os
from pathlib import Path
from typing import Any

from task04_lr_low_recovery170_contract import OPERATIONAL_POINTERS, V5_RUN_ROOT


ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01"
BASE_CONFIG = EVIDENCE / "configs/lr_low_recovery167_resolved.json"
OUTPUT_CONFIG = EVIDENCE / "configs/lr_low_recovery170_v5_resolved.json"
OUTPUT_REPORT = EVIDENCE / "manifests/task04_lr_low_recovery170_config_diff.json"
BASE_SHA256 = "a374bd9dc5aaddd5a25a99bb6eb3bfa7dc63b9718af46112834aa6f43196cebc"


def pointer_parts(pointer: str) -> list[str]:
    if not pointer.startswith("/"):
        raise ValueError(f"not a JSON pointer: {pointer}")
    return [part.replace("~1", "/").replace("~0", "~") for part in pointer[1:].split("/")]


def get_pointer(value: Any, pointer: str) -> Any:
    current = value
    for part in pointer_parts(pointer):
        current = current[part]
    return current


def set_pointer(value: Any, pointer: str, replacement: Any) -> None:
    parts = pointer_parts(pointer)
    current = value
    for part in parts[:-1]:
        current = current[part]
    current[parts[-1]] = replacement


def diff_pointers(left: Any, right: Any, prefix: str = "") -> list[str]:
    if isinstance(left, dict) and isinstance(right, dict):
        out: list[str] = []
        for key in sorted(set(left) | set(right)):
            pointer = f"{prefix}/{key.replace('~', '~0').replace('/', '~1')}"
            if key not in left or key not in right:
                out.append(pointer)
            else:
                out.extend(diff_pointers(left[key], right[key], pointer))
        return out
    if isinstance(left, list) and isinstance(right, list):
        out = []
        for index in range(max(len(left), len(right))):
            pointer = f"{prefix}/{index}"
            if index >= len(left) or index >= len(right):
                out.append(pointer)
            else:
                out.extend(diff_pointers(left[index], right[index], pointer))
        return out
    return [] if left == right else [prefix or "/"]


def expected_values() -> dict[str, str]:
    run = V5_RUN_ROOT
    return {
        "/trainer/ckpt_path": f"{run}/checkpoints",
        "/trainer/export_path": f"{run}/exports",
        "/trainer/project_name": "formal_v23_task04_grpo_lr_recovery170_v5",
        "/trainer/run_name": "task04_grpo_lr_recovery170_v5_seed17_u10",
        "/trainer/turn_credit/accounting_path": f"{run}/metrics/accounting.jsonl",
        "/trainer/turn_credit/optimizer_event_path": f"{run}/metrics/optimizer_steps.jsonl",
        "/trainer/turn_credit/provenance_path": f"{run}/metrics/provenance.jsonl",
    }


def validate(base: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    changed = sorted(diff_pointers(base, candidate))
    if changed != sorted(OPERATIONAL_POINTERS):
        raise ValueError(f"V5 config changed fields outside the operational allowlist: {changed}")
    for pointer, expected in expected_values().items():
        if get_pointer(candidate, pointer) != expected:
            raise ValueError(f"V5 operational value mismatch at {pointer}")
    if candidate["trainer"]["policy"]["model"]["path"] != "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B":
        raise ValueError("Qwen3-8B model path changed")
    if candidate["trainer"]["policy"]["optimizer_config"]["lr"] != 5e-7:
        raise ValueError("LOW learning rate changed")
    if candidate["trainer"]["seed"] != 17 or candidate["generator"]["max_turns"] != 8:
        raise ValueError("seed or H8 horizon changed")
    if candidate["generator"]["n_samples_per_prompt"] != 4:
        raise ValueError("rollouts per prompt changed")
    if candidate["trainer"]["turn_credit"]["checkpoint_steps"] != [10]:
        raise ValueError("final-only U10 checkpoint policy changed")
    if candidate["trainer"]["resume_mode"] != "none" or candidate["trainer"]["resume_path"] is not None:
        raise ValueError("resume is not disabled")
    if candidate["data"] != base["data"]:
        raise ValueError("training data changed")
    if candidate["trainer"]["turn_credit"].get("save_final_export") != base["trainer"]["turn_credit"].get("save_final_export"):
        raise ValueError("final-export semantics changed")
    return {
        "changed_json_pointers": changed,
        "allowed_json_pointers": sorted(OPERATIONAL_POINTERS),
        "only_operational_diff": True,
        "qwen3_8b_unchanged": True,
        "lr_5e_7_unchanged": True,
        "seed17_unchanged": True,
        "h8_unchanged": True,
        "rollouts_per_prompt_unchanged": True,
        "checkpoint_steps_10_only": True,
        "resume_disabled": True,
        "training_data_unchanged": True,
    }


def build(base: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    candidate = copy.deepcopy(base)
    for pointer, value in expected_values().items():
        set_pointer(candidate, pointer, value)
    report = validate(base, candidate)
    return candidate, report


def write_exclusive(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    dirfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dirfd)
    finally:
        os.close(dirfd)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=BASE_CONFIG)
    parser.add_argument("--output", type=Path, default=OUTPUT_CONFIG)
    parser.add_argument("--report-output", type=Path, default=OUTPUT_REPORT)
    args = parser.parse_args()
    base_bytes = args.base.read_bytes()
    if __import__("hashlib").sha256(base_bytes).hexdigest() != BASE_SHA256:
        raise SystemExit("Protocol167 resolved config SHA256 changed")
    base = json.loads(base_bytes)
    candidate, report = build(base)
    encoded = (json.dumps(candidate, sort_keys=True, indent=2) + "\n").encode("utf-8")
    write_exclusive(args.output, encoded)
    report_payload = {
        "status": "TASK04_RECOVERY170_CONFIG_SCIENTIFIC_INVARIANCE_PASS",
        "protocol": 170,
        "base_config_sha256": __import__("hashlib").sha256(base_bytes).hexdigest(),
        "recovery_config_sha256": __import__("hashlib").sha256(encoded).hexdigest(),
        **report,
    }
    report_bytes = (json.dumps(report_payload, sort_keys=True, indent=2) + "\n").encode()
    write_exclusive(args.report_output, report_bytes)
    print(json.dumps({**report_payload, "report_sha256": __import__("hashlib").sha256(report_bytes).hexdigest()}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
