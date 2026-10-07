"""Shared exact Qwen3-8B load/configuration path for Protocol194 gates and run."""

from __future__ import annotations

import hashlib
import inspect
from pathlib import Path
from typing import Any

from .r3_fsdp_wrap import (
    qwen3_attention_mlp_classes,
    wrap_qwen3_for_protocol194_fsdp,
    wrap_qwen3_for_protocol196_fsdp,
)

EXPECTED_QWEN3_RMSNORM_SOURCE_SHA256 = (
    "c65e07bf21e00faee9b53d8599b5bfd4608174597320f359e0aa714e80ff51ff"
)


def install_compiled_qwen3_rmsnorm(torch_module: Any) -> tuple[type, Any, Any, str]:
    """Install the already-qualified compiled RMSNorm implementation."""

    from transformers.models.qwen3.modeling_qwen3 import Qwen3RMSNorm

    source_path = Path(inspect.getsourcefile(Qwen3RMSNorm) or "")
    if not source_path.is_file():
        raise RuntimeError("pinned Qwen3 RMSNorm source file is missing")
    digest = hashlib.sha256(source_path.read_bytes()).hexdigest()
    if digest != EXPECTED_QWEN3_RMSNORM_SOURCE_SHA256:
        raise RuntimeError(f"pinned Qwen3 RMSNorm source hash mismatch: {digest}")
    original = Qwen3RMSNorm.forward
    compiled = torch_module.compile(original, fullgraph=True, dynamic=True)
    Qwen3RMSNorm.forward = compiled
    return Qwen3RMSNorm, original, compiled, digest


def load_qwen3_for_protocol194(
    auto_model_class: Any,
    model_path: str | Path,
    *,
    torch_module: Any,
) -> Any:
    """Load frozen Qwen3-8B weights and apply the unchanged training setup.

    This helper intentionally stops before any forward, optimizer, generation,
    tokenizer, or dataset operation. Both the load-only Gate E and training
    child use this same source path.
    """

    model = auto_model_class.from_pretrained(
        str(model_path),
        local_files_only=True,
        trust_remote_code=False,
        torch_dtype=torch_module.float32,
        low_cpu_mem_usage=True,
        use_safetensors=True,
        attn_implementation="flash_attention_2",
    )
    if getattr(model.config, "model_type", None) != "qwen3":
        raise RuntimeError("Protocol194 requires the frozen Qwen3 model type")
    if int(getattr(model.config, "num_hidden_layers", -1)) != 36:
        raise RuntimeError("Protocol194 requires the frozen 36-layer Qwen3-8B architecture")
    parameters = list(model.parameters())
    if not parameters:
        raise RuntimeError("Protocol194 model load returned no parameters")
    if any(parameter.dtype != torch_module.float32 for parameter in parameters):
        raise RuntimeError("Qwen3-8B source parameters are not resident in FP32 before FSDP")
    if any(not parameter.requires_grad for parameter in parameters):
        raise RuntimeError("R3 full-parameter SFT found a frozen model parameter")
    model.config.use_cache = False
    model.gradient_checkpointing_enable(
        gradient_checkpointing_kwargs={"use_reentrant": False}
    )
    return model


def load_and_wrap_qwen3_for_protocol194(
    auto_model_class: Any,
    model_path: str | Path,
    *,
    torch_module: Any,
    device_id: Any,
) -> tuple[Any, dict[str, Any]]:
    """Use the single qualified load+FSDP path shared by Gate E and training."""

    model = load_qwen3_for_protocol194(
        auto_model_class,
        model_path,
        torch_module=torch_module,
    )
    wrap_classes = qwen3_attention_mlp_classes(model)
    attention_count = sum(
        1 for layer in model.model.layers if type(layer.self_attn) in wrap_classes
    )
    mlp_count = sum(1 for layer in model.model.layers if type(layer.mlp) in wrap_classes)
    fsdp_model = wrap_qwen3_for_protocol194_fsdp(model, device_id=device_id)
    inventory = {
        "qwen3_decoder_layers": 36,
        "qwen3_attention_units": attention_count,
        "qwen3_mlp_units": mlp_count,
        "wrap_class_names": sorted(cls.__name__ for cls in wrap_classes),
    }
    del model
    if inventory["qwen3_attention_units"] != 36 or inventory["qwen3_mlp_units"] != 36:
        raise RuntimeError(f"Protocol194 FSDP wrap inventory mismatch: {inventory}")
    return fsdp_model, inventory


def load_qwen3_for_protocol196(
    auto_model_class: Any,
    model_path: str | Path,
    *,
    torch_module: Any,
) -> Any:
    """Protocol196 namespace alias for the unchanged, qualified Qwen3 loader."""

    return load_qwen3_for_protocol194(
        auto_model_class,
        model_path,
        torch_module=torch_module,
    )


def load_and_wrap_qwen3_for_protocol196(
    auto_model_class: Any,
    model_path: str | Path,
    *,
    torch_module: Any,
    device_id: Any,
) -> tuple[Any, dict[str, Any]]:
    """Use Protocol196 names while preserving the exact qualified model path."""

    model = load_qwen3_for_protocol196(
        auto_model_class,
        model_path,
        torch_module=torch_module,
    )
    wrap_classes = qwen3_attention_mlp_classes(model)
    attention_count = sum(
        1 for layer in model.model.layers if type(layer.self_attn) in wrap_classes
    )
    mlp_count = sum(1 for layer in model.model.layers if type(layer.mlp) in wrap_classes)
    fsdp_model = wrap_qwen3_for_protocol196_fsdp(model, device_id=device_id)
    inventory = {
        "qwen3_decoder_layers": 36,
        "qwen3_attention_units": attention_count,
        "qwen3_mlp_units": mlp_count,
        "wrap_class_names": sorted(cls.__name__ for cls in wrap_classes),
    }
    del model
    if inventory["qwen3_attention_units"] != 36 or inventory["qwen3_mlp_units"] != 36:
        raise RuntimeError(f"Protocol196 FSDP wrap inventory mismatch: {inventory}")
    return fsdp_model, inventory
