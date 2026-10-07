"""Protocol194's exact execution-only Qwen3 FSDP wrap topology."""

from __future__ import annotations

from functools import partial
from typing import Any, Callable


EXPECTED_QWEN3_LAYERS = 36
EXPECTED_WRAP_CLASS_NAMES = frozenset({"Qwen3Attention", "Qwen3MLP"})


def qwen3_attention_mlp_classes(model: Any) -> frozenset[type]:
    """Return the pinned Qwen3 attention/MLP classes after strict tree checks."""

    core = getattr(model, "model", None)
    layers = getattr(core, "layers", None)
    if layers is None or len(layers) != EXPECTED_QWEN3_LAYERS:
        observed = None if layers is None else len(layers)
        raise ValueError(
            f"expected {EXPECTED_QWEN3_LAYERS} Qwen3 decoder layers, observed {observed}"
        )

    observed_classes: set[type] = set()
    for index, layer in enumerate(layers):
        attention = getattr(layer, "self_attn", None)
        mlp = getattr(layer, "mlp", None)
        if attention is None or mlp is None:
            raise ValueError(f"decoder layer {index} lacks self_attn or mlp")
        observed_classes.update((type(attention), type(mlp)))

    names = frozenset(cls.__name__ for cls in observed_classes)
    if names != EXPECTED_WRAP_CLASS_NAMES or len(observed_classes) != 2:
        raise ValueError(
            "unexpected Qwen3 wrap classes: "
            f"expected={sorted(EXPECTED_WRAP_CLASS_NAMES)} observed={sorted(names)}"
        )
    return frozenset(observed_classes)


def qwen3_attention_mlp_auto_wrap_policy(
    model: Any,
    transformer_auto_wrap_policy: Callable[..., Any] | None = None,
) -> Callable[..., Any]:
    """Build the exact FSDP policy used by both Gate E and Protocol194 training."""

    if transformer_auto_wrap_policy is None:
        from torch.distributed.fsdp.wrap import transformer_auto_wrap_policy

    classes = qwen3_attention_mlp_classes(model)
    return partial(
        transformer_auto_wrap_policy,
        transformer_layer_cls=set(classes),
    )


def wrap_qwen3_for_protocol194_fsdp(model: Any, *, device_id: Any) -> Any:
    """Apply Protocol193 numerical settings with Protocol194's smaller units."""

    from torch import bfloat16
    from torch.distributed.fsdp import (
        CPUOffload,
        FullyShardedDataParallel as FSDP,
        MixedPrecision,
        ShardingStrategy,
    )

    auto_wrap = qwen3_attention_mlp_auto_wrap_policy(model)
    return FSDP(
        model,
        auto_wrap_policy=auto_wrap,
        sharding_strategy=ShardingStrategy.FULL_SHARD,
        cpu_offload=CPUOffload(offload_params=True),
        mixed_precision=MixedPrecision(
            param_dtype=bfloat16,
            reduce_dtype=bfloat16,
            buffer_dtype=bfloat16,
            keep_low_precision_grads=False,
        ),
        device_id=device_id,
        use_orig_params=True,
        limit_all_gathers=True,
    )


def wrap_qwen3_for_protocol196_fsdp(model: Any, *, device_id: Any) -> Any:
    """Protocol196 namespace alias for the unchanged qualified FSDP topology."""

    return wrap_qwen3_for_protocol194_fsdp(model, device_id=device_id)
