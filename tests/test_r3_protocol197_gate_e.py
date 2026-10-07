from __future__ import annotations

import ast
import inspect
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import textwrap
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import r3_protocol197_executor as executor
import r3_protocol197_environment as child_environment
import r3_sft_job_supervisor_protocol197 as supervisor
import r3_train_sft_protocol197 as trainer
sys.path.remove(str(SCRIPTS))


def valid_rank(rank: int) -> dict:
    return {
        "status": "R3_PROTOCOL197_GATE_E_RANK_LOAD_AND_WRAP_PASS",
        "rank": rank,
        "local_rank": rank,
        "world_size": 8,
        "device_name": "NVIDIA GeForce RTX 4090",
        "device_free_after_wrap_bytes": 8 * 1024**3,
        "device_allocated_after_wrap_bytes": 2 * 1024**3,
        "device_reserved_after_wrap_bytes": 3 * 1024**3,
        "minimum_required_free_bytes": 6 * 1024**3,
        "fsdp_module_count_including_root": 73,
        "wrap_inventory": {
            "qwen3_decoder_layers": 36,
            "qwen3_attention_units": 36,
            "qwen3_mlp_units": 36,
            "wrap_class_names": ["Qwen3Attention", "Qwen3MLP"],
        },
        "training_run_root_absent": True,
        "endpoint_run_root_absent": True,
        "training_run_started_marker_absent": True,
        "model_weight_loads": 1,
        "model_inventory_sha256": executor.EXPECTED_MODEL_INVENTORY,
        "model_files_verified_sha256": "c" * 64,
        "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        "source_bindings": {name: "a" * 64 for name in executor.SOURCE_PATHS},
        "tokenizer_loads": 0,
        "dataset_iterations": 0,
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_constructions": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }


class Protocol197GateETests(unittest.TestCase):
    def test_child_environment_compares_actual_bound_values_and_torchrun_rank(self):
        expected = executor.gate_e_environment("a" * 64)
        actual = dict(expected)
        actual.update({
            "RANK": "3", "LOCAL_RANK": "3", "WORLD_SIZE": "8",
            "LOCAL_WORLD_SIZE": "8", "GROUP_RANK": "0", "GROUP_WORLD_SIZE": "8",
            "ROLE_RANK": "3", "ROLE_WORLD_SIZE": "8", "ROLE_NAME": "default",
            "MASTER_ADDR": "127.0.0.1", "MASTER_PORT": "29500",
            "TORCHELASTIC_RESTART_COUNT": "0", "TORCHELASTIC_MAX_RESTARTS": "0",
        })
        self.assertEqual(
            child_environment.validate_torchrun_environment(expected, actual, world_size=8),
            {"rank": 3, "local_rank": 3, "world_size": 8},
        )
        for key, altered in (
            ("OMP_NUM_THREADS", "2"),
            ("TORCH_NCCL_ASYNC_ERROR_HANDLING", "0"),
            ("PYTORCH_CUDA_ALLOC_CONF", "max_split_size_mb:64"),
            ("PYTHONPATH", "/tmp/unbound"),
        ):
            with self.subTest(key=key):
                mutated = dict(actual)
                mutated[key] = altered
                with self.assertRaisesRegex(RuntimeError, f"environment mismatch: {key}"):
                    child_environment.validate_torchrun_environment(expected, mutated, world_size=8)

        for key, altered in (
            ("GROUP_RANK", "1"),
            ("GROUP_WORLD_SIZE", "4"),
            ("ROLE_RANK", "2"),
            ("ROLE_WORLD_SIZE", "4"),
            ("ROLE_NAME", "worker"),
            ("TORCHELASTIC_RESTART_COUNT", "1"),
            ("TORCHELASTIC_MAX_RESTARTS", "1"),
        ):
            with self.subTest(torchrun_metadata=key):
                mutated = dict(actual)
                mutated[key] = altered
                with self.assertRaises(RuntimeError):
                    child_environment.validate_torchrun_environment(expected, mutated, world_size=8)

    def test_safe_job_environment_explicitly_binds_torchrun_nccl_default(self):
        with mock.patch.dict(os.environ, {"TORCH_NCCL_ASYNC_ERROR_HANDLING": "0"}):
            self.assertEqual(executor.safe_job_environment()["TORCH_NCCL_ASYNC_ERROR_HANDLING"], "1")

    def test_cli_imports_project_modules_without_shell_pythonpath(self):
        child = textwrap.dedent(
            """\
            import sys
            sys.path.insert(0, 'scripts')
            import r3_protocol197_executor as executor
            trainer, endpoint, supervisor = executor.import_runtime_modules()
            from pathlib import Path
            root = Path.cwd().resolve()
            assert all(root in Path(module.__file__).resolve().parents for module in (trainer, endpoint, supervisor))
            print('PROJECT_MODULE_ORIGINS_VERIFIED')
            """
        )
        env = dict(os.environ)
        env["PYTHONPATH"] = ""
        result = subprocess.run(
            [sys.executable, "-c", child], cwd=executor.REPO_ROOT, env=env,
            capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PROJECT_MODULE_ORIGINS_VERIFIED", result.stdout)

    def test_training_executor_and_trainer_authorization_binding_schemas_match_exactly(self):
        def returned_dict_keys(function) -> set[str]:
            tree = ast.parse(inspect.getsource(function))
            returned = next(
                node.value for node in ast.walk(tree)
                if isinstance(node, ast.Return) and isinstance(node.value, ast.Dict)
            )
            return {key.value for key in returned.keys if isinstance(key, ast.Constant)}

        trainer_tree = ast.parse(inspect.getsource(trainer.load_protocol197_execution_binding))
        expected_auth = next(
            node.value for node in ast.walk(trainer_tree)
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "expected_authorization" for target in node.targets)
            and isinstance(node.value, ast.Dict)
        )
        trainer_auth_fields = {key.value for key in expected_auth.keys if isinstance(key, ast.Constant)}
        self.assertEqual(
            returned_dict_keys(executor.expected_training_authorization_payload),
            trainer_auth_fields,
        )
        self.assertEqual(trainer_auth_fields, set(trainer.PROTOCOL197_AUTHORIZATION_FIELDS))
        binding_fields = returned_dict_keys(executor.expected_execution_binding_payload)
        self.assertEqual(binding_fields, set(trainer.PROTOCOL197_EXECUTION_BINDING_FIELDS))

    def test_model_free_readiness_fault_injection_covers_process_gpu_disk_and_paths(self):
        with tempfile.TemporaryDirectory(prefix="r3_protocol197_readiness_faults_") as temp:
            root = Path(temp)
            proc_root = root / "proc"
            proc_root.mkdir()
            unrelated = proc_root / "101"
            unrelated.mkdir()
            (unrelated / "cmdline").write_bytes(b"python\0unrelated.py\0")
            self.assertEqual(trainer.scan_related_processes(proc_root, own_pid=1), [])
            active = proc_root / "102"
            active.mkdir()
            (active / "cmdline").write_bytes(b"python\0scripts/r3_train_sft_protocol197.py\0--run\0")
            self.assertEqual(trainer.scan_related_processes(proc_root, own_pid=1)[0]["pid"], 102)

            idle_rows = "\n".join(f"{index}, 0, 0" for index in range(8))
            self.assertEqual(len(trainer.parse_idle_gpu_inventory(idle_rows)), 8)
            with self.assertRaisesRegex(RuntimeError, "exactly eight"):
                trainer.parse_idle_gpu_inventory("0, 0, 0")
            occupied = idle_rows.replace("7, 0, 0", "7, 1, 0")
            with self.assertRaisesRegex(RuntimeError, "idle gate"):
                trainer.parse_idle_gpu_inventory(occupied)
            busy = idle_rows.replace("7, 0, 0", "7, 0, 6")
            with self.assertRaisesRegex(RuntimeError, "idle gate"):
                trainer.parse_idle_gpu_inventory(busy)

            guard = trainer.DISK_GUARD_BYTES
            reserve = trainer.DISK_RESERVE_BYTES
            self.assertEqual(trainer.projected_disk_free_bytes(guard + reserve), guard)
            with self.assertRaisesRegex(RuntimeError, "disk guard fails"):
                trainer.projected_disk_free_bytes(guard + reserve - 1)

            collision = root / "already-present"
            collision.write_bytes(b"existing")
            with self.assertRaisesRegex(FileExistsError, "must remain absent"):
                executor.require_absent(collision)
            symlink = root / "unsafe-link"
            symlink.symlink_to(collision)
            with self.assertRaisesRegex(FileExistsError, "must remain absent"):
                executor.require_absent(symlink)

    def test_gate_e_supervisor_accepts_only_the_exact_nonretryable_claim_shape(self):
        self.assertTrue(
            supervisor.approved_dispatch_claim_status(
                {
                    "status": supervisor.GATE_E_DISPATCH_CLAIM_STATUS,
                    "protocol": supervisor.GATE_E_PROTOCOL,
                    "stage": supervisor.GATE_E_STAGE,
                    "job_id": supervisor.GATE_E_JOB_ID,
                    "session_name": supervisor.GATE_E_SESSION_NAME,
                    "retry_permitted": False,
                    "resume_permitted": False,
                }
            )
        )
        self.assertTrue(
            supervisor.approved_dispatch_claim_status(
                {"status": supervisor.GENERIC_DISPATCH_CLAIM_STATUS}
            )
        )
        for field, value in (
            ("protocol", "Protocol193"),
            ("stage", "training"),
            ("job_id", "other-job"),
            ("session_name", "other-session"),
            ("retry_permitted", True),
            ("resume_permitted", True),
        ):
            claim = {
                "status": supervisor.GATE_E_DISPATCH_CLAIM_STATUS,
                "protocol": supervisor.GATE_E_PROTOCOL,
                "stage": supervisor.GATE_E_STAGE,
                "job_id": supervisor.GATE_E_JOB_ID,
                "session_name": supervisor.GATE_E_SESSION_NAME,
                "retry_permitted": False,
                "resume_permitted": False,
            }
            claim[field] = value
            with self.subTest(field=field):
                self.assertFalse(supervisor.approved_dispatch_claim_status(claim))

    @unittest.skipUnless(Path("/proc/sys/kernel/random/boot_id").is_file(), "supervisor identity check requires Linux /proc")
    def test_real_supervisor_cli_dispatches_special_claim_once_via_fake_tmux(self):
        with tempfile.TemporaryDirectory(prefix="r3_protocol197_dispatch_chain_") as temp:
            root = Path(temp)
            state = root / "tmux-state"
            fake_bin = root / "bin"
            state.mkdir()
            fake_bin.mkdir()
            fake_tmux = fake_bin / "tmux"
            fake_tmux.write_text(
                f"#!{sys.executable}\n" + textwrap.dedent(
                    """\
                    import json, os, pathlib, shlex, subprocess, sys
                    state = pathlib.Path(os.environ["R3_TEST_TMUX_STATE"])
                    args = sys.argv[1:]
                    with (state / "calls.jsonl").open("a", encoding="utf-8") as handle:
                        handle.write(json.dumps(args) + "\\n")
                        handle.flush()
                        os.fsync(handle.fileno())
                    if args == ["-V"]:
                        print("tmux fake 1.0")
                        raise SystemExit(0)
                    if args[0] == "has-session":
                        raise SystemExit(0 if (state / (args[-1] + ".session")).exists() else 1)
                    if args[0] == "new-session":
                        session = args[3]
                        (state / (session + ".session")).write_text("accepted", encoding="utf-8")
                        subprocess.Popen(
                            shlex.split(args[4]),
                            cwd=state,
                            env=os.environ.copy(),
                            stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            start_new_session=True,
                        )
                        raise SystemExit(0)
                    raise SystemExit(64)
                    """
                ),
                encoding="utf-8",
            )
            fake_tmux.chmod(0o755)

            job_id = "r3_sft_protocol197_test_harmless_child"
            session_name = "r3_sft_protocol197_test_harmless_child"
            claim_path = root / f"{job_id}.claim.json"
            marker = root / "harmless-child-ran.bin"
            dispatch_path = root / f"{job_id}.dispatch.json"
            log_path = root / f"{job_id}.stdout_stderr.log"
            child_code = (
                "import os,sys; fd=os.open(sys.argv[1],os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600); "
                "os.write(fd,b'ran'); os.fsync(fd); os.close(fd)"
            )
            child_env = {
                "HOME": os.environ.get("HOME", str(root)),
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "LANG": "C.UTF-8",
                "PYTHONUNBUFFERED": "1",
            }
            claim = executor.build_dispatch_claim(
                stage="training",
                job_id=job_id,
                session_name=session_name,
                argv=[sys.executable, "-c", child_code, str(marker)],
                cwd=str(root),
                environment=child_env,
                stdout_stderr_log=str(log_path),
                supervisor_sha256=supervisor.sha256_file(Path(supervisor.__file__).resolve()),
                dispatch_result_path=str(dispatch_path),
                authorization_sha256="a" * 64,
                execution_binding_sha256="b" * 64,
                fresh_host_audit={"test_only": True},
            )
            supervisor.write_new_json(claim_path, claim)
            process_env = os.environ.copy()
            process_env["PATH"] = f"{fake_bin}{os.pathsep}{process_env.get('PATH', '/usr/bin:/bin')}"
            process_env["R3_TEST_TMUX_STATE"] = str(state)

            with mock.patch.dict(os.environ, process_env, clear=True):
                first = supervisor.submit_tmux_supervisor(
                    claim_path, Path(supervisor.__file__).resolve()
                )
                self.assertEqual(first["status"], "R3_JOB_TMUX_SUBMITTED")
                deadline = time.monotonic() + 15
                exit_path = root / f"{job_id}.child_exit.json"
                while time.monotonic() < deadline and not exit_path.is_file():
                    time.sleep(0.05)
                self.assertTrue(exit_path.is_file(), "actual run-claimed-job CLI did not finish")
                self.assertEqual(json.loads(exit_path.read_text())["return_code"], 0)
                self.assertEqual(marker.read_bytes(), b"ran")
                calls_before_duplicate = [
                    json.loads(line) for line in (state / "calls.jsonl").read_text().splitlines()
                ]
                with self.assertRaises(FileExistsError):
                    supervisor.submit_tmux_supervisor(
                        claim_path, Path(supervisor.__file__).resolve()
                    )
                calls_after_duplicate = [
                    json.loads(line) for line in (state / "calls.jsonl").read_text().splitlines()
                ]

            self.assertEqual(calls_before_duplicate, calls_after_duplicate)
            self.assertEqual(
                sum(call and call[0] == "new-session" for call in calls_after_duplicate), 1
            )

    def test_real_executor_cli_validates_gate_e_claim_before_first_torch_import(self):
        with tempfile.TemporaryDirectory(prefix="r3_protocol197_pre_torch_cli_") as temp:
            root = Path(temp)
            qualification_path = root / "source-qualification.json"
            qualification_path.write_bytes(b"model-free qualification fixture\n")
            with mock.patch.object(executor, "GATE_E_ROOT", root), mock.patch.object(
                executor, "SOURCE_QUALIFICATION", qualification_path
            ), mock.patch.object(
                executor, "GATE_E_READY_ATTESTATION", root / "ready.json"
            ):
                source_sha = executor.sha_file(qualification_path)
                env = executor.gate_e_environment(source_sha)
                env.update({
                    "RANK": "0", "LOCAL_RANK": "0", "WORLD_SIZE": "8",
                    "LOCAL_WORLD_SIZE": "8", "GROUP_RANK": "0", "GROUP_WORLD_SIZE": "8",
                    "ROLE_RANK": "0", "ROLE_WORLD_SIZE": "8", "ROLE_NAME": "default",
                    "MASTER_ADDR": "127.0.0.1", "MASTER_PORT": "29500",
                    "TORCHELASTIC_RESTART_COUNT": "0", "TORCHELASTIC_MAX_RESTARTS": "0",
                })
                claim_path = root / f"{executor.JOB_GATE_E}.claim.json"
                submission_path = root / f"{executor.JOB_GATE_E}.tmux_submission_attempted.json"
                attestation_path = root / f"{executor.JOB_GATE_E}.claim_attestation.json"
                claim_core = {
                    "status": executor.GATE_E_CLAIM_STATUS,
                    "protocol": "Protocol197",
                    "stage": "gate-e-load-only",
                    "job_id": executor.JOB_GATE_E,
                    "session_name": executor.JOB_GATE_E,
                    "argv": executor.gate_e_child_argv(),
                    "source_qualification_sha256": source_sha,
                    "environment": env,
                    "environment_sha256": executor.canonical_sha(env),
                    "retry_permitted": False,
                    "resume_permitted": False,
                    "model_inventory_sha256": executor.EXPECTED_MODEL_INVENTORY,
                    "model_file_inventory_sha256": "e" * 64,
                    "fresh_host_audit": {"fixture": True},
                    "storage_estimate": {"fixture": True},
                    "source_bindings": {"fixture": "bound"},
                }
                executor.write_new_json(
                    executor.GATE_E_READY_ATTESTATION,
                    {
                        "status": "R3_PROTOCOL197_GATE_E_READY_TO_LOAD",
                        "claim_core_sha256": executor.canonical_sha(claim_core),
                        "environment_sha256": claim_core["environment_sha256"],
                        "environment": claim_core["environment"],
                        "argv": claim_core["argv"],
                        "source_qualification_sha256": source_sha,
                        "source_bindings": claim_core["source_bindings"],
                        "model_inventory_sha256": claim_core["model_inventory_sha256"],
                        "model_file_inventory_sha256": claim_core["model_file_inventory_sha256"],
                        "fresh_host_audit": claim_core["fresh_host_audit"],
                        "storage_estimate": claim_core["storage_estimate"],
                        "training_root_absent": True,
                        "endpoint_root_absent": True,
                        "gate_e_root_absent": True,
                        "output_filesystem_write_read_probe_pass": True,
                        "model_weight_loads": 0,
                        "model_forwards": 0,
                        "generation_requests": 0,
                        "optimizer_constructions": 0,
                        "optimizer_updates": 0,
                        "critic_calls": 0,
                        "teacher_forwards": 0,
                        "endpoint_trajectories": 0,
                    },
                )
                claim = {
                    **claim_core,
                    "ready_attestation_sha256": executor.sha_file(executor.GATE_E_READY_ATTESTATION),
                    "created_utc": "fixture",
                }
                executor.write_new_json(claim_path, claim)
                executor.write_new_json(submission_path, {"status": "fixture-only"})
                executor.write_new_json(
                    attestation_path,
                    {
                        "status": executor.GATE_E_CLAIM_ATTESTATION_STATUS,
                        "claim_sha256": executor.sha_file(claim_path),
                        "retry_permitted": False,
                    },
                )

            child = textwrap.dedent(
                """\
                import builtins, sys
                from pathlib import Path
                class TorchImportBoundary(Exception):
                    pass
                original_import = builtins.__import__
                def guarded_import(name, *args, **kwargs):
                    if name == "torch":
                        raise TorchImportBoundary()
                    return original_import(name, *args, **kwargs)
                builtins.__import__ = guarded_import
                sys.path.insert(0, sys.argv[1])
                import r3_protocol197_executor as executor
                executor.GATE_E_ROOT = Path(sys.argv[2])
                executor.SOURCE_QUALIFICATION = Path(sys.argv[3])
                executor.GATE_E_READY_ATTESTATION = Path(sys.argv[2]) / 'ready.json'
                if "torch" in sys.modules:
                    raise SystemExit("torch was imported before the tested entry point")
                try:
                    executor.main([executor.GATE_E_CHILD_MODE])
                except TorchImportBoundary:
                    if "torch" in sys.modules:
                        raise SystemExit("torch import escaped the model-free boundary")
                    print("GATE_E_CLAIM_VALIDATED_BEFORE_FIRST_TORCH_IMPORT")
                else:
                    raise SystemExit("Gate E did not reach the first torch import")
                """
            )
            result = subprocess.run(
                [sys.executable, "-c", child, str(SCRIPTS), str(root), str(qualification_path)],
                capture_output=True,
                text=True,
                env=env,
                timeout=20,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("GATE_E_CLAIM_VALIDATED_BEFORE_FIRST_TORCH_IMPORT", result.stdout)
            self.assertFalse((root / "RUN_STARTED.json").exists())

    def test_gate_e_producer_and_validator_share_parser_accepted_argv(self):
        argv = executor.gate_e_child_argv()
        self.assertEqual(argv[7], str(Path(executor.__file__).resolve()))
        self.assertEqual(argv[8], executor.GATE_E_CHILD_MODE)
        self.assertEqual(executor.GATE_E_CHILD_MODE, "gate-e-load-only-child")
        for function in (
            executor.gate_e_preflight_and_dispatch,
            executor.require_gate_e_child_claim,
        ):
            tree = ast.parse(inspect.getsource(function))
            calls = {
                node.func.id
                for node in ast.walk(tree)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            }
            self.assertIn("gate_e_child_argv", calls, function.__name__)

    def test_ready_attestation_revalidates_claim_environment_storage_roots_and_zero_counters(self):
        claim_core = {
            "status": executor.GATE_E_CLAIM_STATUS,
            "protocol": "Protocol197",
            "stage": "gate-e-load-only",
            "job_id": executor.JOB_GATE_E,
            "argv": executor.gate_e_child_argv(),
            "environment": {"OMP_NUM_THREADS": "1"},
            "environment_sha256": "a" * 64,
            "source_qualification_sha256": "b" * 64,
            "source_bindings": {"trainer": "c" * 64},
            "model_inventory_sha256": "d" * 64,
            "model_file_inventory_sha256": "e" * 64,
            "fresh_host_audit": {"host": "lh4090-node031"},
            "storage_estimate": {"reservation_bytes": 50_000_000_000},
        }
        claim = {
            **claim_core,
            "ready_attestation_sha256": "f" * 64,
            "created_utc": "fixture",
        }
        ready = {
            "status": "R3_PROTOCOL197_GATE_E_READY_TO_LOAD",
            "claim_core_sha256": executor.canonical_sha(claim_core),
            "environment_sha256": claim_core["environment_sha256"],
            "environment": claim_core["environment"],
            "argv": claim_core["argv"],
            "source_qualification_sha256": claim_core["source_qualification_sha256"],
            "source_bindings": claim_core["source_bindings"],
            "model_inventory_sha256": claim_core["model_inventory_sha256"],
            "model_file_inventory_sha256": claim_core["model_file_inventory_sha256"],
            "fresh_host_audit": claim_core["fresh_host_audit"],
            "storage_estimate": claim_core["storage_estimate"],
            "training_root_absent": True,
            "endpoint_root_absent": True,
            "gate_e_root_absent": True,
            "output_filesystem_write_read_probe_pass": True,
            "model_weight_loads": 0,
            "model_forwards": 0,
            "generation_requests": 0,
            "optimizer_constructions": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
        }
        executor.validate_gate_e_ready_attestation(
            claim,
            ready,
            source_qualification_sha256=claim_core["source_qualification_sha256"],
            observed_ready_sha256="f" * 64,
        )
        for field, replacement in (
            ("environment", {"OMP_NUM_THREADS": "2"}),
            ("storage_estimate", {"reservation_bytes": 0}),
            ("training_root_absent", False),
            ("optimizer_constructions", 1),
        ):
            with self.subTest(field=field):
                mutated = json.loads(json.dumps(ready))
                mutated[field] = replacement
                with self.assertRaisesRegex(RuntimeError, "READY attestation"):
                    executor.validate_gate_e_ready_attestation(
                        claim,
                        mutated,
                        source_qualification_sha256=claim_core["source_qualification_sha256"],
                        observed_ready_sha256="f" * 64,
                    )

    def test_gate_d_summary_requires_success_and_reads_exact_test_count(self):
        self.assertEqual(
            executor.parse_unittest_summary("Ran 30 tests in 0.1s\n\nOK\n", 0),
            (30, 0),
        )
        self.assertEqual(
            executor.parse_unittest_summary("Ran 31 tests in 0.1s\n\nOK (skipped=1)\n", 0),
            (31, 1),
        )
        with self.assertRaisesRegex(RuntimeError, "clean PASS"):
            executor.parse_unittest_summary("Ran 30 tests in 0.1s\n\nFAILED (failures=1)\n", 1)
        with self.assertRaisesRegex(RuntimeError, "clean PASS"):
            executor.parse_unittest_summary("tests done but no summary", 0)

    def test_github_reverse_verification_checks_committed_blobs_and_receipt_ancestry(self):
        with tempfile.TemporaryDirectory(prefix="r3_protocol197_reverse_verify_") as temp:
            root = Path(temp)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "Protocol197 Test"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "p196-test@example.invalid"], check=True)
            subprocess.run(
                ["git", "-C", str(root), "checkout", "-q", "-b", executor.GITHUB_BRANCH], check=True
            )
            source_path = root / "qualification/source.json"
            evidence_path = root / "qualification/gate-d.txt"
            receipt_path = root / "qualification/reverse.json"
            source_path.parent.mkdir(parents=True)
            evidence_path.write_bytes(b"sealed source evidence\n")
            subprocess.run(["git", "-C", str(root), "add", "."], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", "source"], check=True)
            source_commit = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
            ).stdout.strip()
            source_path.write_text(json.dumps({"source_commit": source_commit}), encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "."], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", "qualification"], check=True)
            verified_commit = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
            ).stdout.strip()
            paths = (source_path, evidence_path)
            relative_paths = [str(path.relative_to(root)) for path in paths]
            record = {
                "status": executor.GITHUB_REVERSE_STATUSES["gates-a-d"],
                "protocol": "Protocol197",
                "stage": "gates-a-d",
                "repository": executor.GITHUB_REPOSITORY_URL,
                "branch": executor.GITHUB_BRANCH,
                "remote_ref": executor.GITHUB_REMOTE_REF,
                "verified_commit": verified_commit,
                "local_head_at_verification": verified_commit,
                "file_paths": relative_paths,
                "file_sha256": {
                    str(path.relative_to(root)): executor.sha_bytes(path.read_bytes()) for path in paths
                },
                "verification_method": "fetch GitHub branch; compare every listed git blob byte-for-byte with local evidence",
                "fetch_stdout": "fixture",
                "created_utc": "fixture",
            }
            receipt_path.write_text(json.dumps(record), encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "."], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", "receipt"], check=True)
            with mock.patch.object(executor, "REPO_ROOT", root), mock.patch.object(
                executor, "SOURCE_QUALIFICATION", source_path
            ), mock.patch.dict(
                executor.GITHUB_REVERSE_FILE_SETS, {"gates-a-d": paths}
            ), mock.patch.dict(
                executor.GITHUB_REVERSE_RECORDS, {"gates-a-d": receipt_path}
            ):
                observed = executor.validate_github_reverse_verification("gates-a-d")
                self.assertEqual(observed["verified_commit"], verified_commit)
                evidence_path.write_bytes(b"post-seal mutation\n")
                with self.assertRaisesRegex(RuntimeError, "byte mismatch"):
                    executor.validate_github_reverse_verification("gates-a-d")

    def test_source_qualification_identity_binds_frozen_base_commit(self):
        identity = executor.source_qualification_identity_fields(
            "a" * 40, "research/r3-protocol197-recovery"
        )
        self.assertEqual(identity["base_commit"], executor.BASE_COMMIT)
        self.assertEqual(executor.validate_source_qualification_identity(identity), "a" * 40)

        for invalid in (
            {key: value for key, value in identity.items() if key != "base_commit"},
            dict(identity, base_commit="b" * 40),
            dict(identity, source_branch="main"),
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(RuntimeError, "identity mismatch"):
                    executor.validate_source_qualification_identity(invalid)

    def test_source_qualification_verifier_matches_nested_frozen_input_schema(self):
        frozen = {name: f"{index:064x}" for index, name in enumerate(
            ("training_manifest_sha256", "training_jsonl_sha256", "model_inventory_sha256",
             "model_config_sha256", "endpoint_manifest_sha256")
        )}
        expected = executor.source_qualification_input_fields(
            frozen,
            {"seal": "a" * 64},
            {"claim": "b" * 64},
            {"protocol194": {"claim": "c" * 64}},
            {"python_version": "3.12.14"},
        )
        executor.validate_source_qualification_input_fields(expected, expected)

        flattened = dict(expected)
        flattened.update(flattened.pop("frozen_input_sha256"))
        with self.assertRaisesRegex(RuntimeError, "frozen inputs/runtime"):
            executor.validate_source_qualification_input_fields(flattened, expected)

        incomplete = dict(expected, frozen_input_sha256=dict(frozen))
        incomplete["frozen_input_sha256"].pop("endpoint_manifest_sha256")
        with self.assertRaisesRegex(RuntimeError, "frozen inputs/runtime"):
            executor.validate_source_qualification_input_fields(incomplete, expected)

    def test_protocol194_pre_dispatch_claim_is_hash_bound_and_old_roots_stay_absent(self):
        with tempfile.TemporaryDirectory(prefix="r3_protocol197_preserve_p194_") as temp:
            root = Path(temp)
            gate_root = root / "status_protocol194_20261007/gate_e_model_load_only"
            gate_root.mkdir(parents=True)
            claim_path = gate_root / "r3_sft_protocol194_gate_e_load_only.claim.json"
            attestation_path = gate_root / "r3_sft_protocol194_gate_e_load_only.claim_attestation.json"
            claim = {
                "protocol": "Protocol194",
                "stage": "gate-e-load-only",
                "retry_permitted": False,
                "resume_permitted": False,
            }
            executor.write_new_json(claim_path, claim)
            executor.write_new_json(
                attestation_path,
                {
                    "status": "R3_PROTOCOL194_GATE_E_LOAD_ONLY_DISPATCH_CLAIMED",
                    "claim_sha256": executor.sha_file(claim_path),
                },
            )
            expected = {
                "gate_e_claim": executor.sha_file(claim_path),
                "gate_e_claim_attestation": executor.sha_file(attestation_path),
            }
            with mock.patch.object(executor, "R3_ROOT", root), mock.patch.object(
                executor, "PROTOCOL194_IMMUTABLE_SHA256", expected
            ):
                self.assertEqual(executor.verify_protocol194_closed_evidence(), expected)
                (root / "status_protocol194_20261007/extra.json").write_text("{}")
                with self.assertRaisesRegex(RuntimeError, "unexpected dispatch/run evidence"):
                    executor.verify_protocol194_closed_evidence()

    def test_source_path_inventory_matches_trainer_hash_inventory(self):
        self.assertEqual(set(executor.SOURCE_PATHS), set(trainer.execution_source_hashes()))
        self.assertEqual(
            set(executor.GATE_D_COMPILE_PATHS),
            {path for path in executor.SOURCE_PATHS.values() if path.endswith(".py")},
        )
        self.assertTrue(all((executor.REPO_ROOT / path).is_file() for path in executor.GATE_D_COMPILE_PATHS))
        self.assertEqual(executor.SOURCE_PATHS["gate_e_tests"], "tests/test_r3_protocol197_gate_e.py")
        self.assertEqual(
            executor.SOURCE_PATHS["protocol197_document"],
            "docs/197_R3_ENVIRONMENT_CONTRACT_RECOVERY.md",
        )
        self.assertIn("scripts/r3_protocol197_executor.py", executor.GATE_D_COMPILE_PATHS)
        self.assertIn("tests/test_r3_protocol197_gate_e.py", executor.GATE_D_COMPILE_PATHS)
        self.assertIn("tests/probes/r3_protocol197_torchrun_environment_probe.py", executor.GATE_D_COMPILE_PATHS)

    def test_gate_b_and_c_must_bind_the_exact_executed_sources(self):
        sources = {name: f"{index:064x}" for index, name in enumerate(executor.SOURCE_PATHS)}
        gate_b = {
            "source_sha256": {
                "scripts/r3_protocol197_batch_padding_rehearsal.py": sources["rehearsal"],
                "src/terminal_rlsd/r3_distributed_batch.py": sources["distributed_batch"],
                "src/terminal_rlsd/r3_sft.py": sources["serializer"],
                "src/terminal_rlsd/provenance.py": sources["provenance_validator"],
            }
        }
        gate_c = {
            "source_sha256": {
                "audit_script": sources["meta_wrap_audit"],
                "fsdp_wrap_policy": sources["fsdp_wrap_policy"],
            }
        }
        executor.require_gate_b_c_source_bindings(gate_b, gate_c, sources)
        gate_c["source_sha256"]["fsdp_wrap_policy"] = "f" * 64
        with self.assertRaisesRegex(RuntimeError, "Gate C"):
            executor.require_gate_b_c_source_bindings(gate_b, gate_c, sources)

    def test_gate_b_cpu_gloo_result_validator_checks_all_eight_rows_and_zero_activity(self):
        result = {
            "status": "R3_PROTOCOL197_8RANK_GLOBAL_BATCH4_GLOO_REHEARSAL_PASS",
            "backend": "gloo",
            "cuda_initialized": False,
            "world_size": 8,
            "effective_global_batch": 4,
            "active_rows": 4,
            "zero_loss_rows": 4,
            "total_active_tokens": 8,
            "maximum_gradient_error": 0.0,
            "maximum_update_error": 0.0,
            "target_model_loads": 0,
            "target_model_forwards": 0,
            "generation_requests": 0,
            "target_optimizer_updates": 0,
            "endpoint_trajectories": 0,
            "ranks": [
                {
                    "rank": rank,
                    "row_index": rank if rank < 4 else None,
                    "zero_loss_padding": rank >= 4,
                    "local_active_tokens": [2, 1, 3, 2, 0, 0, 0, 0][rank],
                    "gradient_error": 0.0,
                    "update_error": 0.0,
                }
                for rank in range(8)
            ],
        }
        executor.validate_gate_b_rehearsal_result(result)
        result["ranks"][7]["row_index"] = 3
        with self.assertRaisesRegex(RuntimeError, "row/padding schedule"):
            executor.validate_gate_b_rehearsal_result(result)

    def test_gate_b_rejects_nonzero_model_or_optimizer_activity(self):
        result = {
            "status": "R3_PROTOCOL197_8RANK_GLOBAL_BATCH4_GLOO_REHEARSAL_PASS",
            "backend": "gloo",
            "cuda_initialized": False,
            "world_size": 8,
            "effective_global_batch": 4,
            "active_rows": 4,
            "zero_loss_rows": 4,
            "total_active_tokens": 8,
            "maximum_gradient_error": 0.0,
            "maximum_update_error": 0.0,
            "target_model_loads": 0,
            "target_model_forwards": 0,
            "generation_requests": 0,
            "target_optimizer_updates": 0,
            "endpoint_trajectories": 0,
            "ranks": [
                {"rank": i, "row_index": i if i < 4 else None,
                 "zero_loss_padding": i >= 4,
                 "local_active_tokens": [2, 1, 3, 2, 0, 0, 0, 0][i],
                 "gradient_error": 0.0, "update_error": 0.0}
                for i in range(8)
            ],
        }
        result["target_optimizer_updates"] = 1
        with self.assertRaisesRegex(RuntimeError, "target_optimizer_updates"):
            executor.validate_gate_b_rehearsal_result(result)

    def test_gate_c_requires_meta_only_qwen3_wrap_and_every_zero_counter(self):
        sources = {name: f"{index:064x}" for index, name in enumerate(executor.SOURCE_PATHS)}
        result = {
            "status": "R3_PROTOCOL197_QWEN3_META_WRAP_TREE_AUDIT_PASS",
            "source_sha256": {
                "audit_script": sources["meta_wrap_audit"],
                "fsdp_wrap_policy": sources["fsdp_wrap_policy"],
            },
            "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
            "checkpoint_weights_read": False,
            "cuda_initialized": False,
            "all_parameters_meta": True,
            "selected_wrap_class_counts": {"Qwen3Attention": 36, "Qwen3MLP": 36},
            "counters": {
                "weight_loads": 0, "model_forwards": 0, "generation_requests": 0,
                "optimizer_construction": 0, "optimizer_updates": 0,
                "endpoint_trajectories": 0, "critic_calls": 0, "teacher_forwards": 0,
            },
        }
        executor.validate_gate_c_meta_audit_result(result, sources)
        result["counters"]["weight_loads"] = 1
        with self.assertRaisesRegex(RuntimeError, "forbidden model/runtime activity"):
            executor.validate_gate_c_meta_audit_result(result, sources)

    def test_gate_b_c_seals_must_match_raw_output_commit_runtime_command_and_host(self):
        sources = {name: f"{index:064x}" for index, name in enumerate(executor.SOURCE_PATHS)}
        runtime = {"python_executable": "/pinned/python", "packages": {"torch": "2.7.0"}}
        source_commit = "a" * 40
        raw_b = {
            "status": "R3_PROTOCOL197_8RANK_GLOBAL_BATCH4_GLOO_REHEARSAL_PASS",
            "backend": "gloo", "cuda_initialized": False, "world_size": 8,
            "effective_global_batch": 4, "active_rows": 4, "zero_loss_rows": 4,
            "total_active_tokens": 8, "maximum_gradient_error": 0.0,
            "maximum_update_error": 0.0, "target_model_loads": 0,
            "target_model_forwards": 0, "generation_requests": 0,
            "target_optimizer_updates": 0, "endpoint_trajectories": 0,
            "ranks": [
                {"rank": i, "row_index": i if i < 4 else None,
                 "zero_loss_padding": i >= 4,
                 "local_active_tokens": [2, 1, 3, 2, 0, 0, 0, 0][i],
                 "gradient_error": 0.0, "update_error": 0.0}
                for i in range(8)
            ],
        }
        raw_c = {
            "status": "R3_PROTOCOL197_QWEN3_META_WRAP_TREE_AUDIT_PASS",
            "source_sha256": {
                "audit_script": sources["meta_wrap_audit"],
                "fsdp_wrap_policy": sources["fsdp_wrap_policy"],
            },
            "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
            "checkpoint_weights_read": False, "cuda_initialized": False,
            "all_parameters_meta": True,
            "selected_wrap_class_counts": {"Qwen3Attention": 36, "Qwen3MLP": 36},
            "counters": {
                "weight_loads": 0, "model_forwards": 0, "generation_requests": 0,
                "optimizer_construction": 0, "optimizer_updates": 0,
                "endpoint_trajectories": 0, "critic_calls": 0, "teacher_forwards": 0,
            },
        }
        gate_b = {
            **raw_b,
            "source_commit": source_commit, "host": executor.EXPECTED_HOST,
            "runtime_identity": runtime, "command": executor.gate_b_command(),
            "environment_contract": {"CUDA_VISIBLE_DEVICES": ""},
            "execution": {
                key: raw_b[key] for key in (
                    "backend", "world_size", "cuda_initialized", "effective_global_batch",
                    "active_rows", "zero_loss_rows", "total_active_tokens",
                )
            },
            "counters": {
                "target_model_loads": 0, "target_model_forwards": 0,
                "generation_requests": 0, "target_optimizer_updates": 0,
                "endpoint_trajectories": 0,
            },
        }
        gate_c = {
            **raw_c,
            "source_commit": source_commit, "host": executor.EXPECTED_HOST,
            "runtime_identity": runtime, "command": executor.gate_c_command(),
            "environment_contract": {"CUDA_VISIBLE_DEVICES": ""},
        }
        executor.verify_gate_b_c_execution_records(
            gate_b, raw_b, gate_c, raw_c,
            source_commit=source_commit, runtime_identity=runtime,
        )
        gate_b["execution"]["world_size"] = 4
        with self.assertRaisesRegex(RuntimeError, "differ from their exact raw"):
            executor.verify_gate_b_c_execution_records(
                gate_b, raw_b, gate_c, raw_c,
                source_commit=source_commit, runtime_identity=runtime,
            )

    def test_gate_commands_are_pinned_and_gate_environment_hides_cuda(self):
        self.assertEqual(
            executor.gate_b_command(),
            [
                executor.PYTHON, "-m", "torch.distributed.run", "--standalone", "--nnodes=1",
                "--nproc_per_node=8",
                str(executor.REPO_ROOT / executor.SOURCE_PATHS["rehearsal"]),
            ],
        )
        self.assertEqual(
            executor.gate_c_command(),
            [executor.PYTHON, str(executor.REPO_ROOT / executor.SOURCE_PATHS["meta_wrap_audit"])],
        )
        child_env, contract = executor._gate_command_environment()
        self.assertEqual(child_env["CUDA_VISIBLE_DEVICES"], "")
        self.assertEqual(contract["CUDA_VISIBLE_DEVICES"], "")
        self.assertEqual(contract["PYTHONPATH"], child_env["PYTHONPATH"])

    def test_supervisor_selftest_acceptance_ack_loss_uses_its_actual_duplicate_field(self):
        cases = [
            {"case": name, "duplicate_dispatch_rejected": True, "one_execution_only": True}
            for name in ("success", "nonzero", "disconnect_reconnect")
        ]
        cases.append({
            "case": "accepted_then_ack_lost",
            "ack_loss_after_server_acceptance": True,
            "duplicate_rejected_before_tmux": True,
            "tmux_new_session_invocations": 1,
            "one_execution_only": True,
        })
        record = {
            "status": "R3_PROTOCOL197_TMUX_SUPERVISOR_SELFTEST_PASS",
            "cases": cases,
            "training_or_model_activity": 0,
        }
        self.assertEqual(executor.validate_supervisor_selftest_result(record), cases)
        bad = json.loads(json.dumps(record))
        bad["cases"][3]["duplicate_rejected_before_tmux"] = False
        with self.assertRaisesRegex(RuntimeError, "pre-tmux duplicate rejection"):
            executor.validate_supervisor_selftest_result(bad)

    def test_exactly_eight_pass_records_and_six_gib_floor(self):
        bindings = {name: "a" * 64 for name in executor.SOURCE_PATHS}
        model_files_sha256 = "c" * 64
        summary = executor.validate_gate_e_rank_records(
            [valid_rank(rank) for rank in range(8)], bindings, model_files_sha256
        )
        self.assertEqual(summary["rank_count"], 8)
        self.assertEqual(summary["minimum_device_free_after_wrap_bytes"], 8 * 1024**3)
        self.assertEqual(summary["model_weight_loads"], 8)
        self.assertEqual(summary["model_forwards"], 0)
        self.assertEqual(summary["optimizer_updates"], 0)

    def test_missing_or_duplicate_rank_is_rejected(self):
        bindings = {name: "a" * 64 for name in executor.SOURCE_PATHS}
        model_files_sha256 = "c" * 64
        rows = [valid_rank(rank) for rank in range(8)]
        with self.assertRaisesRegex(RuntimeError, "exactly eight"):
            executor.validate_gate_e_rank_records(rows[:7], bindings, model_files_sha256)
        rows[-1] = valid_rank(6)
        with self.assertRaisesRegex(RuntimeError, "rank set mismatch"):
            executor.validate_gate_e_rank_records(rows, bindings, model_files_sha256)

    def test_less_than_six_gib_free_on_any_rank_is_rejected(self):
        bindings = {name: "a" * 64 for name in executor.SOURCE_PATHS}
        model_files_sha256 = "c" * 64
        rows = [valid_rank(rank) for rank in range(8)]
        rows[3]["device_free_after_wrap_bytes"] = 6 * 1024**3 - 1
        with self.assertRaisesRegex(RuntimeError, "rank 3"):
            executor.validate_gate_e_rank_records(rows, bindings, model_files_sha256)

    def test_any_forward_optimizer_or_evaluation_activity_is_rejected(self):
        bindings = {name: "a" * 64 for name in executor.SOURCE_PATHS}
        model_files_sha256 = "c" * 64
        for field, value in (("model_forwards", 1), ("optimizer_updates", 1), ("tokenizer_loads", 1)):
            with self.subTest(field=field):
                rows = [valid_rank(rank) for rank in range(8)]
                rows[0][field] = value
                with self.assertRaisesRegex(RuntimeError, "rank 0"):
                    executor.validate_gate_e_rank_records(rows, bindings, model_files_sha256)

    def test_rank_source_binding_mismatch_is_rejected(self):
        bindings = {name: "a" * 64 for name in executor.SOURCE_PATHS}
        model_files_sha256 = "c" * 64
        rows = [valid_rank(rank) for rank in range(8)]
        rows[4]["source_bindings"] = dict(bindings, trainer="b" * 64)
        with self.assertRaisesRegex(RuntimeError, "rank 4"):
            executor.validate_gate_e_rank_records(rows, bindings, model_files_sha256)

    def test_rank_model_inventory_mismatch_is_rejected(self):
        bindings = {name: "a" * 64 for name in executor.SOURCE_PATHS}
        model_files_sha256 = "c" * 64
        rows = [valid_rank(rank) for rank in range(8)]
        rows[6]["model_files_verified_sha256"] = "d" * 64
        with self.assertRaisesRegex(RuntimeError, "rank 6"):
            executor.validate_gate_e_rank_records(rows, bindings, model_files_sha256)

    def test_load_only_gate_and_training_call_same_shared_helper(self):
        for function in (executor.gate_e_load_only_child, trainer.train):
            tree = ast.parse(inspect.getsource(function))
            called = {
                node.func.id
                for node in ast.walk(tree)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            }
            self.assertIn("load_and_wrap_qwen3_for_protocol196", called)


if __name__ == "__main__":
    unittest.main()
