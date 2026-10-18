from __future__ import annotations

import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import task86_grpo_preflight as pf
import task86_grpo_runner as runner


HERE = Path(__file__).resolve().parent
TRAINER_PATH = pf.N20_TRAINER
M0_ROOT = pf.SFT_STATUS_ROOT / "sft_candidate1_qwen3_8b_merged_seed17"
M2_ROOT = pf.MODEL_ROOT
EXPECTED_UTILS_SHA256 = "5cdaf8709dc8216f8803dfa580b7d393cd64475a957dd5e06737b79819c46bc3"
EXPECTED_GENERATOR_SHA256 = "1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b"


def _load_frozen_trainer():
    # Mirror the exact Task86 recovery runner import order before constructing
    # the production experiment class; otherwise source-only tests can fail
    # before reaching the template selector for a missing Task83 overlay.
    required_paths = [str(path) for path in runner.pf.PYTHONPATH_ENV_ROOTS]
    os.environ["PYTHONPATH"] = os.pathsep.join(required_paths)
    for path in reversed(required_paths):
        while path in sys.path:
            sys.path.remove(path)
        sys.path.insert(0, path)
    spec = importlib.util.spec_from_file_location("task86_frozen_task83_trainer_template_test", TRAINER_PATH)
    if spec is None or spec.loader is None:
        raise AssertionError(f"cannot load frozen trainer: {TRAINER_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _cfg(model_path: Path):
    from omegaconf import OmegaConf

    return OmegaConf.create({
        "generator": {
            "max_turns": 8,
            "batched": False,
            "use_conversation_multi_turn": True,
        },
        "environment": {"skyrl_gym": {"max_env_workers": 0}},
        "turn_credit": {"condition": "grpo"},
        "trainer": {
            "seed": 17,
            "policy": {"model": {"path": str(model_path)}},
            "turn_credit": {"accounting_path": "/tmp/task86-template-cpu-test/accounting.jsonl"},
        },
    })


class Task86M2Qwen3TemplateOverrideTests(unittest.TestCase):
    def test_real_task83_get_generator_reproduces_and_fixes_m2_path_failure(self):
        import torch
        from transformers import AutoTokenizer

        self.assertEqual(runner.sha256_file(M2_ROOT / "config.json"), pf.M2_CONFIG_SHA256)
        self.assertEqual(json.loads((M2_ROOT / "config.json").read_text())["model_type"], "qwen3")
        _rows, total_bytes, tree_sha = pf.task86_merged_tree_inventory(M2_ROOT)
        self.assertEqual((tree_sha, total_bytes), (pf.M2_TREE_SHA256, pf.M2_TREE_BYTES))
        tokenizer = AutoTokenizer.from_pretrained(M2_ROOT, local_files_only=True)
        trainer_module = _load_frozen_trainer()
        exp_type = trainer_module.build_experiment_classes()
        exp = exp_type.__new__(exp_type)
        client = SimpleNamespace()

        # The actual Task83 method, not a copied helper, reproduces M0-pass/M2-fail.
        m0_generator = exp.get_generator(_cfg(M0_ROOT), tokenizer, client)
        self.assertTrue(m0_generator.custom_chat_template)
        self.assertEqual(m0_generator.max_turns, 8)
        with self.assertRaisesRegex(RuntimeError, "assistant-token mask template is unavailable"):
            exp.get_generator(_cfg(M2_ROOT), tokenizer, client)

        attestation = runner._load_template_fix_module().install_m2_qwen3_template_override(
            model_root=M2_ROOT,
            baseline_model_root=M0_ROOT,
            expected_model_tree_sha256=pf.M2_TREE_SHA256,
            observed_model_tree_sha256=tree_sha,
            expected_config_sha256=pf.M2_CONFIG_SHA256,
            expected_utils_sha256=EXPECTED_UTILS_SHA256,
            expected_generator_sha256=EXPECTED_GENERATOR_SHA256,
            expected_utils_path=pf.ROW_ALIGNMENT_SKYRL_ROOT / "skyrl_train/generators/utils.py",
            expected_generator_path=pf.ROW_ALIGNMENT_SKYRL_ROOT / "skyrl_train/generators/skyrl_gym_generator.py",
        )
        self.assertEqual(attestation["status"], "TASK86_M2_QWEN3_TEMPLATE_OVERRIDE_INSTALLED")
        self.assertTrue(attestation["same_template_bytes_as_m0"])
        m2_generator = exp.get_generator(_cfg(M2_ROOT), tokenizer, client)
        self.assertEqual(m2_generator.custom_chat_template, m0_generator.custom_chat_template)

        messages = []
        for turn in range(8):
            messages.append({"role": "user", "content": f"OBSERVATION_{turn}: state"})
            messages.append({"role": "assistant", "content": f"ACTION_{turn}: inspect --item {turn}"})
        encoded = tokenizer.apply_chat_template(
            messages,
            chat_template=m2_generator.custom_chat_template,
            add_generation_prompt=False,
            return_dict=True,
            return_assistant_tokens_mask=True,
            tokenize=True,
        )
        self.assertEqual(len(encoded["input_ids"]), len(encoded["assistant_masks"]))
        self.assertGreater(sum(encoded["assistant_masks"]), 0)
        user_only = tokenizer.apply_chat_template(
            [{"role": "user", "content": "OBSERVATION_ONLY"}],
            chat_template=m2_generator.custom_chat_template,
            add_generation_prompt=False,
            return_dict=True,
            return_assistant_tokens_mask=True,
            tokenize=True,
        )
        self.assertEqual(len(user_only["input_ids"]), len(user_only["assistant_masks"]))
        self.assertEqual(sum(user_only["assistant_masks"]), 0)
        self.assertEqual(runner.sha256_file(M2_ROOT / "config.json"), pf.M2_CONFIG_SHA256)
        self.assertFalse(torch.cuda.is_initialized())
        self.assertFalse(any(name == "vllm" or name.startswith("vllm.") for name in sys.modules))
        self.assertFalse(any(name.startswith("transformers.models.auto.modeling") for name in sys.modules))

    def test_path_scoped_selector_delegates_other_models_and_rejects_wrong_m2_identity(self):
        from task86_m2_qwen3_template_override import (
            TemplateOverrideError,
            install_m2_qwen3_template_override,
            make_path_scoped_selector,
        )

        with self.assertRaisesRegex(TemplateOverrideError, "model tree"):
            install_m2_qwen3_template_override(
                model_root=M2_ROOT,
                baseline_model_root=M0_ROOT,
                expected_model_tree_sha256="0" * 64,
                observed_model_tree_sha256=pf.M2_TREE_SHA256,
                expected_config_sha256=pf.M2_CONFIG_SHA256,
                expected_utils_sha256=EXPECTED_UTILS_SHA256,
                expected_generator_sha256=EXPECTED_GENERATOR_SHA256,
                expected_utils_path=pf.ROW_ALIGNMENT_SKYRL_ROOT / "skyrl_train/generators/utils.py",
                expected_generator_path=pf.ROW_ALIGNMENT_SKYRL_ROOT / "skyrl_train/generators/skyrl_gym_generator.py",
            )
        original = lambda name: "original-template" if "qwen3" in str(name).casefold() else None
        selector = make_path_scoped_selector(original, model_root=M2_ROOT, qwen3_template="frozen-qwen3-template")
        self.assertEqual(selector(str(M2_ROOT)), "frozen-qwen3-template")
        self.assertEqual(selector(str(M0_ROOT)), "original-template")
        self.assertIsNone(selector("/tmp/not-a-qwen-model"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
