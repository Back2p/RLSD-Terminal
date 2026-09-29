#!/usr/bin/env python3
"""Protocol 162's single U5 vLLM load-only smoke; never generates tokens."""

from __future__ import annotations

import argparse
import gc
import hashlib
import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


MIN_FREE_BYTES = 1_100_000_000_000
EXPECTED_A_B_FILES = {
    "original_export_file_hashes_u5.json": "2b27fdf0eec15c42a4cf11cb1edcba8e2528da56249af05fd0718dbde0521ffb",
    "compat_export_file_hashes_u5.json": "f8478b52cdc3c823faef2ea53fb2ac380c561d4b62cd9e08765e9ad1651c059c",
    "metadata_only_diff_u5.json": "495d722ff7c46628faa985b9d0b57d20a51841edd2823024df94154e8cd4cc42",
    "model_free_preflight_u5.json": "113e4772aa482c3fef7546de7394041efaf666c0154bb4454f49e622e6e45073",
}
FROZEN_HASHES = {
    "manifests/task03_eval_manifest.json": "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864",
    "configs/task03_eval_contract.json": "c7bb986651fcc118357481a7efbf83921032da7cc216931ba57aad70d7addc9d",
    "configs/task03_resolved.json": "2a2b777056df69a0763490f51dd14803de30b6620d666d6b6679e167bf2bf7d3",
}
OLD_ARCH = "FSDPQwen3ForCausalLM"
NEW_ARCH = "Qwen3ForCausalLM"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def file_inventory(root: Path) -> list[dict[str, Any]]:
    result = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise RuntimeError(f"symlink found in compatibility export: {path}")
        if path.is_file():
            result.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "size_bytes": path.stat().st_size,
                    "sha256": sha256_file(path),
                }
            )
        elif not path.is_dir():
            raise RuntimeError(f"non-regular export entry: {path}")
    return result


def write_json_exclusive(path: Path, value: dict[str, Any]) -> None:
    payload = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    dir_fd = os.open(str(path.parent), os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def gpu_snapshot() -> list[int]:
    completed = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=memory.used",
            "--format=csv,noheader,nounits",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    values = [int(line.strip()) for line in completed.stdout.splitlines() if line.strip()]
    if len(values) != 8:
        raise RuntimeError(f"expected 8 GPUs, found {len(values)}: {values}")
    return values


def validate_prerequisites(task_root: Path, source: Path, compat: Path, evidence: Path) -> dict[str, Any]:
    expected_records = {}
    for name, expected_sha in EXPECTED_A_B_FILES.items():
        path = evidence / name
        actual_sha = sha256_file(path)
        if actual_sha != expected_sha:
            raise RuntimeError(f"Gate A/B reverse-verified evidence hash mismatch: {name} {actual_sha}")
        expected_records[name] = actual_sha

    diff = json.loads((evidence / "metadata_only_diff_u5.json").read_text())
    preflight = json.loads((evidence / "model_free_preflight_u5.json").read_text())
    if diff.get("status") != "TASK03_U5_COMPAT_COPY_METADATA_ONLY_PASS":
        raise RuntimeError("Gate A evidence is not PASS")
    if preflight.get("status") != "TASK03_U5_COMPAT_MODEL_FREE_PASS":
        raise RuntimeError("Gate B evidence is not PASS")
    if preflight.get("model_instantiated") is not False or preflight.get("generation_requests") != 0:
        raise RuntimeError("model-free preflight counters are not clean")
    if preflight.get("state_dict_keys_equal_to_base_qwen3") is not True:
        raise RuntimeError("model-free preflight did not certify Qwen3 state-dict compatibility")
    if len(preflight.get("referenced_shards", [])) != 7:
        raise RuntimeError("model-free preflight did not certify all seven weight shards")
    if diff.get("compat_architectures") != [NEW_ARCH] or diff.get("source_architectures") != [OLD_ARCH]:
        raise RuntimeError("architecture metadata differs from Protocol 162")
    if diff.get("all_non_config_file_hashes_equal") is not True:
        raise RuntimeError("non-config export bytes were not proven identical")

    frozen_actual = {}
    for relative_path, expected_sha in FROZEN_HASHES.items():
        actual_sha = sha256_file(task_root / relative_path)
        if actual_sha != expected_sha:
            raise RuntimeError(f"frozen Protocol 159 hash mismatch: {relative_path} {actual_sha}")
        frozen_actual[relative_path] = actual_sha

    source_config = json.loads((source / "config.json").read_text())
    compat_config = json.loads((compat / "config.json").read_text())
    if source_config.get("architectures") != [OLD_ARCH] or source_config.get("model_type") != "qwen3":
        raise RuntimeError("original U5 export metadata changed")
    if compat_config.get("architectures") != [NEW_ARCH] or compat_config.get("model_type") != "qwen3":
        raise RuntimeError("compatibility-copy metadata changed")
    source_config.pop("architectures", None)
    compat_config.pop("architectures", None)
    if source_config != compat_config:
        raise RuntimeError("compatibility config differs beyond architectures")
    source_config_bytes = (source / "config.json").read_bytes()
    old_token = json.dumps(OLD_ARCH).encode()
    new_token = json.dumps(NEW_ARCH).encode()
    if source_config_bytes.count(old_token) != 1:
        raise RuntimeError("original architecture token is not unique in config bytes")
    if source_config_bytes.replace(old_token, new_token, 1) != (compat / "config.json").read_bytes():
        raise RuntimeError("compatibility config byte diff exceeds the architecture substitution")

    source_hashes = json.loads((evidence / "original_export_file_hashes_u5.json").read_text())
    compat_hashes = json.loads((evidence / "compat_export_file_hashes_u5.json").read_text())
    if source_hashes.get("files") is None or compat_hashes.get("files") is None:
        raise RuntimeError("Gate A file hash inventories are missing")
    if file_inventory(source) != source_hashes["files"]:
        raise RuntimeError("original export changed after Gate A")
    if file_inventory(compat) != compat_hashes["files"]:
        raise RuntimeError("compatibility export changed after Gate A")
    source_by_path = {item["path"]: item for item in source_hashes["files"]}
    compat_by_path = {item["path"]: item for item in compat_hashes["files"]}
    if source_by_path.keys() != compat_by_path.keys():
        raise RuntimeError("source and compatibility file inventories differ")
    if any(
        source_by_path[path]["sha256"] != compat_by_path[path]["sha256"]
        for path in source_by_path
        if path != "config.json"
    ):
        raise RuntimeError("non-config file hashes are no longer identical")
    index = json.loads((compat / "model.safetensors.index.json").read_text())
    shard_names = sorted(set(index.get("weight_map", {}).values()))
    if len(shard_names) != 7:
        raise RuntimeError(f"expected seven referenced safetensors shards, found {len(shard_names)}")
    if any(not (compat / shard).is_file() for shard in shard_names):
        raise RuntimeError("compatibility index references a missing shard")

    free_bytes = shutil.disk_usage("/mnt/data").free
    if free_bytes < MIN_FREE_BYTES:
        raise RuntimeError(f"1.1 TB disk guard failed: {free_bytes}")
    gpu_used = gpu_snapshot()
    if any(gpu_used):
        raise RuntimeError(f"GPU is not idle before load-only smoke: {gpu_used}")

    return {
        "a_b_evidence_sha256": expected_records,
        "frozen_hashes": frozen_actual,
        "disk_free_bytes_before": free_bytes,
        "gpu_memory_used_mib_before": gpu_used,
        "source_config_sha256": sha256_file(source / "config.json"),
        "compat_config_sha256": sha256_file(compat / "config.json"),
        "compat_index_sha256": sha256_file(compat / "model.safetensors.index.json"),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--compat", type=Path, required=True)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    args = parser.parse_args()

    task_root = args.task_root.resolve(strict=True)
    source = args.source.resolve(strict=True)
    compat = args.compat.resolve(strict=True)
    evidence = args.evidence_dir.resolve(strict=True)
    started_path = evidence / "vllm_loadability_u5_started.json"
    result_path = evidence / "vllm_loadability_u5.json"
    if started_path.exists() or result_path.exists():
        raise RuntimeError("Protocol 162 Gate C was already started; no retry is permitted")
    record: dict[str, Any] = {
        "protocol": 162,
        "checkpoint_update": 5,
        "scope": "pinned_vllm_load_only_no_generation",
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "model_path": str(compat),
        "runner_log": str(evidence / "vllm_loadability_u5.runner.log"),
        "model_initialized": False,
        "source_export": str(source),
        "runtime_python": sys.executable,
        "model_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
        "generate_called": False,
    }
    prereq = validate_prerequisites(task_root, source, compat, evidence)
    record.update(prereq)
    write_json_exclusive(started_path, record)

    llm = None
    shutdown_complete = False
    status = "TASK03_U5_VLLM_LOADABILITY_FAIL"
    error: dict[str, Any] | None = None
    started = time.monotonic()
    try:
        os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
        os.environ["PYTHONUNBUFFERED"] = "1"
        record["pytorch_cuda_alloc_conf"] = os.environ["PYTORCH_CUDA_ALLOC_CONF"]
        record["engine_args"] = {
            "tensor_parallel_size": 4,
            "dtype": "bfloat16",
            "max_model_len": 36_608,
            "gpu_memory_utilization": 0.4,
            "max_num_seqs": 4,
            "max_num_batched_tokens": 4096,
            "enable_chunked_prefill": True,
            "enable_prefix_caching": False,
            "enforce_eager": True,
            "trust_remote_code": False,
        }
        transformers_version = importlib.metadata.version("transformers")
        vllm_version = importlib.metadata.version("vllm")
        record["transformers_version"] = transformers_version
        record["vllm_version"] = vllm_version
        if transformers_version != "4.53.0" or vllm_version != "0.9.2":
            raise RuntimeError(
                f"pinned runtime mismatch: transformers={transformers_version}, vllm={vllm_version}"
            )

        from vllm import LLM

        llm = LLM(
            model=str(compat),
            tensor_parallel_size=4,
            dtype="bfloat16",
            max_model_len=36_608,
            gpu_memory_utilization=0.4,
            max_num_seqs=4,
            max_num_batched_tokens=4096,
            enable_chunked_prefill=True,
            enable_prefix_caching=False,
            enforce_eager=True,
            trust_remote_code=False,
        )
        record["model_initialized"] = True
        engine = getattr(llm, "llm_engine", None)
        core = getattr(engine, "engine_core", None)
        shutdown = getattr(core, "shutdown", None)
        if not callable(shutdown):
            raise RuntimeError("pinned vLLM engine exposes no verified clean-shutdown method")
        shutdown()
        shutdown_complete = True
        llm = None
        gc.collect()

        deadline = time.monotonic() + 120
        gpu_after = gpu_snapshot()
        while any(gpu_after) and time.monotonic() < deadline:
            time.sleep(5)
            gpu_after = gpu_snapshot()
        record["gpu_memory_used_mib_after"] = gpu_after
        record["disk_free_bytes_after"] = shutil.disk_usage("/mnt/data").free
        if any(gpu_after):
            raise RuntimeError(f"GPU allocations remain after vLLM shutdown: {gpu_after}")
        if record["disk_free_bytes_after"] < MIN_FREE_BYTES:
            raise RuntimeError(f"1.1 TB disk guard failed after smoke: {record['disk_free_bytes_after']}")
        status = "TASK03_U5_VLLM_LOADABILITY_PASS"
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()}
        if llm is not None and not shutdown_complete:
            try:
                engine = getattr(llm, "llm_engine", None)
                core = getattr(engine, "engine_core", None)
                shutdown = getattr(core, "shutdown", None)
                if callable(shutdown):
                    shutdown()
                    shutdown_complete = True
            except Exception as shutdown_exc:
                error["shutdown_error"] = f"{type(shutdown_exc).__name__}: {shutdown_exc}"
            llm = None
            gc.collect()
        record["gpu_memory_used_mib_after"] = gpu_snapshot()
        record["disk_free_bytes_after"] = shutil.disk_usage("/mnt/data").free

    record["status"] = status
    record["clean_shutdown"] = shutdown_complete
    record["elapsed_seconds"] = time.monotonic() - started
    record["exit_code"] = 0 if status == "TASK03_U5_VLLM_LOADABILITY_PASS" else 1
    if error is not None:
        record["error"] = error
    write_json_exclusive(result_path, record)
    return int(record["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
