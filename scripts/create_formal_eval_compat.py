#!/usr/bin/env python3
"""Create read-only evaluation views with the minimal FSDP architecture fix."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path


RUNS = (
    "baseline/seed_11",
    "rlsd/seed_11",
    "rlsd/seed_23",
    "baseline/seed_23",
    "baseline/seed_37",
    "rlsd/seed_37",
    "rlsd/seed_53",
    "baseline/seed_53",
    "baseline/seed_71",
    "rlsd/seed_71",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    records: list[dict[str, object]] = []
    for rel in RUNS:
        canonical = (args.root / rel / "exports/global_step_20/policy").resolve()
        compat = args.root / rel / "eval_compat/global_step_20/policy"
        if not canonical.is_dir():
            raise RuntimeError(f"missing canonical export: {canonical}")
        if compat.exists():
            raise RuntimeError(f"refusing to overwrite existing eval view: {compat}")
        compat.mkdir(parents=True)

        canonical_config = json.loads((canonical / "config.json").read_text(encoding="utf-8"))
        source_architectures = canonical_config.get("architectures")
        if source_architectures != ["FSDPQwen3ForCausalLM"]:
            raise RuntimeError(
                f"unexpected canonical architectures for {rel}: {source_architectures!r}"
            )
        eval_config = dict(canonical_config)
        eval_config["architectures"] = ["Qwen3ForCausalLM"]

        for source in sorted(canonical.iterdir()):
            if not source.is_file():
                raise RuntimeError(f"unexpected non-file in canonical export: {source}")
            target = compat / source.name
            if source.name == "config.json":
                target.write_text(
                    json.dumps(eval_config, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )
            else:
                os.symlink(source, target)

        weight_names = sorted(
            path.name
            for path in canonical.iterdir()
            if path.name.endswith(".safetensors") or path.name == "model.safetensors.index.json"
        )
        if not weight_names:
            raise RuntimeError(f"no weight/index files found for {rel}")
        canonical_weight_hashes = {name: sha256(canonical / name) for name in weight_names}
        eval_weight_hashes = {name: sha256(compat / name) for name in weight_names}
        if canonical_weight_hashes != eval_weight_hashes:
            raise RuntimeError(f"weight identity mismatch while creating view for {rel}")

        records.append(
            {
                "run": rel,
                "canonical": str(canonical),
                "eval_compat": str(compat.resolve()),
                "canonical_config_sha256": sha256(canonical / "config.json"),
                "eval_config_sha256": sha256(compat / "config.json"),
                "canonical_architectures": source_architectures,
                "eval_architectures": eval_config["architectures"],
                "weight_and_index_sha256": canonical_weight_hashes,
                "reused_files_as_symlinks": sorted(
                    path.name for path in compat.iterdir() if path.is_symlink()
                ),
                "metadata_change_only": True,
            }
        )

    manifest = {
        "event": "INFERENCE_METADATA_COMPATIBILITY_RECOVERY",
        "reason": "vLLM 0.9.2 rejects FSDPQwen3ForCausalLM; the FSDP wrapper architecture metadata is not a vLLM model registry entry.",
        "scientific_protocol_changed": False,
        "canonical_exports_modified": False,
        "allowed_change": {
            "field": "architectures",
            "from": ["FSDPQwen3ForCausalLM"],
            "to": ["Qwen3ForCausalLM"],
        },
        "runs": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "views": len(records)}))


if __name__ == "__main__":
    main()
