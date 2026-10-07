from __future__ import annotations

import unittest

from terminal_rlsd.r3_fsdp_wrap import (
    EXPECTED_QWEN3_LAYERS,
    qwen3_attention_mlp_auto_wrap_policy,
    qwen3_attention_mlp_classes,
)


class Qwen3Attention:
    pass


class Qwen3MLP:
    pass


class WrongAttention:
    pass


class DecoderLayer:
    def __init__(self, attention_type=Qwen3Attention, mlp_type=Qwen3MLP):
        self.self_attn = attention_type()
        self.mlp = mlp_type()


class ModelCore:
    def __init__(self, layers):
        self.layers = layers


class Model:
    def __init__(self, layers):
        self.model = ModelCore(layers)


class Protocol196FSDPWrapTests(unittest.TestCase):
    def model(self):
        return Model([DecoderLayer() for _ in range(EXPECTED_QWEN3_LAYERS)])

    def test_exact_36_layer_qwen3_attention_and_mlp_classes(self):
        classes = qwen3_attention_mlp_classes(self.model())
        self.assertEqual({cls.__name__ for cls in classes}, {"Qwen3Attention", "Qwen3MLP"})

    def test_policy_uses_exact_same_class_set(self):
        seen = {}

        def policy_stub(*args, **kwargs):
            return None

        policy = qwen3_attention_mlp_auto_wrap_policy(self.model(), policy_stub)
        self.assertEqual(policy.func, policy_stub)
        self.assertEqual(
            {cls.__name__ for cls in policy.keywords["transformer_layer_cls"]},
            {"Qwen3Attention", "Qwen3MLP"},
        )

    def test_rejects_wrong_layer_count(self):
        with self.assertRaisesRegex(ValueError, "expected 36"):
            qwen3_attention_mlp_classes(Model([DecoderLayer()] * 35))

    def test_rejects_wrong_attention_or_mlp_class(self):
        layers = [DecoderLayer() for _ in range(EXPECTED_QWEN3_LAYERS)]
        layers[7] = DecoderLayer(attention_type=WrongAttention)
        with self.assertRaisesRegex(ValueError, "unexpected Qwen3 wrap classes"):
            qwen3_attention_mlp_classes(Model(layers))

    def test_rejects_missing_attention_child(self):
        layers = [DecoderLayer() for _ in range(EXPECTED_QWEN3_LAYERS)]
        layers[3].self_attn = None
        with self.assertRaisesRegex(ValueError, "lacks self_attn or mlp"):
            qwen3_attention_mlp_classes(Model(layers))


if __name__ == "__main__":
    unittest.main()
