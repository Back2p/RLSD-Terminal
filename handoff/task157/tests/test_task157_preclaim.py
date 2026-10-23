from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for _path in (ROOT, ROOT / "src"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from handoff.task150.runtime.task150_producer_capture import validate_capture
from handoff.task152.runtime.task152_docker_adapter import (
    FROZEN_TREE_SHA256, IMAGE_ID, TASK_ID, Task152DockerAdapter, Task152DockerError,
    TASK157_FIXED_ACTION, _verify_result_from_reward_bridge,
)
from handoff.task152.runtime.task152_reward_bridge import (
    canonical_bridge_bytes, reconcile_reward_bridge_files, sha256_bytes,
)
from handoff.task153.runtime.task153_execution_receipt import canonical_bytes
from handoff.task155.runtime import task155_canary_runner as production_loop
from handoff.task154.tests import test_task154_reward_bridge as bridge_fixtures
from handoff.task157.runtime import task157_canary_runner as runner
from handoff.task157.runtime.task157_execution_contract import (
    AUTHORIZATION_SCHEMA, AUTHORIZATION_SCOPE, AUTHORIZATION_SOURCE,
    RECEIPT_SCHEMA, RUN_ID, TASK_ID as CONTRACT_TASK_ID, ORDERED_INDEX,
    Task157ContractError, assert_execution_identity_binding, seal_task157_receipt,
    validate_task157_receipt,
)
from handoff.task157.runtime.task157_docker_adapter import Task157DockerAdapter
from terminal_rlsd.termigen_env import StepResult


def _sha(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _authorization(commit: str) -> dict:
    return {
        "schema": AUTHORIZATION_SCHEMA,
        "status": "APPROVED",
        "run_id": RUN_ID,
        "execution_commit": commit,
        "authorization_id": "fixture-only-not-a-real-grant",
        "approval_artifact_sha256": _sha("synthetic authorization artifact"),
        "source": AUTHORIZATION_SOURCE,
        "approved_by": "SYNTHETIC_TEST_FIXTURE_ONLY",
        "scope": AUTHORIZATION_SCOPE,
        "max_runs": 1,
        "claim_allowed": False,
        "model_loading_allowed": False,
        "gpu_allowed": False,
        "reference_allowed": False,
        "task151_slots_allowed": False,
    }


class _Task157SyntheticInferenceClient:
    def __init__(self) -> None:
        self.requests = 0
        self.responses = iter((f"<command>{TASK157_FIXED_ACTION}</command>", "<action>done</action>"))

    async def generate(self, _engine_input):
        self.requests += 1
        return {
            "responses": [next(self.responses)], "stop_reasons": ["stop"],
            "engine_stop_details": [{}], "generated_token_counts": [8],
        }


class _Task157SyntheticAdapter:
    """Synthetic adapter fixture; it never calls Docker or the frozen Verifier."""

    def __init__(self, *, root: Path, evidence_root: Path):
        self.root = root
        self.evidence_root = evidence_root
        self.episode_id = "task157-synthetic-episode"
        self.agent_timeout_s = 3.0
        self.verifier_timeout_s = 5.0
        self.active = False
        self.calls: list[str] = []

    def reset(self):
        self.active = True
        return self.episode_id

    def step(self, command: str, timeout_s=None):
        del timeout_s
        if command != TASK157_FIXED_ACTION:
            raise AssertionError("synthetic fixture received an unexpected action")
        self.calls.append(command)
        return StepResult(
            turn_index=0, command=command, stdout="fixture action stdout",
            stderr="", returncode=0, timed_out=False,
            observation="fixture action stdout\nreturncode=0",
            started_at=1.0, finished_at=1.1, duration_s=0.1,
        )

    def verify(self, timeout_s=None):
        del timeout_s
        bridge, evidence = bridge_fixtures._bridge("pristine")
        self.evidence_root.mkdir(parents=True, exist_ok=True)
        paths = {
            "adapter_result_raw": self.evidence_root / "verifier_adapter_result.json",
            "reward_file_raw": self.root / "docker_logs/verifier/reward.txt",
            "junit_raw": self.evidence_root / "verifier.junit.xml",
            "stdout_raw": self.evidence_root / "verifier.stdout.txt",
            "stderr_raw": self.evidence_root / "verifier.stderr.txt",
            "pytest_returncode_raw": self.evidence_root / "pytest.returncode.txt",
        }
        for key, path in paths.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(evidence[key])
        bridge_raw = canonical_bridge_bytes(
            bridge,
            expected_test_sha256=bridge_fixtures.SYNTHETIC_TEST_SHA256,
            expected_case_id_sha256=bridge_fixtures.SYNTHETIC_CASE_IDS,
            expected_count=4,
        )
        (self.evidence_root / "verifier_reward_bridge.json").write_bytes(bridge_raw)
        reconciled = reconcile_reward_bridge_files(
            json.loads(bridge_raw.decode("utf-8")),
            adapter_result_raw=evidence["adapter_result_raw"],
            reward_file_raw=evidence["reward_file_raw"], junit_raw=evidence["junit_raw"],
            stdout_raw=evidence["stdout_raw"], stderr_raw=evidence["stderr_raw"],
            pytest_returncode_raw=evidence["pytest_returncode_raw"],
            expected_test_sha256=bridge_fixtures.SYNTHETIC_TEST_SHA256,
            expected_case_id_sha256=bridge_fixtures.SYNTHETIC_CASE_IDS,
            expected_count=4,
        )
        self.bridge = reconciled
        self.bridge_raw = bridge_raw
        self.evidence = evidence
        return _verify_result_from_reward_bridge(
            reconciled, command="SYNTHETIC_VERIFIER_FIXTURE", stdout="fixture only",
            stderr="", returncode=0, timed_out=False,
            reward_path=str(paths["reward_file_raw"]), observation="fixture verifier result",
            started_at=2.0, finished_at=2.1,
        )

    def close(self):
        self.active = False


def _receipt_for_synthetic(*, commit: str, extras: dict, capture_check: dict,
                           manifest: dict, capture_root: Path,
                           adapter: _Task157SyntheticAdapter,
                           receipt_path: Path) -> tuple[dict, bytes]:
    identity = extras["extra_info"]["task150_capture_identity"]
    authorization = _authorization(commit)
    auth_raw = canonical_bytes(authorization) + b"\n"
    binding = {
        "stage0a_source_commit": extras["extra_info"]["source_commit"],
        "actual_checkout_sha": commit,
        "authorization_execution_commit": authorization["execution_commit"],
        "receipt_execution_commit": commit,
    }
    event_raw = (capture_root / "events.jsonl").read_bytes()
    bridge = adapter.bridge
    evidence = adapter.evidence
    bridge_sha = sha256_bytes(adapter.bridge_raw)
    identity_sha = sha256_bytes(canonical_bytes(identity))
    capture = {
        "status": capture_check["status"],
        "signing_status": capture_check["signing_status"],
        "signatures_present": False,
        "observed_receipt_issued": False,
        "identity_sha256": identity_sha,
        "manifest_sha256": capture_check["manifest_sha256"],
        "event_log_sha256": sha256_bytes(event_raw),
        "event_chain_tip_sha256": manifest["event_chain_tip_sha256"],
        "request_count": manifest["request_count"],
        "tool_action_count": manifest["tool_action_count"],
        "observation_count": manifest["observation_count"],
        "event_count": manifest["event_count"],
    }
    verifier = {
        "status": bridge["status"], "phase": bridge["phase"],
        "reward": bridge["normalized_reward"], "raw_reward": bridge["raw_reward"],
        "pytest_returncode": bridge["pytest_returncode"], "test_count": bridge["test_count"],
        "passed": bridge["passed"], "failed": bridge["failed"],
        "errors": bridge["errors"], "skipped": bridge["skipped"],
        "junit_sha256": sha256_bytes(evidence["junit_raw"]),
        "stdout_sha256": sha256_bytes(evidence["stdout_raw"]),
        "stderr_sha256": sha256_bytes(evidence["stderr_raw"]),
        "adapter_result_sha256": sha256_bytes(evidence["adapter_result_raw"]),
        "reward_file_sha256": sha256_bytes(evidence["reward_file_raw"]),
        "reward_bridge_sha256": bridge_sha,
    }
    artifacts = {
        "capture_manifest_sha256": capture["manifest_sha256"],
        "capture_event_log_sha256": capture["event_log_sha256"],
        "verifier_bridge_sha256": bridge_sha,
        "adapter_result_sha256": verifier["adapter_result_sha256"],
        "reward_file_sha256": verifier["reward_file_sha256"],
        "junit_sha256": verifier["junit_sha256"],
        "stdout_sha256": verifier["stdout_sha256"],
        "stderr_sha256": verifier["stderr_sha256"],
    }
    payload = {
        "status": "COMPLETE", "evidence_class": "SYNTHETIC_FIXTURE",
        "run_id": RUN_ID, "execution_commit": commit,
        "authorization": {
            "source": authorization["source"],
            "authorization_record_sha256": sha256_bytes(auth_raw),
            "claim_created": False, "claim_id": None,
            "approved_by": authorization["approved_by"], "scope": authorization["scope"],
        },
        "execution_binding": binding,
        "task": {
            "task_id": CONTRACT_TASK_ID, "ordered_index": ORDERED_INDEX,
            "source_tree_sha256": FROZEN_TREE_SHA256, "image_id": IMAGE_ID,
        },
        "model": {"condition": "M0", "model_loaded": False, "gpu_used": False, "gpu_uuids": []},
        "verifier": verifier, "capture": capture, "artifacts": artifacts,
    }
    receipt = seal_task157_receipt(payload, authorization_record_raw=auth_raw)
    receipt_path.write_bytes(json.dumps(receipt, sort_keys=True, indent=2).encode() + b"\n")
    readback = json.loads(receipt_path.read_text(encoding="utf-8"))
    return validate_task157_receipt(readback, authorization_record_raw=auth_raw), auth_raw


class Task157PreclaimTests(unittest.TestCase):
    def _config(self, root: Path) -> dict:
        return runner._build_docker_config(
            run_root=root / "canary-001", task_source=root / "task-source",
            dependencies=root / "deps", docker_cli="docker-not-called",
        )

    def test_task157_adapter_is_additive_and_namespace_isolated(self):
        config = self._config(Path("/tmp/task157-fixture"))
        adapter = Task157DockerAdapter(config=config)
        self.assertEqual((adapter.owner_namespace, adapter.run_id, adapter.fixed_action),
                         ("task157", RUN_ID, TASK157_FIXED_ACTION))
        legacy_config = dict(config, owner_namespace="task155")
        with self.assertRaises(Task152DockerError):
            Task157DockerAdapter(config=legacy_config)
        bad_action = dict(config, fixed_action="printf 'wrong\\n'")
        with self.assertRaises(Task152DockerError):
            Task157DockerAdapter(config=bad_action)
        for namespace, action in (("task152", "printf 'task152-engineering-canary-ok\\n'"),
                                  ("task153", "printf 'task153-engineering-canary-ok\\n'"),
                                  ("task155", "printf 'task155-engineering-canary-ok\\n'")):
            old = Task152DockerAdapter(config=dict(config, owner_namespace=namespace,
                                                   fixed_action=action,
                                                   require_pytest_environment=namespace != "task152"))
            self.assertEqual(old.owner_namespace, namespace)

    def test_preclaim_init_uses_real_task150_and_creates_no_formal_paths(self):
        with tempfile.TemporaryDirectory(prefix="task157-preclaim-init-") as temp_name:
            root = Path(temp_name)
            run_root = root / "formal" / "canary-001"
            commit = "a" * 40
            extras = runner._build_stage0a_extras(
                execution_commit=commit, task_source=root / "source",
                runtime_root=run_root / "stage0a_runtime",
            )
            result = runner._validate_initialization(
                stage0a_extras=extras, adapter_config=self._config(root),
                expected_execution_commit=commit,
            )
            self.assertEqual(result["status"], "PRECLAIM_INIT_PASS")
            self.assertEqual(len(result["capture_identity_fields"]), 11)
            self.assertNotIn("execution_commit", extras["extra_info"]["task150_capture_identity"])
            self.assertFalse(run_root.parent.exists())

    def test_four_way_commit_binding_and_each_mismatch_rejected_without_side_effects(self):
        commit = "b" * 40
        extras = runner._build_stage0a_extras(
            execution_commit=commit, task_source=Path("/tmp/source"),
            runtime_root=Path("/tmp/runtime"),
        )
        auth = _authorization(commit)
        receipt = {"run_id": RUN_ID, "execution_commit": commit}
        self.assertEqual(set(assert_execution_identity_binding(
            stage0a_extras=extras, checkout_sha=commit,
            authorization_record_value=auth, receipt=receipt,
        ).values()), {commit})
        with tempfile.TemporaryDirectory(prefix="task157-preconsume-gate-") as temp_name:
            root = Path(temp_name).resolve()
            formal_root = root / "formal" / "canary-001"
            marker = root / "formal" / "TASK157_CPU_CANARY_CONSUMED.json"
            gate = runner.validate_preconsume_identity_gate(
                stage0a_extras=extras, checkout_sha=commit,
                authorization_record_value=auth, planned_receipt=receipt,
                run_root=formal_root, marker_path=marker,
            )
            self.assertEqual(gate["status"], "PRECLAIM_IDENTITY_PASS")
            self.assertFalse(formal_root.parent.exists())
            self.assertFalse(marker.exists())
        preparation_only = copy.deepcopy(auth)
        preparation_only["status"] = "PREPARATION_ONLY"
        with tempfile.TemporaryDirectory(prefix="task157-no-approval-") as temp_name:
            root = Path(temp_name).resolve()
            with self.assertRaises(runner.Task157PreclaimError):
                runner.validate_preconsume_identity_gate(
                    stage0a_extras=extras, checkout_sha=commit,
                    authorization_record_value=preparation_only, planned_receipt=receipt,
                    run_root=root / "canary-001", marker_path=root / "TASK157_CPU_CANARY_CONSUMED.json",
                )
            self.assertEqual(list(root.iterdir()), [])
        for field in ("source_commit", "checkout", "authorization", "receipt"):
            bad_extras = copy.deepcopy(extras)
            bad_auth = copy.deepcopy(auth)
            bad_receipt = copy.deepcopy(receipt)
            bad_checkout = commit
            if field == "source_commit":
                bad_extras["extra_info"]["source_commit"] = "c" * 40
            elif field == "checkout":
                bad_checkout = "c" * 40
            elif field == "authorization":
                bad_auth["execution_commit"] = "c" * 40
            else:
                bad_receipt["execution_commit"] = "c" * 40
            with tempfile.TemporaryDirectory(prefix="task157-injected-mismatch-") as temp_name:
                root = Path(temp_name).resolve()
                formal_root = root / "formal" / "canary-001"
                marker = root / "formal" / "TASK157_CPU_CANARY_CONSUMED.json"
                with self.subTest(mismatch=field), self.assertRaises(runner.Task157PreclaimError):
                    runner.validate_preconsume_identity_gate(
                        stage0a_extras=bad_extras, checkout_sha=bad_checkout,
                        authorization_record_value=bad_auth, planned_receipt=bad_receipt,
                        run_root=formal_root, marker_path=marker,
                    )
                self.assertFalse(formal_root.parent.exists())
                self.assertFalse(marker.exists())

    def test_synthetic_production_stage0a_capture_bridge_and_receipt_closeout(self):
        with tempfile.TemporaryDirectory(prefix="task157-stage0a-e2e-") as temp_name:
            root = Path(temp_name)
            run_root = root / "synthetic-run"
            runtime_root = run_root / "stage0a_runtime"
            runtime_root.mkdir(parents=True)
            evidence_root = run_root / "docker_evidence"
            commit = "d" * 40
            extras = runner._build_stage0a_extras(
                execution_commit=commit, task_source=root / "source", runtime_root=runtime_root,
            )
            adapters: list[_Task157SyntheticAdapter] = []

            def factory(**_kwargs):
                adapter = _Task157SyntheticAdapter(root=run_root, evidence_root=evidence_root)
                adapters.append(adapter)
                return adapter

            result, _generator = asyncio.run(production_loop._run_production_stage0a(
                stage0a_extras=extras,
                inference_client=_Task157SyntheticInferenceClient(),
                adapter_factory=factory,
            ))
            self.assertEqual(len(adapters), 1)
            adapter = adapters[0]
            self.assertEqual(adapter.calls, [TASK157_FIXED_ACTION])
            self.assertEqual(result["reward"], 0.0)
            self.assertEqual(len(result["turns"]), 2)
            self.assertFalse(adapter.active)

            identity = extras["extra_info"]["task150_capture_identity"]
            capture_root = runtime_root / "task150_capture"
            capture_check = validate_capture(capture_root, identity)
            manifest = json.loads((capture_root / "capture_manifest.json").read_text())
            receipt_path = root / "synthetic-receipt.json"
            checked, auth_raw = _receipt_for_synthetic(
                commit=commit, extras=extras, capture_check=capture_check,
                manifest=manifest, capture_root=capture_root, adapter=adapter,
                receipt_path=receipt_path,
            )
            binding = assert_execution_identity_binding(
                stage0a_extras=extras, checkout_sha=commit,
                authorization_record_value=json.loads(auth_raw), receipt=checked,
            )
            self.assertEqual(set(binding.values()), {commit})
            self.assertEqual(checked["evidence_class"], "SYNTHETIC_FIXTURE")
            self.assertEqual(checked["verifier"]["reward"], 0)
            self.assertEqual(checked["capture"]["status"], "UNSIGNED_CAPTURE_VALID")
            self.assertTrue(receipt_path.is_file())
            self.assertFalse((root / "formal" / runner.TASK157_RUN_STARTED).exists())
            self.assertFalse((root / "formal" / "TASK157_CPU_CANARY_CONSUMED.json").exists())

    def test_receipt_rejects_identity_and_hash_tampering(self):
        with tempfile.TemporaryDirectory(prefix="task157-receipt-negative-") as temp_name:
            root = Path(temp_name)
            runtime_root = root / "stage0a_runtime"
            runtime_root.mkdir()
            run_root = root / "run"
            extras = runner._build_stage0a_extras(
                execution_commit="e" * 40, task_source=root / "source", runtime_root=runtime_root,
            )
            adapters: list[_Task157SyntheticAdapter] = []
            evidence_root = run_root / "docker_evidence"
            def factory(**_kwargs):
                value = _Task157SyntheticAdapter(root=run_root, evidence_root=evidence_root)
                adapters.append(value)
                return value
            asyncio.run(production_loop._run_production_stage0a(
                stage0a_extras=extras, inference_client=_Task157SyntheticInferenceClient(),
                adapter_factory=factory,
            ))
            capture_check = validate_capture(runtime_root / "task150_capture",
                                              extras["extra_info"]["task150_capture_identity"])
            manifest = json.loads((runtime_root / "task150_capture/capture_manifest.json").read_text())
            receipt, auth_raw = _receipt_for_synthetic(
                commit="e" * 40, extras=extras, capture_check=capture_check,
                manifest=manifest, capture_root=runtime_root / "task150_capture",
                adapter=adapters[0], receipt_path=root / "receipt.json",
            )
            mutations = (
                ("source_commit", lambda r: r["execution_binding"].__setitem__("stage0a_source_commit", "f" * 40)),
                ("checkout_sha", lambda r: r["execution_binding"].__setitem__("actual_checkout_sha", "f" * 40)),
                ("authorization_commit", lambda r: r["execution_binding"].__setitem__("authorization_execution_commit", "f" * 40)),
                ("receipt_commit", lambda r: r["execution_binding"].__setitem__("receipt_execution_commit", "f" * 40)),
                ("event_hash", lambda r: r["capture"].__setitem__("event_log_sha256", _sha("tampered"))),
            )
            for label, mutate in mutations:
                value = copy.deepcopy(receipt)
                mutate(value)
                value.pop("receipt_integrity_sha256")
                with self.subTest(mismatch=label), self.assertRaises(Task157ContractError):
                    seal_task157_receipt(value, authorization_record_raw=auth_raw)
            unauthenticated_claim = copy.deepcopy(receipt)
            unauthenticated_claim["evidence_class"] = "OBSERVED_AUTHENTICATED"
            unauthenticated_claim.pop("receipt_integrity_sha256")
            with self.assertRaises(Task157ContractError):
                seal_task157_receipt(unauthenticated_claim, authorization_record_raw=auth_raw)


if __name__ == "__main__":
    unittest.main()
