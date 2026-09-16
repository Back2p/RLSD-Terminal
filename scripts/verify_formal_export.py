#!/usr/bin/env python3
"""Read-only structural/integrity check for a formal update-20 HF export."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from safetensors import safe_open
from tokenizers import Tokenizer


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", type=Path, required=True)
    args = parser.parse_args()
    export = args.path.resolve()
    index = json.loads((export / "model.safetensors.index.json").read_text(encoding="utf-8"))
    shards = sorted(set(index["weight_map"].values()))
    if len(shards) != 7:
        raise RuntimeError(f"expected 7 safetensors shards, got {len(shards)}")
    for shard in shards:
        path = export / shard
        if not path.is_file() or path.stat().st_size <= 0:
            raise RuntimeError(f"missing or empty shard: {path}")
        with safe_open(str(path), framework="pt", device="cpu") as handle:
            if not list(handle.keys()):
                raise RuntimeError(f"empty safetensors shard: {path}")
    Tokenizer.from_file(str(export / "tokenizer.json"))
    config = json.loads((export / "config.json").read_text(encoding="utf-8"))
    if config.get("model_type") != "qwen3":
        raise RuntimeError(f"unexpected model_type: {config.get('model_type')}")
    print(json.dumps({"status": "PASS", "path": str(export), "shards": len(shards)}))


if __name__ == "__main__":
    main()
