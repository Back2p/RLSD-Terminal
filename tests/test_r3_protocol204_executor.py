from __future__ import annotations

import ast
import json
import inspect
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import r3_protocol204_executor as executor
sys.path.remove(str(SCRIPTS))
PROBES = ROOT / "tests/probes"
sys.path.insert(0, str(PROBES))
import r3_protocol204_training_child_probe as child_probe
sys.path.remove(str(PROBES))


def temporary_directory():
    candidate = Path("/private/tmp")
    if candidate.is_symlink() or not candidate.is_dir():
        candidate = Path(tempfile.gettempdir()).resolve()
    return tempfile.TemporaryDirectory(dir=str(candidate))


def _function(tree: ast.Module, name: str) -> ast.FunctionDef:
    return next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)


def _strip_trainer_prefix(node: ast.AST) -> ast.AST:
    class Normalize(ast.NodeTransformer):
        def visit_Attribute(self, current: ast.Attribute):
            current = self.generic_visit(current)
            if isinstance(current.value, ast.Name) and current.value.id == "trainer":
                return ast.copy_location(ast.Name(id=current.attr, ctx=current.ctx), current)
            return current

    return ast.fix_missing_locations(Normalize().visit(node))


def _training_update_ast(path: Path, function_name: str) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    function = _function(tree, function_name)
    outer = next(
        node for node in ast.walk(function)
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name) and node.target.id == "epoch"
    )
    batch_loop = next(
        node for node in ast.walk(outer)
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name) and node.target.id == "batch"
    )
    selected_targets = {
        "real_count", "expanded_batch", "arrays", "input_ids", "input_tensor", "targets",
        "attention", "token_count", "global_tokens", "local_loss_sum", "output",
        "selective_positions", "loss_scale", "loss", "raw_grad_norm",
    }
    selected_calls = {
        "all_reduce", "zero_grad", "backward", "step",
    }
    selected = []
    for statement in batch_loop.body:
        target_names = {
            target.id for target in ast.walk(statement)
            if isinstance(target, ast.Name) and isinstance(target.ctx, ast.Store)
        }
        called_names = {
            node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
            for node in ast.walk(statement) if isinstance(node, ast.Call)
            and (isinstance(node.func, ast.Attribute) or isinstance(node.func, ast.Name))
        }
        if target_names.intersection(selected_targets) or called_names.intersection(selected_calls):
            selected.append(ast.dump(_strip_trainer_prefix(statement), include_attributes=False))
    return selected


class Protocol204ExecutorTests(unittest.TestCase):
    def test_frozen_p197_data_loader_restores_legacy_paths_and_keeps_p204_paths(self):
        with temporary_directory() as directory:
            root = Path(directory)
            p204_train = root / "p204-train"
            p204_status = root / "p204-status"
            p204_endpoint = root / "p204-endpoint"
            p197_train = root / "p197-train"
            p197_status = root / "p197-status"
            p197_endpoint = root / "p197-endpoint"
            trainer = types.SimpleNamespace(
                RUN_DIR=p204_train,
                PREFLIGHT=p204_status / "training_preflight.json",
                SFT_ENDPOINT_RUN=p204_endpoint,
            )
            observed = {}

            def load_data():
                observed.update({
                    "RUN_DIR": trainer.RUN_DIR,
                    "PREFLIGHT": trainer.PREFLIGHT,
                    "SFT_ENDPOINT_RUN": trainer.SFT_ENDPOINT_RUN,
                })
                trainer.load_protocol197_execution_binding({"frozen": True})
                return {"frozen": True}, [{"row": 1}]

            def validate_binding(_manifest):
                observed["binding_validation_paths"] = {
                    "RUN_DIR": trainer.RUN_DIR,
                    "PREFLIGHT": trainer.PREFLIGHT,
                    "SFT_ENDPOINT_RUN": trainer.SFT_ENDPOINT_RUN,
                }
                return {"validated": True}

            trainer.load_data = load_data
            trainer.load_protocol197_execution_binding = validate_binding
            trainer.PROTOCOL197_EXECUTION_MANIFEST = root / "p197-binding.json"
            trainer.PROTOCOL197_EXECUTION_MANIFEST.write_text('{"validated":true}\n', encoding="utf-8")
            p197_executor = types.SimpleNamespace(
                RUN_ROOT=p197_train,
                STATUS_ROOT=p197_status,
                ENDPOINT_ROOT=p197_endpoint,
            )
            with (
                patch.object(executor, "TRAIN_ROOT", p204_train),
                patch.object(executor, "STATUS_ROOT", p204_status),
                patch.object(executor, "ENDPOINT_ROOT", p204_endpoint),
            ):
                result = executor.load_frozen_p197_training_data(trainer, p197_executor)

            self.assertEqual(result, ({"frozen": True}, [{"row": 1}], {"validated": True}))
            self.assertEqual({key: observed[key] for key in ("RUN_DIR", "PREFLIGHT", "SFT_ENDPOINT_RUN")}, {
                "RUN_DIR": p197_train,
                "PREFLIGHT": p197_status / "training_preflight.json",
                "SFT_ENDPOINT_RUN": p197_endpoint,
            })
            self.assertEqual(observed["binding_validation_paths"], {
                "RUN_DIR": p197_train,
                "PREFLIGHT": p197_status / "training_preflight.json",
                "SFT_ENDPOINT_RUN": p197_endpoint,
            })
            self.assertEqual(trainer.RUN_DIR, p204_train)
            self.assertEqual(trainer.PREFLIGHT, p204_status / "training_preflight.json")
            self.assertEqual(trainer.SFT_ENDPOINT_RUN, p204_endpoint)

    def test_frozen_p197_data_loader_restores_p204_paths_when_pinned_loader_raises(self):
        with temporary_directory() as directory:
            root = Path(directory)
            p204_train = root / "p204-train"
            p204_status = root / "p204-status"
            p204_endpoint = root / "p204-endpoint"
            p197_executor = types.SimpleNamespace(
                RUN_ROOT=root / "p197-train",
                STATUS_ROOT=root / "p197-status",
                ENDPOINT_ROOT=root / "p197-endpoint",
            )
            trainer = types.SimpleNamespace(
                RUN_DIR=p204_train,
                PREFLIGHT=p204_status / "training_preflight.json",
                SFT_ENDPOINT_RUN=p204_endpoint,
                load_data=lambda: (_ for _ in ()).throw(RuntimeError("frozen check failed")),
            )
            with (
                patch.object(executor, "TRAIN_ROOT", p204_train),
                patch.object(executor, "STATUS_ROOT", p204_status),
                patch.object(executor, "ENDPOINT_ROOT", p204_endpoint),
            ):
                with self.assertRaisesRegex(RuntimeError, "frozen check failed"):
                    executor.load_frozen_p197_training_data(trainer, p197_executor)
            self.assertEqual(trainer.RUN_DIR, p204_train)
            self.assertEqual(trainer.PREFLIGHT, p204_status / "training_preflight.json")
            self.assertEqual(trainer.SFT_ENDPOINT_RUN, p204_endpoint)

    def test_frozen_p197_data_loader_rejects_unexpected_p204_path_remap(self):
        with temporary_directory() as directory:
            root = Path(directory)
            trainer = types.SimpleNamespace(
                RUN_DIR=root / "unexpected-train",
                PREFLIGHT=root / "unexpected-status.json",
                SFT_ENDPOINT_RUN=root / "unexpected-endpoint",
                load_data=lambda: self.fail("loader must not run under an unexpected path binding"),
            )
            p197_executor = types.SimpleNamespace(
                RUN_ROOT=root / "p197-train",
                STATUS_ROOT=root / "p197-status",
                ENDPOINT_ROOT=root / "p197-endpoint",
            )
            with (
                patch.object(executor, "TRAIN_ROOT", root / "p204-train"),
                patch.object(executor, "STATUS_ROOT", root / "p204-status"),
                patch.object(executor, "ENDPOINT_ROOT", root / "p204-endpoint"),
            ):
                with self.assertRaisesRegex(RuntimeError, "output-path bindings changed"):
                    executor.load_frozen_p197_training_data(trainer, p197_executor)

    def test_gate_a_delta_allows_only_protocol204_evidence_subtree(self):
        with temporary_directory() as directory:
            repo_root = Path(directory) / "repo"
            evidence_root = (
                repo_root
                / "docs/evidence/r3_text_reconstructed_20261002/status/protocol204_20261008"
            )
            rows = [
                "A\t" + (evidence_root / "qualification/iterations/new/gate_a.json").relative_to(repo_root).as_posix(),
                "M\tscripts/r3_protocol204_executor.py",
                "M\tcodex/CURRENT_TASK.md",
                "A\tdocs/evidence/r3_text_reconstructed_20261002/status/protocol203/unrelated.json",
                "A\tresults/unrelated.csv",
            ]
            with (
                patch.object(executor, "REPO_ROOT", repo_root),
                patch.object(executor, "AUTH_EVIDENCE_ROOT", evidence_root),
            ):
                self.assertEqual(
                    executor.source_delta_unexpected_paths(rows),
                    [rows[3], rows[4]],
                )

    def test_p197_pinned_sources_are_in_source_inventory_without_overlays(self):
        self.assertIn("scripts/r3_protocol197_executor.py", executor.SOURCE_PATHS.values())
        self.assertIn("scripts/r3_train_sft_protocol197.py", executor.SOURCE_PATHS.values())
        self.assertIn("scripts/r3_sft_job_supervisor_protocol197.py", executor.SOURCE_PATHS.values())
        self.assertTrue(all(name.startswith("p204_") or name.startswith("protocol") or name.startswith("review") or name == "current_task" or name in executor.P197_SOURCE_PATHS for name in executor.SOURCE_PATHS))

    def test_training_child_reuses_pre_runtime_verified_executor_handle(self):
        child = ast.parse(inspect.getsource(executor.training_child))
        loader_calls = [
            node for node in ast.walk(child)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "load_runtime_modules"
        ]
        self.assertEqual(loader_calls, [])
        claimed = inspect.getsource(executor.require_claimed_child)
        self.assertIn("return claim, p197_executor, trainer, endpoint, supervisor, training204", claimed)

    def test_gate_d_retains_real_loader_for_old_bug_mutation(self):
        probe = inspect.getsource(child_probe._install_fixtures)
        self.assertNotIn("executor.load_runtime_modules = lambda", probe)
        self.assertIn('case == "old_bug_mutation"', inspect.getsource(child_probe.worker))
        self.assertIn("executor.load_runtime_modules()", inspect.getsource(child_probe.worker))

    def test_real_loader_reproduces_p204_post_import_guard_error_in_subprocess(self):
        script = (
            "import sys,types; "
            f"sys.path.insert(0, {str(SCRIPTS)!r}); "
            "import r3_protocol204_executor as ex; "
            "sys.modules['torch']=types.ModuleType('torch'); "
            "sys.modules['transformers']=types.ModuleType('transformers'); "
            "ex.load_runtime_modules()"
        )
        result = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True,
            timeout=30, check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Protocol204 model-free path imported runtime modules", result.stderr)
        self.assertIn("torch", result.stderr)
        self.assertIn("transformers", result.stderr)

    def test_gate_d_and_live_readiness_call_the_same_prepare_helper(self):
        for function_name in ("write_gate_d", "ready_to_train", "dispatch"):
            tree = ast.parse(inspect.getsource(getattr(executor, function_name)))
            calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
            prepare_calls = [node for node in calls if isinstance(node.func, ast.Name) and node.func.id == "prepare"]
            self.assertTrue(prepare_calls, function_name)
        prepare_source = inspect.getsource(executor.prepare)
        self.assertIn("live_host_audit(stage)", prepare_source)
        self.assertIn("dispatch_spec(stage", prepare_source)

    def test_prepare_keeps_exact_child_environment_when_normalizing_template(self):
        with temporary_directory() as directory:
            root = Path(directory)
            p197_executor = types.SimpleNamespace(
                safe_job_environment=lambda: {"PATH": "/usr/bin"},
                SUPERVISOR_PATH=root / "supervisor.py",
            )
            status_root = root / "status"
            train_root = root / "training"
            endpoint_root = root / "endpoint"
            absent_paths = {
                name: root / name
                for name in (
                    "train-claim", "train-dispatch", "train-log", "train-submission",
                    "endpoint-claim", "endpoint-dispatch", "endpoint-log", "endpoint-submission",
                )
            }
            host_audit = {
                "host": executor.EXPECTED_HOST,
                "gpus": [],
                "related_processes": [],
                "disk_free_bytes": 0,
                "disk_reserve_bytes": 0,
                "disk_projected_free_bytes": 0,
                "disk_guard_bytes": 0,
                "training_root_absent": True,
                "endpoint_root_absent": True,
            }
            with (
                patch.object(executor, "require_model_free_imports"),
                patch.object(
                    executor,
                    "load_runtime_modules",
                    return_value=(p197_executor, object(), object(), object(), object()),
                ),
                patch.object(executor, "p198_binding", return_value={}),
                patch.object(executor, "input_hashes", return_value=({}, {})),
                patch.object(executor, "source_hashes", return_value={}),
                patch.object(executor, "validate_torchinductor_cache_path", return_value={}),
                patch.object(executor, "live_host_audit", return_value=host_audit),
                patch.object(executor, "STATUS_ROOT", status_root),
                patch.object(executor, "TRAIN_ROOT", train_root),
                patch.object(executor, "ENDPOINT_ROOT", endpoint_root),
                patch.object(executor, "TRAIN_CLAIM", absent_paths["train-claim"]),
                patch.object(executor, "TRAIN_DISPATCH", absent_paths["train-dispatch"]),
                patch.object(executor, "TRAIN_LOG", absent_paths["train-log"]),
                patch.object(executor, "TRAIN_SUBMISSION", absent_paths["train-submission"]),
                patch.object(executor, "ENDPOINT_CLAIM", absent_paths["endpoint-claim"]),
                patch.object(executor, "ENDPOINT_DISPATCH", absent_paths["endpoint-dispatch"]),
                patch.object(executor, "ENDPOINT_LOG", absent_paths["endpoint-log"]),
                patch.object(executor, "ENDPOINT_SUBMISSION", absent_paths["endpoint-submission"]),
            ):
                prepared = executor.prepare("training", require_status_root_absent=True)
            environment = prepared["dispatch_spec"]["environment"]
            self.assertEqual(environment["R3_PROTOCOL204_AUTHORIZATION_SHA256"], executor.P204_ZERO)
            self.assertEqual(environment["R3_PROTOCOL204_EXECUTION_BINDING_SHA256"], executor.P204_ZERO)
            self.assertEqual(
                prepared["dispatch_template"]["environment"]["R3_PROTOCOL204_AUTHORIZATION_SHA256"],
                "<AUTHORIZATION_SHA256>",
            )
            self.assertEqual(
                prepared["dispatch_template"]["environment"]["R3_PROTOCOL204_EXECUTION_BINDING_SHA256"],
                "<EXECUTION_BINDING_SHA256>",
            )
            self.assertIsNot(environment, prepared["dispatch_template"]["environment"])
            self.assertFalse(status_root.exists())
            self.assertFalse(train_root.exists())
            self.assertFalse(endpoint_root.exists())

    def test_gate_d_shared_base_fixtures_are_parent_created_and_read_only_in_workers(self):
        with temporary_directory() as directory:
            root = Path(directory)
            child_probe._prepare_base_endpoint_fixtures(root)
            files = (
                root / "paired_manifest.json",
                root / "base_endpoint_summary.json",
                root / "base_endpoint_seal.json",
            )
            hashes_before = {path.name: executor.sha_file(path) for path in files}
            expected = (
                {"trajectories": "a" * 64, "assistant_outputs": "b" * 64},
                {"protocol204_probe": True},
            )
            for _rank in range(8):
                self.assertEqual(child_probe._load_base_endpoint_fixtures(root), expected)
            self.assertEqual(
                {path.name: executor.sha_file(path) for path in files},
                hashes_before,
            )
        worker_source = inspect.getsource(child_probe._install_fixtures)
        orchestrator_source = inspect.getsource(child_probe.orchestrate)
        self.assertIn("_load_base_endpoint_fixtures(work_root)", worker_source)
        prepare_fixtures = "_prepare_base_endpoint_fixtures(case_root)"
        self.assertEqual(orchestrator_source.count(prepare_fixtures), 1)
        self.assertLess(
            orchestrator_source.index(prepare_fixtures),
            orchestrator_source.index("subprocess.run("),
        )

    def test_gate_d_dispatch_hash_fixtures_are_parent_created_and_read_only_in_workers(self):
        with temporary_directory() as directory:
            root = Path(directory)
            child_probe._prepare_training_dispatch_hash_fixtures(root)
            paths = child_probe._load_training_dispatch_hash_fixtures(root)
            hashes_before = {key: executor.sha_file(path) for key, path in paths.items()}
            for _rank in range(8):
                self.assertEqual(child_probe._load_training_dispatch_hash_fixtures(root), paths)
            self.assertEqual(
                {key: executor.sha_file(path) for key, path in paths.items()},
                hashes_before,
            )
        worker_source = inspect.getsource(child_probe._install_fixtures)
        orchestrator_source = inspect.getsource(child_probe.orchestrate)
        self.assertIn("_load_training_dispatch_hash_fixtures(work_root)", worker_source)
        prepare_fixtures = "_prepare_training_dispatch_hash_fixtures(case_root)"
        self.assertEqual(orchestrator_source.count(prepare_fixtures), 1)
        self.assertLess(
            orchestrator_source.index(prepare_fixtures),
            orchestrator_source.index("subprocess.run("),
        )

    def test_gate_d_protocol197_execution_manifest_is_parent_created_and_read_only(self):
        with temporary_directory() as directory:
            root = Path(directory)
            path = child_probe._prepare_protocol197_execution_manifest_fixture(root)
            original = path.read_bytes()
            self.assertEqual(
                json.loads(original),
                {"probe_fixture": "protocol197-execution-manifest-hash-only"},
            )
            digest = executor.sha_file(path)
            for _rank in range(8):
                self.assertEqual(child_probe._load_protocol197_execution_manifest_fixture(root), path)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(executor.sha_file(path), digest)

        with temporary_directory() as directory:
            root = Path(directory)
            path = child_probe._prepare_protocol197_execution_manifest_fixture(root)
            path.write_text('{"probe_fixture":"tampered"}\n', encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "fixture changed"):
                child_probe._load_protocol197_execution_manifest_fixture(root)

        worker_source = inspect.getsource(child_probe._install_fixtures)
        orchestrator_source = inspect.getsource(child_probe.orchestrate)
        self.assertIn("_load_protocol197_execution_manifest_fixture(work_root)", worker_source)
        prepare_fixtures = "_prepare_protocol197_execution_manifest_fixture(case_root)"
        self.assertEqual(orchestrator_source.count(prepare_fixtures), 1)
        self.assertLess(
            orchestrator_source.index(prepare_fixtures),
            orchestrator_source.index("subprocess.run("),
        )

    def test_gate_d_tampered_environment_setup_does_not_read_positive_case_fixtures(self):
        with temporary_directory() as directory:
            root = Path(directory)
            original_pythonpath = os.environ.get("PYTHONPATH")
            (root / "model-placeholder").mkdir()
            (root / "model-placeholder/config.json").write_text('{"model_type":"qwen3"}\n', encoding="utf-8")
            (root / "training-placeholder").mkdir()
            (root / "training-placeholder/RUN_STARTED.json").write_text('{"probe_fixture":true}\n', encoding="utf-8")
            p197_executor = types.SimpleNamespace()
            trainer = types.SimpleNamespace()
            endpoint = types.SimpleNamespace()
            runtime = types.SimpleNamespace()
            with (
                patch.dict(os.environ, {"RANK": "0", "PYTHONPATH": "sealed"}),
                patch.object(child_probe.executor, "TRAIN_ROOT", root / "training-placeholder"),
                patch.object(child_probe.executor, "STATUS_ROOT", root / "status-placeholder"),
                patch.object(child_probe.executor, "ENDPOINT_ROOT", root / "endpoint-placeholder"),
                patch.object(child_probe.executor, "TRAIN_CLAIM", root / "status-placeholder/training.claim.json"),
                patch.object(child_probe.executor, "TRAIN_AUTH", root / "status-placeholder/training.authorization.json"),
                patch.object(child_probe.executor, "EXECUTION_BINDING", root / "status-placeholder/training.execution_binding.json"),
                patch.object(child_probe.executor, "require_claimed_child", lambda _stage: None),
                patch.object(
                    child_probe.executor,
                    "load_runtime_modules",
                    return_value=(p197_executor, trainer, endpoint, None, runtime),
                ),
                patch.object(
                    child_probe,
                    "_load_protocol197_execution_manifest_fixture",
                    side_effect=AssertionError("negative case read positive-case manifest fixture"),
                ),
                patch.object(
                    child_probe,
                    "_load_base_endpoint_fixtures",
                    side_effect=AssertionError("negative case read positive-case endpoint fixtures"),
                ),
                patch.object(
                    child_probe,
                    "_load_training_dispatch_hash_fixtures",
                    side_effect=AssertionError("negative case read positive-case dispatch fixtures"),
                ),
            ):
                result = child_probe._install_fixtures(
                    "tampered_env", root, {"PYTHONPATH": "sealed"}
                )
                self.assertEqual(result["rank"], 0)
                self.assertEqual(os.environ["PYTHONPATH"], "/protocol204/probe/tampered")
                self.assertFalse((root / "protocol197_execution_manifest.json").exists())
            self.assertEqual(os.environ.get("PYTHONPATH"), original_pythonpath)

    def test_gate_d_valid_rank_record_attests_actual_torch_and_transformers_imports(self):
        tree = ast.parse(Path(child_probe.__file__).read_text(encoding="utf-8"))
        worker = _function(tree, "worker")
        valid_branch = next(
            node for node in worker.body
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Compare)
            and isinstance(node.test.left, ast.Name)
            and node.test.left.id == "case"
            and any(isinstance(value, ast.Constant) and value.value == "valid"
                    for value in node.test.comparators)
        )
        result_assignment = next(
            node for node in valid_branch.body
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "result" for target in node.targets)
        )
        self.assertIsInstance(result_assignment.value, ast.Dict)
        fields = {
            key.value: value
            for key, value in zip(result_assignment.value.keys, result_assignment.value.values)
            if isinstance(key, ast.Constant) and isinstance(key.value, str)
        }
        self.assertIn("torch_imported", fields)
        self.assertIn("transformers_imported", fields)
        expected = {
            "torch_imported": ast.Compare(
                left=ast.Constant(value="torch"), ops=[ast.In()],
                comparators=[ast.Attribute(value=ast.Name(id="sys", ctx=ast.Load()), attr="modules", ctx=ast.Load())],
            ),
            "transformers_imported": ast.Compare(
                left=ast.Constant(value="transformers"), ops=[ast.In()],
                comparators=[ast.Attribute(value=ast.Name(id="sys", ctx=ast.Load()), attr="modules", ctx=ast.Load())],
            ),
        }
        for name, expression in expected.items():
            self.assertEqual(ast.dump(fields[name]), ast.dump(expression))

    def test_gate_d_audit_json_normalizer_preserves_nested_paths_and_rejects_unknown_values(self):
        value = {
            "dispatch_spec": {
                "claim_path": Path("/tmp/probe/training.claim.json"),
                "argv": ("python", "child"),
            },
            "gpus": [{"index": 0, "memory_used_mib": 0}],
        }
        normalized = executor.json_safe_audit_value(value)
        self.assertEqual(normalized, {
            "dispatch_spec": {
                "claim_path": "/tmp/probe/training.claim.json",
                "argv": ["python", "child"],
            },
            "gpus": [{"index": 0, "memory_used_mib": 0}],
        })
        json.dumps(normalized)
        with self.assertRaisesRegex(TypeError, "unsupported value type"):
            executor.json_safe_audit_value({"unexpected": object()})

    def test_gate_d_probe_binds_all_three_p204_output_paths_consistently(self):
        with temporary_directory() as directory:
            root = Path(directory)
            trainer = types.SimpleNamespace()
            train_root = root / "training-placeholder"
            status_root = root / "status-placeholder"
            endpoint_root = root / "endpoint-placeholder"
            child_probe._bind_probe_output_paths(
                trainer,
                train_root=train_root,
                status_root=status_root,
                endpoint_root=endpoint_root,
            )
            self.assertEqual(
                (trainer.RUN_DIR, trainer.PREFLIGHT, trainer.SFT_ENDPOINT_RUN),
                (train_root, status_root / "training_preflight.json", endpoint_root),
            )
            self.assertEqual(
                (executor.TRAIN_ROOT, executor.STATUS_ROOT, executor.ENDPOINT_ROOT),
                (train_root, status_root, endpoint_root),
            )

    def test_gate_d_probe_tree_is_closed_world_and_includes_every_rank_artifact(self):
        with temporary_directory() as directory:
            repo_root = Path(directory) / "repo"
            probe_root = repo_root / "docs/evidence/qualification/probe"
            with patch.object(executor, "REPO_ROOT", repo_root):
                expected = executor.gate_d_probe_relative_paths(probe_root)
                for relative in expected:
                    path = repo_root / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("{}\n", encoding="utf-8")
                self.assertEqual(executor.verify_gate_d_probe_tree(probe_root), expected)
                (probe_root / "unexpected.txt").write_text("unexpected\n", encoding="utf-8")
                with self.assertRaisesRegex(RuntimeError, "inventory mismatch"):
                    executor.verify_gate_d_probe_tree(probe_root)

    def test_gate_d_writes_only_repo_gate_records_before_any_run_claim(self):
        with temporary_directory() as directory:
            root = Path(directory)
            gate_root = root / "repo" / "docs" / "evidence" / "qualification"
            status_root = root / "runtime-status"
            train_root = root / "training-run"
            endpoint_root = root / "endpoint-run"
            fake_prepared = {
                "source_bindings": {"executor": "a" * 64},
                "input_bindings": {"manifest": "b" * 64},
                "dispatch_template": {"argv": ["python", "child"]},
                "fresh_host_audit": {"host": executor.EXPECTED_HOST, "model_calls": 0},
                "cache_path_audit": {"exists": True},
                "dispatch_spec": {"argv": ["python", "child"], "environment": {"PATH": "/usr/bin"}},
                "production_paths_absent": {
                    "training_root": True, "endpoint_root": True,
                    "training_claim": True, "endpoint_claim": True,
                },
                "runtime_status_root_absent": True,
            }
            probe_summary = {
                "status": "R3_PROTOCOL204_EIGHT_RANK_TRAINING_CHILD_PREFLIGHT_PASS",
                "world_size": 8,
                "source_bindings": fake_prepared["source_bindings"],
                "training_environment_sha256": executor.canonical_sha(fake_prepared["dispatch_spec"]["environment"]),
                "training_dispatch_template_sha256": executor.canonical_sha(fake_prepared["dispatch_template"]),
                "cases": {
                    "valid": {
                        "rank_count": 8, "loader_invocations_total": 8,
                        "child_environment_sha256": executor.canonical_sha(fake_prepared["dispatch_spec"]["environment"]),
                        "torch_imported_ranks": 8, "transformers_imported_ranks": 8,
                        "target_weights_loaded_total": 0, "target_weight_file_reads_total": 0,
                        "production_model_load_attestations_total": 8, "cuda_initialized_ranks": 0,
                        "forbidden_operation_invocations": {
                            "model_forward": 0, "generation": 0, "optimizer_construction": 0,
                            "optimizer_step": 0, "backward": 0, "endpoint_evaluation": 0,
                        },
                    },
                    "tampered_env": {
                        "rank_count": 8, "loader_invocations_total": 0,
                        "child_environment_sha256": executor.canonical_sha(fake_prepared["dispatch_spec"]["environment"]),
                        "torch_imported_ranks": 0, "transformers_imported_ranks": 0,
                    },
                },
                "model_calls": 0, "target_model_loads": 0, "target_weights_loaded": 0,
                "model_forward_calls": 0, "generation_requests": 0, "optimizer_updates": 0,
                "critic_calls": 0, "teacher_forwards": 0, "endpoint_trajectories": 0,
            }

            def fake_probe(argv, **_kwargs):
                probe_root = Path(argv[-1])
                probe_root.mkdir(parents=True)
                (probe_root / "probe_summary.json").write_text(json.dumps(probe_summary), encoding="utf-8")
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(probe_summary), stderr="")

            with (
                patch.object(executor, "REPO_ROOT", root / "repo"),
                patch.object(executor, "GATE_ROOT", gate_root),
                patch.object(executor, "GATE_D", gate_root / "gate_d.json"),
                patch.object(executor, "GATE_D_LOG", gate_root / "gate_d_log.json"),
                patch.object(executor, "TRAINING_CHILD_PROBE", root / "repo" / "probe.py"),
                patch.object(executor, "PINNED_PYTHON", "/pinned/python"),
                patch.object(executor, "STATUS_ROOT", status_root),
                patch.object(executor, "TRAIN_ROOT", train_root),
                patch.object(executor, "ENDPOINT_ROOT", endpoint_root),
                patch.object(executor, "TRAIN_CLAIM", status_root / "training.claim.json"),
                patch.object(executor, "require_source_reverse_verification", return_value={"verified_commit": "1" * 40}),
                patch.object(executor, "prepare", side_effect=[fake_prepared, fake_prepared]) as shared_prepare,
                patch.object(executor.subprocess, "run", side_effect=fake_probe) as probe_run,
                patch.object(executor, "verify_gate_d_probe_tree", return_value=set()),
            ):
                result = executor.write_gate_d()
            self.assertEqual(shared_prepare.call_args.args, ("training",))
            self.assertEqual(shared_prepare.call_count, 2)
            self.assertEqual(probe_run.call_count, 1)
            self.assertIn("orchestrate", probe_run.call_args.args[0])
            self.assertIn("--work-root", probe_run.call_args.args[0])
            self.assertEqual(result["status"], "R3_PROTOCOL204_GATE_D_LIVE_PREMODEL_PASS")
            self.assertIn("probe_files_sha256", result)
            self.assertTrue((gate_root / "gate_d.json").is_file())
            self.assertTrue((gate_root / "gate_d_log.json").is_file())
            self.assertFalse(status_root.exists())
            self.assertFalse(train_root.exists())
            self.assertFalse(endpoint_root.exists())
            self.assertFalse((status_root / "training.claim.json").exists())

    def test_gate_b_preserves_failed_attempt_and_allows_fresh_non_overwriting_retry(self):
        with temporary_directory() as directory:
            root = Path(directory)
            repo_root = root / "repo"
            tests_root = repo_root / "tests"
            tests_root.mkdir(parents=True)
            for name in ("test_r3_protocol204_contract.py", "test_r3_protocol204_executor.py"):
                (tests_root / name).write_text("# fixture\n", encoding="utf-8")
            gate_root = repo_root / "docs/evidence/qualification"
            gate_root.mkdir(parents=True)
            attempts_root = gate_root / "gate_b_attempts"
            gate_a = gate_root / "gate_a.json"
            gate_b = gate_root / "gate_b.json"
            source_bindings = {"p204_executor": "a" * 64}
            responses = [
                types.SimpleNamespace(
                    returncode=1,
                    stdout="1 passed, 1 failed in 0.1s\n",
                    stderr="first attempt failed\n",
                ),
                types.SimpleNamespace(
                    returncode=0,
                    stdout="3 passed in 0.1s\n",
                    stderr="",
                ),
            ]
            with (
                patch.object(executor, "REPO_ROOT", repo_root),
                patch.object(executor, "GATE_ROOT", gate_root),
                patch.object(executor, "GATE_A", gate_a),
                patch.object(executor, "GATE_B", gate_b),
                patch.object(executor, "GATE_B_ATTEMPTS", attempts_root),
                patch.object(executor, "PINNED_PYTHON", "/pinned/python"),
                patch.object(executor, "source_hashes", return_value=source_bindings),
                patch.object(executor, "read_json", return_value={"p204_source_sha256": source_bindings}),
                patch.object(executor, "require_model_free_imports"),
                patch.object(executor.time, "time_ns", side_effect=[101, 102, 201, 202]),
                patch.object(executor.subprocess, "run", side_effect=responses) as run,
            ):
                with self.assertRaisesRegex(RuntimeError, "attempt retained"):
                    executor.write_gate_b()
                self.assertFalse(gate_b.exists())
                first_dirs = sorted(attempts_root.iterdir())
                self.assertEqual(len(first_dirs), 1)
                first_output = first_dirs[0] / "pytest_output.json"
                first_bytes = first_output.read_bytes()
                first_record = json.loads(first_bytes)
                self.assertEqual(first_record["status"], "R3_PROTOCOL204_GATE_B_ATTEMPT_FINISHED")
                self.assertEqual(first_record["summary"], {"passed": 1, "skipped": 0, "failed": 1, "errors": 0})

                sealed = executor.write_gate_b()

            self.assertEqual(run.call_count, 2)
            self.assertEqual(sealed["test_count_passed"], 3)
            self.assertEqual(sealed["skipped"], 0)
            self.assertEqual(len(list(attempts_root.iterdir())), 2)
            self.assertEqual(first_output.read_bytes(), first_bytes)
            successful = repo_root / sealed["successful_attempt_output_relative"]
            self.assertEqual(executor.sha_file(successful), sealed["successful_attempt_output_sha256"])
            self.assertEqual(json.loads(successful.read_text(encoding="utf-8"))["summary"]["passed"], 3)

    def test_gate_b_timeout_is_retained_without_a_pass_attestation(self):
        with temporary_directory() as directory:
            root = Path(directory)
            repo_root = root / "repo"
            tests_root = repo_root / "tests"
            tests_root.mkdir(parents=True)
            for name in ("test_r3_protocol204_contract.py", "test_r3_protocol204_executor.py"):
                (tests_root / name).write_text("# fixture\n", encoding="utf-8")
            gate_root = repo_root / "docs/evidence/qualification"
            gate_root.mkdir(parents=True)
            attempts_root = gate_root / "gate_b_attempts"
            source_bindings = {"p204_executor": "b" * 64}
            timeout = subprocess.TimeoutExpired(
                cmd=["pytest"], timeout=1800, output=b"partial stdout", stderr=b"partial stderr"
            )
            with (
                patch.object(executor, "REPO_ROOT", repo_root),
                patch.object(executor, "GATE_ROOT", gate_root),
                patch.object(executor, "GATE_A", gate_root / "gate_a.json"),
                patch.object(executor, "GATE_B", gate_root / "gate_b.json"),
                patch.object(executor, "GATE_B_ATTEMPTS", attempts_root),
                patch.object(executor, "PINNED_PYTHON", "/pinned/python"),
                patch.object(executor, "source_hashes", return_value=source_bindings),
                patch.object(executor, "read_json", return_value={"p204_source_sha256": source_bindings}),
                patch.object(executor, "require_model_free_imports"),
                patch.object(executor.subprocess, "run", side_effect=timeout),
            ):
                with self.assertRaisesRegex(RuntimeError, "timed out"):
                    executor.write_gate_b()
            attempt_dirs = list(attempts_root.iterdir())
            self.assertEqual(len(attempt_dirs), 1)
            record = json.loads((attempt_dirs[0] / "pytest_output.json").read_text(encoding="utf-8"))
            self.assertEqual(record["status"], "R3_PROTOCOL204_GATE_B_ATTEMPT_TIMEOUT")
            self.assertEqual(record["stdout"], "partial stdout")
            self.assertEqual(record["stderr"], "partial stderr")
            self.assertFalse((gate_root / "gate_b.json").exists())

    def test_gate_b_source_change_during_pytest_is_retained_but_never_passes(self):
        with temporary_directory() as directory:
            root = Path(directory)
            repo_root = root / "repo"
            tests_root = repo_root / "tests"
            tests_root.mkdir(parents=True)
            for name in ("test_r3_protocol204_contract.py", "test_r3_protocol204_executor.py"):
                (tests_root / name).write_text("# fixture\n", encoding="utf-8")
            gate_root = repo_root / "docs/evidence/qualification"
            gate_root.mkdir(parents=True)
            attempts_root = gate_root / "gate_b_attempts"
            initial = {"p204_executor": "a" * 64}
            changed = {"p204_executor": "b" * 64}
            response = types.SimpleNamespace(returncode=0, stdout="2 passed in 0.1s\n", stderr="")
            with (
                patch.object(executor, "REPO_ROOT", repo_root),
                patch.object(executor, "GATE_ROOT", gate_root),
                patch.object(executor, "GATE_A", gate_root / "gate_a.json"),
                patch.object(executor, "GATE_B", gate_root / "gate_b.json"),
                patch.object(executor, "GATE_B_ATTEMPTS", attempts_root),
                patch.object(executor, "PINNED_PYTHON", "/pinned/python"),
                patch.object(executor, "source_hashes", side_effect=[initial, initial, changed]),
                patch.object(executor, "read_json", return_value={"p204_source_sha256": initial}),
                patch.object(executor, "require_model_free_imports"),
                patch.object(executor.subprocess, "run", return_value=response),
            ):
                with self.assertRaisesRegex(RuntimeError, "source files changed"):
                    executor.write_gate_b()
            self.assertFalse((gate_root / "gate_b.json").exists())
            outputs = list(attempts_root.glob("*/pytest_output.json"))
            self.assertEqual(len(outputs), 1)
            record = json.loads(outputs[0].read_text(encoding="utf-8"))
            self.assertEqual(record["gate_result"], "FAIL")
            self.assertFalse(record["sources_unchanged_during_attempt"])

    def test_gate_b_source_reverse_verification_covers_all_attempt_files(self):
        with temporary_directory() as directory:
            root = Path(directory)
            repo_root = root / "repo"
            gate_root = repo_root / "docs/evidence/qualification"
            attempts_root = gate_root / "gate_b_attempts"
            attempt_dir = attempts_root / "attempt_1"
            attempt_dir.mkdir(parents=True)
            started_path = attempt_dir / "attempt_started.json"
            output_path = attempt_dir / "pytest_output.json"
            binding = {
                "argv": ["python", "-m", "pytest"],
                "environment_sha256": "c" * 64,
                "source_bindings": {"p204_executor": "b" * 64},
            }
            started = {
                "status": "R3_PROTOCOL204_GATE_B_ATTEMPT_STARTED",
                "attempt_id": "attempt_1",
                "attempt_binding": binding,
                "attempt_binding_sha256": executor.canonical_sha(binding),
            }
            executor.write_new_json(started_path, started)
            output = {
                "status": "R3_PROTOCOL204_GATE_B_ATTEMPT_FINISHED",
                "gate_result": "PASS",
                "attempt_id": "attempt_1",
                "attempt_started_sha256": executor.sha_file(started_path),
                "attempt_binding": binding,
                "source_bindings_after": {"p204_executor": "b" * 64},
                "sources_unchanged_during_attempt": True,
                "returncode": 0,
                "summary": {"passed": 20, "skipped": 0, "failed": 0, "errors": 0},
            }
            executor.write_new_json(output_path, output)
            gate_b_path = gate_root / "gate_b.json"
            executor.write_new_json(gate_b_path, {
                "successful_attempt_id": "attempt_1",
                "successful_attempt_output_relative": output_path.relative_to(repo_root).as_posix(),
                "successful_attempt_output_sha256": executor.sha_file(output_path),
                "successful_attempt_started_sha256": executor.sha_file(started_path),
                "source_bindings": {"p204_executor": "b" * 64},
            })
            gate_a_path = gate_root / "gate_a.json"
            gate_a_path.write_text("{}\n", encoding="utf-8")
            with (
                patch.object(executor, "REPO_ROOT", repo_root),
                patch.object(executor, "GATE_ROOT", gate_root),
                patch.object(executor, "GATE_A", gate_a_path),
                patch.object(executor, "GATE_B", gate_b_path),
                patch.object(executor, "GATE_B_ATTEMPTS", attempts_root),
                patch.object(executor, "SOURCE_REVERSE", gate_root / "source_reverse.json"),
                patch.object(executor, "verify_github_record", return_value={"verified_commit": "1" * 40}) as verify,
            ):
                executor.require_source_reverse_verification()
            expected = verify.call_args.args[2]
            self.assertIn(gate_a_path.relative_to(repo_root).as_posix(), expected)
            self.assertIn(gate_b_path.relative_to(repo_root).as_posix(), expected)
            self.assertIn(started_path.relative_to(repo_root).as_posix(), expected)
            self.assertIn(output_path.relative_to(repo_root).as_posix(), expected)

    def test_gate_d_reverse_verification_covers_all_gate_attestations_and_test_attempts(self):
        with temporary_directory() as directory:
            repo_root = Path(directory) / "repo"
            gate_root = repo_root / "docs/evidence/qualification"
            attempts_root = gate_root / "gate_b_attempts"
            attempt_dir = attempts_root / "attempt_1"
            attempt_dir.mkdir(parents=True)
            started = attempt_dir / "attempt_started.json"
            output = attempt_dir / "pytest_output.json"
            started.write_text("{}\n", encoding="utf-8")
            output.write_text("{}\n", encoding="utf-8")
            probe_root = gate_root / "probe"
            probe_files = {"docs/evidence/qualification/probe/probe_summary.json"}
            expected_probe_root = probe_root.relative_to(repo_root).as_posix()
            with (
                patch.object(executor, "REPO_ROOT", repo_root),
                patch.object(executor, "GATE_ROOT", gate_root),
                patch.object(executor, "GATE_A", gate_root / "gate_a.json"),
                patch.object(executor, "GATE_B", gate_root / "gate_b.json"),
                patch.object(executor, "GATE_C", gate_root / "gate_c.json"),
                patch.object(executor, "GATE_D", gate_root / "gate_d.json"),
                patch.object(executor, "GATE_D_LOG", gate_root / "gate_d_log.json"),
                patch.object(executor, "GATE_D_REVERSE", gate_root / "gate_d_reverse.json"),
                patch.object(executor, "SOURCE_REVERSE", gate_root / "source_reverse.json"),
                patch.object(executor, "GATE_B_ATTEMPTS", attempts_root),
                patch.object(executor, "read_json", return_value={"probe_root_relative": expected_probe_root}),
                patch.object(executor, "gate_d_probe_relative_paths", return_value=probe_files),
                patch.object(executor, "verify_github_record", return_value={"verified_commit": "2" * 40}) as verify,
            ):
                executor.require_gate_d_reverse_verification()
            expected = verify.call_args.args[2]
            gate_record_paths = {
                "docs/evidence/qualification/gate_a.json",
                "docs/evidence/qualification/gate_b.json",
                "docs/evidence/qualification/gate_c.json",
                "docs/evidence/qualification/gate_d.json",
                "docs/evidence/qualification/gate_d_log.json",
                "docs/evidence/qualification/source_reverse.json",
                started.relative_to(repo_root).as_posix(),
                output.relative_to(repo_root).as_posix(),
            }
            self.assertTrue(gate_record_paths.issubset(expected))
            self.assertIn(next(iter(probe_files)), expected)

    def test_environment_evidence_redacts_secret_values_but_keeps_exact_map_hashable(self):
        environment = {
            "PATH": "/usr/bin",
            "GITHUB_TOKEN": "do-not-publish",
            "R3_PROTOCOL204_STAGE": "training",
        }
        observed = executor.redacted_environment(environment)
        self.assertEqual(observed["GITHUB_TOKEN"], "<redacted>")
        self.assertEqual(observed["PATH"], "/usr/bin")
        self.assertEqual(executor.canonical_sha(environment), executor.canonical_sha(dict(environment)))

    def test_endpoint_host_audit_reports_stage_specific_root_presence(self):
        with temporary_directory() as directory:
            root = Path(directory)
            training = root / "training"
            training.mkdir()
            endpoint = root / "endpoint"
            disk = types.SimpleNamespace(free=1_300_000_000_000)
            gpu_stdout = "\n".join(f"{i}, NVIDIA GeForce RTX 4090, 0, 0" for i in range(8))
            completed = types.SimpleNamespace(stdout=gpu_stdout, returncode=0)
            with (
                patch.object(executor, "EXPECTED_HOST", "test-host"),
                patch.object(executor.socket, "gethostname", return_value="test-host"),
                patch.object(executor.subprocess, "run", return_value=completed),
                patch.object(executor, "process_inventory", return_value=[]),
                patch.object(executor.shutil, "disk_usage", return_value=disk),
                patch.object(executor, "TRAIN_ROOT", training),
                patch.object(executor, "ENDPOINT_ROOT", endpoint),
            ):
                audit = executor.live_host_audit("endpoint")
            self.assertFalse(audit["training_root_absent"])
            self.assertTrue(audit["endpoint_root_absent"])
            self.assertEqual(audit["disk_projected_free_bytes"], 1_250_000_000_000)

    def test_endpoint_preflight_is_not_reconstructed_during_dispatch(self):
        source = inspect.getsource(executor.dispatch)
        self.assertNotIn("endpoint.build_preflight", source)
        self.assertIn("protocol204_endpoint_preflight_attestation.json", source)
        self.assertIn("ready[\"endpoint_preflight\"]", source)

    def test_supervisor_is_the_only_canonical_dispatch_writer(self):
        tree = ast.parse(inspect.getsource(executor.dispatch))
        writes = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                  and isinstance(node.func, ast.Name) and node.func.id == "write_new_json"]
        self.assertFalse(any(node.args and isinstance(node.args[0], ast.Name) and node.args[0].id == "result_path" for node in writes))
        self.assertTrue(any(isinstance(node.func, ast.Attribute) and node.func.attr == "submit_tmux_supervisor"
                            for node in ast.walk(tree) if isinstance(node, ast.Call)))
        self.assertIn('"R3_JOB_TMUX_SUBMITTED"', source := inspect.getsource(executor.require_claimed_child))
        self.assertIn('"R3_JOB_TMUX_SUBMITTED"', source)

    def test_endpoint_wrapper_seal_is_verified_not_overwritten(self):
        source = inspect.getsource(executor.seal_endpoint_result)
        self.assertIn('endpoint_seal_path = ENDPOINT_ROOT / "R3_ENDPOINT_SEAL.json"', source)
        self.assertIn("read_json(endpoint_seal_path) != endpoint_seal", source)
        self.assertNotIn("write_new_json(endpoint_seal_path", source)

    def test_endpoint_ready_binds_preflight_manifest_and_zero_counters(self):
        source = inspect.getsource(executor.ready_to_endpoint)
        for token in (
            "endpoint_preflight_sha256", "paired_endpoint_manifest_sha256",
            "training_seal", "target_trajectories", "ENDPOINT_ROOT.exists()",
            "teacher_forwards", "critic_calls", "optimizer_updates",
        ):
            self.assertIn(token, source)

    def test_numerical_update_statements_match_unchanged_p197_trainer_ast(self):
        p197 = ROOT / "scripts/r3_train_sft_protocol197.py"
        p204 = ROOT / "scripts/r3_train_sft_protocol204.py"
        old = _training_update_ast(p197, "train")
        new = _training_update_ast(p204, "train")
        self.assertGreater(len(old), 10)
        self.assertEqual(old, new)

    def test_protocol204_module_import_does_not_import_model_runtime(self):
        script = (
            "import sys; sys.path.insert(0, %r); import r3_protocol204_executor; "
            "bad={'torch','ray','transformers','vllm'} & set(sys.modules); "
            "print(','.join(sorted(bad))); raise SystemExit(bool(bad))"
        ) % str(SCRIPTS)
        result = subprocess.run([sys.executable, "-c", script], check=False, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")

    def test_claim_and_output_roots_are_absent_from_gate_d_source_path(self):
        source = inspect.getsource(executor.write_gate_d)
        self.assertIn("prepare(\"training\", require_status_root_absent=True)", source)
        self.assertNotIn("build_claim(", source)
        self.assertNotIn("TRAIN_ROOT.mkdir", source)
        self.assertNotIn("import torch", source.lower())
        tree = ast.parse(source)
        self.assertFalse(any(
            isinstance(node, (ast.Import, ast.ImportFrom))
            and any((alias.name if isinstance(node, ast.Import) else node.module or "").startswith("torch")
                    for alias in node.names)
            for node in ast.walk(tree)
        ))
        self.assertEqual(executor.GATE_ROOT.parent, executor.AUTH_EVIDENCE_ROOT)


if __name__ == "__main__":
    unittest.main()
