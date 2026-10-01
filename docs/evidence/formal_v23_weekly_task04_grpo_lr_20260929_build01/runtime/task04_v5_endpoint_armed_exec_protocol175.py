#!/usr/bin/env python3
"""Stdlib-only READY/GO trampoline for the frozen Protocol175 endpoint command."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--descriptor", required=True)
    parser.add_argument("--ready-fd", required=True, type=int)
    parser.add_argument("--go-fd", required=True, type=int)
    parser.add_argument("--exec-error-fd", required=True, type=int)
    parser.add_argument("--descriptor-sha256", required=True)
    args = parser.parse_args(argv)

    descriptor_path = Path(args.descriptor)
    if descriptor_path.is_symlink() or not descriptor_path.is_file():
        raise RuntimeError("prepared execution descriptor is missing or symlinked")
    descriptor_raw = descriptor_path.read_bytes()
    if hashlib.sha256(descriptor_raw).hexdigest() != args.descriptor_sha256:
        raise RuntimeError("prepared execution descriptor SHA256 changed before READY")
    descriptor = json.loads(descriptor_raw.decode("utf-8"))
    executable = descriptor.get("executable")
    command_argv = descriptor.get("argv")
    cwd = descriptor.get("cwd")
    environment = descriptor.get("environment")
    if not isinstance(executable, str) or not executable:
        raise RuntimeError("descriptor executable is invalid")
    if not isinstance(command_argv, list) or not command_argv or any(not isinstance(x, str) for x in command_argv):
        raise RuntimeError("descriptor argv is invalid")
    if command_argv[0] != executable:
        raise RuntimeError("descriptor argv[0] must exactly equal executable")
    if not isinstance(cwd, str) or not Path(cwd).is_dir() or Path.cwd().resolve() != Path(cwd).resolve():
        raise RuntimeError("armed child cwd differs from descriptor")
    if not isinstance(environment, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in environment.items()):
        raise RuntimeError("descriptor environment is invalid")

    # A successful exec closes this descriptor automatically; only exec failure writes it.
    flags = fcntl.fcntl(args.exec_error_fd, fcntl.F_GETFD)
    fcntl.fcntl(args.exec_error_fd, fcntl.F_SETFD, flags | fcntl.FD_CLOEXEC)
    os.write(args.ready_fd, b"READY\n")
    signal = os.read(args.go_fd, 1)
    if signal != b"G":
        return 0
    try:
        os.execve(executable, command_argv, environment)
    except OSError as exc:
        message = f"{type(exc).__name__}: {exc}".encode("utf-8", errors="replace")[:2048]
        try:
            os.write(args.exec_error_fd, message)
        finally:
            os._exit(127)
    return 127


if __name__ == "__main__":
    raise SystemExit(main())
