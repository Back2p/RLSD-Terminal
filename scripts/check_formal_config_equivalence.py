#!/usr/bin/env python3
"""Fail when baseline/RLSD formal configs differ outside the frozen allowlist."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


ALLOWED_DIFFERENCES = {
    "trainer.terminal_rlsd.enabled",
    "trainer.terminal_rlsd.evidence_dir",
    "trainer.run_name",
    "trainer.ckpt_path",
    "trainer.export_path",
}


def flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        output: dict[str, Any] = {}
        for key, child in value.items():
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            output.update(flatten(child, child_prefix))
        return output
    return {prefix: value}


def compare(baseline: dict[str, Any], rlsd: dict[str, Any]) -> list[str]:
    left, right = flatten(baseline), flatten(rlsd)
    differences = sorted(key for key in set(left) | set(right) if left.get(key) != right.get(key))
    forbidden = [key for key in differences if key not in ALLOWED_DIFFERENCES]
    if baseline.get("trainer", {}).get("terminal_rlsd", {}).get("enabled") is not False:
        raise AssertionError("baseline terminal_rlsd.enabled must be false")
    if rlsd.get("trainer", {}).get("terminal_rlsd", {}).get("enabled") is not True:
        raise AssertionError("RLSD terminal_rlsd.enabled must be true")
    if forbidden:
        raise AssertionError(f"forbidden baseline/RLSD config differences: {forbidden}")
    return differences


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--rlsd", type=Path, required=True)
    args = parser.parse_args()
    differences = compare(
        json.loads(args.baseline.read_text(encoding="utf-8")),
        json.loads(args.rlsd.read_text(encoding="utf-8")),
    )
    print(json.dumps({"status": "PASS", "allowed_differences": differences}, sort_keys=True))


if __name__ == "__main__":
    main()
