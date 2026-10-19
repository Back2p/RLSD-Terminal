#!/usr/bin/env python3
"""Task93-only adapter for one frozen Task86 DEV evaluation.

This adapter imports the immutable Task92 implementation only for its pinned
read-only identity/data helpers. It fixes the persisted-core-preflight contract
by recording the real top-level ``free_bytes`` field required by the unchanged
N20 core. It never edits Task92, Task86, Task90, the model, or the evaluator.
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
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

TASK92_ROOT = Path("/mnt/data/ywj/task92_weight_interp_20261019")
TASK92_ADAPTER = TASK92_ROOT / "task92_eval.py"
TASK92_ADAPTER_SHA256 = "4b4b777b17a65f5868b82d8d5420be7f95f5912da302956d49cd6cf17d16046e"
TASK92_PREFLIGHT = TASK92_ROOT / "status/task92_fixed_dev/TASK92_PREFLIGHT.json"
TASK92_PREFLIGHT_SHA256 = "67571eda1b29e1a67701ece7a83162dce96a6458965c72fa2c9049ea481bb63a"
TASK92_CLAIM = TASK92_ROOT / "status/task92_fixed_dev/TASK92_EVAL_CLAIM.json"
TASK92_CLAIM_SHA256 = "cb7c6657ba97dea4f12c5ecaae861e71efd9d29adb2ea912c8f5904796795e0e"
TASK92_RUN = TASK92_ROOT / "runs/task92_interp_fixed_dev"

TASK90_ROOT = Path("/mnt/data/ywj/task90_parser_20261019")
TASK90_PREFLIGHT = TASK90_ROOT / "status/TASK90_PREFLIGHT.json"
TASK90_PREFLIGHT_SHA256 = "ae37d3b948c3b9ea23eb65c032a2ce76913288390d7330888a18a612d67d487f"
TASK90_RUN = TASK90_ROOT / "runs/task90_m3_parser_fixeddev"

TASK93_ROOT = Path("/mnt/data/ywj/task93_weight_interp_20261019")
TASK93_STATUS = Path("/mnt/data/ywj/task93_weight_interp_20261019_status")
TASK93_RUN = TASK93_ROOT / "runs/task93_interp_fixed_dev"
TASK93_CORE_PREFLIGHT = TASK93_STATUS / "TASK93_CORE_PREFLIGHT.json"
TASK93_RESOURCE_PREFLIGHT = TASK93_STATUS / "TASK93_RESOURCE_PREFLIGHT.json"
TASK93_READY = TASK93_STATUS / "TASK93_READY_TO_EVALUATE.json"
TASK93_RESOURCE_LAUNCH = TASK93_STATUS / "TASK93_RESOURCE_BEFORE_CLAIM.json"
TASK93_CLAIM = TASK93_STATUS / "TASK93_EVAL_CLAIM.json"
TASK93_RESULT = TASK93_STATUS / "TASK93_FIXED_DEV_RESULT.json"

TASK92_SOURCE_COMMIT = "073da82ecaeee2649cdd6aee29be04efbf805793"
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


class CoreSafeBoundary(BaseException):
    """Test sentinel raised before the first run-root/model side effect."""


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


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise GateError(f"cannot import frozen helper: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_frozen_runtime():
    if sha_file(TASK92_ADAPTER) != TASK92_ADAPTER_SHA256:
        raise GateError("frozen Task92 helper SHA256 mismatch")
    helper = load_module(TASK92_ADAPTER, "task93_immutable_task92_helpers")
    harness, core, runtime, manifest, split, rows = helper._imports_and_data()
    if sha_file(Path(harness.__file__)) != TASK86_HARNESS_SHA256:
        raise GateError("frozen Task86 harness SHA256 mismatch")
    if sha_file(Path(core.__file__)) != N20_CORE_SHA256:
        raise GateError("frozen N20 core SHA256 mismatch")
    if sha_file(helper.FROZEN_MANIFEST) != DEV_MANIFEST_SHA256:
        raise GateError("frozen 40-slot DEV manifest SHA256 mismatch")
    if helper.OUTPUT_TREE_SHA != CANDIDATE_TREE_SHA256:
        raise GateError("frozen interpolation candidate tree identity mismatch")
    if sha_file(TASK92_CLAIM) != TASK92_CLAIM_SHA256:
        raise GateError("Task92 consumed claim identity changed")
    if sha_file(TASK92_PREFLIGHT) != TASK92_PREFLIGHT_SHA256:
        raise GateError("Task92 immutable preflight SHA256 mismatch")
    if sha_file(TASK90_PREFLIGHT) != TASK90_PREFLIGHT_SHA256:
        raise GateError("Task90 successful preflight SHA256 mismatch")
    entries = manifest["entries"]
    heldout = {task: rows[task] for task in split["heldout_eval_task_ids"]}
    return helper, harness, core, runtime, manifest, entries, split, rows, heldout


def _safe_boundary_line(core) -> int:
    source = Path(core.__file__).read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(source, 1):
        if line.strip() == "if RUN_DIR.exists():":
            return number
    raise GateError("could not locate the first safe pre-model boundary in the exact core")


def _call_core_to_boundary(core, manifest, entries, rows, persisted_path: Path,
                           passed_preflight: dict[str, Any], run_dir: Path,
                           safe_line: int) -> dict[str, Any]:
    saved = {name: getattr(core, name) for name in ("PREFLIGHT_PATH", "RUN_DIR", "DISK_GUARD_BYTES")}
    observed: dict[str, Any] = {}
    core.PREFLIGHT_PATH = persisted_path
    core.RUN_DIR = run_dir
    core.DISK_GUARD_BYTES = DISK_FLOOR_BYTES

    def tracer(frame, event, arg):
        if frame.f_code is core.run_base.__code__ and event == "line" and frame.f_lineno == safe_line:
            observed.update({
                "line": frame.f_lineno,
                "disk_guard_bytes": frame.f_globals.get("DISK_GUARD_BYTES"),
                "persisted_free_bytes": json.loads(frame.f_globals["PREFLIGHT_PATH"].read_text()).get("free_bytes"),
            })
            raise CoreSafeBoundary()
        return tracer

    try:
        if core.run_base.__globals__ is not core.__dict__:
            raise GateError("run_base globals are not the imported core module dict")
        sys.settrace(tracer)
        try:
            core.run_base(manifest, entries, rows, passed_preflight)
        except CoreSafeBoundary:
            pass
        finally:
            sys.settrace(None)
    finally:
        for name, value in saved.items():
            setattr(core, name, value)
    reached = observed.get("line") == safe_line
    if reached and run_dir.exists():
        raise GateError("core probe unexpectedly created a run root")
    return {"reached_first_safe_boundary": reached, "safe_boundary_line": safe_line, **observed}


def exercise_real_core_predicate(helper, core, harness, manifest, entries, rows, heldout,
                                 actual_free_bytes: int) -> dict[str, Any]:
    """Execute the real core predicate with persisted controls; no run root/claim."""
    task92_record = json.loads(TASK92_PREFLIGHT.read_text(encoding="utf-8"))
    task90_record = json.loads(TASK90_PREFLIGHT.read_text(encoding="utf-8"))
    if "free_bytes" in task92_record:
        raise GateError("Task92 historical control changed; expected its original missing top-level free_bytes")
    if "free_bytes" not in task90_record:
        raise GateError("Task90 successful control lacks the expected persisted top-level free_bytes")
    if not TASK90_RUN.is_dir():
        raise GateError("Task90 successful 40-slot run root is unavailable")
    task90_summary = json.loads((TASK90_RUN / "summary.json").read_text(encoding="utf-8"))
    if task90_summary.get("completed_trajectories") != 40:
        raise GateError("Task90 successful-control summary is not 40/40 complete")

    free = int(actual_free_bytes)
    safe_line = _safe_boundary_line(core)
    task92_dynamic = dict(task92_record)
    task92_dynamic["free_bytes"] = free
    task92_dynamic["evaluator_script_sha256"] = N20_CORE_SHA256
    with tempfile.TemporaryDirectory(prefix="task93-core-predicate-") as td:
        base = Path(td)
        # Historical Task92 negative reproduction: durable record has no top-level free_bytes.
        try:
            _call_core_to_boundary(core, manifest, entries, heldout, TASK92_PREFLIGHT,
                                   task92_dynamic, base / "task92-unused-run", safe_line)
        except RuntimeError as exc:
            task92_error = str(exc)
        else:
            raise GateError("Task92 historical preflight unexpectedly passed the actual core predicate")

        # Same real core accepts the already successful Task90 durable-preflight shape.
        task90_dynamic = dict(task90_record)
        task90_dynamic["free_bytes"] = free
        task90_dynamic["evaluator_script_sha256"] = N20_CORE_SHA256
        task90_positive = _call_core_to_boundary(core, manifest, entries, heldout, TASK90_PREFLIGHT,
                                                 task90_dynamic, base / "task90-unused-run", safe_line)

        # Task93's exact durable-file schema: Task92 identity record plus the missing real value.
        task93_fixture = dict(task92_record)
        task93_fixture.update({
            "status": "TASK93_CORE_DISK_GATE_PRECLAIM_PASS",
            "task": "Task93 fixed interpolation candidate on frozen Task86 DEV",
            "free_bytes": free,
            "task93_disk_guard_bytes": DISK_FLOOR_BYTES,
            "task93_reservation_bytes": RESERVATION_BYTES,
        })
        fixture_path = base / "task93-core-preflight.json"
        fixture_path.write_text(json.dumps(task93_fixture, sort_keys=True))
        task93_dynamic = dict(task93_fixture)
        task93_dynamic["free_bytes"] = free
        task93_dynamic["evaluator_script_sha256"] = N20_CORE_SHA256
        task93_positive = _call_core_to_boundary(core, manifest, entries, heldout, fixture_path,
                                                 task93_dynamic, base / "task93-unused-run", safe_line)

        # Synthetic negative control only; this is not presented as the live disk value.
        low = DISK_FLOOR_BYTES - 1
        low_fixture = dict(task93_fixture)
        low_fixture["free_bytes"] = low
        low_path = base / "low-disk.json"
        low_path.write_text(json.dumps(low_fixture, sort_keys=True))
        low_passed = dict(low_fixture)
        low_passed["evaluator_script_sha256"] = N20_CORE_SHA256
        try:
            _call_core_to_boundary(core, manifest, entries, heldout, low_path,
                                   low_passed, base / "low-disk-unused-run", safe_line)
        except RuntimeError as exc:
            low_error = str(exc)
        else:
            raise GateError("low-disk negative control unexpectedly passed")

        identity_changed = dict(task93_dynamic)
        identity_changed["evaluation_manifest_sha256"] = "0" * 64
        try:
            _call_core_to_boundary(core, manifest, entries, heldout, fixture_path,
                                   identity_changed, base / "identity-unused-run", safe_line)
        except RuntimeError as exc:
            identity_error = str(exc)
        else:
            raise GateError("core-identity negative control unexpectedly passed")

    return {
        "task92_historical_preflight_missing_free_bytes": True,
        "task92_actual_core_rejection": task92_error,
        "task90_preflight_free_bytes": task90_record["free_bytes"],
        "task90_actual_core_positive_control": task90_positive,
        "task93_actual_core_positive_control": task93_positive,
        "low_disk_negative_control": {"rejected": True, "synthetic_free_bytes": low, "error": low_error},
        "identity_negative_control": {"rejected": True, "error": identity_error},
        "core_module": core.__name__,
        "run_base_module": core.run_base.__module__,
        "run_base_globals_same_module_dict": core.run_base.__globals__ is core.__dict__,
        "core_sha256": sha_file(Path(core.__file__)),
        "disk_guard_bytes": DISK_FLOOR_BYTES,
        "actual_free_bytes": free,
        "cuda_initialized": False,
        "model_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "eval_trajectories": 0,
        "claim_created": False,
        "task92_run_root_exists": TASK92_RUN.exists(),
        "task93_run_root_exists": TASK93_RUN.exists(),
        "task93_claim_exists": TASK93_CLAIM.exists(),
    }


def verify_resource_snapshot(resource: dict[str, Any]) -> None:
    disk = int(resource.get("disk_free_bytes", -1))
    ram = int(resource.get("ram_available_bytes", -1))
    gpus = resource.get("gpus") or []
    uuids = {str(g.get("uuid")) for g in gpus}
    if disk < RESERVATION_BYTES + DISK_FLOOR_BYTES:
        raise GateError("fresh disk guard failed: free < 128GiB reservation + 64GiB floor")
    if ram < RAM_FLOOR_BYTES:
        raise GateError("fresh RAM guard failed: available < 128GiB")
    if len(gpus) != 8 or uuids != EXPECTED_GPU_UUIDS:
        raise GateError("fresh GPU inventory differs from the eight frozen RTX4090 UUIDs")
    if resource.get("compute_pids"):
        raise GateError("fresh GPU resource gate found compute PIDs")
    if any(int(g.get("memory_used_mib", -1)) != 0 for g in gpus):
        raise GateError("fresh GPU resource gate found nonzero GPU memory use")


def model_cpu_structural_load(helper) -> dict[str, Any]:
    import gc
    import torch
    from transformers import AutoModelForCausalLM

    before_cuda = torch.cuda.is_initialized()
    model, info = AutoModelForCausalLM.from_pretrained(
        str(helper.MODEL), local_files_only=True, trust_remote_code=False,
        torch_dtype=torch.float32, low_cpu_mem_usage=True, output_loading_info=True,
    )
    try:
        param_count = sum(p.numel() for p in model.parameters())
        bad = {k: info.get(k) for k in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs") if info.get(k)}
        ok = (model.config.model_type == "qwen3" and len(model.model.layers) == 36 and
              param_count == helper.EXPECTED_NUMEL and not bad and
              all(p.device.type == "cpu" for p in model.parameters()) and
              not before_cuda and not torch.cuda.is_initialized())
        if not ok:
            raise GateError(f"CPU structural load failed: {bad}")
        return {"status": "PASS", "model_type": model.config.model_type,
                "layers": len(model.model.layers), "parameters": param_count,
                "device": "cpu", "cuda_initialized_before_after": [before_cuda, torch.cuda.is_initialized()],
                "missing_unexpected_mismatched_errors": bad}
    finally:
        del model
        gc.collect()


def check_paths_fresh(*, require_preflight: bool) -> None:
    for path in (TASK93_ROOT, TASK93_STATUS, TASK93_RUN, TASK93_CLAIM, TASK93_RESOURCE_LAUNCH):
        if path.is_symlink():
            raise GateError(f"Task93 protected path is a symlink: {path}")
    if TASK93_RUN.exists() or TASK93_CLAIM.exists() or TASK93_RESOURCE_LAUNCH.exists():
        raise GateError("Task93 run/claim/launch-resource evidence already exists; no retry/resume")
    if require_preflight:
        if not all(p.is_file() for p in (TASK93_CORE_PREFLIGHT, TASK93_RESOURCE_PREFLIGHT, TASK93_READY)):
            raise GateError("Task93 complete immutable preflight evidence is required")
    elif any(p.exists() or p.is_symlink() for p in (TASK93_CORE_PREFLIGHT, TASK93_RESOURCE_PREFLIGHT, TASK93_READY)):
        raise GateError("Task93 preflight already exists; refusing overwrite or repeat")


def probe_mode() -> None:
    helper, harness, core, runtime, manifest, entries, split, rows, heldout = load_frozen_runtime()
    resource = harness._resource_snapshot()
    verify_resource_snapshot(resource)
    result = exercise_real_core_predicate(helper, core, harness, manifest, entries, rows, heldout,
                                          int(resource["disk_free_bytes"]))
    result["resource_snapshot"] = resource
    import torch
    result["cuda_initialized_after"] = torch.cuda.is_initialized()
    print(json.dumps(result, sort_keys=True, indent=2), flush=True)


def preflight_mode(github_commit: str) -> None:
    check_paths_fresh(require_preflight=False)
    if not re.fullmatch(r"[0-9a-f]{40}", github_commit):
        raise GateError("preflight requires exact reverse-verified GitHub commit SHA")
    helper, harness, core, runtime, manifest, entries, split, rows, heldout = load_frozen_runtime()
    if sha_file(helper.BUILD_RECEIPT) != helper.RECEIPT_SHA:
        raise GateError("frozen candidate build receipt changed")
    if not helper.CPU_LOAD.is_file():
        raise GateError("Task92 CPU structural load receipt missing")
    old_cpu_load = json.loads(helper.CPU_LOAD.read_text(encoding="utf-8"))
    if old_cpu_load.get("status") != "TASK92_CPU_STRUCTURAL_LOAD_PASS" or old_cpu_load.get("model_tree_sha256") != CANDIDATE_TREE_SHA256:
        raise GateError("Task92 CPU structural load receipt is not bound to the frozen candidate")
    cpu_load = model_cpu_structural_load(helper)
    model = helper._model_and_tokenizer_gates(harness, split, rows)
    resource = harness._resource_snapshot()
    verify_resource_snapshot(resource)
    core_probe = exercise_real_core_predicate(helper, core, harness, manifest, entries, rows, heldout,
                                              int(resource["disk_free_bytes"]))
    import torch
    if torch.cuda.is_initialized():
        raise GateError("CPU-only Task93 preflight initialized CUDA")

    task92_claim_sha = sha_file(TASK92_CLAIM)
    core_record = json.loads(TASK92_PREFLIGHT.read_text(encoding="utf-8"))
    core_record.update({
        "status": "TASK93_CORE_DISK_GATE_PRECLAIM_PASS",
        "task": "Task93 fixed interpolation candidate on frozen Task86 DEV",
        "github_source_commit": github_commit,
        "task92_aborted_claim_sha256": task92_claim_sha,
        "task92_evaluator_sha256": TASK92_ADAPTER_SHA256,
        "task93_evaluator_sha256": sha_file(Path(__file__).resolve()),
        "task86_harness_sha256": TASK86_HARNESS_SHA256,
        "n20_core_sha256": N20_CORE_SHA256,
        "evaluation_manifest_sha256": DEV_MANIFEST_SHA256,
        "parquet_sha256": PARQUET_SHA256,
        "model": model,
        "runtime": runtime,
        "resource": resource,
        "resource_snapshot_sha256": canonical_sha(resource),
        "resource_snapshot_file_sha256": "pending-separate-attestation",
        "free_bytes": int(resource["disk_free_bytes"]),
        "disk_guard_bytes": DISK_FLOOR_BYTES,
        "disk_reservation_bytes": RESERVATION_BYTES,
        "disk_projected_after_reservation_bytes": int(resource["disk_free_bytes"]) - RESERVATION_BYTES,
        "task92_core_gate_probe": core_probe,
        "cpu_structural_model_load": cpu_load,
        "trajectory_target": TRAJECTORY_LIMIT,
        "generation_request_ceiling": GENERATION_REQUEST_LIMIT,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluations": 0,
        "cuda_initialized": False,
        "model_loads_in_preflight": 1,
        "model_calls": 0,
        "scope": "repeatedly observed Task86 DEV pool; not blind or independent generalization",
        "created_unix": time.time(),
    })
    # Bind the real serialized file hash after writing the resource snapshot.
    TASK93_STATUS.mkdir(parents=True, exist_ok=False)
    resource_sha = write_exclusive(TASK93_RESOURCE_PREFLIGHT, resource)
    core_record["resource_snapshot_file_sha256"] = resource_sha
    core_record["preflight_static_sha256"] = canonical_sha({k: v for k, v in core_record.items() if k != "created_unix"})
    write_exclusive(TASK93_CORE_PREFLIGHT, core_record)
    ready = {
        "status": "TASK93_READY_TO_EVALUATE_CONDITIONALLY",
        "github_source_commit": github_commit,
        "task93_evaluator_sha256": sha_file(Path(__file__).resolve()),
        "core_preflight_sha256": sha_file(TASK93_CORE_PREFLIGHT),
        "resource_preflight_sha256": sha_file(TASK93_RESOURCE_PREFLIGHT),
        "task92_aborted_claim_sha256": task92_claim_sha,
        "claim_absent": not TASK93_CLAIM.exists(),
        "run_root_absent": not TASK93_RUN.exists(),
        "cuda_initialized": False,
        "model_calls": 0,
        "optimizer_updates": 0,
        "timestamp_unix": time.time(),
    }
    write_exclusive(TASK93_READY, ready)
    print(json.dumps({"status": core_record["status"], "model_tree_sha256": model["candidate_tree_sha256"],
                      "free_bytes": resource["disk_free_bytes"],
                      "reservation_bytes": RESERVATION_BYTES,
                      "projected_free_bytes": resource["disk_free_bytes"]-RESERVATION_BYTES,
                      "disk_floor_bytes": DISK_FLOOR_BYTES,
                      "ram_available_bytes": resource["ram_available_bytes"],
                      "gpu_count": len(resource["gpus"]), "core_gate": core_probe,
                      "cpu_structural_model_load": cpu_load,
                      "claim_absent": True, "run_root_absent": True,
                      "model_calls": 0, "generation": 0, "optimizer_updates": 0},
                     sort_keys=True, indent=2), flush=True)


def _bind_core(helper, core, runtime: dict[str, Any], github_commit: str,
               preflight_sha: str, resource_sha: str) -> None:
    core.MODEL = helper.MODEL
    core.RUN_DIR = TASK93_RUN
    core.PREFLIGHT_PATH = TASK93_CORE_PREFLIGHT
    core.CONDITION = "TASK93_M3_CENTERED_075_M3_025_M0_WEIGHT_INTERPOLATION"
    core.SUMMARY_STATUS = "TASK93_FIXED_DEV_EVAL_COMPLETE"
    core.EVALUATION_SCOPE = "repeatedly observed Task86 DEV pool; not blind or independent generalization"
    core.PARENT_TRAINING_UPDATES = 22
    core.CHECKPOINT_TREE_SHA256 = CANDIDATE_TREE_SHA256
    core.PARENT_TRAINING_EVIDENCE = {
        "M3_lineage": "Task86 M0->Terminal SFT 17 updates->GRPO 5 updates",
        "M0_lineage": "Task83 merged-SFT initializer",
        "task92_operation": "fixed parameter interpolation only; no new updates",
        "task92_pre_model_abort_claim_sha256": TASK92_CLAIM_SHA256,
    }
    core.EXPECTED_MANIFEST_SHA256 = DEV_MANIFEST_SHA256
    core.EXPECTED_PARQUET_SHA256 = PARQUET_SHA256
    core.EXPECTED_MODEL_CONFIG_SHA256 = sha_file(helper.MODEL / "config.json")
    core.DISK_GUARD_BYTES = DISK_FLOOR_BYTES
    core.VLLM_HF_OVERRIDES = {}
    core.MAX_INPUT_TOKENS = 36_608
    core.MAX_GENERATE_TOKENS_PER_TURN = 4_096
    core.MAX_TURNS = 8
    core.MAX_OUTPUT_CHARS = 20_000
    core.MODEL_CALL_CEILING = GENERATION_REQUEST_LIMIT
    core.EVALUATION_RUNTIME_EVIDENCE = {
        "task93_evaluator_sha256": sha_file(Path(__file__).resolve()),
        "task93_github_commit": github_commit,
        "task92_pre_model_abort_claim_sha256": TASK92_CLAIM_SHA256,
        "task86_harness_sha256": TASK86_HARNESS_SHA256,
        "n20_core_sha256": N20_CORE_SHA256,
        "manifest_sha256": DEV_MANIFEST_SHA256,
        "runtime": runtime,
        "core_preflight_sha256": preflight_sha,
        "resource_before_claim_sha256": resource_sha,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
    }


def launch_mode(github_commit: str) -> None:
    check_paths_fresh(require_preflight=True)
    now = dt.datetime.now(dt.timezone.utc)
    if now >= DISPATCH_DEADLINE_UTC:
        raise GateError("Task93 dispatch cutoff passed; no claim")
    if now >= STOP_DEADLINE_UTC:
        raise GateError("Task93 stop deadline passed; no launch")
    if not re.fullmatch(r"[0-9a-f]{40}", github_commit):
        raise GateError("launch requires exact reverse-verified GitHub commit SHA")
    helper, harness, core, runtime, manifest, entries, split, rows, heldout = load_frozen_runtime()
    recorded = json.loads(TASK93_CORE_PREFLIGHT.read_text(encoding="utf-8"))
    ready = json.loads(TASK93_READY.read_text(encoding="utf-8"))
    if recorded.get("status") != "TASK93_CORE_DISK_GATE_PRECLAIM_PASS" or ready.get("status") != "TASK93_READY_TO_EVALUATE_CONDITIONALLY":
        raise GateError("Task93 sealed preflight status failed")
    if recorded.get("github_source_commit") != github_commit or ready.get("github_source_commit") != github_commit:
        raise GateError("launch commit differs from Task93 preflight binding")
    if ready.get("core_preflight_sha256") != sha_file(TASK93_CORE_PREFLIGHT):
        raise GateError("Task93 READY attestation does not bind the current core preflight")
    if recorded.get("task93_evaluator_sha256") != sha_file(Path(__file__).resolve()):
        raise GateError("Task93 evaluator source changed after preflight")
    if recorded.get("model") != helper._model_and_tokenizer_gates(harness, split, rows):
        raise GateError("candidate/model/tokenizer/prompt identity changed after preflight")
    if sha_file(TASK92_CLAIM) != TASK92_CLAIM_SHA256:
        raise GateError("Task92 historical claim changed; preserve the immutable abort record")
    resource = harness._resource_snapshot()
    verify_resource_snapshot(resource)
    if core.run_base.__globals__ is not core.__dict__:
        raise GateError("live core.run_base function globals differ from imported frozen core")

    preflight_for_core = dict(recorded)
    preflight_for_core["free_bytes"] = int(resource["disk_free_bytes"])
    preflight_for_core["evaluator_script_sha256"] = N20_CORE_SHA256
    _bind_core(helper, core, runtime, github_commit,
               sha_file(TASK93_CORE_PREFLIGHT), canonical_sha(resource))

    # Final no-side-effect gates precede the one-shot claim.
    if TASK93_RUN.exists() or TASK93_CLAIM.exists():
        raise GateError("Task93 run root/claim is no longer fresh; no retry")
    if dt.datetime.now(dt.timezone.utc) >= DISPATCH_DEADLINE_UTC:
        raise GateError("Task93 dispatch cutoff passed at final pre-claim gate")
    resource_file_sha = write_exclusive(TASK93_RESOURCE_LAUNCH, resource)
    claim = {
        "status": "TASK93_EVAL_CLAIM_CONSUMED_NO_RETRY_OR_RESUME",
        "authorization": "Back2p/RLSD-Terminal Issue #8; conditional one-time fixed Task86 DEV evaluation",
        "github_source_commit": github_commit,
        "task93_evaluator_sha256": sha_file(Path(__file__).resolve()),
        "task92_pre_model_abort_claim_sha256": TASK92_CLAIM_SHA256,
        "core_preflight_sha256": sha_file(TASK93_CORE_PREFLIGHT),
        "core_gate_attestation": recorded["task92_core_gate_probe"],
        "resource_snapshot_sha256": canonical_sha(resource),
        "resource_snapshot_file_sha256": resource_file_sha,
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
    core.EVALUATION_RUNTIME_EVIDENCE["task93_claim_sha256"] = claim_sha
    write_exclusive(TASK93_CLAIM, claim)

    # The durable claim is immediately followed by the single frozen evaluator call.
    core.run_base(manifest, entries, heldout, preflight_for_core)
    summary = json.loads((TASK93_RUN / "summary.json").read_text(encoding="utf-8"))
    if summary.get("status") != core.SUMMARY_STATUS or summary.get("completed_trajectories") != TRAJECTORY_LIMIT:
        raise GateError("Task93 one-shot did not produce exactly 40 completed trajectories")
    if int(summary.get("model_calls", -1)) > GENERATION_REQUEST_LIMIT:
        raise GateError("Task93 exceeded the 320 generation-request ceiling")
    result = {
        "status": "TASK93_FIXED_DEV_EVAL_COMPLETE",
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
    write_exclusive(TASK93_RESULT, result)
    print(json.dumps(result, sort_keys=True, indent=2), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("probe", "preflight", "launch"), required=True)
    parser.add_argument("--github-commit")
    args = parser.parse_args()
    if args.mode == "probe":
        probe_mode()
    elif args.mode == "preflight":
        if not args.github_commit:
            raise GateError("--github-commit is required")
        preflight_mode(args.github_commit)
    else:
        if not args.github_commit:
            raise GateError("--github-commit is required")
        launch_mode(args.github_commit)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"status": "TASK93_FAIL_CLOSED", "error_type": type(exc).__name__,
                          "error": str(exc)}, sort_keys=True), file=sys.stderr, flush=True)
        raise
