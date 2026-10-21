#!/usr/bin/env python3
"""One-shot Task120 DEV40 evaluation with verified numeric GPU mapping.

The Task118 evaluator and Task86 evaluator core remain immutable.  This file
provides a fresh Task120 claim, status/run paths, and a pre-claim real vLLM
0.9.2 GPU-device probe.  Only --mode launch may load model weights.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from task120_gpu_device_map import (
    EXPECTED_GPU_UUIDS,
    DeviceMapError,
    resolve_gpu_index_map,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
TASK118_SCRIPT = REPOSITORY_ROOT / "handoff/task118/runtime/task118_posthoc_eval.py"
PROBE_SCRIPT = Path(__file__).with_name("task120_vllm_device_probe.py").resolve()
DEPLOYMENT_PATH = Path(__file__).with_name("TASK120_DEPLOYMENT.json").resolve()
TASK120_ROOT = Path("/mnt/data/ywj/task120_posthoc_sft_dev40_20261021")
STATUS_ROOT = TASK120_ROOT / "status"
RUNS_ROOT = TASK120_ROOT / "runs"
RUN_ROOT = RUNS_ROOT / "M2_POSTHOC_CANDIDATE"
PREFLIGHT_PATH = STATUS_ROOT / "TASK120_PREFLIGHT.json"
CORE_PREFLIGHT_PATH = STATUS_ROOT / "TASK120_CORE_PREFLIGHT.json"
RESOURCE_PREFLIGHT_PATH = STATUS_ROOT / "TASK120_RESOURCE_PREFLIGHT.json"
RESOURCE_LAUNCH_PATH = STATUS_ROOT / "TASK120_RESOURCE_BEFORE_CLAIM.json"
GPU_MAP_PATH = STATUS_ROOT / "TASK120_GPU_INDEX_MAP.json"
PROBE_PATH = STATUS_ROOT / "TASK120_DEVICE_PROBE.json"
PROBE_STDOUT_PATH = STATUS_ROOT / "TASK120_DEVICE_PROBE.stdout.log"
PROBE_STDERR_PATH = STATUS_ROOT / "TASK120_DEVICE_PROBE.stderr.log"
CLAIM_PATH = STATUS_ROOT / "TASK120_EVAL_CLAIM.json"
FAILURE_PATH = STATUS_ROOT / "TASK120_FAILURE.json"
PRECLAIM_FAILURE_PATH = STATUS_ROOT / "TASK120_PRECLAIM_FAILURE.json"
COMPLETION_PATH = STATUS_ROOT / "TASK120_EVAL_RECEIPT.json"
TRANSITIONS_PATH = RUN_ROOT / "TASK120_PAIRED_TRANSITIONS.csv"

EXPECTED_BASE_COMMIT = "d5e2f0de3a7613fdcd3a095d387a6685bd203bdc"
EXPECTED_BRANCH = "codex/task120-pci-normalization-dev40-20261021"
EXPECTED_CANDIDATE_TREE_SHA256 = "56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e"
EXPECTED_TASK117_RECEIPT_SHA256 = "09d53fd3aa3ccbbb94dd1b5c651c028d27c394f3e8291586eb2a746f669bb3a9"
EXPECTED_TASK116_VERDICT_SHA256 = "284379da3398c9fb18eec505a0f1470411d9915609228804294152c3f346929d"
EXPECTED_MANIFEST_SHA256 = "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4"
EXPECTED_HARNESS_SHA256 = "3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4"
EXPECTED_N20_CORE_SHA256 = "bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272"
FIXED_PYTHON = "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
CONDITION = "TASK120_M2_POSTHOC_CANDIDATE_FIXED_DEV40"
SUMMARY_STATUS = "TASK120_POSTHOC_DEV40_EVAL_COMPLETE"
CLAIM_SCHEMA = "TASK120_DEV40_EVAL_CLAIM_V1"
FAILURE_SCHEMA = "TASK120_EVAL_FAILURE_V1"
COMPLETION_SCHEMA = "TASK120_POSTHOC_DEV40_EVAL_RECEIPT_V1"
PREFLIGHT_TTL_SECONDS = 1800

_base = None


class Task120Error(RuntimeError):
    pass


def sha256_file(path: Path | str) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def claim_file_sha256(value: dict[str, Any]) -> str:
    raw = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    return hashlib.sha256(raw).hexdigest()


def _exclusive_text(path: Path, text: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = text.encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return hashlib.sha256(raw).hexdigest()


def _actual_git_identity() -> tuple[str, str, bool]:
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPOSITORY_ROOT,
            check=True, capture_output=True, text=True, timeout=10,
        ).stdout.strip()
        branch = subprocess.run(
            ["git", "branch", "--show-current"], cwd=REPOSITORY_ROOT,
            check=True, capture_output=True, text=True, timeout=10,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain=v1"], cwd=REPOSITORY_ROOT,
            check=True, capture_output=True, text=True, timeout=10,
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise Task120Error("cannot independently identify the deployed Git checkout") from exc
    if len(head) != 40 or branch != EXPECTED_BRANCH or status.strip():
        raise Task120Error("checkout must be clean on the frozen Task120 branch")
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", EXPECTED_BASE_COMMIT, head],
        cwd=REPOSITORY_ROOT, capture_output=True, timeout=10,
    )
    if ancestor.returncode != 0:
        raise Task120Error("Task120 checkout is not descended from frozen Task119 final commit")
    return head, branch, True


def _load_deployment() -> dict[str, Any]:
    if not DEPLOYMENT_PATH.is_file() or DEPLOYMENT_PATH.is_symlink():
        raise Task120Error("Task120 deployment identity is missing or unsafe")
    deployment = json.loads(DEPLOYMENT_PATH.read_text(encoding="utf-8"))
    if deployment.get("schema") != "TASK120_DEPLOYMENT_V1":
        raise Task120Error("Task120 deployment schema mismatch")
    head, branch, clean = _actual_git_identity()
    pinned = {
        "base_commit": EXPECTED_BASE_COMMIT,
        "branch": EXPECTED_BRANCH,
        "runner_sha256": sha256_file(Path(__file__).resolve()),
        "device_map_sha256": sha256_file(Path(__file__).with_name("task120_gpu_device_map.py")),
        "device_probe_sha256": sha256_file(PROBE_SCRIPT),
        "candidate_tree_sha256": EXPECTED_CANDIDATE_TREE_SHA256,
        "task117_receipt_sha256": EXPECTED_TASK117_RECEIPT_SHA256,
        "task116_verdict_sha256": EXPECTED_TASK116_VERDICT_SHA256,
        "task86_manifest_sha256": EXPECTED_MANIFEST_SHA256,
        "task86_harness_sha256": EXPECTED_HARNESS_SHA256,
        "task86_n20_core_sha256": EXPECTED_N20_CORE_SHA256,
    }
    if any(deployment.get(key) != value for key, value in pinned.items()):
        raise Task120Error("Task120 deployment bundle does not bind the frozen code/model/evaluator identities")
    return {**deployment, "source_commit": head, "branch": branch, "checkout_clean": clean}


def _load_base_module():
    global _base
    if _base is not None:
        return _base
    if not TASK118_SCRIPT.is_file():
        raise Task120Error("frozen Task118 evaluator source is missing")
    spec = importlib.util.spec_from_file_location("task118_frozen_eval_for_task120", TASK118_SCRIPT)
    if spec is None or spec.loader is None:
        raise Task120Error("cannot import the frozen Task118 evaluation adapter")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    # Reuse Task118 identity, historical-comparison and Task86-core logic while
    # redirecting every write to fresh Task120 locations.  Task118 files remain
    # immutable and its claim is never read or reused.
    module.TASK118_ROOT = TASK120_ROOT
    module.STATUS_ROOT = STATUS_ROOT
    module.RUNS_ROOT = RUNS_ROOT
    module.RUN_ROOT = RUN_ROOT
    module.PREFLIGHT_PATH = PREFLIGHT_PATH
    module.CORE_PREFLIGHT_PATH = CORE_PREFLIGHT_PATH
    module.RESOURCE_PREFLIGHT_PATH = RESOURCE_PREFLIGHT_PATH
    module.RESOURCE_LAUNCH_PATH = RESOURCE_LAUNCH_PATH
    module.CLAIM_PATH = CLAIM_PATH
    module.FAILURE_PATH = FAILURE_PATH
    module.COMPLETION_PATH = COMPLETION_PATH
    module.DEPLOYMENT_PATH = DEPLOYMENT_PATH
    module.CONDITION = CONDITION
    module.SUMMARY_STATUS = SUMMARY_STATUS
    module.__file__ = str(Path(__file__).resolve())
    module._load_deployment = _load_deployment
    module._check_task118_process_conflicts = _check_competing_processes
    _base = module
    return module


def _check_competing_processes() -> None:
    result = subprocess.run(
        ["ps", "-eo", "pid=,comm=,args="], check=True,
        capture_output=True, text=True, timeout=10,
    )
    conflicts = []
    for line in result.stdout.splitlines():
        fields = line.strip().split(None, 2)
        if len(fields) < 3:
            continue
        try:
            pid = int(fields[0])
        except ValueError:
            continue
        comm, args = fields[1], fields[2]
        if pid == os.getpid() or not ("python" in comm.casefold() or "torchrun" in comm.casefold()):
            continue
        if any(token in args for token in (
            "task120_posthoc_eval.py", "task118_posthoc_eval.py", "task86_m3_eval.py",
        )):
            conflicts.append(line.strip())
    if conflicts:
        raise Task120Error(f"competing Task120/Task118/Task86 evaluation process detected: {conflicts}")


def _assert_fresh_paths(base) -> None:
    base._check_output_paths()
    base.ensure_absent((
        PREFLIGHT_PATH, CORE_PREFLIGHT_PATH, RESOURCE_PREFLIGHT_PATH,
        RESOURCE_LAUNCH_PATH, GPU_MAP_PATH, PROBE_PATH, PROBE_STDOUT_PATH,
        PROBE_STDERR_PATH, CLAIM_PATH, FAILURE_PATH, PRECLAIM_FAILURE_PATH, COMPLETION_PATH,
        RUN_ROOT, TRANSITIONS_PATH,
    ))
    if not TASK120_ROOT.is_dir() or TASK120_ROOT.is_symlink():
        raise Task120Error("Task120 task root must exist as a real directory before preflight")
    if not os.access(TASK120_ROOT, os.W_OK | os.X_OK):
        raise Task120Error("Task120 task root is not writable")


def _resource_snapshot(base, harness) -> dict[str, Any]:
    snapshot = base._resource_snapshot(harness)
    snapshot["authorization_source"] = (
        "Conditional Task120 one-shot evaluation authorization in the user-provided Supervisor directive; "
        "user GPU-use confirmation is the authority; no administrator approval is claimed."
    )
    snapshot["authorization_id_kind"] = "Task120 claim/run tracking identifier, not an administrator-issued grant"
    return snapshot


def _build_preflight_payload(base, extra: dict[str, Any], candidate: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    deployment = extra["deployment"]
    baselines = extra["baselines"]
    payload = base._preflight_static_payload(
        deployment, candidate, settings, extra["versions"], baselines,
    )
    # The base helper is reused as frozen comparison logic; make provenance
    # explicitly name this Task120 wrapper in every newly written receipt.
    payload.pop("runner_sha256", None)
    payload["task120_runner_sha256"] = sha256_file(Path(__file__).resolve())
    payload["task120_device_map_sha256"] = sha256_file(Path(__file__).with_name("task120_gpu_device_map.py"))
    payload["task120_probe_sha256"] = sha256_file(PROBE_SCRIPT)
    payload["task120_deployment_sha256"] = sha256_file(DEPLOYMENT_PATH)
    payload["task120_source_commit"] = deployment["source_commit"]
    payload["task120_branch"] = deployment["branch"]
    payload["task120_claim_schema"] = CLAIM_SCHEMA
    payload["task118_claim_reused"] = False
    return payload


def mode_preflight() -> None:
    if os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise Task120Error("CPU-only preflight requires CUDA_VISIBLE_DEVICES to be exactly empty")
    os.environ["CUDA_DEVICE_ORDER"] = "PCI_BUS_ID"
    base = _load_base_module()
    _assert_fresh_paths(base)
    mapping = resolve_gpu_index_map()
    harness, core, runtime, candidate, settings, extra = base._collect(cpu_only=True)
    base._validate_historical_summaries_and_maps(extra)
    resources = _resource_snapshot(base, harness)
    if tuple(row["uuid"] for row in resources["gpus"]) != EXPECTED_GPU_UUIDS:
        raise Task120Error("resource snapshot order differs from the frozen authorized GPU UUIDs")
    payload = _build_preflight_payload(base, extra, candidate, settings)
    preflight = {
        "schema": "TASK120_MODEL_FREE_PREFLIGHT_V1",
        "status": "PRECLAIM_PASS_NO_MODEL_LOAD_NO_GENERATION",
        "created_unix": time.time(),
        **payload,
        "gpu_mapping_plan": mapping,
        "resource_snapshot_sha256": canonical_sha(resources),
        "resource_snapshot": resources,
    }
    core_preflight = base._core_preflight(candidate, runtime, extra["manifest"], int(resources["disk_free_bytes"]))
    preflight["core_preflight_sha256"] = canonical_sha(core_preflight)
    base.write_exclusive_json(GPU_MAP_PATH, mapping)
    base.write_exclusive_json(PREFLIGHT_PATH, preflight)
    base.write_exclusive_json(CORE_PREFLIGHT_PATH, core_preflight)
    base.write_exclusive_json(RESOURCE_PREFLIGHT_PATH, resources)
    print(json.dumps({
        "status": preflight["status"],
        "candidate_tree_sha256": candidate["tree_sha256"],
        "manifest_sha256": EXPECTED_MANIFEST_SHA256,
        "slots": 40,
        "gpu_indices": mapping["visible_device_indices"],
        "gpus": len(resources["gpus"]),
        "disk_free_bytes": resources["disk_free_bytes"],
        "ram_available_bytes": resources["ram_available_bytes"],
        "model_loads": 0,
        "generation_requests": 0,
        "claim_created": False,
    }, sort_keys=True, indent=2), flush=True)


def _check_preflight_freshness(base) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    for path in (PREFLIGHT_PATH, CORE_PREFLIGHT_PATH, RESOURCE_PREFLIGHT_PATH, GPU_MAP_PATH):
        if not path.is_file() or path.is_symlink():
            raise Task120Error(f"required Task120 preflight evidence missing or unsafe: {path.name}")
    preflight = json.loads(PREFLIGHT_PATH.read_text(encoding="utf-8"))
    deployment = _load_deployment()
    if preflight.get("status") != "PRECLAIM_PASS_NO_MODEL_LOAD_NO_GENERATION":
        raise Task120Error("Task120 model-free preflight did not pass")
    if type(preflight.get("created_unix")) not in (int, float) or time.time() - preflight["created_unix"] > PREFLIGHT_TTL_SECONDS:
        raise Task120Error("Task120 preflight is stale or has an invalid timestamp")
    if preflight.get("task120_runner_sha256") != sha256_file(Path(__file__).resolve()):
        raise Task120Error("Task120 preflight runner identity differs from current source")
    if (preflight.get("task120_source_commit") != deployment["source_commit"]
            or preflight.get("task120_branch") != deployment["branch"]
            or preflight.get("task120_deployment_sha256") != sha256_file(DEPLOYMENT_PATH)):
        raise Task120Error("Task120 preflight commit/branch/deployment binding differs from live checkout")
    if preflight.get("task120_device_map_sha256") != sha256_file(Path(__file__).with_name("task120_gpu_device_map.py")):
        raise Task120Error("Task120 preflight device-map source identity differs")
    if preflight.get("task120_probe_sha256") != sha256_file(PROBE_SCRIPT):
        raise Task120Error("Task120 preflight vLLM probe source identity differs")
    saved_map = json.loads(GPU_MAP_PATH.read_text(encoding="utf-8"))
    current_map = resolve_gpu_index_map()
    if saved_map != current_map or preflight.get("gpu_mapping_plan") != current_map:
        raise Task120Error("live UUID/index/PCI mapping differs from the sealed preflight")
    resources = json.loads(RESOURCE_PREFLIGHT_PATH.read_text(encoding="utf-8"))
    if canonical_sha(resources) != preflight.get("resource_snapshot_sha256"):
        raise Task120Error("Task120 resource preflight digest mismatch")
    return preflight, saved_map, resources


def _run_real_vllm_probe(mapping: dict[str, Any]) -> tuple[dict[str, Any], int]:
    if PROBE_PATH.exists() or PROBE_STDOUT_PATH.exists() or PROBE_STDERR_PATH.exists():
        raise Task120Error("Task120 vLLM probe evidence already exists; refusing overwrite/retry")
    if "torch" in sys.modules or "vllm" in sys.modules:
        raise Task120Error("parent process imported torch/vLLM before numeric device mapping")
    env = {
        key: os.environ[key]
        for key in ("PATH", "HOME", "LD_LIBRARY_PATH", "PYTHONPATH", "VIRTUAL_ENV", "CUDA_HOME", "CUDA_PATH")
        if key in os.environ
    }
    env["CUDA_DEVICE_ORDER"] = "PCI_BUS_ID"
    env["CUDA_VISIBLE_DEVICES"] = mapping["cuda_visible_devices"]
    try:
        result = subprocess.run(
            [FIXED_PYTHON, str(PROBE_SCRIPT)],
            cwd=str(PROBE_SCRIPT.parent), env=env,
            capture_output=True, text=True, timeout=180,
        )
        stdout, stderr, returncode = result.stdout, result.stderr, result.returncode
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode(errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        stdout += "\n[TASK120 probe subprocess timed out]\n"
        returncode = 124
    except (OSError, subprocess.SubprocessError) as exc:
        stdout = json.dumps({
            "schema": "TASK120_REAL_VLLM_DEVICE_PROBE_V1",
            "status": "FAILED_PRECLAIM",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "cuda_driver_devices": [],
            "nvml_devices": [],
            "device_identity_checks": [],
            "model_loads": 0,
            "generation_requests": 0,
            "claim_created": False,
        }, sort_keys=True)
        stderr = ""
        returncode = 125
    _exclusive_text(PROBE_STDOUT_PATH, stdout)
    _exclusive_text(PROBE_STDERR_PATH, stderr)
    try:
        probe = json.loads(stdout)
        if not isinstance(probe, dict):
            raise ValueError("probe JSON root must be an object")
    except (json.JSONDecodeError, ValueError) as exc:
        probe = {
            "schema": "TASK120_REAL_VLLM_DEVICE_PROBE_V1",
            "status": "FAILED_PRECLAIM",
            "error_type": type(exc).__name__,
            "error": "real vLLM probe did not return a JSON evidence object",
            "stdout_sha256": hashlib.sha256(stdout.encode()).hexdigest(),
            "cuda_driver_devices": [],
            "nvml_devices": [],
            "device_identity_checks": [],
            "model_loads": 0,
            "generation_requests": 0,
            "claim_created": False,
        }
    probe["probe_process_exit_code"] = returncode
    probe["probe_parent_pid"] = os.getpid()
    probe["probe_completed_unix"] = time.time()
    probe["probe_source_sha256"] = sha256_file(PROBE_SCRIPT)
    probe["device_map_source_sha256"] = sha256_file(Path(__file__).with_name("task120_gpu_device_map.py"))
    probe["mapping_plan_sha256"] = canonical_sha(mapping)
    probe["stdout_log_sha256"] = sha256_file(PROBE_STDOUT_PATH)
    probe["stderr_log_sha256"] = sha256_file(PROBE_STDERR_PATH)
    return probe, returncode


def _exclusive_write_json(path: Path, value: dict[str, Any]) -> str:
    raw = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n")
    return _exclusive_text(path, raw)


def mode_probe() -> None:
    if os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise Task120Error("probe launcher must start with CUDA hidden; only the child receives numeric CVD")
    os.environ["CUDA_DEVICE_ORDER"] = "PCI_BUS_ID"
    base = _load_base_module()
    preflight, mapping, _ = _check_preflight_freshness(base)
    harness = base._load_harness()
    before = _resource_snapshot(base, harness)
    if before.get("compute_pids"):
        raise Task120Error("compute process detected before the vLLM probe")
    probe, probe_returncode = _run_real_vllm_probe(mapping)
    after = None
    post_probe_error = None
    try:
        after = _resource_snapshot(base, harness)
    except Exception as exc:
        post_probe_error = f"{type(exc).__name__}: {exc}"
    probe["resources_before_probe_sha256"] = canonical_sha(before)
    probe["resources_after_probe"] = after
    probe["resources_after_probe_sha256"] = canonical_sha(after) if after is not None else None
    probe["probe_child_exited"] = True
    probe["post_probe_compute_processes"] = len(after.get("compute_pids", [])) if after is not None else None
    probe["preflight_sha256"] = sha256_file(PREFLIGHT_PATH)
    probe["source_commit"] = preflight["task120_source_commit"]
    if post_probe_error:
        probe["post_probe_resource_error"] = post_probe_error
        probe["status"] = "FAILED_PRECLAIM"
    if probe_returncode != 0 and probe.get("status") == "PASS_NO_MODEL_LOAD_NO_GENERATION":
        probe["status"] = "FAILED_PRECLAIM"
        probe["error"] = "probe subprocess returned nonzero despite a pass-shaped JSON record"
    probe["probe_record_sha256"] = canonical_sha(probe)
    base.write_exclusive_json(PROBE_PATH, probe)
    if after is None:
        raise Task120Error("probe child exited but post-probe resource snapshot could not be verified")
    if after.get("compute_pids") or any(int(row["memory_used_mib"]) != 0 for row in after["gpus"]):
        raise Task120Error("probe child exited but an authorized GPU process or memory allocation remains")
    if tuple(row["uuid"] for row in after["gpus"]) != EXPECTED_GPU_UUIDS:
        raise Task120Error("post-probe GPU inventory no longer matches authorized UUID order")
    if (probe_returncode != 0 or probe.get("status") != "PASS_NO_MODEL_LOAD_NO_GENERATION"
            or len(probe.get("device_identity_checks", [])) != 8
            or not all(row.get("identity_match") is True for row in probe["device_identity_checks"])):
        raise Task120Error(f"real vLLM device probe failed with exit code {probe_returncode}")
    if (probe.get("negative_uuid_parser_control", {}).get("status") != "EXPECTED_REJECTION"
            or probe.get("tp4_first_four_devices_resolved") is not True
            or len(probe.get("devices", [])) != 8):
        raise Task120Error("real vLLM probe did not resolve all eight devices, TP4 and UUID negative control")
    print(json.dumps({
        "status": probe["status"],
        "vllm_version": probe["vllm_version"],
        "device_count": len(probe["devices"]),
        "tp4_resolved": probe["tp4_first_four_devices_resolved"],
        "uuid_negative_control": probe["negative_uuid_parser_control"]["status"],
        "probe_child_exited": True,
        "post_probe_compute_processes": 0,
        "claim_created": False,
        "preflight_created_unix": preflight["created_unix"],
    }, sort_keys=True, indent=2), flush=True)


def _set_core_globals(base, core, candidate, runtime, extra, claim_sha: str, mapping: dict[str, Any], probe: dict[str, Any], resources: dict[str, Any]) -> dict[str, Any]:
    # The frozen helper sets only runtime bindings; the Task120 wrapper then
    # adds exact mapping/probe evidence without changing the evaluator core.
    core_preflight = base._set_core_globals(core, candidate, runtime, extra, claim_sha)
    evidence = dict(core.EVALUATION_RUNTIME_EVIDENCE)
    evidence.pop("task118_adapter_sha256", None)
    evidence["task120_runner_sha256"] = sha256_file(Path(__file__).resolve())
    evidence["task120_device_map_sha256"] = sha256_file(Path(__file__).with_name("task120_gpu_device_map.py"))
    evidence["task120_probe_sha256"] = sha256_file(PROBE_SCRIPT)
    evidence["task120_probe_receipt_sha256"] = sha256_file(PROBE_PATH)
    evidence["task120_gpu_mapping"] = mapping
    evidence["task120_gpu_mapping_sha256"] = canonical_sha(mapping)
    evidence["cuda_device_order"] = "PCI_BUS_ID"
    evidence["cuda_visible_devices"] = mapping["cuda_visible_devices"]
    evidence["resource_snapshot_before_claim_sha256"] = canonical_sha(resources)
    core.EVALUATION_RUNTIME_EVIDENCE = evidence
    return core_preflight


def _check_launch_preconditions(base) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    if os.environ.get("CUDA_DEVICE_ORDER") != "PCI_BUS_ID":
        raise Task120Error("launch process did not pin CUDA_DEVICE_ORDER before CUDA initialization")
    mapping = resolve_gpu_index_map()
    if os.environ.get("CUDA_VISIBLE_DEVICES") != mapping["cuda_visible_devices"]:
        raise Task120Error("launch process CUDA_VISIBLE_DEVICES differs from freshly verified numeric mapping")
    if "torch" in sys.modules or "vllm" in sys.modules:
        raise Task120Error("CUDA-bearing packages were imported before the launch device map was fixed")
    base = _load_base_module()
    _assert_output_claim_absent(base)
    preflight, saved_mapping, _ = _check_preflight_freshness(base)
    if saved_mapping != mapping:
        raise Task120Error("live numeric GPU mapping differs from preflight")
    if not PROBE_PATH.is_file() or PROBE_PATH.is_symlink():
        raise Task120Error("real vLLM 0.9.2 device probe is missing")
    probe = json.loads(PROBE_PATH.read_text(encoding="utf-8"))
    if (probe.get("status") != "PASS_NO_MODEL_LOAD_NO_GENERATION"
            or probe.get("source_commit") != preflight.get("task120_source_commit")
            or probe.get("preflight_sha256") != sha256_file(PREFLIGHT_PATH)
            or probe.get("mapping_plan_sha256") != canonical_sha(mapping)
            or probe.get("probe_source_sha256") != sha256_file(PROBE_SCRIPT)
            or probe.get("device_map_source_sha256") != sha256_file(Path(__file__).with_name("task120_gpu_device_map.py"))
            or probe.get("probe_child_exited") is not True
            or probe.get("post_probe_compute_processes") != 0
            or len(probe.get("device_identity_checks", [])) != 8
            or not all(row.get("identity_match") is True for row in probe["device_identity_checks"])):
        raise Task120Error("real vLLM probe receipt is stale or not bound to current Task120 inputs")
    if time.time() - float(probe.get("probe_completed_unix", 0)) > PREFLIGHT_TTL_SECONDS:
        raise Task120Error("real vLLM probe is older than 30 minutes")
    probe_body = {key: value for key, value in probe.items() if key != "probe_record_sha256"}
    if canonical_sha(probe_body) != probe.get("probe_record_sha256"):
        raise Task120Error("real vLLM probe receipt content digest mismatch")
    return base, preflight, mapping, probe


def _assert_output_claim_absent(base) -> None:
    base.ensure_absent((
        RUN_ROOT, RESOURCE_LAUNCH_PATH, CLAIM_PATH, FAILURE_PATH, COMPLETION_PATH,
        TRANSITIONS_PATH,
    ))
    if RUNS_ROOT.exists() or RUNS_ROOT.is_symlink():
        raise Task120Error("Task120 run root already exists; refusing reuse/resume")


def mode_launch() -> None:
    # Called only after --mode launch sets numeric CUDA visibility in a fresh
    # interpreter, before importing the Task118 helpers or any CUDA package.
    base, recorded_preflight, mapping, probe = _check_launch_preconditions(_load_base_module())
    harness, core, runtime, candidate, settings, extra = base._collect(cpu_only=False)
    base._validate_historical_summaries_and_maps(extra)
    fresh_resources = _resource_snapshot(base, harness)
    if tuple(row["uuid"] for row in fresh_resources["gpus"]) != EXPECTED_GPU_UUIDS:
        raise Task120Error("fresh resource snapshot GPU UUID order differs from authorized mapping")
    if canonical_sha(fresh_resources) == recorded_preflight.get("resource_snapshot_sha256"):
        # It is acceptable for an unchanged snapshot to hash identically; this
        # branch intentionally has no rejection semantics.
        pass
    if fresh_resources["disk_free_bytes"] < base.DISK_RESERVATION_BYTES + base.DISK_GUARD_BYTES:
        raise Task120Error("fresh disk reservation/guard failed immediately before claim")
    if fresh_resources["ram_available_bytes"] < base.RAM_MIN_BYTES:
        raise Task120Error("fresh host-memory reserve failed immediately before claim")
    if fresh_resources.get("compute_pids") or any(int(row["memory_used_mib"]) != 0 for row in fresh_resources["gpus"]):
        raise Task120Error("authorized GPUs are not exclusively available immediately before claim")

    static_payload = _build_preflight_payload(base, extra, candidate, settings)
    recorded_static = {k: v for k, v in recorded_preflight.items() if k not in {
        "schema", "status", "created_unix", "resource_snapshot_sha256", "resource_snapshot",
        "gpu_mapping_plan", "core_preflight_sha256",
    }}
    if recorded_static != static_payload:
        raise Task120Error("fresh candidate/model/tokenizer/runtime identity differs from sealed preflight")
    saved_resources = json.loads(RESOURCE_PREFLIGHT_PATH.read_text(encoding="utf-8"))
    if canonical_sha(saved_resources) != recorded_preflight.get("resource_snapshot_sha256"):
        raise Task120Error("persisted Task120 resource snapshot digest is invalid")

    core_preflight = base._core_preflight(candidate, runtime, extra["manifest"], int(fresh_resources["disk_free_bytes"]))
    saved_core = json.loads(CORE_PREFLIGHT_PATH.read_text(encoding="utf-8"))
    if canonical_sha(saved_core) != recorded_preflight.get("core_preflight_sha256"):
        raise Task120Error("Task86 core preflight digest binding is invalid")
    core_static = {k: v for k, v in core_preflight.items() if k != "free_bytes"}
    saved_static = {k: v for k, v in saved_core.items() if k not in {"free_bytes"}}
    # The new Task120 source hash is the only expected Task118->Task120 change.
    if core_static != saved_static:
        raise Task120Error("Task86 core static preflight identity changed")

    resource_file_sha = base.write_exclusive_json(RESOURCE_LAUNCH_PATH, fresh_resources)
    deployment = extra["deployment"]
    claim = {
        "schema": CLAIM_SCHEMA,
        "status": "TASK120_EVAL_CLAIM_CONSUMED",
        "authorization": (
            "Conditional one-shot Task120 DEV40 authorization supplied by the user-provided Supervisor directive; "
            "GPU-use authority is the user's confirmation; no administrator approval is claimed."
        ),
        "authorization_id": f"TASK120-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}-{os.getpid()}",
        "authorization_id_kind": "execution tracking ID, not an administrator-issued grant",
        "source_commit": deployment["source_commit"],
        "source_branch": deployment["branch"],
        "runner_sha256": sha256_file(Path(__file__).resolve()),
        "device_map_sha256": sha256_file(Path(__file__).with_name("task120_gpu_device_map.py")),
        "device_probe_sha256": sha256_file(PROBE_SCRIPT),
        "deployment_sha256": sha256_file(DEPLOYMENT_PATH),
        "task119_base_commit": EXPECTED_BASE_COMMIT,
        "task118_claim_reused": False,
        "task117_receipt_sha256": EXPECTED_TASK117_RECEIPT_SHA256,
        "task116_verdict_sha256": EXPECTED_TASK116_VERDICT_SHA256,
        "candidate_model": candidate,
        "task86_manifest_sha256": EXPECTED_MANIFEST_SHA256,
        "ordered_slot_keys_sha256": extra["baselines"]["ordered_slot_keys_sha256"],
        "evaluation_settings_sha256": canonical_sha(extra["manifest"]["evaluation"]),
        "evaluator_harness_sha256": EXPECTED_HARNESS_SHA256,
        "n20_evaluator_core_sha256": EXPECTED_N20_CORE_SHA256,
        "preflight_sha256": sha256_file(PREFLIGHT_PATH),
        "core_preflight_sha256": sha256_file(CORE_PREFLIGHT_PATH),
        "device_mapping": mapping,
        "device_mapping_sha256": canonical_sha(mapping),
        "vllm_probe_receipt_sha256": sha256_file(PROBE_PATH),
        "vllm_probe_status": probe["status"],
        "runtime": extra["versions"],
        "resource_snapshot": fresh_resources,
        "resource_snapshot_sha256": canonical_sha(fresh_resources),
        "resource_snapshot_file_sha256": resource_file_sha,
        "trajectory_target": 40,
        "max_generation_requests": 320,
        "max_turns": base.MAX_TURNS,
        "visible_gpu_count": 8,
        "tensor_parallel_size": 4,
        "optimizer_updates": 0,
        "grpo_updates": 0,
        "retry_or_resume": False,
        "consumed_unix": time.time(),
    }
    claim_sha = claim_file_sha256(claim)
    _set_core_globals(base, core, candidate, runtime, extra, claim_sha, mapping, probe, fresh_resources)
    actual_claim_sha = base.write_exclusive_json(CLAIM_PATH, claim)
    if actual_claim_sha != claim_sha:
        raise Task120Error("durable Task120 claim SHA mismatch; the claim is consumed and must not be retried")

    try:
        entries = extra["manifest"]["entries"]
        rows = extra["rows"]
        heldout_rows = {task: rows[task] for task in extra["split"]["heldout_eval_task_ids"]}
        core.run_base(extra["manifest"], entries, heldout_rows, core_preflight)
        summary_path = RUN_ROOT / "summary.json"
        trajectory_path = RUN_ROOT / "trajectories.jsonl"
        event_path = RUN_ROOT / "events.jsonl"
        if not all(path.is_file() for path in (summary_path, trajectory_path, event_path)):
            raise Task120Error("Task86 core returned without all required Task120 run evidence")
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        candidate_rows = base._load_historical_trajectories(
            trajectory_path, sha256_file(trajectory_path), extra["baselines"]["ordered_slot_keys"],
        )
        model_calls = base.validate_completed_summary(summary, candidate_rows)
        event_rows = [json.loads(line) for line in event_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        request_events = [row for row in event_rows if row.get("event") == "target_model_generation_request_attempt"]
        if len(request_events) != int(summary["model_calls"]) or len(request_events) > 320:
            raise Task120Error("Task120 request-event count disagrees with summary or exceeds 320")

        maps = {**extra["baselines"]["baseline_trajectory_maps"], "M2_POSTHOC_CANDIDATE": candidate_rows}
        transitions = base.build_transition_rows(maps, "M2_POSTHOC_CANDIDATE")
        import csv
        with TRANSITIONS_PATH.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=[
                "candidate", "comparator", "both_success", "comparator_only", "candidate_only", "both_fail",
            ])
            writer.writeheader()
            writer.writerows(transitions)
            stream.flush()
            os.fsync(stream.fileno())
        task_rows = []
        for task in extra["baselines"]["heldout_task_ids"]:
            row = {"task_id": task}
            for name, slot_map in maps.items():
                row[name] = sum(value for key, value in slot_map.items() if key[0] == task)
            task_rows.append(row)
        receipt = {
            "schema": COMPLETION_SCHEMA,
            "status": SUMMARY_STATUS,
            "claim_sha256": claim_sha,
            "model": candidate,
            "manifest_sha256": EXPECTED_MANIFEST_SHA256,
            "evaluator_harness_sha256": EXPECTED_HARNESS_SHA256,
            "n20_evaluator_core_sha256": EXPECTED_N20_CORE_SHA256,
            "summary_sha256": sha256_file(summary_path),
            "trajectories_sha256": sha256_file(trajectory_path),
            "events_sha256": sha256_file(event_path),
            "paired_transitions_sha256": sha256_file(TRANSITIONS_PATH),
            "device_mapping_sha256": canonical_sha(mapping),
            "vllm_probe_receipt_sha256": sha256_file(PROBE_PATH),
            "successes": int(summary["success_count"]),
            "total": 40,
            "success_rate": float(summary["success_rate"]),
            "generation_requests": model_calls,
            "diagnostics": {
                key: summary.get(key)
                for key in ("parser_failure_count", "runtime_failure_count", "timeout_count", "mean_turns")
            },
            "historical_baselines": {name: record["successes"] for name, record in base.HISTORICAL_EXPECTATIONS.items()},
            "task_level_successes": task_rows,
            "scope_limit": "single run on repeatedly observed in-pool DEV40; development diagnostic, not external generalization",
        }
        base.write_exclusive_json(COMPLETION_PATH, receipt)
        print(json.dumps({
            "status": receipt["status"], "successes": receipt["successes"], "total": 40,
            "success_rate": receipt["success_rate"], "model_calls": receipt["generation_requests"],
            "candidate_vs_m0": transitions[0], "candidate_vs_m2": transitions[1],
            "candidate_vs_m3": transitions[2], "claim_sha256": claim_sha,
        }, sort_keys=True, indent=2), flush=True)
    except Exception as exc:
        failure = {
            "schema": FAILURE_SCHEMA,
            "status": "FAILED / ONE_SHOT_CONSUMED",
            "claim_sha256": claim_sha,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "failed_unix": time.time(),
            "run_root_exists": RUN_ROOT.exists(),
            "summary_exists": (RUN_ROOT / "summary.json").is_file(),
            "trajectories_exists": (RUN_ROOT / "trajectories.jsonl").is_file(),
            "events_exists": (RUN_ROOT / "events.jsonl").is_file(),
        }
        if not FAILURE_PATH.exists():
            base.write_exclusive_json(FAILURE_PATH, failure)
        raise


def _prepare_launch_environment() -> None:
    if "torch" in sys.modules or "vllm" in sys.modules:
        raise Task120Error("cannot change GPU mapping after torch/vLLM import")
    mapping = resolve_gpu_index_map()
    os.environ["CUDA_DEVICE_ORDER"] = "PCI_BUS_ID"
    os.environ["CUDA_VISIBLE_DEVICES"] = mapping["cuda_visible_devices"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("preflight", "probe", "launch", "self-test"), required=True)
    args = parser.parse_args()
    if args.mode == "launch":
        _prepare_launch_environment()
        mode_launch()
    elif args.mode == "preflight":
        mode_preflight()
    elif args.mode == "probe":
        mode_probe()
    else:
        print(json.dumps(_self_test(), sort_keys=True), flush=True)


def _self_test() -> dict[str, Any]:
    from task120_gpu_device_map import build_verified_index_map

    inventory = [
        {
            "index": index,
            "uuid": uuid_value,
            "pci_bus_id": f"00000000:{index * 0x20 + 1:02x}:00.0",
            "name": "NVIDIA GeForce RTX 4090",
            "memory_total_mib": 23028,
            "memory_used_mib": 0,
            "utilization_gpu_pct": 0,
        }
        for index, uuid_value in enumerate(EXPECTED_GPU_UUIDS)
    ]
    result = build_verified_index_map(inventory)
    assert result["cuda_visible_devices"] == "0,1,2,3,4,5,6,7"
    assert result["visible_device_indices"] == list(range(8))
    return {"status": "TASK120_CPU_SELF_TEST_PASS", "checks": 2}


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        base = _base
        claim_exists = CLAIM_PATH.exists()
        status = "FAILED / ONE_SHOT_CONSUMED" if claim_exists else "PRECLAIM_BLOCKED"
        record = {
            "schema": FAILURE_SCHEMA if claim_exists else "TASK120_PRECLAIM_FAILURE_V1",
            "status": status,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "time_unix": time.time(),
            "claim_exists": claim_exists,
        }
        if claim_exists and not FAILURE_PATH.exists() and base is not None:
            try:
                base.write_exclusive_json(FAILURE_PATH, record)
            except Exception:
                pass
        elif not claim_exists and STATUS_ROOT.is_dir() and not PRECLAIM_FAILURE_PATH.exists() and base is not None:
            try:
                base.write_exclusive_json(PRECLAIM_FAILURE_PATH, {
                    "schema": "TASK120_PRECLAIM_FAILURE_V1",
                    **record,
                    "model_loads": 0,
                    "generation_requests": 0,
                })
            except Exception:
                pass
        print(json.dumps(record, sort_keys=True), file=sys.stderr, flush=True)
        raise
