from __future__ import annotations

import json
import sys
import tempfile
import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
HANDOFF = HERE.parent
for item in (HERE / "runtime", HANDOFF / "task98r" / "runtime", HANDOFF / "task98" / "runtime"):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))

import task98_prod_runner as runner
import task98_grpo_runner as grpo_runner
import task98_sft_executor as sft_executor


class Task98ProductionRunnerTests(unittest.TestCase):
    def test_preclaim_rejects_empty_gpu_visibility_before_any_claim_or_path_setup(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            attempt_root = Path(temporary) / "attempt-03"
            with (
                mock.patch.dict(runner.os.environ, {"CUDA_VISIBLE_DEVICES": ""}),
                mock.patch.object(runner, "_attempt_path", return_value=attempt_root),
                mock.patch.object(runner, "_assert_claim_budget") as claim_budget,
                mock.patch.object(runner.pf, "configure_attempt_root") as configure_root,
            ):
                with self.assertRaisesRegex(
                        runner.Task98ProductionError,
                        "explicitly list the frozen eight GPU UUIDs"):
                    runner.preclaim(attempt_id="attempt-03", source_commit="a" * 40)
            claim_budget.assert_not_called()
            configure_root.assert_not_called()
            self.assertFalse(attempt_root.exists())

    def test_preclaim_gpu_visibility_requires_exact_frozen_ordered_uuid_set(self) -> None:
        expected = ",".join(runner.pf.EXPECTED_GPU_UUIDS)
        with mock.patch.dict(runner.os.environ, {"CUDA_VISIBLE_DEVICES": expected}):
            observed = runner._validate_production_gpu_visibility()
        self.assertEqual(observed["ordered_gpu_uuids"], list(runner.pf.EXPECTED_GPU_UUIDS))
        self.assertEqual(observed["gpu_count"], 8)
        self.assertEqual(observed["status"], "PASS")

        wrong_order = ",".join(reversed(runner.pf.EXPECTED_GPU_UUIDS))
        with mock.patch.dict(runner.os.environ, {"CUDA_VISIBLE_DEVICES": wrong_order}):
            with self.assertRaisesRegex(
                    runner.Task98ProductionError,
                    "differs from the frozen ordered eight-GPU UUID set"):
                runner._validate_production_gpu_visibility()

    def test_preclaim_gpu_visibility_rejects_missing_duplicate_or_partial_uuid_list(self) -> None:
        invalid_values = (
            None,
            ",".join(runner.pf.EXPECTED_GPU_UUIDS[:-1]),
            ",".join((*runner.pf.EXPECTED_GPU_UUIDS[:-1], runner.pf.EXPECTED_GPU_UUIDS[0])),
            ",".join((*runner.pf.EXPECTED_GPU_UUIDS, "")),
        )
        for value in invalid_values:
            with self.subTest(value=value):
                env_patch = ({"CUDA_VISIBLE_DEVICES": value}
                             if value is not None else {})
                with mock.patch.dict(runner.os.environ, env_patch, clear=value is None):
                    with self.assertRaises(runner.Task98ProductionError):
                        runner._validate_production_gpu_visibility()

    def test_frozen_schedule_is_grouped_by_update_and_task_id_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            manifest_path = Path(temporary) / "schedule.json"
            entries = []
            parquet_rows = []
            for update in range(1, 6):
                for task_index in range(4):
                    task_id = f"task-{update}-{task_index}"
                    entries.append({"update": update, "task_id": task_id})
                    parquet_rows.append({"extra_info": {"schedule_update": update,
                                                         "task_id": task_id}})
            manifest_path.write_text(json.dumps({"entries": entries}), encoding="utf-8")
            with (mock.patch.object(runner.pf, "_verify_train_schedule", return_value={}),
                  mock.patch.object(runner.pf, "SCHEDULE_MANIFEST", manifest_path),
                  mock.patch.object(runner.pf, "_read_train_rows", return_value=parquet_rows)):
                observed = runner._load_schedule_expectations()
            self.assertEqual(list(observed), [1, 2, 3, 4, 5])
            self.assertEqual(observed[3], [f"task-3-{i}" for i in range(4)])

    def test_schedule_order_or_duplicate_task_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            manifest_path = Path(temporary) / "schedule.json"
            entries = [{"update": update, "task_id": f"task-{update}-{i}"}
                       for update in range(1, 6) for i in range(4)]
            rows = [{"extra_info": {"schedule_update": item["update"],
                                     "task_id": item["task_id"]}} for item in entries]
            rows[1]["extra_info"]["task_id"] = rows[0]["extra_info"]["task_id"]
            manifest_path.write_text(json.dumps({"entries": entries}), encoding="utf-8")
            with (mock.patch.object(runner.pf, "_verify_train_schedule", return_value={}),
                  mock.patch.object(runner.pf, "SCHEDULE_MANIFEST", manifest_path),
                  mock.patch.object(runner.pf, "_read_train_rows", return_value=rows),
                  self.assertRaises(runner.Task98ProductionError)):
                runner._load_schedule_expectations()

    def test_generation_attempts_are_reconciled_without_an_unfrozen_count_cap(self) -> None:
        counts = [90, 140, 155, 170, 100]
        total = 0
        batches = []
        requests = []
        for update, count in enumerate(counts, start=1):
            total += count
            batches.append({"target_model_call_attempts": count,
                            "target_model_call_attempts_cumulative": total})
            requests.extend({"schedule_update": update} for _ in range(count))
        self.assertGreater(len(requests), 80 * 8)
        self.assertEqual(runner._validate_request_attempt_counters(batches, requests),
                         dict(enumerate(counts, start=1)))

    def test_generation_attempt_counter_mismatch_is_rejected(self) -> None:
        batches = [{"target_model_call_attempts": 1,
                    "target_model_call_attempts_cumulative": 1} for _ in range(5)]
        batches[0]["target_model_call_attempts_cumulative"] = 2
        requests = [{"schedule_update": update} for update in range(1, 6)]
        with self.assertRaises(runner.Task98ProductionError):
            runner._validate_request_attempt_counters(batches, requests)

    def test_evaluator_split_accepts_exact_train_dev_rows_and_dev40_slots(self) -> None:
        train_ids = [f"train-{index}" for index in range(10)]
        dev_ids = [f"dev-{index}" for index in range(10)]
        split = {"train_task_ids": train_ids, "heldout_eval_task_ids": dev_ids}
        rows = {task_id: {} for task_id in train_ids + dev_ids}
        entries = [{"task_id": task_id, "eval_seed": 17, "eval_slot": slot}
                   for task_id in dev_ids for slot in range(4)]
        result = runner._validate_evaluator_split(split, rows, entries)
        self.assertEqual(result["train_task_count"], 10)
        self.assertEqual(result["heldout_task_count"], 10)
        self.assertEqual(result["loaded_task_row_count"], 20)
        self.assertEqual(result["canonical_slot_count"], 40)
        self.assertTrue(result["train_dev_disjoint"])

    def test_evaluator_split_rejects_missing_train_row_or_overlapping_task(self) -> None:
        train_ids = [f"train-{index}" for index in range(10)]
        dev_ids = [f"dev-{index}" for index in range(10)]
        split = {"train_task_ids": train_ids, "heldout_eval_task_ids": dev_ids}
        rows = {task_id: {} for task_id in train_ids + dev_ids}
        entries = [{"task_id": task_id, "eval_seed": 17, "eval_slot": slot}
                   for task_id in dev_ids for slot in range(4)]
        with self.assertRaises(runner.Task98ProductionError):
            runner._validate_evaluator_split(split, {key: value for key, value in rows.items()
                                                     if key != train_ids[-1]}, entries)
        overlapping = {"train_task_ids": train_ids,
                       "heldout_eval_task_ids": [*dev_ids[:-1], train_ids[-1]]}
        with self.assertRaises(runner.Task98ProductionError):
            runner._validate_evaluator_split(overlapping, rows, entries)

    def test_evaluator_preclaim_uses_n20_core_path_from_loaded_task86_harness(self) -> None:
        train_ids = [f"train-{index}" for index in range(10)]
        dev_ids = [f"dev-{index}" for index in range(10)]
        split = {"train_task_ids": train_ids, "heldout_eval_task_ids": dev_ids}
        rows = {task_id: {} for task_id in train_ids + dev_ids}
        entries = [{"task_id": task_id, "eval_seed": 17, "eval_slot": slot}
                   for task_id in dev_ids for slot in range(4)]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps({"entries": entries}), encoding="utf-8")
            core_path = root / "n20_eval_core.py"
            core_path.write_text("# pinned test fixture\n", encoding="utf-8")
            core_sha = runner.sha256_file(core_path)
            harness = SimpleNamespace(
                _load_rows_and_manifests=lambda: (split, {}, rows, {}),
                TASK86_EVAL_MANIFEST_PATH=manifest_path,
                N20_EVAL_CORE=core_path,
                EXPECTED_N20_EVAL_CORE_SHA256=core_sha,
            )
            reference = SimpleNamespace(
                _load_harness=lambda: harness,
                EXPECTED_EVAL_HARNESS_SHA256="a" * 64,
            )
            with (mock.patch.object(runner.evaluator, "_load_reference", return_value=reference),
                  mock.patch.object(runner.evaluator, "DEV40_SHA256",
                                    runner.sha256_file(manifest_path)),
                  mock.patch.object(runner.evaluator, "N20_CORE_SHA256", core_sha)):
                report = runner._verify_evaluator_data()
            self.assertEqual(report["n20_core_sha256"], core_sha)
            self.assertEqual(report["evaluation_harness_sha256"], "a" * 64)
            self.assertEqual(report["loaded_task_row_count"], 20)
            self.assertEqual(report["canonical_slot_count"], 40)

    def test_n20_core_identity_rejects_harness_and_adapter_sha_disagreement(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            core = Path(temporary) / "n20_eval_core.py"
            core.write_text("# pinned test fixture\n", encoding="utf-8")
            harness = SimpleNamespace(N20_EVAL_CORE=core,
                                      EXPECTED_N20_EVAL_CORE_SHA256="a" * 64)
            with mock.patch.object(runner.evaluator, "N20_CORE_SHA256", "b" * 64):
                with self.assertRaises(runner.evaluator.EvalError):
                    runner.evaluator._verify_n20_core(harness)

    def test_authorization_binds_persisted_preclaim_sha_and_attempt(self) -> None:
        report = {"status": "READY_FOR_AUTHORIZATION", "all_gates": "PASS",
                  "attempt_id": "attempt-01", "claim_created": False,
                  "run_roots_created": False}
        auth = runner.build_authorization(
            attempt_id="attempt-01", source_commit="a" * 40,
            report=report, preclaim_report_sha256="b" * 64,
        )
        self.assertEqual(auth["preclaim_report_sha256"], "b" * 64)
        self.assertEqual(auth["binding_hashes"]["sft_config_sha256"],
                         runner.sha256_file(runner.sft.TASK98_CONFIG))
        with self.assertRaises(runner.Task98ProductionError):
            runner.build_authorization(
                attempt_id="attempt-02", source_commit="a" * 40,
                report=report, preclaim_report_sha256="b" * 64,
            )

    def test_authorization_byte_hash_and_preclaim_binding_are_both_required(self) -> None:
        report = {"status": "READY_FOR_AUTHORIZATION", "all_gates": "PASS",
                  "attempt_id": "attempt-01", "claim_created": False,
                  "run_roots_created": False}
        with tempfile.TemporaryDirectory() as temporary:
            report_path = Path(temporary) / "preclaim.json"
            report_path.write_bytes(runner.file_bytes(report))
            observed_report_sha = runner.sha256_file(report_path)
            auth = runner.build_authorization(
                attempt_id="attempt-01", source_commit="a" * 40,
                report=report, preclaim_report_sha256=observed_report_sha,
            )
            raw = runner.file_bytes(auth)
            digest = runner.hashlib.sha256(raw).hexdigest()
            validated = runner._validate_authorization_bytes(
                raw, verified_sha256=digest, attempt_id="attempt-01",
                source_commit="a" * 40, preclaim_report=report,
                preclaim_report_sha256=observed_report_sha,
            )
            self.assertEqual(validated, auth)
            with self.assertRaises(runner.Task98ProductionError):
                runner._validate_authorization_bytes(
                    raw, verified_sha256=digest, attempt_id="attempt-01",
                    source_commit="a" * 40, preclaim_report=report,
                    preclaim_report_sha256="b" * 64,
                )

    def test_grpo_stage_authorization_requires_exact_sft_config_binding(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            attempt_root = Path(temporary).resolve() / "attempt-01"
            run_root = attempt_root / "grpo"
            run_root.mkdir(parents=True)
            bindings = {
                "task98_source_commit_sha": "a" * 40,
                "task98_science_config_sha256": "b" * 64,
                "task98_grpo_base_config_sha256": "c" * 64,
                "task98_sft_config_sha256": "d" * 64,
                "task86_evaluator_reference_sha256": "e" * 64,
                "task98_attempt_id": "attempt-01",
                "frozen_input_hashes": {
                    "task97_dataset": "f" * 64,
                    "task97_manifest": "1" * 64,
                    "task98_grpo_schedule": "2" * 64,
                    "task98_grpo_parquet": "3" * 64,
                    "dev40_manifest": "4" * 64,
                },
            }
            plan = {"run_root": str(run_root), "source_bindings": bindings}
            auth = {
                "status": runner.AUTH_STATUS,
                "one_shot": {"no_retry_or_resume": True},
                "binding_hashes": {
                    "source_commit_sha": bindings["task98_source_commit_sha"],
                    "science_config_sha256": bindings["task98_science_config_sha256"],
                    "sft_dataset_sha256": bindings["frozen_input_hashes"]["task97_dataset"],
                    "sft_data_manifest_sha256": bindings["frozen_input_hashes"]["task97_manifest"],
                    "sft_config_sha256": bindings["task98_sft_config_sha256"],
                    "m0_tree_sha256": "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db",
                    "grpo_base_config_sha256": bindings["task98_grpo_base_config_sha256"],
                    "grpo_schedule_sha256": bindings["frozen_input_hashes"]["task98_grpo_schedule"],
                    "grpo_parquet_sha256": bindings["frozen_input_hashes"]["task98_grpo_parquet"],
                    "dev40_manifest_sha256": bindings["frozen_input_hashes"]["dev40_manifest"],
                    "evaluator_reference_sha256": bindings["task86_evaluator_reference_sha256"],
                },
                "attempt_id": "attempt-01",
                "attempt_root": str(attempt_root),
                "resume_mode": "none",
                "stage_launches_allowed": {"sft": 1, "merge": 1, "grpo": 1},
            }
            grpo_runner._validate_authorization(auth, plan)
            altered = json.loads(json.dumps(auth))
            altered["binding_hashes"]["sft_config_sha256"] = "5" * 64
            with self.assertRaises(grpo_runner.RunnerError):
                grpo_runner._validate_authorization(altered, plan)
            omitted = json.loads(json.dumps(auth))
            omitted["binding_hashes"].pop("sft_config_sha256")
            with self.assertRaises(grpo_runner.RunnerError):
                grpo_runner._validate_authorization(omitted, plan)

    def test_persisted_and_fresh_preclaim_must_match_immutable_inputs(self) -> None:
        identity = {
            "status": "READY_FOR_AUTHORIZATION", "all_gates": "PASS",
            "attempt_id": "attempt-01", "claim_created": False,
            "run_roots_created": False,
            "source_commit": {"actual_commit": "a" * 40},
            "source_files_sha256": {"runner": "b" * 64},
            "binding_hashes": {"dataset": "c" * 64},
            "sft": {"status": "PASS"}, "grpo": {"status": "PASS"},
            "evaluator": {"status": "PASS"},
        }
        fresh = dict(identity, resource_snapshot_after_probe={"free": 1})
        stored = dict(identity, resource_snapshot_after_probe={"free": 2})
        runner._assert_preclaim_report_matches_fresh(
            stored, fresh, attempt_id="attempt-01", source_commit="a" * 40)
        changed = dict(fresh, binding_hashes={"dataset": "d" * 64})
        with self.assertRaises(runner.Task98ProductionError):
            runner._assert_preclaim_report_matches_fresh(
                stored, changed, attempt_id="attempt-01", source_commit="a" * 40)

    def test_source_inventory_has_no_missing_files(self) -> None:
        missing = [str(path) for path in runner.SOURCE_FILES if not path.is_file()]
        self.assertEqual(missing, [])

    def test_sft_preclaim_temporarily_binds_frozen_config_and_restores_environment(self) -> None:
        expected = runner.sha256_file(runner.sft.TASK98_CONFIG)
        observed = {}

        def validate(**kwargs):
            observed["config_sha"] = runner.os.environ.get("TASK98_SFT_CONFIG_SHA256")
            observed["kwargs"] = kwargs
            return {"status": "PASS"}

        with mock.patch.dict(runner.os.environ, {}, clear=True), \
             mock.patch.object(runner.sft, "validate_worker_inputs", side_effect=validate):
            result = runner._validate_sft_preclaim_inputs(
                claim_path=Path("claim"), adapter_root=Path("adapter"),
                events_path=Path("events.jsonl"),
            )
            self.assertEqual(runner.os.environ.get("TASK98_SFT_CONFIG_SHA256"), None)
        self.assertEqual(observed["config_sha"], expected)
        self.assertFalse(observed["kwargs"]["require_claim"])
        self.assertEqual(result, {"status": "PASS"})

    def test_sft_preclaim_rejects_conflicting_config_environment_binding(self) -> None:
        with mock.patch.dict(runner.os.environ,
                             {"TASK98_SFT_CONFIG_SHA256": "0" * 64}), \
             mock.patch.object(runner.sft, "validate_worker_inputs") as validate:
            with self.assertRaisesRegex(
                    runner.Task98ProductionError,
                    "conflicting TASK98_SFT_CONFIG_SHA256"):
                runner._validate_sft_preclaim_inputs(
                    claim_path=Path("claim"), adapter_root=Path("adapter"),
                    events_path=Path("events.jsonl"),
                )
        validate.assert_not_called()

    def test_resource_process_scan_can_exclude_only_invocation_ancestry(self) -> None:
        parents = {40: 30, 30: 20, 20: 1, 1: 1}
        self.assertEqual(runner.pf._process_ancestor_pids(40, parents.__getitem__),
                         {40, 30, 20, 1})
        command_rows = {
            40: "python task98_prod_runner.py --mode preclaim",
            30: "bash -c python task98_prod_runner.py --mode preclaim",
            55: "python task98_grpo_runner.py --mode worker",
        }
        ancestry = runner.pf._process_ancestor_pids(40, parents.__getitem__)
        remaining = {pid: command for pid, command in command_rows.items()
                     if pid not in ancestry and "task98" in command}
        self.assertEqual(remaining, {55: command_rows[55]})

    def test_accelerated_optimizer_applied_step_hook_targets_real_torch_optimizer(self) -> None:
        try:
            import torch
            from accelerate import Accelerator
            from accelerate.optimizer import AcceleratedOptimizer
        except ModuleNotFoundError as exc:
            self.skipTest(f"pinned CPU regression requires torch/accelerate: {exc.name}")

        accelerator = Accelerator(cpu=True)
        parameter = torch.nn.Parameter(torch.tensor([1.0]))
        base_optimizer = torch.optim.SGD([parameter], lr=0.1)
        wrapped_optimizer = AcceleratedOptimizer(base_optimizer, device_placement=False)
        observed = []
        handle, identity = sft_executor.register_applied_optimizer_step_hook(
            wrapped_optimizer,
            lambda optimizer, _args, _kwargs: observed.append(
                float(optimizer.param_groups[0]["params"][0].detach()[0])),
        )
        try:
            parameter.grad = torch.tensor([1.0])
            wrapped_optimizer.step()
        finally:
            handle.remove()

        self.assertEqual(accelerator.device.type, "cpu")
        self.assertFalse(torch.cuda.is_initialized())
        self.assertEqual(identity["wrapper_type"], "accelerate.optimizer.AcceleratedOptimizer")
        self.assertEqual(identity["hook_target_type"], "torch.optim.sgd.SGD")
        self.assertEqual(len(observed), 1)
        self.assertAlmostEqual(observed[0], 0.9, places=6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
