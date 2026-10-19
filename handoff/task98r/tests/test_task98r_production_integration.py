from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace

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
from task98_identity import (
    DATASET_SHA256, MANIFEST_SHA256, M0_CONFIG_SHA256, M0_RECEIPT_SHA256,
    M0_TREE_SHA256, canonical_sha, validate_task98_sft_config,
)
from task98_provenance import (
    MERGE_COMPLETE, SFT_COMPLETE, TREE_HASH_ALGORITHM,
    artifact_tree_identity, build_m2prime_receipt, validate_grpo_initializer,
)
from task98_orchestrator import Task98Orchestrator
from task98_eval_adapter import (
    DEV40_MANIFEST_SHA256, EVALUATOR_CORE_SHA256, EVALUATOR_ADAPTER_SHA256,
    DISK_GUARD_BYTES, CORE_SOURCE_DISK_GUARD_BYTES,
    EVALUATOR_RESERVE_BYTES, EXPECTED_CHAIN_EXPORT_BYTES,
    build_evaluation_plan, build_resource_preflight,
    extract_core_source_guard, extract_effective_guard_from_adapter,
    validate_persisted_preflight,
)


DATA = Path(os.environ.get("TASK98_DATASET", REPO / "handoff/task98/fixtures/task97_sft_examples.jsonl"))
MANIFEST = Path(os.environ.get("TASK98_DATA_MANIFEST", REPO / "handoff/task98/fixtures/task97_sft_data_manifest.json"))
TASK98_SFT_CONFIG = TASK98R_RUNTIME.parent / "config/task98_sft_config.json"
TASK86_SFT_RUNNER = Path(os.environ.get(
    "TASK86_SFT_RUNNER",
    "/mnt/data/ywj/task86_sft_grpo_20261018/scripts/handoff/task86/recovery03/task86_train_sft_recovery03.py",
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
        initializer_plan = {"initializer": {
            "model_role": "TASK98_M2_PRIME",
            "model_root": m2prime_receipt["m2prime_model_root"],
            "model_tree_sha256": m2prime_receipt["m2prime_tree_sha256"],
            "model_config_sha256": m2prime_receipt["m2prime_config_sha256"],
            "m2prime_receipt_sha256": canonical_sha(m2prime_receipt),
            "task98_sft_config_sha256": self.task98_config_sha,
        }}
        grpo_receipt = {
            "status": "TASK98_GRPO_COMPLETE",
            "initializer_plan": initializer_plan,
            "m2prime_receipt_sha256": canonical_sha(m2prime_receipt),
            "applied_global_updates": 5,
            "fresh_rollouts": 80,
        }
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

    def test_eval_disk_preflight_binds_exports_reserve_and_guard(self):
        identity = {
            "manifest_sha256": DEV40_MANIFEST_SHA256,
            "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
            "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256,
            "runtime_disk_guard_bytes": DISK_GUARD_BYTES,
            "core_source_disk_guard_bytes": CORE_SOURCE_DISK_GUARD_BYTES,
            "entries": 40, "unique_slots": 40, "task_count": 10,
        }
        free = EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES + 17
        record = build_resource_preflight(manifest_identity=identity, free_bytes=free, generated_unix=1000)
        self.assertEqual(record["projected_free_bytes"], DISK_GUARD_BYTES + 17)
        with tempfile.TemporaryDirectory(prefix="task98r-eval-preflight-") as tmp:
            path = Path(tmp) / "preflight.json"
            from task98_eval_adapter import persist_preflight
            persist_preflight(path, record)
            verified = validate_persisted_preflight(path, current_free=free, now_unix=1100)
            self.assertEqual(verified["dev40_entries"], 40)
            self.assertEqual(len(verified["persisted_file_sha256"]), 64)
            with self.assertRaises(ValueError):
                validate_persisted_preflight(path, current_free=free, now_unix=4000)
        with self.assertRaises(OSError):
            build_resource_preflight(manifest_identity=identity,
                                     free_bytes=EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES + DISK_GUARD_BYTES - 1)
        with self.assertRaises(ValueError):
            build_resource_preflight(manifest_identity=dict(identity, manifest_sha256="0" * 64), free_bytes=free)

    def test_eval_plan_rejects_wrong_manifest_or_evaluator_binding(self):
        preflight = {
            "dev40_manifest_sha256": DEV40_MANIFEST_SHA256,
            "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
            "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256,
            "disk_guard_bytes": DISK_GUARD_BYTES,
            "core_source_disk_guard_bytes": CORE_SOURCE_DISK_GUARD_BYTES,
            "persisted_file_sha256": "c" * 64,
        }
        identity = {"manifest_sha256": DEV40_MANIFEST_SHA256,
                    "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
                    "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256}
        plan = build_evaluation_plan(
            model_role="TASK98_M2_PRIME", model_root="/synthetic/m2prime",
            model_tree_sha256="a" * 64, model_config_sha256=M0_CONFIG_SHA256,
            model_receipt_sha256="b" * 64, dev_identity=identity, preflight=preflight,
        )
        self.assertFalse(plan["evaluation_dispatch"])
        with self.assertRaises(ValueError):
            build_evaluation_plan(
                model_role="TASK98_M2_PRIME", model_root="/synthetic/m2prime",
                model_tree_sha256="a" * 64, model_config_sha256=M0_CONFIG_SHA256,
                model_receipt_sha256="b" * 64,
                dev_identity=dict(identity, evaluator_core_sha256="0" * 64), preflight=preflight,
            )
        with self.assertRaises(ValueError):
            build_evaluation_plan(
                model_role="TASK98_M2_PRIME", model_root="/synthetic/m2prime",
                model_tree_sha256="a" * 64, model_config_sha256=M0_CONFIG_SHA256,
                model_receipt_sha256="b" * 64,
                dev_identity=dict(identity, evaluator_adapter_sha256="0" * 64), preflight=preflight,
            )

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
