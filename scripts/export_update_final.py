#!/usr/bin/env python3
"""Create a semantic ``update_<N>_final`` inference-export view."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _manifest_hash(paths: list[Path], root: Path) -> str | None:
    if not paths:
        return None
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path.relative_to(root)).encode("utf-8"))
        digest.update(b"\0")
        digest.update(sha256_file(path).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def _link_or_copy_tree(source: Path, destination: Path, mode: str) -> None:
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    destination.mkdir(parents=True)
    for source_path in sorted(source.rglob("*")):
        relative = source_path.relative_to(source)
        target = destination / relative
        if source_path.is_dir() and not source_path.is_symlink():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if mode == "symlink":
            target.symlink_to(source_path)
        else:
            shutil.copy2(source_path, target)


def build_metadata(
    *,
    source: Path,
    destination: Path,
    completed_updates: int,
    policy_update_steps: int,
    condition: str,
    seed: int,
    init_identity: str,
    resolved_config: Path | None,
    tokenizer_root: Path | None,
    loadability_status: str,
) -> dict:
    if completed_updates != policy_update_steps:
        raise ValueError("completed optimizer updates and policy update steps must match")
    model_config = source / "config.json"
    index = source / "model.safetensors.index.json"
    shard_paths = sorted(source.glob("*.safetensors"))
    tokenizer_root = tokenizer_root or source
    tokenizer_files = [
        path
        for path in tokenizer_root.rglob("*")
        if path.is_file()
        and any(
            marker in path.name.lower()
            for marker in ("tokenizer", "generation_config", "chat_template")
        )
    ]
    return {
        "schema_version": 1,
        "semantic_final_export": f"update_{completed_updates}_final",
        "completed_optimizer_updates": completed_updates,
        "policy_update_steps": policy_update_steps,
        "source_checkpoint_path": str(source.resolve()),
        "condition": condition,
        "training_seed": seed,
        "model_init_hash_or_identity": init_identity,
        "resolved_config_sha256": None if resolved_config is None else sha256_file(resolved_config),
        "model_config_sha256": None if not model_config.is_file() else sha256_file(model_config),
        "tokenizer_config_hash": _manifest_hash(tokenizer_files, tokenizer_root),
        "safetensors_index_sha256": None if not index.is_file() else sha256_file(index),
        "per_shard_sha256": {path.name: sha256_file(path) for path in shard_paths},
        "created_after_update_timestamp": datetime.now(timezone.utc).isoformat(),
        "loadability_smoke_status": loadability_status,
        "export_path": str(destination.resolve()),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--completed-updates", type=int, required=True)
    parser.add_argument("--policy-update-steps", type=int, required=True)
    parser.add_argument("--condition", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--init-identity", required=True)
    parser.add_argument("--resolved-config", type=Path)
    parser.add_argument("--tokenizer-root", type=Path)
    parser.add_argument("--loadability-status", choices=("PASS", "NOT_RUN"), default="NOT_RUN")
    parser.add_argument("--mode", choices=("symlink", "copy"), default="symlink")
    args = parser.parse_args()

    source = args.source.resolve()
    if not source.is_dir():
        raise NotADirectoryError(source)
    destination = args.output_root.resolve() / f"update_{args.completed_updates}_final"
    _link_or_copy_tree(source, destination, args.mode)
    metadata = build_metadata(
        source=source,
        destination=destination,
        completed_updates=args.completed_updates,
        policy_update_steps=args.policy_update_steps,
        condition=args.condition,
        seed=args.seed,
        init_identity=args.init_identity,
        resolved_config=None if args.resolved_config is None else args.resolved_config.resolve(),
        tokenizer_root=None if args.tokenizer_root is None else args.tokenizer_root.resolve(),
        loadability_status=args.loadability_status,
    )
    (destination / "update_final_metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({"status": "PASS", "export": str(destination), "metadata": metadata}, sort_keys=True))


if __name__ == "__main__":
    main()
