"""Protocol204-only runtime environment checks; Protocol197 sources stay frozen."""

from __future__ import annotations

import os
from pathlib import Path
import stat


TORCHINDUCTOR_CACHE_DIR = "/tmp/torchinductor_r3_protocol204"


def validate_torchinductor_cache_path(path: str) -> dict[str, int | bool | str]:
    """Validate a private /tmp cache path without creating or cleaning it."""
    candidate = Path(path)
    if not candidate.is_absolute() or ".." in candidate.parts:
        raise RuntimeError("Protocol204 Inductor cache path is not a safe absolute path")
    temp_root = Path("/tmp").resolve(strict=True)
    parent = candidate.parent.resolve(strict=True)
    if parent != temp_root and temp_root not in parent.parents:
        raise RuntimeError("Protocol204 Inductor cache path must remain below /tmp")
    try:
        observed = candidate.lstat()
    except FileNotFoundError:
        return {"path": str(candidate), "exists": False, "symlink": False}
    if stat.S_ISLNK(observed.st_mode):
        raise RuntimeError("Protocol204 Inductor cache path must not be a symlink")
    if not stat.S_ISDIR(observed.st_mode):
        raise RuntimeError("Protocol204 Inductor cache path exists but is not a directory")
    if observed.st_uid != os.geteuid():
        raise RuntimeError("Protocol204 Inductor cache directory is not owned by the executor user")
    mode = stat.S_IMODE(observed.st_mode)
    if mode & 0o022:
        raise RuntimeError("Protocol204 Inductor cache directory is group/world writable")
    return {
        "path": str(candidate),
        "exists": True,
        "symlink": False,
        "uid": observed.st_uid,
        "mode": oct(mode),
    }
