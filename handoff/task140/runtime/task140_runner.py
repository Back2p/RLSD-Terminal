#!/usr/bin/env python3
"""Task140's versioned namespace over the shared Task137 production runner."""

from __future__ import annotations

import os
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[3]
TASK137_RUNTIME = REPO_ROOT / "handoff/task137/runtime"
if str(TASK137_RUNTIME) not in sys.path:
    sys.path.insert(0, str(TASK137_RUNTIME))

current = os.environ.get("RLSD_TASK_QUALIFICATION_NAMESPACE")
if current not in (None, "TASK140"):
    raise SystemExit("Task140 refuses a conflicting qualification namespace")
os.environ["RLSD_TASK_QUALIFICATION_NAMESPACE"] = "TASK140"


def main(argv: list[str] | None = None) -> int:
    """Run Task140 gates through the shared production implementation."""
    from task137_runner import main as shared_main

    return shared_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
