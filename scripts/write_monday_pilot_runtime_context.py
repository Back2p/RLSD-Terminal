#!/usr/bin/env python3
"""Record the frozen, offline H8 dependency-relay runtime contract.

This writes only a new local execution-context JSON.  It does not start
Apptainer, Ray, vLLM, or any model process.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--managed-python", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite existing runtime context: {args.output}")
    if not args.apptainer.is_file() or not os.access(args.apptainer, os.X_OK):
        raise FileNotFoundError(f"frozen Apptainer executable is not executable: {args.apptainer}")

    sys.path.insert(0, str((args.repo_root / "scripts").resolve()))
    import formal_v23_diversity_h8_screen as h8

    relay = args.bundle / "relay"
    relay_logs = args.output.parent / "relay_logs"
    relay_logs.mkdir(parents=True, exist_ok=True)
    contract = h8.build_dependency_relay_contract(
        relay=relay,
        managed_python=args.managed_python,
        uv_cache=args.bundle / "relay" / "uv_cache_seed",
        relay_logs=relay_logs,
    )
    payload: dict[str, Any] = {
        "schema_version": "formal_v23_monday_pilot_runtime_context_v1",
        "dependency_strategy": contract["dependency_strategy"],
        "dependency_relay": contract["dependency_relay"],
        "instance_binds": contract["instance_binds"],
        "instance_environment": contract["instance_environment"],
        "apptainer_path": str(args.apptainer.resolve()),
        "source_commit": h8.SOURCE_COMMIT,
        "runtime_manifest_sha256": h8.R2_RUNTIME_MANIFEST_SHA256,
        "relay_manifest_sha256": h8.R2_RELAY_MANIFEST_SHA256,
        "bundle_manifest_sha256": h8.R2_BUNDLE_MANIFEST_SHA256,
        "pilot_model_calls": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
        "blind_evaluation_trajectories": 0,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    print(json.dumps({"output": str(args.output.resolve()), "source_commit": h8.SOURCE_COMMIT, "dependency_strategy": contract["dependency_strategy"]}, sort_keys=True))


if __name__ == "__main__":
    main()
