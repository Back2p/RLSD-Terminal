#!/usr/bin/env python3
"""Task94 one-shot evaluator for the frozen Task92 interpolation candidate.

The preclaim and launch modes call the same gate function in this interpreter.
No CUDA visibility is changed by this program.  The launch mode writes one
exclusive, fsynced claim only after every process-level, Ray, identity and
resource gate passes, then immediately calls the pinned N20 evaluator.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

TASK94_SOURCE_ROOT = Path("/mnt/data/ywj/task94_weight_interp_20261019_source")
TASK94_ROOT = Path("/mnt/data/ywj/task94_weight_interp_20261019")
TASK94_STATUS = Path("/mnt/data/ywj/task94_weight_interp_20261019_status")
TASK94_RUN = TASK94_ROOT / "runs/task94_interp_fixed_dev"
TASK94_CLAIM = TASK94_STATUS / "TASK94_EVAL_CLAIM.json"
TASK94_PREFLIGHT = TASK94_STATUS / "TASK94_GPU_VISIBILITY_PREFLIGHT.json"
TASK94_RESOURCE = TASK94_STATUS / "TASK94_RESOURCE_PREFLIGHT.json"
TASK94_READY = TASK94_STATUS / "TASK94_READY_TO_EVALUATE.json"
TASK94_RESOURCE_BEFORE_CLAIM = TASK94_STATUS / "TASK94_RESOURCE_BEFORE_CLAIM.json"
TASK94_RESULT = TASK94_STATUS / "TASK94_FIXED_DEV_RESULT.json"
TASK94_WRAPPER = TASK94_SOURCE_ROOT / "task94_launch.sh"
TASK94_ENTRYPOINT = TASK94_SOURCE_ROOT / "task94_eval.py"

TASK93_ROOT = Path("/mnt/data/ywj/task93_weight_interp_20261019")
# The adapter is byte-identical to the frozen Task93 GitHub source, packaged
# beside this Task94 entrypoint. Do not add files to the sealed Task93 root.
TASK93_ADAPTER = TASK94_SOURCE_ROOT / "task93_eval.py"
TASK93_ADAPTER_SHA256 = "74d7fce2f209d43f6fb6e03188063f92dc1ad709427ace660eff4dbbfff6927f"
TASK93_CLAIM = Path("/mnt/data/ywj/task93_weight_interp_20261019_status/TASK93_EVAL_CLAIM.json")
TASK93_CLAIM_SHA256 = "a05239d33e91387aed248beaf5a118526e14e729549643e5a744fe0a50a7d461"

TASK92_CLAIM_SHA256 = "cb7c6657ba97dea4f12c5ecaae861e71efd9d29adb2ea912c8f5904796795e0e"
TASK86_HARNESS_SHA256 = "3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4"
N20_CORE_SHA256 = "bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272"
DEV_MANIFEST_SHA256 = "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4"
PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
CANDIDATE_TREE_SHA256 = "da677cc2d57d1a119a94fce40c83a2021a1f4db35ab1bbf1806d0a4edb271db0"
RESERVATION_BYTES = 128 * 1024**3
DISK_FLOOR_BYTES = 64 * 1024**3
RAM_FLOOR_BYTES = 128 * 1024**3
TRAJECTORY_LIMIT = 40
GENERATION_REQUEST_LIMIT = 320
DISPATCH_DEADLINE_UTC = dt.datetime(2026, 10, 19, 18, 0, tzinfo=dt.timezone.utc)
STOP_DEADLINE_UTC = dt.datetime(2026, 10, 19, 23, 0, tzinfo=dt.timezone.utc)
EXPECTED_GPU_UUIDS = {
    "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
    "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
    "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
    "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
    "GPU-c864a3c2-62de-9294-0351-07ac36735d4f",
    "GPU-218deb0f-9e30-8fd0-a9e3-dd04e1962d7a",
    "GPU-dcc8a9a9-80db-18d6-12fe-535337516dc7",
    "GPU-5445fba8-bd1c-f11f-889b-280f85e7859c",
}


class GateError(RuntimeError):
    pass


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def write_exclusive(path: Path, value: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return hashlib.sha256(raw).hexdigest()


def gpu_uuid_map(host_gpus: list[dict[str, Any]]) -> dict[str, str]:
    result: dict[str, str] = {}
    for gpu in host_gpus:
        index, uuid = str(gpu.get("index")), str(gpu.get("uuid"))
        result[index] = uuid
        result[uuid] = uuid
    return result


def parse_visible_devices(value: str | None, host_gpus: list[dict[str, Any]], *, key: str) -> list[str]:
    mapping = gpu_uuid_map(host_gpus)
    if value is None:
        return sorted({str(g["uuid"]) for g in host_gpus})
    raw = value.strip()
    if not raw or raw.casefold() in {"-1", "none", "void", "nodevfiles"}:
        raise GateError(f"{key} explicitly hides CUDA devices")
    if raw.casefold() == "all":
        return sorted({str(g["uuid"]) for g in host_gpus})
    tokens = [x.strip() for x in raw.split(",")]
    if any(not t for t in tokens) or len(tokens) != len(set(tokens)):
        raise GateError(f"{key} contains an empty or duplicate device token")
    resolved: list[str] = []
    for token in tokens:
        if token not in mapping:
            raise GateError(f"{key} contains a device not in the frozen host inventory: {token}")
        resolved.append(mapping[token])
    if len(resolved) != len(set(resolved)):
        raise GateError(f"{key} resolves multiple tokens to the same GPU UUID")
    return resolved


def validate_gpu_visibility_environment(host_gpus: list[dict[str, Any]]) -> dict[str, Any]:
    if len(host_gpus) != 8 or {str(g.get("uuid")) for g in host_gpus} != EXPECTED_GPU_UUIDS:
        raise GateError("host GPU UUID set differs from the eight frozen RTX4090 UUIDs")
    cuda_raw = os.environ.get("CUDA_VISIBLE_DEVICES")
    nvidia_raw = os.environ.get("NVIDIA_VISIBLE_DEVICES")
    cuda_uuids = parse_visible_devices(cuda_raw, host_gpus, key="CUDA_VISIBLE_DEVICES")
    nvidia_uuids = parse_visible_devices(nvidia_raw, host_gpus, key="NVIDIA_VISIBLE_DEVICES")
    effective = sorted(set(cuda_uuids) & set(nvidia_uuids))
    if len(effective) < 4:
        raise GateError(f"effective process GPU visibility is {len(effective)}, requires at least 4")
    if os.environ.get("RAY_ADDRESS"):
        raise GateError("RAY_ADDRESS is set; refusing to attach to an existing/shared Ray cluster")
    return {
        "CUDA_VISIBLE_DEVICES": cuda_raw,
        "NVIDIA_VISIBLE_DEVICES": nvidia_raw,
        "effective_visible_gpu_uuids": effective,
        "effective_visible_gpu_count_from_environment": len(effective),
        "RAY_ADDRESS": os.environ.get("RAY_ADDRESS"),
    }


def _ray_processes() -> list[dict[str, Any]]:
    p = subprocess.run(["ps", "-eo", "pid=,args="], check=True, capture_output=True, text=True)
    markers = ("/raylet", "gcs_server", "ray/dashboard/", "default_worker.py", "ray::")
    found = []
    for line in p.stdout.splitlines():
        try:
            pid_s, args = line.strip().split(None, 1)
            pid = int(pid_s)
        except ValueError:
            continue
        if pid != os.getpid() and any(marker in args for marker in markers):
            found.append({"pid": pid, "args": args[:300]})
    return found


def _resolve_worker_gpu(raw: str | None, host_gpus: list[dict[str, Any]]) -> list[str]:
    return parse_visible_devices(raw, host_gpus, key="Ray worker CUDA_VISIBLE_DEVICES")


def run_ray_gpu_visibility_probe(host_gpus: list[dict[str, Any]]) -> dict[str, Any]:
    before = _ray_processes()
    if before:
        raise GateError(f"an existing Ray service/process is present; refusing to touch it: {before}")
    try:
        import ray
    except Exception as exc:
        raise GateError(f"Ray import failed in the pinned runtime: {type(exc).__name__}: {exc}") from exc
    if ray.is_initialized():
        raise GateError("Ray was already initialized in this process")

    worker_records: list[dict[str, Any]] = []
    discovered: dict[str, float] = {}
    temp_dir: str | None = None
    ray_ids: list[int] = []
    physical_uuids: list[str] = []
    # Shutdown inside this context so Ray is stopped before its session directory is removed.
    with tempfile.TemporaryDirectory(prefix="task94-ray-gpu-probe-") as td:
        temp_dir = td
        started = False
        try:
            # Do not pass num_gpus: Ray must discover host resources itself.
            ray.init(_temp_dir=td, include_dashboard=False, log_to_driver=False)
            started = True
            discovered = {str(k): float(v) for k, v in ray.cluster_resources().items()}
            if discovered.get("GPU", 0.0) < 4:
                raise GateError(f"Ray auto-discovered fewer than four GPUs: {discovered}")

            @ray.remote(num_gpus=1, num_cpus=1)
            def worker_probe(worker_index: int) -> dict[str, Any]:
                import os as worker_os
                import torch as worker_torch
                import ray as worker_ray
                before_init = worker_torch.cuda.is_initialized()
                ids = [float(x) for x in worker_ray.get_gpu_ids()]
                available = bool(worker_torch.cuda.is_available())
                count = int(worker_torch.cuda.device_count())
                after_init = worker_torch.cuda.is_initialized()
                return {
                    "worker_index": worker_index,
                    "ray_gpu_ids": ids,
                    "CUDA_VISIBLE_DEVICES": worker_os.environ.get("CUDA_VISIBLE_DEVICES"),
                    "torch_cuda_available": available,
                    "torch_cuda_device_count": count,
                    "cuda_initialized_before_after": [before_init, after_init],
                }

            refs = [worker_probe.remote(i) for i in range(4)]
            worker_records = ray.get(refs, timeout=180)
            if len(worker_records) != 4:
                raise GateError(f"Ray visibility probe returned {len(worker_records)} workers, expected 4")
            host_map = gpu_uuid_map(host_gpus)
            for record in worker_records:
                ids = record["ray_gpu_ids"]
                if len(ids) != 1 or not float(ids[0]).is_integer():
                    raise GateError(f"worker did not receive exactly one integer GPU resource ID: {record}")
                ray_id = int(ids[0])
                ray_ids.append(ray_id)
                visible = _resolve_worker_gpu(record.get("CUDA_VISIBLE_DEVICES"), host_gpus)
                if len(visible) != 1:
                    raise GateError(f"Ray worker sees {len(visible)} devices instead of its single assignment: {record}")
                ray_uuid = host_map.get(str(ray_id))
                if ray_uuid is None or ray_uuid != visible[0]:
                    raise GateError(f"Ray resource ID and child CUDA mapping disagree: {record}, resolved={visible}")
                physical_uuids.append(visible[0])
                if not record["torch_cuda_available"] or record["torch_cuda_device_count"] != 1:
                    raise GateError(f"Ray child cannot enumerate exactly its assigned CUDA device: {record}")
                if record["cuda_initialized_before_after"] != [False, False]:
                    raise GateError(f"visibility probe unexpectedly initialized a CUDA context: {record}")
            if len(set(ray_ids)) != 4 or len(set(physical_uuids)) != 4:
                raise GateError("four Ray workers were not assigned four distinct physical GPUs")
        finally:
            if started or ray.is_initialized():
                ray.shutdown()

    # Wait for and verify cleanup of this isolated local session; never kill external PIDs.
    deadline = time.monotonic() + 20
    after: list[dict[str, Any]] = []
    while time.monotonic() < deadline:
        after = _ray_processes()
        if not after:
            break
        time.sleep(0.5)
    if after:
        raise GateError(f"Ray probe did not leave a clean process state; no claim: {after}")
    return {
        "status": "RAY_GPU_VISIBILITY_4_OF_4_PASS",
        "ray_auto_discovered_resources": discovered,
        "ray_workers": worker_records,
        "unique_ray_gpu_ids": sorted(set(ray_ids)),
        "unique_physical_gpu_uuids": sorted(set(physical_uuids)),
        "ray_processes_before": before,
        "ray_processes_after": after,
        "ray_session_temp_dir": temp_dir,
        "num_gpus_fabricated": False,
        "cuda_kernels_run": False,
        "model_loaded": False,
        "inference_or_verifier_run": False,
    }


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise GateError(f"cannot load pinned Task93 helper: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _check_fresh(mode: str) -> None:
    for path in (TASK94_ROOT, TASK94_STATUS, TASK94_RUN, TASK94_CLAIM,
                 TASK94_PREFLIGHT, TASK94_RESOURCE, TASK94_READY,
                 TASK94_RESOURCE_BEFORE_CLAIM, TASK94_RESULT):
        if path.is_symlink():
            raise GateError(f"protected Task94 path is a symlink: {path}")
    if TASK94_RUN.exists() or TASK94_CLAIM.exists() or TASK94_RESOURCE_BEFORE_CLAIM.exists() or TASK94_RESULT.exists():
        raise GateError("Task94 run/claim/launch evidence exists; one-shot cannot be reused")
    if mode == "preclaim":
        if TASK94_STATUS.exists() or TASK94_ROOT.exists():
            raise GateError("Task94 status/output root is not fresh; no claim")
    else:
        if not all(p.is_file() for p in (TASK94_PREFLIGHT, TASK94_RESOURCE, TASK94_READY)):
            raise GateError("Task94 sealed preclaim attestation is incomplete")


def _negative_cuda_control() -> dict[str, Any]:
    env = dict(os.environ)
    env["CUDA_VISIBLE_DEVICES"] = ""
    env["TASK94_NEGATIVE_CONTROL"] = "1"
    command = [sys.executable, str(TASK94_ENTRYPOINT), "--mode", "gpu-env-only"]
    result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=30)
    payload = None
    for line in result.stderr.splitlines():
        try:
            candidate = json.loads(line)
        except Exception:
            continue
        if candidate.get("status") == "TASK94_GPU_ENV_REJECTED_BEFORE_IMPORTS":
            payload = candidate
            break
    if payload is None:
        payload = {"unparsed_stderr": result.stderr[-1000:]}
    if result.returncode == 0 or payload.get("status") != "TASK94_GPU_ENV_REJECTED_BEFORE_IMPORTS":
        raise GateError(f"empty CUDA_VISIBLE_DEVICES negative control failed: rc={result.returncode}, payload={payload}")
    if payload.get("torch_imported") or payload.get("ray_imported") or payload.get("claim_exists"):
        raise GateError(f"negative control crossed an import/claim boundary: {payload}")
    return {"passed": True, "returncode": result.returncode, "result": payload,
            "ray_actors": 0, "model_calls": 0, "run_started": False, "claim_created": False}


def _verify_host_resources(harness) -> dict[str, Any]:
    resource = harness._resource_snapshot()
    if int(resource.get("disk_free_bytes", -1)) < RESERVATION_BYTES + DISK_FLOOR_BYTES:
        raise GateError("disk gate failed: need 128 GiB reservation plus 64 GiB free floor")
    if int(resource.get("ram_available_bytes", -1)) < RAM_FLOOR_BYTES:
        raise GateError("RAM gate failed: available RAM below 128 GiB")
    gpus = resource.get("gpus") or []
    if len(gpus) != 8 or {str(g.get("uuid")) for g in gpus} != EXPECTED_GPU_UUIDS:
        raise GateError("host GPU UUID inventory changed from the frozen eight-card set")
    if resource.get("compute_pids"):
        raise GateError(f"host GPU compute PID list is not empty: {resource['compute_pids']}")
    if any(int(g.get("memory_used_mib", -1)) != 0 for g in gpus):
        raise GateError("host GPU memory is nonzero")
    return resource


def _stable_gpu_identity_use(resource: dict[str, Any]) -> dict[str, Any]:
    """Keep identity/use fields while excluding instantaneous utilization noise."""
    gpus = sorted(
        ({
            "index": int(g.get("index", -1)),
            "uuid": str(g.get("uuid")),
            "memory_used_mib": int(g.get("memory_used_mib", -1)),
        } for g in (resource.get("gpus") or [])),
        key=lambda item: item["index"],
    )
    return {"gpus": gpus, "compute_pids": resource.get("compute_pids") or []}


def _bind_task94_core(task93, helper, core, runtime: dict[str, Any], github_commit: str,
                      preflight_sha: str | None, resource_sha: str | None) -> None:
    # Reuse Task93's exact pinned scientific evaluator binding, then change only
    # Task94 identity/output/evidence labels and paths.
    task93._bind_core(helper, core, runtime, github_commit,
                      preflight_sha or "PRECLAIM_PENDING", resource_sha or "PRECLAIM_PENDING")
    core.RUN_DIR = TASK94_RUN
    core.PREFLIGHT_PATH = TASK94_PREFLIGHT
    core.CONDITION = "TASK94_M3_CENTERED_075_M3_025_M0_WEIGHT_INTERPOLATION"
    core.SUMMARY_STATUS = "TASK94_FIXED_DEV_EVAL_COMPLETE"
    core.EVALUATION_SCOPE = "repeatedly observed Task86 DEV pool; not blind or independent generalization"
    parent_evidence = dict(core.PARENT_TRAINING_EVIDENCE)
    parent_evidence["task93_pre_model_abort_claim_sha256"] = TASK93_CLAIM_SHA256
    parent_evidence["task94_operation"] = "same frozen interpolation candidate; no training or weight changes"
    core.PARENT_TRAINING_EVIDENCE = parent_evidence
    evidence = dict(core.EVALUATION_RUNTIME_EVIDENCE)
    evidence.update({
        "task94_github_source_commit": github_commit,
        "task94_evaluator_sha256": sha_file(TASK94_ENTRYPOINT),
        "task94_wrapper_sha256": sha_file(TASK94_WRAPPER),
        "task93_pre_model_abort_claim_sha256": TASK93_CLAIM_SHA256,
        "task92_pre_model_abort_claim_sha256": TASK92_CLAIM_SHA256,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
    })
    core.EVALUATION_RUNTIME_EVIDENCE = evidence


def run_all_preclaim_gates(github_commit: str) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{40}", github_commit):
        raise GateError("an exact Task94 source commit is required")
    if Path(__file__).resolve() != TASK94_ENTRYPOINT.resolve():
        raise GateError("running entrypoint path differs from the frozen Task94 source path")
    if not TASK94_WRAPPER.is_file():
        raise GateError("Task94 shell wrapper is absent")
    entry_sha = sha_file(TASK94_ENTRYPOINT)
    wrapper_sha = sha_file(TASK94_WRAPPER)
    if Path(sys.executable).resolve() != Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python").resolve():
        raise GateError(f"unexpected Python executable: {sys.executable}")
    if sys.version_info[:3] != (3, 12, 14):
        raise GateError(f"unexpected Python version: {sys.version}")

    # First validate visibility using stdlib only; the empty-variable negative
    # control must stop before importing torch/Ray or touching a claim.
    if os.environ.get("TASK94_NEGATIVE_CONTROL"):
        raise GateError("negative-control marker leaked into the production process")
    if os.environ.get("CUDA_VISIBLE_DEVICES") == "" or os.environ.get("CUDA_VISIBLE_DEVICES", "").strip() == "-1":
        raise GateError("CUDA_VISIBLE_DEVICES is empty or masks every GPU")
    negative = _negative_cuda_control()

    if sha_file(TASK93_ADAPTER) != TASK93_ADAPTER_SHA256:
        raise GateError("pinned Task93 helper adapter hash changed")
    task93 = _load_module(TASK93_ADAPTER, "task94_pinned_task93_helpers")
    helper, harness, core, runtime, manifest, entries, split, rows, heldout = task93.load_frozen_runtime()
    if runtime.get("python_executable") != sys.executable or runtime.get("python_version") != "3.12.14":
        raise GateError("runtime identity differs from the frozen Task93 Python environment")
    if list(runtime.get("pythonpath", [])) != os.environ.get("PYTHONPATH", "").split(":"):
        raise GateError("effective PYTHONPATH differs from the pinned runtime order")
    if helper.OUTPUT_TREE_SHA != CANDIDATE_TREE_SHA256 or task93.DEV_MANIFEST_SHA256 != DEV_MANIFEST_SHA256:
        raise GateError("candidate or frozen 40-slot DEV identity changed")
    if task93.sha_file(TASK93_CLAIM) != TASK93_CLAIM_SHA256:
        raise GateError("Task93 consumed claim identity changed")
    if not TASK93_CLAIM.is_file():
        raise GateError("Task93 consumed claim is missing")

    resource_before = _verify_host_resources(harness)
    env_report = validate_gpu_visibility_environment(resource_before["gpus"])
    import torch
    if torch.cuda.is_initialized():
        raise GateError("CUDA context was already initialized before the visibility probe")
    parent_available = bool(torch.cuda.is_available())
    parent_count = int(torch.cuda.device_count())
    parent_initialized_after = bool(torch.cuda.is_initialized())
    if not parent_available or parent_count < 4 or parent_initialized_after:
        raise GateError(f"parent Python CUDA visibility failed: available={parent_available}, count={parent_count}, initialized={parent_initialized_after}")

    ray_probe = run_ray_gpu_visibility_probe(resource_before["gpus"])
    resource_after_probe = _verify_host_resources(harness)
    if canonical_sha(_stable_gpu_identity_use(resource_before)) != canonical_sha(
            _stable_gpu_identity_use(resource_after_probe)):
        raise GateError("host GPU identity/use changed during Ray probe")

    cpu_model = task93.model_cpu_structural_load(helper)
    model_identity = helper._model_and_tokenizer_gates(harness, split, rows)
    if model_identity.get("candidate_tree_sha256") != CANDIDATE_TREE_SHA256 or model_identity.get("prompt_ids_equal_m3") is not True:
        raise GateError("candidate/tokenizer/prompt identity gate failed")

    _bind_task94_core(task93, helper, core, runtime, github_commit, None, None)
    core_probe = task93.exercise_real_core_predicate(
        helper, core, harness, manifest, entries, rows, heldout,
        int(resource_after_probe["disk_free_bytes"]),
    )
    if not core_probe.get("task93_actual_core_positive_control", {}).get("reached_first_safe_boundary"):
        raise GateError("real N20 core positive resource predicate did not reach safe pre-model boundary")

    with tempfile.TemporaryDirectory(prefix="task94-core-preflight-") as td:
        task92_record = json.loads(task93.TASK92_PREFLIGHT.read_text(encoding="utf-8"))
        task94_fixture = dict(task92_record)
        task94_fixture.update({
            "status": "TASK94_GPU_VISIBILITY_PRECLAIM_PASS",
            "task": "Task94 fixed interpolation candidate on frozen Task86 DEV",
            "free_bytes": int(resource_after_probe["disk_free_bytes"]),
            "task94_disk_guard_bytes": DISK_FLOOR_BYTES,
            "task94_reservation_bytes": RESERVATION_BYTES,
            "evaluation_manifest_sha256": DEV_MANIFEST_SHA256,
            "evaluator_script_sha256": N20_CORE_SHA256,
        })
        persisted = Path(td) / "TASK94_GPU_VISIBILITY_PREFLIGHT.json"
        persisted.write_text(json.dumps(task94_fixture, sort_keys=True))
        core.PREFLIGHT_PATH = persisted
        core.RUN_DIR = Path(td) / "nonexistent-run-root"
        core.DISK_GUARD_BYTES = DISK_FLOOR_BYTES
        core_fixture_gate = task93._call_core_to_boundary(
            core, manifest, entries, heldout, persisted, task94_fixture,
            core.RUN_DIR, task93._safe_boundary_line(core),
        )
        if not core_fixture_gate.get("reached_first_safe_boundary"):
            raise GateError("Task94 exact persisted preflight schema failed the real core predicate")

    if torch.cuda.is_initialized():
        raise GateError("CPU/tokenizer/core preflight unexpectedly initialized CUDA")
    if TASK94_CLAIM.exists() or TASK94_RUN.exists():
        raise GateError("Task94 claim or evaluator run root appeared during preclaim checks")

    return {
        "status": "TASK94_PRECLAIM_GATES_PASS",
        "github_source_commit": github_commit,
        "entrypoint_sha256": entry_sha,
        "wrapper_sha256": wrapper_sha,
        "argv": list(sys.argv),
        "effective_env": {k: os.environ.get(k) for k in (
            "CUDA_VISIBLE_DEVICES", "NVIDIA_VISIBLE_DEVICES", "PYTHONPATH",
            "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "PYTHONDONTWRITEBYTECODE", "PATH", "RAY_ADDRESS")},
        "runtime": runtime,
        "python": {"executable": sys.executable, "version": sys.version,
                   "torch_version": torch.__version__, "ray_version": ray_probe["ray_auto_discovered_resources"]},
        "gpu_environment": env_report,
        "parent_cuda": {"is_available": parent_available, "device_count": parent_count,
                        "initialized_after_enumeration": parent_initialized_after},
        "ray_gpu_probe": ray_probe,
        "resource_before_probe": resource_before,
        "resource_after_probe": resource_after_probe,
        "negative_control": negative,
        "cpu_structural_load": cpu_model,
        "model_identity": model_identity,
        "real_core_gate": core_probe,
        "task94_exact_persisted_core_gate": core_fixture_gate,
        "claim_absent": True,
        "run_root_absent": True,
        "cuda_context_initialized": False,
        "model_forward_calls": 0,
        "model_generation_calls": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }


def _write_preclaim_attestations(gates: dict[str, Any]) -> None:
    TASK94_STATUS.mkdir(parents=True, exist_ok=False)
    resource = gates["resource_after_probe"]
    resource_sha = write_exclusive(TASK94_RESOURCE, resource)
    preflight = dict(gates)
    preflight["resource_file_sha256"] = resource_sha
    preflight["created_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    preflight_sha = write_exclusive(TASK94_PREFLIGHT, preflight)
    ready = {
        "status": "TASK94_READY_TO_EVALUATE_CONDITIONALLY",
        "github_source_commit": gates["github_source_commit"],
        "entrypoint_sha256": gates["entrypoint_sha256"],
        "wrapper_sha256": gates["wrapper_sha256"],
        "preflight_sha256": preflight_sha,
        "resource_sha256": resource_sha,
        "candidate_tree_sha256": CANDIDATE_TREE_SHA256,
        "evaluation_manifest_sha256": DEV_MANIFEST_SHA256,
        "claim_absent": not TASK94_CLAIM.exists(),
        "run_root_absent": not TASK94_RUN.exists(),
        "model_calls": 0,
        "optimizer_updates": 0,
    }
    write_exclusive(TASK94_READY, ready)


def preclaim_mode(github_commit: str) -> None:
    _check_fresh("preclaim")
    gates = run_all_preclaim_gates(github_commit)
    _write_preclaim_attestations(gates)
    print(json.dumps({"status": gates["status"], "source_sha256": gates["entrypoint_sha256"],
                      "wrapper_sha256": gates["wrapper_sha256"],
                      "CUDA_VISIBLE_DEVICES": gates["gpu_environment"]["CUDA_VISIBLE_DEVICES"],
                      "torch_gpu_count": gates["parent_cuda"]["device_count"],
                      "ray_gpu_resources": gates["ray_gpu_probe"]["ray_auto_discovered_resources"].get("GPU"),
                      "ray_worker_visibility": len(gates["ray_gpu_probe"]["ray_workers"]),
                      "free_bytes": gates["resource_after_probe"]["disk_free_bytes"],
                      "ram_available_bytes": gates["resource_after_probe"]["ram_available_bytes"],
                      "claim_absent": True, "run_root_absent": True,
                      "model_calls": 0, "generation": 0}, sort_keys=True, indent=2), flush=True)


def launch_mode(github_commit: str) -> None:
    _check_fresh("launch")
    if dt.datetime.now(dt.timezone.utc) >= DISPATCH_DEADLINE_UTC:
        raise GateError("Task94 dispatch cutoff passed; no claim")
    if dt.datetime.now(dt.timezone.utc) >= STOP_DEADLINE_UTC:
        raise GateError("Task94 stop cutoff passed; no launch")
    ready = json.loads(TASK94_READY.read_text(encoding="utf-8"))
    preflight = json.loads(TASK94_PREFLIGHT.read_text(encoding="utf-8"))
    if ready.get("status") != "TASK94_READY_TO_EVALUATE_CONDITIONALLY" or preflight.get("status") != "TASK94_PRECLAIM_GATES_PASS":
        raise GateError("Task94 preclaim status failed")
    if ready.get("github_source_commit") != github_commit or preflight.get("github_source_commit") != github_commit:
        raise GateError("Task94 source commit differs from the sealed preflight")
    if ready.get("entrypoint_sha256") != sha_file(TASK94_ENTRYPOINT) or preflight.get("entrypoint_sha256") != sha_file(TASK94_ENTRYPOINT):
        raise GateError("Task94 evaluator source changed after preflight")
    if ready.get("wrapper_sha256") != sha_file(TASK94_WRAPPER) or preflight.get("wrapper_sha256") != sha_file(TASK94_WRAPPER):
        raise GateError("Task94 wrapper changed after preflight")
    if ready.get("preflight_sha256") != sha_file(TASK94_PREFLIGHT) or ready.get("resource_sha256") != sha_file(TASK94_RESOURCE):
        raise GateError("Task94 READY attestation hash mismatch")

    # The exact same gates run again inside the eventual production launch
    # process. Any failure still occurs before claim creation.
    gates = run_all_preclaim_gates(github_commit)
    if gates["entrypoint_sha256"] != preflight["entrypoint_sha256"] or gates["wrapper_sha256"] != preflight["wrapper_sha256"]:
        raise GateError("Task94 source/wrapper changed between preclaim and launch")
    if gates["effective_env"] != preflight["effective_env"]:
        raise GateError("Task94 effective launch environment differs from preclaim")
    if gates["model_identity"] != preflight["model_identity"]:
        raise GateError("Task94 candidate/tokenizer/prompt identity differs from preclaim")
    if gates["runtime"] != preflight["runtime"]:
        raise GateError("Task94 runtime identity differs from preclaim")
    if gates["parent_cuda"]["device_count"] < 4 or len(gates["ray_gpu_probe"]["ray_workers"]) != 4:
        raise GateError("Task94 live launch GPU visibility gate failed")
    if dt.datetime.now(dt.timezone.utc) >= DISPATCH_DEADLINE_UTC:
        raise GateError("Task94 dispatch cutoff passed at final preclaim gate")

    task93 = _load_module(TASK93_ADAPTER, "task94_pinned_task93_helpers_for_launch")
    helper, harness, core, runtime, manifest, entries, split, rows, heldout = task93.load_frozen_runtime()
    _bind_task94_core(task93, helper, core, runtime, github_commit,
                      sha_file(TASK94_PREFLIGHT), canonical_sha(gates["resource_after_probe"]))
    core_preflight = dict(preflight)
    core_preflight["free_bytes"] = int(gates["resource_after_probe"]["disk_free_bytes"])
    core_preflight["evaluator_script_sha256"] = N20_CORE_SHA256
    if TASK94_RUN.exists() or TASK94_CLAIM.exists():
        raise GateError("Task94 run root/claim became non-fresh before claim")

    launch_resource_sha = write_exclusive(TASK94_RESOURCE_BEFORE_CLAIM, gates["resource_after_probe"])
    claim = {
        "status": "TASK94_EVAL_CLAIM_CONSUMED_NO_RETRY_OR_RESUME",
        "authorization": "Back2p/RLSD-Terminal Issue #9; conditional one-time fixed Task86 DEV evaluation",
        "github_source_commit": github_commit,
        "task94_evaluator_sha256": sha_file(TASK94_ENTRYPOINT),
        "task94_wrapper_sha256": sha_file(TASK94_WRAPPER),
        "task92_consumed_claim_sha256": TASK92_CLAIM_SHA256,
        "task93_consumed_claim_sha256": TASK93_CLAIM_SHA256,
        "preflight_sha256": sha_file(TASK94_PREFLIGHT),
        "launch_resource_sha256": launch_resource_sha,
        "gpu_environment": gates["gpu_environment"],
        "parent_cuda": gates["parent_cuda"],
        "ray_gpu_visibility": gates["ray_gpu_probe"],
        "evaluation_manifest_sha256": DEV_MANIFEST_SHA256,
        "n20_core_sha256": N20_CORE_SHA256,
        "task86_harness_sha256": TASK86_HARNESS_SHA256,
        "model_tree_sha256": CANDIDATE_TREE_SHA256,
        "model_formula": "FP32(0.75*M3 + 0.25*M0)",
        "trajectory_target": TRAJECTORY_LIMIT,
        "max_generation_requests": GENERATION_REQUEST_LIMIT,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "no_retry_or_resume": True,
        "consumed_unix": time.time(),
    }
    claim_sha = canonical_sha(claim)
    evidence = dict(core.EVALUATION_RUNTIME_EVIDENCE)
    evidence["task94_claim_sha256"] = claim_sha
    core.EVALUATION_RUNTIME_EVIDENCE = evidence
    write_exclusive(TASK94_CLAIM, claim)
    core.run_base(manifest, entries, heldout, core_preflight)

    summary = json.loads((TASK94_RUN / "summary.json").read_text(encoding="utf-8"))
    if summary.get("status") != core.SUMMARY_STATUS or summary.get("completed_trajectories") != TRAJECTORY_LIMIT:
        raise GateError("Task94 one-shot did not produce exactly 40 completed trajectories")
    if int(summary.get("model_calls", -1)) > GENERATION_REQUEST_LIMIT:
        raise GateError("Task94 exceeded the 320 generation-request ceiling")
    result = {
        "status": "TASK94_FIXED_DEV_EVAL_COMPLETE",
        "model_tree_sha256": CANDIDATE_TREE_SHA256,
        "model_formula": "FP32(0.75*M3 + 0.25*M0)",
        "manifest_sha256": DEV_MANIFEST_SHA256,
        "claim_sha256": claim_sha,
        "completed_trajectories": summary["completed_trajectories"],
        "success_count": summary.get("success_count"),
        "success_rate": summary.get("success_rate"),
        "model_calls": summary.get("model_calls"),
        "parser_failures": summary.get("parser_failure_count"),
        "timeouts": summary.get("timeout_count"),
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "M0_reference": "20/40",
        "M3_reference": "24/40",
        "scope": "repeatedly observed Task86 DEV; not blind/generalization/RLSD evidence",
    }
    write_exclusive(TASK94_RESULT, result)
    print(json.dumps(result, sort_keys=True, indent=2), flush=True)


def gpu_env_only_mode() -> None:
    if os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise GateError("negative control expected an explicitly empty CUDA_VISIBLE_DEVICES")
    # This branch is intentionally stdlib-only; it exits before importing torch/Ray.
    print(json.dumps({"status": "TASK94_GPU_ENV_REJECTED_BEFORE_IMPORTS",
                      "error": "CUDA_VISIBLE_DEVICES explicitly empty",
                      "torch_imported": "torch" in sys.modules,
                      "ray_imported": "ray" in sys.modules,
                      "claim_exists": TASK94_CLAIM.exists()}, sort_keys=True),
          file=sys.stderr, flush=True)
    raise SystemExit(2)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("preclaim", "launch", "gpu-env-only"), required=True)
    parser.add_argument("--github-commit")
    args = parser.parse_args()
    if args.mode == "gpu-env-only":
        gpu_env_only_mode()
    elif not args.github_commit:
        raise GateError("--github-commit is required")
    elif args.mode == "preclaim":
        preclaim_mode(args.github_commit)
    else:
        launch_mode(args.github_commit)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"status": "TASK94_FAIL_CLOSED", "error_type": type(exc).__name__,
                          "error": str(exc)}, sort_keys=True), file=sys.stderr, flush=True)
        raise
