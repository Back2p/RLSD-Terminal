#!/usr/bin/env python3
"""Verify a transferred Protocol169 bundle and frozen LOW config (read-only)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any


EVIDENCE_REL = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
PROTOCOL167_INVENTORY_SHA256 = "009fa1cfd4343ebc78c2aa90af80a286860dfd9aa9ed782172ed5bcd49950f63"
BASE_CONFIG_SHA256 = "5225bcaabd8f142548d76e0f973d35263186b8d0008e7537af7f2bea276d343d"
TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_bundle(root: Path, inventory_path: Path, expected_commit: str) -> dict[str, Any]:
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    if inventory.get("status") != "TASK04_RECOVERY169_EXECUTION_BUNDLE_HASH_VERIFIED" or inventory.get("protocol") != 169:
        raise RuntimeError("Protocol169 inventory status/protocol mismatch")
    if inventory.get("source_git_commit") != expected_commit:
        raise RuntimeError("Protocol169 inventory source commit mismatch")
    if inventory.get("inherited_protocol167_inventory_sha256") != PROTOCOL167_INVENTORY_SHA256:
        raise RuntimeError("inherited Protocol167 bundle hash mismatch")
    verified = []
    for item in inventory.get("files", []):
        rel = Path(item["path"])
        if rel.is_absolute() or ".." in rel.parts:
            raise RuntimeError(f"unsafe inventory path: {rel}")
        path = root / rel
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"bundle file missing or symlinked: {rel}")
        if path.stat().st_size != item["size_bytes"] or sha256_file(path) != item["sha256"]:
            raise RuntimeError(f"bundle content mismatch: {rel}")
        verified.append(rel.as_posix())
    if len(verified) != inventory.get("verified_file_count") or not verified:
        raise RuntimeError("bundle inventory count mismatch")

    base_path = root / EVIDENCE_REL / "configs/lr_low_resolved.json"
    recovery_path = root / EVIDENCE_REL / "configs/lr_low_recovery167_resolved.json"
    diff_path = root / EVIDENCE_REL / "manifests/task04_lr_low_recovery167_config_diff.json"
    if sha256_file(base_path) != BASE_CONFIG_SHA256:
        raise RuntimeError("frozen base config SHA256 changed")
    sys.path.insert(0, str(root / "scripts/formal_v23"))
    from build_task04_lr_low_recovery167_config import ALLOWED_JSON_POINTERS, build_recovery_config, json_pointer_diff

    base = json.loads(base_path.read_text(encoding="utf-8"))
    recovery = json.loads(recovery_path.read_text(encoding="utf-8"))
    expected_recovery, _ = build_recovery_config(base)
    observed_diff = tuple(sorted(json_pointer_diff(base, recovery)))
    if recovery != expected_recovery or observed_diff != tuple(sorted(ALLOWED_JSON_POINTERS)):
        raise RuntimeError("recovery config differs from the frozen operational-only allowlist")
    report = json.loads(diff_path.read_text(encoding="utf-8"))
    if report.get("status") != "TASK04_RECOVERY167_CONFIG_ALLOWLIST_PASS":
        raise RuntimeError("Protocol167 config diff evidence is not PASS")
    if recovery["trainer"]["policy"]["model"]["path"] != "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B":
        raise RuntimeError("model path changed")
    if recovery["trainer"]["policy"]["optimizer_config"]["lr"] != 5e-7 or recovery["trainer"]["seed"] != 17:
        raise RuntimeError("frozen LR or seed changed")
    if recovery["trainer"]["resume_mode"] != "none" or recovery["trainer"]["resume_path"] is not None:
        raise RuntimeError("resume must remain disabled")
    if recovery["generator"]["max_turns"] != 8 or recovery["generator"]["n_samples_per_prompt"] != 4:
        raise RuntimeError("H8 horizon or four-rollout sampling changed")
    if recovery["trainer"]["turn_credit"]["checkpoint_steps"] != [10]:
        raise RuntimeError("final-only U10 checkpoint schedule changed")
    premodel = json.loads((root / EVIDENCE_REL / "manifests/task04_premodel_manifest.json").read_text(encoding="utf-8"))
    schedule = json.loads((root / EVIDENCE_REL / "manifests/task04_training_schedule.json").read_text(encoding="utf-8"))
    rows = json.loads((root / EVIDENCE_REL / "manifests/task04_train_rows_manifest.json").read_text(encoding="utf-8"))
    seed_map = json.loads((root / EVIDENCE_REL / "manifests/task04_rollout_seed_map.json").read_text(encoding="utf-8"))
    batches = schedule.get("batches", [])
    if len(batches) != 10 or [batch.get("protocol_update") for batch in batches] != list(range(1, 11)):
        raise RuntimeError("frozen schedule is not exactly ten ordered updates")
    if any(batch.get("tasks_per_update") != 4 or batch.get("rollouts_per_task") != 4 or batch.get("trajectory_count") != 16 for batch in batches):
        raise RuntimeError("frozen schedule task/rollout budget changed")
    if sum(batch["trajectory_count"] for batch in batches) != 160 or schedule.get("checkpoint_export_steps") != [10]:
        raise RuntimeError("frozen 160-rollout or final-only checkpoint budget changed")
    if rows.get("protocol_updates") != 10 or rows.get("row_count") != 40:
        raise RuntimeError("frozen training row manifest changed")
    if rows.get("derived_parquet_sha256") != "14451d32feb9a80320e328b01263d60fef2a32063592c5ccdf4404a27ca4fe2c":
        raise RuntimeError("frozen training Parquet identity changed")
    seed_entries = seed_map.get("entries", [])
    if not seed_entries or any(entry.get("trainer_seed") != 17 for entry in seed_entries):
        raise RuntimeError("frozen rollout seed map is not seed17-only")
    if premodel.get("canonical_training_trajectories_per_arm") != 160 or premodel.get("checkpoint_steps") != [10]:
        raise RuntimeError("premodel scientific budget changed")
    return {
        "status": "TASK04_RECOVERY169_BUNDLE_AND_SCIENTIFIC_INVARIANCE_PASS",
        "protocol": 169,
        "source_git_commit": expected_commit,
        "inventory_sha256": sha256_file(inventory_path),
        "verified_file_count": len(verified),
        "verified_files": verified,
        "inherited_protocol167_inventory_sha256": PROTOCOL167_INVENTORY_SHA256,
        "base_config_sha256": sha256_file(base_path),
        "recovery_config_sha256": sha256_file(recovery_path),
        "config_diff_sha256": sha256_file(diff_path),
        "config_diff": list(observed_diff),
        "qwen3_8b_unchanged": True,
        "lr_5e_7_unchanged": True,
        "seed17_unchanged": True,
        "h8_and_rollout_budget_unchanged": True,
        "optimizer_sampling_update_checkpoint_and_resume_unchanged": True,
        "optimizer_update_count": len(batches),
        "training_rollout_count": sum(batch["trajectory_count"] for batch in batches),
        "train_task_row_count": rows["row_count"],
        "trainer_seed_values": sorted({entry["trainer_seed"] for entry in seed_entries}),
        "endpoint_manifest_sha256": premodel.get("endpoint_manifest_sha256"),
        "v5_authorization_created": False,
    }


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
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--attestation", type=Path)
    args = parser.parse_args()
    result = verify_bundle(args.root.resolve(), args.inventory.resolve(), args.source_commit)
    encoded = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    if args.attestation:
        write_exclusive(args.attestation, encoded)
    print(json.dumps({**result, "attestation_sha256": hashlib.sha256(encoded).hexdigest()}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
