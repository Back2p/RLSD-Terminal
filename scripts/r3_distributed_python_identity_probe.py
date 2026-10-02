#!/usr/bin/env python3
"""Model-free worker interpreter identity probe for R3's pinned torchrun path."""

from __future__ import annotations

import json
import os
import sys


def main() -> int:
    expected = os.environ.get("R3_EXPECTED_PYTHON")
    payload = {
        "status": "R3_DISTRIBUTED_PYTHON_IDENTITY_PROBE",
        "python_executable": sys.executable,
        "python_prefix": sys.prefix,
        "python_version": ".".join(map(str, sys.version_info[:3])),
        "rank": os.environ.get("RANK"),
        "local_rank": os.environ.get("LOCAL_RANK"),
        "world_size": os.environ.get("WORLD_SIZE"),
        "torch_imported_in_worker": "torch" in sys.modules,
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "endpoint_trajectories": 0,
    }
    print(json.dumps(payload, sort_keys=True), flush=True)
    if expected is not None and sys.executable != expected:
        return 2
    if "torch" in sys.modules:
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
