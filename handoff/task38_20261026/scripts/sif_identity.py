"""Strict, single-pass byte identity check for a regular SIF file."""

from __future__ import annotations

import hashlib
import os
import re
import stat
from pathlib import Path


class SIFIdentityError(ValueError):
    """Raised when a file cannot be proven to match the frozen identity."""


def verify_sif_identity(path: str | os.PathLike[str], expected_bytes: int, expected_sha256: str) -> dict[str, int | str]:
    if isinstance(expected_bytes, bool) or not isinstance(expected_bytes, int) or expected_bytes < 0:
        raise SIFIdentityError("expected byte count must be a non-negative integer")
    if not isinstance(expected_sha256, str) or re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256) is None:
        raise SIFIdentityError("expected SHA256 must be 64 hexadecimal characters")

    file_path = Path(path)
    nofollow = getattr(os, "O_NOFOLLOW", None)
    if nofollow is None:
        raise SIFIdentityError("platform lacks O_NOFOLLOW; cannot safely verify source")
    nonblock = getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(file_path, os.O_RDONLY | nofollow | nonblock)
    except OSError as exc:
        raise SIFIdentityError(f"cannot safely open source file: {exc}") from exc

    digest = hashlib.sha256()
    byte_count = 0
    try:
        with os.fdopen(fd, "rb", closefd=True) as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise SIFIdentityError("source is not a regular file")
            while block := stream.read(8 * 1024 * 1024):
                byte_count += len(block)
                digest.update(block)
    except OSError as exc:
        raise SIFIdentityError(f"source read failed: {exc}") from exc

    actual_sha256 = digest.hexdigest()
    if byte_count != expected_bytes:
        raise SIFIdentityError(f"byte count mismatch: expected {expected_bytes}, got {byte_count}")
    if actual_sha256 != expected_sha256.lower():
        raise SIFIdentityError(f"SHA256 mismatch: expected {expected_sha256.lower()}, got {actual_sha256}")
    return {"bytes": byte_count, "sha256": actual_sha256}
