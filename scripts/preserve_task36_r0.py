#!/usr/bin/env python3
"""Safely snapshot Task117's ephemeral R0 without touching the source.

This script is intentionally dependency-free so it can be streamed to the
authorized server with its standard Python. It hashes source bytes before,
during, and after the copy, independently hashes the destination, and uses the
same canonical inventory digest as task86_wiring.task117_model_tree_identity.
It never deletes or overwrites an existing path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import time
from typing import Any


SOURCE = Path("/dev/shm/rlsd_task117_rebuild")
DESTINATION = Path("/mnt/data/ywj/task36_r0_preservation_20261026")
HISTORICAL_TASK117_TREE_SHA256 = (
    "56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e"
)
MIN_FREE_AFTER_COPY = 192 * 1024**3
BLOCK_BYTES = 8 * 1024**2


def _emit(event: str, **fields: Any) -> None:
    print(json.dumps({"event": event, **fields}, sort_keys=True), flush=True)


def sha256_file(path: Path, *, progress: Any = None) -> str:
    digest = hashlib.sha256()
    with path.open("rb", buffering=0) as stream:
        while True:
            block = stream.read(BLOCK_BYTES)
            if not block:
                break
            digest.update(block)
            if progress is not None:
                progress(len(block))
    return digest.hexdigest()


def _walk_regular_files(root: Path) -> list[Path]:
    root_stat = root.lstat()
    if stat.S_ISLNK(root_stat.st_mode) or not stat.S_ISDIR(root_stat.st_mode):
        raise ValueError(f"source is not a real directory: {root}")
    files: list[Path] = []
    for current, directories, filenames in os.walk(root, followlinks=False):
        parent = Path(current)
        for name in directories:
            child = parent / name
            child_stat = child.lstat()
            if not stat.S_ISDIR(child_stat.st_mode) or stat.S_ISLNK(child_stat.st_mode):
                raise ValueError(f"source contains a symlink/non-directory: {child}")
        for name in filenames:
            child = parent / name
            child_stat = child.lstat()
            if not stat.S_ISREG(child_stat.st_mode) or stat.S_ISLNK(child_stat.st_mode):
                raise ValueError(f"source contains a symlink/non-regular file: {child}")
            files.append(child)
    return sorted(files, key=lambda p: p.relative_to(root).as_posix())


def _file_stat_record(path: Path, root: Path) -> dict[str, Any]:
    info = path.stat(follow_symlinks=False)
    return {
        "path": path.relative_to(root).as_posix(),
        "size_bytes": info.st_size,
        "device": info.st_dev,
        "inode": info.st_ino,
        "mtime_ns": info.st_mtime_ns,
        "ctime_ns": info.st_ctime_ns,
        "mode": stat.S_IMODE(info.st_mode),
        "uid": info.st_uid,
        "gid": info.st_gid,
    }


def inventory(root: Path, *, with_hashes: bool) -> dict[str, Any]:
    files = _walk_regular_files(root)
    rows: list[dict[str, Any]] = []
    total_bytes = 0
    for path in files:
        row = _file_stat_record(path, root)
        total_bytes += row["size_bytes"]
        if with_hashes:
            row["sha256"] = sha256_file(path)
        rows.append(row)
    tree_hash = tree_sha256_from_rows(rows) if with_hashes else None
    return {
        "file_count": len(rows),
        "total_bytes": total_bytes,
        "tree_sha256": tree_hash,
        "files": rows,
    }


def tree_sha256_from_rows(rows: list[dict[str, Any]]) -> str:
    digest_rows = [
        {"path": row["path"], "size_bytes": row["size_bytes"], "sha256": row["sha256"]}
        for row in rows
    ]
    digest_rows.sort(key=lambda row: row["path"])
    canonical = json.dumps(
        digest_rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _check_lsof_clear(root: Path) -> None:
    executable = shutil.which("lsof")
    if not executable:
        raise RuntimeError("lsof is unavailable; cannot verify source has no open handles")
    result = subprocess.run(
        [executable, "-t", "+D", str(root)],
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if result.stdout.strip():
        raise RuntimeError(f"source has open file handles held by PIDs: {result.stdout.strip()}")
    if result.returncode not in (0, 1):
        raise RuntimeError(
            f"lsof could not establish a clean source: rc={result.returncode}; {result.stderr.strip()}"
        )


def _copy_and_hash(source: Path, target: Path, expected_size: int, progress_state: dict[str, Any]) -> str:
    digest = hashlib.sha256()
    file_bytes = 0
    last_reported = 0
    start = time.monotonic()
    with source.open("rb", buffering=0) as src, target.open("xb", buffering=0) as dst:
        os.chmod(target, 0o600)
        while True:
            block = src.read(BLOCK_BYTES)
            if not block:
                break
            dst.write(block)
            digest.update(block)
            file_bytes += len(block)
            progress_state["copied_bytes"] += len(block)
            if file_bytes - last_reported >= 1024**3 or file_bytes == expected_size:
                elapsed = max(time.monotonic() - start, 1e-9)
                _emit(
                    "copy_progress",
                    path=source.name,
                    file_bytes=file_bytes,
                    file_total_bytes=expected_size,
                    total_copied_bytes=progress_state["copied_bytes"],
                    total_bytes=progress_state["total_bytes"],
                    mib_per_second=round(file_bytes / elapsed / 1024**2, 2),
                )
                last_reported = file_bytes
        dst.flush()
        os.fsync(dst.fileno())
    if file_bytes != expected_size:
        raise RuntimeError(f"copied byte count differs for {source.name}: {file_bytes} != {expected_size}")
    return digest.hexdigest()


def preserve(
    source: Path = SOURCE,
    destination: Path = DESTINATION,
    *,
    expected_file_count: int = 14,
    minimum_free_after_bytes: int = MIN_FREE_AFTER_COPY,
) -> dict[str, Any]:
    source = source.absolute()
    source_lstat = source.lstat()
    if stat.S_ISLNK(source_lstat.st_mode) or not stat.S_ISDIR(source_lstat.st_mode):
        raise ValueError(f"source root is not a real directory: {source}")
    source = source.resolve(strict=True)
    destination = destination.absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"refusing to overwrite destination: {destination}")
    if not destination.parent.is_dir():
        raise FileNotFoundError(f"destination parent does not exist: {destination.parent}")

    source_owner = source.stat().st_uid
    if source_owner != os.getuid():
        raise PermissionError(f"source owner uid {source_owner} != current uid {os.getuid()}")
    parent_owner = destination.parent.stat().st_uid
    if parent_owner != os.getuid():
        raise PermissionError(
            f"destination parent owner uid {parent_owner} != current uid {os.getuid()}"
        )

    _check_lsof_clear(source)
    metadata = inventory(source, with_hashes=False)
    if metadata["file_count"] != expected_file_count:
        raise RuntimeError(
            f"unexpected R0 file count: {metadata['file_count']} != {expected_file_count}"
        )
    available_before = shutil.disk_usage(destination.parent).free
    available_after = available_before - metadata["total_bytes"]
    if available_after < minimum_free_after_bytes:
        raise OSError(
            "insufficient destination space: projected free bytes after copy "
            f"{available_after} < {minimum_free_after_bytes}"
        )
    pre = inventory(source, with_hashes=True)
    if metadata["files"] != [
        {key: value for key, value in row.items() if key != "sha256"}
        for row in pre["files"]
    ]:
        raise RuntimeError("source metadata changed between inventory and pre-hash")

    destination.mkdir(mode=0o700)
    os.chmod(destination, 0o700)
    model_partial = destination / ".model.partial"
    model_final = destination / "model"
    model_partial.mkdir(mode=0o700)
    os.chmod(model_partial, 0o700)
    source_files = _walk_regular_files(source)
    expected_by_path = {row["path"]: row for row in pre["files"]}
    progress_state = {"copied_bytes": 0, "total_bytes": pre["total_bytes"]}
    copy_rows: list[dict[str, Any]] = []

    try:
        for source_file in source_files:
            rel = source_file.relative_to(source).as_posix()
            expected = expected_by_path[rel]
            _emit("copy_file_start", path=rel, size_bytes=expected["size_bytes"])
            target = model_partial / rel
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            copied_sha = _copy_and_hash(
                source_file, target, expected["size_bytes"], progress_state
            )
            if copied_sha != expected["sha256"]:
                raise RuntimeError(f"source changed or copy differs from pre-hash: {rel}")
            copy_rows.append({"path": rel, "size_bytes": expected["size_bytes"], "sha256": copied_sha})

        post = inventory(source, with_hashes=True)
        if pre["files"] != post["files"] or pre["tree_sha256"] != post["tree_sha256"]:
            raise RuntimeError("source inventory/hash changed during preservation")

        target_inventory = inventory(model_partial, with_hashes=True)
        expected_tree = pre["tree_sha256"]
        if target_inventory["tree_sha256"] != expected_tree:
            raise RuntimeError("destination tree hash differs from source tree hash")
        if target_inventory["file_count"] != pre["file_count"] or target_inventory["total_bytes"] != pre["total_bytes"]:
            raise RuntimeError("destination file count/bytes differ from source")

        os.rename(model_partial, model_final)
        manifest = {
            "schema": "TASK36_R0_BYTE_IDENTITY_MANIFEST_V1",
            "status": "CURRENT_SNAPSHOT_IDENTIFIED",
            "created_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "source_root": str(source),
            "snapshot_model_root": str(model_final),
            "source_owner_uid": source_owner,
            "destination_owner_uid": os.getuid(),
            "historical_task117_tree_sha256": HISTORICAL_TASK117_TREE_SHA256,
            "historical_task117_tree_hash_algorithm": "SHA256(canonical JSON of sorted rows {path,size_bytes,sha256}; sorted keys; compact separators; UTF-8; no trailing newline)",
            "source_before_copy": pre,
            "source_during_copy_sha256": copy_rows,
            "source_after_copy": post,
            "snapshot_after_copy": target_inventory,
            "source_stable_across_copy": True,
            "snapshot_matches_historical_task117_bytes": expected_tree == HISTORICAL_TASK117_TREE_SHA256,
            "v12_training_start_identity": "UNPROVEN_UNLESS_SEPARATE_IMMUTABLE_START_EVIDENCE_FOUND",
            "historical_expanded_sft_identity": "UNPROVEN",
            "safety": {
                "available_bytes_before_copy": available_before,
                "required_minimum_free_bytes_after_copy": minimum_free_after_bytes,
                "projected_available_bytes_after_copy": available_after,
                "source_open_handles": 0,
                "source_modified": False,
                "source_written": False,
                "gpu_training_or_evaluation_started": False,
            },
        }
        manifest_tmp = destination / ".R0_BYTE_IDENTITY_MANIFEST.json.partial"
        manifest_path = destination / "R0_BYTE_IDENTITY_MANIFEST.json"
        if manifest_path.exists() or manifest_path.is_symlink():
            raise FileExistsError(f"refusing to overwrite manifest: {manifest_path}")
        with manifest_tmp.open("x", encoding="utf-8") as stream:
            json.dump(manifest, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.rename(manifest_tmp, manifest_path)
        _emit("preservation_complete", manifest=manifest)
        return manifest
    except BaseException as exc:
        failure_path = destination / "PRESERVATION_STATUS.json"
        if not failure_path.exists() and not failure_path.is_symlink():
            failure = {
                "schema": "TASK36_R0_PRESERVATION_STATUS_V1",
                "status": "SNAPSHOT_NOT_CERTIFIED",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "source_root": str(source),
                "partial_snapshot_path": str(model_partial),
                "created_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            with failure_path.open("x", encoding="utf-8") as stream:
                json.dump(failure, stream, ensure_ascii=False, indent=2, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
        _emit("preservation_failed", error_type=type(exc).__name__, error=str(exc))
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--destination", type=Path, default=DESTINATION)
    parser.add_argument("--execute", action="store_true", help="perform the one authorized copy")
    args = parser.parse_args()
    if not args.execute:
        parser.error("pass --execute only after confirming live resources and destination safety")
    preserve(args.source, args.destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
