from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
TASK98R_RUNTIME = ROOT / "handoff/task98r/runtime"
if str(TASK98R_RUNTIME) not in sys.path:
    sys.path.insert(0, str(TASK98R_RUNTIME))

from task98_sft_executor import _save_sft_artifact_and_receipt  # noqa: E402
from task98_sft_only_claim import (  # noqa: E402
    SFT_ONLY_COMPLETE,
    validate_sft_only_completion_receipt,
)


class _SyntheticModel:
    def __init__(self):
        import torch

        class Module(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.lora_A = torch.nn.Parameter(torch.zeros(2, 3))

        self.module = Module()


class _SyntheticTrainer:
    def __init__(self, model):
        self.model = model
        self.state = SimpleNamespace(global_step=34)

    def save_model(self, target):
        root = Path(target)
        root.mkdir(parents=True, exist_ok=False)
        (root / "adapter_model.safetensors").write_bytes(b"synthetic adapter weights")
        (root / "adapter_config.json").write_text(json.dumps({
            "peft_type": "LORA",
            "task_type": "CAUSAL_LM",
            "r": 8,
            "lora_alpha": 16,
            "lora_dropout": 0.0,
            "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"],
            "base_model_name_or_path": "/frozen/M0",
        }), encoding="utf-8")


class _SyntheticTokenizer:
    def save_pretrained(self, target):
        (Path(target) / "tokenizer_config.json").write_text(
            json.dumps({"synthetic": True}), encoding="utf-8")


class Task116ReceiptBuilderTests(unittest.TestCase):
    def test_sft_only_builder_round_trips_through_completion_validator(self):
        import torch

        with tempfile.TemporaryDirectory(prefix="task116-receipt-roundtrip-") as tmp:
            run_root = Path(tmp).resolve()
            config_path = run_root / "task98_sft_config.json"
            config_path.write_text(json.dumps({
                "optimizer": "adamw_torch",
                "learning_rate": 5e-5,
                "lora": {
                    "r": 8, "alpha": 16, "dropout": 0.0,
                    "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"],
                    "bias": "none",
                },
            }), encoding="utf-8")
            binding = {
                "source_commit_sha": "a" * 40,
                "m0_model_root": "/frozen/M0",
                "task98_sft_config_sha256": "b" * 64,
                "task98_run_root": str(run_root),
            }
            module = _SyntheticModel().module
            with torch.no_grad():
                module.lora_A.add_(0.25)
            trainer = _SyntheticTrainer(module)
            plan_record = {
                "bindings": {
                    "task98_sft_config_sha256": binding["task98_sft_config_sha256"],
                    "task98_sft_executor_sha256": "c" * 64,
                },
                "paths": {
                    "task98_sft_config": str(config_path),
                    "m0_root": binding["m0_model_root"],
                    "dataset": "/frozen/task97_sft_examples.jsonl",
                },
                "resolved_trainer_plan": {
                    "train_dataloader_steps": 34,
                    "optimizer_updates_per_epoch": 34,
                    "gradient_accumulation_steps": 1,
                    "max_steps": 34,
                },
                "run_started_sha256": "d" * 64,
            }
            claim_info = {
                "claim_id": "TASK116-SYNTHETIC-ONLY",
                "source_commit_sha": binding["source_commit_sha"],
                "claim_sha256": "e" * 64,
            }

            with patch.dict(os.environ, {"RANK": "0"}):
                result = _save_sft_artifact_and_receipt(
                    trainer=trainer,
                    tokenizer=_SyntheticTokenizer(),
                    run_root=run_root,
                    plan_record=plan_record,
                    claim_info=claim_info,
                    runtime={"synthetic_cpu_test": True},
                    parameter_before={"sha256": "0" * 64, "tensor_count": 1, "elements": 6},
                    optimizer_counts={str(rank): 34 for rank in range(8)},
                    metrics={"train_loss": 0.0812, "grad_norm": 0.5},
                    elapsed_seconds=1.0,
                    contract_profile="sft_only_v1",
                    sft_only_binding=binding,
                )

            self.assertEqual(result["status"], SFT_ONLY_COMPLETE)
            receipt_path = Path(result["receipt_path"])
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            self.assertEqual(receipt["grpo"], 0)
            self.assertEqual(receipt["merge"], 0)
            self.assertEqual(receipt["evaluation"], 0)
            self.assertEqual(receipt["generation_requests"], 0)
            self.assertEqual(receipt["optimizer_updates"], 34)
            self.assertEqual(receipt["rank_training_updates"], [
                {"rank": rank, "optimizer_step_applies": 34, "trainer_global_step": 34}
                for rank in range(8)
            ])
            verified = validate_sft_only_completion_receipt(
                receipt,
                expected_binding=binding,
                claim_sha256=claim_info["claim_sha256"],
                run_started_sha256=plan_record["run_started_sha256"],
                receipt_path=receipt_path,
            )
            self.assertEqual(
                verified["status"],
                "SFT_ONLY_RECEIPT_VALID_FOR_SEPARATE_MERGE_AUTHORIZATION",
            )
            self.assertFalse(verified["merge_authorized"])
            self.assertFalse(verified["grpo_authorized"])

            missing_field = dict(receipt)
            del missing_field["grpo"]
            with self.assertRaisesRegex(ValueError, "completion receipt mismatch: grpo"):
                validate_sft_only_completion_receipt(
                    missing_field,
                    expected_binding=binding,
                    claim_sha256=claim_info["claim_sha256"],
                    run_started_sha256=plan_record["run_started_sha256"],
                )


if __name__ == "__main__":
    unittest.main()
