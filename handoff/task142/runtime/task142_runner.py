#!/usr/bin/env python3
"""Task142 entry point for the shared, source-bound four-phase runner."""

from __future__ import annotations

import os
from pathlib import Path
import sys


if os.environ.get("RLSD_TASK_QUALIFICATION_NAMESPACE") not in {None, "TASK142"}:
    raise RuntimeError("Task142 entry point refuses a conflicting qualification namespace")
os.environ["RLSD_TASK_QUALIFICATION_NAMESPACE"] = "TASK142"
repo_root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(repo_root / "handoff/task142/runtime"))
sys.path.insert(0, str(repo_root / "handoff/task137/runtime"))

from task137_runner import main


if __name__ == "__main__":
    raise SystemExit(main())
