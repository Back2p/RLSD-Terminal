#!/usr/bin/env python3
"""Protocol 162 Gate E helper for the frozen TASK03 U10/U20 exports.

Creates only uniquely named evaluation copies and validates them without
instantiating a model. Original exports are read-only inputs.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import shutil
from pathlib import Path
from typing import Any


OLD_ARCH = "FSDPQwen3ForCausalLM"
NEW_ARCH = "Qwen3ForCausalLM"
MODEL_TYPE = "qwen3"
MIN_FREE_BYTES = 1_100_000_000_000
EXPECTED_SOURCE_CONFIG_SHA256 = "a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8"
EXPECTED_COMPAT_CONFIG_SHA256 = "ff45a577760154563362bc19316fb64261d4ff899d88a58f7cee8ca42bfaa393"
EXPECTED_U5_LOADABILITY_SHA256 = "4595c1b36a47e3474171b429d386f7542afca7881825473405cef134278c7451"
FROZEN_HASHES = {
    "manifests/task03_eval_manifest.json": "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864",
    "configs/task03_eval_contract.json": "c7bb986651fcc118357481a7efbf83921032da7cc216931ba57aad70d7addc9d",
    "configs/task03_resolved.json": "2a2b777056df69a0763490f51dd14803de30b6620d666d6b6679e167bf2bf7d3",
}
TRAINING_REL = Path("runs/task03_grpo_seed17_fullft_20updates/exports")
COMPAT_REL = Path("compat_recovery_162")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def tree_manifest(root: Path) -> list[dict[str, Any]]:
    root = root.resolve(strict=True)
    files: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise RuntimeError(f"symlink prohibited in export tree: {path}")
        if path.is_file():
            files.append({
                "path": path.relative_to(root).as_posix(),
                "size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            })
        elif not path.is_dir():
            raise RuntimeError(f"non-regular export entry: {path}")
    if not files:
        raise RuntimeError(f"empty export tree: {root}")
    return files


def write_json_exclusive(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    with path.open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def paths(task_root: Path, update: int) -> tuple[Path, Path, Path]:
    if update not in (10, 20):
        raise ValueError("Protocol 162 follow-up checkpoints are exactly U10 and U20")
    source = task_root / TRAINING_REL / f"global_step_{update}/policy"
    compat = task_root / COMPAT_REL / f"update_{update}_compat_export"
    evidence = task_root / COMPAT_REL / f"evidence_u{update}"
    return source, compat, evidence


def transform_config(source_bytes: bytes) -> bytes:
    source_cfg = json.loads(source_bytes)
    if source_cfg.get("architectures") != [OLD_ARCH] or source_cfg.get("model_type") != MODEL_TYPE:
        raise RuntimeError("checkpoint config does not match the frozen U5 architecture defect")
    old_token = json.dumps(OLD_ARCH, ensure_ascii=False).encode()
    new_token = json.dumps(NEW_ARCH, ensure_ascii=False).encode()
    if source_bytes.count(old_token) != 1:
        raise RuntimeError("architecture token must occur exactly once in config bytes")
    result = source_bytes.replace(old_token, new_token, 1)
    compat_cfg = json.loads(result)
    source_without_arch = dict(source_cfg)
    compat_without_arch = dict(compat_cfg)
    source_without_arch.pop("architectures", None)
    compat_without_arch.pop("architectures", None)
    if source_without_arch != compat_without_arch:
        raise RuntimeError("config semantic diff exceeds architectures")
    if compat_cfg.get("architectures") != [NEW_ARCH] or compat_cfg.get("model_type") != MODEL_TYPE:
        raise RuntimeError("transformed config is not canonical Qwen3")
    return result


def gate_a(task_root: Path, update: int) -> dict[str, Any]:
    task_root = task_root.resolve(strict=True)
    source, compat, evidence = paths(task_root, update)
    if compat.exists() or compat.is_symlink() or evidence.exists() or evidence.is_symlink():
        raise RuntimeError(f"U{update} compatibility target/evidence already exists; refusing overwrite")
    free_before = shutil.disk_usage(task_root).free
    if free_before < MIN_FREE_BYTES:
        raise RuntimeError(f"1.1 TB disk guard failed before copy: {free_before}")

    original_config = (source / "config.json").read_bytes()
    if sha256_bytes(original_config) != EXPECTED_SOURCE_CONFIG_SHA256:
        raise RuntimeError(f"U{update} source config hash differs from frozen U5/U10/U20 defect")
    source_files = tree_manifest(source)
    shutil.copytree(source, compat, copy_function=shutil.copy2, symlinks=False)
    copied_before = tree_manifest(compat)
    if source_files != copied_before:
        raise RuntimeError(f"U{update} fresh compatibility copy differs before metadata edit")

    config_path = compat / "config.json"
    if config_path.read_bytes() != original_config:
        raise RuntimeError(f"U{update} copied config differs before authorized edit")
    transformed = transform_config(original_config)
    with config_path.open("wb") as stream:
        stream.write(transformed)
        stream.flush()
        os.fsync(stream.fileno())

    compat_files = tree_manifest(compat)
    source_map = {row["path"]: row for row in source_files}
    compat_map = {row["path"]: row for row in compat_files}
    if source_map.keys() != compat_map.keys():
        raise RuntimeError(f"U{update} source/compat file inventories differ")
    non_config_equal = all(
        source_map[path]["sha256"] == compat_map[path]["sha256"]
        for path in source_map if path != "config.json"
    )
    if not non_config_equal:
        raise RuntimeError(f"U{update} non-config file changed")
    if (compat / "config.json").read_bytes() != transformed:
        raise RuntimeError(f"U{update} config diff exceeds architecture-only transform")
    if sha256_bytes(transformed) != EXPECTED_COMPAT_CONFIG_SHA256:
        raise RuntimeError(f"U{update} compatibility config does not equal the verified U5 transform")

    result = {
        "status": f"TASK03_U{update}_COMPAT_COPY_METADATA_ONLY_PASS",
        "protocol": 162,
        "checkpoint_update": update,
        "source_export": str(source),
        "compat_export": str(compat),
        "source_config_sha256": sha256_bytes(original_config),
        "compat_config_sha256": sha256_bytes(transformed),
        "source_architectures": [OLD_ARCH],
        "compat_architectures": [NEW_ARCH],
        "model_type_unchanged": True,
        "config_exact_byte_transform": "one JSON string replacement: FSDPQwen3ForCausalLM -> Qwen3ForCausalLM",
        "only_changed_file": "config.json",
        "all_non_config_file_hashes_equal": non_config_equal,
        "file_count": len(source_files),
        "source_bytes": sum(row["size_bytes"] for row in source_files),
        "source_files": source_files,
        "compat_files": compat_files,
        "free_bytes_before": free_before,
        "free_bytes_after": shutil.disk_usage(task_root).free,
    }
    if result["free_bytes_after"] < MIN_FREE_BYTES:
        raise RuntimeError(f"1.1 TB disk guard failed after U{update} copy: {result['free_bytes_after']}")
    write_json_exclusive(evidence / f"original_export_file_hashes_u{update}.json", {
        "checkpoint_update": update, "source_export": str(source), "files": source_files,
    })
    write_json_exclusive(evidence / f"compat_export_file_hashes_u{update}.json", {
        "checkpoint_update": update, "compat_export": str(compat), "files": compat_files,
    })
    write_json_exclusive(evidence / f"metadata_only_diff_u{update}.json", result)
    return result


def require_u5_pass(task_root: Path) -> None:
    evidence = task_root / COMPAT_REL
    load_path = evidence / "vllm_loadability_u5.json"
    summary_path = evidence / "endpoint_u5_summary.json"
    diff_path = evidence / "metadata_only_diff_u5.json"
    if sha256_file(load_path) != EXPECTED_U5_LOADABILITY_SHA256:
        raise RuntimeError("U5 vLLM loadability record hash mismatch")
    load = json.loads(load_path.read_text())
    summary = json.loads(summary_path.read_text())
    diff = json.loads(diff_path.read_text())
    if load.get("status") != "TASK03_U5_VLLM_LOADABILITY_PASS" or load.get("clean_shutdown") is not True:
        raise RuntimeError("U5 loadability Gate C is not PASS")
    if any(load.get(key) != 0 for key in ("generation_requests", "model_calls", "optimizer_updates", "critic_calls", "teacher_forwards")):
        raise RuntimeError("U5 loadability-only Gate C performed forbidden calls")
    if summary.get("status") != "TASK03_GRPO_UPDATE_5_EVAL_COMPLETE" or summary.get("completed_trajectories") != 40:
        raise RuntimeError("U5 full Gate D endpoint is not complete")
    if any(summary.get(key) != 0 for key in (
        "optimizer_updates", "critic_calls", "teacher_forwards",
        "blind_evaluation_trajectories", "formal_evaluation_trajectories",
        "terminal_bench_trajectories",
    )):
        raise RuntimeError("U5 endpoint result contains an out-of-scope counter")
    if diff.get("status") != "TASK03_U5_COMPAT_COPY_METADATA_ONLY_PASS":
        raise RuntimeError("U5 Gate A is not PASS")


def gate_b(task_root: Path, base_model: Path, update: int) -> dict[str, Any]:
    task_root = task_root.resolve(strict=True)
    base_model = base_model.resolve(strict=True)
    source, compat, evidence = paths(task_root, update)
    require_u5_pass(task_root)
    record: dict[str, Any] = {
        "protocol": 162,
        "checkpoint_update": update,
        "source_export": str(source),
        "compat_export": str(compat),
        "model_instantiated": False,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
    }
    source_files = tree_manifest(source)
    compat_files = tree_manifest(compat)
    if source_files == compat_files:
        raise RuntimeError("U checkpoint copy unexpectedly has no recorded architecture diff")
    source_map = {row["path"]: row for row in source_files}
    compat_map = {row["path"]: row for row in compat_files}
    if source_map.keys() != compat_map.keys():
        raise RuntimeError("source and compatibility inventories differ")
    if any(source_map[p]["sha256"] != compat_map[p]["sha256"] for p in source_map if p != "config.json"):
        raise RuntimeError("U checkpoint non-config hashes differ")
    original_bytes = (source / "config.json").read_bytes()
    compat_bytes = (compat / "config.json").read_bytes()
    if compat_bytes != transform_config(original_bytes):
        raise RuntimeError("U checkpoint config is not the exact authorized byte transformation")
    diff = json.loads((evidence / f"metadata_only_diff_u{update}.json").read_text())
    if diff.get("status") != f"TASK03_U{update}_COMPAT_COPY_METADATA_ONLY_PASS":
        raise RuntimeError("U checkpoint Gate A record is missing or not PASS")
    if diff.get("source_files") != source_files or diff.get("compat_files") != compat_files:
        raise RuntimeError("U checkpoint Gate A file manifests do not match current bytes")
    source_record = json.loads((evidence / f"original_export_file_hashes_u{update}.json").read_text())
    compat_record = json.loads((evidence / f"compat_export_file_hashes_u{update}.json").read_text())
    if source_record.get("files") != source_files or compat_record.get("files") != compat_files:
        raise RuntimeError("U checkpoint hash records do not match current export bytes")

    try:
        import transformers
        import vllm
        from transformers import AutoConfig, AutoTokenizer

        tv = importlib.metadata.version("transformers")
        vv = importlib.metadata.version("vllm")
        record["transformers_version"] = tv
        record["vllm_version"] = vv
        if tv != "4.53.0" or vv != "0.9.2":
            raise RuntimeError(f"pinned runtime mismatch: transformers={tv}, vllm={vv}")
        record["transformers_import"] = transformers.__version__
        record["vllm_import"] = getattr(vllm, "__version__", vv)
        config = AutoConfig.from_pretrained(str(compat), local_files_only=True, trust_remote_code=False)
        tokenizer = AutoTokenizer.from_pretrained(str(compat), local_files_only=True, trust_remote_code=False)
        if getattr(config, "architectures", None) != [NEW_ARCH] or getattr(config, "model_type", None) != MODEL_TYPE:
            raise RuntimeError("AutoConfig did not resolve canonical Qwen3 metadata")
        record["autoconfig_class"] = type(config).__name__
        record["tokenizer_class"] = type(tokenizer).__name__
        record["tokenizer_length"] = len(tokenizer)
        record["tokenizer_vocab_size"] = getattr(tokenizer, "vocab_size", None)

        export_index = json.loads((compat / "model.safetensors.index.json").read_text())
        base_index = json.loads((base_model / "model.safetensors.index.json").read_text())
        export_map, base_map = export_index.get("weight_map"), base_index.get("weight_map")
        if not isinstance(export_map, dict) or not isinstance(base_map, dict):
            raise RuntimeError("safetensors weight_map missing")
        if set(export_map) != set(base_map):
            raise RuntimeError("export state-dict key inventory differs from pristine Qwen3")
        shards = sorted(set(export_map.values()))
        if any(not (compat / shard).is_file() for shard in shards):
            raise RuntimeError("safetensors index references a missing shard")
        record["state_dict_key_count"] = len(export_map)
        record["state_dict_keys_equal_to_base_qwen3"] = True
        record["referenced_shards"] = shards
        record["compat_index_sha256"] = sha256_file(compat / "model.safetensors.index.json")
        record["base_index_sha256"] = sha256_file(base_model / "model.safetensors.index.json")
        record["frozen_hashes"] = {}
        for rel, expected in FROZEN_HASHES.items():
            actual = sha256_file(task_root / rel)
            record["frozen_hashes"][rel] = actual
            if actual != expected:
                raise RuntimeError(f"Protocol 159 frozen hash mismatch: {rel}")
        record["disk_free_bytes"] = shutil.disk_usage(task_root).free
        if record["disk_free_bytes"] < MIN_FREE_BYTES:
            raise RuntimeError(f"1.1 TB disk guard failed: {record['disk_free_bytes']}")
        record["status"] = f"TASK03_U{update}_COMPAT_MODEL_FREE_PASS"
    except Exception as exc:
        record["status"] = f"TASK03_U{update}_COMPAT_MODEL_FREE_FAIL"
        record["error_type"] = type(exc).__name__
        record["error"] = str(exc)
        write_json_exclusive(evidence / f"model_free_preflight_u{update}.json", record)
        raise
    write_json_exclusive(evidence / f"model_free_preflight_u{update}.json", record)
    return record


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("gate-a", "gate-b"))
    parser.add_argument("--checkpoint-update", type=int, choices=(10, 20), required=True)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--base-model", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "gate-a":
        result = gate_a(args.task_root, args.checkpoint_update)
    else:
        result = gate_b(args.task_root, args.base_model, args.checkpoint_update)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
