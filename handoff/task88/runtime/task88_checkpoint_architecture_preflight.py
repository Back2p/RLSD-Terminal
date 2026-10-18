#!/usr/bin/env python3
"""CPU-only config/weight-index compatibility check; never reads tensor payloads."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import gc
import resource
import sys
import time


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arm", choices=("A", "B"), required=True)
    parser.add_argument("--model-root", type=Path, required=True)
    parser.add_argument("--expected-config-sha256", required=True)
    parser.add_argument("--expected-tree-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--load-weights", action="store_true",
                        help="CPU-only full HF weight load; no forward, CUDA, generation, or optimization")
    args = parser.parse_args()

    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_OFFLINE"] = "1"
    root = args.model_root.resolve(strict=True)
    config_path = root / "config.json"
    if sha256_file(config_path) != args.expected_config_sha256:
        raise SystemExit("model config SHA differs from Task88 frozen binding")

    import torch
    if torch.cuda.is_initialized():
        raise SystemExit("CUDA was already initialized; refusing CPU-only architecture gate")
    from accelerate import init_empty_weights
    from safetensors import safe_open
    from transformers import AutoConfig, AutoModelForCausalLM

    config = AutoConfig.from_pretrained(root, local_files_only=True, trust_remote_code=False)
    if config.model_type != "qwen3" or list(config.architectures or []) != ["Qwen3ForCausalLM"]:
        raise SystemExit(f"unexpected architecture metadata: {config.model_type}/{config.architectures}")
    with init_empty_weights(include_buffers=True):
        model = AutoModelForCausalLM.from_config(config)
    expected_class = type(model).__name__
    if expected_class != "Qwen3ForCausalLM":
        raise SystemExit(f"Transformers resolved unexpected class: {expected_class}")

    weight_files = sorted(root.glob("*.safetensors"))
    if not weight_files:
        raise SystemExit("no safetensors shards found")
    checkpoint_shapes: dict[str, tuple[int, ...]] = {}
    shard_sizes = {}
    for path in weight_files:
        shard_sizes[path.name] = path.stat().st_size
        with safe_open(str(path), framework="pt", device="cpu") as handle:
            for key in handle.keys():
                if key in checkpoint_shapes:
                    raise SystemExit(f"duplicate checkpoint tensor key: {key}")
                checkpoint_shapes[key] = tuple(handle.get_slice(key).get_shape())

    model_shapes = {name: tuple(value.shape) for name, value in model.state_dict().items()}
    missing = sorted(set(model_shapes) - set(checkpoint_shapes))
    unexpected = sorted(set(checkpoint_shapes) - set(model_shapes))
    shape_mismatch = sorted(
        (name, model_shapes[name], checkpoint_shapes[name])
        for name in set(model_shapes) & set(checkpoint_shapes)
        if model_shapes[name] != checkpoint_shapes[name]
    )
    tied_aliases: list[str] = []
    if bool(getattr(config, "tie_word_embeddings", False)):
        input_name = "model.embed_tokens.weight"
        output_name = "lm_head.weight"
        if output_name in missing and input_name in checkpoint_shapes and model_shapes.get(input_name) == model_shapes.get(output_name):
            missing.remove(output_name)
            tied_aliases.append(output_name)
    del model
    gc.collect()
    full_load_class = None
    full_load_parameter_count = None
    if args.load_weights:
        loaded = AutoModelForCausalLM.from_pretrained(
            root,
            local_files_only=True,
            trust_remote_code=False,
            torch_dtype=torch.float32,
            low_cpu_mem_usage=True,
            attn_implementation="eager",
        )
        full_load_class = type(loaded).__name__
        full_load_parameter_count = sum(parameter.numel() for parameter in loaded.parameters())
        if full_load_class != expected_class:
            raise SystemExit(f"full CPU HF load class {full_load_class} differs from config class {expected_class}")
        del loaded
        gc.collect()
    if torch.cuda.is_initialized():
        raise SystemExit("CUDA initialized during CPU-only architecture gate")
    status = "PASS" if not missing and not unexpected and not shape_mismatch else "BLOCKED"
    record = {
        "schema": "task88-cpu-checkpoint-architecture-preflight-v1",
        "status": status,
        "arm": args.arm,
        "model_root": str(root),
        "model_source_tree_sha256": args.expected_tree_sha256,
        "config_sha256": sha256_file(config_path),
        "python": sys.executable,
        "python_version": sys.version,
        "transformers_version": __import__("importlib.metadata", fromlist=["version"]).version("transformers"),
        "model_type": config.model_type,
        "architectures": list(config.architectures or []),
        "resolved_class": expected_class,
        "checkpoint_shards": shard_sizes,
        "checkpoint_tensor_count": len(checkpoint_shapes),
        "model_state_tensor_count": len(model_shapes),
        "missing_keys": missing,
        "tied_aliases_not_serialized": tied_aliases,
        "unexpected_keys": unexpected,
        "shape_mismatches": shape_mismatch,
        "full_cpu_hf_weight_load": args.load_weights,
        "full_cpu_hf_load_class": full_load_class,
        "full_cpu_hf_parameter_count": full_load_parameter_count,
        "max_rss_bytes": int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024,
        "tensor_payloads_read": bool(args.load_weights),
        "weights_materialized": bool(args.load_weights),
        "model_loads": int(args.load_weights),
        "forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "cuda_initialized": False,
        "created_unix": time.time(),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()
    fd = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    dfd = os.open(args.output.parent, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)
    print(json.dumps(record, sort_keys=True, indent=2))
    return 0 if status == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
