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
import r3_protocol194_executor as executor
import r3_sft_job_supervisor_protocol194 as supervisor
import r3_train_sft_protocol194 as trainer
sys.path.remove(str(SCRIPTS))


def valid_rank(rank: int) -> dict:
    return {
        "status": "R3_PROTOCOL194_GATE_E_RANK_LOAD_AND_WRAP_PASS",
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


class Protocol194GateETests(unittest.TestCase):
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
        with tempfile.TemporaryDirectory(prefix="r3_protocol194_dispatch_chain_") as temp:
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

            job_id = supervisor.GATE_E_JOB_ID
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
            claim = {
                "status": supervisor.GATE_E_DISPATCH_CLAIM_STATUS,
                "protocol": supervisor.GATE_E_PROTOCOL,
                "stage": supervisor.GATE_E_STAGE,
                "job_id": job_id,
                "session_name": supervisor.GATE_E_SESSION_NAME,
                "argv": [sys.executable, "-c", child_code, str(marker)],
                "cwd": str(root),
                "environment": child_env,
                "environment_sha256": supervisor.canonical_sha(child_env),
                "stdout_stderr_log": str(log_path),
                "supervisor_sha256": supervisor.sha256_file(Path(supervisor.__file__).resolve()),
                "dispatch_result_path": str(dispatch_path),
                "retry_permitted": False,
                "resume_permitted": False,
            }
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
        with tempfile.TemporaryDirectory(prefix="r3_protocol194_pre_torch_cli_") as temp:
            root = Path(temp)
            qualification_path = root / "source-qualification.json"
            qualification_path.write_bytes(b"model-free qualification fixture\n")
            with mock.patch.object(executor, "GATE_E_ROOT", root), mock.patch.object(
                executor, "SOURCE_QUALIFICATION", qualification_path
            ):
                source_sha = executor.sha_file(qualification_path)
                env = executor.gate_e_environment(source_sha)
                claim_path = root / f"{executor.JOB_GATE_E}.claim.json"
                submission_path = root / f"{executor.JOB_GATE_E}.tmux_submission_attempted.json"
                attestation_path = root / f"{executor.JOB_GATE_E}.claim_attestation.json"
                claim = {
                    "status": executor.GATE_E_CLAIM_STATUS,
                    "protocol": "Protocol194",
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
                import r3_protocol194_executor as executor
                executor.GATE_E_ROOT = Path(sys.argv[2])
                executor.SOURCE_QUALIFICATION = Path(sys.argv[3])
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
        self.assertEqual(argv[-1], executor.GATE_E_CHILD_MODE)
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

    def test_gate_d_summary_requires_success_and_reads_exact_test_count(self):
        self.assertEqual(executor.parse_unittest_summary("Ran 30 tests in 0.1s\n\nOK\n", 0), 30)
        with self.assertRaisesRegex(RuntimeError, "clean PASS"):
            executor.parse_unittest_summary("Ran 30 tests in 0.1s\n\nFAILED (failures=1)\n", 1)
        with self.assertRaisesRegex(RuntimeError, "clean PASS"):
            executor.parse_unittest_summary("tests done but no summary", 0)

    def test_source_qualification_identity_binds_frozen_base_commit(self):
        identity = executor.source_qualification_identity_fields(
            "a" * 40, "research/r3-text-reconstructed-prep"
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

    def test_source_path_inventory_matches_trainer_hash_inventory(self):
        self.assertEqual(set(executor.SOURCE_PATHS), set(trainer.execution_source_hashes()))
        self.assertEqual(executor.SOURCE_PATHS["gate_e_tests"], "tests/test_r3_protocol194_gate_e.py")
        self.assertIn("scripts/r3_protocol194_executor.py", executor.GATE_D_COMPILE_PATHS)
        self.assertIn("tests/test_r3_protocol194_gate_e.py", executor.GATE_D_COMPILE_PATHS)

    def test_gate_b_and_c_must_bind_the_exact_executed_sources(self):
        sources = {name: f"{index:064x}" for index, name in enumerate(executor.SOURCE_PATHS)}
        gate_b = {
            "source_sha256": {
                "scripts/r3_protocol194_batch_padding_rehearsal.py": sources["rehearsal"],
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
            self.assertIn("load_and_wrap_qwen3_for_protocol194", called)


if __name__ == "__main__":
    unittest.main()
