#!/usr/bin/env python3
"""Task138 entrypoint using the tested Task137 production state machine.

Task138 changes the run namespace and state root only. Phase orchestration,
Verifier classification, container lifecycle, and summary validation remain
the shared production implementation in task137_runner.
"""

from __future__ import annotations

import os
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[3]
TASK137_RUNTIME = REPO_ROOT / "handoff/task137/runtime"
if str(TASK137_RUNTIME) not in sys.path:
    sys.path.insert(0, str(TASK137_RUNTIME))

if os.environ.get("RLSD_TASK_QUALIFICATION_NAMESPACE") not in (None, "TASK138"):
    raise SystemExit("Task138 entrypoint refuses a conflicting run namespace")
os.environ["RLSD_TASK_QUALIFICATION_NAMESPACE"] = "TASK138"

from task137_runner import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
