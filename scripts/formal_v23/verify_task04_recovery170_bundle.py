#!/usr/bin/env python3
"""Verify the model-free Protocol170 V5 bundle and exact operational config."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any


EVIDENCE_REL = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
INVENTORY_STATUS = "TASK04_RECOVERY170_EXECUTION_BUNDLE_HASH_VERIFIED"
HEX40 = re.compile(r"^[0-9a-f]{40}$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_bundle(root: Path, inventory_path: Path, expected_source_commit: str | None = None) -> dict[str, Any]:
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    if inventory.get("status") != INVENTORY_STATUS or inventory.get("protocol") != 170:
        raise RuntimeError("Protocol170 inventory status/protocol mismatch")
    source_commit = inventory.get("source_git_commit")
    if not isinstance(source_commit, str) or not HEX40.fullmatch(source_commit):
        raise RuntimeError("Protocol170 inventory source commit is malformed")
    if expected_source_commit is not None and source_commit != expected_source_commit:
        raise RuntimeError("Protocol170 inventory source commit mismatch")
    verified = []
    for item in inventory.get("files", []):
        rel = Path(item["path"])
        if rel.is_absolute() or ".." in rel.parts:
            raise RuntimeError(f"unsafe inventory path: {rel}")
        path = root / rel
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol170 bundle file missing/symlinked: {rel}")
        if path.stat().st_size != item["size_bytes"] or sha256_file(path) != item["sha256"]:
            raise RuntimeError(f"Protocol170 bundle content mismatch: {rel}")
        verified.append(rel.as_posix())
    if len(verified) != inventory.get("verified_file_count") or not verified:
        raise RuntimeError("Protocol170 inventory count mismatch")

    sys_path = root / "scripts/formal_v23"
    import sys
    sys.path.insert(0, str(sys_path))
    from build_task04_recovery170_config import BASE_SHA256, build, diff_pointers
    from task04_lr_low_recovery170_contract import EXPECTED_OUTPUT_ROOTS, OPERATIONAL_POINTERS

    base_path = root / EVIDENCE_REL / "configs/lr_low_recovery167_resolved.json"
    config_path = root / EVIDENCE_REL / "configs/lr_low_recovery170_v5_resolved.json"
    report_path = root / EVIDENCE_REL / "manifests/task04_lr_low_recovery170_config_diff.json"
    base_bytes = base_path.read_bytes()
    config_bytes = config_path.read_bytes()
    if hashlib.sha256(base_bytes).hexdigest() != BASE_SHA256:
        raise RuntimeError("frozen Recovery167 base config hash changed")
    base = json.loads(base_bytes)
    observed = json.loads(config_bytes)
    expected, expected_report = build(base)
    diff = sorted(diff_pointers(base, observed))
    if observed != expected or diff != sorted(OPERATIONAL_POINTERS):
        raise RuntimeError(f"Protocol170 scientific config diff is not the exact operational allowlist: {diff}")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("status") != "TASK04_RECOVERY170_CONFIG_SCIENTIFIC_INVARIANCE_PASS":
        raise RuntimeError("Protocol170 config-diff report is not PASS")
    if report.get("changed_json_pointers") != diff or report.get("allowed_json_pointers") != diff:
        raise RuntimeError("Protocol170 config-diff report does not match observed JSON pointers")
    if report.get("recovery_config_sha256") != hashlib.sha256(config_bytes).hexdigest():
        raise RuntimeError("Protocol170 config-diff report binds the wrong config hash")
    if report.get("base_config_sha256") != BASE_SHA256 or not expected_report["only_operational_diff"]:
        raise RuntimeError("Protocol170 frozen config invariance checks failed")

    return {
        "status": "TASK04_RECOVERY170_BUNDLE_AND_SCIENTIFIC_INVARIANCE_PASS",
        "protocol": 170,
        "source_git_commit": source_commit,
        "inventory_sha256": sha256_file(inventory_path),
        "verified_file_count": len(verified),
        "verified_files": verified,
        "output_roots": dict(EXPECTED_OUTPUT_ROOTS),
        "base_config_sha256": hashlib.sha256(base_bytes).hexdigest(),
        "recovery_config_sha256": hashlib.sha256(config_bytes).hexdigest(),
        "config_diff_sha256": sha256_file(report_path),
        "config_diff": diff,
        "qwen3_8b_unchanged": observed["trainer"]["policy"]["model"]["path"] == "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B",
        "lr_5e_7_unchanged": observed["trainer"]["policy"]["optimizer_config"]["lr"] == 5e-7,
        "seed17_unchanged": observed["trainer"]["seed"] == 17,
        "h8_rollouts_updates_final_only_resume_unchanged": (
            observed["generator"]["max_turns"] == 8
            and observed["generator"]["n_samples_per_prompt"] == 4
            and observed["trainer"]["turn_credit"]["checkpoint_steps"] == [10]
            and observed["trainer"]["resume_mode"] == "none"
            and observed["trainer"]["resume_path"] is None
        ),
        "v5_authorization_created": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--source-commit")
    args = parser.parse_args()
    result = verify_bundle(args.root.resolve(), args.inventory.resolve(), args.source_commit)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
