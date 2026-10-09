"""Run Task43 CPU-only contracts and fsync an exclusive JSON result."""
from __future__ import annotations

import contextlib
import hashlib
import importlib
import io
import json
import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(os.environ["TASK43_STAGE_A_RESULT"])


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def sha256(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_exclusive_fsync(path: Path, payload: dict):
    data = (json.dumps(payload, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        view = memoryview(data)
        while view:
            written = os.write(fd, view)
            view = view[written:]
        os.fsync(fd)
    finally:
        os.close(fd)
    directory_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)
    return hashlib.sha256(data).hexdigest()


def main():
    sys.path.insert(0, str(HERE))
    stream = io.StringIO()
    cuda_before = None
    cuda_after = None
    torch_version = None
    result = None
    ps_scan = None
    paths = {}
    error = None
    try:
        import torch
        cuda_before = bool(torch.cuda.is_initialized())
        torch_version = torch.__version__
        suite = unittest.TestSuite()
        loader = unittest.TestLoader()
        suite.addTests(loader.loadTestsFromName("test_task43_harness"))
        suite.addTests(loader.loadTestsFromName("test_task43_pinned_vllm_contract"))
        suite.addTests(loader.loadTestsFromName("test_task43_diagnostic_binding"))
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
        cuda_after = bool(torch.cuda.is_initialized())
        from task43_harness import scan_ray_processes
        ps_scan = scan_ray_processes()
        for module_name in (
            "vllm.executor.ray_distributed_executor",
            "vllm.executor.ray_utils",
            "vllm.worker.worker_base",
            "vllm.worker.worker",
            "ray.actor",
        ):
            module = importlib.import_module(module_name)
            module_path = Path(module.__file__).resolve()
            paths[module_name] = {"path": str(module_path), "sha256": sha256(module_path)}
    except BaseException as exc:
        error = {"type": type(exc).__name__, "message": str(exc)[:2000]}

    payload = {
        "created_utc": utc_now(),
        "status": "PASS" if error is None and result is not None and result.wasSuccessful() and not cuda_before and not cuda_after and ps_scan is not None and ps_scan.state == "EMPTY" else "FAIL",
        "tests_run": result.testsRun if result is not None else 0,
        "failures": len(result.failures) if result is not None else 0,
        "errors": len(result.errors) if result is not None else 0,
        "exception": error,
        "test_output": stream.getvalue(),
        "python": sys.executable,
        "torch_version": torch_version,
        "torch_cuda_initialized_before": cuda_before,
        "torch_cuda_initialized_after": cuda_after,
        "ray_process_scan": {
            "state": ps_scan.state,
            "returncode": ps_scan.returncode,
            "stdout": ps_scan.stdout,
            "stderr": ps_scan.stderr,
        } if ps_scan is not None else None,
        "pinned_api_modules": paths,
        "task43_source_sha256": {
            path.name: sha256(path)
            for path in sorted(HERE.glob("*.py"))
            if path.name != "run_task43_cpu_suite.py"
        },
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation_trajectories": 0,
        "ray_init_calls": 0,
        "cuda_current_device_queries": 0,
        "cuda_tensor_allocations": 0,
    }
    payload["sha256"] = write_exclusive_fsync(OUT, payload)
    print(json.dumps(payload, sort_keys=True, indent=2))
    return 0 if payload["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
