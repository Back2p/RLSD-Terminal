from __future__ import annotations

import ast
import hashlib
import inspect
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
SRC = Path(__file__).resolve().parents[1] / "src"
import sys
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SRC))
import r3_protocol198_binding as binding
import r3_protocol197_executor as executor
import r3_protocol198_gates as gates
import r3_train_sft_protocol197 as trainer
sys.path.remove(str(SCRIPTS))
sys.path.remove(str(SRC))


def run_git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=check
    )


class Protocol198BindingTests(unittest.TestCase):
    def test_source_maps_preserve_p197_and_bind_p198_as_an_explicit_extension(self):
        trainer_p198 = trainer.protocol198_source_paths()
        self.assertEqual(executor.P198_SOURCE_PATHS, trainer_p198)
        self.assertEqual(executor.SOURCE_PATHS, {
            key: value for key, value in trainer_p198.items()
            if not key.startswith("protocol198_")
        })
        self.assertEqual(set(trainer.execution_source_hashes()), set(executor.SOURCE_PATHS))
        self.assertEqual(set(trainer.protocol198_source_hashes()), set(executor.P198_SOURCE_PATHS))
        self.assertEqual(executor.P198_SOURCE_QUALIFICATION, executor.REPO_ROOT / binding.P198_SOURCE_QUALIFICATION)
        self.assertEqual(executor.P198_GATE_E_INVENTORY, executor.REPO_ROOT / binding.P198_GATE_E_INVENTORY)
        self.assertEqual(executor.P198_TRAINING_AUTHORIZATION, executor.REPO_ROOT / binding.P198_TRAINING_AUTHORIZATION)
        self.assertEqual(executor.P198_TRAINING_AUTH_BINDING, executor.REPO_ROOT / binding.P198_TRAINING_BINDING)
        self.assertEqual(trainer.PROTOCOL197_GATE_E_REVERSE_VERIFICATION, executor.P198_CLOSEOUT_REVERSE_VERIFICATION)
        self.assertEqual(trainer.PROTOCOL198_GATE_D_PREFLIGHT, executor.P198_GATE_D_PREFLIGHT)
        self.assertIn("qualification/requalification_v6/", str(executor.P198_SOURCE_QUALIFICATION))

    def test_protocol198_zero_activity_contract_is_shared_by_gate_and_dispatch_helper(self):
        expected = {
            "model_weight_loads": 0,
            "model_forwards": 0,
            "generation_requests": 0,
            "optimizer_constructions": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
        }
        self.assertEqual(binding.ZERO_ACTIVITY, expected)
        self.assertEqual(executor.ZERO_ACTIVITY, expected)
        self.assertIs(gates.ZERO_ACTIVITY, binding.ZERO_ACTIVITY)

    def test_protocol198_zero_activity_validator_is_shared_and_fails_closed(self):
        self.assertIs(executor.require_zero_activity, binding.require_zero_activity)
        self.assertIs(gates.require_zero_activity, binding.require_zero_activity)
        binding.require_zero_activity(dict(binding.ZERO_ACTIVITY))
        with self.assertRaisesRegex(RuntimeError, "optimizer_updates"):
            binding.require_zero_activity({**binding.ZERO_ACTIVITY, "optimizer_updates": 1})
        with self.assertRaisesRegex(RuntimeError, "critic_calls"):
            binding.require_zero_activity({key: value for key, value in binding.ZERO_ACTIVITY.items() if key != "critic_calls"})

    def test_gate_d_writer_and_validator_bind_the_complete_protocol198_source_map(self):
        class FakeTrainer:
            def execution_source_hashes(self):
                return {"legacy": "a" * 64}

            def protocol198_source_paths(self):
                return {"legacy": "scripts/legacy.py", "protocol198": "scripts/p198.py"}

            def protocol198_source_hashes(self):
                return {"legacy": "a" * 64, "protocol198": "b" * 64}

        fake = FakeTrainer()
        attested = executor.protocol198_attested_source_bindings(fake)
        self.assertEqual(attested, fake.protocol198_source_hashes())
        self.assertNotEqual(attested, fake.execution_source_hashes())
        executor.protocol198_require_source_bindings_match(attested, fake)
        with self.assertRaisesRegex(RuntimeError, "complete qualified P198 source map"):
            executor.protocol198_require_source_bindings_match(fake.execution_source_hashes(), fake)
        executor.protocol198_require_source_qualification_bindings(
            {"execution_source_sha256": fake.protocol198_source_hashes()}, fake
        )
        with self.assertRaisesRegex(RuntimeError, "complete qualified P198 source map"):
            executor.protocol198_require_source_qualification_bindings(
                {"execution_source_sha256": fake.execution_source_hashes()}, fake
            )
        with self.assertRaisesRegex(RuntimeError, "complete qualified P198 source map"):
            executor.protocol198_require_source_qualification_bindings({}, fake)
        incomplete = type("Incomplete", (), {
            "protocol198_source_paths": lambda self: {"one": "scripts/one.py"},
            "protocol198_source_hashes": lambda self: {},
        })()
        with self.assertRaisesRegex(RuntimeError, "complete role/path inventory"):
            executor.protocol198_attested_source_bindings(incomplete)

        helper_tree = ast.parse(inspect.getsource(executor.protocol198_pre_model_helper))
        source_bindings_value = next(
            value
            for node in ast.walk(helper_tree)
            if isinstance(node, ast.Dict)
            for key, value in zip(node.keys, node.values)
            if isinstance(key, ast.Constant) and key.value == "source_bindings"
        )
        self.assertEqual(
            ast.dump(source_bindings_value, include_attributes=False),
            ast.dump(ast.Call(
                func=ast.Name(id="protocol198_attested_source_bindings", ctx=ast.Load()),
                args=[ast.Name(id="trainer", ctx=ast.Load())],
                keywords=[],
            ), include_attributes=False),
        )

        sealer_tree = ast.parse(inspect.getsource(executor.seal_training_authorization))
        sealer_calls = {
            node.func.id
            for node in ast.walk(sealer_tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertIn("protocol198_require_source_qualification_bindings", sealer_calls)
        forbidden_compare = ast.dump(ast.parse(
            "source_qualification.get('execution_source_sha256') != trainer.execution_source_hashes()",
            mode="eval",
        ).body, include_attributes=False)
        observed_compares = {
            ast.dump(node, include_attributes=False)
            for node in ast.walk(sealer_tree)
            if isinstance(node, ast.Compare)
        }
        self.assertNotIn(forbidden_compare, observed_compares)

        binding_tree = ast.parse(inspect.getsource(executor.expected_execution_binding_payload))
        legacy_binding_present = any(
            isinstance(node, ast.Dict)
            and any(
                isinstance(key, ast.Constant)
                and key.value == "execution_source_sha256"
                and isinstance(value, ast.Call)
                and isinstance(value.func, ast.Attribute)
                and isinstance(value.func.value, ast.Name)
                and value.func.value.id == "trainer"
                and value.func.attr == "execution_source_hashes"
                for key, value in zip(node.keys, node.values)
            )
            for node in ast.walk(binding_tree)
        )
        self.assertTrue(legacy_binding_present)

    def test_gate_d_and_live_training_dispatch_share_one_exact_spec(self):
        runtime_modules_before = {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules)
        with patch.dict(os.environ, {"PATH": "/usr/bin:/bin", "HOME": "/tmp"}, clear=True):
            spec = executor.protocol198_training_dispatch_spec(
                "AUTHORIZATION_SHA256_PENDING", "EXECUTION_BINDING_SHA256_PENDING"
            )
        recorded = executor.protocol198_dispatch_spec_evidence(spec)
        actual = dict(recorded)
        actual["environment"] = dict(recorded["environment"])
        actual["environment"]["R3_PROTOCOL197_AUTHORIZATION_SHA256"] = "c" * 64
        actual["environment"]["R3_PROTOCOL197_EXECUTION_BINDING_SHA256"] = "d" * 64
        executor.protocol198_require_gate_d_dispatch_spec_match(recorded, actual)
        for field in ("argv", "cwd", "claim_path", "result_path", "log_path", "submission_path"):
            changed = dict(actual)
            changed[field] = f"tampered-{field}"
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                executor.protocol198_require_gate_d_dispatch_spec_match(recorded, changed)
        changed_environment = dict(actual)
        changed_environment["environment"] = dict(actual["environment"])
        changed_environment["environment"]["PYTHONPATH"] = "/tmp/foreign"
        with self.assertRaisesRegex(RuntimeError, "command/environment"):
            executor.protocol198_require_gate_d_dispatch_spec_match(recorded, changed_environment)
        self.assertEqual(
            {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules),
            runtime_modules_before,
            "dispatch-spec construction must not add model/runtime imports",
        )

    def test_exact_recovery_binding_has_positive_and_negative_cases(self):
        expected = {
            "protocol": "Protocol198",
            "source_qualification_sha256": "a" * 64,
            "carry_forward_certificate_sha256": "b" * 64,
            "closeout_reverse_verification_sha256": "c" * 64,
        }
        binding.require_exact_recovery_binding(expected, dict(expected))
        for observed in (
            None,
            {**expected, "extra": True},
            {**expected, "source_qualification_sha256": "d" * 64},
            {key: value for key, value in expected.items() if key != "carry_forward_certificate_sha256"},
        ):
            with self.subTest(observed=observed), self.assertRaises(RuntimeError):
                binding.require_exact_recovery_binding(expected, observed)

    def test_source_role_hashes_are_mapped_to_exact_git_paths(self):
        paths = {"trainer": "scripts/train.py", "helper": "scripts/helper.py"}
        hashes = {"trainer": "a" * 64, "helper": "b" * 64}
        self.assertEqual(
            binding.source_hashes_by_path(paths, hashes),
            {"scripts/train.py": "a" * 64, "scripts/helper.py": "b" * 64},
        )
        with self.assertRaisesRegex(RuntimeError, "inventories differ"):
            binding.source_hashes_by_path(paths, {"trainer": "a" * 64})
        with self.assertRaisesRegex(RuntimeError, "duplicate paths"):
            binding.source_hashes_by_path(
                {"trainer": "scripts/train.py", "helper": "scripts/train.py"}, hashes
            )

    def test_recovery_binding_producer_to_trainer_consumer_positive_and_negative(self):
        fixture = {
            "protocol": "Protocol198",
            "source_qualification_sha256": "1" * 64,
            "carry_forward_certificate_sha256": "2" * 64,
            "closeout_reverse_verification_sha256": "3" * 64,
        }
        with patch.object(executor, "p198_recovery_binding", return_value=fixture):
            produced = executor.protocol198_recovery_binding()
        self.assertEqual(
            trainer.validate_protocol198_recovery_binding(produced, produced), produced
        )
        bad_values = (
            None,
            {**produced, "unbound": "extra"},
            {**produced, "carry_forward_certificate_sha256": "4" * 64},
            {key: value for key, value in produced.items() if key != "source_qualification_sha256"},
        )
        for bad in bad_values:
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                trainer.validate_protocol198_recovery_binding(produced, bad)

    def test_real_git_remote_mirror_commit_and_reverse_blob_verification(self):
        with tempfile.TemporaryDirectory(prefix="r3-p198-git-roundtrip-") as temp:
            root = Path(temp) / "checkout"
            bare = Path(temp) / "remote.git"
            external = Path(temp) / "runtime" / "READY.json"
            root.mkdir()
            external.parent.mkdir()
            payload = b'{"status":"READY","sha":"frozen"}\n'
            external.write_bytes(payload)
            mirror = root / "docs/evidence/gate_e_ready.json"
            mirror.parent.mkdir(parents=True)
            mirror.write_bytes(external.read_bytes())
            run_git(root, "init", "-b", "main")
            run_git(root, "config", "user.name", "Protocol198 Test")
            run_git(root, "config", "user.email", "p198-test@example.invalid")
            run_git(root, "add", "docs/evidence/gate_e_ready.json")
            run_git(root, "commit", "-m", "mirror immutable READY")
            subprocess.run(["git", "init", "--bare", str(bare)], check=True, capture_output=True)
            run_git(root, "remote", "add", "origin", str(bare))
            run_git(root, "push", "origin", "HEAD:refs/heads/main")
            run_git(root, "fetch", "origin", "refs/heads/main:refs/remotes/origin/main")
            rel = "docs/evidence/gate_e_ready.json"
            observed = binding.verify_git_blob_set(root, "refs/remotes/origin/main", [rel])
            self.assertEqual(observed[rel], hashlib.sha256(payload).hexdigest())
            run_git(root, "commit", "--allow-empty", "-m", "receipt closeout")
            run_git(root, "push", "origin", "HEAD:refs/heads/main")
            run_git(root, "fetch", "origin", "refs/heads/main:refs/remotes/origin/main")
            self.assertEqual(
                binding.verify_git_blob_set(root, "refs/remotes/origin/main", [rel]), observed
            )

    def test_git_verifier_rejects_tamper_missing_blob_and_symlink_escape(self):
        with tempfile.TemporaryDirectory(prefix="r3-p198-git-negative-") as temp:
            root = Path(temp) / "repo"
            root.mkdir()
            rel = "evidence/item.json"
            target = root / rel
            target.parent.mkdir()
            target.write_bytes(b"original")
            run_git(root, "init", "-b", "main")
            run_git(root, "config", "user.name", "Protocol198 Test")
            run_git(root, "config", "user.email", "p198-test@example.invalid")
            run_git(root, "add", rel)
            run_git(root, "commit", "-m", "fixture")
            commit = run_git(root, "rev-parse", "HEAD").stdout.strip()
            self.assertEqual(
                binding.verify_git_blob_set(root, commit, [rel])[rel],
                hashlib.sha256(b"original").hexdigest(),
            )
            target.write_bytes(b"tampered")
            with self.assertRaisesRegex(RuntimeError, "Git blob mismatch"):
                binding.verify_git_blob_set(root, commit, [rel])
            target.unlink()
            outside = Path(temp) / "outside.json"
            outside.write_bytes(b"original")
            target.symlink_to(outside)
            with self.assertRaisesRegex(RuntimeError, "regular file"):
                binding.verify_git_blob_set(root, commit, [rel])
            target.unlink()
            with self.assertRaises(RuntimeError):
                binding.verify_git_blob_set(root, "0" * 40, [rel])

    def test_gate_e_execution_and_numerical_training_bodies_match_original_source(self):
        old_executor = subprocess.run(
            ["git", "show", f"{binding.P197_SOURCE_COMMIT}:scripts/r3_protocol197_executor.py"],
            cwd=binding.Path(__file__).resolve().parents[1], capture_output=True,
            check=True,
        ).stdout.decode("utf-8")
        old_trainer = subprocess.run(
            ["git", "show", f"{binding.P197_SOURCE_COMMIT}:scripts/r3_train_sft_protocol197.py"],
            cwd=binding.Path(__file__).resolve().parents[1], capture_output=True,
            check=True,
        ).stdout.decode("utf-8")
        current_executor = (Path(__file__).resolve().parents[1] / "scripts/r3_protocol197_executor.py").read_text()
        current_trainer = (Path(__file__).resolve().parents[1] / "scripts/r3_train_sft_protocol197.py").read_text()

        def functions(source: str) -> dict[str, str]:
            tree = ast.parse(source)
            return {
                node.name: ast.dump(node, include_attributes=False)
                for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            }

        old_exec_functions = functions(old_executor)
        now_exec_functions = functions(current_executor)
        for name in (
            "gate_e_environment", "gate_e_child_argv", "gate_e_preflight_and_dispatch",
            "validate_gate_e_ready_attestation", "validate_gate_e_rank_records",
            "require_gate_e_child_claim", "gate_e_load_only_child", "validate_gate_e_completion",
        ):
            with self.subTest(function=name):
                self.assertEqual(old_exec_functions[name], now_exec_functions[name])
        self.assertEqual(
            {name for name in old_exec_functions.keys() & now_exec_functions.keys()
             if old_exec_functions[name] != now_exec_functions[name]},
            {
                "create_github_reverse_verification", "expected_execution_binding_payload",
                "expected_training_authorization_payload", "seal_training_authorization",
                "training_preflight", "dispatch", "validate_binding_and_authorization",
                "validate_github_reverse_verification", "verified_gate_e_inputs",
                "verify_source_commit_files", "verify_source_qualification",
            },
        )
        self.assertEqual(
            {name for name in now_exec_functions.keys() - old_exec_functions.keys()},
            {"repo_relative_regular_file", "verify_protocol198_source_qualification",
             "protocol198_recovery_binding", "protocol198_training_dispatch_spec",
             "protocol198_dispatch_spec_evidence", "protocol198_require_gate_d_dispatch_spec_match",
             "protocol198_attested_source_bindings", "protocol198_require_source_bindings_match",
             "protocol198_require_source_qualification_bindings",
             "protocol198_pre_model_helper", "protocol198_gate_d_preflight",
             "verify_protocol198_gate_d_preflight"},
        )
        old_train_functions = functions(old_trainer)
        now_train_functions = functions(current_trainer)
        for name in ("load_data", "train"):
            with self.subTest(function=name):
                self.assertEqual(old_train_functions[name], now_train_functions[name])
        self.assertEqual(
            {name for name in old_train_functions.keys() & now_train_functions.keys()
             if old_train_functions[name] != now_train_functions[name]},
            {"load_protocol197_execution_binding"},
        )
        self.assertEqual(
            {name for name in now_train_functions.keys() - old_train_functions.keys()},
            {"protocol198_source_hashes", "protocol198_source_paths",
             "validate_protocol198_recovery_binding"},
        )

        with self.assertRaisesRegex(RuntimeError, "protected function body"):
            binding.require_unchanged_function_bodies(
                old_trainer,
                old_trainer.replace("def train() -> None:", "def train() -> None:\n    pass # changed"),
                ("train",),
            )


if __name__ == "__main__":
    unittest.main()
