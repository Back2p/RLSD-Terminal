#!/usr/bin/env python3
"""Build and verify the immutable Formal v2.3 dependency-relay manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any


RELAY_VERSION = "formal-v23-shared-runtime-repair-20260921-r1"
EXPECTED_CURL_SHA256 = "ac5b899dd52c7556ca75325e68980f20817265b2d45a6705dba7278b1157a766"
RELAY_FILES = (
    "root_local_bin/apt-get",
    "root_local_bin/curl",
    "root_local_bin/env",
    "root_local_bin/uv",
    "root_local_bin/uvx",
    "root_local_bin/uvx-real",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_summary(path: Path) -> dict[str, Any]:
    files: list[tuple[str, int, str, str]] = []
    unreadable: list[str] = []
    if path.is_dir():
        for item in sorted(path.rglob("*")):
            relative = item.relative_to(path).as_posix()
            try:
                if item.is_symlink():
                    target = os.readlink(item)
                    target_bytes = target.encode("utf-8")
                    files.append((relative, len(target_bytes), hashlib.sha256(target_bytes).hexdigest(), "symlink"))
                elif item.is_file():
                    files.append((relative, item.stat().st_size, sha256_file(item), "file"))
            except OSError:
                # A uv virtualenv cache can contain links into /root that are
                # intentionally not readable by the project user.  Record the
                # path as part of the identity instead of following it or
                # silently dropping the cache from the manifest.
                unreadable.append(relative)
    digest = hashlib.sha256()
    for relative, size, file_hash, kind in files:
        encoded = relative.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
        digest.update(size.to_bytes(8, "big"))
        digest.update(kind.encode("ascii"))
        digest.update(bytes.fromhex(file_hash))
    return {
        "exists": path.is_dir(),
        "file_count": len(files),
        "total_bytes": sum(size for _, size, _, _ in files),
        "tree_sha256": digest.hexdigest(),
        "symlink_count": sum(kind == "symlink" for _, _, _, kind in files),
        "unreadable_paths": unreadable,
        "complete_file_hash": not unreadable,
    }


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def build_manifest(relay: Path) -> dict[str, Any]:
    if not relay.is_dir():
        raise RuntimeError(f"relay directory missing: {relay}")
    executables: dict[str, Any] = {}
    for relative in RELAY_FILES:
        path = relay / relative
        if not path.is_file():
            raise RuntimeError(f"relay executable missing: {path}")
        if not os.access(path, os.X_OK):
            raise RuntimeError(f"relay executable is not executable: {path}")
        executables[relative] = {
            "bytes": path.stat().st_size,
            "mode": oct(path.stat().st_mode & 0o777),
            "sha256": sha256_file(path),
        }
    if executables["root_local_bin/curl"]["sha256"] != EXPECTED_CURL_SHA256:
        raise RuntimeError("existing curl relay hash does not match the frozen artifact")
    payload: dict[str, Any] = {
        "schema_version": "formal_v23_dependency_relay_manifest_v1",
        "relay_version": RELAY_VERSION,
        "executables": executables,
        "allowed_apt_get_argv": [["update"], ["install", "-y", "curl"]],
        "unsupported_apt_get_policy": "nonzero_no_system_fallback_no_network",
        "curl_installer_url": "https://astral.sh/uv/0.9.5/install.sh",
        "expected_curl_sha256": EXPECTED_CURL_SHA256,
        "directories": {
            "apt_archives": tree_summary(relay / "apt_archives"),
            "uv_cache": tree_summary(relay / "uv_cache"),
        },
        "mount_contract": [
            "root_local_bin:/root/.local/bin:ro",
            "apt_archives:/var/cache/apt/archives",
            "uv_cache:/root/.cache/uv",
        ],
        "instance_environment": {
            "HOME": "/root",
            "PATH": "/root/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "FORMAL_V23_RELAY_BIN": "/root/.local/bin",
        },
    }
    payload["manifest_sha256"] = canonical_sha(payload)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--relay", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = build_manifest(args.relay.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "manifest_sha256": manifest["manifest_sha256"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
