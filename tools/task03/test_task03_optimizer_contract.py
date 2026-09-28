from __future__ import annotations

import ast
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import build_task03_assets as task03_assets
import seal_task03_premodel as task03_sealer
from task03_optimizer_contract import (
    MILESTONE_STEPS,
    milestone_save_action,
    optimizer_event,
    projected_remaining_bytes,
    projected_free_bytes,
    disk_guard_passes,
    validate_success_step_sequence,
)


class OptimizerEventTests(unittest.TestCase):
    def test_only_accumulation_boundary_emits_rank_zero_success(self):
        emitted = []
        for local_step in range(4):
            event = optimizer_event(
                global_step=1,
                local_step=local_step,
                accumulation_steps=4,
                distributed_rank=0,
                raw_grad_norm=0.25,
            )
            if event is not None:
                emitted.append(event)
        self.assertEqual(len(emitted), 1)
        self.assertEqual(emitted[0]["event"], "optimizer_step_success")
        self.assertEqual(emitted[0]["global_step"], 1)
        self.assertEqual(emitted[0]["local_microbatch_index"], 3)

    def test_nonzero_rank_emits_nothing(self):
        self.assertIsNone(
            optimizer_event(
                global_step=1,
                local_step=3,
                accumulation_steps=4,
                distributed_rank=1,
                raw_grad_norm=0.25,
            )
        )

    def test_missing_or_nonfinite_norm_cannot_be_success(self):
        for value in (None, float("nan"), float("inf"), -float("inf")):
            event = optimizer_event(
                global_step=2,
                local_step=3,
                accumulation_steps=4,
                distributed_rank=0,
                raw_grad_norm=value,
            )
            self.assertIsNotNone(event)
            self.assertNotEqual(event["event"], "optimizer_step_success")
            self.assertFalse(event["finite"])

    def test_optimizer_ledger_requires_exactly_steps_one_through_n(self):
        events = [
            {
                "event": "optimizer_step_success",
                "global_step": step,
                "distributed_rank": 0,
                "finite": True,
                "raw_grad_norm": 0.5,
            }
            for step in range(1, 21)
        ]
        self.assertEqual(validate_success_step_sequence(events, 20), list(range(1, 21)))
        with self.assertRaises(ValueError):
            validate_success_step_sequence(events[:-1], 20)
        with self.assertRaises(ValueError):
            validate_success_step_sequence(events + [events[-1]], 20)


class CheckpointScheduleTests(unittest.TestCase):
    def test_exact_5_10_20_saves_and_no_other_steps(self):
        ckpts: tuple[int, ...] = ()
        exports: tuple[int, ...] = ()
        saves = []
        for step in range(1, 21):
            next_steps = milestone_save_action(
                global_step=step,
                existing_checkpoint_steps=ckpts,
                existing_export_steps=exports,
            )
            if step in MILESTONE_STEPS:
                saves.append(step)
                ckpts = next_steps
                exports = next_steps
            else:
                self.assertEqual(next_steps, ckpts)
        self.assertEqual(saves, [5, 10, 20])
        self.assertEqual(ckpts, (5, 10, 20))
        self.assertEqual(exports, (5, 10, 20))

    def test_unexpected_or_duplicate_existing_checkpoint_fails_closed(self):
        with self.assertRaises(ValueError):
            milestone_save_action(
                global_step=5,
                existing_checkpoint_steps=(4,),
                existing_export_steps=(),
            )
        with self.assertRaises(ValueError):
            milestone_save_action(
                global_step=10,
                existing_checkpoint_steps=(5, 5),
                existing_export_steps=(5,),
            )

    def test_storage_projection_releases_only_completed_checkpoint_reservations(self):
        start = projected_remaining_bytes(())
        after_five = projected_remaining_bytes((5,))
        after_ten = projected_remaining_bytes((5, 10))
        after_twenty = projected_remaining_bytes((5, 10, 20))
        self.assertEqual(start, 819_300_000_000)
        self.assertGreater(start, after_five)
        self.assertGreater(after_five, after_ten)
        self.assertGreater(after_ten, after_twenty)
        with self.assertRaises(ValueError):
            projected_remaining_bytes((5, 5))
        with self.assertRaises(ValueError):
            projected_remaining_bytes((10,))

    def test_disk_guard_is_applied_after_reserving_remaining_plan(self):
        self.assertEqual(projected_free_bytes(2_035_831_271_424, ()), 1_216_531_271_424)
        self.assertTrue(disk_guard_passes(2_035_831_271_424, ()))
        self.assertFalse(disk_guard_passes(1_900_000_000_000, ()))
        self.assertTrue(disk_guard_passes(1_900_000_000_000, (5, 10, 20)))


class FrozenScheduleTests(unittest.TestCase):
    def test_twenty_updates_are_disjoint_namespaced_4x4_h8_batches(self):
        task_ids = [f"task_{index:02d}" for index in range(1, 21)]
        presentations, seed_rows, batch_map = task03_assets._make_seed_schedule(task_ids)
        self.assertEqual(len(presentations), 80)
        self.assertEqual(len(seed_rows), 2560)
        self.assertEqual(len({row["request_seed"] for row in seed_rows}), 2560)
        self.assertEqual(sorted(batch_map), list(range(1, 21)))
        for protocol_update, task_batch in batch_map.items():
            self.assertEqual(len(task_batch), 4)
            namespace = task03_assets.ROLL_OUT_NAMESPACES[protocol_update - 1]
            rows = [row for row in seed_rows if row["protocol_update"] == protocol_update]
            self.assertEqual(len(rows), 4 * 4 * 8)
            self.assertEqual({row["schedule_update_namespace"] for row in rows}, {namespace})
            self.assertEqual({row["task_id"] for row in rows}, set(task_batch))

    def test_eval_seed_formula_and_grid_are_exact(self):
        entries = [
            {
                "task_id": f"task_{order:02d}",
                "n20_task_order": order,
                "eval_slot": slot,
                "eval_seed": 170000 + order * 10 + slot,
            }
            for order in range(1, 21)
            for slot in (0, 1)
        ]
        seeds = task03_assets._validate_eval_seed_grid(entries)
        self.assertEqual(len(seeds), 40)
        bad = [dict(row) for row in entries]
        bad[0]["eval_seed"] += 1
        with self.assertRaises(RuntimeError):
            task03_assets._validate_eval_seed_grid(bad)

class DataloaderContractTests(unittest.TestCase):
    SOURCE = b'''\
class TurnCreditTrainerMixin:
    def build_dataloader(self, dataset, is_train=True):
        from torchdata.stateful_dataloader import StatefulDataLoader
        import torch
        batch_size = self.cfg.trainer.train_batch_size if is_train else self.cfg.trainer.eval_batch_size
        seeded_generator = torch.Generator()
        seeded_generator.manual_seed(self.cfg.trainer.seed)
        return StatefulDataLoader(
            dataset,
            batch_size=batch_size,
            shuffle=False,
            collate_fn=dataset.collate_fn,
            num_workers=0,
            drop_last=True if is_train else False,
            generator=seeded_generator,
        )
class TurnCreditTrainer(TurnCreditTrainerMixin, RayPPOTrainer):
    pass
'''

    def test_effective_mixin_dataloader_preserves_parquet_row_order(self):
        contract = task03_assets._task02_dataloader_contract(self.SOURCE)
        self.assertEqual(contract["implementation"], "TASK02 TurnCreditTrainerMixin.build_dataloader")
        self.assertFalse(contract["shuffle"])
        self.assertEqual(contract["num_workers"], 0)

    def test_effective_shuffle_or_worker_change_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "shuffle"):
            task03_assets._task02_dataloader_contract(self.SOURCE.replace(b"shuffle=False", b"shuffle=True"))
        with self.assertRaisesRegex(RuntimeError, "num_workers"):
            task03_assets._task02_dataloader_contract(self.SOURCE.replace(b"num_workers=0", b"num_workers=8"))

    def test_trainer_mro_cannot_bypass_the_frozen_loader(self):
        changed = self.SOURCE.replace(
            b"class TurnCreditTrainer(TurnCreditTrainerMixin, RayPPOTrainer):",
            b"class TurnCreditTrainer(RayPPOTrainer, TurnCreditTrainerMixin):",
        )
        with self.assertRaisesRegex(RuntimeError, "MRO"):
            task03_assets._task02_dataloader_contract(changed)


class ConfigDiffContractTests(unittest.TestCase):
    def test_whitelist_matches_actual_changes_and_excludes_noop_assignments(self):
        original = {
            "data": {"train_data": ["old.parquet"], "val_data": []},
            "trainer": {
                "ckpt_path": "/old/checkpoints",
                "export_path": "/old/exports",
                "project_name": "task02",
                "run_name": "task02_run",
                "resume_mode": "none",
                "resume_path": None,
                "eval_before_train": False,
                "eval_interval": -1,
                "ckpt_interval": 1,
                "hf_save_interval": -1,
                "max_ckpts_to_keep": 1,
                "turn_credit": {
                    "condition": "grpo",
                    "accounting_path": "/old/accounting.jsonl",
                    "provenance_path": "/old/provenance.jsonl",
                    "optimizer_event_path": "/old/optimizer_steps.jsonl",
                    "checkpoint_steps": [10001],
                    "save_final_export": True,
                },
                "terminal_rlsd": {"enabled": False, "evidence_dir": "/old/evidence"},
            },
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            source_path = Path(temp_dir) / "task02.json"
            source_path.write_text(json.dumps(original), encoding="utf-8")
            previous = task03_assets.TASK02_CONFIG_PATH
            task03_assets.TASK02_CONFIG_PATH = source_path
            try:
                updated = task03_assets._config_for_task03(original, Path(temp_dir) / "train.parquet")
            finally:
                task03_assets.TASK02_CONFIG_PATH = previous
        self.assertEqual(task03_assets._deep_diff(original, updated), task03_assets.EXPECTED_CONFIG_DIFFS)
        for no_op in (
            "trainer.resume_mode",
            "trainer.resume_path",
            "trainer.eval_before_train",
            "trainer.eval_interval",
            "trainer.hf_save_interval",
        ):
            self.assertNotIn(no_op, task03_assets.EXPECTED_CONFIG_DIFFS)


class BuildOrderingTests(unittest.TestCase):
    def test_config_contract_runs_before_task_root_creation(self):
        module = ast.parse(Path(task03_assets.__file__).read_text(encoding="utf-8"))
        build = next(node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == "build")
        config_calls = [
            node.lineno
            for node in ast.walk(build)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_config_for_task03"
        ]
        root_mkdir_calls = [
            node.lineno
            for node in ast.walk(build)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "mkdir"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "TASK03_ROOT"
        ]
        self.assertEqual(len(config_calls), 1)
        self.assertEqual(len(root_mkdir_calls), 1)
        self.assertLess(config_calls[0], root_mkdir_calls[0])

    def test_model_free_preflight_disables_runtime_bytecode_writes(self):
        env = task03_sealer.model_free_preflight_env(["/frozen/runtime", "/frozen/overlay"])
        self.assertEqual(env["PYTHONPATH"], "/frozen/runtime:/frozen/overlay")
        self.assertEqual(env["PYTHONDONTWRITEBYTECODE"], "1")
        self.assertEqual(env["CUDA_VISIBLE_DEVICES"], "")

    def test_reverse_record_inventory_includes_separately_declared_training_parquet(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest_path = root / "manifests/task03_premodel_manifest.json"
            sums_path = root / "SHA256SUMS"
            parquet_path = root / "data/task03_train_seed17_schedule20001_20020.parquet"
            manifest_path.parent.mkdir(parents=True)
            parquet_path.parent.mkdir(parents=True)
            manifest_path.write_bytes(b"manifest")
            sums_path.write_bytes(b"checksums")
            parquet_path.write_bytes(b"PAR1\\x00test")
            runtime_bytes = b"runtime"
            (root / "runtime.py").write_bytes(runtime_bytes)
            manifest = {
                "artifacts": {
                    "files": {
                        "runtime.py": {
                            "bytes": len(runtime_bytes),
                            "sha256": task03_sealer.sha_file(root / "runtime.py"),
                        }
                    },
                    "training_parquet": {
                        "path": str(parquet_path),
                        "bytes": parquet_path.stat().st_size,
                        "sha256": task03_sealer.sha_file(parquet_path),
                    },
                }
            }
            inventory = task03_sealer.reverse_record_static_files(root, manifest, manifest_path, sums_path)
            self.assertEqual(
                set(inventory),
                {
                    "runtime.py",
                    "data/task03_train_seed17_schedule20001_20020.parquet",
                    "manifests/task03_premodel_manifest.json",
                    "SHA256SUMS",
                },
            )
            self.assertEqual(
                inventory["data/task03_train_seed17_schedule20001_20020.parquet"]["sha256"],
                task03_sealer.sha_file(parquet_path),
            )


class GeneratedLauncherTests(unittest.TestCase):
    @staticmethod
    def _render_train_launcher() -> bytes:
        module = ast.parse(Path(task03_assets.__file__).read_text(encoding="utf-8"))
        assignment = next(
            node
            for node in ast.walk(module)
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "launcher" for target in node.targets)
        )
        value = assignment.value.func.value if isinstance(assignment.value, ast.Call) else assignment.value
        return eval(compile(ast.Expression(value), task03_assets.__file__, "eval"), task03_assets.__dict__).encode()

    def _assert_shell_and_heredoc_syntax(self, script: bytes):
        shell = subprocess.run(["bash", "-n"], input=script, capture_output=True, check=False)
        self.assertEqual(shell.returncode, 0, shell.stderr.decode(errors="replace"))
        bodies = re.findall(rb"<<'PY'\n(.*?)\nPY", script, re.DOTALL)
        self.assertGreater(len(bodies), 0)
        for index, body in enumerate(bodies):
            with self.subTest(heredoc=index):
                ast.parse(body.decode("utf-8"))

    def test_train_launcher_has_projected_disk_and_idle_gpu_gates(self):
        script = self._render_train_launcher()
        self._assert_shell_and_heredoc_syntax(script)
        self.assertIn(b"projected_free_bytes(free,())", script)
        self.assertIn(b"TASK03_TRAIN_START_RESOURCE_PREFLIGHT.json", script)
        self.assertIn(b"os.O_EXCL", script)

    def test_eval_launcher_has_per_condition_projected_disk_gate(self):
        script = task03_assets._task03_eval_launcher()
        self._assert_shell_and_heredoc_syntax(script)
        self.assertIn(b"projected_free_bytes(free,completed_steps)", script)
        self.assertIn(b"_resource_preflight.json", script)
        self.assertIn(b"os.O_EXCL", script)


if __name__ == "__main__":
    unittest.main()
