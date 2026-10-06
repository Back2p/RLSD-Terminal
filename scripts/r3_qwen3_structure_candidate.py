"""Unwired recovery candidate: validate named Qwen3 norms, without count guessing."""
import hashlib
import json
from pathlib import Path

CONFIG_SHA = 'f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30'
SOURCE_SHA = 'c65e07bf21e00faee9b53d8599b5bfd4608174597320f359e0aa714e80ff51ff'


def validate_structure(model, norm_type):
    config = model.config
    expected = {'model.norm': (4096,)}
    for i in range(36):
        for suffix, size in [('input_layernorm', 4096), ('post_attention_layernorm', 4096),
                             ('self_attn.q_norm', 128), ('self_attn.k_norm', 128)]:
            expected[f'model.layers.{i}.{suffix}'] = (size,)
    actual = {name: tuple(module.weight.shape) for name, module in model.named_modules()
              if isinstance(module, norm_type)}
    failures = {
        'model_type': config.model_type != 'qwen3',
        'layers': config.num_hidden_layers != 36,
        'missing': sorted(set(expected) - set(actual)),
        'unexpected': sorted(set(actual) - set(expected)),
        'wrong_shapes': {name: actual[name] for name in expected.keys() & actual.keys()
                         if actual[name] != expected[name]},
    }
    evidence = {'actual_count': len(actual), 'expected_count': len(expected),
                'failures': failures, 'norm_shapes': actual}
    if any(failures.values()):
        raise ValueError(json.dumps(evidence, sort_keys=True))
    return evidence


def probe():
    import inspect
    from unittest.mock import patch
    import torch
    from transformers import Qwen3Config, Qwen3ForCausalLM, PreTrainedModel, AutoTokenizer
    from transformers.models.qwen3.modeling_qwen3 import Qwen3RMSNorm
    config_path = Path('/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B/config.json')
    raw = config_path.read_bytes()
    source = Path(inspect.getsourcefile(Qwen3RMSNorm))
    assert hashlib.sha256(raw).hexdigest() == CONFIG_SHA
    assert hashlib.sha256(source.read_bytes()).hexdigest() == SOURCE_SHA
    with patch.object(PreTrainedModel, 'from_pretrained', side_effect=AssertionError('weight loading forbidden')), \
         patch.object(AutoTokenizer, 'from_pretrained', side_effect=AssertionError('tokenizer loading forbidden')), \
         torch.device('meta'):
        model = Qwen3ForCausalLM(Qwen3Config(**json.loads(raw)))
    assert all(p.is_meta for p in model.parameters())
    result = validate_structure(model, Qwen3RMSNorm)
    # Execute the old count predicate, not just a source-text assertion.
    assert not (model.config.num_hidden_layers == 36 and result['actual_count'] == 73)
    negative_checks = []
    for label, mutate in [
        ('missing_q_norm', lambda: setattr(model.model.layers[0].self_attn, 'q_norm', torch.nn.Identity())),
        ('wrong_final_norm_shape', lambda: setattr(model.model.norm, 'weight', torch.nn.Parameter(torch.empty(128, device='meta')))),
    ]:
        mutate()
        try:
            validate_structure(model, Qwen3RMSNorm)
        except ValueError as error:
            negative_checks.append({'case': label, 'rejected': True, 'details': json.loads(str(error))['failures']})
        else:
            raise AssertionError(f'negative case accepted: {label}')
        if label == 'missing_q_norm':
            with torch.device('meta'):
                model.model.layers[0].self_attn.q_norm = Qwen3RMSNorm(128)
    assert not torch.cuda.is_initialized()
    print(json.dumps({'status': 'R3_QWEN3_META_STRUCTURE_PASS', 'structure': result,
                      'negative_checks': negative_checks, 'old_73_predicate_rejected': True,
                      'config_sha256': CONFIG_SHA, 'pinned_source_sha256': SOURCE_SHA,
                      'all_parameters_meta': True, 'cuda_initialized': False,
                      'weight_loads': 0, 'forward_calls': 0, 'optimizer_updates': 0,
                      'endpoint_trajectories': 0}, sort_keys=True, indent=2))


if __name__ == '__main__':
    probe()
