from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_ROOT = REPO_ROOT / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01"
COMMON_RUNTIME = EVIDENCE_ROOT / "runtime"
TASK03_EVIDENCE_ROOT = Path(
    os.environ.get(
        "TASK04_TASK03_EVIDENCE_ROOT",
        str(REPO_ROOT / "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04"),
    )
).resolve()
TASK03_RUNTIME = TASK03_EVIDENCE_ROOT / "runtime"
BUILDER_DIR = REPO_ROOT / "scripts/formal_v23"
sys.path.insert(0, str(COMMON_RUNTIME))
sys.path.insert(0, str(BUILDER_DIR))

import build_task04_grpo_lr_premodel as builder  # noqa: E402
import task04_eval_dispatch  # noqa: E402
import task04_optimizer_contract as contract  # noqa: E402
import task04_train_bootstrap as task04_bootstrap  # noqa: E402


class Task04OptimizerContractTests(unittest.TestCase):
    def test_live_premodel_audit_cli_is_model_free(self):
        verifier = BUILDER_DIR / "verify_task04_live_premodel.py"
        help_result = subprocess.run(
            [sys.executable, "-B", str(verifier), "--help"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        for flag in ("--bundle-root", "--bundle-commit", "--output"):
            self.assertIn(flag, help_result.stdout)

        import_result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                "import runpy, sys; runpy.run_path(" + repr(str(verifier))
                + ", run_name='task04_live_premodel'); "
                + "assert not any(name == 'torch' or name.startswith(('ray', 'vllm')) "
                + "for name in sys.modules)",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(import_result.returncode, 0, import_result.stderr)

    def test_arm_launcher_is_syntax_valid_and_pins_the_frozen_bootstrap(self):
        launcher = EVIDENCE_ROOT / "runner/launch_task04_lr_arm.sh"
        result = subprocess.run(
            ["bash", "-n", str(launcher)], capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        source = launcher.read_text(encoding="utf-8")
        self.assertIn('LR-LOW)', source)
        self.assertIn('LR-HIGH)', source)
        self.assertIn('TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2', source)
        self.assertNotIn('auth.get("status") != "TASK04_MODEL_CALL_AUTHORIZED"', source)
        self.assertIn('V2 authorization is LR-LOW-only; LR-HIGH is not authorized', source)
        self.assertIn('auth.get("execution_order") != ["LR-LOW"]', source)
        self.assertIn('TASK04_AUTH_SHA256', source)
        self.assertIn('auth.get("binding_hashes", {}).get("task04_premodel_manifest_sha256")', source)
        self.assertIn('auth.get("one_shot", {}).get("no_retry_or_resume")', source)
        self.assertNotIn('auth.get("task04_premodel_manifest_sha256")', source)
        self.assertNotIn('auth.get("no_retry_or_resume")', source)
        self.assertIn('task04_train_bootstrap.py', source)
        self.assertIn('BUNDLE="/mnt/data/ywj/formal_v23_task04_execution_bundle"', source)
        self.assertIn('BOOTSTRAP="$EVIDENCE/runtime/task04_train_bootstrap.py"', source)
        self.assertIn('TASK04_ARM_CONTRACT_DIR="$EVIDENCE/runtime/$ARM"', source)
        self.assertIn('turn_credit_pilot_train.py', source)
        self.assertIn('future_pairs = int(sys.argv[8])', source)
        self.assertIn('LR-HIGH is gated on a reverse-verified LR-LOW seal', source)
        self.assertNotIn('launch_task03.sh', source)

    def test_final_only_milestone_and_no_intermediate_save(self):
        self.assertEqual(contract.MILESTONE_STEPS, (10,))
        for step in (1, 5, 9):
            self.assertEqual(
                contract.milestone_save_action(
                    global_step=step,
                    existing_checkpoint_steps=(),
                    existing_export_steps=(),
                ),
                (),
            )
        self.assertEqual(
            contract.milestone_save_action(
                global_step=10,
                existing_checkpoint_steps=(),
                existing_export_steps=(),
            ),
            (10,),
        )
        self.assertEqual(
            contract.milestone_save_action(
                global_step=11,
                existing_checkpoint_steps=(10,),
                existing_export_steps=(10,),
            ),
            (10,),
        )
        with self.assertRaises(ValueError):
            contract.milestone_save_action(
                global_step=10,
                existing_checkpoint_steps=(5,),
                existing_export_steps=(5,),
            )

    def test_disk_reservation_covers_current_and_future_pairs(self):
        free = 1_544_205_721_600
        pair = contract.CHECKPOINT_EXPORT_PAIR_ESTIMATE_BYTES
        compatibility = contract.COMPATIBILITY_EXPORT_ESTIMATE_BYTES
        self.assertEqual(compatibility, 32_779_000_000)
        self.assertEqual(contract.projected_remaining_bytes((), 1), 409_625_000_000)
        self.assertEqual(contract.projected_remaining_bytes((10,), 1), 245_786_250_000)
        self.assertEqual(contract.projected_remaining_bytes((), 0), 204_812_500_000)
        self.assertEqual(contract.projected_remaining_bytes((10,), 0), 40_973_750_000)
        self.assertEqual(contract.projected_free_bytes(free, (), 1), 1_134_580_721_600)
        self.assertGreaterEqual(contract.projected_free_bytes(free, (), 1), contract.DISK_GUARD_BYTES)
        # Extra U5 retention plus compatibility copies would fail the guard.
        four_pairs_with_contingency = ((4 * pair + 2 * compatibility) * 5 + 3) // 4
        self.assertLess(free - four_pairs_with_contingency, contract.DISK_GUARD_BYTES)
        with self.assertRaises(ValueError):
            contract.projected_remaining_bytes((), 2)

    def test_optimizer_event_and_contiguous_sequence_contract(self):
        self.assertIsNone(
            contract.optimizer_event(
                global_step=1,
                local_step=0,
                accumulation_steps=2,
                distributed_rank=0,
                raw_grad_norm=1.0,
            )
        )
        event = contract.optimizer_event(
            global_step=1,
            local_step=1,
            accumulation_steps=2,
            distributed_rank=0,
            raw_grad_norm=0.25,
        )
        self.assertEqual(event["event"], "optimizer_step_success")
        self.assertEqual(contract.validate_success_step_sequence([event], through_step=1), [1])
        with self.assertRaises(ValueError):
            contract.validate_success_step_sequence([], through_step=1)

    def test_each_ray_import_path_resolves_arm_specific_shim(self):
        for arm, future_pairs in (("lr_low", 1), ("lr_high", 0)):
            shim_dir = COMMON_RUNTIME / arm
            env = os.environ.copy()
            env["PYTHONPATH"] = os.pathsep.join(
                (str(shim_dir), str(COMMON_RUNTIME), str(TASK03_RUNTIME))
            )
            result = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import pathlib, task03_optimizer_contract as c; "
                    "print(pathlib.Path(c.__file__).resolve(), c.MILESTONE_STEPS, "
                    "c.FUTURE_ARM_PAIRS, c.projected_free_bytes(1544205721600, ()))",
                ],
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertIn(str(shim_dir / "task03_optimizer_contract.py"), result.stdout)
            self.assertIn(f"(10,) {future_pairs} ", result.stdout)

    def test_lr_low_unique_contract_is_not_shadowed_by_task03_runtime(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(
            (str(TASK03_RUNTIME), str(COMMON_RUNTIME))
        )
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                "import pathlib, task04_lr_low_optimizer_contract as c; "
                "print(pathlib.Path(c.__file__).resolve(), c.MILESTONE_STEPS, "
                "c.FUTURE_ARM_PAIRS, c.projected_free_bytes(1544205721600, ()))",
            ],
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertIn(
            str(COMMON_RUNTIME / "task04_lr_low_optimizer_contract.py"),
            result.stdout,
        )
        self.assertIn("(10,) 1 ", result.stdout)

    def test_lr_low_bootstrap_rewrites_exact_two_contract_imports(self):
        trainer = TASK03_EVIDENCE_ROOT / "runtime/turn_credit_pilot_train.py"
        source = trainer.read_bytes()
        self.assertEqual(
            source.count(task04_bootstrap.LEGACY_IMPORT),
            task04_bootstrap.EXPECTED_IMPORT_REPLACEMENTS,
        )
        patched = task04_bootstrap.build_lr_low_compat_trainer_bytes(source)
        self.assertNotIn(task04_bootstrap.LEGACY_IMPORT, patched)
        self.assertEqual(
            patched.count(task04_bootstrap.LR_LOW_IMPORT),
            task04_bootstrap.EXPECTED_IMPORT_REPLACEMENTS,
        )
        self.assertEqual(
            source.replace(task04_bootstrap.LEGACY_IMPORT, task04_bootstrap.LR_LOW_IMPORT),
            patched,
        )
        compile(patched, str(trainer), "exec")

    def test_bootstrap_pins_byte_identical_task03_trainer_source(self):
        trainer = (
            TASK03_EVIDENCE_ROOT / "runtime/turn_credit_pilot_train.py"
        )
        actual = hashlib.sha256(trainer.read_bytes()).hexdigest()
        bootstrap = (COMMON_RUNTIME / "task04_train_bootstrap.py").read_text(encoding="utf-8")
        self.assertEqual(actual, "fbd06f09062680a70f6a5f98b5d339978ae6343bc4138a1348a45f45909a456d")
        self.assertIn(actual, bootstrap)


class Task04EvalDispatchTests(unittest.TestCase):
    def test_dispatch_only_adds_two_candidate_targets_and_reuses_frozen_manifest(self):
        evaluator_path = (
            TASK03_EVIDENCE_ROOT / "runtime/task03_eval.py"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            task04_root = root / "task04"
            task03_root = root / "task03"
            n20_root = root / "n20"
            evaluator = task04_eval_dispatch.load_frozen_evaluator(
                evaluator_path=evaluator_path,
                task04_root=task04_root,
                task03_root=task03_root,
                n20_root=n20_root,
            )
            self.assertEqual(
                set(evaluator.EVAL_TARGETS),
                {"TASK04_GRPO_LR_LOW_U10", "TASK04_GRPO_LR_HIGH_U10"},
            )
            self.assertEqual(
                evaluator.MANIFEST,
                task03_root.resolve() / "manifests/task03_eval_manifest.json",
            )
            self.assertEqual(evaluator.ROOT, task04_root.resolve())
            self.assertEqual(evaluator.TASK03_ROOT, task04_root.resolve())
            self.assertEqual(evaluator.TRAIN_PARQUET, n20_root.resolve() / "data/train20_seed17.parquet")
            for model_path, run_path in evaluator.EVAL_TARGETS.values():
                self.assertTrue(model_path.is_relative_to(task04_root.resolve()))
                self.assertTrue(run_path.is_relative_to(task04_root.resolve()))


class Task04PremodelBuilderTests(unittest.TestCase):
    MODEL_INPUT_NAMES = (
        "config.json",
        "generation_config.json",
        "merges.txt",
        "model-00001-of-00005.safetensors",
        "model-00002-of-00005.safetensors",
        "model-00003-of-00005.safetensors",
        "model-00004-of-00005.safetensors",
        "model-00005-of-00005.safetensors",
        "model.safetensors.index.json",
        "tokenizer.json",
        "tokenizer_config.json",
        "vocab.json",
    )

    def _make_synthetic_model_identity(self, root: Path):
        root.mkdir()
        files = {}
        for index, name in enumerate(self.MODEL_INPUT_NAMES):
            payload = f"frozen synthetic model input {index}\n".encode()
            path = root / name
            path.write_bytes(payload)
            files[name] = {
                "bytes": len(payload),
                "path": path.as_posix(),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        frozen = {
            "path": root.as_posix(),
            "realpath": root.resolve().as_posix(),
            "files": files,
        }
        return frozen

    def test_model_identity_verifies_all_frozen_input_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Qwen3-8B"
            frozen = self._make_synthetic_model_identity(root)
            (root / "README.md").write_text("non-loader sidecar", encoding="utf-8")
            verified = builder.verify_model_file_identity(root, frozen)
            self.assertEqual([Path(item["path"]).name for item in verified], sorted(self.MODEL_INPUT_NAMES))
            self.assertEqual(len(verified), 12)

    def test_model_identity_rejects_changed_frozen_shard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Qwen3-8B"
            frozen = self._make_synthetic_model_identity(root)
            with (root / "model-00003-of-00005.safetensors").open("ab") as stream:
                stream.write(b"changed")
            with self.assertRaisesRegex(RuntimeError, "byte size differs|SHA256 differs"):
                builder.verify_model_file_identity(root, frozen)

    def test_parquet_output_parent_is_created_before_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "staging/data/train.parquet"
            builder.ensure_parent_directory(output)
            self.assertTrue(output.parent.is_dir())
        source = Path(builder.__file__).read_text(encoding="utf-8")
        build_body = source[source.index("def build("):source.index("\ndef main(")]
        self.assertLess(
            build_body.index("ensure_parent_directory(data_path)"),
            build_body.index("pq.write_table(table, data_path"),
        )

    def test_model_identity_rejects_unpinned_weight_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Qwen3-8B"
            frozen = self._make_synthetic_model_identity(root)
            (root / "alternate.safetensors").write_bytes(b"unmanifested weights")
            with self.assertRaisesRegex(RuntimeError, "loader-input inventory differs"):
                builder.verify_model_file_identity(root, frozen)

    def test_model_identity_rejects_unpinned_loader_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Qwen3-8B"
            frozen = self._make_synthetic_model_identity(root)
            (root / "special_tokens_map.json").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "loader-input inventory differs"):
                builder.verify_model_file_identity(root, frozen)

    def test_model_identity_rejects_symlinked_frozen_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Qwen3-8B"
            frozen = self._make_synthetic_model_identity(root)
            target = root / "config.json"
            contents = target.read_bytes()
            target.unlink()
            external = Path(tmp) / "external_config.json"
            external.write_bytes(contents)
            target.symlink_to(external)
            with self.assertRaisesRegex(RuntimeError, "missing or is a symlink"):
                builder.verify_model_file_identity(root, frozen)

    def test_schedule_is_exact_first_ten_update_prefix(self):
        source = json.loads(
            (TASK03_EVIDENCE_ROOT / "manifests/task03_training_schedule.json").read_text(encoding="utf-8")
        )
        derived = builder.derive_schedule(source)
        self.assertEqual([item["protocol_update"] for item in derived["batches"]], list(range(1, 11)))
        self.assertEqual(
            [item["schedule_update_namespace"] for item in derived["batches"]],
            list(range(20001, 20011)),
        )
        self.assertEqual(derived["batches"], source["batches"][:10])
        self.assertEqual(derived["total_task_presentations"], 40)
        self.assertEqual(derived["total_canonical_training_trajectories"], 160)
        self.assertEqual(derived["checkpoint_export_steps"], [10])

    def test_seed_map_is_exact_ordered_first_ten_subset(self):
        source = json.loads(
            (TASK03_EVIDENCE_ROOT / "manifests/task03_rollout_seed_map.json").read_text(encoding="utf-8")
        )
        derived = builder.derive_seed_map(source)
        expected = [entry for entry in source["entries"] if int(entry["protocol_update"]) <= 10]
        self.assertEqual(derived["entries"], expected)
        self.assertEqual(derived["entry_count"], 1280)
        self.assertEqual(derived["unique_seed_count"], 1280)
        self.assertEqual(derived["entries"][0]["schedule_update_namespace"], 20001)
        self.assertEqual(derived["entries"][-1]["schedule_update_namespace"], 20010)

    def test_arm_configs_change_only_the_allowlisted_paths(self):
        source = json.loads(
            (TASK03_EVIDENCE_ROOT / "configs/task03_resolved.json").read_text(encoding="utf-8")
        )
        task04_root = Path("/tmp/task04_model_free_config_test")
        expected = {
            "lr_low": (5e-7, "formal_v23_task04_grpo_lr_lr_low"),
            "lr_high": (2e-6, "formal_v23_task04_grpo_lr_lr_high"),
        }
        for arm, (learning_rate, project_name) in expected.items():
            with self.subTest(arm=arm):
                resolved = builder.make_arm_config(source, task04_root, arm, learning_rate)
                self.assertEqual(builder.diff_paths(source, resolved), builder.ALLOWED_CONFIG_DIFFS)
                self.assertEqual(resolved["trainer"]["policy"]["optimizer_config"]["lr"], learning_rate)
                self.assertEqual(resolved["trainer"]["project_name"], project_name)
                self.assertEqual(resolved["trainer"]["turn_credit"]["checkpoint_steps"], [10])
                self.assertFalse(resolved["trainer"]["turn_credit"]["save_final_export"])
                self.assertEqual(resolved["trainer"]["ckpt_interval"], -1)
                self.assertEqual(resolved["trainer"]["hf_save_interval"], -1)

    def test_arm_contract_precedes_common_and_all_frozen_task03_runtime_paths(self):
        source_manifest = json.loads(
            (TASK03_EVIDENCE_ROOT / "manifests/task03_premodel_manifest.json").read_text(encoding="utf-8")
        )
        source_order = source_manifest["effective_runtime_import_plan"]["pythonpath_order"]
        task04_root = Path("/tmp/task04_runtime_order_test")
        for arm in ("lr_low", "lr_high"):
            with self.subTest(arm=arm):
                order = builder.derive_pythonpath_order(task04_root, arm, source_order)
                self.assertEqual(order[0], str(task04_root / "runtime" / arm))
                self.assertEqual(order[1], str(task04_root / "runtime"))
                self.assertEqual(order[2:], source_order)
                self.assertEqual(len(order), len(set(order)))

    def test_importing_builder_does_not_import_arrow_or_model_runtime(self):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                "import sys; sys.path.insert(0, "
                + repr(str(BUILDER_DIR))
                + "); import build_task04_grpo_lr_premodel; "
                + "assert 'pyarrow' not in sys.modules; "
                + "assert not any(name.startswith(('torch', 'ray', 'vllm')) for name in sys.modules)",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
