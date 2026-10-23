#!/usr/bin/env python3
"""Task149 entry point; fixes the namespace before loading the shared runner."""
from __future__ import annotations

import os
from pathlib import Path
import sys

os.environ["RLSD_TASK_QUALIFICATION_NAMESPACE"] = "TASK149"
SHARED_RUNTIME = Path(__file__).resolve().parents[3] / "handoff/task137/runtime"
if str(SHARED_RUNTIME) not in sys.path:
    sys.path.insert(0, str(SHARED_RUNTIME))

from task137_runner import main


if __name__ == "__main__":
    raise SystemExit(main())
