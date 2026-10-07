#!/usr/bin/env python3
"""Meta-device audit of Protocol196's exact Qwen3 FSDP wrap classes."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from terminal_rlsd.r3_fsdp_wrap import (  # noqa: E402
    qwen3_attention_mlp_auto_wrap_policy,
    qwen3_attention_mlp_classes,
)


MODEL_DIR = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
EXPECTED_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
BF16_BYTES_PER_PARAM = 2
MIB = 1024**2


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    import torch
    import transformers
    from transformers import AutoConfig, AutoModelForCausalLM
    from torch.distributed.fsdp.wrap import transformer_auto_wrap_policy

    if torch.cuda.is_initialized():
        raise RuntimeError("CUDA was initialized before the meta-only audit")
    config_path = MODEL_DIR / "config.json"
    config_sha = sha256_file(config_path)
    if config_sha != EXPECTED_CONFIG_SHA256:
        raise RuntimeError(f"frozen model config SHA mismatch: {config_sha}")

    config = AutoConfig.from_pretrained(
        str(MODEL_DIR), local_files_only=True, trust_remote_code=False
    )
    with torch.device("meta"):
        model = AutoModelForCausalLM.from_config(config, trust_remote_code=False)
    if torch.cuda.is_initialized():
        raise RuntimeError("CUDA initialized during meta model construction")
    if any(parameter.device.type != "meta" for parameter in model.parameters()):
        raise RuntimeError("meta model contains a non-meta parameter")

    classes = qwen3_attention_mlp_classes(model)
    policy = qwen3_attention_mlp_auto_wrap_policy(model, transformer_auto_wrap_policy)
    selected_types = set(policy.keywords["transformer_layer_cls"])
    if selected_types != set(classes):
        raise RuntimeError("audit selection differs from the shared training wrap policy")

    wrapped_modules = [module for module in model.modules() if type(module) in classes]
    class_counts: dict[str, int] = {}
    unit_rows: list[dict[str, object]] = []
    wrapped_parameter_ids: set[int] = set()
    for module_path, module in model.named_modules():
        if type(module) not in classes:
            continue
        name = type(module).__name__
        class_counts[name] = class_counts.get(name, 0) + 1
        parameters = list(module.parameters(recurse=True))
        parameter_ids = {id(parameter) for parameter in parameters}
        if wrapped_parameter_ids & parameter_ids:
            raise RuntimeError("selected wrapped parameter subtrees overlap")
        wrapped_parameter_ids.update(parameter_ids)
        numel = sum(parameter.numel() for parameter in parameters)
        unit_rows.append({
            "module_path": module_path,
            "class_name": name,
            "parameter_count": numel,
            "projected_bf16_bytes": numel * BF16_BYTES_PER_PARAM,
            "projected_bf16_mib": numel * BF16_BYTES_PER_PARAM / MIB,
        })

    named_parameters = list(model.named_parameters())
    total_parameter_ids = {id(parameter) for _, parameter in named_parameters}
    if not wrapped_parameter_ids <= total_parameter_ids:
        raise RuntimeError("wrap tree references parameters outside the model")
    root_rows = [
        (name, parameter)
        for name, parameter in named_parameters
        if id(parameter) not in wrapped_parameter_ids
    ]
    total_parameters = sum(parameter.numel() for _, parameter in named_parameters)
    root_parameters = sum(parameter.numel() for _, parameter in root_rows)
    largest_unit = max(unit_rows, key=lambda row: int(row["parameter_count"]))
    attention_units = [row for row in unit_rows if row["class_name"] == "Qwen3Attention"]
    mlp_units = [row for row in unit_rows if row["class_name"] == "Qwen3MLP"]
    if class_counts != {"Qwen3Attention": 36, "Qwen3MLP": 36}:
        raise RuntimeError(f"unexpected selected unit counts: {class_counts}")

    result = {
        "status": "R3_PROTOCOL196_QWEN3_META_WRAP_TREE_AUDIT_PASS",
        "source_sha256": {
            "audit_script": sha256_file(Path(__file__)),
            "fsdp_wrap_policy": sha256_file(ROOT / "src/terminal_rlsd/r3_fsdp_wrap.py"),
        },
        "host": socket.gethostname(),
        "python": platform.python_version(),
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "model_path": str(MODEL_DIR),
        "model_config_sha256": config_sha,
        "model_config": {
            "model_type": config.model_type,
            "hidden_size": config.hidden_size,
            "intermediate_size": config.intermediate_size,
            "num_hidden_layers": config.num_hidden_layers,
            "vocab_size": config.vocab_size,
            "num_attention_heads": config.num_attention_heads,
            "num_key_value_heads": config.num_key_value_heads,
        },
        "construction": "AutoModelForCausalLM.from_config inside torch.device(meta)",
        "checkpoint_weights_read": False,
        "cuda_initialized": torch.cuda.is_initialized(),
        "all_parameters_meta": all(parameter.device.type == "meta" for parameter in model.parameters()),
        "shared_wrap_policy_class_names": sorted(cls.__name__ for cls in selected_types),
        "selected_wrap_class_counts": class_counts,
        "total_parameter_count": total_parameters,
        "wrapped_parameter_count": sum(int(row["parameter_count"]) for row in unit_rows),
        "root_owned_parameter_count": root_parameters,
        "root_owned_bf16_bytes": root_parameters * BF16_BYTES_PER_PARAM,
        "root_owned_bf16_gib": root_parameters * BF16_BYTES_PER_PARAM / (1024**3),
        "root_owned_parameter_names": [name for name, _ in root_rows],
        "attention_unit_count": len(attention_units),
        "attention_unit_bf16_mib_min": min(float(row["projected_bf16_mib"]) for row in attention_units),
        "attention_unit_bf16_mib_max": max(float(row["projected_bf16_mib"]) for row in attention_units),
        "mlp_unit_count": len(mlp_units),
        "mlp_unit_bf16_mib_min": min(float(row["projected_bf16_mib"]) for row in mlp_units),
        "mlp_unit_bf16_mib_max": max(float(row["projected_bf16_mib"]) for row in mlp_units),
        "largest_gather_unit": largest_unit,
        "all_wrapped_units": unit_rows,
        "counters": {
            "weight_loads": 0,
            "model_forwards": 0,
            "generation_requests": 0,
            "optimizer_construction": 0,
            "optimizer_updates": 0,
            "endpoint_trajectories": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
        },
    }
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
