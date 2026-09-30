#!/usr/bin/env python3
"""Execute Protocol 167 Gate D without reading/creating/consuming V4 auth."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
V4_AUTH = TASK04_ROOT / "status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V4.json"
ATTESTATION = TASK04_ROOT / "status/task04_lr_low_recovery167_launcher_preflight.json"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-root", type=Path, required=True)
    parser.add_argument("--bundle-commit", required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    args = parser.parse_args()
    if V4_AUTH.exists() or V4_AUTH.is_symlink():
        raise SystemExit("Gate D requires V4 authorization to remain absent")
    if (TASK04_ROOT / "runs/lr_low_recovery167").exists():
        raise SystemExit("Gate D requires the recovery167 run root to remain absent")
    evidence = args.bundle_root / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01"
    sys.path.insert(0, str(evidence / "runtime"))
    from task04_lr_low_recovery167_preflight import run_preflight

    result = run_preflight(
        bundle_root=args.bundle_root,
        inventory_path=args.inventory,
        source_commit=args.bundle_commit,
        attestation_path=ATTESTATION,
        purpose="gate_d",
    )
    if V4_AUTH.exists() or V4_AUTH.is_symlink() or (TASK04_ROOT / "runs/lr_low_recovery167").exists():
        raise SystemExit("Gate D changed an authorization/run root unexpectedly")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
