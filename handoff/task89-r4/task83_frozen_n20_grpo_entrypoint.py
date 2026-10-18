"""Task89-only import shim for the byte-frozen Task83 trainer.

Importing this shim defines the frozen training entrypoint but never calls
main(). Ray must be able to import this stable module name in a child process.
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
    raise ImportError(f"Task83 frozen trainer SHA mismatch: {_trainer_sha256}")

__task89_shim_path__ = str(_shim_path)
__task89_shim_sha256__ = _shim_sha256
__task89_trainer_sha256__ = _trainer_sha256
__file__ = str(TASK83_TRAINER)
exec(compile(_trainer_bytes, str(TASK83_TRAINER), "exec"), globals(), globals())
