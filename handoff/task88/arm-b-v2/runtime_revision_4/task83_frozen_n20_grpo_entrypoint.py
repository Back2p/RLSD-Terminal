"""Task88-only import shim for the byte-frozen Task83 trainer.

This module is deliberately named exactly as the module identity carried by
the Ray task. It executes the frozen trainer bytes with the original path as
the compile filename so Task86's hash-bound target matcher remains unchanged.
It never calls ``main`` during import.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

TASK83_TRAINER = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/"
    "post_incident_n20_20260927/training/seed17_n20_controlled_20260927/"
    "runtime/n20_exec/turn_credit_pilot_train.py"
)
TASK83_TRAINER_SHA256 = "001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915"

_shim_path = Path(__file__).resolve(strict=True)
_shim_sha256 = hashlib.sha256(_shim_path.read_bytes()).hexdigest()
_trainer_bytes = TASK83_TRAINER.read_bytes()
_trainer_sha256 = hashlib.sha256(_trainer_bytes).hexdigest()
if _trainer_sha256 != TASK83_TRAINER_SHA256:
    raise ImportError(
        "Task83 frozen trainer SHA mismatch: "
        f"expected={TASK83_TRAINER_SHA256} observed={_trainer_sha256}"
    )

__task88_shim_path__ = str(_shim_path)
__task88_shim_sha256__ = _shim_sha256
__task88_trainer_sha256__ = _trainer_sha256
__file__ = str(TASK83_TRAINER)
exec(compile(_trainer_bytes, str(TASK83_TRAINER), "exec"), globals(), globals())
