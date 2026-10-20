"""Shared fail-closed file and claim helpers for Task98 stage executors.

Importing this module is model-free. It never creates claims, launches
processes, imports a model library, or mutates an output tree.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
from typing import Any, Mapping

CLAIM_SCHEMA = "TASK98_SFT_GRPO_ATOMIC_CLAIM_V1"
CLAIM_STAGES = ("SFT", "M2_PRIME_MERGE", "GRPO")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
GIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def reject_symlink_components(path: Path, label: str, *, allow_missing: bool = False) -> Path:
    """Normalize an absolute path and reject symlinks in every existing component.

    Checking only the leaf is insufficient for private run roots: a regular-looking
    child can still resolve through a symlinked parent onto another filesystem.
    Missing suffixes are allowed only for paths that are expected not to exist yet.
    """
    raw = Path(path)
    if not raw.is_absolute():
        raise ValueError(f"{label} must be an absolute path")
    normalized = Path(os.path.abspath(str(raw)))
    current = Path(normalized.anchor)
    for component in normalized.parts[1:]:
        current = current / component
        try:
            metadata = current.lstat()
        except FileNotFoundError:
            if allow_missing:
                continue
            raise
        if stat.S_ISLNK(metadata.st_mode):
            raise ValueError(f"{label} has a symlinked path component: {current}")
    return normalized


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False) + "\n").encode("utf-8")


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value).rstrip(b"\n")).hexdigest()


def require_real_file(path: Path, label: str) -> Path:
    target = reject_symlink_components(path, label)
    if not target.is_file():
        raise ValueError(f"{label} must be an existing regular non-symlink file")
    return target.resolve(strict=True)


def require_real_directory(path: Path, label: str) -> Path:
    target = reject_symlink_components(path, label)
    if not target.is_dir():
        raise ValueError(f"{label} must be an existing real directory")
    return target.resolve(strict=True)


def write_json_exclusive(path: Path, value: Mapping[str, Any]) -> str:
    """Create a JSON receipt once; never replace an existing receipt."""
    target = reject_symlink_components(path, "receipt path", allow_missing=True)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    reject_symlink_components(target, "receipt path", allow_missing=True)
    raw = (json.dumps(dict(value), sort_keys=True, indent=2,
                      ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        offset = 0
        while offset < len(raw):
            offset += os.write(fd, raw[offset:])
        os.fsync(fd)
    finally:
        os.close(fd)
    directory_fd = os.open(target.parent, os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)
    return hashlib.sha256(raw).hexdigest()


def append_jsonl_fsync(path: Path, value: Mapping[str, Any]) -> None:
    target = reject_symlink_components(path, "event ledger", allow_missing=True)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    reject_symlink_components(target, "event ledger", allow_missing=True)
    raw = canonical_bytes(dict(value))
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        written = os.write(fd, raw)
        if written != len(raw):
            raise OSError("short write while persisting Task98 event")
        os.fsync(fd)
    finally:
        os.close(fd)


def read_json(path: Path, label: str) -> dict[str, Any]:
    source = require_real_file(path, label)
    try:
        value = json.loads(source.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} must contain a JSON object")
    return value


def validate_training_claim(
    claim_path: Path,
    *,
    run_root: Path,
    expected_binding: Mapping[str, Any],
    expected_claim_sha_env: str = "TASK98_TRAINING_CLAIM_SHA256",
) -> dict[str, Any]:
    """Validate a separately-created atomic claim; this function never writes it."""
    claim_file = require_real_file(claim_path, "Task98 atomic training claim")
    actual_sha = sha256_file(claim_file)
    supplied_sha = os.environ.get(expected_claim_sha_env, "")
    if not SHA256_RE.fullmatch(supplied_sha) or supplied_sha != actual_sha:
        raise PermissionError("Task98 executor is not bound to the exact persisted training claim")
    claim = read_json(claim_file, "Task98 atomic training claim")
    if claim.get("schema") != CLAIM_SCHEMA or not isinstance(claim.get("claim_id"), str) or not claim["claim_id"]:
        raise ValueError("Task98 training claim schema or claim_id is invalid")
    one_shot = claim.get("one_shot")
    if (not isinstance(one_shot, Mapping)
            or one_shot.get("no_retry_or_resume") is not True
            or tuple(one_shot.get("stages", ())) != CLAIM_STAGES):
        raise PermissionError("Task98 claim must bind exactly one SFT->merge->GRPO chain without retry")
    binding = claim.get("binding")
    if not isinstance(binding, Mapping):
        raise ValueError("Task98 training claim lacks an immutable binding")
    if str(Path(str(binding.get("task98_run_root", ""))).resolve(strict=False)) != str(
            Path(run_root).resolve(strict=False)):
        raise ValueError("Task98 claim run-root identity mismatch")
    for key, expected in expected_binding.items():
        if binding.get(key) != expected:
            raise ValueError(f"Task98 training claim binding mismatch: {key}")
    source_commit = binding.get("source_commit_sha")
    if not isinstance(source_commit, str) or not GIT_SHA_RE.fullmatch(source_commit):
        raise ValueError("Task98 training claim must bind a full source commit SHA")
    return {
        "claim": claim,
        "claim_sha256": actual_sha,
        "claim_id": claim["claim_id"],
        "source_commit_sha": source_commit,
        "binding": dict(binding),
    }
