from __future__ import annotations

import ast
import importlib.util
import json
import os
import sys
import tempfile
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch


HERE = Path(__file__).resolve()
if HERE.parent.name.startswith("v5_endpoint_recovery_protocol175"):
    P175_RUNTIME = HERE.parent
    P174_RUNTIME = P175_RUNTIME.parent / "v5_endpoint_recovery_protocol174_r5"
    CANONICAL_PROTOCOL_PATH = P175_RUNTIME / "Protocol175.md"
else:
    REPO = next(parent for parent in HERE.parents if (parent / "docs/175_TASK04_V5_LR_LOW_U10_ENDPOINT_ONLY_FINAL_RECOVERY.md").is_file())
    P175_RUNTIME = REPO / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/runtime"
    P174_RUNTIME = P175_RUNTIME
    CANONICAL_PROTOCOL_PATH = REPO / "docs/175_TASK04_V5_LR_LOW_U10_ENDPOINT_ONLY_FINAL_RECOVERY.md"
LAUNCHER_PATH = P175_RUNTIME / "task04_v5_endpoint_recovery_launcher_protocol175.py"
ARMED_PATH = P175_RUNTIME / "task04_v5_endpoint_armed_exec_protocol175.py"
P174_LAUNCHER_PATH = P174_RUNTIME / "task04_v5_endpoint_recovery_launcher_protocol174_r5.py"


def import_source(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


launcher = import_source("task04_protocol175_test_launcher", LAUNCHER_PATH)


class Protocol175ModelFreeTests(unittest.TestCase):
    def test_runtime_protocol_copy_matches_canonical_repository_protocol(self):
        runtime_protocol = P175_RUNTIME / "Protocol175.md"
        self.assertEqual(runtime_protocol.read_bytes(), CANONICAL_PROTOCOL_PATH.read_bytes())

    def test_sources_parse_and_have_no_heavy_model_runtime_imports(self):
        forbidden = {"torch", "ray", "vllm", "transformers"}
        for path in (LAUNCHER_PATH, ARMED_PATH, P174_LAUNCHER_PATH):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = {item.name.split(".")[0] for item in node.names}
                elif isinstance(node, ast.ImportFrom):
                    names = {(node.module or "").split(".")[0]}
                else:
                    continue
                self.assertFalse(names & forbidden, (path.name, names & forbidden))

    def test_armed_executor_has_no_evaluator_or_model_import_before_go(self):
        tree = ast.parse(ARMED_PATH.read_text(encoding="utf-8"))
        main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
        imports = [node for node in ast.walk(main) if isinstance(node, (ast.Import, ast.ImportFrom))]
        self.assertEqual(imports, [])
        source = ARMED_PATH.read_text(encoding="utf-8")
        self.assertIn('os.write(args.ready_fd, b"READY\\n")', source)
        self.assertLess(source.index('signal = os.read(args.go_fd, 1)'), source.index('os.execve(executable, command_argv, environment)'))
        self.assertNotIn("task03_eval", source)

    def test_armed_child_rejects_descriptor_byte_change_before_ready(self):
        with tempfile.TemporaryDirectory(prefix="task04-p175-bad-descriptor-") as temporary:
            root = Path(temporary)
            descriptor = root / "descriptor.json"
            descriptor.write_text("{}\n", encoding="utf-8")
            ready_r, ready_w = os.pipe()
            go_r, go_w = os.pipe()
            exec_r, exec_w = os.pipe()
            process = subprocess.Popen(
                [
                    sys.executable, str(ARMED_PATH),
                    "--descriptor", str(descriptor),
                    "--descriptor-sha256", "0" * 64,
                    "--ready-fd", str(ready_w),
                    "--go-fd", str(go_r),
                    "--exec-error-fd", str(exec_w),
                ],
                cwd=root,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                pass_fds=(ready_w, go_r, exec_w),
            )
            for fd in (ready_w, go_r, exec_w):
                os.close(fd)
            try:
                self.assertEqual(os.read(ready_r, 64), b"")
                self.assertNotEqual(process.wait(timeout=10), 0)
            finally:
                for fd in (ready_r, go_w, exec_r):
                    os.close(fd)

    def test_safe_environment_metadata_redacts_sensitive_values(self):
        metadata = launcher.environment_metadata({
            "HOME": "/home/ywj",
            "TASK04_LR_ARM": "LR-LOW",
            "SERVICE_API_TOKEN": "do-not-publish-this",
        })
        self.assertEqual(metadata["entries"]["HOME"]["value"], "/home/ywj")
        self.assertEqual(metadata["entries"]["TASK04_LR_ARM"]["value"], "LR-LOW")
        self.assertNotIn("value", metadata["entries"]["SERVICE_API_TOKEN"])
        self.assertNotIn("do-not-publish-this", json.dumps(metadata))

    def test_durable_claim_is_immediately_followed_by_single_go_write(self):
        tree = ast.parse(LAUNCHER_PATH.read_text(encoding="utf-8"))
        fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "create_claim_and_go")
        self.assertGreaterEqual(len(fn.body), 3)
        claim_stmt = fn.body[1]
        go_stmt = fn.body[2]
        self.assertIsInstance(claim_stmt, ast.Assign)
        self.assertIsInstance(claim_stmt.value, ast.Call)
        self.assertEqual(ast.unparse(claim_stmt.value.func), "atomic_create_claim")
        self.assertIsInstance(go_stmt, ast.Expr)
        self.assertEqual(ast.unparse(go_stmt.value.func), "os.write")
        self.assertEqual(ast.unparse(go_stmt.value.args[1]), "b'G'")
        dispatch = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "dispatch")
        claim_line = next(node.lineno for node in ast.walk(dispatch) if isinstance(node, ast.Call) and ast.unparse(node.func) == "create_claim_and_go")
        self.assertFalse(any(isinstance(node, ast.Name) and node.id == "claim_root" and isinstance(node.ctx, ast.Load) and node.lineno > claim_line for node in ast.walk(dispatch)))

    def test_protocol174_nameerror_regression_is_not_reintroduced(self):
        tree = ast.parse(LAUNCHER_PATH.read_text(encoding="utf-8"))
        dispatch = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "dispatch")
        source = LAUNCHER_PATH.read_text(encoding="utf-8")
        self.assertNotIn("claim_root /", source)
        self.assertIn("claim_path, result_path = claim_paths(auth_canonical_sha)", source)
        self.assertIn("ready_path = P175_ROOT / \"ready_to_evaluate\"", source)
        self.assertTrue(any(isinstance(node, ast.Call) and ast.unparse(node.func) == "create_claim_and_go" for node in ast.walk(dispatch)))

    def test_fake_exec_ready_abort_before_claim_exits_without_side_effect(self):
        with tempfile.TemporaryDirectory(prefix="task04-p175-abort-") as temporary:
            root = Path(temporary)
            fake = root / "fake_exec.py"
            fake.write_text("from pathlib import Path\nPath('EXECUTED').write_text('yes')\n", encoding="utf-8")
            descriptor = root / "descriptor.json"
            descriptor.write_text(json.dumps({
                "executable": sys.executable,
                "argv": [sys.executable, str(fake)],
                "cwd": str(root),
                "environment": dict(os.environ),
            }), encoding="utf-8")
            original_python = launcher.PINNED_PYTHON
            original_runtime = launcher.P175_RUNTIME
            try:
                launcher.PINNED_PYTHON = Path(sys.executable)
                launcher.P175_RUNTIME = P175_RUNTIME
                handle = launcher.spawn_armed_child(descriptor, json.loads(descriptor.read_text(encoding="utf-8")))
                self.assertTrue(handle["process"].poll() is None)
                self.assertEqual(launcher.abort_armed_child(handle), 0)
                self.assertFalse((root / "EXECUTED").exists())
            finally:
                launcher.PINNED_PYTHON = original_python
                launcher.P175_RUNTIME = original_runtime

    def test_fake_exec_go_runs_exact_command_and_exit_zero(self):
        with tempfile.TemporaryDirectory(prefix="task04-p175-go-") as temporary:
            root = Path(temporary)
            fake = root / "fake_exec.py"
            fake.write_text("from pathlib import Path\nPath('EXECUTED').write_text('yes')\n", encoding="utf-8")
            descriptor = root / "descriptor.json"
            env = dict(os.environ)
            descriptor_value = {"executable": sys.executable, "argv": [sys.executable, str(fake)], "cwd": str(root), "environment": env}
            descriptor.write_text(json.dumps(descriptor_value), encoding="utf-8")
            original_python = launcher.PINNED_PYTHON
            original_runtime = launcher.P175_RUNTIME
            try:
                launcher.PINNED_PYTHON = Path(sys.executable)
                launcher.P175_RUNTIME = P175_RUNTIME
                handle = launcher.spawn_armed_child(descriptor, descriptor_value)
                self.assertEqual(os.write(handle["go_fd"], b"G"), 1)
                os.close(handle["go_fd"])
                self.assertEqual(launcher.wait_for_exec_status(handle), (True, None))
                self.assertEqual(handle["process"].wait(timeout=10), 0)
                self.assertEqual((root / "EXECUTED").read_text(encoding="utf-8"), "yes")
            finally:
                launcher.PINNED_PYTHON = original_python
                launcher.P175_RUNTIME = original_runtime

    def test_fake_exec_nonzero_is_preserved(self):
        with tempfile.TemporaryDirectory(prefix="task04-p175-nonzero-") as temporary:
            root = Path(temporary)
            fake = root / "fake_exec.py"
            fake.write_text("raise SystemExit(23)\n", encoding="utf-8")
            descriptor_value = {"executable": sys.executable, "argv": [sys.executable, str(fake)], "cwd": str(root), "environment": dict(os.environ)}
            descriptor = root / "descriptor.json"
            descriptor.write_text(json.dumps(descriptor_value), encoding="utf-8")
            original_python = launcher.PINNED_PYTHON
            original_runtime = launcher.P175_RUNTIME
            try:
                launcher.PINNED_PYTHON = Path(sys.executable)
                launcher.P175_RUNTIME = P175_RUNTIME
                handle = launcher.spawn_armed_child(descriptor, descriptor_value)
                os.write(handle["go_fd"], b"G")
                os.close(handle["go_fd"])
                self.assertEqual(launcher.wait_for_exec_status(handle), (True, None))
                self.assertEqual(handle["process"].wait(timeout=10), 23)
            finally:
                launcher.PINNED_PYTHON = original_python
                launcher.P175_RUNTIME = original_runtime

    def test_claim_callback_failure_aborts_child_and_does_not_send_go(self):
        with tempfile.TemporaryDirectory(prefix="task04-p175-claim-fail-") as temporary:
            root = Path(temporary)
            fake = root / "fake_exec.py"
            fake.write_text("from pathlib import Path\nPath('EXECUTED').write_text('yes')\n", encoding="utf-8")
            descriptor_value = {"executable": sys.executable, "argv": [sys.executable, str(fake)], "cwd": str(root), "environment": dict(os.environ)}
            descriptor = root / "descriptor.json"
            descriptor.write_text(json.dumps(descriptor_value), encoding="utf-8")
            original_python = launcher.PINNED_PYTHON
            original_runtime = launcher.P175_RUNTIME
            try:
                launcher.PINNED_PYTHON = Path(sys.executable)
                launcher.P175_RUNTIME = P175_RUNTIME
                handle = launcher.spawn_armed_child(descriptor, descriptor_value)
                with patch.object(launcher, "atomic_create_claim", side_effect=OSError("synthetic claim failure")):
                    with self.assertRaises(OSError):
                        launcher.create_claim_and_go(root / "claim.json", {"x": 1}, handle["go_fd"])
                self.assertEqual(launcher.abort_armed_child(handle), 0)
                self.assertFalse((root / "EXECUTED").exists())
            finally:
                launcher.PINNED_PYTHON = original_python
                launcher.P175_RUNTIME = original_runtime

    def test_post_claim_go_failure_closes_pipe_and_does_not_execute(self):
        with tempfile.TemporaryDirectory(prefix="task04-p175-postclaim-no-go-") as temporary:
            root = Path(temporary)
            fake = root / "fake_exec.py"
            fake.write_text("from pathlib import Path\nPath('EXECUTED').write_text('yes')\n", encoding="utf-8")
            descriptor = root / "descriptor.json"
            descriptor_value = {"executable": sys.executable, "argv": [sys.executable, str(fake)], "cwd": str(root), "environment": dict(os.environ)}
            descriptor.write_text(json.dumps(descriptor_value), encoding="utf-8")
            original_python = launcher.PINNED_PYTHON
            original_runtime = launcher.P175_RUNTIME
            try:
                launcher.PINNED_PYTHON = Path(sys.executable)
                launcher.P175_RUNTIME = P175_RUNTIME
                handle = launcher.spawn_armed_child(descriptor, descriptor_value)
                exec_ok, exec_error, exit_code = launcher.post_claim_wait(handle, go_sent=False)
                self.assertFalse(exec_ok)
                self.assertIn("GO was not sent", exec_error)
                self.assertEqual(exit_code, 0)
                self.assertFalse((root / "EXECUTED").exists())
            finally:
                launcher.PINNED_PYTHON = original_python
                launcher.P175_RUNTIME = original_runtime

    def test_duplicate_claim_callback_is_rejected_without_go(self):
        with tempfile.TemporaryDirectory(prefix="task04-p175-duplicate-") as temporary:
            root = Path(temporary)
            claim = root / "claim.json"
            claim.write_text("already consumed", encoding="utf-8")
            read_fd, write_fd = os.pipe()
            try:
                with self.assertRaises(FileExistsError):
                    launcher.create_claim_and_go(claim, {"x": 1}, write_fd)
                os.close(write_fd)
                self.assertEqual(os.read(read_fd, 1), b"")
            finally:
                os.close(read_fd)

    def test_unique_claim_uses_exclusive_create_and_fsync(self):
        tree = ast.parse(LAUNCHER_PATH.read_text(encoding="utf-8"))
        fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "atomic_create_claim")
        source = ast.unparse(fn)
        self.assertIn("os.O_EXCL", source)
        self.assertIn("os.fsync", source)
        self.assertIn("fsync_directory(root)", source)

    def test_protocol175_scientific_identity_constants_are_frozen(self):
        self.assertEqual(launcher.CONDITION, "TASK04_GRPO_LR_LOW_U10")
        self.assertEqual(launcher.ENDPOINT_MANIFEST_SHA256, "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864")
        self.assertEqual(launcher.TRAIN_PARQUET_SHA256, "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff")
        self.assertEqual(launcher.DISK_GUARD_BYTES, 1_100_000_000_000)

    def _valid_auth_fixture(self):
        helper = SimpleNamespace(
            COMPAT_POLICY=Path("/frozen/policy"),
            SOURCE_EXPORT=Path("/frozen/export"),
            ENDPOINT_ROOT=Path("/frozen/endpoint"),
            ENDPOINT_MANIFEST=Path("/frozen/manifest"),
            TRAIN_PARQUET=Path("/frozen/train.parquet"),
        )
        source = {"source_commit_sha": "a" * 40}
        auth = {
            "schema": "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTH_PROTOCOL175_V1",
            "status": "TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED_PROTOCOL175",
            "protocol": 175,
            "repository": "Back2p/RLSD-Terminal",
            "source_commit_sha": "a" * 40,
            "condition": launcher.CONDITION,
            "scope": "one_frozen_endpoint_evaluation_only",
            "forbidden_or_zero": {"training": False, "resume": False, "retry_training": False, "lr_high": False, "blind": False, "terminal_bench": False},
            "budget": {"endpoint_evaluations": 1, "canonical_trajectories": 40, "task_count": 20, "slots_per_task": 2, "horizon_turns": 8},
            "paths": {
                "model": str(helper.COMPAT_POLICY),
                "source_u10_export": str(helper.SOURCE_EXPORT),
                "endpoint_root": str(helper.ENDPOINT_ROOT),
                "endpoint_manifest": str(helper.ENDPOINT_MANIFEST),
                "training_parquet": str(helper.TRAIN_PARQUET),
                "claim_namespace": str(launcher.P175_ROOT / "claims" / "AUTH_SHA_PREFIX"),
            },
            "host_snapshot": {"host": "lh4090-node031"},
            "counters_at_authorization": {"model_calls": 0, "generation": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0, "evaluation_trajectories": 0},
            "binding_hashes": {},
        }
        return auth, helper, source

    def test_authorization_requires_repository_host_and_zero_counter_identity(self):
        auth, helper, source = self._valid_auth_fixture()
        with patch.object(launcher, "expected_bindings", return_value={}):
            canonical, digests = launcher.validate_auth(auth, helper, source, "d" * 64, "e" * 64)
            self.assertEqual(canonical, launcher.canonical_sha256(auth))
            self.assertEqual(digests["canonical_sha256"], launcher.canonical_sha256(auth))
            self.assertNotEqual(digests["raw_sha256"], digests["canonical_sha256"])
            for key, value in (("repository", "wrong/repo"), ("host_snapshot", {"host": "wrong-host"})):
                bad = dict(auth)
                bad[key] = value
                with self.assertRaises(RuntimeError):
                    launcher.validate_auth(bad, helper, source, "d" * 64, "e" * 64)
            bad = dict(auth)
            bad["counters_at_authorization"] = dict(auth["counters_at_authorization"], model_calls=1)
            with self.assertRaises(RuntimeError):
                launcher.validate_auth(bad, helper, source, "d" * 64, "e" * 64)

    def test_source_seal_selects_exactly_one_matching_versioned_record(self):
        with tempfile.TemporaryDirectory(prefix="task04-p175-source-seal-") as temporary:
            root = Path(temporary)
            source_files = {}
            records = {}
            stale_records = {}
            for key, (_, filename) in launcher.SOURCE_FILES.items():
                path = root / filename
                raw = f"current-source-{key}".encode()
                path.write_bytes(raw)
                source_files[key] = (path, filename)
                records[key] = {"server_filename": filename, "sha256": launcher.sha256_bytes(raw)}
                stale_records[key] = {"server_filename": filename, "sha256": launcher.sha256_bytes(f"stale-{key}".encode())}

            def seal(commit: str, files: dict[str, dict[str, str]]) -> dict[str, Any]:
                return {
                    "schema": "TASK04_V5_ENDPOINT_PROTOCOL175_SOURCE_SEAL_V1",
                    "status": "TASK04_V5_ENDPOINT_PROTOCOL175_SOURCE_REVERSE_VERIFIED",
                    "repository": "Back2p/RLSD-Terminal",
                    "branch": "main",
                    "source_commit_sha": commit,
                    "files": files,
                }

            stale_commit = "a" * 40
            active_commit = "b" * 40
            (root / f"task04_v5_endpoint_protocol175_source_seal_{stale_commit[:12]}.json").write_text(json.dumps(seal(stale_commit, stale_records)), encoding="utf-8")
            active_path = launcher.source_seal_path_for_commit(active_commit)
            active_path = root / active_path.name
            active_path.write_text(json.dumps(seal(active_commit, records)), encoding="utf-8")
            with patch.object(launcher, "P175_ROOT", root), patch.object(launcher, "SOURCE_SEAL", root / "legacy_source_seal.json"), patch.object(launcher, "SOURCE_FILES", source_files):
                selected = launcher.verify_source_seal()
            self.assertEqual(selected["source_commit_sha"], active_commit)
            self.assertEqual(Path(selected["source_seal_path"]), active_path)

    def test_descriptor_public_record_is_versioned_by_source_commit(self):
        first = launcher.descriptor_public_path_for_commit("a" * 40)
        second = launcher.descriptor_public_path_for_commit("b" * 40)
        self.assertNotEqual(first, second)
        self.assertIn("aaaaaaaaaaaa", first.name)
        self.assertIn("bbbbbbbbbbbb", second.name)


if __name__ == "__main__":
    unittest.main()
