"""Task43 shared model-free preflight and strict process-scan contract.

The same functions are called by the CUDA-only smoke and the later diagnostic
launcher. They do not import torch, Ray, vLLM, or model code.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence


class PreflightError(RuntimeError):
    pass


@dataclass(frozen=True)
class ProcessScan:
    state: str
    pids: tuple[int, ...]
    returncode: int
    stdout: str
    stderr: str


def classify_process_scan(returncode: int, stdout: str, stderr: str) -> ProcessScan:
    """Classify exactly the pinned ``ps -C ... -o pid=`` contract.

    Only rc=1 with empty stdout and stderr is a legitimate no-match. Every
    other shape not explicitly recognized is an inspection failure.
    """
    if returncode == 1 and stdout == "" and stderr == "":
        return ProcessScan("EMPTY", (), returncode, stdout, stderr)
    if returncode != 0 or stderr != "":
        raise PreflightError(
            f"PROCESS_SCAN_FAILED:rc={returncode}:stdout={stdout!r}:stderr={stderr!r}"
        )
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    if not lines or any(not line.isdecimal() for line in lines):
        raise PreflightError(
            f"PROCESS_SCAN_AMBIGUOUS:rc={returncode}:stdout={stdout!r}:stderr={stderr!r}"
        )
    pids = tuple(int(line) for line in lines)
    return ProcessScan("PRESENT", pids, returncode, stdout, stderr)


def scan_ray_processes(
    run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    timeout_seconds: float = 8.0,
) -> ProcessScan:
    argv = ["ps", "-C", "raylet,gcs_server", "-o", "pid="]
    try:
        completed = run(
            argv, capture_output=True, text=True, timeout=timeout_seconds, check=False
        )
    except subprocess.TimeoutExpired as exc:
        raise PreflightError("PROCESS_SCAN_TIMEOUT") from exc
    return classify_process_scan(completed.returncode, completed.stdout, completed.stderr)


@dataclass(frozen=True)
class PreflightPlan:
    expected_host: str
    task_root: Path
    output_root: Path
    claim_paths: tuple[Path, ...]
    model_path: Path
    config_path: Path
    expected_config_sha256: str
    absolute_deadline_epoch: float
    expected_file_sha256: tuple[tuple[Path, str], ...] = ()
    disk_guard_bytes: int = 1_000_000_000_000
    reservation_bytes: int = 2_000_000_000


class LiveOps:
    """Read-only host operations used by both actual launcher paths."""

    def host(self) -> str:
        return os.uname().nodename

    def gpus(self) -> list[dict]:
        result = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=index,uuid,memory.used,utilization.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        if result.returncode != 0 or result.stderr:
            raise PreflightError(
                f"GPU_QUERY_FAILED:rc={result.returncode}:stderr={result.stderr!r}"
            )
        rows = []
        for line in result.stdout.splitlines():
            fields = [field.strip() for field in line.split(",")]
            if len(fields) != 4:
                raise PreflightError(f"GPU_QUERY_MALFORMED_ROW:{line!r}")
            index, uuid, memory, utilization = fields
            rows.append(
                {
                    "index": int(index),
                    "uuid": uuid,
                    "memory_mib": int(memory),
                    "util_pct": int(utilization),
                }
            )
        return rows

    def compute_pids(self) -> tuple[int, ...]:
        result = subprocess.run(
            ["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        if result.returncode != 0 or result.stderr:
            raise PreflightError(
                f"COMPUTE_PID_QUERY_FAILED:rc={result.returncode}:stderr={result.stderr!r}"
            )
        values = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        if any(not value.isdecimal() for value in values):
            raise PreflightError(f"COMPUTE_PID_QUERY_MALFORMED:{values!r}")
        return tuple(int(value) for value in values)

    def process_pids(self, pids: Sequence[int]) -> tuple[int, ...]:
        """Read liveness only for PIDs captured from this fresh Task43 run."""
        expected = tuple(sorted(set(int(pid) for pid in pids)))
        if not expected:
            return ()
        if any(pid <= 0 for pid in expected):
            raise PreflightError(f"OWNED_PID_INVALID:{expected!r}")
        result = subprocess.run(
            ["ps", "-p", ",".join(map(str, expected)), "-o", "pid="],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        if result.returncode == 1 and result.stdout == "" and result.stderr == "":
            return ()
        if result.returncode != 0 or result.stderr:
            raise PreflightError(
                f"OWNED_PID_SCAN_FAILED:rc={result.returncode}:stderr={result.stderr!r}"
            )
        values = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        if not values or any(not value.isdecimal() for value in values):
            raise PreflightError(f"OWNED_PID_SCAN_AMBIGUOUS:{result.stdout!r}")
        observed = tuple(sorted(set(int(value) for value in values)))
        unexpected = set(observed) - set(expected)
        if unexpected:
            raise PreflightError(f"OWNED_PID_SCAN_RETURNED_UNREQUESTED:{sorted(unexpected)!r}")
        return observed

    def ray_processes(self) -> ProcessScan:
        return scan_ray_processes()

    def free_bytes(self) -> int:
        result = subprocess.run(
            ["df", "-B1", "--output=avail", "/mnt/data"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        if result.returncode != 0 or result.stderr:
            raise PreflightError(
                f"DISK_QUERY_FAILED:rc={result.returncode}:stderr={result.stderr!r}"
            )
        try:
            return int(result.stdout.splitlines()[-1].strip())
        except (IndexError, ValueError) as exc:
            raise PreflightError("DISK_QUERY_MALFORMED") from exc


def run_model_free_preflight(
    plan: PreflightPlan,
    ops: LiveOps,
    *,
    now_epoch: float | None = None,
) -> dict:
    """Common, side-effect-free pre-model gate for smoke/diagnostic launchers."""
    now = time.time() if now_epoch is None else now_epoch
    if ops.host() != plan.expected_host:
        raise PreflightError(f"WRONG_HOST:{ops.host()!r}")
    if now >= plan.absolute_deadline_epoch:
        raise PreflightError("ABSOLUTE_DEADLINE_REACHED")
    if not plan.task_root.is_dir() or plan.task_root.is_symlink():
        raise PreflightError("TASK_ROOT_MISSING_OR_SYMLINK")
    task_root = plan.task_root.resolve(strict=True)
    if plan.output_root.exists() or plan.output_root.is_symlink():
        raise PreflightError("OUTPUT_ROOT_COLLISION")
    output_parent = plan.output_root.parent.resolve(strict=True)
    if output_parent != task_root and task_root not in output_parent.parents:
        raise PreflightError("OUTPUT_ROOT_OUTSIDE_TASK_ROOT")
    if any(path.exists() or path.is_symlink() for path in plan.claim_paths):
        raise PreflightError("CLAIM_ALREADY_EXISTS")
    if not plan.model_path.is_dir() or plan.model_path.is_symlink():
        raise PreflightError("FROZEN_MODEL_PATH_MISSING_OR_SYMLINK")
    if not plan.config_path.is_file() or plan.config_path.is_symlink():
        raise PreflightError("FROZEN_CONFIG_MISSING_OR_SYMLINK")
    config_sha = hashlib.sha256(plan.config_path.read_bytes()).hexdigest()
    if config_sha != plan.expected_config_sha256:
        raise PreflightError("FROZEN_CONFIG_HASH_MISMATCH")
    bound_files = {}
    for path, expected_sha256 in plan.expected_file_sha256:
        if not path.is_file() or path.is_symlink():
            raise PreflightError(f"FROZEN_FILE_MISSING_OR_SYMLINK:{path}")
        actual_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual_sha256 != expected_sha256:
            raise PreflightError(f"FROZEN_FILE_HASH_MISMATCH:{path}")
        bound_files[str(path.resolve(strict=True))] = actual_sha256

    gpus = ops.gpus()
    compute_pids = ops.compute_pids()
    ray_scan = ops.ray_processes()
    if len(gpus) != 8:
        raise PreflightError(f"GPU_COUNT_NOT_EIGHT:{len(gpus)}")
    if any(row["memory_mib"] != 0 for row in gpus):
        raise PreflightError("GPU_MEMORY_NOT_IDLE")
    if compute_pids:
        raise PreflightError(f"EXTERNAL_COMPUTE_PIDS_PRESENT:{compute_pids}")
    if ray_scan.state != "EMPTY":
        raise PreflightError(f"RAY_SERVICES_PRESENT:{ray_scan.pids}")

    free = ops.free_bytes()
    projected = free - plan.reservation_bytes
    if projected < plan.disk_guard_bytes:
        raise PreflightError(
            f"PROJECTED_DISK_GUARD_FAIL:free={free}:reserve={plan.reservation_bytes}"
            f":projected={projected}:guard={plan.disk_guard_bytes}"
        )
    return {
        "status": "PASS_MODEL_FREE_PREFLIGHT",
        "host": plan.expected_host,
        "now_epoch": now,
        "absolute_deadline_epoch": plan.absolute_deadline_epoch,
        "task_root": str(task_root),
        "output_root_absent": str(plan.output_root),
        "claim_paths_absent": [str(path) for path in plan.claim_paths],
        "config_sha256": config_sha,
        "bound_file_sha256": bound_files,
        "model_path": str(plan.model_path),
        "gpus": gpus,
        "compute_pids": list(compute_pids),
        "ray_process_scan": {
            "state": ray_scan.state,
            "returncode": ray_scan.returncode,
            "stdout": ray_scan.stdout,
            "stderr": ray_scan.stderr,
        },
        "free_bytes": free,
        "reservation_bytes": plan.reservation_bytes,
        "projected_free_bytes": projected,
        "disk_guard_bytes": plan.disk_guard_bytes,
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation_trajectories": 0,
        "claim_created": False,
        "ray_initialized": False,
        "cuda_context_created_by_preflight": False,
    }


def wait_for_owned_process_exit(
    owned_pids: Sequence[int],
    ops: LiveOps,
    *,
    timeout_seconds: float,
    poll_interval_seconds: float = 1.0,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> dict:
    """Observe natural shutdown of this run's recorded processes; never signals them."""
    normalized = tuple(int(pid) for pid in owned_pids)
    if any(pid <= 0 for pid in normalized) or len(set(normalized)) != len(normalized):
        raise PreflightError(f"OWNED_PID_SET_INVALID:{normalized!r}")
    if timeout_seconds < 0 or poll_interval_seconds <= 0:
        raise PreflightError("OWNED_PID_WAIT_BOUNDS_INVALID")
    owned = set(normalized)
    started = monotonic()
    deadline = started + timeout_seconds
    observations = []
    while True:
        alive = tuple(ops.process_pids(normalized))
        compute = tuple(ops.compute_pids())
        unowned_compute = tuple(sorted(set(compute) - owned))
        observations.append(
            {
                "elapsed_seconds": round(monotonic() - started, 3),
                "owned_process_pids_alive": list(alive),
                "compute_pids": list(compute),
                "unowned_compute_pids": list(unowned_compute),
            }
        )
        if unowned_compute:
            status = "FAIL_UNOWNED_COMPUTE_PID"
            break
        if not alive and not compute:
            status = "PASS_OWNED_PROCESSES_EXITED_NATURALLY"
            break
        remaining = deadline - monotonic()
        if remaining <= 0:
            status = "TIMEOUT_OWNED_PROCESSES_REMAIN"
            break
        sleep(min(poll_interval_seconds, remaining))
    return {
        "status": status,
        "owned_pids": list(normalized),
        "timeout_seconds": timeout_seconds,
        "elapsed_seconds": round(monotonic() - started, 3),
        "observations": observations,
        "signals_sent": 0,
    }
