#!/usr/bin/env python3
"""Emit a normalized, non-mutating identity snapshot of the task initial state."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess


LOG_DIR = Path("/home/user/logs")


def command_version(argv: list[str]) -> str | None:
    try:
        result = subprocess.run(
            argv,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=5,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return result.stdout.splitlines()[0] if result.stdout.splitlines() else ""


def main() -> int:
    if not LOG_DIR.is_dir():
        raise SystemExit("initial logs directory missing")
    files = []
    for path in sorted(LOG_DIR.iterdir(), key=lambda item: item.name):
        info = path.stat()
        record = {
            "name": path.name,
            "is_file": path.is_file(),
            "mode_octal": format(stat.S_IMODE(info.st_mode), "04o"),
            "size_bytes": info.st_size,
        }
        if path.is_file():
            record["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        files.append(record)

    tools = {}
    for name in (
        "python3",
        "python3.12",
        "pip3",
        "pytest",
        "uv",
        "uvx",
        "grep",
        "awk",
        "sed",
        "wc",
        "tee",
    ):
        tools[name] = {
            "path": shutil.which(name),
            "version": command_version(
                {
                    "python3": ["python3", "--version"],
                    "python3.12": ["python3.12", "--version"],
                    "pip3": ["pip3", "--version"],
                    "pytest": ["pytest", "--version"],
                    "uv": ["uv", "--version"],
                    "uvx": ["uvx", "--version"],
                    "grep": ["grep", "--version"],
                    "awk": ["awk", "--version"],
                    "sed": ["sed", "--version"],
                    "wc": ["wc", "--version"],
                    "tee": ["tee", "--version"],
                }[name]
            ),
        }

    os_release = {}
    for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            os_release[key] = value.strip('"')

    snapshot = {
        "cwd": os.getcwd(),
        "uid": os.getuid(),
        "os_release": {key: os_release.get(key) for key in ("ID", "VERSION_ID")},
        "logs_dir_mode_octal": format(stat.S_IMODE(LOG_DIR.stat().st_mode), "04o"),
        "logs_dir_entries": files,
        "tools": tools,
        "normalization": "Excludes mtimes, container ID/hostname, and other ephemeral metadata.",
    }
    print(json.dumps(snapshot, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
