#!/usr/bin/env python3
"""Run one Task125 Docker phase with a disk-growth guard.

The guard monitors the filesystem containing DockerRootDir and terminates only
the process group it launched if the configured growth/free-space thresholds or
wall-clock limit are reached. It never removes images, containers, or cache.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


EXPECTED_ROOT = Path("/mnt/data/ywj/task125_f592bd63_20261022")
ALLOWED_PHASES = {
    "base-pull",
    "build",
    "build-repair1",
    "pristine",
    "pristine-repair1",
    "reference",
    "reset-01",
    "reset-02",
}
EXPECTED_CONTAINER_NAMES = {
    "pristine": "task125-f592bd63-pristine",
    "pristine-repair1": "task125-f592bd63-pristine-repair1",
    "reference": "task125-f592bd63-reference",
    "reset-01": "task125-f592bd63-reset-01",
    "reset-02": "task125-f592bd63-reset-02",
}
CONTAINER_LABEL_KEY = "org.rlsd.task125"
CONTAINER_LABEL_VALUE = "task125-f592bd63-20261022"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=sorted(ALLOWED_PHASES))
    parser.add_argument("--baseline-free-bytes", type=int, required=True)
    parser.add_argument("--growth-stop-bytes", type=int, required=True)
    parser.add_argument("--minimum-free-bytes", type=int, required=True)
    parser.add_argument("--warning-growth-bytes", type=int, required=True)
    parser.add_argument("--timeout-seconds", type=int, required=True)
    parser.add_argument("--container-name")
    if "--" in sys.argv[1:]:
        separator = sys.argv.index("--", 1)
        control_args = sys.argv[1:separator]
        command = sys.argv[separator + 1 :]
    else:
        control_args = sys.argv[1:]
        command = []
    args = parser.parse_args(control_args)

    expected_container = EXPECTED_CONTAINER_NAMES.get(args.phase)
    if expected_container:
        if args.container_name != expected_container:
            parser.error("container name must match this Task125 phase")
    elif args.container_name is not None:
        parser.error("container name is only valid for a container phase")

    root = EXPECTED_ROOT
    log_dir = root / "logs"
    if not root.is_dir() or not log_dir.is_dir():
        parser.error("Task125 output root and logs directory must already exist")
    if not command:
        parser.error("provide one command after --")

    log_path = log_dir / f"{args.phase}.log"
    monitor_path = log_dir / f"{args.phase}-disk.tsv"
    if log_path.exists() or monitor_path.exists():
        parser.error("phase evidence already exists; refusing to overwrite or retry")
    try:
        log = log_path.open("xb")
        monitor = monitor_path.open("x", encoding="utf-8")
    except FileExistsError:
        parser.error("phase evidence already exists; refusing to overwrite or retry")

    monitor.write("utc\tfree_bytes\tdelta_from_baseline_bytes\tstate\n")
    monitor.flush()
    started = time.monotonic()
    child = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
        close_fds=True,
    )
    warned = False
    stop_reason: str | None = None

    try:
        while child.poll() is None:
            free_bytes = os.statvfs("/var/lib/docker").f_bavail * os.statvfs(
                "/var/lib/docker"
            ).f_frsize
            delta = args.baseline_free_bytes - free_bytes
            elapsed = time.monotonic() - started
            state = "running"
            if not warned and delta >= args.warning_growth_bytes:
                state = "warning-growth"
                warned = True
                print(
                    f"Task125 {args.phase}: disk-growth warning at {delta} bytes",
                    flush=True,
                )
            if delta >= args.growth_stop_bytes:
                stop_reason = "growth-stop-threshold"
            elif free_bytes <= args.minimum_free_bytes:
                stop_reason = "minimum-free-space-threshold"
            elif elapsed >= args.timeout_seconds:
                stop_reason = "phase-timeout"

            if stop_reason:
                state = f"stop:{stop_reason}"
            monitor.write(
                f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\t"
                f"{free_bytes}\t{delta}\t{state}\n"
            )
            monitor.flush()

            if stop_reason:
                print(
                    f"Task125 {args.phase}: stopping owned process group "
                    f"pid={child.pid}, reason={stop_reason}",
                    flush=True,
                )
                try:
                    os.killpg(child.pid, signal.SIGINT)
                except ProcessLookupError:
                    pass
                try:
                    child.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(child.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        try:
                            os.killpg(child.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        child.wait()
                if args.container_name:
                    label = subprocess.run(
                        [
                            "docker",
                            "inspect",
                            "--format",
                            f"{{{{index .Config.Labels \"{CONTAINER_LABEL_KEY}\"}}}}",
                            args.container_name,
                        ],
                        check=False,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                        text=True,
                        timeout=15,
                    )
                    if label.returncode == 0 and label.stdout.strip() == CONTAINER_LABEL_VALUE:
                        subprocess.run(
                            ["docker", "stop", "--time", "10", args.container_name],
                            check=False,
                            stdout=log,
                            stderr=subprocess.STDOUT,
                            timeout=20,
                        )
                break

            time.sleep(3)
    finally:
        rc = child.wait()
        free_bytes = os.statvfs("/var/lib/docker").f_bavail * os.statvfs(
            "/var/lib/docker"
        ).f_frsize
        delta = args.baseline_free_bytes - free_bytes
        monitor.write(
            f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\t"
            f"{free_bytes}\t{delta}\tfinal:rc={rc};stop={stop_reason or 'none'}\n"
        )
        monitor.flush()
        monitor.close()
        log.close()

    print(
        f"Task125 {args.phase}: rc={rc}, stop={stop_reason or 'none'}, "
        f"free_bytes={free_bytes}, delta_bytes={delta}, log={log_path}",
        flush=True,
    )
    return 125 if stop_reason else rc


if __name__ == "__main__":
    sys.exit(main())
