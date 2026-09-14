"""Stage a previously validated Endless task into the pinned SkyRL layout.

The upstream Endless task used for the server unblock keeps its final test in
``tests/test_final_state.py`` while the pinned SkyRL environment reads the
historical root-level filenames.  This adapter only copies/renames those
official artifacts; it never edits a task or verifier.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path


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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-task", type=Path, required=True)
    parser.add_argument("--sif", type=Path, required=True)
    parser.add_argument("--output-task", type=Path, required=True)
    args = parser.parse_args()

    source = args.source_task.resolve()
    output = args.output_task.resolve()
    output.mkdir(parents=True, exist_ok=True)

    mapping = {
        "environment/container.def": "container.def",
        "environment/task.json": "task.json",
        "environment/test_initial_state.py": "test_initial_state.py",
        "tests/test_final_state.py": "test_final_state.py",
        "instruction.md": "instruction.md",
        "task.toml": "task.toml",
    }
    hashes = {}
    for relative_source, relative_destination in mapping.items():
        hashes[relative_destination] = {
            "source": str(source / relative_source),
            "sha256": copy_verified(source / relative_source, output / relative_destination),
        }
    hashes["container.sif"] = {
        "source": str(args.sif.resolve()),
        "sha256": copy_verified(args.sif.resolve(), output / "container.sif"),
    }

    (output / "staging_provenance.json").write_text(
        json.dumps(
            {
                "adapter": "root-level SkyRLContainerEnv layout",
                "source_task": str(source),
                "output_task": str(output),
                "files": hashes,
                "verifier_bytes_unchanged": True,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"output_task": str(output), "files": hashes}, sort_keys=True))


if __name__ == "__main__":
    main()
