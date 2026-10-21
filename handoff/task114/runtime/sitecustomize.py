"""Fail-closed verification hook for Task114 torchrun Python processes."""
from __future__ import annotations

import os
import sys
import traceback

if os.environ.get("TASK114_RUNTIME_ENFORCE") == "1":
    try:
        from task114_fsdp_v1 import verify_active_runtime
        verify_active_runtime()
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(78)
