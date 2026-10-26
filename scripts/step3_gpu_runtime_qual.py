#!/usr/bin/env python3
"""One-shot, no-generation Step3 vLLM GPU runtime qualification."""

from __future__ import annotations

import argparse
import ast
import csv
import datetime as dt
import hashlib
import importlib.metadata
import inspect
import json
import logging
import os
import pwd
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Callable


HERE = Path(__file__).resolve()
REPO_ROOT = HERE.parents[1]
GIB = 1024**3
EXPECTED_SCOPE = (
    "one Step3 vLLM 0.9.2 BF16 TP4 engine initialization and model load only; "
    "no generation, no Terminal, no Verifier, no DEV40, no training, no retry or resume"
)
CORE_VLLM_ENV = {
    "VLLM_USE_V1": "1",
    "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
    "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
    "VLLM_USE_RAY_SPMD_WORKER": "1",
    "VLLM_USE_RAY_COMPILED_DAG": "0",
    "VLLM_RAY_PER_WORKER_GPUS": "1",
    "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
}
OFFLINE_ENV = {
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "HF_DATASETS_OFFLINE": "1",
}
CORE_ENGINE_EXPR: dict[str, Any] = {
    "model": "str(MODEL)",
    "tensor_parallel_size": 4,
    "dtype": "bfloat16",
    "hf_overrides": "VLLM_HF_OVERRIDES",
    "max_model_len": "MAX_INPUT_TOKENS",
    "gpu_memory_utilization": 0.4,
    "max_num_seqs": 4,
    "max_num_batched_tokens": 4096,
    "enable_chunked_prefill": True,
    "enable_prefix_caching": False,
    "enforce_eager": True,
    "trust_remote_code": False,
}
CORE_ENGINE_VALUES = {
    "tensor_parallel_size": 4,
    "dtype": "bfloat16",
    "hf_overrides": {},
    "max_model_len": 36608,
    "gpu_memory_utilization": 0.4,
    "max_num_seqs": 4,
    "max_num_batched_tokens": 4096,
    "enable_chunked_prefill": True,
    "enable_prefix_caching": False,
    "enforce_eager": True,
    "trust_remote_code": False,
}
Q3_RUN_ID = "task117-step3-gpu-runtime-qual-r3-20261026"
Q3_RUN_ROOT = "/mnt/data/ywj/task117_step3_gpu_runtime_qual_r3_20261026"
Q3_BRANCH = "codex/step3-gpu-runtime-qual-q3-20261026"
Q3_AUTH_COMMENT_ID = 6404494440
Q3_AUTH_URL = (
    "https://github.com/Back2p/RLSD-Terminal/issues/33"
    "#issuecomment-6404494440"
)
Q4_RUN_ID = "task117-step3-gpu-runtime-qual-r4-20261026"
Q4_RUN_ROOT = "/mnt/data/ywj/task117_step3_gpu_runtime_qual_r4_20261026"
Q4_BRANCH = "codex/step3-autonomous-q4-20261026"
Q4_AUTH_COMMENT_ID = 6405141597
Q4_AUTH_URL = (
    "https://github.com/Back2p/RLSD-Terminal/issues/34"
    "#issuecomment-6405141597"
)
QUALIFICATION_IDENTITIES = {
    Q3_RUN_ID: {
        "run_root": Q3_RUN_ROOT,
        "branch": Q3_BRANCH,
        "authorization_comment_id": Q3_AUTH_COMMENT_ID,
        "authorization_url": Q3_AUTH_URL,
    },
    Q4_RUN_ID: {
        "run_root": Q4_RUN_ROOT,
        "branch": Q4_BRANCH,
        "authorization_comment_id": Q4_AUTH_COMMENT_ID,
        "authorization_url": Q4_AUTH_URL,
    },
}


class QualificationError(RuntimeError):
    pass


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path, *, progress: bool = False) -> tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    last_report = time.monotonic()
    last_total = 0
    started = last_report
    with path.open("rb", buffering=0) as handle:
        while True:
            block = handle.read(8 * 1024 * 1024)
            if not block:
                break
            digest.update(block)
            total += len(block)
            now = time.monotonic()
            if progress and (now - last_report >= 2.0 or total == path.stat().st_size):
                elapsed = max(now - started, 1e-9)
                delta_elapsed = max(now - last_report, 1e-9)
                rate = (total - last_total) / delta_elapsed / (1024 * 1024)
                print(
                    f"HASH_PROGRESS file={path.name} bytes={total} "
                    f"size={path.stat().st_size} total_mib_s={total / elapsed / (1024 * 1024):.1f} "
                    f"interval_mib_s={rate:.1f}",
                    flush=True,
                )
                last_report = now
                last_total = total
    return digest.hexdigest(), total


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise QualificationError(f"cannot read JSON {path}: {type(exc).__name__}: {exc}") from exc
    if not isinstance(value, dict):
        raise QualificationError(f"JSON root must be an object: {path}")
    return value


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise QualificationError(message)


def validate_config(config: dict[str, Any]) -> None:
    _assert(config.get("schema") == "STEP3_GPU_RUNTIME_QUALIFICATION_V1", "unknown config schema")
    run_id = config.get("run_id")
    identity = QUALIFICATION_IDENTITIES.get(run_id)
    _assert(identity is not None, "run_id is not an authorized independent qualification identity")
    root = Path(config.get("run_root", ""))
    _assert(str(root) == identity["run_root"], "run root mismatch")
    _assert(
        config.get("claim_path")
        == f"{identity['run_root']}/status/GPU_RUNTIME_QUAL_CLAIM.json",
        "Claim path mismatch",
    )
    auth = config.get("authorization", {})
    _assert(auth.get("issue_comment_id") == identity["authorization_comment_id"], "authorization comment ID mismatch")
    _assert(
        auth.get("issue_url") == identity["authorization_url"],
        "authorization URL mismatch",
    )
    _assert(auth.get("scope") == EXPECTED_SCOPE, "authorization scope mismatch")
    execution = config.get("execution", {})
    _assert(execution.get("branch") == identity["branch"], "branch mismatch")
    _assert(execution.get("python") == "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python", "Python path mismatch")
    _assert(execution.get("python_version") == "3.12.14", "Python version contract mismatch")
    _assert(execution.get("vllm_version") == "0.9.2", "vLLM version contract mismatch")
    _assert(execution.get("torch_version") == "2.7.0+cu128", "Torch version contract mismatch")
    _assert(execution.get("expected_executor_backend") == "mp", "executor backend contract mismatch")
    core = config.get("core", {})
    _assert(
        core.get("path")
        == "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/"
        "training/seed17_n20_controlled_20260927/runtime/n20_exec/"
        "n20_hindsight_rlsd_final_checkpoint_eval_20260928.py",
        "pinned Core path mismatch",
    )
    _assert(
        core.get("sha256") == "bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272",
        "pinned Core digest mismatch",
    )
    model = config.get("model", {})
    _assert(
        model.get("path")
        == "/mnt/data/ywj/task117_v12_step3_export_20261025/export/global_step_3",
        "Step3 model path mismatch",
    )
    _assert(model.get("weights_file") == "model.safetensors", "weight filename mismatch")
    _assert(model.get("weights_bytes") == 32762987816, "weight size contract mismatch")
    _assert(model.get("export_manifest_file") == "step3_export_manifest.json", "export manifest filename mismatch")
    _assert(model.get("global_step") == 3, "Step3 global-step contract mismatch")
    _assert(
        model.get("weights_sha256")
        == "2f4e6e4bbbbf713623b2d684808e106db6e459401a782c15d8eca0b4950c88a8",
        "weight digest contract mismatch",
    )
    _assert(
        model.get("export_manifest_sha256")
        == "dbae89a29bd27e4ae97bd2e676be1889abe5a0982e7e761baffeb7a6ace7758e",
        "export manifest digest contract mismatch",
    )
    metadata = model.get("metadata_file_sha256")
    expected_metadata_names = {
        "added_tokens.json",
        "chat_template.jinja",
        "config.json",
        "generation_config.json",
        "merges.txt",
        "special_tokens_map.json",
        "tokenizer.json",
        "tokenizer_config.json",
        "vocab.json",
    }
    _assert(isinstance(metadata, dict), "metadata_file_sha256 must be an object")
    _assert(set(metadata) == expected_metadata_names, "metadata file inventory differs from frozen contract")
    _assert(
        all(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) for value in metadata.values()),
        "metadata_file_sha256 contains an invalid digest",
    )
    _assert(model.get("init_identity_status") == "INIT_IDENTITY_UNPROVEN", "scientific identity boundary changed")
    gpus = config.get("authorized_gpus", {})
    _assert(gpus.get("host_indices") == [0, 1, 2, 3], "authorized host index order changed")
    _assert(
        gpus.get("uuids")
        == [
            "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
            "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
            "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
            "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
        ],
        "authorized GPU UUID order changed",
    )
    _assert(gpus.get("device_order") == "PCI_BUS_ID", "CUDA_DEVICE_ORDER contract mismatch")
    _assert(gpus.get("min_available_ram_bytes") == 137438953472, "RAM floor mismatch")
    _assert(gpus.get("min_mnt_data_free_bytes") == 206158430208, "disk floor mismatch")
    _assert(config.get("engine") == {**CORE_ENGINE_VALUES, "distributed_executor_backend_argument": None}, "engine arguments differ from the pinned Core")
    _assert(config.get("core_environment") == CORE_VLLM_ENV, "Core vLLM environment differs")
    _assert(config.get("offline_environment") == OFFLINE_ENV, "offline mode contract differs")
    safety = config.get("safety", {})
    _assert(safety == {
        "generation_calls": 0,
        "terminal_environment_calls": 0,
        "verifier_calls": 0,
        "dev40_slots": 0,
        "claim_is_exclusive": True,
        "no_retry_or_resume": True,
        "no_hub_access": True,
    }, "qualification scope or safety contract changed")


def _assignment_value(tree: ast.AST, name: str) -> Any:
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            value = node.value
            if any(isinstance(target, ast.Name) and target.id == name for target in targets):
                try:
                    return ast.literal_eval(value)
                except (TypeError, ValueError):
                    return ast.unparse(value)
    raise QualificationError(f"pinned Core has no assignment for {name}")


def _canonical_ast_value(node: ast.AST) -> Any:
    try:
        return ast.literal_eval(node)
    except (TypeError, ValueError):
        return ast.unparse(node)


def extract_core_engine_contract(source: str) -> dict[str, Any]:
    tree = ast.parse(source)
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "LLM"
    ]
    _assert(len(calls) == 1, f"expected one pinned Core LLM call, found {len(calls)}")
    call = calls[0]
    keywords = {
        item.arg: _canonical_ast_value(item.value)
        for item in call.keywords
        if item.arg is not None
    }
    _assert(len(keywords) == len(call.keywords), "pinned Core LLM call contains **kwargs")
    _assert(keywords == CORE_ENGINE_EXPR, "pinned Core LLM engine arguments changed")
    return keywords


def validate_core_source(config: dict[str, Any]) -> dict[str, Any]:
    core_path = Path(config["core"]["path"])
    _assert(core_path.is_file() and not core_path.is_symlink(), f"pinned Core is missing or indirect: {core_path}")
    core_sha, core_size = sha256_file(core_path)
    _assert(core_sha == config["core"]["sha256"], "pinned Core SHA256 mismatch")
    source = core_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    engine_call = extract_core_engine_contract(source)
    _assert(_assignment_value(tree, "MAX_INPUT_TOKENS") == 36608, "pinned Core max context differs")
    _assert(_assignment_value(tree, "VLLM_HF_OVERRIDES") == {}, "pinned Core HF overrides differ")
    expected_env = CORE_VLLM_ENV
    observed_env: dict[str, str] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        try:
            value = ast.literal_eval(node.value)
        except (TypeError, ValueError):
            continue
        for target in node.targets:
            if (
                isinstance(target, ast.Subscript)
                and ast.unparse(target.value) == "os.environ"
            ):
                try:
                    key = ast.literal_eval(target.slice)
                except (TypeError, ValueError):
                    continue
                if key in expected_env:
                    observed_env[key] = value
    _assert(observed_env == expected_env, "pinned Core vLLM environment assignments changed")
    return {
        "path": str(core_path),
        "sha256": core_sha,
        "size_bytes": core_size,
        "engine_call_ast": engine_call,
        "core_vllm_environment": observed_env,
    }


def _pci_key(value: str) -> tuple[int, int, int, int]:
    match = re.fullmatch(r"\s*([0-9a-fA-F]{4,8}):([0-9a-fA-F]{2}):([0-9a-fA-F]{2})\.([0-7])\s*", value)
    if not match:
        raise QualificationError(f"unparseable PCI bus address: {value!r}")
    return tuple(int(part, 16) for part in match.groups())  # type: ignore[return-value]


def _unit_int(value: str) -> int:
    match = re.match(r"\s*(\d+)", value)
    if not match:
        raise QualificationError(f"expected numeric nvidia-smi field, got {value!r}")
    return int(match.group(1))


def parse_gpu_rows(output: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in csv.reader(line for line in output.splitlines() if line.strip()):
        if len(row) != 6:
            raise QualificationError(f"unexpected nvidia-smi GPU row: {row!r}")
        rows.append({
            "index": _unit_int(row[0]),
            "uuid": row[1].strip(),
            "name": row[2].strip(),
            "pci_bus_id": row[3].strip(),
            "memory_used_mib": _unit_int(row[4]),
            "utilization_percent": _unit_int(row[5]),
        })
    if not rows:
        raise QualificationError("nvidia-smi returned no GPUs")
    if len({row["index"] for row in rows}) != len(rows):
        raise QualificationError("nvidia-smi returned duplicate GPU indices")
    if len({row["uuid"] for row in rows}) != len(rows):
        raise QualificationError("nvidia-smi returned duplicate GPU UUIDs")
    if len({_pci_key(row["pci_bus_id"]) for row in rows}) != len(rows):
        raise QualificationError("nvidia-smi returned duplicate PCI bus IDs")
    return rows


def parse_compute_app_rows(output: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in csv.reader(line for line in output.splitlines() if line.strip()):
        if len(row) == 1 and "no running processes" in row[0].lower():
            continue
        if len(row) != 4:
            raise QualificationError(f"unexpected nvidia-smi compute-app row: {row!r}")
        rows.append({
            "gpu_uuid": row[0].strip(),
            "pid": _unit_int(row[1]),
            "process_name": row[2].strip(),
            "used_gpu_memory_mib": _unit_int(row[3]),
        })
    return rows


def resolve_cuda_device_binding(
    gpu_rows: list[dict[str, Any]],
    compute_rows: list[dict[str, Any]],
    authorized_indices: list[int],
    authorized_uuids: list[str],
    *,
    cuda_device_order: str = "PCI_BUS_ID",
    require_idle: bool = True,
) -> dict[str, Any]:
    if cuda_device_order != "PCI_BUS_ID":
        raise QualificationError("CUDA_DEVICE_ORDER must be PCI_BUS_ID")
    if len(authorized_indices) != 4 or len(authorized_uuids) != 4:
        raise QualificationError("exactly four authorized index/UUID pairs are required")
    authorized_canonical = [_canonical_gpu_uuid(value, "authorized GPU UUID") for value in authorized_uuids]
    if len(set(authorized_indices)) != 4 or len(set(authorized_canonical)) != 4:
        raise QualificationError("authorized GPU indices and UUIDs must be unique")
    if len({row["index"] for row in gpu_rows}) != len(gpu_rows):
        raise QualificationError("GPU inventory contains duplicate GPU indices")
    if len({row["uuid"] for row in gpu_rows}) != len(gpu_rows):
        raise QualificationError("GPU inventory contains duplicate GPU UUIDs")
    if len({_pci_key(row["pci_bus_id"]) for row in gpu_rows}) != len(gpu_rows):
        raise QualificationError("GPU inventory contains duplicate PCI bus IDs")
    canonical_by_index = {
        row["index"]: _canonical_gpu_uuid(row["uuid"], f"NVML GPU inventory index {row['index']} UUID")
        for row in gpu_rows
    }
    if len(set(canonical_by_index.values())) != len(canonical_by_index):
        raise QualificationError("GPU inventory contains duplicate physical UUIDs after normalization")
    canonical_compute_uuids = [
        _canonical_gpu_uuid(row.get("gpu_uuid"), "NVML compute-app GPU UUID")
        for row in compute_rows
    ]
    by_index = {row["index"]: row for row in gpu_rows}
    ordered = sorted(gpu_rows, key=lambda row: _pci_key(row["pci_bus_id"]))
    cuda_ordinal_by_uuid = {
        canonical_by_index[row["index"]]: ordinal for ordinal, row in enumerate(ordered)
    }
    selected: list[dict[str, Any]] = []
    for index, uuid, canonical_uuid in zip(authorized_indices, authorized_uuids, authorized_canonical, strict=True):
        row = by_index.get(index)
        if row is None or canonical_by_index.get(index) != canonical_uuid:
            raise QualificationError(f"authorized GPU index/UUID identity mismatch at host index {index}")
        if "RTX 4090" not in row["name"]:
            raise QualificationError(f"authorized device is not an RTX 4090: {row['name']}")
        if require_idle:
            if row["memory_used_mib"] != 0 or row["utilization_percent"] != 0:
                raise QualificationError(f"authorized GPU is occupied: index={index}, uuid={uuid}")
            if canonical_uuid in canonical_compute_uuids:
                raise QualificationError(f"authorized GPU has a compute process: index={index}, uuid={uuid}")
        selected.append({
            "host_index": index,
            "uuid": canonical_uuid,
            "uuid_raw": row["uuid"],
            "name": row["name"],
            "pci_bus_id": row["pci_bus_id"],
            "cuda_pre_mask_ordinal": cuda_ordinal_by_uuid[canonical_uuid],
            "memory_used_mib": row["memory_used_mib"],
            "utilization_percent": row["utilization_percent"],
        })
    return {
        "cuda_device_order": cuda_device_order,
        "cuda_visible_devices": ",".join(str(row["cuda_pre_mask_ordinal"]) for row in selected),
        "selected_devices": selected,
        "mapping_source": "NVML_INDEX_UUID_PCI_CROSSWALK; CUDA_DRIVER_AND_VLLM_WORKER_RUNTIME_CONFIRMATION_REQUIRED",
        "runtime_mapping": "NOT_YET_VERIFIED",
    }


def current_memory_available_bytes() -> int:
    values: dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0].rstrip(":") in ("MemAvailable",):
            values[fields[0].rstrip(":")] = int(fields[1]) * 1024
    if "MemAvailable" not in values:
        raise QualificationError("/proc/meminfo has no MemAvailable")
    return values["MemAvailable"]


def _run_nvidia_smi(args: list[str]) -> str:
    try:
        result = subprocess.run(
            ["nvidia-smi", *args],
            check=True,
            capture_output=True,
            text=True,
            timeout=20,
        )
    except Exception as exc:
        raise QualificationError(f"nvidia-smi query failed: {type(exc).__name__}: {exc}") from exc
    return result.stdout


def gpu_snapshot() -> dict[str, Any]:
    gpu_output = _run_nvidia_smi([
        "--query-gpu=index,uuid,name,pci.bus_id,memory.used,utilization.gpu",
        "--format=csv,noheader",
    ])
    process_output = _run_nvidia_smi([
        "--query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory",
        "--format=csv,noheader",
    ])
    return {
        "all_devices": parse_gpu_rows(gpu_output),
        "compute_processes": parse_compute_app_rows(process_output),
        "observed_at_unix": time.time(),
    }


def verify_repo_identity(expected_commit: str, expected_branch: str) -> dict[str, Any]:
    def git(*args: str) -> str:
        try:
            return subprocess.run(
                ["git", "-C", str(REPO_ROOT), *args],
                check=True,
                capture_output=True,
                text=True,
                timeout=10,
            ).stdout.strip()
        except Exception as exc:
            raise QualificationError(f"git identity check failed for {args}: {type(exc).__name__}: {exc}") from exc

    commit = git("rev-parse", "HEAD")
    branch = git("branch", "--show-current")
    dirty = git("status", "--porcelain=v1", "--untracked-files=normal")
    if commit != expected_commit or branch != expected_branch or dirty:
        raise QualificationError(
            f"execution checkout mismatch: commit={commit}, branch={branch}, dirty={bool(dirty)}"
        )
    script_sha, script_size = sha256_file(HERE)
    return {
        "commit": commit,
        "branch": branch,
        "clean": True,
        "script_path": str(HERE),
        "script_sha256": script_sha,
        "script_size_bytes": script_size,
    }


def _expected_model_files(config: dict[str, Any]) -> set[str]:
    model = config["model"]
    return set(model["metadata_file_sha256"]) | {
        model["weights_file"],
        model["export_manifest_file"],
    }


def verify_model_metadata_identity(config: dict[str, Any]) -> dict[str, Any]:
    """Verify the frozen export manifest and small metadata files without reading weights."""
    spec = config["model"]
    root = Path(spec["path"])
    if not root.is_dir() or root.is_symlink() or root.resolve(strict=True) != root:
        raise QualificationError(f"Step3 export path missing, indirect, or noncanonical: {root}")

    direct = sorted(root.iterdir(), key=lambda path: path.name)
    expected_names = _expected_model_files(config)
    if {path.name for path in direct} != expected_names:
        raise QualificationError("Step3 export direct-file inventory differs from frozen model contract")
    if any(not path.is_file() or path.is_symlink() for path in direct):
        raise QualificationError("Step3 export contains a non-regular or symlinked direct entry")

    weight_path = root / spec["weights_file"]
    if weight_path.stat().st_size != spec["weights_bytes"]:
        raise QualificationError("Step3 weights size differs from frozen identity")

    export_path = root / spec["export_manifest_file"]
    export_sha, export_size = sha256_file(export_path)
    if export_sha != spec["export_manifest_sha256"]:
        raise QualificationError("Step3 export manifest SHA256 mismatch")
    export = load_json(export_path)
    expected_metadata = spec["metadata_file_sha256"]
    if (
        export.get("schema") != "TASK117_V12_STEP3_HF_EXPORT_V1"
        or export.get("global_step") != 3
        or export.get("tensor_count") != 399
        or export.get("tensor_dtype") != "float32"
        or export.get("model_type") != "qwen3"
        or export.get("architecture") != ["Qwen3ForCausalLM"]
        or export.get("weights_file") != spec["weights_file"]
        or export.get("weights_sha256") != spec["weights_sha256"]
        or export.get("init_identity_status") != spec["init_identity_status"]
        or export.get("metadata_file_sha256") != expected_metadata
    ):
        raise QualificationError("Step3 export manifest content differs from frozen config")
    if set(expected_metadata) != expected_names - {
        spec["weights_file"],
        spec["export_manifest_file"],
    }:
        raise QualificationError("frozen metadata map does not match the direct-file inventory")

    actual_metadata: dict[str, dict[str, Any]] = {}
    for name in sorted(expected_metadata):
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise QualificationError(f"Step3 metadata file is missing, indirect, or non-regular: {name}")
        digest, size = sha256_file(path)
        if digest != expected_metadata[name]:
            raise QualificationError(f"Step3 metadata file hash mismatch: {name}")
        actual_metadata[name] = {"sha256": digest, "size_bytes": size}

    config_json = load_json(root / "config.json")
    if config_json.get("model_type") != "qwen3" or config_json.get("architectures") != ["Qwen3ForCausalLM"]:
        raise QualificationError("Step3 config is not the frozen Qwen3ForCausalLM architecture")

    return {
        "status": "GPU_QUAL_CPU_ASSET_BINDING_PASS",
        "model_path": str(root),
        "export_manifest_file": spec["export_manifest_file"],
        "export_manifest_sha256": export_sha,
        "export_manifest_size_bytes": export_size,
        "schema": export["schema"],
        "global_step": export["global_step"],
        "tensor_count": export["tensor_count"],
        "tensor_dtype": export["tensor_dtype"],
        "architecture": export["architecture"],
        "weights_file": spec["weights_file"],
        "weights_bytes": weight_path.stat().st_size,
        "weights_sha256_expected_but_not_read": spec["weights_sha256"],
        "init_identity_status": spec["init_identity_status"],
        "metadata_file_sha256": actual_metadata,
        "metadata_total_bytes": sum(row["size_bytes"] for row in actual_metadata.values()),
        "weights_full_sha256": "NOT_RUN_IN_CPU_ASSET_BINDING_GATE",
    }


def verify_model_identity(config: dict[str, Any], *, progress: bool) -> dict[str, Any]:
    spec = config["model"]
    root = Path(spec["path"])
    metadata_evidence = verify_model_metadata_identity(config)
    weight_path = root / spec["weights_file"]
    digest, size = sha256_file(weight_path, progress=progress)
    if digest != spec["weights_sha256"]:
        raise QualificationError(f"Step3 file hash mismatch: {spec['weights_file']}")
    if size != spec["weights_bytes"]:
        raise QualificationError("Step3 weight byte count changed during hashing")
    hashes: dict[str, dict[str, Any]] = {
        spec["export_manifest_file"]: {
            "sha256": metadata_evidence["export_manifest_sha256"],
            "size_bytes": metadata_evidence["export_manifest_size_bytes"],
        },
        **metadata_evidence["metadata_file_sha256"],
        spec["weights_file"]: {"sha256": digest, "size_bytes": size},
    }
    return {
        "model_path": str(root),
        "global_step": metadata_evidence["global_step"],
        "init_identity_status": "INIT_IDENTITY_UNPROVEN",
        "weights_file": spec["weights_file"],
        "weights_bytes": spec["weights_bytes"],
        "weights_sha256": spec["weights_sha256"],
        "export_manifest_sha256": metadata_evidence["export_manifest_sha256"],
        "metadata_file_sha256": dict(spec["metadata_file_sha256"]),
        "files": hashes,
        "file_inventory_sha256": sha256_bytes(canonical_json_bytes(hashes)),
        "parameter_count": 8190735360,
        "tensor_count": 399,
    }


def verify_runtime_import_contract(
    config: dict[str, Any],
    cuda_visible_devices: str,
) -> dict[str, Any]:
    # Imports are deliberately delayed until the runtime environment has been set.
    import torch
    import ray
    import vllm
    from vllm import LLM
    from vllm.config import ParallelConfig
    from vllm.engine.arg_utils import EngineArgs
    from vllm.platforms.cuda import CudaPlatformBase

    execution = config["execution"]
    _assert(sys.executable == execution["python"], f"unexpected Python executable: {sys.executable}")
    _assert(sys.version.split()[0] == execution["python_version"], "Python version mismatch")
    _assert(importlib.metadata.version("vllm") == execution["vllm_version"], "vLLM version mismatch")
    _assert(importlib.metadata.version("torch") == execution["torch_version"], "Torch version mismatch")
    _assert(not torch.cuda.is_initialized(), "CUDA initialized during CPU-only runtime contract check")
    _assert(not ray.is_initialized(), "Ray is already initialized before the qualification claim")
    for key, value in {**CORE_VLLM_ENV, **OFFLINE_ENV}.items():
        _assert(os.environ.get(key) == value, f"runtime environment mismatch for {key}")
    _assert(os.environ.get("CUDA_DEVICE_ORDER") == "PCI_BUS_ID", "CUDA_DEVICE_ORDER was not set before imports")
    _assert(os.environ.get("CUDA_VISIBLE_DEVICES") == cuda_visible_devices, "CUDA_VISIBLE_DEVICES differs from host PCI plan")

    llm_parameters = inspect.signature(LLM.__init__).parameters
    engine_parameters = inspect.signature(EngineArgs).parameters
    expected_fields = set(CORE_ENGINE_VALUES)
    _assert(expected_fields <= set(engine_parameters), "pinned vLLM EngineArgs lacks a Core engine field")
    _assert("model" in llm_parameters and "tensor_parallel_size" in llm_parameters, "pinned LLM API differs")
    parser = CudaPlatformBase.device_id_to_physical_device_id
    parser_output = validate_vllm_visible_device_parser(parser, cuda_visible_devices)
    parallel = ParallelConfig(tensor_parallel_size=4)
    backend = parallel.distributed_executor_backend
    _assert(
        backend == execution["expected_executor_backend"],
        f"effective pinned vLLM TP4 executor backend differs: {backend}",
    )
    _assert(not torch.cuda.is_initialized(), "CUDA initialized while validating the vLLM parser/API")
    _assert(not ray.is_initialized(), "Ray initialized during the CPU-only runtime contract check")
    return {
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "vllm_version": vllm.__version__,
        "torch_version": importlib.metadata.version("torch"),
        "llm_init_signature": str(inspect.signature(LLM.__init__)),
        "engine_args_signature": str(inspect.signature(EngineArgs)),
        "vllm_numeric_device_parse": parser_output,
        "effective_tp4_executor_backend": backend,
        "cuda_initialized": False,
        "ray_initialized": False,
    }


def set_runtime_environment(config: dict[str, Any], cuda_visible_devices: str, runtime_dir: Path | None = None) -> None:
    os.environ["CUDA_DEVICE_ORDER"] = config["authorized_gpus"]["device_order"]
    os.environ["CUDA_VISIBLE_DEVICES"] = cuda_visible_devices
    os.environ.update(CORE_VLLM_ENV)
    os.environ.update(OFFLINE_ENV)
    if runtime_dir is not None:
        temp = runtime_dir / "tmp"
        ray = runtime_dir / "ray"
        cuda_cache = runtime_dir / "cuda-cache"
        for path in (temp, ray, cuda_cache):
            path.mkdir(mode=0o700, parents=True, exist_ok=False)
            os.chmod(path, 0o700)
        os.environ["TMPDIR"] = str(temp)
        os.environ["TMP"] = str(temp)
        os.environ["TEMP"] = str(temp)
        os.environ["RAY_TMPDIR"] = str(ray)
        os.environ["CUDA_CACHE_PATH"] = str(cuda_cache)
        os.environ["RAY_NAMESPACE"] = config["run_id"]


def _check_no_existing_output(config: dict[str, Any]) -> None:
    root = Path(config["run_root"])
    claim = Path(config["claim_path"])
    if root.exists() or root.is_symlink():
        raise QualificationError(f"qualification output root already exists; no reuse: {root}")
    if claim.exists() or claim.is_symlink():
        raise QualificationError(f"qualification Claim already exists; no retry: {claim}")
    if not root.parent.is_dir() or root.parent.is_symlink():
        raise QualificationError(f"qualification parent directory is absent or indirect: {root.parent}")
    if root.resolve(strict=False).is_relative_to(Path(config["model"]["path"]).resolve(strict=True)):
        raise QualificationError("qualification output overlaps the frozen Step3 model")


def _check_server_owner_and_resources(config: dict[str, Any]) -> dict[str, Any]:
    if pwd.getpwuid(os.geteuid()).pw_name != "ywj":
        raise QualificationError("qualification must run as the authorized server user ywj")
    ram_available = current_memory_available_bytes()
    disk_free = shutil.disk_usage("/mnt/data").free
    if ram_available < config["authorized_gpus"]["min_available_ram_bytes"]:
        raise QualificationError(f"available RAM below 128 GiB: {ram_available}")
    if disk_free < config["authorized_gpus"]["min_mnt_data_free_bytes"]:
        raise QualificationError(f"/mnt/data free space below 192 GiB: {disk_free}")
    return {
        "hostname": os.uname().nodename,
        "uid": os.geteuid(),
        "user": pwd.getpwuid(os.geteuid()).pw_name,
        "ram_available_bytes": ram_available,
        "mnt_data_free_bytes": disk_free,
        "observed_at_unix": time.time(),
    }


def validate_vllm_visible_device_parser(
    parser: Callable[[int], Any],
    cuda_visible_devices: str,
) -> list[str]:
    ordinals = [int(token) for token in cuda_visible_devices.split(",")]
    try:
        parsed = [parser(ordinal) for ordinal in ordinals]
    except Exception as exc:
        raise QualificationError(
            f"pinned vLLM device parser rejected integer CUDA ordinals: {type(exc).__name__}: {exc}"
        ) from exc
    try:
        normalized = [str(int(value)) for value in parsed]
    except (TypeError, ValueError) as exc:
        raise QualificationError(f"pinned vLLM parser returned non-numeric device IDs: {parsed!r}") from exc
    if normalized != [str(ordinal) for ordinal in ordinals]:
        raise QualificationError(
            f"pinned vLLM parser does not preserve numeric device order: {parsed!r}"
        )
    return [str(value) for value in parsed]


def _live_preclaim(
    config: dict[str, Any],
    *,
    expected_commit: str,
    expected_config_sha: str,
    observed_config_sha: str,
) -> dict[str, Any]:
    validate_config(config)
    if observed_config_sha != expected_config_sha:
        raise QualificationError("configuration digest differs from the frozen command argument")
    _check_no_existing_output(config)
    repo = verify_repo_identity(expected_commit, config["execution"]["branch"])
    core = validate_core_source(config)

    # Establish the PCI-order numeric visibility before importing CUDA/vLLM.
    initial = gpu_snapshot()
    gpus = resolve_cuda_device_binding(
        initial["all_devices"],
        initial["compute_processes"],
        config["authorized_gpus"]["host_indices"],
        config["authorized_gpus"]["uuids"],
        cuda_device_order=config["authorized_gpus"]["device_order"],
        require_idle=True,
    )
    set_runtime_environment(config, gpus["cuda_visible_devices"])
    runtime = verify_runtime_import_contract(config, gpus["cuda_visible_devices"])
    model = verify_model_identity(config, progress=True)
    system = _check_server_owner_and_resources(config)

    # Recheck live contention and resource reserves after the one-pass model read.
    final_gpu = gpu_snapshot()
    final_binding = resolve_cuda_device_binding(
        final_gpu["all_devices"],
        final_gpu["compute_processes"],
        config["authorized_gpus"]["host_indices"],
        config["authorized_gpus"]["uuids"],
        cuda_device_order=config["authorized_gpus"]["device_order"],
        require_idle=True,
    )
    if final_binding["cuda_visible_devices"] != gpus["cuda_visible_devices"]:
        raise QualificationError("host PCI/GPU mapping changed during preclaim")
    final_system = _check_server_owner_and_resources(config)
    _check_no_existing_output(config)
    return {
        "status": "GPU_QUAL_PRECLAIM_PASS",
        "run_id": config["run_id"],
        "authorization_comment_id": config["authorization"]["issue_comment_id"],
        "execution": repo,
        "config_sha256": observed_config_sha,
        "core": core,
        "model": model,
        "gpu_binding_plan": gpus,
        "gpu_preclaim_initial": initial,
        "gpu_preclaim_final": final_gpu,
        "runtime_import_contract": runtime,
        "system_initial": system,
        "system_final": final_system,
        "claim_created": False,
        "cuda_initialized": False,
        "ray_initialized": False,
        "model_generation_calls": 0,
        "dev40_slots": 0,
    }


def _fsync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _create_exclusive_claim(config: dict[str, Any], payload: dict[str, Any]) -> tuple[Path, str]:
    root = Path(config["run_root"])
    status = root / "status"
    root.mkdir(mode=0o700, parents=False, exist_ok=False)
    os.chmod(root, 0o700)
    status.mkdir(mode=0o700, exist_ok=False)
    os.chmod(status, 0o700)
    if root.stat().st_uid != os.geteuid() or status.stat().st_uid != os.geteuid():
        raise QualificationError("qualification output directories have unexpected ownership")
    claim_path = Path(config["claim_path"])
    raw = canonical_json_bytes(payload) + b"\n"
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    fd = os.open(claim_path, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        # Existence of this O_EXCL path is itself a consumed Claim; do not remove it.
        raise
    os.chmod(claim_path, 0o600)
    _fsync_directory(status)
    _fsync_directory(root)
    return claim_path, sha256_bytes(raw)


class Tee:
    def __init__(self, original: Any, log_handle: Any):
        self.original = original
        self.log_handle = log_handle

    def write(self, data: str) -> int:
        self.original.write(data)
        self.log_handle.write(data)
        return len(data)

    def flush(self) -> None:
        self.original.flush()
        self.log_handle.flush()

    def isatty(self) -> bool:
        return bool(getattr(self.original, "isatty", lambda: False)())

    def fileno(self) -> int:
        return self.original.fileno()


class GpuMemorySampler:
    def __init__(self, uuids: list[str], interval_seconds: float = 1.0):
        self.uuids = {_canonical_gpu_uuid(uuid, "GPU sampler UUID") for uuid in uuids}
        self.interval_seconds = interval_seconds
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.samples: dict[str, dict[str, int]] = {}
        self.errors: list[str] = []

    def _sample_once(self) -> None:
        output = _run_nvidia_smi([
            "--query-gpu=uuid,memory.used,utilization.gpu",
            "--format=csv,noheader",
        ])
        for row in csv.reader(line for line in output.splitlines() if line.strip()):
            if len(row) != 3:
                raise QualificationError(f"unexpected GPU memory sample: {row!r}")
            uuid_raw = row[0].strip()
            uuid = _canonical_gpu_uuid(uuid_raw, "NVML GPU sampler UUID")
            if uuid not in self.uuids:
                continue
            memory = _unit_int(row[1])
            utilization = _unit_int(row[2])
            current = self.samples.setdefault(uuid, {"max_memory_used_mib": 0, "max_utilization_percent": 0, "sample_count": 0})
            current["max_memory_used_mib"] = max(current["max_memory_used_mib"], memory)
            current["max_utilization_percent"] = max(current["max_utilization_percent"], utilization)
            current["sample_count"] += 1

    def _run(self) -> None:
        while not self.stop_event.is_set():
            try:
                self._sample_once()
            except Exception as exc:
                self.errors.append(f"{type(exc).__name__}:{exc}")
            self.stop_event.wait(self.interval_seconds)

    def start(self) -> None:
        self._sample_once()
        self.thread = threading.Thread(target=self._run, name="gpu-memory-sampler", daemon=True)
        self.thread.start()

    def stop(self) -> dict[str, Any]:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=5)
        self._sample_once()
        return {
            "per_uuid": self.samples,
            "sampling_errors": list(self.errors),
            "sampler_complete": not self.errors and all(
                self.samples.get(uuid, {}).get("sample_count", 0) >= 2 for uuid in self.uuids
            ),
        }


def _cuda_visible_uuid_map(expected_uuids: list[str]) -> list[dict[str, Any]]:
    import torch

    expected_canonical = [_canonical_gpu_uuid(value, "authorized GPU UUID") for value in expected_uuids]
    if len(set(expected_canonical)) != len(expected_canonical):
        raise QualificationError("authorized GPU UUID list contains duplicates after normalization")
    count = torch.cuda.device_count()
    if count != len(expected_uuids):
        raise QualificationError(f"CUDA sees {count} devices, expected exactly {len(expected_uuids)}")
    rows: list[dict[str, Any]] = []
    for index in range(count):
        props = torch.cuda.get_device_properties(index)
        raw_uuid = getattr(props, "uuid", None)
        if raw_uuid is None:
            raise QualificationError("Torch CUDA properties expose no device UUID; mapping is unverified")
        raw_uuid = str(raw_uuid)
        uuid = _canonical_gpu_uuid(raw_uuid, f"Torch CUDA device {index} UUID")
        rows.append({
            "local_cuda_index": index,
            "uuid": uuid,
            "uuid_raw": raw_uuid,
            "name": props.name,
            "total_memory_bytes": int(props.total_memory),
            "compute_capability": [int(props.major), int(props.minor)],
        })
    observed = [row["uuid"] for row in rows]
    if observed != expected_canonical:
        raise QualificationError(f"CUDA local-index UUID mapping differs from authorized order: {observed}")
    return rows


def _canonical_gpu_uuid(value: Any, source: str) -> str:
    """Normalize only the two observed NVIDIA UUID spellings, retaining identity strictly."""
    if not isinstance(value, str):
        raise QualificationError(f"{source} must be a string UUID")
    raw = value
    if raw.startswith("GPU-"):
        raw = raw[4:]
    if not re.fullmatch(
        r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
        raw,
    ):
        raise QualificationError(f"{source} is not a complete standard NVIDIA UUID: {value!r}")
    return f"GPU-{raw.lower()}"


def _worker_device_identity(worker: Any) -> dict[str, Any]:
    import torch

    device = int(torch.cuda.current_device())
    props = torch.cuda.get_device_properties(device)
    raw_uuid = str(getattr(props, "uuid", ""))
    canonical_uuid = _canonical_gpu_uuid(raw_uuid, f"vLLM worker CUDA device {device} UUID")
    return {
        "pid": os.getpid(),
        "rank": getattr(worker, "rank", None),
        "local_rank": getattr(worker, "local_rank", None),
        "cuda_device": device,
        "cuda_uuid": canonical_uuid,
        "cuda_uuid_raw": raw_uuid,
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
        "process_name": __import__("multiprocessing").current_process().name,
    }


def _compute_app_snapshot() -> list[dict[str, Any]]:
    output = _run_nvidia_smi([
        "--query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory",
        "--format=csv,noheader",
    ])
    return parse_compute_app_rows(output)


def validate_worker_mapping(
    workers: list[dict[str, Any]],
    visible_uuid_map: list[dict[str, Any]],
    compute_apps: list[dict[str, Any]],
    authorized_uuids: list[str],
) -> dict[str, Any]:
    if len(workers) != 4:
        raise QualificationError(f"vLLM returned {len(workers)} worker identities, expected 4")
    if len(visible_uuid_map) != 4:
        raise QualificationError(f"CUDA-visible UUID map has {len(visible_uuid_map)} entries, expected 4")
    visible_by_local: dict[int, str] = {}
    for row in visible_uuid_map:
        local_index = row.get("local_cuda_index")
        if type(local_index) is not int or local_index not in range(4) or local_index in visible_by_local:
            raise QualificationError(f"CUDA-visible UUID map has an invalid or duplicate local index: {row}")
        raw_visible = row.get("uuid_raw", row.get("uuid"))
        canonical_visible = _canonical_gpu_uuid(row.get("uuid"), "CUDA-visible canonical UUID")
        if _canonical_gpu_uuid(raw_visible, "CUDA-visible raw UUID") != canonical_visible:
            raise QualificationError(f"CUDA-visible raw/canonical UUID values disagree: {row}")
        visible_by_local[local_index] = canonical_visible
    if set(visible_by_local) != set(range(4)):
        raise QualificationError("CUDA-visible local-index map is incomplete")
    authorized_canonical = [_canonical_gpu_uuid(value, "authorized GPU UUID") for value in authorized_uuids]
    if len(set(authorized_canonical)) != 4:
        raise QualificationError("authorized GPU UUID list is not four unique physical devices")
    used_ranks: set[int] = set()
    mapped: list[dict[str, Any]] = []
    for worker in workers:
        local_rank = worker.get("local_rank")
        rank = worker.get("rank")
        cuda_device = worker.get("cuda_device")
        logical = local_rank if type(local_rank) is int else rank if type(rank) is int else cuda_device
        if type(logical) is not int or logical not in range(4):
            raise QualificationError(f"worker logical rank cannot be verified: {worker}")
        if logical in used_ranks:
            raise QualificationError(f"duplicate vLLM worker logical rank: {logical}")
        used_ranks.add(logical)
        if type(cuda_device) is not int or cuda_device not in range(4):
            raise QualificationError(f"worker CUDA local device cannot be verified: {worker}")
        raw_worker_uuid = worker.get("cuda_uuid_raw", worker.get("cuda_uuid"))
        worker_uuid = _canonical_gpu_uuid(worker.get("cuda_uuid"), "vLLM worker CUDA UUID")
        if _canonical_gpu_uuid(raw_worker_uuid, "vLLM worker raw CUDA UUID") != worker_uuid:
            raise QualificationError(f"worker raw/canonical CUDA UUID values disagree: {worker}")
        if worker_uuid != visible_by_local.get(cuda_device):
            raise QualificationError(f"worker CUDA UUID differs from CUDA-visible crosswalk: {worker}")
        if worker_uuid not in authorized_canonical:
            raise QualificationError(f"vLLM worker used an unauthorized GPU: {worker}")
        pid = worker.get("pid")
        if type(pid) is not int or pid <= 0:
            raise QualificationError(f"vLLM worker PID is missing or invalid: {worker}")
        nvml_matches = [
            row for row in compute_apps
            if row.get("pid") == pid
            and _canonical_gpu_uuid(row.get("gpu_uuid"), "NVML compute-app GPU UUID") == worker_uuid
        ]
        if not nvml_matches:
            raise QualificationError(f"NVML does not corroborate worker PID/device identity: {worker}")
        mapped.append({
            **worker,
            "cuda_uuid_canonical": worker_uuid,
            "logical_tp_rank": logical,
            "nvml_process_rows": nvml_matches,
        })
    if used_ranks != set(range(4)):
        raise QualificationError(f"vLLM TP rank set is incomplete: {sorted(used_ranks)}")
    if {row["cuda_uuid_canonical"] for row in mapped} != set(authorized_canonical):
        raise QualificationError("vLLM TP workers did not use exactly the four authorized physical GPUs")
    return {
        "schema": "STEP3_GPU_RUNTIME_QUAL_UUID_WORKER_MAP_V1",
        "mapping_status": "VERIFIED",
        "cuda_device_order": "PCI_BUS_ID",
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
        "cuda_local_index_to_uuid": visible_uuid_map,
        "vllm_tensor_parallel_worker_map": sorted(mapped, key=lambda row: row["logical_tp_rank"]),
        "authorized_gpu_uuids": authorized_uuids,
        "unauthorized_gpu_used": False,
    }


def _required_config_attr(owner: Any, name: str, owner_path: str) -> Any:
    try:
        return getattr(owner, name)
    except AttributeError as exc:
        raise QualificationError(
            f"CHECKER_CONTRACT_BLOCKED: missing {owner_path}.{name}"
        ) from exc


def _strict_bool_config_attr(owner: Any, name: str, owner_path: str) -> bool:
    value = _required_config_attr(owner, name, owner_path)
    if type(value) is not bool:
        raise QualificationError(
            f"CHECKER_CONTRACT_BLOCKED: {owner_path}.{name} must be bool, "
            f"got {type(value).__name__}"
        )
    return value


def _strict_int_config_attr(owner: Any, name: str, owner_path: str) -> int:
    value = _required_config_attr(owner, name, owner_path)
    if type(value) is not int:
        raise QualificationError(
            f"CHECKER_CONTRACT_BLOCKED: {owner_path}.{name} must be int, "
            f"got {type(value).__name__}"
        )
    return value


def _strict_float_config_attr(owner: Any, name: str, owner_path: str) -> float:
    value = _required_config_attr(owner, name, owner_path)
    if type(value) not in (int, float):
        raise QualificationError(
            f"CHECKER_CONTRACT_BLOCKED: {owner_path}.{name} must be numeric, "
            f"got {type(value).__name__}"
        )
    return float(value)


def _effective_engine_config(llm: Any) -> dict[str, Any]:
    """Read effective vLLM settings without turning missing fields into defaults."""
    engine = llm.llm_engine
    vcfg = _required_config_attr(engine, "vllm_config", "llm_engine")
    model_cfg = _required_config_attr(vcfg, "model_config", "vllm_config")
    parallel_cfg = _required_config_attr(vcfg, "parallel_config", "vllm_config")
    scheduler_cfg = _required_config_attr(vcfg, "scheduler_config", "vllm_config")
    cache_cfg = _required_config_attr(vcfg, "cache_config", "vllm_config")
    model_path = _required_config_attr(model_cfg, "model", "vllm_config.model_config")
    dtype = _required_config_attr(model_cfg, "dtype", "vllm_config.model_config")
    backend = _required_config_attr(
        parallel_cfg, "distributed_executor_backend", "vllm_config.parallel_config"
    )
    effective = {
        "model": str(model_path),
        "dtype": str(dtype),
        "max_model_len": _strict_int_config_attr(
            model_cfg, "max_model_len", "vllm_config.model_config"
        ),
        "tensor_parallel_size": _strict_int_config_attr(
            parallel_cfg, "tensor_parallel_size", "vllm_config.parallel_config"
        ),
        "distributed_executor_backend": str(backend),
        "gpu_memory_utilization": _strict_float_config_attr(
            cache_cfg, "gpu_memory_utilization", "vllm_config.cache_config"
        ),
        "max_num_seqs": _strict_int_config_attr(
            scheduler_cfg, "max_num_seqs", "vllm_config.scheduler_config"
        ),
        "max_num_batched_tokens": _strict_int_config_attr(
            scheduler_cfg, "max_num_batched_tokens", "vllm_config.scheduler_config"
        ),
        "enable_chunked_prefill": _strict_bool_config_attr(
            scheduler_cfg, "enable_chunked_prefill", "vllm_config.scheduler_config"
        ),
        "enable_prefix_caching": _strict_bool_config_attr(
            cache_cfg, "enable_prefix_caching", "vllm_config.cache_config"
        ),
        # In pinned vLLM 0.9.2 this field belongs to ModelConfig, not VllmConfig.
        "enforce_eager": _strict_bool_config_attr(
            model_cfg, "enforce_eager", "vllm_config.model_config"
        ),
        "trust_remote_code": _strict_bool_config_attr(
            model_cfg, "trust_remote_code", "vllm_config.model_config"
        ),
    }
    return effective


def _assert_effective_engine_config(
    effective: dict[str, Any], config: dict[str, Any]
) -> None:
    expected = {
        "model": config["model"]["path"],
        "dtype": "torch.bfloat16",
        "max_model_len": config["engine"]["max_model_len"],
        "tensor_parallel_size": config["engine"]["tensor_parallel_size"],
        "distributed_executor_backend": config["execution"]["expected_executor_backend"],
        "gpu_memory_utilization": config["engine"]["gpu_memory_utilization"],
        "max_num_seqs": config["engine"]["max_num_seqs"],
        "max_num_batched_tokens": config["engine"]["max_num_batched_tokens"],
        "enable_chunked_prefill": config["engine"]["enable_chunked_prefill"],
        "enable_prefix_caching": config["engine"]["enable_prefix_caching"],
        "enforce_eager": config["engine"]["enforce_eager"],
        "trust_remote_code": config["engine"]["trust_remote_code"],
    }
    if effective != expected:
        raise QualificationError(f"effective vLLM engine config differs from pinned Core: {effective!r}")


def _require_collective_rpc(engine: Any) -> Callable[..., Any]:
    collective_rpc = getattr(engine, "collective_rpc", None)
    if not callable(collective_rpc):
        raise QualificationError(
            "vLLM Engine has no read-only collective_rpc for worker mapping"
        )
    return collective_rpc


def _process_descendant_pids() -> set[int]:
    try:
        import psutil
        return {proc.pid for proc in psutil.Process(os.getpid()).children(recursive=True)}
    except Exception as exc:
        raise QualificationError(f"cannot inspect qualification-owned worker processes: {type(exc).__name__}: {exc}") from exc


def _terminate_new_descendants(baseline: set[int]) -> list[dict[str, Any]]:
    try:
        import psutil
    except Exception as exc:
        return [{"cleanup_error": f"psutil import failed: {type(exc).__name__}:{exc}"}]
    try:
        children = psutil.Process(os.getpid()).children(recursive=True)
    except psutil.Error:
        return []
    new_children = [proc for proc in children if proc.pid not in baseline]
    for proc in reversed(new_children):
        try:
            proc.terminate()
        except psutil.Error:
            pass
    _, alive = psutil.wait_procs(new_children, timeout=8)
    for proc in alive:
        try:
            proc.kill()
        except psutil.Error:
            pass
    _, still_alive = psutil.wait_procs(alive, timeout=5)
    return [
        {"pid": proc.pid, "name": proc.name(), "still_alive": proc.is_running()}
        for proc in still_alive
    ]


def _write_json_fsync(path: Path, value: Any, *, exclusive: bool = False) -> str:
    raw = canonical_json_bytes(value) + b"\n"
    flags = os.O_CREAT | os.O_WRONLY | (os.O_EXCL if exclusive else os.O_TRUNC)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(path, 0o600)
    _fsync_directory(path.parent)
    return sha256_bytes(raw)


def _persist_failure(root: Path, status: str, exc: BaseException, extra: dict[str, Any]) -> None:
    status_dir = root / "status"
    payload = {
        "schema": "STEP3_GPU_RUNTIME_QUAL_FAILURE_V1",
        "status": status,
        "exception_type": type(exc).__name__,
        "exception": str(exc),
        "traceback": extra.get("traceback") or traceback.format_exc(),
        "extra": extra,
        "created_at_unix": time.time(),
    }
    try:
        _write_json_fsync(status_dir / "FAILURE.json", payload, exclusive=True)
    except Exception as write_exc:
        print(f"FAILURE_RECEIPT_WRITE_ERROR {type(write_exc).__name__}: {write_exc}", flush=True)


def _engine_kwargs(config: dict[str, Any]) -> dict[str, Any]:
    engine = config["engine"]
    return {
        "model": str(config["model"]["path"]),
        "tensor_parallel_size": engine["tensor_parallel_size"],
        "dtype": engine["dtype"],
        "hf_overrides": engine["hf_overrides"],
        "max_model_len": engine["max_model_len"],
        "gpu_memory_utilization": engine["gpu_memory_utilization"],
        "max_num_seqs": engine["max_num_seqs"],
        "max_num_batched_tokens": engine["max_num_batched_tokens"],
        "enable_chunked_prefill": engine["enable_chunked_prefill"],
        "enable_prefix_caching": engine["enable_prefix_caching"],
        "enforce_eager": engine["enforce_eager"],
        "trust_remote_code": engine["trust_remote_code"],
    }


def _run_engine_once(config: dict[str, Any], preclaim: dict[str, Any]) -> int:
    root = Path(config["run_root"])
    runtime_dir = root / "runtime"
    claim_payload = {
        "schema": "STEP3_GPU_RUNTIME_QUAL_CLAIM_V1",
        "status": "CLAIMED_ONE_ENGINE_INITIALIZATION",
        "run_id": config["run_id"],
        "authorization_issue_comment_id": config["authorization"]["issue_comment_id"],
        "authorization_url": config["authorization"]["issue_url"],
        "execution": preclaim["execution"],
        "config_sha256": preclaim["config_sha256"],
        "model": preclaim["model"],
        "pinned_core": preclaim["core"],
        "engine": _engine_kwargs(config),
        "engine_init_environment": {
            **CORE_VLLM_ENV,
            **OFFLINE_ENV,
            "CUDA_DEVICE_ORDER": config["authorized_gpus"]["device_order"],
            "CUDA_VISIBLE_DEVICES": preclaim["gpu_binding_plan"]["cuda_visible_devices"],
            "RAY_TMPDIR": str(runtime_dir / "ray"),
            "TMPDIR": str(runtime_dir / "tmp"),
            "CUDA_CACHE_PATH": str(runtime_dir / "cuda-cache"),
        },
        "gpu_binding_plan": preclaim["gpu_binding_plan"],
        "fresh_resource_snapshot": preclaim["gpu_preclaim_final"],
        "created_at_unix": time.time(),
        "no_generation_no_eval_no_training": True,
        "no_retry_or_resume": True,
    }
    try:
        claim_path, claim_sha = _create_exclusive_claim(config, claim_payload)
    except BaseException:
        # If O_EXCL created the Claim before a later fsync error, never remove it.
        raise

    events: list[dict[str, Any]] = []
    def event(name: str, **fields: Any) -> None:
        item = {"event": name, "time_unix": time.time(), **fields}
        events.append(item)
        print(json.dumps(item, sort_keys=True, ensure_ascii=False), flush=True)

    original_stdout, original_stderr = sys.stdout, sys.stderr
    log_handle: Any | None = None
    prior_streams: list[tuple[logging.StreamHandler[Any], Any]] = []
    process_baseline: set[int] | None = None
    sampler = GpuMemorySampler(config["authorized_gpus"]["uuids"])
    llm = None
    engine_ready = False
    worker_map: dict[str, Any] | None = None
    effective_config: dict[str, Any] | None = None
    failure_exc: BaseException | None = None
    failure_trace: str | None = None
    failure_status = "GPU_RUNTIME_QUAL_FAILED_ONE_SHOT_CONSUMED"
    stage = "post_claim_setup"
    sampler_report: dict[str, Any] = {
        "per_uuid": {},
        "sampling_errors": [],
        "sampler_complete": False,
        "started": False,
    }
    cleanup_error: str | None = None
    remaining: list[dict[str, Any]] = []
    post_gpu_snapshot: dict[str, Any] | None = None

    try:
        runtime_dir.mkdir(mode=0o700, exist_ok=False)
        os.chmod(runtime_dir, 0o700)
        set_runtime_environment(
            config,
            preclaim["gpu_binding_plan"]["cuda_visible_devices"],
            runtime_dir,
        )
        log_path = root / "logs" / "qualification.log"
        (root / "logs").mkdir(mode=0o700, exist_ok=False)
        os.chmod(root / "logs", 0o700)
        log_handle = log_path.open("x", encoding="utf-8", buffering=1)
        tee_out, tee_err = Tee(original_stdout, log_handle), Tee(original_stderr, log_handle)
        sys.stdout, sys.stderr = tee_out, tee_err
        for logger_obj in [logging.getLogger(), *[
            value for value in logging.Logger.manager.loggerDict.values()
            if isinstance(value, logging.Logger)
        ]]:
            for handler in logger_obj.handlers:
                if isinstance(handler, logging.StreamHandler):
                    prior_streams.append((handler, handler.stream))
                    handler.setStream(tee_err)

        event("claim_consumed", claim_path=str(claim_path), claim_sha256=claim_sha)
        event("preclaim_pass", details=preclaim)
        process_baseline = _process_descendant_pids()
        sampler.start()
        sampler_report["started"] = True

        import ray
        import torch
        from vllm import LLM

        if ray.is_initialized():
            raise QualificationError("Ray unexpectedly initialized after Claim and before vLLM")
        if torch.cuda.is_initialized():
            raise QualificationError("CUDA context unexpectedly initialized before vLLM engine load")
        stage = "vllm_engine_initialization"
        event("engine_initialization_started", pid=os.getpid(), engine_kwargs=_engine_kwargs(config))
        llm = LLM(**_engine_kwargs(config))
        # LLM construction returning means model loading and engine warmup returned.
        # Preserve that fact separately from post-check qualification.
        engine_ready = True
        event("vllm_engine_constructed", engine_ready=True)

        # Capture the read-only hardware and worker identity evidence before any
        # effective-config assertion can fail. This does not issue model work.
        stage = "cuda_runtime_uuid_mapping"
        visible_map = _cuda_visible_uuid_map(config["authorized_gpus"]["uuids"])
        event("cuda_runtime_uuid_map", devices=visible_map)

        engine = llm.llm_engine
        collective_rpc = _require_collective_rpc(engine)
        stage = "vllm_worker_uuid_mapping"
        worker_rows = collective_rpc(_worker_device_identity, timeout=120)
        if not isinstance(worker_rows, list) or any(not isinstance(row, dict) for row in worker_rows):
            raise QualificationError(f"vLLM worker identity RPC returned unexpected data: {worker_rows!r}")
        compute_rows = _compute_app_snapshot()
        worker_map = validate_worker_mapping(
            worker_rows,
            visible_map,
            compute_rows,
            config["authorized_gpus"]["uuids"],
        )
        stage = "persist_worker_mapping"
        _write_json_fsync(root / "GPU_UUID_WORKER_MAP.json", worker_map, exclusive=True)
        event("vllm_worker_uuid_mapping_verified", worker_count=len(worker_rows), mapping=worker_map)

        # In vLLM 0.9.2 enforce_eager is nested under ModelConfig. Record the
        # observed configuration before comparing it with the frozen contract.
        stage = "effective_engine_config_postcheck"
        effective_config = _effective_engine_config(llm)
        event("vllm_engine_config_observed", effective_engine_config=effective_config)
        _assert_effective_engine_config(effective_config, config)
        event("vllm_engine_ready", effective_engine_config=effective_config)
    except BaseException as exc:
        failure_exc = exc
        failure_trace = traceback.format_exc()
        if stage in {"cuda_runtime_uuid_mapping", "vllm_worker_uuid_mapping"} and worker_map is None:
            failure_status = "MAPPING_UNVERIFIED"
        print(traceback.format_exc(), file=sys.stderr, flush=True)
    finally:
        if llm is not None:
            try:
                engine_core = getattr(getattr(llm, "llm_engine", None), "engine_core", None)
                shutdown = getattr(engine_core, "shutdown", None)
                if not callable(shutdown):
                    raise QualificationError("pinned vLLM EngineCore client has no shutdown method")
                shutdown()
                event("vllm_engine_shutdown", shutdown_method="llm.llm_engine.engine_core.shutdown")
            except BaseException as exc:
                cleanup_error = f"{type(exc).__name__}:{exc}"
                event("vllm_engine_shutdown_error", error=cleanup_error)
        if llm is not None:
            del llm
        try:
            import gc
            gc.collect()
        except Exception as exc:
            cleanup_error = cleanup_error or f"gc:{type(exc).__name__}:{exc}"
        if process_baseline is not None:
            remaining = _terminate_new_descendants(process_baseline)
        if remaining:
            cleanup_error = cleanup_error or f"qualification_child_processes_remain:{remaining}"

        if sampler_report["started"]:
            try:
                sampler_report = sampler.stop()
            except BaseException as exc:
                sampler_report = {
                    **sampler_report,
                    "sampling_errors": [*sampler_report["sampling_errors"], f"stop:{type(exc).__name__}:{exc}"],
                    "sampler_complete": False,
                }
                cleanup_error = cleanup_error or f"gpu_sampler_stop:{type(exc).__name__}:{exc}"

        try:
            post_gpu_snapshot = gpu_snapshot()
        except BaseException as exc:
            cleanup_error = cleanup_error or f"post_run_gpu_snapshot:{type(exc).__name__}:{exc}"

        worker_pids = {
            int(row["pid"])
            for row in (worker_map or {}).get("vllm_tensor_parallel_worker_map", [])
            if type(row.get("pid")) is int
        }
        task_process_rows = []
        foreign_gpu_rows = []
        if post_gpu_snapshot is not None:
            selected_uuids = set(config["authorized_gpus"]["uuids"])
            for row in post_gpu_snapshot["compute_processes"]:
                if row["gpu_uuid"] not in selected_uuids:
                    continue
                if row["pid"] == os.getpid() or row["pid"] in worker_pids:
                    task_process_rows.append(row)
                else:
                    foreign_gpu_rows.append(row)
        if foreign_gpu_rows:
            cleanup_error = cleanup_error or f"unexpected_gpu_processes_after_engine_shutdown:{foreign_gpu_rows}"

        if failure_exc is None and (
            cleanup_error is not None
            or not engine_ready
            or worker_map is None
            or worker_map.get("mapping_status") != "VERIFIED"
            or not sampler_report["sampler_complete"]
        ):
            failure_exc = QualificationError(
                "post-claim qualification did not satisfy engine, mapping, cleanup, and sampling contracts"
            )
            failure_trace = "".join(traceback.format_exception(failure_exc))
            failure_status = "GPU_RUNTIME_QUAL_FAILED_ONE_SHOT_CONSUMED"

        if failure_exc is not None:
            _persist_failure(
                root,
                failure_status,
                failure_exc,
                {
                    "stage": stage,
                    "engine_ready": engine_ready,
                    "effective_engine_config": effective_config,
                    "worker_map": worker_map,
                    "owned_child_survivors_after_cleanup": remaining,
                    "task_process_rows_at_receipt": task_process_rows,
                    "foreign_gpu_processes_after_shutdown": foreign_gpu_rows,
                    "post_run_gpu_snapshot": post_gpu_snapshot,
                    "gpu_memory_sampler": sampler_report,
                    "events": events,
                    "claim_sha256": claim_sha,
                    "traceback": failure_trace,
                },
            )

        status = (
            "GPU_RUNTIME_QUAL_PASS"
            if failure_exc is None and engine_ready and cleanup_error is None
            and worker_map is not None and worker_map.get("mapping_status") == "VERIFIED"
            and sampler_report["sampler_complete"]
            else failure_status
        )
        receipt = {
            "schema": "STEP3_GPU_RUNTIME_QUAL_MODEL_ENGINE_STARTUP_V1",
            "status": status,
            "run_id": config["run_id"],
            "claim_path": str(claim_path),
            "claim_sha256": claim_sha,
            "engine_ready": engine_ready,
            "model_path": config["model"]["path"],
            "model_weights_sha256": config["model"]["weights_sha256"],
            "effective_engine_config": effective_config,
            "worker_uuid_mapping": worker_map,
            "generation_calls": 0,
            "terminal_calls": 0,
            "verifier_calls": 0,
            "dev40_slots": 0,
            "gpu_memory_sampler": sampler_report,
            "cleanup_error": cleanup_error,
            "owned_child_processes_remaining": remaining,
            "task_process_rows_at_receipt": task_process_rows,
            "foreign_gpu_processes_after_shutdown": foreign_gpu_rows,
            "post_run_gpu_snapshot": post_gpu_snapshot,
            "failure_stage": stage if failure_exc is not None else None,
            "failure_type": type(failure_exc).__name__ if failure_exc is not None else None,
            "failure": str(failure_exc) if failure_exc is not None else None,
            "failure_traceback": failure_trace,
            "events": events,
            "finished_at_unix": time.time(),
        }
        try:
            _write_json_fsync(root / "MODEL_ENGINE_STARTUP_RECEIPT.json", receipt, exclusive=True)
        except Exception as write_exc:
            print(f"STARTUP_RECEIPT_WRITE_ERROR {type(write_exc).__name__}: {write_exc}", file=sys.stderr, flush=True)
            status = "GPU_RUNTIME_QUAL_FAILED_ONE_SHOT_CONSUMED"
        print(f"FINAL_STATUS {status}", flush=True)
        for handler, previous_stream in prior_streams:
            try:
                handler.setStream(previous_stream)
            except Exception:
                pass
        sys.stdout, sys.stderr = original_stdout, original_stderr
        if log_handle is not None:
            try:
                log_handle.flush()
                os.fsync(log_handle.fileno())
            finally:
                log_handle.close()

    return 0 if status == "GPU_RUNTIME_QUAL_PASS" else 3


def cpu_check(config_path: Path, expected_commit: str, expected_config_sha: str) -> dict[str, Any]:
    raw = config_path.read_bytes()
    config_sha = sha256_bytes(raw)
    if config_sha != expected_config_sha:
        raise QualificationError("config SHA256 differs from expected value")
    config = json.loads(raw)
    if not isinstance(config, dict):
        raise QualificationError("config root must be an object")
    validate_config(config)
    _check_no_existing_output(config)
    repo = verify_repo_identity(expected_commit, config["execution"]["branch"])
    core = validate_core_source(config)
    system = _check_server_owner_and_resources(config)
    live = gpu_snapshot()
    binding = resolve_cuda_device_binding(
        live["all_devices"],
        live["compute_processes"],
        config["authorized_gpus"]["host_indices"],
        config["authorized_gpus"]["uuids"],
        cuda_device_order=config["authorized_gpus"]["device_order"],
        require_idle=True,
    )
    set_runtime_environment(config, binding["cuda_visible_devices"])
    runtime = verify_runtime_import_contract(config, binding["cuda_visible_devices"])
    model_assets = verify_model_metadata_identity(config)
    _assert(not Path(config["run_root"]).exists(), "qualification run root exists")
    _assert(not Path(config["claim_path"]).exists(), "qualification Claim exists")
    return {
        "status": "GPU_QUAL_CPU_PRECLAIM_PASS",
        "run_id": config["run_id"],
        "execution": repo,
        "config_sha256": config_sha,
        "pinned_core": core,
        "host_resources": system,
        "gpu_snapshot": live,
        "gpu_binding_plan": binding,
        "runtime_import_contract": runtime,
        "model_asset_binding": model_assets,
        "full_model_hash": "NOT_RUN_IN_CPU_CHECK; run-once performs the single preclaim read",
        "claim_created": False,
        "cuda_initialized": False,
        "ray_initialized": False,
    }


def run_once(config_path: Path, expected_commit: str, expected_config_sha: str) -> int:
    raw = config_path.read_bytes()
    observed_config_sha = sha256_bytes(raw)
    config = json.loads(raw)
    if not isinstance(config, dict):
        raise QualificationError("config root must be an object")
    preclaim = _live_preclaim(
        config,
        expected_commit=expected_commit,
        expected_config_sha=expected_config_sha,
        observed_config_sha=observed_config_sha,
    )
    print(json.dumps(preclaim, indent=2, sort_keys=True, ensure_ascii=False), flush=True)
    try:
        return _run_engine_once(config, preclaim)
    except BaseException as exc:
        claim_path = Path(config["claim_path"])
        root = Path(config["run_root"])
        if claim_path.exists() or claim_path.is_symlink():
            print("GPU_RUNTIME_QUAL_FAILED_ONE_SHOT_CONSUMED", flush=True)
            if (root / "status").is_dir():
                _persist_failure(
                    root,
                    "GPU_RUNTIME_QUAL_FAILED_ONE_SHOT_CONSUMED",
                    exc,
                    {"stage": "post_claim_runner_setup", "traceback": traceback.format_exc()},
                )
            traceback.print_exc()
            return 3
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--cpu-check", action="store_true")
    mode.add_argument("--run-once", action="store_true")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--expected-config-sha", required=True)
    args = parser.parse_args()
    try:
        if args.cpu_check:
            result = cpu_check(args.config, args.expected_commit, args.expected_config_sha)
            print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False), flush=True)
            return 0
        return run_once(args.config, args.expected_commit, args.expected_config_sha)
    except BaseException as exc:
        status = "GPU_QUAL_PRECLAIM_NO_GO"
        print(status, flush=True)
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        traceback.print_exc()
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
