#!/usr/bin/env python3
"""Gate C entry point; delegates to the same resource preflight used by Gate D/launcher."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-root", type=Path, required=True)
    parser.add_argument("--bundle-commit", required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    evidence = args.bundle_root / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01"
    sys.path.insert(0, str(evidence / "runtime"))
    from task04_lr_low_recovery167_preflight import run_preflight

    result = run_preflight(
        bundle_root=args.bundle_root,
        inventory_path=args.inventory,
        source_commit=args.bundle_commit,
        attestation_path=args.output,
        purpose="gate_c",
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
