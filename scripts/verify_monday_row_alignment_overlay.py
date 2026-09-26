#!/usr/bin/env python3
"""Verify a project-owned SkyRL overlay differs only at TensorBatch metadata chunking."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def _files(root: Path) -> dict[str, str]:
    found: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if path.name.endswith((".pyc", ".orig")) or "__pycache__" in path.parts:
            continue
        relative = path.relative_to(root).as_posix()
        found[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


def verify(
    source_root: Path,
    overlay_root: Path,
    expected_base_sha256: str,
    expected_overlay_sha256: str,
) -> dict:
    source = _files(source_root)
    overlay = _files(overlay_root)
    if source.keys() != overlay.keys():
        raise AssertionError(
            "source/overlay file sets differ: "
            f"source_only={sorted(source.keys() - overlay.keys())}, "
            f"overlay_only={sorted(overlay.keys() - source.keys())}"
        )
    changed = sorted(key for key in source if source[key] != overlay[key])
    if changed != ["training_batch.py"]:
        raise AssertionError(f"unexpected source differences: {changed}")
    if source["training_batch.py"] != expected_base_sha256:
        raise AssertionError("active source training_batch.py hash changed")
    if overlay["training_batch.py"] != expected_overlay_sha256:
        raise AssertionError("row-alignment overlay training_batch.py hash changed")
    return {
        "status": "PASS",
        "files_compared": len(source),
        "changed_source_files": changed,
        "active_training_batch_sha256": source["training_batch.py"],
        "overlay_training_batch_sha256": overlay["training_batch.py"],
        "all_other_skyrl_source_files_identical": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--overlay-root", required=True, type=Path)
    parser.add_argument("--expected-base-sha256", required=True)
    parser.add_argument("--expected-overlay-sha256", required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            verify(
                args.source_root,
                args.overlay_root,
                args.expected_base_sha256,
                args.expected_overlay_sha256,
            ),
            sort_keys=True,
        )
    )
