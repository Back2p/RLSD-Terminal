#!/usr/bin/env python3
"""Materialize the allowlisted metadata-only TASK04 V5 U10 compatibility copy."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any


TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
RECOVERY_DIR = TASK04_ROOT / "status/v5_endpoint_recovery_protocol174"
SOURCE = TASK04_ROOT / "runs/lr_low_recovery169_v5/exports/global_step_10/policy"
COMPAT_ROOT = TASK04_ROOT / "compat/lr_low_recovery169_v5_update10"
COMPAT_POLICY = COMPAT_ROOT / "policy"
INVENTORY = RECOVERY_DIR / "task04_v5_u10_export_inventory_protocol174_corrected.json"
INVENTORY_DIGEST = RECOVERY_DIR / "task04_v5_u10_export_inventory_protocol174_corrected_sha256.json"
PROVENANCE_IN_ROOT = "compatibility_provenance.json"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return sha256_bytes(encoded)


def write_new(path: Path, raw: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def verify_inventory(inventory: dict[str, Any]) -> list[dict[str, Any]]:
    files = inventory.get("files")
    if inventory.get("schema") != "TASK04_V5_U10_EXPORT_INVENTORY_PROTOCOL174_CORRECTED_V1" or inventory.get("status") != "TASK04_V5_U10_EXPORT_INVENTORY_CORRECTED_PROTOCOL174":
        raise RuntimeError("unexpected U10 inventory schema/status")
    if not isinstance(files, list) or len(files) != 17:
        raise RuntimeError("expected exactly 17 U10 export files")
    if inventory.get("source_export") != str(SOURCE) or inventory.get("file_count") != 17:
        raise RuntimeError("U10 source path/file count mismatch")
    expected = {str(row["path"]): row for row in files}
    if len(expected) != 17 or any(Path(name).name != name or name in {".", ".."} for name in expected):
        raise RuntimeError("invalid or duplicate U10 file inventory path")
    entries = list(SOURCE.iterdir())
    if any(not item.is_file() or item.is_symlink() for item in entries) or {item.name for item in entries} != set(expected):
        raise RuntimeError("U10 export has unexpected files, directories, or symlinks")
    total = 0
    for name, row in expected.items():
        path = SOURCE / name
        size = path.stat().st_size
        digest = sha256_file(path)
        if size != int(row["bytes"]) or digest != row["sha256"]:
            raise RuntimeError(f"U10 source hash/size mismatch: {name}")
        total += size
    if total != 32_778_904_174 or inventory.get("source_total_bytes") != total:
        raise RuntimeError(f"unexpected U10 source byte total: {total}")
    return [expected[name] for name in sorted(expected)]


def transform_config(source_config: dict[str, Any]) -> dict[str, Any]:
    if source_config.get("architectures") != ["FSDPQwen3ForCausalLM"]:
        raise RuntimeError("source config architecture is not the frozen U10 value")
    result = dict(source_config)
    result["architectures"] = ["Qwen3ForCausalLM"]
    left, right = dict(source_config), dict(result)
    left.pop("architectures", None)
    right.pop("architectures", None)
    if left != right:
        raise RuntimeError("compatibility config transformation changed an unapproved field")
    return result


def copy_inventory_files(
    files: list[dict[str, Any]], source_root: Path, policy_root: Path,
) -> tuple[list[dict[str, Any]], str]:
    """Copy an already-qualified inventory and retain the transformed config digest."""
    copied: list[dict[str, Any]] = []
    config_sha: str | None = None
    for row in files:
        name = str(row["path"])
        source_file = source_root / name
        target_file = policy_root / name
        if name == "config.json":
            original = json.loads(source_file.read_text(encoding="utf-8"))
            transformed = transform_config(original)
            data = (json.dumps(transformed, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
            write_new(target_file, data)
            config_sha = sha256_bytes(data)
        else:
            shutil.copyfile(source_file, target_file)
            with target_file.open("rb") as stream:
                os.fsync(stream.fileno())
        target_sha = sha256_file(target_file)
        if name != "config.json":
            if target_file.stat().st_size != int(row["bytes"]):
                raise RuntimeError(f"copied file size differs from source: {name}")
            if target_sha != row["sha256"]:
                raise RuntimeError(f"copied file bytes differ from source: {name}")
        copied.append({
            "path": name,
            "bytes": target_file.stat().st_size,
            "source_sha256": row["sha256"],
            "compatibility_sha256": target_sha,
        })
    if config_sha is None:
        raise RuntimeError("compatibility config was not materialized")
    return copied, config_sha


def materialize() -> dict[str, Any]:
    if COMPAT_ROOT.exists():
        raise RuntimeError(f"compatibility root already exists; refusing overwrite: {COMPAT_ROOT}")
    raw_inventory = INVENTORY.read_bytes()
    digest_sidecar = json.loads(INVENTORY_DIGEST.read_text(encoding="utf-8"))
    inventory = json.loads(raw_inventory.decode("utf-8"))
    actual_raw = sha256_bytes(raw_inventory)
    actual_canonical = canonical_sha256(inventory)
    if digest_sidecar.get("raw_sha256") != actual_raw or digest_sidecar.get("canonical_sha256") != actual_canonical:
        raise RuntimeError("U10 inventory digest sidecar mismatch")
    files = verify_inventory(inventory)

    compat_parent = COMPAT_ROOT.parent
    compat_parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".lr_low_recovery169_v5_update10.stage.", dir=compat_parent))
    policy = stage / "policy"
    policy.mkdir()
    try:
        copied, config_sha = copy_inventory_files(files, SOURCE, policy)
        provenance = {
            "schema": "TASK04_V5_U10_COMPATIBILITY_PROVENANCE_PROTOCOL174_V1",
            "status": "TASK04_V5_U10_COMPATIBILITY_COPY_PROTOCOL174_PASS",
            "created_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "source_export": str(SOURCE),
            "compatibility_root": str(COMPAT_ROOT),
            "compatibility_policy": str(COMPAT_POLICY),
            "u10_inventory_sha256": actual_raw,
            "u10_inventory_canonical_sha256": actual_canonical,
            "source_file_count": len(files),
            "verified_file_count": len(copied),
            "source_total_bytes": 32_778_904_174,
            "compatibility_config_sha256": config_sha,
            "builder_script_sha256": sha256_file(Path(__file__).resolve()),
            "protocol": 174,
            "config_transformation": {"path": "config.json", "field": "architectures", "from": ["FSDPQwen3ForCausalLM"], "to": ["Qwen3ForCausalLM"], "other_json_fields_changed": 0},
            "weights_modified": False,
            "weight_conversion": False,
            "weight_merge": False,
            "requantization": False,
            "resave_model": False,
            "files": copied,
        }
        write_new(stage / PROVENANCE_IN_ROOT, (json.dumps(provenance, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        # Atomic same-filesystem publish. Never replaces an existing recovery root.
        if COMPAT_ROOT.exists():
            raise RuntimeError("compatibility root appeared during materialization")
        os.rename(stage, COMPAT_ROOT)
        dir_fd = os.open(compat_parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
        return provenance
    except Exception:
        # Preserve the unique staging directory as evidence; never delete or retry in-place.
        raise


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--materialize",
        action="store_true",
        help="explicitly create the frozen Protocol174 compatibility copy",
    )
    args = parser.parse_args(argv)
    if not args.materialize:
        parser.error("explicit --materialize is required; no write is performed by default")
    print(json.dumps(materialize(), sort_keys=True, indent=2), flush=True)


if __name__ == "__main__":
    main()
