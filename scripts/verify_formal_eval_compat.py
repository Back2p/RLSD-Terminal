#!/usr/bin/env python3
"""Verify config-only compatibility views without re-reading model weights."""

from __future__ import annotations

import argparse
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


def without_architecture(config: dict[str, object]) -> dict[str, object]:
    result = dict(config)
    result.pop("architectures", None)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--creation-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    creation = json.loads(args.creation_manifest.read_text(encoding="utf-8"))
    creation_by_run = {row["run"]: row for row in creation["runs"]}
    records = []
    for rel in RUNS:
        canonical = (args.root / rel / "exports/global_step_20/policy").resolve()
        compat = (args.root / rel / "eval_compat/global_step_20/policy").resolve()
        canonical_config = json.loads((canonical / "config.json").read_text(encoding="utf-8"))
        eval_config = json.loads((compat / "config.json").read_text(encoding="utf-8"))
        if canonical_config["architectures"] != ["FSDPQwen3ForCausalLM"]:
            raise RuntimeError(f"unexpected canonical architecture for {rel}")
        if eval_config["architectures"] != ["Qwen3ForCausalLM"]:
            raise RuntimeError(f"unexpected eval architecture for {rel}")
        if without_architecture(canonical_config) != without_architecture(eval_config):
            raise RuntimeError(f"config differs beyond architectures for {rel}")
        creation_row = creation_by_run.get(rel)
        if creation_row is None or not creation_row["metadata_change_only"]:
            raise RuntimeError(f"missing creation identity evidence for {rel}")
        weight_names = creation_row["weight_and_index_sha256"].keys()
        for name in weight_names:
            canonical_path = canonical / name
            compat_path = compat / name
            if not canonical_path.is_file() or not compat_path.is_file():
                raise RuntimeError(f"missing weight/index file for {rel}: {name}")
            if not os.path.samefile(canonical_path, compat_path):
                raise RuntimeError(f"eval view is not reusing canonical file for {rel}: {name}")
        records.append(
            {
                "run": rel,
                "config_diff_gate": "PASS",
                "weight_identity_gate": "PASS",
                "canonical_architectures": canonical_config["architectures"],
                "eval_architectures": eval_config["architectures"],
                "weight_index_files": len(list(weight_names)),
            }
        )
    result = {
        "status": "PASS",
        "config_diff_gate": "PASS",
        "weight_identity_gate": "PASS",
        "canonical_exports_modified": False,
        "runs": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "runs": len(records)}))


if __name__ == "__main__":
    main()
