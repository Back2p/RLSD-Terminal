#!/usr/bin/env python3
"""Task141 entrypoint for the shared, frozen four-phase qualification runner."""

from __future__ import annotations

import os
from pathlib import Path
import sys


if os.environ.get("RLSD_TASK_QUALIFICATION_NAMESPACE") not in {None, "TASK141"}:
    raise RuntimeError("Task141 entrypoint refuses a conflicting qualification namespace")
os.environ["RLSD_TASK_QUALIFICATION_NAMESPACE"] = "TASK141"
repo_root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(repo_root / "handoff/task137/runtime"))

from task137_runner import main


if __name__ == "__main__":
    raise SystemExit(main())
