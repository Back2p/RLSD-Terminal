from __future__ import annotations

import unittest
from unittest.mock import patch

from terminal_rlsd.r3_model_loading import (
    load_and_wrap_qwen3_for_protocol194,
    load_qwen3_for_protocol194,
)


class FakeParameter:
    def __init__(self, dtype="float32", requires_grad=True):
        self.dtype = dtype
        self.requires_grad = requires_grad


class Qwen3Attention:
    pass


class Qwen3MLP:
    pass


class FakeModel:
    def __init__(self):
        self.config = type("Config", (), {"model_type": "qwen3", "num_hidden_layers": 36, "use_cache": True})()
        self.model = type(
            "Core",
            (),
            {
                "layers": [
                    type(
                        "Layer",
                        (),
                        {
                            "self_attn": Qwen3Attention(),
                            "mlp": Qwen3MLP(),
                        },
                    )()
                    for _ in range(36)
                ]
            },
        )()
        self.gradient_checkpointing_kwargs = None
        self._parameters = [FakeParameter()]

    def parameters(self):
        return iter(self._parameters)

    def gradient_checkpointing_enable(self, *, gradient_checkpointing_kwargs):
        self.gradient_checkpointing_kwargs = gradient_checkpointing_kwargs


class FakeAutoModel:
    calls = []
    model = None

    @classmethod
    def from_pretrained(cls, path, **kwargs):
        cls.calls.append((path, kwargs))
        cls.model = FakeModel()
        return cls.model


class FakeTorch:
    float32 = "float32"


class Protocol194ModelLoadingTests(unittest.TestCase):
    def setUp(self):
        FakeAutoModel.calls = []
        FakeAutoModel.model = None

    def test_exact_model_load_kwargs_and_training_configuration(self):
        model = load_qwen3_for_protocol194(
            FakeAutoModel, "/frozen/Qwen3-8B", torch_module=FakeTorch
        )
        path, kwargs = FakeAutoModel.calls[0]
        self.assertEqual(path, "/frozen/Qwen3-8B")
        self.assertEqual(
            kwargs,
            {
                "local_files_only": True,
                "trust_remote_code": False,
                "torch_dtype": "float32",
                "low_cpu_mem_usage": True,
                "use_safetensors": True,
                "attn_implementation": "flash_attention_2",
            },
        )
        self.assertFalse(model.config.use_cache)
        self.assertEqual(model.gradient_checkpointing_kwargs, {"use_reentrant": False})

    def test_rejects_wrong_model_type_or_layer_count(self):
        def wrong_type(cls, path, **kwargs):
            model = FakeModel()
            model.config.model_type = "other"
            return model

        with patch.object(FakeAutoModel, "from_pretrained", classmethod(wrong_type)):
            with self.assertRaisesRegex(RuntimeError, "Qwen3 model type"):
                load_qwen3_for_protocol194(
                    FakeAutoModel, "/frozen/Qwen3-8B", torch_module=FakeTorch
                )

    def test_rejects_non_fp32_or_frozen_parameters(self):
        def bad_dtype(cls, path, **kwargs):
            model = FakeModel()
            model._parameters = [FakeParameter(dtype="bfloat16")]
            return model

        with patch.object(FakeAutoModel, "from_pretrained", classmethod(bad_dtype)):
            with self.assertRaisesRegex(RuntimeError, "not resident in FP32"):
                load_qwen3_for_protocol194(
                    FakeAutoModel, "/frozen/Qwen3-8B", torch_module=FakeTorch
                )

        def frozen(cls, path, **kwargs):
            model = FakeModel()
            model._parameters = [FakeParameter(requires_grad=False)]
            return model

        with patch.object(FakeAutoModel, "from_pretrained", classmethod(frozen)):
            with self.assertRaisesRegex(RuntimeError, "frozen model parameter"):
                load_qwen3_for_protocol194(
                    FakeAutoModel, "/frozen/Qwen3-8B", torch_module=FakeTorch
                )

    def test_gate_and_training_share_exact_load_and_wrap_sequence(self):
        wrapped = object()
        with patch(
            "terminal_rlsd.r3_model_loading.wrap_qwen3_for_protocol194_fsdp",
            return_value=wrapped,
        ) as wrap:
            model, inventory = load_and_wrap_qwen3_for_protocol194(
                FakeAutoModel,
                "/frozen/Qwen3-8B",
                torch_module=FakeTorch,
                device_id="cuda:0",
            )
        self.assertIs(model, wrapped)
        self.assertEqual(
            inventory,
            {
                "qwen3_decoder_layers": 36,
                "qwen3_attention_units": 36,
                "qwen3_mlp_units": 36,
                "wrap_class_names": ["Qwen3Attention", "Qwen3MLP"],
            },
        )
        wrap.assert_called_once_with(FakeAutoModel.model, device_id="cuda:0")


if __name__ == "__main__":
    unittest.main()
