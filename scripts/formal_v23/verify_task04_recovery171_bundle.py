#!/usr/bin/env python3
"""Verify the Protocol171 source bundle, seven-pointer config, and env parity."""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib
import json
import re
import sys
from pathlib import Path
from typing import Any


EVIDENCE_REL = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
INVENTORY_REL = EVIDENCE_REL / "manifests/task04_execution_bundle_recovery172_v5_enabled_r2_sha256.json"
ENV_REPORT_REL = EVIDENCE_REL / "manifests/task04_lr_low_recovery171_runtime_environment_diff.json"
HEX40 = re.compile(r"^[0-9a-f]{40}$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def require_top_level_true(path: Path, name: str) -> None:
    module = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    matches = []
    for node in module.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            matches.append(node.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == name:
            matches.append(node.value)
    if len(matches) != 1 or not isinstance(matches[0], ast.Constant) or matches[0].value is not True:
        raise RuntimeError(f"{path.name} must assign {name} = True exactly once")


def verify_bundle(root: Path, inventory_path: Path, expected_source_commit: str | None = None) -> dict[str, Any]:
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    source_commit = inventory.get("source_git_commit")
    if inventory.get("status") != "TASK04_RECOVERY172_ENABLED_EXECUTION_BUNDLE_HASH_VERIFIED" or inventory.get("protocol") != 172:
        raise RuntimeError("Protocol172 enabled inventory status/protocol mismatch")
    if not isinstance(source_commit, str) or not HEX40.fullmatch(source_commit):
        raise RuntimeError("Protocol171 source commit is malformed")
    if expected_source_commit is not None and source_commit != expected_source_commit:
        raise RuntimeError("Protocol171 inventory source commit mismatch")
    verified: list[str] = []
    seen: set[str] = set()
    for item in inventory.get("files", []):
        rel = Path(item["path"])
        if rel.is_absolute() or ".." in rel.parts or rel.as_posix() in seen:
            raise RuntimeError(f"unsafe or duplicate inventory path: {rel}")
        path = root / rel
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol171 bundle file missing/symlinked: {rel}")
        if path.stat().st_size != item["size_bytes"] or sha256_file(path) != item["sha256"]:
            raise RuntimeError(f"Protocol171 bundle content mismatch: {rel}")
        seen.add(rel.as_posix())
        verified.append(rel.as_posix())
    if len(verified) != inventory.get("verified_file_count") or not verified:
        raise RuntimeError("Protocol171 inventory count mismatch")
    required = {
        "docs/171_TASK04_LR_LOW_V5_REAL_PATH_MODEL_FREE_QUALIFICATION.md",
        "docs/172_TASK04_LR_LOW_V5_ENABLED_EXECUTION.md",
        "scripts/formal_v23/task04_lr_low_recovery170_launcher.py",
        "scripts/formal_v23/task04_lr_low_recovery169_dispatcher.py",
        "scripts/formal_v23/task04_lr_low_recovery169_wrapper.py",
        "scripts/formal_v23/task04_lr_low_recovery171_runtime_env.py",
        "tests/test_task04_lr_low_recovery171.py",
        ENV_REPORT_REL.as_posix(),
    }
    if not required.issubset(seen):
        raise RuntimeError(f"Protocol171 inventory omits required files: {sorted(required - seen)}")

    scripts = root / "scripts/formal_v23"
    sys.path.insert(0, str(scripts))
    from build_task04_recovery170_config import BASE_SHA256, build, diff_pointers
    from task04_lr_low_recovery170_contract import OPERATIONAL_POINTERS
    from task04_lr_low_recovery171_runtime_env import build_runtime_environment_diff

    base_path = root / EVIDENCE_REL / "configs/lr_low_recovery167_resolved.json"
    config_path = root / EVIDENCE_REL / "configs/lr_low_recovery170_v5_resolved.json"
    config_report_path = root / EVIDENCE_REL / "manifests/task04_lr_low_recovery170_config_diff.json"
    base_bytes = base_path.read_bytes()
    config_bytes = config_path.read_bytes()
    if hashlib.sha256(base_bytes).hexdigest() != BASE_SHA256:
        raise RuntimeError("frozen Recovery167 base config hash changed")
    base = json.loads(base_bytes)
    observed_config = json.loads(config_bytes)
    expected_config, expected_diff_report = build(base)
    observed_diff = sorted(diff_pointers(base, observed_config))
    if observed_config != expected_config or observed_diff != sorted(OPERATIONAL_POINTERS) or len(observed_diff) != 7:
        raise RuntimeError(f"scientific config diff is not the exact seven-pointer operational allowlist: {observed_diff}")
    config_report = json.loads(config_report_path.read_text(encoding="utf-8"))
    if (
        config_report.get("status") != "TASK04_RECOVERY170_CONFIG_SCIENTIFIC_INVARIANCE_PASS"
        or config_report.get("changed_json_pointers") != observed_diff
        or config_report.get("allowed_json_pointers") != observed_diff
        or config_report.get("recovery_config_sha256") != hashlib.sha256(config_bytes).hexdigest()
        or config_report.get("base_config_sha256") != BASE_SHA256
        or not expected_diff_report["only_operational_diff"]
    ):
        raise RuntimeError("Protocol170 seven-pointer config report mismatch")
    if observed_config["data"] != base["data"]:
        raise RuntimeError("frozen TASK04 training data changed")
    if (
        observed_config["trainer"]["policy"]["model"]["path"] != "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B"
        or observed_config["trainer"]["policy"]["optimizer_config"]["lr"] != 5e-7
        or observed_config["trainer"]["seed"] != 17
        or observed_config["generator"]["max_turns"] != 8
        or observed_config["generator"]["n_samples_per_prompt"] != 4
        or observed_config["trainer"]["turn_credit"]["checkpoint_steps"] != [10]
        or observed_config["trainer"]["resume_mode"] != "none"
        or observed_config["trainer"]["resume_path"] is not None
    ):
        raise RuntimeError("one or more frozen scientific fields changed")

    report_path = root / ENV_REPORT_REL
    report_bytes = report_path.read_bytes()
    env_report = json.loads(report_bytes)
    fresh_env_report = build_runtime_environment_diff(root, root)
    fresh_env_report["report_schema"] = "TASK04_RECOVERY171_RUNTIME_ENVIRONMENT_DIFF_V1"
    fresh_bytes = (json.dumps(fresh_env_report, sort_keys=True, indent=2) + "\n").encode("utf-8")
    if (
        env_report.get("status") != "TASK04_RECOVERY171_RUNTIME_ENVIRONMENT_PARITY_PASS"
        or env_report != fresh_env_report
        or report_bytes != fresh_bytes
        or fresh_env_report["differences"]
        or not fresh_env_report["pythonpath_order_preserved"]
    ):
        raise RuntimeError("Protocol171 runtime environment parity report mismatch")

    switch_sources = (
        root / "scripts/formal_v23/task04_lr_low_recovery170_launcher.py",
        root / "scripts/formal_v23/task04_lr_low_recovery169_wrapper.py",
        root / "scripts/formal_v23/task04_lr_low_recovery170_contract.py",
    )
    for source_path in switch_sources:
        source = source_path.read_text(encoding="utf-8")
        require_top_level_true(source_path, "V5_EXECUTION_ENABLED")
    dispatcher_source = (root / "scripts/formal_v23/task04_lr_low_recovery169_dispatcher.py").read_text(encoding="utf-8")
    if "from task04_lr_low_recovery170_contract import" not in dispatcher_source or "V5_EXECUTION_ENABLED" not in dispatcher_source or "disabled before DISPATCH_CLAIM" not in dispatcher_source:
        raise RuntimeError("V5 dispatcher must import and guard the Protocol170 contract switch")
    contract_module = importlib.import_module("task04_lr_low_recovery170_contract")
    dispatcher_module = importlib.import_module("task04_lr_low_recovery169_dispatcher")
    if contract_module.V5_EXECUTION_ENABLED is not True or dispatcher_module.V5_EXECUTION_ENABLED is not contract_module.V5_EXECUTION_ENABLED:
        raise RuntimeError("V5 dispatcher does not observe the enabled contract switch")

    return {
        "status": "TASK04_RECOVERY172_ENABLED_BUNDLE_CONFIG_RUNTIME_PARITY_PASS",
        "protocol": 172,
        "source_git_commit": source_commit,
        "inventory_sha256": sha256_file(inventory_path),
        "verified_file_count": len(verified),
        "verified_files": verified,
        "recovery167_base_config_sha256": hashlib.sha256(base_bytes).hexdigest(),
        "recovery170_config_sha256": hashlib.sha256(config_bytes).hexdigest(),
        "config_diff_sha256": sha256_file(config_report_path),
        "config_diff": observed_diff,
        "config_diff_count": len(observed_diff),
        "runtime_environment_report_sha256": sha256_file(report_path),
        "runtime_environment_diff": fresh_env_report["differences"],
        "runtime_pythonpath_count": fresh_env_report["pythonpath_entry_count"],
        "runtime_pythonpath_order_preserved": fresh_env_report["pythonpath_order_preserved"],
        "qwen3_8b_lr_seed_data_h8_budget_final_only_resume_unchanged": True,
        "v5_execution_switch_true_in_launcher_dispatcher_wrapper_contract": True,
        "v5_authorization_created": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--source-commit")
    args = parser.parse_args()
    result = verify_bundle(args.root.resolve(strict=True), args.inventory.resolve(strict=True), args.source_commit)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
