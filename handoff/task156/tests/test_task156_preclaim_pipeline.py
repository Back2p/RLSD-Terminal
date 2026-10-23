from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for _path in (ROOT, ROOT / "src"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from handoff.task150.runtime.task150_producer_capture import (
    Task150CaptureError,
    Task150ProducerCapture,
    validate_capture,
)
from handoff.task152.runtime.task152_docker_adapter import (
    IMAGE_ID,
    FROZEN_TREE_SHA256,
    Task152DockerError,
    _verify_result_from_reward_bridge,
)
from handoff.task152.runtime.task152_reward_bridge import (
    RewardBridgeError,
    canonical_bridge_bytes,
    reconcile_reward_bridge_files,
    sha256_bytes,
    validate_reward_projection,
)
from handoff.task153.runtime.task153_execution_receipt import canonical_bytes
from handoff.task155.runtime import task155_canary_runner as runner
from handoff.task155.runtime.task155_execution_receipt import (
    authorization_record_bytes,
)
from handoff.task154.tests import test_task154_reward_bridge as frozen_fixtures
from handoff.task156.runtime.task156_history_invariance import snapshot_run
from terminal_rlsd.termigen_env import StepResult, VerifierContractError


def _sha(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


class _SyntheticTerminalAdapter:
    """Synthetic replacement for Docker/verifier only; production TermiGen remains real."""

    def __init__(self, *, root: Path, evidence_root: Path):
        self.root = root
        self.evidence_root = evidence_root
        self.episode_id = "task156-synthetic-episode-001"
        self.agent_timeout_s = 3.0
        self.verifier_timeout_s = 5.0
        self.active = False
        self.calls: list[str] = []
        self.bridge: dict | None = None
        self.bridge_raw: bytes | None = None
        self.evidence: dict[str, bytes] | None = None

    def reset(self):
        self.active = True
        return self.episode_id

    def step(self, command: str, timeout_s=None):
        del timeout_s
        if command != runner.TASK155_FIXED_ACTION:
            raise AssertionError("synthetic adapter received an unexpected action")
        self.calls.append(command)
        return StepResult(
            turn_index=0, command=command, stdout="synthetic action stdout",
            stderr="synthetic action stderr", returncode=0, timed_out=False,
            observation="synthetic action stdout\nreturncode=0",
            started_at=1.0, finished_at=1.1, duration_s=0.1,
        )

    def verify(self, timeout_s=None):
        del timeout_s
        bridge, evidence = frozen_fixtures._bridge("pristine")
        bridge_raw = canonical_bridge_bytes(
            bridge,
            expected_test_sha256=frozen_fixtures.SYNTHETIC_TEST_SHA256,
            expected_case_id_sha256=frozen_fixtures.SYNTHETIC_CASE_IDS,
            expected_count=4,
        )
        paths = {
            "adapter_result_raw": self.evidence_root / "verifier_adapter_result.json",
            "reward_file_raw": self.root / "docker_logs/verifier/reward.txt",
            "junit_raw": self.evidence_root / "verifier.junit.xml",
            "stdout_raw": self.evidence_root / "verifier.stdout.txt",
            "stderr_raw": self.evidence_root / "verifier.stderr.txt",
            "pytest_returncode_raw": self.evidence_root / "pytest.returncode.txt",
        }
        for key, path in paths.items():
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            path.write_bytes(evidence[key])
        bridge_path = self.evidence_root / "verifier_reward_bridge.json"
        bridge_path.write_bytes(bridge_raw)
        reconciled = reconcile_reward_bridge_files(
            json.loads(bridge_raw.decode("utf-8")),
            adapter_result_raw=evidence["adapter_result_raw"],
            reward_file_raw=evidence["reward_file_raw"],
            junit_raw=evidence["junit_raw"], stdout_raw=evidence["stdout_raw"],
            stderr_raw=evidence["stderr_raw"],
            pytest_returncode_raw=evidence["pytest_returncode_raw"],
            expected_test_sha256=frozen_fixtures.SYNTHETIC_TEST_SHA256,
            expected_case_id_sha256=frozen_fixtures.SYNTHETIC_CASE_IDS,
            expected_count=4,
        )
        self.bridge = reconciled
        self.bridge_raw = bridge_raw
        self.evidence = evidence
        return _verify_result_from_reward_bridge(
            reconciled,
            command="SYNTHETIC_FROZEN_VERIFIER_FIXTURE",
            stdout="synthetic frozen fixture classified",
            stderr="", returncode=0, timed_out=False,
            reward_path=str(paths["reward_file_raw"]),
            observation="synthetic verifier observation",
            started_at=2.0, finished_at=2.1,
        )

    def close(self):
        self.active = False


class Task156PreclaimTests(unittest.TestCase):
    def _config(self, root: Path) -> dict:
        return runner._build_docker_config(
            run_root=root / "canary-001", task_source=root / "task-source",
            dependencies=root / "deps", docker_cli="docker-not-invoked",
        )

    def test_capture_identity_uses_exact_task150_eleven_field_contract(self):
        with tempfile.TemporaryDirectory(prefix="task156-identity-") as temp_name:
            root = Path(temp_name)
            commit = "a" * 40
            extras = runner._build_stage0a_extras(
                execution_commit=commit, task_source=root / "task-source",
                runtime_root=root / "canary-001/stage0a_runtime",
            )
            identity = extras["extra_info"]["task150_capture_identity"]
            self.assertEqual(set(identity), {
                "run_id", "condition", "model_tree_sha256", "task_id",
                "source_tree_sha256", "seed", "slot", "environment_image_id",
                "environment_manifest_sha256", "protocol_sha256",
                "environment_registry_sha256",
            })
            self.assertNotIn("execution_commit", identity)
            self.assertEqual(extras["extra_info"]["source_commit"], commit)
            gate = runner._validate_preclaim_initialization(
                stage0a_extras=extras, adapter_config=self._config(root),
                expected_execution_commit=commit,
            )
            self.assertEqual(gate["status"], "PRECLAIM_INIT_PASS")
            self.assertTrue(gate["task150_create_open_readback"])
            self.assertTrue(gate["temporary_capture_removed"])
            self.assertFalse((root / "canary-001").exists())

    def test_history_auditor_only_reads_and_fingerprints_sealed_files(self):
        with tempfile.TemporaryDirectory(prefix="task156-history-fixture-") as temp_name:
            root = Path(temp_name)
            run_root = root / "run"
            run_root.mkdir()
            marker = root / "consumed.json"
            started = run_root / "RUN_STARTED.json"
            failure = run_root / "failure.json"
            receipt = run_root / "success.json"
            marker_value = {"run_id": "task155-canary-001", "preflight_status": "PRECLAIM_PASS"}
            failure_value = {
                "status": "ENGINEERING_CANARY_FAILED / ONE_SHOT_CONSUMED",
                "run_id": "task155-canary-001", "claim_created": False,
                "model_loaded": False, "gpu_used": False,
            }
            marker.write_text(json.dumps(marker_value), encoding="utf-8")
            started.write_text(json.dumps(marker_value), encoding="utf-8")
            failure.write_text(json.dumps(failure_value), encoding="utf-8")
            before = {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                      for path in (marker, started, failure)}
            result = snapshot_run(
                label="task155", run_root=run_root, marker_path=marker,
                expected_failure_status="ENGINEERING_CANARY_FAILED / ONE_SHOT_CONSUMED",
                failure_name="failure.json", receipt_name=receipt.name,
                expected_run_id="task155-canary-001",
            )
            after = {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                     for path in (marker, started, failure)}
            self.assertEqual(result["status"], failure_value["status"])
            self.assertEqual(before, after)
            self.assertFalse(receipt.exists())

    def test_task155_extra_field_bug_blocks_real_preflight_before_any_process_or_marker(self):
        with tempfile.TemporaryDirectory(prefix="task156-injected-preflight-") as temp_name:
            root = Path(temp_name)
            formal_parent = root / "task155-parent"
            run_root = root / "canary-001"
            original = runner._capture_identity

            def injected_old_identity_bug():
                value = original()
                value["execution_commit"] = "b" * 40
                return value

            with mock.patch.object(runner, "TASK155_PARENT", formal_parent), \
                    mock.patch.object(runner, "_capture_identity", side_effect=injected_old_identity_bug), \
                    mock.patch.object(runner.subprocess, "run", side_effect=AssertionError("process started")):
                with self.assertRaises(runner.Task155CanaryError):
                    runner.preflight(
                        expected_commit="c" * 40, run_root=run_root,
                        task_source=root / "task-source", task132_runtime=root / "runtime",
                        dependencies=root / "deps", docker_cli="docker-not-invoked",
                    )
            self.assertFalse(formal_parent.exists())
            self.assertFalse(run_root.exists())

    def test_run_canary_rechecks_exact_objects_before_consumption_boundary(self):
        with tempfile.TemporaryDirectory(prefix="task156-consumption-boundary-") as temp_name:
            root = Path(temp_name)
            formal_parent = root / "task155-parent"
            run_root = root / "canary-001"
            commit = "d" * 40
            extras = runner._build_stage0a_extras(
                execution_commit=commit, task_source=root / "task-source",
                runtime_root=run_root / "stage0a_runtime",
            )
            proof = runner._validate_preclaim_initialization(
                stage0a_extras=extras, adapter_config=self._config(root),
                expected_execution_commit=commit,
            )
            extras["extra_info"]["task150_capture_identity"]["execution_commit"] = commit
            prepared = {
                "status": "PRECLAIM_PASS", "execution_commit": commit,
                "initialization_gate": proof, "_stage0a_extras": extras,
            }
            with mock.patch.object(runner, "TASK155_PARENT", formal_parent), \
                    mock.patch.object(runner, "preflight", return_value=prepared), \
                    mock.patch.object(runner.shared_runner, "_assert_clean_commit"):
                with self.assertRaises(runner.Task155CanaryError):
                    runner.run_canary(
                        expected_commit=commit, run_root=run_root,
                        task_source=root / "task-source", task132_runtime=root / "runtime",
                        dependencies=root / "deps", docker_cli="docker-not-invoked",
                    )
            self.assertFalse((formal_parent / runner.TASK155_MARKER_NAME).exists())
            self.assertFalse((run_root / runner.TASK155_RUN_STARTED_NAME).exists())
            self.assertFalse(run_root.exists())

    def test_preclaim_rejects_missing_invalid_and_wrong_execution_identity(self):
        with tempfile.TemporaryDirectory(prefix="task156-invalid-identity-") as temp_name:
            root = Path(temp_name)
            commit = "e" * 40
            config = self._config(root)
            good = runner._build_stage0a_extras(
                execution_commit=commit, task_source=root / "task-source",
                runtime_root=root / "canary-001/stage0a_runtime",
            )
            for mutation in ("missing", "wrong-commit", "bad-seed"):
                extras = copy.deepcopy(good)
                identity = extras["extra_info"]["task150_capture_identity"]
                if mutation == "missing":
                    del identity["slot"]
                elif mutation == "wrong-commit":
                    extras["extra_info"]["source_commit"] = "f" * 40
                else:
                    identity["seed"] = True
                with self.subTest(mutation=mutation), self.assertRaises(runner.Task155CanaryError):
                    runner._validate_preclaim_initialization(
                        stage0a_extras=extras, adapter_config=config,
                        expected_execution_commit=commit,
                    )


class Task156ProductionPathTests(unittest.TestCase):
    def test_stage0a_termigen_capture_bridge_and_receipt_closeout(self):
        with tempfile.TemporaryDirectory(prefix="task156-production-path-") as temp_name:
            root = Path(temp_name)
            runtime_root = root / "stage0a_runtime"
            runtime_root.mkdir(mode=0o700)
            evidence_root = root / "docker_evidence"
            extras = runner._build_stage0a_extras(
                execution_commit="1" * 40,
                task_source=root / "synthetic-task-source",
                runtime_root=runtime_root,
            )
            config = runner._build_docker_config(
                run_root=root, task_source=root / "synthetic-task-source",
                dependencies=root / "synthetic-deps", docker_cli="never-called",
            )
            gate = runner._validate_preclaim_initialization(
                stage0a_extras=extras, adapter_config=config,
                expected_execution_commit="1" * 40,
            )
            instances: list[_SyntheticTerminalAdapter] = []

            def adapter_factory(**_kwargs):
                adapter = _SyntheticTerminalAdapter(root=root, evidence_root=evidence_root)
                instances.append(adapter)
                return adapter

            result, _generator = asyncio.run(runner._run_production_stage0a(
                stage0a_extras=extras,
                inference_client=runner._Task155SyntheticInferenceClient(),
                adapter_factory=adapter_factory,
            ))
            self.assertEqual(len(instances), 1)
            adapter = instances[0]
            self.assertEqual(adapter.calls, [runner.TASK155_FIXED_ACTION])
            self.assertFalse(adapter.active)
            self.assertEqual(len(result["turns"]), 2)
            self.assertTrue(result["fully_parser_valid"])
            self.assertEqual(result["reward"], 0.0)

            identity = extras["extra_info"]["task150_capture_identity"]
            capture_root = runtime_root / "task150_capture"
            capture_check = validate_capture(capture_root, identity)
            manifest = json.loads((capture_root / "capture_manifest.json").read_text())
            self.assertEqual(manifest["identity"], identity)
            self.assertEqual(manifest["request_count"], 2)
            self.assertEqual(manifest["tool_action_count"], 1)
            self.assertEqual(manifest["observation_count"], 1)
            self.assertEqual(adapter.bridge["raw_reward"], "0")
            self.assertEqual(adapter.bridge["normalized_reward"], 0)

            bridge_raw = adapter.bridge_raw
            self.assertIsNotNone(bridge_raw)
            raw_evidence = adapter.evidence
            reconciled = reconcile_reward_bridge_files(
                json.loads(bridge_raw.decode("utf-8")),
                adapter_result_raw=raw_evidence["adapter_result_raw"],
                reward_file_raw=raw_evidence["reward_file_raw"],
                junit_raw=raw_evidence["junit_raw"],
                stdout_raw=raw_evidence["stdout_raw"],
                stderr_raw=raw_evidence["stderr_raw"],
                pytest_returncode_raw=raw_evidence["pytest_returncode_raw"],
                expected_test_sha256=frozen_fixtures.SYNTHETIC_TEST_SHA256,
                expected_case_id_sha256=frozen_fixtures.SYNTHETIC_CASE_IDS,
                expected_count=4,
            )
            self.assertEqual(reconciled["normalized_reward"], 0)
            reward_bridge_sha = sha256_bytes(bridge_raw)
            event_sha = manifest["event_log_sha256"]
            runtime_hashes = {
                "task155_runner": _sha("Task156 synthetic runner identity"),
                "task150_capture_identity_sha256": sha256_bytes(canonical_bytes(identity)),
            }
            artifacts = {
                "generation_log_sha256": _sha("generation inventory"),
                "action_log_sha256": runner.shared_runner._artifact_inventory_sha256(
                    capture_root / "artifacts/actions"
                ),
                "observation_sha256": runner.shared_runner._artifact_inventory_sha256(
                    capture_root / "artifacts/observations"
                ),
                "runtime_manifest_sha256": sha256_bytes(canonical_bytes(runtime_hashes)),
                "event_log_sha256": event_sha,
                "verifier_reward_bridge_sha256": reward_bridge_sha,
            }
            adapter_facts = SimpleNamespace(
                evidence_path=evidence_root,
                container_facts={},
                cleanup_status="SYNTHETIC_ADAPTER_NO_CONTAINER",
                docker_root_free_before_bytes=0,
                docker_root_free_after_bytes=0,
                snapshot_sha256=_sha("synthetic snapshot placeholder"),
            )
            execution_commit = "2" * 40
            payload = runner._build_task155_receipt_payload(
                execution_commit=execution_commit,
                capture_identity=identity,
                capture_check=capture_check,
                capture_manifest=manifest,
                reward_bridge=reconciled,
                reward_bridge_sha256=reward_bridge_sha,
                runtime_hashes=runtime_hashes,
                adapter=adapter_facts,
                artifact_hashes=artifacts,
                synthetic_adapter=True,
                environment_source="SYNTHETIC_ADAPTER_FIXTURE",
                observation_source="SYNTHETIC_ADAPTER_OUTPUT",
                verifier_source="TASK132_FROZEN_VERIFIER_FIXTURE",
                expected_test_sha256=frozen_fixtures.SYNTHETIC_TEST_SHA256,
                expected_case_id_sha256=frozen_fixtures.SYNTHETIC_CASE_IDS,
                expected_test_count=4,
            )
            authorization_raw = authorization_record_bytes(execution_commit)
            receipt_path = root / "TASK156_SYNTHETIC_RECEIPT.json"
            checked = runner._seal_and_readback_receipt(
                receipt_path=receipt_path,
                payload=payload,
                authorization_raw=authorization_raw,
                capture_identity=identity,
                capture_check=capture_check,
                capture_manifest=manifest,
                reward_bridge=reconciled,
                reward_bridge_sha256=reward_bridge_sha,
            )
            self.assertEqual(checked["evidence_class"], "SYNTHETIC_FIXTURE")
            self.assertEqual(checked["docker"]["cleanup_status"], "SYNTHETIC_ADAPTER_NO_CONTAINER")
            self.assertEqual(checked["verifier"]["raw_reward"], "0")
            self.assertEqual(checked["verifier"]["reward"], 0)
            self.assertEqual(checked["capture"]["manifest_sha256"], capture_check["manifest_sha256"])
            self.assertTrue(receipt_path.is_file())

            identity_mismatch = copy.deepcopy(checked)
            identity_mismatch["runtime"]["task150_capture_identity_sha256"] = _sha("different identity")
            with self.assertRaises(runner.Task155CanaryError):
                runner._assert_capture_receipt_binding(
                    identity_mismatch, capture_identity=identity,
                    capture_check=capture_check, capture_manifest=manifest,
                    reward_bridge=reconciled, reward_bridge_sha256=reward_bridge_sha,
                )
            event_mismatch = copy.deepcopy(checked)
            event_mismatch["capture"]["event_log_sha256"] = _sha("wrong event chain")
            with self.assertRaises(runner.Task155CanaryError):
                runner._assert_capture_receipt_binding(
                    event_mismatch, capture_identity=identity,
                    capture_check=capture_check, capture_manifest=manifest,
                    reward_bridge=reconciled, reward_bridge_sha256=reward_bridge_sha,
                )
            reward_mismatch = copy.deepcopy(checked)
            reward_mismatch["verifier"]["reward"] = 1
            with self.assertRaises(runner.Task155CanaryError):
                runner._assert_capture_receipt_binding(
                    reward_mismatch, capture_identity=identity,
                    capture_check=capture_check, capture_manifest=manifest,
                    reward_bridge=reconciled, reward_bridge_sha256=reward_bridge_sha,
                )

    def test_task153_string_reward_is_normalized_only_at_task154_boundary(self):
        bridge, _evidence = frozen_fixtures._bridge("pristine")
        validate_reward_projection(
            status="VALID_NEGATIVE", raw_reward="0", reward=0, reward_written=True,
        )
        with self.assertRaises(RewardBridgeError):
            validate_reward_projection(
                status="VALID_NEGATIVE", raw_reward="0", reward="0", reward_written=True,
            )
        invalid = dict(bridge)
        invalid["normalized_reward"] = "0"
        with self.assertRaises(VerifierContractError):
            _verify_result_from_reward_bridge(
                invalid, command="fixture", stdout="", stderr="", returncode=0,
                timed_out=False, reward_path="/fixture/reward.txt",
                observation="fixture", started_at=1.0, finished_at=1.1,
            )


if __name__ == "__main__":
    unittest.main()
