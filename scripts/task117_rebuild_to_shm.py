#!/usr/bin/env python3
"""Rebuild the Task117 post-hoc candidate into a fresh /dev/shm directory.

This deliberately reuses Task117's original CPU LoRA merge helper while
avoiding the consumed Task117 run root and its full-tree hashing gates.
"""
from __future__ import annotations

import gc
import importlib.util
import json
import os
from pathlib import Path
import sys


RECEIPT_PATH = Path(
    "/mnt/data/ywj/task117_posthoc_cpu_merge_20261021/status/"
    "TASK117_MERGE_RECEIPT.json"
)
ORIGINAL_RUNNER = Path(
    "/mnt/data/ywj/task117_source_20261021/handoff/task117/runtime/"
    "task117_posthoc_merge.py"
)
TARGET_ROOT = Path("/dev/shm/rlsd_task117_rebuild")
STAGING_ROOT = Path("/dev/shm/.rlsd_task117_rebuild.partial")
EXPECTED_M0_ROOT = Path(
    "/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/"
    "sft_candidate1_qwen3_8b_merged_seed17"
)
EXPECTED_ADAPTER_ROOT = Path(
    "/mnt/data/ywj/task115_sft_only_20261021/attempt_01/run/adapter"
)
M0_SHARDS = tuple(
    f"model-{index:05d}-of-00004.safetensors" for index in range(1, 5)
)


def emit(stage: str, **fields: object) -> None:
    print(json.dumps({"stage": stage, **fields}, sort_keys=True), flush=True)


def load_original_module():
    spec = importlib.util.spec_from_file_location(
        "task117_original_merge", ORIGINAL_RUNNER
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load original merge helper: {ORIGINAL_RUNNER}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main() -> int:
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    stage = "startup"
    try:
        if TARGET_ROOT.exists() or TARGET_ROOT.is_symlink():
            raise FileExistsError(f"refusing to overwrite {TARGET_ROOT}")
        if STAGING_ROOT.exists() or STAGING_ROOT.is_symlink():
            raise FileExistsError(f"refusing to overwrite {STAGING_ROOT}")
        if not RECEIPT_PATH.is_file() or not ORIGINAL_RUNNER.is_file():
            raise FileNotFoundError("Task117 receipt or original merge implementation is missing")

        receipt = json.loads(RECEIPT_PATH.read_text(encoding="utf-8"))
        m0_root = Path(receipt["m0_root"]).resolve(strict=True)
        adapter_root = Path(receipt["adapter_root"]).resolve(strict=True)
        if m0_root != EXPECTED_M0_ROOT or adapter_root != EXPECTED_ADAPTER_ROOT:
            raise RuntimeError("Task117 receipt points to unexpected source paths")
        for name in M0_SHARDS:
            if not (m0_root / name).is_file():
                raise FileNotFoundError(f"missing M0 shard: {m0_root / name}")
        if not (m0_root / "config.json").is_file():
            raise FileNotFoundError("M0 config.json is missing")
        if not (m0_root / "model.safetensors.index.json").is_file():
            raise FileNotFoundError("M0 safetensors index is missing")
        if not (adapter_root / "adapter_model.safetensors").is_file():
            raise FileNotFoundError("Task115 adapter weights are missing")
        if not (adapter_root / "adapter_config.json").is_file():
            raise FileNotFoundError("Task115 adapter config is missing")

        STAGING_ROOT.mkdir(mode=0o700)
        original = load_original_module()
        import torch
        from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer

        torch.backends.cuda.matmul.allow_tf32 = False
        stage = "load_m0"
        emit(stage, model_path=str(m0_root))
        model = AutoModelForCausalLM.from_pretrained(
            str(m0_root),
            local_files_only=True,
            trust_remote_code=False,
            torch_dtype=torch.bfloat16,
            low_cpu_mem_usage=True,
            device_map={"": "cpu"},
        )
        if torch.cuda.is_initialized() or torch.cuda.is_available():
            raise RuntimeError("CUDA became available during CPU-only merge")
        config = AutoConfig.from_pretrained(
            str(m0_root), local_files_only=True, trust_remote_code=False
        )
        if config.model_type != "qwen3" or config.num_hidden_layers != 36:
            raise RuntimeError("M0 architecture differs from the Task117 Qwen3-8B contract")

        stage = "merge_adapter"
        emit(stage, adapter_path=str(adapter_root))
        merged, delta = original.merge_loaded_model_cpu(model, adapter_root)
        emit("merge_complete", **delta)

        stage = "save_model_and_tokenizer"
        tokenizer = AutoTokenizer.from_pretrained(
            str(adapter_root), local_files_only=True,
            trust_remote_code=False, use_fast=True,
        )
        original._check_tokenizer_compatibility(tokenizer, m0_root)
        merged.save_pretrained(
            str(STAGING_ROOT), safe_serialization=True, max_shard_size="5GB"
        )
        tokenizer.save_pretrained(STAGING_ROOT)
        del model, merged, tokenizer
        gc.collect()

        stage = "validate_index_and_reload"
        index_path = STAGING_ROOT / "model.safetensors.index.json"
        index = json.loads(index_path.read_text(encoding="utf-8"))
        shard_names = sorted(set(index["weight_map"].values()))
        if not shard_names:
            raise RuntimeError("saved model index has no weight shards")
        for name in shard_names:
            shard = (STAGING_ROOT / name).resolve(strict=True)
            if STAGING_ROOT.resolve() not in shard.parents or not shard.is_file():
                raise RuntimeError(f"invalid saved shard reference: {name}")
        for name in ("config.json", "tokenizer.json", "tokenizer_config.json"):
            if not (STAGING_ROOT / name).is_file():
                raise FileNotFoundError(f"saved model is missing {name}")
        saved_config = AutoConfig.from_pretrained(
            str(STAGING_ROOT), local_files_only=True, trust_remote_code=False
        )
        if saved_config.model_type != "qwen3" or saved_config.num_hidden_layers != 36:
            raise RuntimeError("saved model config failed the Qwen3-8B check")
        emit("reload_start", shard_count=len(shard_names))
        reloaded = AutoModelForCausalLM.from_pretrained(
            str(STAGING_ROOT),
            local_files_only=True,
            trust_remote_code=False,
            torch_dtype=torch.bfloat16,
            low_cpu_mem_usage=True,
            device_map={"": "cpu"},
        )
        reloaded_tokenizer = AutoTokenizer.from_pretrained(
            str(STAGING_ROOT), local_files_only=True,
            trust_remote_code=False, use_fast=True,
        )
        original._check_tokenizer_compatibility(reloaded_tokenizer, m0_root)
        del reloaded, reloaded_tokenizer
        gc.collect()
        if torch.cuda.is_initialized() or torch.cuda.is_available():
            raise RuntimeError("CUDA became available during CPU reload validation")

        stage = "publish"
        STAGING_ROOT.rename(TARGET_ROOT)
        total_bytes = sum(
            path.stat().st_size for path in TARGET_ROOT.rglob("*") if path.is_file()
        )
        emit(
            "REBUILD_SUCCEEDED",
            output_path=str(TARGET_ROOT),
            total_bytes=total_bytes,
            shard_count=len(shard_names),
            shards=shard_names,
            source_task117_status=receipt.get("status"),
            historical_output_sha256=receipt.get("merged_tree_sha256"),
            byte_identical_to_historical_output="NOT_CLAIMED",
            forward_calls=0,
            generation_calls=0,
            gpu_used=False,
        )
        return 0
    except BaseException as exc:
        emit(
            "REBUILD_FAILED",
            failed_stage=stage,
            exception_type=type(exc).__name__,
            error=str(exc),
            partial_path=str(STAGING_ROOT) if STAGING_ROOT.exists() else None,
            retry="NOT_ALLOWED",
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
