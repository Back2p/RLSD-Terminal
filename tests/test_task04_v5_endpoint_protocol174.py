from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


HERE = Path(__file__).resolve().parent


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


builder = load_module("task04_p174_builder_test", HERE / "task04_v5_build_compatibility_copy_protocol174_r5.py")
wrapper = load_module("task04_p174_wrapper_test", HERE / "task04_v5_endpoint_recovery_dispatch_protocol174_r5.py")
launcher = load_module("task04_p174_launcher_test", HERE / "task04_v5_endpoint_recovery_launcher_protocol174_r5.py")


def frozen_manifest():
    entries = []
    for order in range(1, 21):
        for slot in (0, 1):
            entries.append({
                "task_id": f"task-{order:02d}",
                "eval_slot": slot,
                "n20_task_order": order,
                "primary_family": "SYSTEM_TOOLING_OTHER",
                "eval_seed": 170000 + order * 10 + slot,
                "source_tree_sha256": f"tree-{order:02d}",
                "sif_sha256": f"sif-{order:02d}",
                "student_prompt_sha256": f"prompt-{order:02d}-{slot}",
            })
    return {
        "status": "FROZEN_BEFORE_FIRST_N20_MODEL_CALL",
        "repository": "Back2p/RLSD-Terminal",
        "evaluation": {
            "trajectory_count": 40,
            "horizon_turns": 8,
            "task_count": 20,
            "scope": "IN_POOL_SAME_TASK_IDENTITIES_AS_TRAINING",
            "no_optimizer": True,
            "no_critic": True,
            "no_teacher": True,
        },
        "entries": entries,
    }


def write_jsonl(path: Path, rows):
    path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8")


def valid_endpoint_rows(manifest):
    rows = []
    for i, entry in enumerate(manifest["entries"]):
        turns = i % 8 + 1
        rows.append({
            "condition": launcher.CONDITION,
            "task_id": entry["task_id"],
            "eval_slot": entry["eval_slot"],
            "n20_task_order": entry["n20_task_order"],
            "primary_family": entry["primary_family"],
            "eval_seed": entry["eval_seed"],
            "source_tree_sha256": entry["source_tree_sha256"],
            "sif_sha256": entry["sif_sha256"],
            "student_prompt_sha256": entry["student_prompt_sha256"],
            "reward": i % 2,
            "runtime_failure_count": 0,
            "turn_count": turns,
            "target_model_generation_requests": turns,
            "parser_failure_count": 0,
            "timeout_count": 0,
        })
    return rows


def valid_summary(rows):
    successes = sum(row["reward"] for row in rows)
    return {
        "status": f"{launcher.CONDITION}_EVAL_COMPLETE",
        "condition": launcher.CONDITION,
        "evaluation_manifest_sha256": launcher.ENDPOINT_MANIFEST_SHA256,
        "training_parquet_sha256": launcher.TRAIN_PARQUET_SHA256,
        "completed_trajectories": 40,
        "target_trajectories": 40,
        "success_count": successes,
        "success_rate": successes / 40,
        "runtime_failure_count": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
        "terminal_bench_trajectories": 0,
        "model_calls": sum(row["target_model_generation_requests"] for row in rows),
        "parser_failure_count": sum(row["parser_failure_count"] for row in rows),
        "timeout_count": sum(row["timeout_count"] for row in rows),
    }


class Protocol174ModelFreeTests(unittest.TestCase):
    def test_all_sources_parse_and_have_no_model_runtime_imports(self):
        for path in (
            HERE / "task04_v5_build_compatibility_copy_protocol174_r5.py",
            HERE / "task04_v5_endpoint_recovery_dispatch_protocol174_r5.py",
            HERE / "task04_v5_endpoint_recovery_launcher_protocol174_r5.py",
        ):
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [item.name.split(".")[0] for item in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [(node.module or "").split(".")[0]]
                else:
                    continue
                self.assertFalse(set(names) & {"torch", "ray", "vllm", "transformers"}, (path.name, names))

    def test_low_only_wrapper_map(self):
        self.assertEqual(wrapper.CONDITION, "TASK04_GRPO_LR_LOW_U10")
        self.assertEqual(set(wrapper.CONDITIONS), {wrapper.CONDITION})
        self.assertEqual(set(launcher.CONDITION for _ in [0]), {wrapper.CONDITION})
        self.assertFalse(launcher.FROZEN_IDENTITY["training"])
        self.assertFalse(launcher.FROZEN_IDENTITY["high"])
        self.assertFalse(launcher.FROZEN_IDENTITY["retry"])
        self.assertEqual(launcher.FROZEN_IDENTITY["canonical_trajectories"], 40)
        self.assertEqual(launcher.FROZEN_IDENTITY["horizon_turns"], 8)

    def test_wrapper_configures_fixed_roots_and_one_low_target(self):
        with tempfile.TemporaryDirectory(prefix="task04-p174-wrapper-test-") as temp:
            root = Path(temp)
            fake = SimpleNamespace()
            configured = wrapper.configure_evaluator(fake, root / "task04", root / "task03", root / "n20")
            self.assertEqual(configured.TASK03_ROOT, (root / "task04").resolve())
            self.assertEqual(configured.ROOT, (root / "task04").resolve())
            self.assertEqual(configured.MANIFEST, (root / "task03/manifests/task03_eval_manifest.json").resolve())
            self.assertEqual(configured.TRAIN_PARQUET, (root / "n20/data/train20_seed17.parquet").resolve())
            self.assertEqual(set(configured.EVAL_TARGETS), {wrapper.CONDITION})

    def test_wrapper_loads_only_the_pinned_evaluator_and_does_not_instantiate_model(self):
        forbidden_before = {name for name in ("torch", "ray", "vllm", "transformers") if name in sys.modules}
        module = wrapper.load_frozen_evaluator()
        self.assertEqual(module.TASK03_ROOT, wrapper.TASK04_ROOT.resolve())
        self.assertEqual(module.ROOT, wrapper.TASK04_ROOT.resolve())
        self.assertEqual(set(module.EVAL_TARGETS), {wrapper.CONDITION})
        forbidden_after = {name for name in ("torch", "ray", "vllm", "transformers") if name in sys.modules}
        self.assertEqual(forbidden_after, forbidden_before)

    def test_config_transform_changes_only_architecture(self):
        source = {
            "architectures": ["FSDPQwen3ForCausalLM"],
            "model_type": "qwen3",
            "nested": {"x": [1, 2], "flag": True},
        }
        transformed = builder.transform_config(source)
        self.assertEqual(transformed["architectures"], ["Qwen3ForCausalLM"])
        self.assertEqual({k: v for k, v in source.items() if k != "architectures"},
                         {k: v for k, v in transformed.items() if k != "architectures"})
        self.assertEqual(source["architectures"], ["FSDPQwen3ForCausalLM"])
        with self.assertRaises(RuntimeError):
            builder.transform_config({"architectures": ["Unexpected"]})


    def test_file_inventory_accepts_architecture_only_config_size_delta(self):
        with tempfile.TemporaryDirectory(prefix="task04-p174-copy-") as temp:
            root = Path(temp)
            source_root = root / "source"
            target_root = root / "target"
            source_root.mkdir()
            target_root.mkdir()
            source_config = {
                "architectures": ["FSDPQwen3ForCausalLM"],
                "model_type": "qwen3",
                "nested": {"preserve": [1, 2, 3]},
            }
            source_raw = (json.dumps(source_config, sort_keys=True, indent=2) + "\n").encode()
            (source_root / "config.json").write_bytes(source_raw)
            names = ["config.json"] + [f"asset-{i:02d}.bin" for i in range(16)]
            rows = []
            for index, name in enumerate(names):
                source = source_root / name
                if name != "config.json":
                    source.write_bytes(bytes([index]) * (index + 3))
                raw = source.read_bytes()
                rows.append({"path": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
                target = target_root / name
                if name == "config.json":
                    transformed = builder.transform_config(json.loads(raw.decode()))
                    target_raw = (json.dumps(transformed, sort_keys=True, indent=2) + "\n").encode()
                    target.write_bytes(target_raw)
                else:
                    target.write_bytes(raw)
            target_config_sha = hashlib.sha256((target_root / "config.json").read_bytes()).hexdigest()
            self.assertNotEqual((source_root / "config.json").stat().st_size,
                                (target_root / "config.json").stat().st_size)
            report = launcher.verify_file_inventory(
                {"files": rows}, source_root, target_root, target_config_sha
            )
            self.assertEqual(report["file_count"], 17)
            self.assertEqual(len(report["files"]), 17)

    def test_copy_inventory_files_keeps_config_digest_after_later_files(self):
        with tempfile.TemporaryDirectory(prefix="task04-p174-config-digest-") as temp:
            root = Path(temp)
            source_root = root / "source"
            target_root = root / "target"
            source_root.mkdir()
            target_root.mkdir()
            names = [f"a-{i:02d}.bin" for i in range(8)] + ["config.json"] + [f"z-{i:02d}.bin" for i in range(8)]
            source_config = {"architectures": ["FSDPQwen3ForCausalLM"], "model_type": "qwen3"}
            rows = []
            for index, name in enumerate(names):
                source = source_root / name
                raw = ((json.dumps(source_config, sort_keys=True, indent=2) + "\n").encode()
                       if name == "config.json" else bytes([index]) * (index + 5))
                source.write_bytes(raw)
                rows.append({"path": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
            copied, config_sha = builder.copy_inventory_files(rows, source_root, target_root)
            actual_config_sha = hashlib.sha256((target_root / "config.json").read_bytes()).hexdigest()
            self.assertEqual(config_sha, actual_config_sha)
            self.assertEqual(len(copied), 17)
            for name in names:
                if name != "config.json":
                    self.assertEqual((source_root / name).read_bytes(), (target_root / name).read_bytes())

    def test_builder_help_never_materializes_or_writes(self):
        with patch.object(builder, "materialize") as materialize:
            with self.assertRaises(SystemExit) as raised:
                builder.main(["--help"])
            self.assertEqual(raised.exception.code, 0)
            materialize.assert_not_called()
        with patch.object(builder, "materialize") as materialize:
            with self.assertRaises(SystemExit) as raised:
                builder.main([])
            self.assertEqual(raised.exception.code, 2)
            materialize.assert_not_called()


    def test_file_inventory_rejects_nonconfig_byte_change(self):
        with tempfile.TemporaryDirectory(prefix="task04-p174-copy-bad-") as temp:
            root = Path(temp)
            source_root = root / "source"
            target_root = root / "target"
            source_root.mkdir()
            target_root.mkdir()
            names = ["config.json"] + [f"asset-{i:02d}.bin" for i in range(16)]
            rows = []
            source_config = {"architectures": ["FSDPQwen3ForCausalLM"], "model_type": "qwen3"}
            for index, name in enumerate(names):
                source = source_root / name
                if name == "config.json":
                    raw = (json.dumps(source_config, sort_keys=True, indent=2) + "\n").encode()
                else:
                    raw = bytes([index]) * (index + 3)
                source.write_bytes(raw)
                rows.append({"path": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
                if name == "config.json":
                    transformed = builder.transform_config(json.loads(raw.decode()))
                    target_raw = (json.dumps(transformed, sort_keys=True, indent=2) + "\n").encode()
                else:
                    target_raw = raw
                (target_root / name).write_bytes(target_raw)
            (target_root / "asset-03.bin").write_bytes(b"mutated")
            target_config_sha = hashlib.sha256((target_root / "config.json").read_bytes()).hexdigest()
            with self.assertRaises(RuntimeError):
                launcher.verify_file_inventory(
                    {"files": rows}, source_root, target_root, target_config_sha
                )

    def test_protocol173_fail_closed_allows_additional_zero_counters_only(self):
        record = {
            "status": "TASK04_V5_U10_ENDPOINT_FAIL_CLOSED_PRECLAIM_INTEGRITY_MISMATCH",
            "counters": {
                "model_calls": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
                "generation_requests": 0, "training_rollouts": 0, "endpoint_trajectories": 0,
                "blind_evaluations": 0, "terminal_bench_trajectories": 0,
            },
        }
        launcher.validate_protocol173_zero_counters(record)
        bad = json.loads(json.dumps(record))
        bad["counters"]["endpoint_trajectories"] = 1
        with self.assertRaises(RuntimeError):
            launcher.validate_protocol173_zero_counters(bad)
        missing = json.loads(json.dumps(record))
        del missing["counters"]["critic_calls"]
        with self.assertRaises(RuntimeError):
            launcher.validate_protocol173_zero_counters(missing)


    def test_r5_launcher_binds_its_builder_wrapper_and_input_root_to_r5(self):
        runtime = launcher.TASK04_ROOT / "runtime/v5_endpoint_recovery_protocol174_r5"
        self.assertEqual(launcher.COMPATIBILITY_BUILDER, runtime / "task04_v5_build_compatibility_copy_protocol174_r5.py")
        self.assertEqual(launcher.RECOVERY_WRAPPER, runtime / "task04_v5_endpoint_recovery_dispatch_protocol174_r5.py")
        self.assertEqual(launcher.INPUTS_DIR.name, "sealed_inputs_r5")
        self.assertIn("_r5.json", launcher.INPUT_MANIFEST.name)
        self.assertIn("_r5_sha256.json", launcher.INPUT_DIGEST.name)


    def test_builder_rejects_old_inventory_schema(self):
        inventory = {"schema": "TASK04_V5_U10_EXPORT_INVENTORY_V1", "status": "TASK04_V5_U10_EXPORT_INVENTORY_FROZEN"}
        with self.assertRaises(RuntimeError):
            builder.verify_inventory(inventory)

    def test_frozen_manifest_is_exact_20_by_2_and_seed_formula(self):
        manifest = frozen_manifest()
        with tempfile.TemporaryDirectory(prefix="task04-p174-manifest-") as temp:
            path = Path(temp) / "manifest.json"
            raw = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
            path.write_bytes(raw)
            inputs = {"binding_hashes": {"endpoint_manifest_sha256": hashlib.sha256(raw).hexdigest()}}
            with patch.object(launcher, "ENDPOINT_MANIFEST", path), patch.object(launcher, "ENDPOINT_MANIFEST_SHA256", hashlib.sha256(raw).hexdigest()):
                self.assertEqual(launcher.validate_manifest_contract(inputs)["trajectory_count"], 40)
            manifest["entries"][0]["eval_seed"] += 1
            bad = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
            path.write_bytes(bad)
            inputs["binding_hashes"]["endpoint_manifest_sha256"] = hashlib.sha256(bad).hexdigest()
            with patch.object(launcher, "ENDPOINT_MANIFEST", path), patch.object(launcher, "ENDPOINT_MANIFEST_SHA256", hashlib.sha256(bad).hexdigest()):
                with self.assertRaises(RuntimeError):
                    launcher.validate_manifest_contract(inputs)

    def test_manifest_rejects_duplicate_keys(self):
        manifest = frozen_manifest()
        manifest["entries"][-1]["task_id"] = manifest["entries"][0]["task_id"]
        manifest["entries"][-1]["eval_slot"] = manifest["entries"][0]["eval_slot"]
        raw = json.dumps(manifest).encode()
        with tempfile.TemporaryDirectory(prefix="task04-p174-manifest-") as temp:
            path = Path(temp) / "manifest.json"
            path.write_bytes(raw)
            inputs = {"binding_hashes": {"endpoint_manifest_sha256": hashlib.sha256(raw).hexdigest()}}
            with patch.object(launcher, "ENDPOINT_MANIFEST", path), patch.object(launcher, "ENDPOINT_MANIFEST_SHA256", hashlib.sha256(raw).hexdigest()):
                with self.assertRaises(RuntimeError):
                    launcher.validate_manifest_contract(inputs)

    def test_endpoint_result_40_rows_and_aggregate_pass(self):
        manifest = frozen_manifest()
        rows = valid_endpoint_rows(manifest)
        with tempfile.TemporaryDirectory(prefix="task04-p174-result-") as temp:
            path = Path(temp) / "trajectories.jsonl"
            write_jsonl(path, rows)
            report = launcher.verify_endpoint_result(valid_summary(rows), path, manifest)
            self.assertTrue(report["identity_match"])
            self.assertEqual(report["canonical_trajectories"], 40)
            self.assertEqual(report["success_count"], 20)
            self.assertEqual(report["target_model_generation_requests"], sum(row["turn_count"] for row in rows))

    def test_endpoint_result_rejects_duplicate_identity(self):
        manifest = frozen_manifest()
        rows = valid_endpoint_rows(manifest)
        rows[-1] = dict(rows[0])
        with tempfile.TemporaryDirectory(prefix="task04-p174-result-") as temp:
            path = Path(temp) / "trajectories.jsonl"
            write_jsonl(path, rows)
            with self.assertRaises(RuntimeError):
                launcher.verify_endpoint_result(valid_summary(rows), path, manifest)

    def test_endpoint_result_rejects_identity_mismatch(self):
        manifest = frozen_manifest()
        rows = valid_endpoint_rows(manifest)
        rows[0]["sif_sha256"] = "wrong"
        with tempfile.TemporaryDirectory(prefix="task04-p174-result-") as temp:
            path = Path(temp) / "trajectories.jsonl"
            write_jsonl(path, rows)
            with self.assertRaises(RuntimeError):
                launcher.verify_endpoint_result(valid_summary(rows), path, manifest)

    def test_endpoint_result_rejects_nonzero_optimizer_or_teacher(self):
        manifest = frozen_manifest()
        rows = valid_endpoint_rows(manifest)
        summary = valid_summary(rows)
        summary["optimizer_updates"] = 1
        with tempfile.TemporaryDirectory(prefix="task04-p174-result-") as temp:
            path = Path(temp) / "trajectories.jsonl"
            write_jsonl(path, rows)
            with self.assertRaises(RuntimeError):
                launcher.verify_endpoint_result(summary, path, manifest)
        summary = valid_summary(rows)
        summary["teacher_forwards"] = 1
        with tempfile.TemporaryDirectory(prefix="task04-p174-result-") as temp:
            path = Path(temp) / "trajectories.jsonl"
            write_jsonl(path, rows)
            with self.assertRaises(RuntimeError):
                launcher.verify_endpoint_result(summary, path, manifest)

    def test_endpoint_result_rejects_aggregate_model_call_mismatch(self):
        manifest = frozen_manifest()
        rows = valid_endpoint_rows(manifest)
        summary = valid_summary(rows)
        summary["model_calls"] += 1
        with tempfile.TemporaryDirectory(prefix="task04-p174-result-") as temp:
            path = Path(temp) / "trajectories.jsonl"
            write_jsonl(path, rows)
            with self.assertRaises(RuntimeError):
                launcher.verify_endpoint_result(summary, path, manifest)

    def test_authorization_is_exactly_low_endpoint_only(self):
        bindings = {"input_manifest_raw_sha256": "a" * 64}
        paths = {"model": "/compat/policy", "condition": wrapper.CONDITION}
        auth = {
            "schema": launcher.AUTH_SCHEMA,
            "status": launcher.AUTH_STATUS,
            "protocol": 174,
            "condition": wrapper.CONDITION,
            "scope": "one_frozen_endpoint_evaluation_only",
            "forbidden_or_zero": {
                "training": False, "training_rollouts": False, "optimizer_updates": False,
                "critic": False, "teacher": False, "resume": False, "training_dispatch": False,
                "high": False, "retry": False, "blind": False, "terminal_bench": False,
            },
            "budget": {"canonical_trajectories": 40, "horizon_turns": 8, "endpoint_evaluations": 1},
            "paths": paths,
            "binding_hashes": bindings,
            "host_snapshot": {"host": "lh4090-node031"},
        }
        with patch.object(launcher, "expected_authorization_bindings", return_value=bindings), \
             patch.object(launcher, "expected_auth_paths", return_value=paths):
            launcher.validate_authorization(auth, inputs={})
            altered = json.loads(json.dumps(auth))
            altered["forbidden_or_zero"]["high"] = True
            with self.assertRaises(RuntimeError):
                launcher.validate_authorization(altered, inputs={})

    def test_expected_hashes_allow_only_pinned_python_symlink(self):
        with tempfile.TemporaryDirectory(prefix="task04-p174-hashes-") as temp:
            root = Path(temp)
            target = root / "python_target"
            target.write_bytes(b"pinned-python")
            link = root / "python"
            link.symlink_to(target)
            with patch.object(launcher, "BOUND_PATHS", {"pinned_python": link}):
                hashes = launcher.expected_binding_hashes()
            self.assertEqual(hashes["pinned_python_sha256"], hashlib.sha256(b"pinned-python").hexdigest())
            with patch.object(launcher, "BOUND_PATHS", {"protocol174_document": link}):
                with self.assertRaises(RuntimeError):
                    launcher.expected_binding_hashes()

    def test_claim_is_exclusive_and_fsyncs_parent_hierarchy(self):
        with tempfile.TemporaryDirectory(prefix="task04-p174-claim-") as temp:
            root = Path(temp)
            recovery = root / "recovery"
            recovery.mkdir()
            claims = recovery / "claims"
            payload = {"status": "ENDPOINT_EVAL_CLAIM", "model_calls": 0}
            with patch.object(launcher, "RECOVERY_DIR", recovery), patch.object(launcher, "CLAIMS_DIR", claims):
                path = launcher.create_endpoint_claim("a" * 64, payload)
                self.assertEqual(json.loads(path.read_text()), payload)
                self.assertTrue(path.exists())
                with self.assertRaises(RuntimeError):
                    launcher.create_endpoint_claim("a" * 64, {"status": "SECOND"})
                with self.assertRaises(FileExistsError):
                    launcher.write_exclusive_json(path, {"status": "OVERWRITE"})

    def test_cli_has_no_training_or_high_mode(self):
        for forbidden in (["--training"], ["--high"], ["--resume"]):
            with patch.object(sys, "argv", ["launcher.py", *forbidden]):
                with self.assertRaises(SystemExit):
                    launcher.main()

    def test_endpoint_result_rejects_parser_and_timeout_aggregate_mismatch(self):
        manifest = frozen_manifest()
        rows = valid_endpoint_rows(manifest)
        rows[0]["parser_failure_count"] = 1
        summary = valid_summary(rows)
        summary["parser_failure_count"] = 0
        with tempfile.TemporaryDirectory(prefix="task04-p174-result-") as temp:
            path = Path(temp) / "trajectories.jsonl"
            write_jsonl(path, rows)
            with self.assertRaises(RuntimeError):
                launcher.verify_endpoint_result(summary, path, manifest)


if __name__ == "__main__":
    unittest.main(verbosity=2)
