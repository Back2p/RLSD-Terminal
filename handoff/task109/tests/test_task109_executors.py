from __future__ import annotations

import hashlib
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "handoff/task98r/runtime"
for item in (str(RUNTIME), str(ROOT / "handoff/task98/runtime")):
    if item not in sys.path:
        sys.path.insert(0, item)

from task98_executor_common import reject_symlink_components, sha256_file, write_json_exclusive
from task98_identity import (
    DATASET_SHA256, MANIFEST_SHA256, M0_CONFIG_SHA256, M0_RECEIPT_SHA256,
    M0_TREE_SHA256,
)
from task98_provenance import TREE_HASH_ALGORITHM, artifact_tree_identity
from task98_sft_executor import (
    EXPECTED_UPDATES, SFT_STATUS, SFTPaths, _validate_stage_configs, build_task98_trainer,
    validate_sft_completion_receipt,
)
import task98_merge_executor as merge_executor
from task98_merge_executor import validate_sft_merge_source
from task98_runner import (
    PRODUCTION_DISPATCH_ENABLED, REQUIRED_TASK98_EXECUTORS,
    Task98ProductionRunner, audit_task98_executors,
)


def synthetic_sft_receipt(root: Path) -> dict:
    adapter_root = root / "adapter"
    adapter_root.mkdir(parents=True, exist_ok=True)
    (adapter_root / "adapter_model.safetensors").write_bytes(b"synthetic-lora-adapter")
    (adapter_root / "adapter_config.json").write_text(json.dumps({
        "peft_type": "LORA", "task_type": "CAUSAL_LM", "r": 8,
        "lora_alpha": 16, "lora_dropout": 0.0,
        "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"],
        "base_model_name_or_path": None,
    }))
    identity = artifact_tree_identity(adapter_root)
    sft_config = ROOT / "handoff/task98r/config/task98_sft_config.json"
    config_sha = sha256_file(sft_config)
    return {
        "schema": "task98_sft_receipt_v1",
        "status": SFT_STATUS,
        "claim_id": "task98-synthetic-claim",
        "source_commit_sha": "a" * 40,
        "sft_executor_sha256": "b" * 64,
        "base_model_tree_sha256": M0_TREE_SHA256,
        "base_model_receipt_sha256": M0_RECEIPT_SHA256,
        "base_model_config_sha256": M0_CONFIG_SHA256,
        "dataset_sha256": DATASET_SHA256,
        "data_manifest_sha256": MANIFEST_SHA256,
        "real_action_examples": 265,
        "unique_rollouts": 48,
        "task_coverage": 10,
        "action_tokens": 26654,
        "padding_rows": 7,
        "optimizer_updates": EXPECTED_UPDATES,
        "trainer_global_step": EXPECTED_UPDATES,
        "optimizer_update_source": "installed_Transformers_Trainer_resolution",
        "task98_sft_config_sha256": config_sha,
        "training_claim_sha256": "d" * 64,
        "run_started_sha256": "f" * 64,
        "adapter_root": str(adapter_root.resolve()),
        "adapter_tree_hash_algorithm": TREE_HASH_ALGORITHM,
        "adapter_tree_sha256": identity["tree_sha256"],
        "resolved_trainer_plan": {
            "train_dataloader_steps": 34,
            "optimizer_updates_per_epoch": 34,
            "gradient_accumulation_steps": 1,
            "max_steps": 34,
        },
        "optimizer_apply_counts_by_rank": {str(rank): 34 for rank in range(8)},
    }


class Task109ExecutorContractTests(unittest.TestCase):
    def test_stage_configs_bind_the_actual_frozen_sft_config_path_and_hash(self):
        stage_dir = ROOT / "handoff/task109/config"
        sft_config = ROOT / "handoff/task98r/config/task98_sft_config.json"
        paths = SFTPaths(
            dataset=ROOT / "unused-data", manifest=ROOT / "unused-manifest",
            m0_root=ROOT / "unused-m0", m0_receipt=ROOT / "unused-receipt",
            m0_config=ROOT / "unused-config", task86_parent_config=ROOT / "unused-parent",
            task98_sft_config=sft_config, claim_path=ROOT / "unused-claim",
            run_root=ROOT / "unused-run", sft_stage_config=stage_dir / "task98_sft_stage.json",
            merge_stage_config=stage_dir / "task98_merge_stage.json",
        )
        frozen_sha = sha256_file(sft_config)
        identities = _validate_stage_configs(paths, frozen_sha)
        self.assertEqual(identities["sft_sha256"], sha256_file(paths.sft_stage_config))
        self.assertEqual(identities["merge_sha256"], sha256_file(paths.merge_stage_config))

        with tempfile.TemporaryDirectory(prefix="task109-stage-bind-") as tmp:
            bad_stage = Path(tmp).resolve() / "wrong_sft_stage.json"
            value = json.loads(paths.sft_stage_config.read_text())
            value["task98_sft_config_path"] = "missing-or-other-config.json"
            bad_stage.write_text(json.dumps(value))
            bad_paths = SFTPaths(**{
                **paths.__dict__, "sft_stage_config": bad_stage,
            })
            with self.assertRaisesRegex(ValueError, "path does not resolve"):
                _validate_stage_configs(bad_paths, frozen_sha)

    def test_receipts_are_exclusive_and_symlinked_ancestors_are_rejected(self):
        with tempfile.TemporaryDirectory(prefix="task109-exclusive-") as tmp:
            root = Path(tmp).resolve()
            receipt = root / "nested" / "receipt.json"
            digest = write_json_exclusive(receipt, {"status": "first"})
            self.assertEqual(len(digest), 64)
            with self.assertRaises(FileExistsError):
                write_json_exclusive(receipt, {"status": "overwrite"})
            self.assertEqual(json.loads(receipt.read_text())["status"], "first")

            real_parent = root / "real"
            real_parent.mkdir()
            link_parent = root / "link"
            link_parent.symlink_to(real_parent, target_is_directory=True)
            with self.assertRaises(ValueError):
                reject_symlink_components(link_parent / "future" / "receipt.json",
                                          "test path", allow_missing=True)

    def test_import_is_model_free_and_does_not_load_training_dependencies(self):
        code = (
            "import sys; import task98_sft_executor; import task98_merge_executor; "
            "assert not any(n in sys.modules for n in ('torch','transformers','peft'))"
        )
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join((str(RUNTIME), str(ROOT / "handoff/task98/runtime")))
        completed = subprocess.run([sys.executable, "-c", code], env=env,
                                   capture_output=True, text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_inventory_recognizes_sft_and_merge_but_keeps_production_blocked(self):
        inventory = audit_task98_executors(RUNTIME)
        self.assertEqual(inventory["executors"]["sft"]["status"], "PRESENT_UNPINNED")
        self.assertEqual(inventory["executors"]["merge"]["status"], "PRESENT_UNPINNED")
        self.assertEqual(inventory["missing_roles"], ["grpo", "evaluation"])
        self.assertEqual(inventory["unpinned_roles"], ["sft", "merge"])
        self.assertFalse(PRODUCTION_DISPATCH_ENABLED)
        with self.assertRaises(PermissionError):
            Task98ProductionRunner.dispatch()

    def test_task98_sft_completion_receipt_binds_34_updates_and_current_adapter_tree(self):
        with tempfile.TemporaryDirectory(prefix="task109-sft-receipt-") as tmp:
            receipt = synthetic_sft_receipt(Path(tmp).resolve())
            config_sha = receipt["task98_sft_config_sha256"]
            self.assertEqual(validate_sft_completion_receipt(
                receipt, task98_sft_config_sha256=config_sha)["status"], SFT_STATUS)

            altered_update = dict(receipt, optimizer_updates=33)
            with self.assertRaises(ValueError):
                validate_sft_completion_receipt(
                    altered_update, task98_sft_config_sha256=config_sha)
            altered_parent = dict(receipt, base_model_tree_sha256="c" * 64)
            with self.assertRaises(ValueError):
                validate_sft_completion_receipt(
                    altered_parent, task98_sft_config_sha256=config_sha)
            altered_count = dict(receipt, optimizer_apply_counts_by_rank={
                **receipt["optimizer_apply_counts_by_rank"], "7": 33})
            with self.assertRaises(ValueError):
                validate_sft_completion_receipt(
                    altered_count, task98_sft_config_sha256=config_sha)

            (Path(receipt["adapter_root"]) / "adapter_model.safetensors").write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                validate_sft_completion_receipt(
                    receipt, task98_sft_config_sha256=config_sha)

    def test_merge_source_contract_rejects_wrong_parent_adapter_and_forged_receipt(self):
        with tempfile.TemporaryDirectory(prefix="task109-merge-source-") as tmp:
            root = Path(tmp).resolve() / "run"
            root.mkdir(mode=0o700)
            receipt = synthetic_sft_receipt(root)
            start = {
                "status": "TASK98_RUN_STARTED",
                "claim_id": receipt["claim_id"],
                "claim_sha256": receipt["training_claim_sha256"],
                "source_commit_sha": receipt["source_commit_sha"],
                "bindings": {"frozen_identity": "synthetic-only"},
            }
            config_sha = receipt["task98_sft_config_sha256"]
            start_sha = receipt["run_started_sha256"]
            expected = {"frozen_identity": "synthetic-only"}
            kwargs = {
                "run_root": root, "start_receipt": start,
                "start_receipt_sha256": start_sha,
                "expected_bindings": expected, "expected_m0_root": root / "m0",
                "task98_sft_config_sha256": config_sha,
            }
            self.assertEqual(validate_sft_merge_source(
                sft_receipt=receipt, **kwargs)["status"], SFT_STATUS)

            wrong_parent = copy.deepcopy(receipt)
            wrong_parent["base_model_tree_sha256"] = "c" * 64
            with self.assertRaisesRegex(ValueError, "frozen M0"):
                validate_sft_merge_source(sft_receipt=wrong_parent, **kwargs)

            fake_receipt = copy.deepcopy(receipt)
            fake_receipt["status"] = "TASK98_SFT_COMPLETE_BUT_UNVERIFIED"
            with self.assertRaisesRegex(ValueError, "status mismatch"):
                validate_sft_merge_source(sft_receipt=fake_receipt, **kwargs)

            wrong_adapter = copy.deepcopy(receipt)
            wrong_adapter_root = root / "other_adapter"
            wrong_adapter_root.mkdir()
            (wrong_adapter_root / "adapter_model.safetensors").write_bytes(b"other")
            (wrong_adapter_root / "adapter_config.json").write_text(
                (Path(receipt["adapter_root"]) / "adapter_config.json").read_text())
            wrong_identity = artifact_tree_identity(wrong_adapter_root)
            wrong_adapter.update({
                "adapter_root": str(wrong_adapter_root),
                "adapter_tree_sha256": wrong_identity["tree_sha256"],
                "adapter_files": wrong_identity["files"],
                "adapter_bytes": wrong_identity["bytes"],
            })
            with self.assertRaisesRegex(ValueError, "not the adapter produced"):
                validate_sft_merge_source(sft_receipt=wrong_adapter, **kwargs)

            bad_lora_config = Path(receipt["adapter_root"]) / "adapter_config.json"
            lora_value = json.loads(bad_lora_config.read_text())
            lora_value["r"] = 16
            bad_lora_config.write_text(json.dumps(lora_value))
            bad_identity = artifact_tree_identity(Path(receipt["adapter_root"]))
            bad_receipt = copy.deepcopy(receipt)
            bad_receipt.update({
                "adapter_tree_sha256": bad_identity["tree_sha256"],
                "adapter_files": bad_identity["files"],
                "adapter_bytes": bad_identity["bytes"],
            })
            with self.assertRaisesRegex(ValueError, "frozen LoRA contract"):
                validate_sft_merge_source(sft_receipt=bad_receipt, **kwargs)

    def test_merge_publish_path_with_synthetic_cpu_backend_is_unique_and_receipted(self):
        with tempfile.TemporaryDirectory(prefix="task109-synthetic-merge-") as tmp:
            root = Path(tmp).resolve() / "run"
            root.mkdir()
            sft = synthetic_sft_receipt(root)
            staging = root / merge_executor.STAGING_DIRNAME
            output = root / "models" / "m2_prime"
            fixture = ROOT / "handoff/task98r/tests/fixtures/m0_qwen3_config.json"
            config_bytes = fixture.read_bytes().rstrip(b"\n")
            config_sha = hashlib.sha256(config_bytes).hexdigest()
            self.assertEqual(config_sha, M0_CONFIG_SHA256)
            sft_config_sha = sft["task98_sft_config_sha256"]
            plan = {
                "run_root": str(root),
                "staging_root": str(staging),
                "m2prime_root": str(output),
                "sft_receipt": sft,
                "task98_sft_config_sha256": sft_config_sha,
            }
            claim_info = {"source_commit_sha": "a" * 40,
                          "claim_sha256": "d" * 64}

            def fake_merge_backend(actual_plan):
                Path(actual_plan["staging_root"]).mkdir(mode=0o700)
                (Path(actual_plan["staging_root"]) / "config.json").write_bytes(config_bytes)
                (Path(actual_plan["staging_root"]) / "model.safetensors").write_bytes(
                    b"synthetic-merged-model-weights")
                return {
                    "parameter_change_vs_m0": {
                        "parameter_count": 2, "changed_parameter_count": 1,
                        "changed_parameter_elements": 4,
                        "changed_parameter_names_sha256": "e" * 64,
                    },
                    "cpu_structural_load": {
                        "model_type": "qwen3", "parameter_count": 4,
                        "cuda_initialized": False, "forward_calls": 0,
                        "generation_calls": 0,
                    },
                }

            result = merge_executor._run_merge_pipeline_for_synthetic_backend(
                plan, backend=fake_merge_backend, claim_info=claim_info)
            self.assertEqual(result["status"], "TASK98_M2_PRIME_MERGE_COMPLETE")
            self.assertTrue(output.is_dir())
            self.assertTrue(Path(result["merge_receipt_path"]).is_file())
            self.assertTrue(Path(result["m2prime_receipt_path"]).is_file())
            self.assertTrue((output.parent / merge_executor.PUBLISH_LOCK_NAME).is_file())
            m2prime = json.loads(Path(result["m2prime_receipt_path"]).read_text())
            self.assertEqual(m2prime["model_role"], "TASK98_M2_PRIME")
            self.assertEqual(m2prime["m2prime_tree_sha256"], result["m2prime_tree_sha256"])
            self.assertEqual(m2prime["training_claim_sha256"], claim_info["claim_sha256"])
            self.assertFalse(m2prime["cpu_structural_load"]["cuda_initialized"])
            self.assertFalse(output.parent.is_symlink())

    def test_merge_publication_rejects_no_change_or_invalid_structural_load(self):
        with tempfile.TemporaryDirectory(prefix="task109-merge-evidence-") as tmp:
            root = Path(tmp).resolve() / "run"
            root.mkdir()
            staging = root / merge_executor.STAGING_DIRNAME
            staging.mkdir()
            fixture = ROOT / "handoff/task98r/tests/fixtures/m0_qwen3_config.json"
            (staging / "config.json").write_bytes(fixture.read_bytes().rstrip(b"\n"))
            (staging / "model.safetensors").write_bytes(b"synthetic")
            output = root / "models" / "m2_prime"
            plan = {"run_root": str(root), "staging_root": str(staging),
                    "m2prime_root": str(output)}
            valid = {
                "parameter_change_vs_m0": {
                    "parameter_count": 2, "changed_parameter_count": 1,
                    "changed_parameter_elements": 4,
                },
                "cpu_structural_load": {
                    "model_type": "qwen3", "parameter_count": 4,
                    "cuda_initialized": False, "forward_calls": 0,
                    "generation_calls": 0,
                },
            }
            with self.assertRaisesRegex(ValueError, "nonzero parameter change"):
                merge_executor._publish_merge_receipts(
                    plan=plan, claim_info={"source_commit_sha": "a" * 40,
                                           "claim_sha256": "d" * 64},
                    backend_result={**valid, "parameter_change_vs_m0": {
                        "parameter_count": 2, "changed_parameter_count": 0,
                        "changed_parameter_elements": 0,
                    }})
            self.assertTrue(staging.is_dir())
            self.assertFalse(output.exists())

            with self.assertRaisesRegex(ValueError, "CPU-only structural-load"):
                merge_executor._publish_merge_receipts(
                    plan=plan, claim_info={"source_commit_sha": "a" * 40,
                                           "claim_sha256": "d" * 64},
                    backend_result={**valid, "cpu_structural_load": {
                        **valid["cpu_structural_load"], "forward_calls": 1,
                    }})
            self.assertTrue(staging.is_dir())
            self.assertFalse(output.exists())

    def test_failed_synthetic_merge_preserves_staging_and_does_not_publish(self):
        with tempfile.TemporaryDirectory(prefix="task109-merge-failure-") as tmp:
            root = Path(tmp).resolve() / "run"
            root.mkdir()
            staging = root / merge_executor.STAGING_DIRNAME
            output = root / "models" / "m2_prime"
            plan = {"run_root": str(root), "staging_root": str(staging),
                    "m2prime_root": str(output)}

            def failing_backend(actual_plan):
                partial = Path(actual_plan["staging_root"])
                partial.mkdir()
                (partial / "partial.txt").write_text("preserve")
                raise RuntimeError("synthetic failure")

            with self.assertRaisesRegex(RuntimeError, "synthetic failure"):
                merge_executor._run_merge_pipeline_for_synthetic_backend(
                    plan, backend=failing_backend,
                    claim_info={"source_commit_sha": "a" * 40,
                                "claim_sha256": "d" * 64})
            self.assertTrue((staging / "partial.txt").is_file())
            self.assertFalse(output.exists())

    def test_m2prime_validator_rejects_shard_index_mismatch(self):
        with tempfile.TemporaryDirectory(prefix="task109-index-") as tmp:
            root = Path(tmp).resolve() / "m2_prime"
            root.mkdir()
            config = ROOT / "handoff/task98r/tests/fixtures/m0_qwen3_config.json"
            (root / "config.json").write_bytes(config.read_bytes().rstrip(b"\n"))
            (root / "one.safetensors").write_bytes(b"a")
            (root / "two.safetensors").write_bytes(b"b")
            (root / "model.safetensors.index.json").write_text(
                json.dumps({"weight_map": {"weight": "one.safetensors"}}))
            with self.assertRaises(ValueError):
                merge_executor.validate_model_output_tree(root)

    def test_worker_without_real_claim_fails_closed_before_any_model_import(self):
        with tempfile.TemporaryDirectory(prefix="task109-no-claim-") as tmp:
            root = Path(tmp).resolve()
            with self.assertRaises(FileNotFoundError):
                from task98_executor_common import validate_training_claim
                validate_training_claim(
                    root / "nonexistent-claim.json", run_root=root / "run",
                    expected_binding={},
                )
            self.assertFalse((root / "nonexistent-claim.json").exists())
            self.assertFalse((root / "run").exists())

    @unittest.skipUnless(importlib.util.find_spec("torch") and
                         importlib.util.find_spec("transformers"),
                         "fixed server CPU environment provides torch/Transformers")
    def test_actual_transformers_trainer_uses_task98_action_loss_with_zero_padding_gradient(self):
        import torch
        from torch import nn
        from transformers import Trainer, TrainingArguments
        from task98_sft_runtime import Task98ActionCollator, Task98ActionDataset

        class TinyCausalLM(nn.Module):
            def __init__(self):
                super().__init__()
                self.embedding = nn.Embedding(8, 4)
                self.head = nn.Linear(4, 8)

            def forward(self, input_ids, attention_mask=None, use_cache=False):
                return SimpleNamespace(logits=self.head(self.embedding(input_ids)))

        class TinyTokenizer:
            pad_token_id = 0
            eos_token_id = 0

        rows = [
            {"example_id": "real", "input_ids": [1, 2, 3],
             "attention_mask": [1, 1, 1], "labels": [-100, 2, 3],
             "action_loss_mask": [0, 1, 1], "task98_sample_weight": 1.0,
             "task98_padding": False},
            {"example_id": "zero-pad", "input_ids": [1, 2, 3],
             "attention_mask": [1, 1, 1], "labels": [-100, 2, 3],
             "action_loss_mask": [0, 1, 1], "task98_sample_weight": 0.0,
             "task98_padding": True},
        ]
        dataset = Task98ActionDataset(rows)
        collator = Task98ActionCollator(pad_token_id=0)
        with tempfile.TemporaryDirectory(prefix="task109-hf-trainer-") as tmp:
            args = TrainingArguments(output_dir=tmp, use_cpu=True,
                                     per_device_train_batch_size=2,
                                     remove_unused_columns=False,
                                     save_strategy="no", logging_strategy="no",
                                     report_to=[], max_steps=1,
                                     disable_tqdm=True)
            model = TinyCausalLM()
            trainer = build_task98_trainer(
                model=model, tokenizer=TinyTokenizer(), dataset=dataset,
                training_args=args, base_trainer=Trainer)
            batch = collator([dataset[0], dataset[1]])
            mixed_loss = trainer.compute_loss(model, batch)
            mixed_grad = torch.autograd.grad(mixed_loss, tuple(model.parameters()), retain_graph=True)
            active_batch = collator([dataset[0]])
            active_loss = trainer.compute_loss(model, active_batch)
            active_grad = torch.autograd.grad(active_loss, tuple(model.parameters()))
            self.assertTrue(torch.isfinite(mixed_loss).item())
            self.assertTrue(torch.allclose(mixed_loss, active_loss, atol=1e-7, rtol=1e-6))
            for with_pad, active_only in zip(mixed_grad, active_grad):
                self.assertTrue(torch.allclose(with_pad, active_only, atol=1e-7, rtol=1e-6))
            before_train = tuple(parameter.detach().clone() for parameter in model.parameters())
            outcome = trainer.train()
            self.assertEqual(trainer.state.global_step, 1)
            self.assertEqual(int(outcome.global_step), 1)
            self.assertTrue(any(not torch.equal(before, after.detach())
                                for before, after in zip(before_train, model.parameters())))
            self.assertFalse(torch.cuda.is_initialized())


if __name__ == "__main__":
    unittest.main(verbosity=2)
