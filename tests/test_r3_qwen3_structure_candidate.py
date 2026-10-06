import json
from types import SimpleNamespace
import unittest
from r3_qwen3_structure_candidate import validate_structure


class Norm:
    def __init__(self, size):
        self.weight = SimpleNamespace(shape=(size,))


class StructureTests(unittest.TestCase):
    def setUp(self):
        self.nodes = {'model.norm': Norm(4096)}
        for i in range(36):
            for suffix, size in [('input_layernorm', 4096), ('post_attention_layernorm', 4096),
                                 ('self_attn.q_norm', 128), ('self_attn.k_norm', 128)]:
                self.nodes[f'model.layers.{i}.{suffix}'] = Norm(size)
        self.model = SimpleNamespace(config=SimpleNamespace(model_type='qwen3', num_hidden_layers=36),
                                     named_modules=lambda: self.nodes.items())

    def test_complete_structure(self):
        self.assertEqual(validate_structure(self.model, Norm)['actual_count'], 145)

    def test_same_count_wrong_names_rejected(self):
        self.nodes['unrelated'] = self.nodes.pop('model.layers.0.self_attn.q_norm')
        with self.assertRaises(ValueError) as exc:
            validate_structure(self.model, Norm)
        result = json.loads(str(exc.exception))
        self.assertEqual(result['actual_count'], 145)
        self.assertEqual(result['failures']['unexpected'], ['unrelated'])

    def test_wrong_shape_rejected(self):
        self.nodes['model.norm'] = Norm(128)
        with self.assertRaises(ValueError):
            validate_structure(self.model, Norm)

    def test_wrong_layer_count_rejected(self):
        self.model.config.num_hidden_layers = 32
        with self.assertRaises(ValueError):
            validate_structure(self.model, Norm)

    def test_old_73_structure_rejected(self):
        self.nodes = {k: v for k, v in self.nodes.items() if '.self_attn.' not in k}
        self.assertEqual(len(self.nodes), 73)
        with self.assertRaises(ValueError):
            validate_structure(self.model, Norm)

    def test_wrong_model_type_rejected(self):
        self.model.config.model_type = 'other'
        with self.assertRaises(ValueError):
            validate_structure(self.model, Norm)


if __name__ == '__main__':
    unittest.main()
