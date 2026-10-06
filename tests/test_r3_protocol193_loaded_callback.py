"""Execute real candidate checked_loader using meta Qwen3, never load weights."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import r3_protocol193_executor as ex


class LoadedCallbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import torch
        from transformers import Qwen3Config, Qwen3ForCausalLM
        from r3_qwen3_structure_candidate import CONFIG_SHA
        config_path = Path('/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B/config.json')
        if not config_path.exists():
            raise unittest.SkipTest('pinned server config required')
        assert ex.sha_file(config_path) == CONFIG_SHA
        with torch.device('meta'):
            cls.model = Qwen3ForCausalLM(Qwen3Config(**json.loads(config_path.read_text())))
        assert all(p.is_meta for p in cls.model.parameters())

    def run_callback(self, rank='0', marker=True, dtype=None):
        import torch
        from transformers import AutoModelForCausalLM
        trainer, _, _ = ex.import_runtime_modules()
        with tempfile.TemporaryDirectory(prefix='r3-meta-callback-') as temp:
            root = Path(temp)
            if marker:
                ex.write_new_json(root / 'run/RUN_STARTED.json', {'fixture': True})
            def fake_train():
                result = AutoModelForCausalLM.from_pretrained('meta-test-only', torch_dtype=torch.float32)
                self.assertIs(result, self.model)
            with patch.object(ex, 'RUN_ROOT', root/'run'), \
                 patch.object(ex, 'STATUS_ROOT', root/'status'), \
                 patch.object(ex, 'require_claimed_child'), \
                 patch.object(ex, 'validate_binding_and_authorization'), \
                 patch.object(trainer, 'train', side_effect=fake_train), \
                 patch.object(AutoModelForCausalLM, 'from_pretrained', return_value=self.model) as loader, \
                 patch.object(torch, 'compile', side_effect=lambda f, **kw: f), \
                 patch.dict(os.environ, {'RANK': rank, 'WORLD_SIZE': '4'}):
                # Only the actual load callback is under test, not dispatch/auth.
                original = self.model.model.norm.weight
                if dtype:
                    self.model.model.norm.weight = torch.nn.Parameter(original.to(dtype))
                try:
                    error = None
                    try:
                        ex.training_child()
                    except RuntimeError as exc:
                        error = str(exc)
                    records = [json.loads(p.read_text()) for p in (root/'status/model_load_attestations').glob('*.json')]
                    self.assertEqual(loader.call_count, 1)
                    self.assertFalse(torch.cuda.is_initialized())
                    return error, records
                finally:
                    self.model.model.norm.weight = original

    def test_actual_checked_loader_accepts_real_meta_structure(self):
        error, records = self.run_callback()
        self.assertIsNone(error)
        self.assertEqual(records[0]['qwen3_rmsnorm_module_count'], 145)

    def test_bad_rank_is_persisted(self):
        error, records = self.run_callback(rank='4')
        self.assertIsNotNone(error)
        self.assertEqual(records[0]['failures']['rank'], 4)

    def test_missing_marker_is_persisted(self):
        error, records = self.run_callback(marker=False)
        self.assertIsNotNone(error)
        self.assertIn('run_marker', records[0]['failures'])

    def test_wrong_dtype_is_persisted(self):
        import torch
        error, records = self.run_callback(dtype=torch.bfloat16)
        self.assertIsNotNone(error)
        self.assertIn('parameter_dtype', records[0]['failures'])


if __name__ == '__main__':
    unittest.main()
