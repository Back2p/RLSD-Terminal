from __future__ import annotations

import importlib.util
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from typing import Any, Mapping
from types import SimpleNamespace
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[3]
TASK98_RUNTIME = REPO / "handoff/task98/runtime"
TASK98R_RUNTIME = REPO / "handoff/task98r/runtime"
for item in (TASK98_RUNTIME, TASK98R_RUNTIME):
    if str(item) not in os.sys.path:
        os.sys.path.insert(0, str(item))

from task98_sft_batch import validate_frozen_dataset, with_zero_weight_padding
from task98_sft_runtime import (
    Task98ActionCollator, Task98ActionDataset, build_task98_training_dataset,
    make_resolved_training_plan, make_task98_trainer,
)
import task98_identity as task98_identity_module
import task98_provenance as task98_provenance_module
from task98_identity import (
    DATASET_SHA256, MANIFEST_SHA256, M0_CONFIG_SHA256, M0_RECEIPT_SHA256,
    M0_TREE_SHA256, canonical_sha, sha256_file, validate_task98_sft_config,
)
from task98_provenance import (
    MERGE_COMPLETE, SFT_COMPLETE, TREE_HASH_ALGORITHM,
    artifact_tree_identity, build_m2prime_receipt, validate_grpo_initializer,
    validate_grpo_completion_receipt, validate_evaluation_model_binding,
)
from task98_orchestrator import Task98Orchestrator
from task98_eval_adapter import (
    DEV40_MANIFEST_SHA256, EVALUATOR_CORE_SHA256, EVALUATOR_ADAPTER_SHA256,
    DISK_GUARD_BYTES, CORE_SOURCE_DISK_GUARD_BYTES,
    EVALUATOR_RESERVE_BYTES, EXPECTED_CHAIN_EXPORT_BYTES,
    PREFLIGHT_MAX_AGE_SECONDS, build_evaluation_plan, build_resource_preflight,
    create_evaluation_claim_once,
    extract_core_source_guard, extract_effective_guard_from_adapter,
    persist_preflight, validate_evaluation_completion_receipt,
    validate_evaluation_plan, validate_persisted_preflight,
)
import task98_eval_adapter as eval_adapter


DATA = Path(os.environ.get("TASK98_DATASET", REPO / "handoff/task98/fixtures/task97_sft_examples.jsonl"))
MANIFEST = Path(os.environ.get("TASK98_DATA_MANIFEST", REPO / "handoff/task98/fixtures/task97_sft_data_manifest.json"))
TASK98_SFT_CONFIG = TASK98R_RUNTIME.parent / "config/task98_sft_config.json"
TASK86_SFT_RUNNER = Path(os.environ.get(
    "TASK86_SFT_RUNNER",
    "/mnt/data/ywj/task86_sft_grpo_20261018/scripts/handoff/task86/recovery03/task86_train_sft_recovery03.py",
))
FROZEN_M0_ROOT = Path(os.environ.get(
    "TASK98_M0_ROOT",
    "/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/"
    "sft_candidate1_qwen3_8b_merged_seed17",
))
FROZEN_M0_RECEIPT = Path(os.environ.get(
    "TASK98_M0_RECEIPT",
    "/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/"
    "TASK83_MERGE_RECOVERY_RECEIPT_V2.json",
))


class TinyModel:
    """Test double only; no checkpoint or production model is loaded."""
    def __init__(self, logits):
        import torch
        from torch import nn
        class Module(nn.Module):
            def __init__(self, parameter):
                super().__init__()
                self.logit_parameter = nn.Parameter(parameter)
            def forward(self, input_ids, attention_mask=None, use_cache=False):
                batch, sequence = input_ids.shape
                logits = self.logit_parameter
                if logits.shape[0] == 1 and batch != 1:
                    logits = logits.expand(batch, -1, -1)
                if logits.shape[1] == 1 and sequence != 1:
                    logits = logits.expand(-1, sequence, -1)
                if logits.shape[:2] != (batch, sequence):
                    raise ValueError("tiny test logits do not align with synthetic Trainer inputs")
                return SimpleNamespace(logits=logits)
        self.module = Module(logits)


class Task98RProductionIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.real_rows, cls.data_identity = validate_frozen_dataset(DATA, MANIFEST)
        cls.padded_rows = with_zero_weight_padding(cls.real_rows, world_size=8)
        cls.dataset = Task98ActionDataset(cls.padded_rows)
        cls.collator = Task98ActionCollator(pad_token_id=0)
        config = validate_task98_sft_config(TASK98_SFT_CONFIG)
        cls.task98_config_sha = config["config_sha256"]

    def _trainer(self, model, dataset=None, collator=None, grad_accum=1, dist_module=None):
        from transformers import TrainingArguments, Trainer
        TrainerClass = make_task98_trainer(Trainer, dist_module=dist_module)
        tmp = tempfile.TemporaryDirectory(prefix="task98r-trainer-cpu-")
        self.addCleanup(tmp.cleanup)
        args = TrainingArguments(
            output_dir=tmp.name, use_cpu=True, per_device_train_batch_size=1,
            gradient_accumulation_steps=grad_accum, num_train_epochs=1, max_steps=-1,
            remove_unused_columns=False, dataloader_num_workers=0,
            save_strategy="no", logging_strategy="no", report_to=[],
        )
        trainer = TrainerClass(
            model=model.module, args=args,
            train_dataset=dataset or self.dataset,
            data_collator=collator or self.collator,
        )
        return trainer

    def test_frozen_data_and_padding_enter_production_dataset(self):
        self.assertEqual(self.data_identity["examples"], 265)
        self.assertEqual(self.data_identity["unique_rollouts"], 48)
        self.assertEqual(self.data_identity["action_tokens"], 26654)
        self.assertEqual(len(self.dataset), 272)
        self.assertEqual(sum(float(self.dataset[i]["sample_weight"]) == 1.0 for i in range(len(self.dataset))), 265)
        self.assertEqual(sum(bool(self.dataset[i]["is_padding"]) for i in range(len(self.dataset))), 7)

    def test_production_dataset_builder_preserves_every_action_and_zero_weight_pad(self):
        dataset, summary = build_task98_training_dataset(self.real_rows, world_size=8)
        self.assertEqual(summary["real_examples"], 265)
        self.assertEqual(summary["padding_rows"], 7)
        self.assertEqual(summary["dataset_rows"], 272)
        self.assertEqual(summary["unique_example_ids"], 272)
        self.assertEqual(summary["action_tokens"], 26654)
        self.assertEqual(sum(sum(row["action_loss_mask"]) for row in self.real_rows), 26654)
        self.assertEqual(len(dataset), 272)

    def test_real_accelerate_shards_and_task98_collator_preserve_all_weights(self):
        import torch
        from torch.utils.data import BatchSampler, DataLoader, RandomSampler
        from accelerate.data_loader import BatchSamplerShard
        all_ids: list[str] = []
        per_rank_batches = []
        global_active_by_step = []
        rank_batches = []
        for rank in range(8):
            generator = torch.Generator().manual_seed(17)
            sampler = RandomSampler(range(len(self.dataset)), generator=generator)
            batch_sampler = BatchSampler(sampler, batch_size=1, drop_last=False)
            shard = BatchSamplerShard(
                batch_sampler, num_processes=8, process_index=rank,
                split_batches=False, even_batches=True,
            )
            loader = DataLoader(self.dataset, batch_sampler=shard, collate_fn=self.collator)
            batches = list(loader)
            rank_batches.append(batches)
            per_rank_batches.append(len(batches))
            self.assertEqual(len(batches), 34)
            for batch in batches:
                self.assertEqual(batch["task98_sample_weight"].shape, (1,))
                self.assertEqual(batch["task98_is_padding"].shape, (1,))
                self.assertEqual(len(batch["task98_example_ids"]), 1)
                all_ids.extend(batch["task98_example_ids"])
        self.assertEqual(len(all_ids), 272)
        self.assertEqual(len(set(all_ids)), 272)
        weights_by_step = [
            sum(float(rank_batches[rank][step]["task98_sample_weight"][0])
                for rank in range(8))
            for step in range(34)
        ]
        global_active_by_step.extend(weights_by_step)
        self.assertEqual(len(global_active_by_step), 34)
        self.assertTrue(all(active > 0 for active in global_active_by_step))
        self.assertEqual(sum(global_active_by_step), 265)
        self.assertEqual(per_rank_batches, [34] * 8)
        self.assertFalse(torch.cuda.is_initialized())

    def test_actual_transformers_trainer_dataloader_keeps_custom_weights(self):
        import torch
        from transformers import Trainer
        # A tiny CPU-only fake module allows the actual HF Trainer data path.
        fake = TinyModel(torch.zeros((1, 2, 4), dtype=torch.float32))
        trainer = self._trainer(fake)
        loader = trainer.get_train_dataloader()
        seen = []
        weights = []
        padding = []
        for batch in loader:
            seen.extend(batch["task98_example_ids"])
            weights.extend(batch["task98_sample_weight"].tolist())
            padding.extend(batch["task98_is_padding"].tolist())
        self.assertEqual(len(loader), 272)
        self.assertEqual(len(seen), 272)
        self.assertEqual(len(set(seen)), 272)
        self.assertEqual(sum(weight == 1.0 for weight in weights), 265)
        self.assertEqual(sum(weight == 0.0 for weight in weights), 7)
        self.assertEqual(sum(bool(flag) for flag in padding), 7)
        self.assertIsNone(getattr(trainer, "optimizer", None))
        self.assertFalse(torch.cuda.is_initialized())

    def test_all_seven_padding_rows_have_zero_gradient_through_actual_trainer_loader_and_loss(self):
        import torch
        from task98_sft_batch import with_zero_weight_padding

        real = dict(self.real_rows[0])
        # Keep the real Action mask/sequence lengths but map vocabulary IDs to
        # a tiny synthetic vocabulary so no production model or large logits
        # tensor is needed for the end-to-end loss-path gradient check.
        mapped_ids = [int(token) % 15 + 1 for token in real["input_ids"]]
        real["input_ids"] = mapped_ids
        real["labels"] = [mapped_ids[i] if int(real["action_loss_mask"][i]) else -100
                          for i in range(len(mapped_ids))]
        synthetic_rows = with_zero_weight_padding([real], world_size=8)
        tiny_dataset = Task98ActionDataset(synthetic_rows)

        class CpuDistributedDenominator:
            class ReduceOp:
                SUM = object()
            @staticmethod
            def is_available(): return True
            @staticmethod
            def is_initialized(): return True
            @staticmethod
            def get_world_size(): return 8
            @staticmethod
            def all_reduce(tensor, op=None):
                tensor.fill_(1.0)  # one active row in the simulated global batch

        width = len(mapped_ids)
        logits = torch.nn.Parameter(torch.randn((1, 1, 16), dtype=torch.float32))
        fake = TinyModel(logits)
        trainer = self._trainer(fake, dataset=tiny_dataset, dist_module=CpuDistributedDenominator)
        loader = trainer.get_train_dataloader()
        active_count = pad_count = 0
        for batch in loader:
            self.assertEqual(batch["input_ids"].shape[0], 1)
            loss = trainer.compute_loss(fake.module, batch)
            self.assertTrue(torch.isfinite(loss).item())
            fake.module.zero_grad(set_to_none=True)
            loss.backward()
            grad = fake.module.logit_parameter.grad
            weight = float(batch["task98_sample_weight"][0])
            if weight == 0.0:
                pad_count += 1
                self.assertEqual(float(grad.abs().sum()), 0.0)
            else:
                active_count += 1
                self.assertGreater(float(grad.abs().sum()), 0.0)
        self.assertEqual(active_count, 1)
        self.assertEqual(pad_count, 7)
        self.assertIsNone(getattr(trainer, "optimizer", None))
        self.assertFalse(torch.cuda.is_initialized())

    def test_update_count_comes_from_hf_trainer_resolution_on_actual_shard(self):
        import torch
        from torch.utils.data import BatchSampler, DataLoader, RandomSampler
        from accelerate.data_loader import BatchSamplerShard
        fake = TinyModel(torch.zeros((1, 2, 4), dtype=torch.float32))
        trainer = self._trainer(fake)
        sampler = RandomSampler(range(len(self.dataset)), generator=torch.Generator().manual_seed(17))
        shard = BatchSamplerShard(BatchSampler(sampler, batch_size=1, drop_last=False),
                                  num_processes=8, process_index=0,
                                  split_batches=False, even_batches=True)
        rank_loader = DataLoader(self.dataset, batch_sampler=shard, collate_fn=self.collator)
        plan = make_resolved_training_plan(trainer, rank_loader)
        self.assertEqual(plan["train_dataloader_steps"], 34)
        self.assertEqual(plan["gradient_accumulation_steps"], 1)
        self.assertEqual(plan["updates_per_epoch"], 34)
        self.assertEqual(plan["optimizer_updates_per_epoch"], 34)
        self.assertEqual(plan["scheduler_steps"], 34)
        self.assertEqual(plan["max_steps"], 34)
        self.assertIn("set_initial_training_values", plan["update_count_source"])
        self.assertFalse(torch.cuda.is_initialized())

    def test_resolved_update_count_changes_with_actual_gradient_accumulation(self):
        import torch
        from torch.utils.data import BatchSampler, DataLoader, RandomSampler
        from accelerate.data_loader import BatchSamplerShard
        fake = TinyModel(torch.zeros((1, 1, 4), dtype=torch.float32))
        trainer = self._trainer(fake, grad_accum=2)
        sampler = RandomSampler(range(len(self.dataset)), generator=torch.Generator().manual_seed(17))
        shard = BatchSamplerShard(BatchSampler(sampler, batch_size=1, drop_last=False),
                                  num_processes=8, process_index=0,
                                  split_batches=False, even_batches=True)
        rank_loader = DataLoader(self.dataset, batch_sampler=shard, collate_fn=self.collator)
        plan = make_resolved_training_plan(trainer, rank_loader)
        self.assertEqual(plan["train_dataloader_steps"], 34)
        self.assertEqual(plan["gradient_accumulation_steps"], 2)
        self.assertEqual(plan["optimizer_updates_per_epoch"], 17)
        self.assertEqual(plan["scheduler_steps"], 17)
        self.assertFalse(torch.cuda.is_initialized())

    @unittest.skipUnless(TASK86_SFT_RUNNER.is_file(), "pinned Task86 runner only exists on lh4090-node031")
    def test_task98_loss_matches_frozen_task86_action_only_loss(self):
        import torch
        from task98_sft_runtime import task98_action_only_loss
        from task98_identity import TASK86_SFT_RUNNER_SHA256, sha256_file
        self.assertEqual(sha256_file(TASK86_SFT_RUNNER), TASK86_SFT_RUNNER_SHA256)
        spec = importlib.util.spec_from_file_location("task86_loss_reference_task98r", TASK86_SFT_RUNNER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        logits_a = torch.randn((2, 5, 11), dtype=torch.float32, requires_grad=True)
        logits_b = logits_a.detach().clone().requires_grad_(True)
        labels = torch.tensor([[-100, 2, 3, -100, 4], [-100, 1, -100, 5, 6]])
        weights = torch.tensor([1.0, 0.0], dtype=torch.float32)
        actual = task98_action_only_loss(logits_a, labels, weights, 1, 1)
        reference = module.action_only_loss(logits_b, labels, weights, 1, 1)
        actual_grad = torch.autograd.grad(actual, logits_a)[0]
        reference_grad = torch.autograd.grad(reference, logits_b)[0]
        self.assertTrue(torch.allclose(actual, reference, atol=0.0, rtol=0.0))
        self.assertTrue(torch.equal(actual_grad, reference_grad))
        self.assertEqual(float(actual_grad[1].abs().sum()), 0.0)
        self.assertFalse(torch.cuda.is_initialized())

    def _synthetic_receipts(self):
        fixture_config = TASK98R_RUNTIME.parent / "tests/fixtures/m0_qwen3_config.json"
        config_bytes = fixture_config.read_bytes().rstrip(b"\n")
        from task98_identity import M0_CONFIG_SHA256
        self.assertEqual(__import__("hashlib").sha256(config_bytes).hexdigest(), M0_CONFIG_SHA256)
        tmp = tempfile.TemporaryDirectory(prefix="task98r-synthetic-artifacts-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        adapter_root = root / "adapter"
        adapter_root.mkdir()
        (adapter_root / "adapter_model.safetensors").write_bytes(b"synthetic-adapter-only")
        adapter_identity = artifact_tree_identity(adapter_root)
        model_root = root / "M2-prime"
        model_root.mkdir()
        (model_root / "config.json").write_bytes(config_bytes)
        (model_root / "model-00001.safetensors").write_bytes(b"synthetic-weight-shard")
        model_identity = artifact_tree_identity(model_root)
        sft = {
            "status": SFT_COMPLETE,
            "base_model_tree_sha256": M0_TREE_SHA256,
            "base_model_receipt_sha256": M0_RECEIPT_SHA256,
            "base_model_config_sha256": M0_CONFIG_SHA256,
            "dataset_sha256": DATASET_SHA256,
            "data_manifest_sha256": MANIFEST_SHA256,
            "task98_sft_config_sha256": self.task98_config_sha,
            "adapter_root": str(adapter_root),
            "adapter_tree_hash_algorithm": TREE_HASH_ALGORITHM,
            "adapter_tree_sha256": adapter_identity["tree_sha256"],
            "real_action_examples": 265,
            "unique_rollouts": 48,
            "task_coverage": 10,
            "padding_rows": 7,
            "optimizer_updates": 34,
            "optimizer_update_source": "installed_Transformers_Trainer_resolution",
        }
        merge = {
            "status": MERGE_COMPLETE,
            "sft_receipt_sha256": canonical_sha(sft),
            "base_model_tree_sha256": M0_TREE_SHA256,
            "dataset_sha256": DATASET_SHA256,
            "task98_sft_config_sha256": self.task98_config_sha,
            "m2prime_tree_hash_algorithm": TREE_HASH_ALGORITHM,
            "m2prime_tree_sha256": model_identity["tree_sha256"],
            "m2prime_config_sha256": M0_CONFIG_SHA256,
            "m2prime_model_root": str(model_root),
        }
        receipt = build_m2prime_receipt(sft, merge, task98_sft_config_sha256=self.task98_config_sha)
        return sft, merge, receipt

    def _synthetic_grpo_completion(self, m2prime=None):
        if m2prime is None:
            _, _, m2prime = self._synthetic_receipts()
        initializer_plan = {"initializer": {
            "model_role": "TASK98_M2_PRIME",
            "model_root": m2prime["m2prime_model_root"],
            "model_tree_sha256": m2prime["m2prime_tree_sha256"],
            "model_config_sha256": m2prime["m2prime_config_sha256"],
            "m2prime_receipt_sha256": canonical_sha(m2prime),
            "task98_sft_config_sha256": self.task98_config_sha,
        }}
        final_root = Path(m2prime["m2prime_model_root"]).parent / "GRPO-final"
        final_root.mkdir()
        config_bytes = (TASK98R_RUNTIME.parent / "tests/fixtures/m0_qwen3_config.json").read_bytes().rstrip(b"\n")
        (final_root / "config.json").write_bytes(config_bytes)
        (final_root / "model-00001.safetensors").write_bytes(b"synthetic-grpo-final-shard")
        final_tree = artifact_tree_identity(final_root)
        final_receipt_sha = "d" * 64
        final_identity = {
            "model_role": "TASK98_GRPO_FINAL",
            "model_root": str(final_root.resolve()),
            "model_tree_sha256": final_tree["tree_sha256"],
            "model_config_sha256": M0_CONFIG_SHA256,
            "model_receipt_sha256": final_receipt_sha,
        }
        grpo = {
            "status": "TASK98_GRPO_COMPLETE",
            "initializer_plan": initializer_plan,
            "m2prime_receipt": m2prime,
            "m2prime_receipt_sha256": canonical_sha(m2prime),
            "applied_global_updates": 5,
            "fresh_rollouts": 80,
            "final_model_identity": final_identity,
        }
        validate_grpo_completion_receipt(grpo)
        return grpo, m2prime

    def _synthetic_m0(self):
        tmp = tempfile.TemporaryDirectory(prefix="task98r-synthetic-m0-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "frozen-m0"
        root.mkdir()
        fixture_config = TASK98R_RUNTIME.parent / "tests/fixtures/m0_qwen3_config.json"
        config_bytes = fixture_config.read_bytes().rstrip(b"\n")
        names = [
            "config.json", "added_tokens.json", "chat_template.jinja",
            "generation_config.json", "merges.txt",
            "model-00001-of-00004.safetensors", "model-00002-of-00004.safetensors",
            "model-00003-of-00004.safetensors", "model-00004-of-00004.safetensors",
            "model.safetensors.index.json", "special_tokens_map.json", "tokenizer.json",
            "tokenizer_config.json", "vocab.json",
        ]
        rows = []
        for index, name in enumerate(names):
            payload = config_bytes if name == "config.json" else f"synthetic-m0-{index}".encode()
            path = root / name
            path.write_bytes(payload)
            rows.append({
                "path": name,
                "size_bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            })
        tree_sha = canonical_sha(rows)
        receipt_path = Path(tmp.name) / "m0-receipt.json"
        receipt = {
            "status": "RECOVERED_BY_POSTEXPORT_VALIDATION",
            "final_path": str(root.resolve()),
            "final_tree_inventory_sha256": tree_sha,
            "final_files": rows,
        }
        receipt_path.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n",
                                encoding="utf-8")
        config_path = root / "config.json"
        return {
            "root": root,
            "receipt_path": receipt_path,
            "config_path": config_path,
            "tree_sha256": tree_sha,
            "receipt_sha256": sha256_file(receipt_path),
            "config_sha256": hashlib.sha256(config_bytes).hexdigest(),
        }

    @staticmethod
    def _patch_synthetic_m0_constants(m0):
        from contextlib import ExitStack
        stack = ExitStack()
        for module in (task98_identity_module, task98_provenance_module):
            stack.enter_context(patch.object(module, "M0_TREE_SHA256", m0["tree_sha256"]))
            stack.enter_context(patch.object(module, "M0_RECEIPT_SHA256", m0["receipt_sha256"]))
            stack.enter_context(patch.object(module, "M0_CONFIG_SHA256", m0["config_sha256"]))
        return stack

    def _validate_m0_binding(self, m0, *, root=None, receipt_path=None, config_path=None):
        root = Path(root or m0["root"])
        return validate_evaluation_model_binding(
            model_role="M0",
            model_root=str(root.resolve(strict=False)),
            model_tree_sha256=m0["tree_sha256"],
            model_config_sha256=m0["config_sha256"],
            model_receipt_sha256=m0["receipt_sha256"],
            grpo_identity={},
            model_receipt_path=Path(receipt_path or m0["receipt_path"]),
            model_config_path=Path(config_path or m0["config_path"]),
        )

    def test_eval_plan_binds_and_revalidates_m0_receipt_config_and_root(self):
        m0 = self._synthetic_m0()
        # Keep this test focused on M0 path propagation; GRPO receipt validation
        # has separate unmocked transition tests above.
        grpo = {"status": "synthetic-GRPO-receipt-for-M0-plan-path-test"}
        with self._patch_synthetic_m0_constants(m0), patch.object(
                task98_provenance_module, "validate_grpo_completion_receipt", return_value={}):
            self._validate_m0_binding(m0)
            free = EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES + 1000
            identity = {
                "manifest_sha256": DEV40_MANIFEST_SHA256,
                "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
                "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256,
            }
            with tempfile.TemporaryDirectory(prefix="task98r-m0-plan-") as tmp:
                root = Path(tmp)
                path, digest, _ = self._persist_eval_preflight(root, free=free)
                args = {
                    "model_role": "M0",
                    "model_root": str(m0["root"].resolve()),
                    "model_tree_sha256": m0["tree_sha256"],
                    "model_config_sha256": m0["config_sha256"],
                    "model_receipt_sha256": m0["receipt_sha256"],
                    "dev_identity": identity,
                    "preflight_path": path,
                    "evaluation_output_root": root / "dev40-output",
                    "expected_preflight_sha256": digest,
                    "previous_grpo_receipt": grpo,
                    "model_receipt_path": m0["receipt_path"],
                    "model_config_path": m0["config_path"],
                }
                with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                    plan = build_evaluation_plan(**args)
                    self.assertEqual(plan["model_receipt_path"], str(m0["receipt_path"].resolve()))
                    self.assertEqual(plan["model_config_path"], str(m0["config_path"].resolve()))
                    validate_evaluation_plan(plan, previous_grpo_receipt=grpo)
                    Task98Orchestrator.validate_transition(
                        "GRPO_COMPLETE", "EVAL_READY", self._eval_ready_receipt(plan),
                        previous_receipt=grpo)
                    wrong_root_plan = dict(
                        plan, model_root=str((m0["root"].parent / "missing-m0").resolve()))
                    with self.assertRaises(ValueError):
                        validate_evaluation_plan(wrong_root_plan, previous_grpo_receipt=grpo)

    def test_m0_evaluation_binding_rejects_nonexistent_model_directory(self):
        m0 = self._synthetic_m0()
        with self._patch_synthetic_m0_constants(m0):
            with self.assertRaises(ValueError):
                self._validate_m0_binding(m0, root=m0["root"].parent / "missing-m0")

    def test_m0_evaluation_binding_rejects_changed_weight_file(self):
        m0 = self._synthetic_m0()
        with self._patch_synthetic_m0_constants(m0):
            (m0["root"] / "model-00001-of-00004.safetensors").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                self._validate_m0_binding(m0)

    def test_m0_evaluation_binding_rejects_config_outside_frozen_tree(self):
        m0 = self._synthetic_m0()
        with self._patch_synthetic_m0_constants(m0):
            wrong_config = m0["root"].parent / "wrong-config.json"
            wrong_config.write_bytes(m0["config_path"].read_bytes())
            with self.assertRaises(ValueError):
                self._validate_m0_binding(m0, config_path=wrong_config)

    def test_m0_evaluation_binding_rejects_mismatched_receipt(self):
        m0 = self._synthetic_m0()
        with self._patch_synthetic_m0_constants(m0):
            other_receipt = m0["receipt_path"].parent / "other-receipt.json"
            other_receipt.write_text("{}\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                self._validate_m0_binding(m0, receipt_path=other_receipt)

    @unittest.skipUnless(FROZEN_M0_ROOT.is_dir() and FROZEN_M0_RECEIPT.is_file(),
                         "frozen M0 artifact is available only on lh4090-node031")
    def test_actual_frozen_m0_passes_evaluation_identity_binding(self):
        model_root = FROZEN_M0_ROOT.resolve()
        receipt_path = FROZEN_M0_RECEIPT.resolve()
        config_path = model_root / "config.json"
        from task98_identity import verify_m0_tree
        actual = verify_m0_tree(model_root, receipt_path, config_path)
        self.assertEqual(actual["file_count"], 14)
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt.get("final_path"), str(model_root))
        validate_evaluation_model_binding(
            model_role="M0", model_root=str(model_root),
            model_tree_sha256=actual["model_tree_sha256"],
            model_config_sha256=actual["config_sha256"],
            model_receipt_sha256=actual["receipt_sha256"], grpo_identity={},
            model_receipt_path=receipt_path, model_config_path=config_path,
        )

    def test_synthetic_m2prime_receipt_and_grpo_initializer_chain(self):
        sft, merge, receipt = self._synthetic_receipts()
        plan = {"initializer": {
            "model_role": "TASK98_M2_PRIME",
            "model_root": receipt["m2prime_model_root"],
            "model_tree_sha256": receipt["m2prime_tree_sha256"],
            "model_config_sha256": receipt["m2prime_config_sha256"],
            "m2prime_receipt_sha256": canonical_sha(receipt),
            "task98_sft_config_sha256": self.task98_config_sha,
        }}
        verified = Task98Orchestrator.preflight_grpo_initializer(plan, receipt)
        self.assertEqual(verified["model_role"], "TASK98_M2_PRIME")
        bad = {"initializer": dict(plan["initializer"], model_root="/old/task86/m2_terminal_sft_recovery03")}
        with self.assertRaises(ValueError):
            validate_grpo_initializer(bad, receipt)
        wrong_m3 = {"initializer": dict(plan["initializer"], model_root="/old/task88/M3/export")}
        with self.assertRaises(ValueError):
            validate_grpo_initializer(wrong_m3, receipt)
        wrong_model = {"initializer": dict(plan["initializer"], model_tree_sha256=M0_TREE_SHA256)}
        with self.assertRaises(ValueError):
            validate_grpo_initializer(wrong_model, receipt)
        with self.assertRaises(ValueError):
            Task98Orchestrator.preflight_grpo_initializer(plan, {})

        adapter_root = Path(sft["adapter_root"])
        (adapter_root / "adapter_model.safetensors").write_bytes(b"modified synthetic adapter")
        with self.assertRaises(ValueError):
            build_m2prime_receipt(sft, merge, task98_sft_config_sha256=self.task98_config_sha)

        model_root = Path(receipt["m2prime_model_root"])
        (model_root / "model-00001.safetensors").write_bytes(b"modified synthetic shard")
        with self.assertRaises(ValueError):
            validate_grpo_initializer(plan, receipt)

    def test_orchestrator_accepts_only_receipt_bound_sft_merge_grpo_stages(self):
        sft, merge, m2prime_receipt = self._synthetic_receipts()
        expected = {"task98_sft_config_sha256": self.task98_config_sha}
        Task98Orchestrator.validate_transition(
            "PREFLIGHT", "SFT_COMPLETE", sft, expected_bindings=expected)
        Task98Orchestrator.validate_transition(
            "SFT_COMPLETE", "M2_PRIME_MERGED", merge,
            previous_receipt=sft, expected_bindings=expected)
        grpo_receipt, _ = self._synthetic_grpo_completion(m2prime_receipt)
        Task98Orchestrator.validate_transition(
            "M2_PRIME_MERGED", "GRPO_COMPLETE", grpo_receipt,
            previous_receipt=m2prime_receipt)
        with self.assertRaises(ValueError):
            Task98Orchestrator.validate_transition(
                "M2_PRIME_MERGED", "GRPO_COMPLETE",
                dict(grpo_receipt, applied_global_updates=4),
                previous_receipt=m2prime_receipt)

    def test_orchestrator_dry_run_creates_no_claim_and_cannot_dispatch(self):
        with tempfile.TemporaryDirectory(prefix="task98r-no-claim-") as tmp:
            root = Path(tmp)
            claim = root / "status/TASK98_TRAINING_CLAIM.json"
            output = root / "runs/fresh"
            called = []
            plan = Task98Orchestrator(claim_path=claim, output_root=output).preview(
                validated_bindings={
                    "dataset_sha256": DATASET_SHA256,
                    "data_manifest_sha256": MANIFEST_SHA256,
                    "m0_tree_sha256": M0_TREE_SHA256,
                    "m0_receipt_sha256": M0_RECEIPT_SHA256,
                    "m0_config_sha256": M0_CONFIG_SHA256,
                    "task98_sft_config_sha256": self.task98_config_sha,
                },
                dispatcher=lambda *a, **k: called.append((a, k)),
            )
            self.assertEqual(plan["status"], "TASK98R_DRY_RUN_PASS")
            self.assertFalse(plan["claim_created"])
            self.assertFalse(plan["dispatch_called"])
            self.assertEqual(called, [])
            self.assertFalse(claim.exists())
            self.assertFalse(output.exists())
            with self.assertRaises(PermissionError):
                Task98Orchestrator.dispatch()
            with self.assertRaises(PermissionError):
                Task98Orchestrator.create_training_claim_once(
                    claim_path=claim, claim_id="synthetic-no-claim",
                    immutable_binding={"dataset_sha256": DATASET_SHA256},
                    authorization={}, final_gate={"status": "TASK98R_DRY_RUN_PASS"},
                )
            self.assertFalse(claim.exists())

    def test_state_machine_rejects_skipped_stage(self):
        with self.assertRaises(ValueError):
            Task98Orchestrator.validate_transition("PREFLIGHT", "GRPO_COMPLETE", {"status": "GRPO_COMPLETE"})

    def test_stage_transition_rejects_wrong_receipt_status_and_unbound_sft(self):
        with self.assertRaises(ValueError):
            Task98Orchestrator.validate_transition("PREFLIGHT", "SFT_COMPLETE", {"status": "SFT_COMPLETE"})
        with self.assertRaises(ValueError):
            Task98Orchestrator.validate_transition(
                "PREFLIGHT", "SFT_COMPLETE", {"status": SFT_COMPLETE},
                expected_bindings={"task98_sft_config_sha256": self.task98_config_sha},
            )

    @staticmethod
    def _eval_identity():
        return {
            "manifest_sha256": DEV40_MANIFEST_SHA256,
            "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
            "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256,
            "runtime_disk_guard_bytes": DISK_GUARD_BYTES,
            "core_source_disk_guard_bytes": CORE_SOURCE_DISK_GUARD_BYTES,
            "entries": 40, "unique_slots": 40, "task_count": 10,
        }

    @staticmethod
    def _write_json(path: Path, value):
        path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf-8")

    def _persist_eval_preflight(self, root: Path, *, free=None, generated=None):
        import time
        free = free if free is not None else (
            EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES + 1000)
        output_root = root / "dev40-output"
        with patch.object(eval_adapter, "current_free_bytes", return_value=free):
            record = build_resource_preflight(
                manifest_identity=self._eval_identity(),
                evaluation_output_root=output_root,
                generated_unix=time.time() if generated is None else generated)
        path = root / "resource-preflight.json"
        digest = persist_preflight(path, record)
        return path, digest, free

    def test_eval_disk_preflight_binds_exports_reserve_and_guard(self):
        identity = self._eval_identity()
        free = EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES + 17
        with tempfile.TemporaryDirectory(prefix="task98r-eval-preflight-builder-") as tmp:
            output_root = Path(tmp) / "dev40-output"
            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                record = build_resource_preflight(
                    manifest_identity=identity, evaluation_output_root=output_root,
                    generated_unix=1000)
        self.assertEqual(record["projected_free_bytes"], DISK_GUARD_BYTES + 17)
        with tempfile.TemporaryDirectory(prefix="task98r-eval-preflight-") as tmp:
            root = Path(tmp)
            output_root = root / "dev40-output"
            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                record = build_resource_preflight(
                    manifest_identity=identity, evaluation_output_root=output_root,
                    generated_unix=1000)
            path = root / "preflight.json"
            persist_preflight(path, record)
            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                verified = validate_persisted_preflight(
                    path, evaluation_output_root=output_root, now_unix=1100)
            self.assertEqual(verified["dev40_entries"], 40)
            self.assertEqual(len(verified["persisted_file_sha256"]), 64)
            with self.assertRaises(ValueError):
                with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                    validate_persisted_preflight(
                        path, evaluation_output_root=output_root, now_unix=4000)
        with tempfile.TemporaryDirectory() as tmp:
            output_root = Path(tmp) / "dev40-output"
            with patch.object(eval_adapter, "current_free_bytes", return_value=
                              EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES - 1):
                with self.assertRaises(OSError):
                    build_resource_preflight(
                        manifest_identity=identity, evaluation_output_root=output_root)
            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                with self.assertRaises(ValueError):
                    build_resource_preflight(
                        manifest_identity=dict(identity, manifest_sha256="0" * 64),
                        evaluation_output_root=output_root)

    def test_eval_preflight_rejects_lowered_budget_even_with_matching_projection(self):
        identity = self._eval_identity()
        free = EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES + 17
        for field, lowered in (("expected_export_bytes", 1), ("reserve_bytes", 0)):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as tmp:
                path, _, _ = self._persist_eval_preflight(Path(tmp), free=free, generated=1000)
                record = json.loads(path.read_text(encoding="utf-8"))
                record[field] = lowered
                record["projected_free_bytes"] = (
                    record["free_bytes"] - record["expected_export_bytes"] - record["reserve_bytes"])
                self._write_json(path, record)
                with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                    with self.assertRaises(ValueError):
                        validate_persisted_preflight(
                            path, evaluation_output_root=Path(tmp) / "dev40-output", now_unix=1100)
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                with self.assertRaises(ValueError):
                    build_resource_preflight(
                        manifest_identity=identity, evaluation_output_root=Path(tmp) / "dev40-output",
                        expected_export_bytes=1, reserve_bytes=0)

    def test_eval_preflight_rejects_missing_wrong_type_nonfinite_and_future_fields(self):
        import time
        free = EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES + 1000
        mutations = {
            "missing generated time": lambda record: record.pop("generated_unix"),
            "string export bytes": lambda record: record.__setitem__("expected_export_bytes", "32794865824"),
            "boolean reserve": lambda record: record.__setitem__("reserve_bytes", False),
            "future time": lambda record: record.__setitem__("generated_unix", time.time() + 100),
            "infinite time": lambda record: record.__setitem__("generated_unix", float("inf")),
        }
        for label, mutate in mutations.items():
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                path, _, _ = self._persist_eval_preflight(Path(tmp), free=free)
                record = json.loads(path.read_text(encoding="utf-8"))
                mutate(record)
                self._write_json(path, record)
                with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                    with self.assertRaises(ValueError):
                        validate_persisted_preflight(
                            path, evaluation_output_root=Path(tmp) / "dev40-output")

    def test_eval_preflight_rejects_current_disk_below_frozen_budget(self):
        free = EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES + 1000
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _, _ = self._persist_eval_preflight(root, free=free)
            needed = EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES
            with patch.object(eval_adapter, "current_free_bytes", return_value=needed - 1):
                with self.assertRaises(OSError):
                    validate_persisted_preflight(
                        path, evaluation_output_root=root / "dev40-output")

    def _evaluation_plan_args(self, root: Path, preflight_path: Path, digest: str,
                              dev_identity: Mapping[str, Any], *, grpo=None):
        grpo = grpo or self._synthetic_grpo_completion()[0]
        m2prime = grpo["m2prime_receipt"]
        return {
            "model_role": "TASK98_M2_PRIME",
            "model_root": m2prime["m2prime_model_root"],
            "model_tree_sha256": m2prime["m2prime_tree_sha256"],
            "model_config_sha256": m2prime["m2prime_config_sha256"],
            "model_receipt_sha256": canonical_sha(m2prime),
            "dev_identity": dev_identity,
            "preflight_path": preflight_path,
            "evaluation_output_root": root / "dev40-output",
            "expected_preflight_sha256": digest,
            "previous_grpo_receipt": grpo,
        }

    @staticmethod
    def _eval_ready_receipt(plan):
        return {
            "status": "TASK98_EVAL_READY",
            "evaluation_plan": dict(plan),
            "evaluation_plan_sha256": canonical_sha(dict(plan)),
        }

    def test_eval_plan_consumes_real_preflight_and_binds_model_grpo_dev_and_output(self):
        identity = {
            "manifest_sha256": DEV40_MANIFEST_SHA256,
            "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
            "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256,
        }
        free = EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES + 1000
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, digest, _ = self._persist_eval_preflight(root, free=free)
            grpo, _ = self._synthetic_grpo_completion()
            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                plan = build_evaluation_plan(
                    **self._evaluation_plan_args(root, path, digest, identity, grpo=grpo))
            self.assertFalse(plan["evaluation_dispatch"])
            self.assertEqual(plan["resource_preflight_sha256"], digest)
            self.assertEqual(plan["resource_preflight_path"], str(path.resolve()))
            self.assertEqual(plan["evaluation_output_root"], str((root / "dev40-output").resolve()))
            self.assertEqual(plan["previous_grpo_receipt_sha256"], canonical_sha(grpo))

            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                with self.assertRaises(ValueError):
                    build_evaluation_plan(
                        **self._evaluation_plan_args(root, path, "c" * 64, identity, grpo=grpo))
                with self.assertRaises(TypeError):
                    build_evaluation_plan(
                        **self._evaluation_plan_args(
                            root, {"persisted_file_sha256": "c" * 64}, "c" * 64,
                            identity, grpo=grpo))
                with self.assertRaises(ValueError):
                    build_evaluation_plan(**{
                        **self._evaluation_plan_args(root, path, digest, identity, grpo=grpo),
                        "dev_identity": dict(identity, evaluator_core_sha256="0" * 64),
                    })
            needed = EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES
            with patch.object(eval_adapter, "current_free_bytes", return_value=needed - 1):
                with self.assertRaises(OSError):
                    build_evaluation_plan(
                        **self._evaluation_plan_args(root, path, digest, identity, grpo=grpo))

            # The preflight target is disk A. A spacious disk B cannot be supplied as a substitute.
            alternate_parent = root / "alternate-disk"
            alternate_parent.mkdir()
            alternate_output = alternate_parent / "dev40-output"
            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                with self.assertRaises(ValueError):
                    build_evaluation_plan(**{
                        **self._evaluation_plan_args(root, path, digest, identity, grpo=grpo),
                        "evaluation_output_root": alternate_output,
                    })
            with self.assertRaises(TypeError):
                build_evaluation_plan(**{
                    **self._evaluation_plan_args(root, path, digest, identity, grpo=grpo),
                    "filesystem_path": alternate_parent,
                })

            # A changed device identity at the same path also invalidates the preflight.
            actual_snapshot = eval_adapter._evaluation_target_filesystem(root / "dev40-output")
            changed_snapshot = dict(actual_snapshot,
                                    target_filesystem_device_id=actual_snapshot["target_filesystem_device_id"] + 1)
            with patch.object(eval_adapter, "_evaluation_target_filesystem", return_value=changed_snapshot):
                with self.assertRaises(ValueError):
                    validate_persisted_preflight(
                        path, evaluation_output_root=root / "dev40-output")

            # A real on-disk mutation cannot retain the previously bound digest.
            path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                with self.assertRaises(ValueError):
                    build_evaluation_plan(
                        **self._evaluation_plan_args(root, path, digest, identity, grpo=grpo))

    def test_eval_plan_rejects_wrong_grpo_model_identity(self):
        identity = {
            "manifest_sha256": DEV40_MANIFEST_SHA256,
            "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
            "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256,
        }
        free = EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES + 1000
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, digest, _ = self._persist_eval_preflight(root, free=free)
            grpo, _ = self._synthetic_grpo_completion()
            args = self._evaluation_plan_args(root, path, digest, identity, grpo=grpo)
            args["model_tree_sha256"] = "a" * 64
            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                with self.assertRaises(ValueError):
                    build_evaluation_plan(**args)

    def test_eval_target_disk_below_budget_cannot_borrow_space_from_alternate_disk(self):
        needed = EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES
        free = needed + 1000
        identity = {
            "manifest_sha256": DEV40_MANIFEST_SHA256,
            "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
            "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256,
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_parent = root / "target-volume"
            alternate_parent = root / "alternate-volume"
            target_parent.mkdir()
            alternate_parent.mkdir()
            target_output = target_parent / "dev40-output"
            alternate_output = alternate_parent / "dev40-output"
            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                record = build_resource_preflight(
                    manifest_identity=self._eval_identity(),
                    evaluation_output_root=target_output)
            path = root / "resource-preflight.json"
            digest = persist_preflight(path, record)
            grpo, _ = self._synthetic_grpo_completion()
            args = self._evaluation_plan_args(root, path, digest, identity, grpo=grpo)
            args["evaluation_output_root"] = target_output

            def per_volume_free(anchor):
                anchor = Path(anchor).resolve()
                if anchor == target_parent.resolve():
                    return needed - 1
                if anchor == alternate_parent.resolve():
                    return needed + 10 * 1024**3
                raise AssertionError(f"unexpected filesystem probe: {anchor}")

            with patch.object(eval_adapter, "current_free_bytes", side_effect=per_volume_free):
                self.assertGreater(
                    eval_adapter._evaluation_target_filesystem(alternate_output)["free_bytes"], needed)
                with self.assertRaises(OSError):
                    build_evaluation_plan(**args)

    def test_eval_ready_requires_and_validates_previous_grpo_receipt(self):
        needed = EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES
        free = needed + 1000
        identity = {
            "manifest_sha256": DEV40_MANIFEST_SHA256,
            "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
            "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256,
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, digest, _ = self._persist_eval_preflight(root, free=free)
            grpo, _ = self._synthetic_grpo_completion()
            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                plan = build_evaluation_plan(
                    **self._evaluation_plan_args(root, path, digest, identity, grpo=grpo))
                receipt = self._eval_ready_receipt(plan)
                Task98Orchestrator.validate_transition(
                    "GRPO_COMPLETE", "EVAL_READY", receipt, previous_receipt=grpo)

                with self.assertRaises(ValueError):
                    Task98Orchestrator.validate_transition(
                        "GRPO_COMPLETE", "EVAL_READY", receipt)
                forged = dict(grpo, applied_global_updates=4)
                with self.assertRaises(ValueError):
                    Task98Orchestrator.validate_transition(
                        "GRPO_COMPLETE", "EVAL_READY", receipt, previous_receipt=forged)
                forged_status = dict(grpo, status="NOT_GRPO_COMPLETE")
                with self.assertRaises(ValueError):
                    Task98Orchestrator.validate_transition(
                        "GRPO_COMPLETE", "EVAL_READY", receipt, previous_receipt=forged_status)
                altered_predecessor = dict(grpo, audit_note="different completion receipt")
                with self.assertRaises(ValueError):
                    Task98Orchestrator.validate_transition(
                        "GRPO_COMPLETE", "EVAL_READY", receipt,
                        previous_receipt=altered_predecessor)
                bad_plan = dict(plan, model_tree_sha256="e" * 64)
                bad_receipt = self._eval_ready_receipt(bad_plan)
                with self.assertRaises(ValueError):
                    Task98Orchestrator.validate_transition(
                        "GRPO_COMPLETE", "EVAL_READY", bad_receipt, previous_receipt=grpo)
                dispatch_plan = dict(plan, evaluation_dispatch=True)
                with self.assertRaises(ValueError):
                    Task98Orchestrator.validate_transition(
                        "GRPO_COMPLETE", "EVAL_READY", self._eval_ready_receipt(dispatch_plan),
                        previous_receipt=grpo)

                with self.assertRaises(ValueError):
                    Task98Orchestrator.validate_transition(
                        "GRPO_COMPLETE", "EVAL_READY",
                        dict(receipt, evaluation_plan_sha256="f" * 64), previous_receipt=grpo)
                with self.assertRaises(OSError):
                    with patch.object(eval_adapter, "current_free_bytes", return_value=needed - 1):
                        Task98Orchestrator.validate_transition(
                            "GRPO_COMPLETE", "EVAL_READY", receipt, previous_receipt=grpo)

            expired_root = root / "expired"
            expired_root.mkdir()
            expired_path, expired_digest, _ = self._persist_eval_preflight(expired_root, free=free)
            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                expired_plan = build_evaluation_plan(
                    **self._evaluation_plan_args(expired_root, expired_path, expired_digest,
                                                 identity, grpo=grpo))
            expired_record = json.loads(expired_path.read_text(encoding="utf-8"))
            expired_record["generated_unix"] -= PREFLIGHT_MAX_AGE_SECONDS + 1
            self._write_json(expired_path, expired_record)
            expired_plan["resource_preflight_sha256"] = __import__("hashlib").sha256(
                expired_path.read_bytes()).hexdigest()
            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                with self.assertRaises(ValueError):
                    Task98Orchestrator.validate_transition(
                        "GRPO_COMPLETE", "EVAL_READY", self._eval_ready_receipt(expired_plan),
                        previous_receipt=grpo)

    def test_eval_ready_rejects_persisted_preflight_tampering_after_hash_binding(self):
        needed = EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, digest, free = self._persist_eval_preflight(root, free=needed + 1000)
            grpo, _ = self._synthetic_grpo_completion()
            identity = {
                "manifest_sha256": DEV40_MANIFEST_SHA256,
                "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
                "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256,
            }
            with patch.object(eval_adapter, "current_free_bytes", return_value=free):
                plan = build_evaluation_plan(
                    **self._evaluation_plan_args(root, path, digest, identity, grpo=grpo))
                record = json.loads(path.read_text(encoding="utf-8"))
                record["expected_export_bytes"] = 1
                record["reserve_bytes"] = 0
                record["projected_free_bytes"] = record["free_bytes"] - 1
                self._write_json(path, record)
                with self.assertRaises(ValueError):
                    Task98Orchestrator.validate_transition(
                        "GRPO_COMPLETE", "EVAL_READY", self._eval_ready_receipt(plan),
                        previous_receipt=grpo)

    def test_eval_adapter_verifies_source_guard_and_adapter_override_without_import(self):
        with tempfile.TemporaryDirectory(prefix="task98r-core-source-") as tmp:
            core = Path(tmp) / "core.py"
            adapter = Path(tmp) / "adapter.py"
            core.write_text("DISK_GUARD_BYTES = 1_100_000_000_000\n", encoding="utf-8")
            adapter.write_text(
                "EXPECTED_N20_EVAL_CORE_SHA256 = " + repr(EVALUATOR_CORE_SHA256) + "\n"
                "TASK86_EVAL_DISK_GUARD_BYTES = 64 * 1024**3\n"
                "core.DISK_GUARD_BYTES = TASK86_EVAL_DISK_GUARD_BYTES\n"
                "core.run_base()\n", encoding="utf-8")
            self.assertEqual(extract_core_source_guard(core), CORE_SOURCE_DISK_GUARD_BYTES)
            self.assertEqual(extract_effective_guard_from_adapter(adapter), DISK_GUARD_BYTES)
            core.write_text("DISK_GUARD_BYTES = 1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                extract_core_source_guard(core)
            adapter.write_text(
                "EXPECTED_N20_EVAL_CORE_SHA256 = " + repr(EVALUATOR_CORE_SHA256) + "\n"
                "TASK86_EVAL_DISK_GUARD_BYTES = 1\n"
                "core.DISK_GUARD_BYTES = TASK86_EVAL_DISK_GUARD_BYTES\n"
                "core.run_base()\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                extract_effective_guard_from_adapter(adapter)

    def _synthetic_evaluation_completion(self, root: Path):
        manifest_path = root / "dev40-manifest.json"
        entries = [
            {"task_id": f"task-{task:02d}", "eval_seed": 7000 + task,
             "eval_slot": slot}
            for task in range(10) for slot in range(4)
        ]
        manifest_path.write_text(
            json.dumps({"entries": entries}, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        manifest_sha = sha256_file(manifest_path)
        expected_keys = {
            (entry["task_id"], entry["eval_seed"], entry["eval_slot"])
            for entry in entries
        }
        output_root = root / "eval-output"
        preflight_path = root / "resource-preflight.json"
        needed = EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES
        with patch.object(eval_adapter, "DEV40_MANIFEST_SHA256", manifest_sha), \
                patch.object(eval_adapter, "current_free_bytes", return_value=needed + 10_000):
            grpo, _ = self._synthetic_grpo_completion()
            dev_identity = {
                "manifest_sha256": manifest_sha,
                "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
                "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256,
                "runtime_disk_guard_bytes": DISK_GUARD_BYTES,
                "core_source_disk_guard_bytes": CORE_SOURCE_DISK_GUARD_BYTES,
                "entries": 40, "unique_slots": 40, "task_count": 10,
            }
            preflight_record = build_resource_preflight(
                manifest_identity=dev_identity,
                evaluation_output_root=output_root,
            )
            preflight_sha = persist_preflight(preflight_path, preflight_record)
            m2prime = grpo["m2prime_receipt"]
            plan = build_evaluation_plan(
                model_role="TASK98_M2_PRIME",
                model_root=m2prime["m2prime_model_root"],
                model_tree_sha256=m2prime["m2prime_tree_sha256"],
                model_config_sha256=m2prime["m2prime_config_sha256"],
                model_receipt_sha256=canonical_sha(m2prime),
                dev_identity=dev_identity,
                preflight_path=preflight_path,
                evaluation_output_root=output_root,
                expected_preflight_sha256=preflight_sha,
                previous_grpo_receipt=grpo,
            )
            ready = self._eval_ready_receipt(plan)
            Task98Orchestrator.validate_transition(
                "GRPO_COMPLETE", "EVAL_READY", ready, previous_receipt=grpo,
            )
            plan_sha = canonical_sha(plan)
            grpo_sha = canonical_sha(grpo)
            binding = {
                "evaluation_plan_sha256": plan_sha,
                "grpo_completion_receipt_sha256": grpo_sha,
                "model_role": plan["model_role"],
                "model_tree_sha256": plan["model_tree_sha256"],
                "dev40_manifest_sha256": plan["dev40_manifest_sha256"],
                "evaluation_output_root": plan["evaluation_output_root"],
            }
            authorization = {
                "status": "TASK98_DEV40_EVALUATION_MODEL_CALL_AUTHORIZED",
                "evaluation_enabled": True,
            }
            final_gate = {
                "status": "TASK98_EVAL_PRECLAIM_ALL_GATES_PASS",
                "claim_absent": True,
                "output_root_absent": True,
                "immutable_binding": binding,
                "model_loads": 0, "generation": 0,
                "optimizer_updates": 0, "evaluation": 0,
            }
            claim_path = root / "claims/evaluation.json"
            claim_sha = create_evaluation_claim_once(
                claim_path=claim_path,
                claim_id="synthetic-test-only",
                plan=plan,
                previous_grpo_receipt=grpo,
                authorization=authorization,
                final_gate=final_gate,
            )

        output_root.mkdir()
        rows = [
            {"task_id": task, "eval_seed": seed, "eval_slot": slot,
             "success": slot == 0}
            for task, seed, slot in sorted(expected_keys)
        ]
        ledger_path = output_root / "trajectory-ledger.jsonl"
        ledger_path.write_text(
            "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
            encoding="utf-8",
        )
        receipt = {
            "schema": "task98_eval_completion_receipt_v1",
            "status": "TASK98_EVALUATION_COMPLETE",
            "evaluation_plan_sha256": plan_sha,
            "grpo_completion_receipt_sha256": grpo_sha,
            "model_role": plan["model_role"],
            "model_root": plan["model_root"],
            "model_tree_sha256": plan["model_tree_sha256"],
            "model_config_sha256": plan["model_config_sha256"],
            "model_receipt_sha256": plan["model_receipt_sha256"],
            "dev40_manifest_sha256": manifest_sha,
            "evaluator_core_sha256": plan["evaluator_core_sha256"],
            "evaluator_adapter_sha256": plan["evaluator_adapter_sha256"],
            "evaluation_output_root": str(output_root.resolve()),
            "evaluation_claim_path": str(claim_path.resolve()),
            "evaluation_claim_sha256": claim_sha,
            "dev40_manifest_path": str(manifest_path.resolve()),
            "trajectory_ledger_path": str(ledger_path.resolve()),
            "trajectory_ledger_sha256": sha256_file(ledger_path),
            "completed_slots": 40,
            "success_count": 10,
            "generation_requests": 40,
            "optimizer_updates": 0,
            "training_rollouts": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
        }
        return receipt, ready, grpo, manifest_sha

    def test_eval_complete_validates_claim_manifest_ledger_and_grpo_chain(self):
        with tempfile.TemporaryDirectory(prefix="task98r-eval-complete-") as tmp:
            receipt, ready, grpo, manifest_sha = self._synthetic_evaluation_completion(Path(tmp))
            with patch.object(eval_adapter, "DEV40_MANIFEST_SHA256", manifest_sha):
                result = validate_evaluation_completion_receipt(
                    receipt, eval_ready_receipt=ready, previous_grpo_receipt=grpo,
                )
                self.assertEqual(result["status"], "TASK98_EVALUATION_RECEIPT_VERIFIED")
                self.assertEqual(result["completed_slots"], 40)
                self.assertEqual(result["success_count"], 10)
                Task98Orchestrator.validate_transition(
                    "EVAL_READY", "EVAL_COMPLETE", receipt,
                    previous_receipt=ready,
                    expected_bindings={"grpo_receipt": grpo},
                )
                with self.assertRaises(ValueError):
                    Task98Orchestrator.validate_transition(
                        "GRPO_COMPLETE", "EVAL_COMPLETE", receipt,
                        previous_receipt=ready,
                        expected_bindings={"grpo_receipt": grpo},
                    )

    def test_eval_complete_rejects_duplicate_slot_even_with_updated_file_hash(self):
        with tempfile.TemporaryDirectory(prefix="task98r-eval-ledger-negative-") as tmp:
            receipt, ready, grpo, manifest_sha = self._synthetic_evaluation_completion(Path(tmp))
            ledger_path = Path(receipt["trajectory_ledger_path"])
            rows = [json.loads(line) for line in ledger_path.read_text(encoding="utf-8").splitlines()]
            rows[-1] = dict(rows[0])
            ledger_path.write_text(
                "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
                encoding="utf-8",
            )
            receipt["trajectory_ledger_sha256"] = sha256_file(ledger_path)
            with patch.object(eval_adapter, "DEV40_MANIFEST_SHA256", manifest_sha):
                with self.assertRaises(ValueError):
                    validate_evaluation_completion_receipt(
                        receipt, eval_ready_receipt=ready, previous_grpo_receipt=grpo,
                    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
