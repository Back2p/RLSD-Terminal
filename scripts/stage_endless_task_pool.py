"""Stage official Endless tasks into the root-level SkyRL layout.

The Endless dataset stores the verifier and task metadata below
``environment/`` and ``tests/``.  The pinned SkyRL adapter consumes the
historical root-level filenames.  This script copies the official files
byte-for-byte, records their hashes, and links each build context to a
shared local Ubuntu base SIF.  It does not edit task descriptions or tests.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path


# A tuple (rather than a dict) is intentional: the official final verifier is
# preserved under ``tests/`` while the historical SkyRL layout also consumes a
# root-level ``test_final_state.py`` compatibility copy.
FILE_MAP = (
    ("environment/container.def", "container.def"),
    ("environment/task.json", "task.json"),
    ("environment/test_initial_state.py", "test_initial_state.py"),
    ("tests/test_final_state.py", "test_final_state.py"),
    ("tests/test_final_state.py", "tests/test_final_state.py"),
    ("instruction.md", "instruction.md"),
    ("task.toml", "task.toml"),
    ("solution/solve.sh", "solution/solve.sh"),
    ("tests/test.sh", "tests/test.sh"),
    ("environment/Dockerfile", "Dockerfile"),
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def copy_verified(source: Path, destination: Path) -> str:
    if not source.is_file():
        raise FileNotFoundError(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    source_hash = sha256(source)
    if sha256(destination) != source_hash:
        raise RuntimeError(f"byte mismatch after staging: {source} -> {destination}")
    return source_hash


def stage_one(source_root: Path, output_root: Path, task_id: str, base_sif: Path) -> dict:
    source = source_root / task_id
    output = output_root / task_id
    output.mkdir(parents=True, exist_ok=True)
    if not source.is_dir():
        raise FileNotFoundError(source)
    if not base_sif.is_file():
        raise FileNotFoundError(base_sif)

    files = {}
    for relative_source, relative_destination in FILE_MAP:
        files[relative_destination] = {
            "source": str(source / relative_source),
            "sha256": copy_verified(source / relative_source, output / relative_destination),
        }

    base_link = output / "ubuntu_22.04.sif"
    if base_link.exists() or base_link.is_symlink():
        if base_link.is_symlink() and base_link.resolve() == base_sif.resolve():
            pass
        else:
            raise FileExistsError(f"refusing to replace existing base link: {base_link}")
    else:
        base_link.symlink_to(base_sif.resolve())

    metadata = json.loads((output / "task.json").read_text(encoding="utf-8"))
    record = {
        "task_id": task_id,
        "source_task": str(source.resolve()),
        "output_task": str(output.resolve()),
        "base_sif": str(base_sif.resolve()),
        "base_sif_sha256": sha256(base_sif),
        "files": files,
        "task_name": metadata.get("name"),
        "verifier_bytes_unchanged": True,
    }
    (output / "staging_provenance.json").write_text(
        json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return record


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--base-sif", type=Path, required=True)
    parser.add_argument("task_ids", nargs="+")
    args = parser.parse_args()

    source_root = args.source_root.resolve()
    output_root = args.output_root.resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    records = [stage_one(source_root, output_root, task_id, args.base_sif.resolve()) for task_id in args.task_ids]
    manifest = output_root / "staging_manifest.json"
    manifest.write_text(json.dumps(records, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"tasks": len(records), "manifest": str(manifest)}, sort_keys=True))


if __name__ == "__main__":
    main()
