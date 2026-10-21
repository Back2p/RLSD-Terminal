from __future__ import annotations

import copy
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
TASK98_RUNTIME = ROOT / "handoff/task98/runtime"
TASK98R_RUNTIME = ROOT / "handoff/task98r/runtime"
for path in (TASK98_RUNTIME, TASK98R_RUNTIME):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from task98_executor_common import (
    CLAIM_SCHEMA, CLAIM_STAGES, append_jsonl_fsync, canonical_bytes,
    sha256_file, validate_training_claim, write_json_exclusive,
)
from task98_identity import (
    DATASET_SHA256, MANIFEST_SHA256, M0_CONFIG_SHA256, M0_RECEIPT_SHA256,
    M0_TREE_SHA256,
)
from task98_provenance import TREE_HASH_ALGORITHM, artifact_tree_identity
from task98_sft_executor import (
    EXPECTED_UPDATES, SFT_ONLY_RECEIPT_NAME, SFT_ONLY_RUN_STARTED_NAME,
    SFTPaths, _append_resolved_plan_event, _make_optimizer_apply_audit, _validate_stage_configs,
    execute_sft_only_worker, make_training_arguments,
)
from task98_sft_only_claim import (
    SFT_ONLY_AUTHORIZED_STAGES, SFT_ONLY_CLAIM_CONSUMED_SCHEMA,
    SFT_ONLY_CLAIM_SCHEMA,
    SFT_ONLY_CLAIM_SHA_ENV, SFT_ONLY_COMPLETE, SFT_ONLY_RECEIPT_SCHEMA,
    build_sft_only_binding, consumed_marker_path, runtime_file_identity,
    validate_sft_only_claim, validate_sft_only_completion_receipt,
)
from task98_sft_runtime import build_task98_training_dataset
from task98_sft_batch import with_zero_weight_padding
from task98_sft_only_launcher import (
    build_torchrun_command, check_live_resources, initialize_sft_only_attempt_once,
    resolve_actual_trainer_plan_cpu, terminate_owned_process_group,
)


def synthetic_binding(run_root: Path) -> dict:
    return {
        "dataset_sha256": DATASET_SHA256,
        "data_manifest_sha256": MANIFEST_SHA256,
        "dataset_path": "/frozen/task97.jsonl",
        "manifest_path": "/frozen/task97.manifest.json",
        "m0_tree_sha256": M0_TREE_SHA256,
        "m0_receipt_sha256": M0_RECEIPT_SHA256,
        "m0_config_sha256": M0_CONFIG_SHA256,
        "m0_model_root": "/frozen/M0",
        "task98_sft_config_sha256": "1" * 64,
        "task86_parent_sft_config_sha256": "2" * 64,
        "task109_sft_stage_config_sha256": "3" * 64,
        "task98_sft_executor_sha256": "4" * 64,
        "task98_executor_common_sha256": "5" * 64,
        "task98_sft_runtime_sha256": "6" * 64,
        "source_commit_sha": "a" * 40,
        "runtime_files": {"executor.py": "7" * 64},
        "runtime_bundle_sha256": "8" * 64,
        "dependency_manifest_sha256": "9" * 64,
        "dependency_versions": {"python": "3.12.14", "torch": "2.7.0+cu128"},
        "dependency_module_bundle_sha256": "b" * 64,
        "seed": 17,
        "world_size": 8,
        "task98_run_root": str(run_root.resolve(strict=False)),
    }


def synthetic_claim(claim_id: str, binding: dict) -> dict:
    return {
        "schema": SFT_ONLY_CLAIM_SCHEMA,
        "contract_version": 1,
        "claim_id": claim_id,
        "authorized_stages": ["SFT"],
        "one_shot": {"max_attempts": 1, "retry": False, "resume": False},
        "binding": binding,
        "authorization": {"authorization_id": "SUP-110-CPU-FIXTURE", "approved_by": "test-only"},
        "resource_authorization": {
            "owner": "ywj", "exclusive": True,
            "gpu_uuids": [f"GPU-synthetic-{i}" for i in range(8)],
        },
    }


def persist_claim(path: Path, value: dict) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_bytes(value))
    return sha256_file(path)


def tiny_rows(count: int = 265) -> list[dict]:
    rows = []
    for index in range(count):
        ids = [1, (index % 10) + 2, 1]
        rows.append({
            "example_id": f"synthetic-{index:04d}",
            "input_ids": ids,
            "labels": [-100, ids[1], -100],
            "action_loss_mask": [0, 1, 0],
            "attention_mask": [1, 1, 1],
            "task98_sample_weight": 1.0,
            "task98_padding": False,
        })
    return rows


def make_sft_only_receipt(root: Path) -> tuple[dict, dict, Path]:
    adapter_root = root / "adapter"
    adapter_root.mkdir(parents=True)
    (adapter_root / "adapter_model.safetensors").write_bytes(b"synthetic-lora-only")
    (adapter_root / "adapter_config.json").write_text(json.dumps({
        "peft_type": "LORA", "task_type": "CAUSAL_LM", "r": 8,
        "lora_alpha": 16, "lora_dropout": 0.0,
        "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"],
        "base_model_name_or_path": None,
    }), encoding="utf-8")
    binding = synthetic_binding(root)
    adapter = artifact_tree_identity(adapter_root)
    receipt = {
        "schema": SFT_ONLY_RECEIPT_SCHEMA,
        "status": SFT_ONLY_COMPLETE,
        "authorized_stages": ["SFT"],
        "model_role": "TASK98_SFT_LORA_ADAPTER",
        "binding": binding,
        "claim_id": "synthetic-sft-only",
        "source_commit_sha": binding["source_commit_sha"],
        "sft_only_claim_sha256": "c" * 64,
        "run_started_sha256": "d" * 64,
        "task98_sft_config_sha256": binding["task98_sft_config_sha256"],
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
        "seed": 17,
        "world_size": 8,
        "epochs": 1,
        "per_device_batch_size": 1,
        "gradient_accumulation_steps": 1,
        "optimizer": "adamw_torch",
        "learning_rate": 5e-5,
        "lora": {
            "r": 8, "alpha": 16, "dropout": 0.0,
            "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"],
            "bias": "none",
        },
        "optimizer_updates": 34,
        "trainer_global_step": 34,
        "optimizer_update_source": "installed_Transformers_Trainer_resolution",
        "resolved_trainer_plan": {
            "train_dataloader_steps": 34,
            "optimizer_updates_per_epoch": 34,
            "gradient_accumulation_steps": 1,
            "max_steps": 34,
        },
        "optimizer_apply_counts_by_rank": {str(rank): 34 for rank in range(8)},
        "rank_training_updates": [
            {"rank": rank, "optimizer_step_applies": 34, "trainer_global_step": 34}
            for rank in range(8)
        ],
        "adapter_root": str(adapter_root.resolve()),
        "adapter_tree_hash_algorithm": TREE_HASH_ALGORITHM,
        "adapter_tree_sha256": adapter["tree_sha256"],
        "adapter_files": adapter["files"],
        "adapter_bytes": adapter["bytes"],
        "merge": 0, "grpo": 0, "evaluation": 0, "generation_requests": 0,
    }
    receipt_path = root / SFT_ONLY_RECEIPT_NAME
    return receipt, binding, receipt_path


class Task110SFTOnlyContractTests(unittest.TestCase):
    def test_resolved_trainer_plan_is_written_to_the_claims_own_ledger(self):
        with tempfile.TemporaryDirectory(prefix="task110-ledger-profile-") as tmp:
            root = Path(tmp).resolve()
            bindings = {
                "task98_sft_config_sha256": "1" * 64,
                "task98_sft_executor_sha256": "2" * 64,
            }
            plan = {"optimizer_updates_per_epoch": 34}
            _append_resolved_plan_event(
                root, contract_profile="sft_only_v1", plan=plan,
                bindings=bindings, claim_sha256="3" * 64,
            )
            sft_only_ledger = root / "sft_only_events.jsonl"
            atomic_ledger = root / "sft_events.jsonl"
            self.assertTrue(sft_only_ledger.is_file())
            self.assertFalse(atomic_ledger.exists())
            event = json.loads(sft_only_ledger.read_text(encoding="utf-8"))
            self.assertEqual(event["event"], "sft_only_trainer_resolved_plan")
            self.assertEqual(event["claim_sha256"], "3" * 64)

            _append_resolved_plan_event(
                root, contract_profile="atomic_v1", plan=plan,
                bindings=bindings,
            )
            atomic_event = json.loads(atomic_ledger.read_text(encoding="utf-8"))
            self.assertEqual(atomic_event["event"], "trainer_resolved_plan")
            self.assertNotIn("claim_sha256", atomic_event)

    def test_sft_only_claim_accepts_exact_stage_and_full_binding(self):
        with tempfile.TemporaryDirectory(prefix="task110-claim-") as tmp:
            root = Path(tmp).resolve()
            claim_path = root / "authorization" / "TASK98_SFT_ONLY_CLAIM.json"
            run_root = root / "run"
            binding = synthetic_binding(run_root)
            claim_sha = persist_claim(claim_path, synthetic_claim("claim-01", binding))
            with patch.dict(os.environ, {SFT_ONLY_CLAIM_SHA_ENV: claim_sha}):
                result = validate_sft_only_claim(
                    claim_path, run_root=run_root, expected_binding=binding)
            self.assertEqual(result["authorized_stages"], ["SFT"])
            self.assertEqual(result["source_commit_sha"], "a" * 40)
            self.assertEqual(len(result["resource_authorization"]["gpu_uuids"]), 8)
            marker = consumed_marker_path(claim_path)
            write_json_exclusive(marker, {
                "schema": SFT_ONLY_CLAIM_CONSUMED_SCHEMA,
                "status": "SFT_ONLY_CLAIM_CONSUMED",
                "claim_id": "claim-01", "claim_sha256": claim_sha,
                "source_commit_sha": "a" * 40,
                "run_root": str(run_root.resolve()),
                "retry": False, "resume": False,
            })
            with patch.dict(os.environ, {SFT_ONLY_CLAIM_SHA_ENV: claim_sha}):
                consumed = validate_sft_only_claim(
                    claim_path, run_root=run_root, expected_binding=binding,
                    allow_consumed=True,
                )
            self.assertTrue(consumed["consumed"])
            marker.write_text("{}", encoding="utf-8")
            with patch.dict(os.environ, {SFT_ONLY_CLAIM_SHA_ENV: claim_sha}):
                with self.assertRaises(PermissionError):
                    validate_sft_only_claim(
                        claim_path, run_root=run_root, expected_binding=binding,
                        allow_consumed=True,
                    )

    def test_claim_schema_declares_all_immutable_binding_fields(self):
        schema = json.loads((ROOT / "handoff/task110/config/TASK98_SFT_ONLY_CLAIM_V1.schema.json")
                            .read_text(encoding="utf-8"))
        binding = schema["properties"]["binding"]
        required = set(binding["required"])
        self.assertTrue({
            "source_commit_sha", "runtime_files", "runtime_bundle_sha256",
            "dependency_manifest_sha256", "dependency_versions",
            "dependency_module_bundle_sha256", "dataset_sha256",
            "data_manifest_sha256", "m0_tree_sha256", "m0_receipt_sha256",
            "m0_config_sha256", "task98_sft_config_sha256", "seed",
            "world_size", "task98_run_root",
        }.issubset(required))

    def test_claim_rejects_merge_or_grpo_stage_and_retry_resume(self):
        with tempfile.TemporaryDirectory(prefix="task110-stage-reject-") as tmp:
            root = Path(tmp).resolve()
            claim_path = root / "claim.json"
            run_root = root / "run"
            binding = synthetic_binding(run_root)
            for mutation in (
                {"authorized_stages": ["SFT", "M2_PRIME_MERGE"]},
                {"authorized_stages": ["SFT", "GRPO"]},
                {"one_shot": {"max_attempts": 2, "retry": False, "resume": False}},
                {"one_shot": {"max_attempts": 1, "retry": True, "resume": False}},
                {"one_shot": {"max_attempts": 1, "retry": False, "resume": True}},
            ):
                claim = synthetic_claim("claim-invalid", binding)
                claim.update(mutation)
                claim_sha = persist_claim(claim_path, claim)
                with patch.dict(os.environ, {SFT_ONLY_CLAIM_SHA_ENV: claim_sha}):
                    with self.assertRaises((PermissionError, ValueError)):
                        validate_sft_only_claim(claim_path, run_root=run_root,
                                                expected_binding=binding)
                claim_path.unlink()

    def test_old_atomic_claim_and_sft_only_claim_cannot_be_mixed(self):
        with tempfile.TemporaryDirectory(prefix="task110-claim-namespace-") as tmp:
            root = Path(tmp).resolve()
            run_root = root / "run"
            binding = synthetic_binding(run_root)
            claim_path = root / "sft-only.json"
            new_sha = persist_claim(claim_path, synthetic_claim("new", binding))
            with patch.dict(os.environ, {
                SFT_ONLY_CLAIM_SHA_ENV: new_sha,
                "TASK98_TRAINING_CLAIM_SHA256": new_sha,
            }):
                with self.assertRaises(ValueError):
                    validate_training_claim(claim_path, run_root=run_root,
                                            expected_binding=binding)

            old_claim = {
                "schema": CLAIM_SCHEMA, "claim_id": "old-atomic",
                "one_shot": {"no_retry_or_resume": True, "stages": list(CLAIM_STAGES)},
                "binding": {**binding, "task98_run_root": str(run_root.resolve())},
            }
            old_path = root / "atomic.json"
            old_sha = persist_claim(old_path, old_claim)
            with patch.dict(os.environ, {"TASK98_TRAINING_CLAIM_SHA256": old_sha}):
                accepted = validate_training_claim(
                    old_path, run_root=run_root, expected_binding=old_claim["binding"])
            self.assertEqual(accepted["claim_id"], "old-atomic")
            with patch.dict(os.environ, {SFT_ONLY_CLAIM_SHA_ENV: old_sha}):
                with self.assertRaises(ValueError):
                    validate_sft_only_claim(old_path, run_root=run_root,
                                            expected_binding=old_claim["binding"])

    def test_claim_sha_executor_sha_or_config_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory(prefix="task110-binding-reject-") as tmp:
            root = Path(tmp).resolve()
            path = root / "claim.json"
            run_root = root / "run"
            binding = synthetic_binding(run_root)
            claim_sha = persist_claim(path, synthetic_claim("claim-01", binding))
            with patch.dict(os.environ, {SFT_ONLY_CLAIM_SHA_ENV: "0" * 64}):
                with self.assertRaises(PermissionError):
                    validate_sft_only_claim(path, run_root=run_root,
                                            expected_binding=binding)
            with patch.dict(os.environ, {SFT_ONLY_CLAIM_SHA_ENV: claim_sha}):
                for key in ("task98_sft_executor_sha256", "task98_sft_config_sha256",
                            "dependency_manifest_sha256", "runtime_bundle_sha256"):
                    wrong = dict(binding)
                    wrong[key] = "e" * 64
                    with self.assertRaises(ValueError):
                        validate_sft_only_claim(path, run_root=run_root,
                                                expected_binding=wrong)

    def test_no_claim_rejects_worker_before_model_loader(self):
        with tempfile.TemporaryDirectory(prefix="task110-no-claim-") as tmp:
            root = Path(tmp).resolve()
            run_root = root / "run"
            run_root.mkdir(mode=0o700)
            binding = synthetic_binding(run_root)
            write_json_exclusive(run_root / SFT_ONLY_RUN_STARTED_NAME, {
                "schema": "TASK98_SFT_ONLY_RUN_STARTED_V1",
                "status": "SFT_ONLY_ATTEMPT_STARTED",
                "claim_id": "missing-claim", "claim_sha256": "f" * 64,
                "source_commit_sha": binding["source_commit_sha"],
                "binding": binding,
            })
            paths = SFTPaths(
                dataset=root / "dataset", manifest=root / "manifest", m0_root=root / "m0",
                m0_receipt=root / "receipt", m0_config=root / "config",
                task86_parent_config=root / "parent", task98_sft_config=root / "science",
                claim_path=root / "missing-claim.json", run_root=run_root,
            )
            fake_record = {"bindings": {}, "paths": {}, "_dataset_object": object()}
            env = {"RANK": "0", "LOCAL_RANK": "0", "WORLD_SIZE": "8"}
            with patch.dict(os.environ, env), \
                    patch("task98_sft_executor.validate_sft_inputs", return_value=fake_record), \
                    patch("task98_sft_only_claim.build_sft_only_binding", return_value=binding), \
                    patch("task98_sft_executor.load_frozen_m0_with_lora") as load_model:
                with self.assertRaises(FileNotFoundError):
                    execute_sft_only_worker(
                        paths, repo_root=ROOT,
                        dependency_manifest=ROOT / "handoff/task110/config/task98_sft_only_dependencies.json",
                    )
                load_model.assert_not_called()

    def test_attempt_root_is_exclusive_and_existing_outputs_are_never_overwritten(self):
        with tempfile.TemporaryDirectory(prefix="task110-attempt-root-") as tmp:
            root = Path(tmp).resolve()
            claim_path = root / "claim.json"
            run_root = root / "run"
            binding = synthetic_binding(run_root)
            claim_sha = persist_claim(claim_path, synthetic_claim("claim-01", binding))
            paths = SFTPaths(
                dataset=root / "dataset", manifest=root / "manifest", m0_root=root / "m0",
                m0_receipt=root / "receipt", m0_config=root / "config",
                task86_parent_config=root / "parent", task98_sft_config=root / "science",
                claim_path=claim_path, run_root=run_root,
            )
            auth = synthetic_claim("claim-01", binding)["resource_authorization"]
            with patch.dict(os.environ, {SFT_ONLY_CLAIM_SHA_ENV: claim_sha}):
                result = initialize_sft_only_attempt_once(
                    claim_path=claim_path, paths=paths, expected_binding=binding,
                    resource_authorization=auth, resource_snapshot={"test_fixture": True},
                )
                self.assertEqual(result["status"], "SFT_ONLY_ATTEMPT_STARTED")
                started = json.loads((run_root / SFT_ONLY_RUN_STARTED_NAME).read_text())
                self.assertEqual(started["authorized_stages"], ["SFT"])
                self.assertEqual(started["initial_counters"]["optimizer_updates"], 0)
                marker = consumed_marker_path(claim_path)
                self.assertTrue(marker.is_file())
                self.assertEqual(started["consumed_marker_sha256"], sha256_file(marker))
                with self.assertRaises(PermissionError):
                    initialize_sft_only_attempt_once(
                        claim_path=claim_path, paths=paths, expected_binding=binding,
                        resource_authorization=auth, resource_snapshot={"test_fixture": True},
                    )
                self.assertTrue((run_root / SFT_ONLY_RUN_STARTED_NAME).is_file())
                # A missing run root does not reopen the consumed one-shot claim.
                import shutil
                shutil.rmtree(run_root)
                with self.assertRaises(PermissionError):
                    initialize_sft_only_attempt_once(
                        claim_path=claim_path, paths=paths, expected_binding=binding,
                        resource_authorization=auth, resource_snapshot={"test_fixture": True},
                    )
                self.assertTrue(marker.is_file())

    def test_sft_only_adapter_receipt_is_a_future_merge_input_not_m2prime(self):
        with tempfile.TemporaryDirectory(prefix="task110-merge-predecessor-") as tmp:
            root = Path(tmp).resolve()
            receipt, binding, receipt_path = make_sft_only_receipt(root)
            digest = write_json_exclusive(receipt_path, receipt)
            append_jsonl_fsync(root / "sft_only_events.jsonl", {
                "event": "sft_only_complete", "receipt_sha256": digest,
                "adapter_tree_sha256": receipt["adapter_tree_sha256"],
                "claim_sha256": receipt["sft_only_claim_sha256"],
            })
            verified = validate_sft_only_completion_receipt(
                receipt, expected_binding=binding,
                claim_sha256=receipt["sft_only_claim_sha256"],
                run_started_sha256=receipt["run_started_sha256"],
                receipt_path=receipt_path,
            )
            self.assertEqual(verified["status"], "SFT_ONLY_RECEIPT_VALID_FOR_SEPARATE_MERGE_AUTHORIZATION")
            self.assertEqual(verified["model_role"], "TASK98_SFT_LORA_ADAPTER")
            self.assertFalse(verified["merge_authorized"])
            self.assertFalse(verified["grpo_authorized"])
            bad = copy.deepcopy(receipt)
            bad["model_role"] = "TASK98_M2_PRIME"
            with self.assertRaisesRegex(ValueError, "not be labeled M2-prime"):
                validate_sft_only_completion_receipt(bad, expected_binding=binding)

    def test_receipt_without_completion_event_or_with_tampered_tree_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="task110-terminal-receipt-") as tmp:
            root = Path(tmp).resolve()
            receipt, binding, receipt_path = make_sft_only_receipt(root)
            write_json_exclusive(receipt_path, receipt)
            with self.assertRaises(FileNotFoundError):
                validate_sft_only_completion_receipt(
                    receipt, expected_binding=binding, receipt_path=receipt_path)
            append_jsonl_fsync(root / "sft_only_events.jsonl", {
                "event": "sft_only_complete", "receipt_sha256": sha256_file(receipt_path),
                "adapter_tree_sha256": receipt["adapter_tree_sha256"],
                "claim_sha256": receipt["sft_only_claim_sha256"],
            })
            (Path(receipt["adapter_root"]) / "adapter_model.safetensors").write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "adapter tree"):
                validate_sft_only_completion_receipt(
                    receipt, expected_binding=binding, receipt_path=receipt_path)

    def test_receipt_rejects_config_only_adapter_even_if_its_tree_hash_is_recomputed(self):
        with tempfile.TemporaryDirectory(prefix="task110-empty-adapter-") as tmp:
            root = Path(tmp).resolve()
            receipt, binding, _ = make_sft_only_receipt(root)
            adapter_root = Path(receipt["adapter_root"])
            (adapter_root / "adapter_model.safetensors").unlink()
            adapter = artifact_tree_identity(adapter_root)
            receipt.update({
                "adapter_tree_sha256": adapter["tree_sha256"],
                "adapter_files": adapter["files"],
                "adapter_bytes": adapter["bytes"],
            })
            with self.assertRaisesRegex(ValueError, "lacks a non-empty PEFT weight file"):
                validate_sft_only_completion_receipt(
                    receipt, expected_binding=binding,
                    claim_sha256=receipt["sft_only_claim_sha256"],
                    run_started_sha256=receipt["run_started_sha256"],
                )

    def test_actual_trainer_resolves_34_steps_on_an_eight_rank_cpu_shard(self):
        dataset, identity = build_task98_training_dataset(tiny_rows(), world_size=8)
        self.assertEqual(identity["dataset_rows"], 272)
        plan = resolve_actual_trainer_plan_cpu(dataset)
        self.assertEqual(plan["trainer_class"].split(".")[-1], "Task98Trainer")
        self.assertEqual(plan["train_dataloader_steps"], 34)
        self.assertEqual(plan["optimizer_updates_per_epoch"], 34)
        self.assertFalse(plan["cuda_initialized"])
        self.assertEqual(plan["model_loads"], 0)

    def test_actual_cpu_optimizer_step_audit_hook_observes_apply(self):
        import torch
        parameter = torch.nn.Parameter(torch.tensor([1.0]))
        optimizer = torch.optim.AdamW([parameter], lr=1e-3)
        trainer = SimpleNamespace(optimizer=optimizer)
        audit = _make_optimizer_apply_audit(trainer)
        audit.on_train_begin(None, None, None)
        parameter.grad = torch.tensor([1.0])
        optimizer.step()
        self.assertEqual(audit.count, 1)
        audit.handle.remove()
        self.assertFalse(torch.cuda.is_initialized())

    def test_failure_cleanup_targets_only_owned_torchrun_process_group(self):
        child_code = "import time; time.sleep(30)"
        parent_code = (
            "import subprocess,sys; "
            f"subprocess.Popen([sys.executable, '-c', {child_code!r}])"
        )
        process = subprocess.Popen(
            [sys.executable, "-c", parent_code],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        process.wait(timeout=10)
        terminate_owned_process_group(process, grace_seconds=1.0)
        with self.assertRaises(ProcessLookupError):
            os.killpg(process.pid, 0)

    def test_frozen_fsdp_arguments_and_torchrun_command_are_sft_only_no_retry(self):
        config = json.loads((ROOT / "handoff/task98r/config/task98_sft_config.json").read_text())
        captured = {}
        class FakeTrainingArguments:
            def __init__(self, **kwargs):
                captured.update(kwargs)
        with patch("transformers.TrainingArguments", FakeTrainingArguments):
            args = make_training_arguments(config, Path("/tmp/task110-synthetic-trainer-output"))
        self.assertEqual(captured["fsdp"], "full_shard auto_wrap")
        self.assertEqual(captured["fsdp_config"]["transformer_layer_cls_to_wrap"], ["Qwen3DecoderLayer"])
        self.assertTrue(captured["fsdp_config"]["use_orig_params"])
        self.assertTrue(captured["fsdp_config"]["activation_checkpointing"])
        self.assertEqual(captured["save_strategy"], "no")

        paths = SFTPaths(
            dataset=Path("/data/dataset.jsonl"), manifest=Path("/data/manifest.json"),
            m0_root=Path("/model/M0"), m0_receipt=Path("/model/receipt.json"),
            m0_config=Path("/model/M0/config.json"), task86_parent_config=Path("/cfg/parent.json"),
            task98_sft_config=ROOT / "handoff/task98r/config/task98_sft_config.json",
            claim_path=Path("/runs/claim.json"), run_root=Path("/runs/sft-only-01"),
        )
        command = build_torchrun_command(paths, repo_root=ROOT)
        self.assertIn("--nproc-per-node=8", command)
        self.assertIn("--max-restarts=0", command)
        self.assertIn("worker", command)
        self.assertNotIn("M2_PRIME_MERGE", command)
        self.assertNotIn("GRPO", command)
        self.assertNotIn("evaluation", command)

    def test_live_resource_gate_matches_4090_usable_mib_and_rejects_low_free_vram(self):
        uuids = [f"GPU-task110-fixture-{index}" for index in range(8)]
        resource_auth = {"gpu_uuids": uuids}
        gib = 1024 ** 3
        gpu_text = "\n".join(
            f"NVIDIA GeForce RTX 4090,{uuid},23028,22555" for uuid in uuids
        ) + "\n"
        empty_apps = SimpleNamespace(stdout="", stderr="", returncode=0)
        inventory = SimpleNamespace(stdout=gpu_text, stderr="", returncode=0)
        fs = SimpleNamespace(f_bavail=64 * gib, f_frsize=1)
        with tempfile.TemporaryDirectory(prefix="task110-resource-gate-") as tmp:
            run_root = Path(tmp).resolve() / "run"
            with patch("task98_sft_only_launcher.shutil.which", return_value="/usr/bin/nvidia-smi"), \
                    patch("task98_sft_only_launcher.subprocess.run", side_effect=[inventory, empty_apps]), \
                    patch("task98_sft_only_launcher._available_ram_bytes", return_value=300 * gib), \
                    patch("task98_sft_only_launcher.os.statvfs", return_value=fs), \
                    patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": ",".join(uuids)}):
                result = check_live_resources(run_root, resource_auth)
            self.assertEqual(result["status"], "TASK110_LIVE_RESOURCES_PASS")
            self.assertEqual(result["gpu_count"], 8)
            self.assertTrue(all(row["total_mib"] == 23028 for row in result["gpu_rows"]))

            low_gpu_text = "\n".join(
                f"NVIDIA GeForce RTX 4090,{uuid},23028,19455" for uuid in uuids
            ) + "\n"
            low_inventory = SimpleNamespace(stdout=low_gpu_text, stderr="", returncode=0)
            with patch("task98_sft_only_launcher.shutil.which", return_value="/usr/bin/nvidia-smi"), \
                    patch("task98_sft_only_launcher.subprocess.run", side_effect=[low_inventory, empty_apps]), \
                    patch("task98_sft_only_launcher._available_ram_bytes", return_value=300 * gib), \
                    patch("task98_sft_only_launcher.os.statvfs", return_value=fs), \
                    patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": ",".join(uuids)}):
                with self.assertRaisesRegex(RuntimeError, "free VRAM below"):
                    check_live_resources(run_root, resource_auth)

    def test_sft_preflight_does_not_require_merge_config(self):
        with tempfile.TemporaryDirectory(prefix="task110-stage-isolation-") as tmp:
            root = Path(tmp).resolve()
            paths = SFTPaths(
                dataset=root / "dataset", manifest=root / "manifest", m0_root=root / "m0",
                m0_receipt=root / "receipt", m0_config=root / "config",
                task86_parent_config=root / "parent",
                task98_sft_config=ROOT / "handoff/task98r/config/task98_sft_config.json",
                claim_path=root / "claim", run_root=root / "run",
                sft_stage_config=ROOT / "handoff/task109/config/task98_sft_stage.json",
                merge_stage_config=root / "must-not-be-read.json",
            )
            result = _validate_stage_configs(
                paths, "e2112fbae7e452a5def1d534c599903db6cefc02f6a636055dfe6cc5cf01594a",
                require_merge_stage_config=False,
            )
            self.assertEqual(set(result), {"sft", "sft_sha256"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
