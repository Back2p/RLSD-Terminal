#!/usr/bin/env python3
"""Verify that Task-16 runtime configs only adapt artifact paths.

Frozen resolved configs remain the scientific reference.  Runtime copies may
change only paths needed to point the SkyRL loader and provenance/evidence
writers at YWJ-owned run artifacts; all algorithmic and model fields must be
identical.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _walk(left: Any, right: Any, path: str = ""):
    if isinstance(left, dict) and isinstance(right, dict):
        for key in sorted(set(left) | set(right)):
            yield from _walk(left.get(key), right.get(key), f"{path}.{key}" if path else key)
        return
    if isinstance(left, list) and isinstance(right, list):
        for index in range(max(len(left), len(right))):
            a = left[index] if index < len(left) else None
            b = right[index] if index < len(right) else None
            yield from _walk(a, b, f"{path}[{index}]")
        return
    if left != right:
        yield path, left, right


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--frozen-dir", type=Path, required=True)
    parser.add_argument("--runtime-dir", type=Path, required=True)
    args = parser.parse_args()

    allowed_prefixes = {
        "data.train_data[0]",
        "trainer.ckpt_path",
        "trainer.export_path",
        "trainer.max_ckpts_to_keep",
        "trainer.turn_credit.provenance_path",
        "trainer.terminal_rlsd.evidence_dir",
    }
    results = []
    for runtime in sorted(args.runtime_dir.glob("*.json")):
        frozen = args.frozen_dir / runtime.name
        if not frozen.is_file():
            raise FileNotFoundError(frozen)
        left = json.loads(frozen.read_text(encoding="utf-8"))
        right = json.loads(runtime.read_text(encoding="utf-8"))
        diffs = list(_walk(left, right))
        disallowed = [item for item in diffs if item[0] not in allowed_prefixes]
        if disallowed:
            raise AssertionError(f"{runtime.name} has disallowed config changes: {disallowed[:5]}")
        results.append({"config": runtime.name, "status": "PASS", "allowed_path_diffs": [item[0] for item in diffs]})
    if len(results) != 6:
        raise AssertionError(f"expected six runtime configs, found {len(results)}")
    print(json.dumps({"status": "PASS", "configs": results}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
