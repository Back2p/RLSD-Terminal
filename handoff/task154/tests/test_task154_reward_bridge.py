from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
for _path in (ROOT, ROOT / "src"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from handoff.task132.runtime.task132_verifier_contract import classify_result, sha256_text
from handoff.task150.runtime.task150_producer_capture import (
    Task150ProducerCapture,
    validate_capture,
)
from handoff.task152.runtime.task152_reward_bridge import (
    RewardBridgeError,
    canonical_bridge_bytes,
    normalize_adapter_evidence,
    receipt_verifier_fields,
    reconcile_reward_bridge_files,
    sha256_bytes,
    validate_reward_projection,
)
from handoff.task152.runtime.task152_docker_adapter import _verify_result_from_reward_bridge
from handoff.task153.runtime import task153_canary_runner as task153_runner
from handoff.task153.runtime.task153_execution_receipt import (
    Task153ReceiptError,
    seal_receipt,
    validate_receipt,
)


SYNTHETIC_TEST_SHA256 = hashlib.sha256(b"Task154 synthetic verifier source").hexdigest()
SYNTHETIC_CASE_IDS = tuple(sorted(
    sha256_text(f"task154.synthetic::{name}") for name in ("case_0", "case_1", "case_2", "case_3")
))
SYNTHETIC_NEGATIVE_POLICY: dict[str, str] = {}


def _junit(phase: str) -> bytes:
    root = ET.Element("testsuite", {
        "name": "task154.synthetic", "tests": "4",
        "failures": "4" if phase == "pristine" else "0",
        "errors": "0", "skipped": "0",
    })
    for index in range(4):
        case = ET.SubElement(root, "testcase", {
            "classname": "task154.synthetic", "name": f"case_{index}",
        })
        if phase == "pristine":
            failure = ET.SubElement(case, "failure", {
                "type": "AssertionError", "message": "synthetic assertion failure",
            })
            failure.text = "synthetic-only failure; no task data"
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _evidence(phase: str = "pristine") -> dict[str, bytes]:
    junit_raw = _junit(phase)
    passed = 4 if phase == "reference" else 0
    failed = 4 - passed
    returncode = 0 if phase == "reference" else 1
    summary = f"============================== {passed if passed else failed} {'passed' if passed else 'failed'} in 0.01s ==============================\n"
    stdout_raw = summary.encode("utf-8")
    stderr_raw = b""
    returncode_raw = f"{returncode}\n".encode("ascii")
    classification = classify_result(
        junit_xml=junit_raw.decode("utf-8"), returncode=returncode,
        stdout=stdout_raw.decode("utf-8"), phase=phase,
        expected_case_id_sha256=SYNTHETIC_CASE_IDS,
        negative_absence_allowlist=SYNTHETIC_NEGATIVE_POLICY,
        expected_count=4,
    )
    status = classification["status"]
    reward = classification["reward"]
    adapter = {
        "schema": "TASK132_VERIFIER_ADAPTER_RESULT_V1",
        "mode": "production",
        "phase": phase,
        "case_id": "f592bd63-frozen-verifier",
        "status": status,
        "reason": classification["reason"],
        "test_sha256": SYNTHETIC_TEST_SHA256,
        "python": "3.12.15",
        "distributions": {
            "pytest": "8.4.1", "pluggy": "1.6.0", "iniconfig": "2.3.0",
            "packaging": "25.0", "pygments": "2.19.2",
        },
        "command": [
            "/usr/local/bin/python3", "-S", "-m", "pytest",
            "/tests/test_final_state.py", "-v", "--junitxml=/evidence/verifier.junit.xml",
        ],
        "cwd": "/home/user",
        "pytest_returncode": returncode,
        "junit_present": True,
        "junit_sha256": sha256_bytes(junit_raw),
        "stdout_sha256": sha256_bytes(stdout_raw),
        "stderr_sha256": sha256_bytes(stderr_raw),
        "classification": classification,
        "reward": reward,
        "reward_written": True,
        "pytest_plugin_autoload": False,
        "network_downloads": 0,
        "fault_injection": None,
    }
    adapter_raw = json.dumps(adapter, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"
    return {
        "adapter_result_raw": adapter_raw,
        "reward_file_raw": reward.encode("ascii") + b"\n",
        "junit_raw": junit_raw,
        "stdout_raw": stdout_raw,
        "stderr_raw": stderr_raw,
        "pytest_returncode_raw": returncode_raw,
    }


def _bridge(phase: str = "pristine") -> tuple[dict, dict[str, bytes]]:
    evidence = _evidence(phase)
    return normalize_adapter_evidence(
        **evidence,
        expected_test_sha256=SYNTHETIC_TEST_SHA256,
        expected_case_id_sha256=SYNTHETIC_CASE_IDS,
        negative_absence_allowlist=SYNTHETIC_NEGATIVE_POLICY,
        expected_count=4,
    ), evidence


def _identity() -> dict[str, object]:
    return {
        "run_id": "task153-task154-synthetic-e2e",
        "condition": "M0",
        "model_tree_sha256": hashlib.sha256(b"fixture model identity").hexdigest(),
        "task_id": task153_runner.TASK_ID,
        "source_tree_sha256": task153_runner.FROZEN_TREE_SHA256,
        "seed": 20261023,
        "slot": 0,
        "environment_image_id": task153_runner.IMAGE_ID,
        "environment_manifest_sha256": hashlib.sha256(b"fixture env manifest").hexdigest(),
        "protocol_sha256": task153_runner.TASK151_PROTOCOL_SHA256,
        "environment_registry_sha256": hashlib.sha256(b"fixture env registry").hexdigest(),
    }


def _pytest_environment() -> dict[str, object]:
    distributions = {
        "pytest": "8.4.1", "pluggy": "1.6.0", "iniconfig": "2.3.0",
        "packaging": "25.0", "pygments": "2.19.2",
    }
    return {
        "python": "3.12.15",
        "sys_path": ["/task132-deps", "/usr/local/lib/python3.12"],
        "distributions": distributions,
        "metadata_paths": {
            name: f"/task132-deps/{name}-dist-info/METADATA" for name in distributions
        },
        "pytest_module": "/task132-deps/pytest/__init__.py",
    }


def _synthetic_capture(root: Path, bridge: dict) -> tuple[dict, dict, Path]:
    capture_root = root / "stage0a_runtime" / "task150_capture"
    capture = Task150ProducerCapture.create(capture_root, _identity())
    initial_history = [
        {"role": "system", "content": "synthetic system"},
        {"role": "user", "content": "synthetic task"},
    ]
    capture.record_generation_request(
        "request_0", input_ids=[101, 102], chat_history=initial_history,
        sampling={"temperature": 0.0, "max_tokens": 8}, observation_refs=[],
    )
    capture.record_generation_response("request_0", "<command>printf synthetic</command>")
    observation = "synthetic stdout\nreturncode=0; timed_out=false"
    capture.record_tool_result(
        "action_0", command="printf synthetic", stdout="synthetic stdout", stderr="",
        returncode=0, timed_out=False, observation=observation,
    )
    history_with_observation = [
        *initial_history,
        {"role": "assistant", "content": "<command>printf synthetic</command>"},
        {"role": "user", "content": observation},
    ]
    capture.record_generation_request(
        "request_1", input_ids=[101, 102, 103], chat_history=history_with_observation,
        sampling={"temperature": 0.0, "max_tokens": 8},
        observation_refs=capture.observation_refs(),
    )
    capture.record_generation_response("request_1", "<action>done</action>")
    capture.record_episode("episode-task154-synthetic-001")
    verifier_result = _verify_result_from_reward_bridge(
        bridge,
        command="python3 -S /task132/task132_verifier_adapter.py --mode production --phase pristine",
        stdout="synthetic adapter completed", stderr="", returncode=0,
        timed_out=False, reward_path="/synthetic/reward.txt",
        observation="synthetic verifier completed", started_at=2.0, finished_at=2.1,
    )
    verifier_ref = capture.record_verifier(verifier_result)
    manifest = capture.finalize(
        rollout_id="task154-synthetic-rollout-001",
        reward=float(bridge["normalized_reward"]), verifier_artifact=verifier_ref,
    )
    checked = validate_capture(capture_root, _identity())
    return manifest, checked, capture_root


class Task154RewardBridgeTests(unittest.TestCase):
    def test_exact_frozen_reward_strings_normalize_only_after_classifier_replay(self):
        negative, negative_evidence = _bridge("pristine")
        positive, positive_evidence = _bridge("reference")
        self.assertEqual((negative["status"], negative["raw_reward"], negative["normalized_reward"]),
                         ("VALID_NEGATIVE", "0", 0))
        self.assertEqual((positive["status"], positive["raw_reward"], positive["normalized_reward"]),
                         ("VALID_POSITIVE", "1", 1))
        self.assertEqual(negative["pytest_returncode"], 1)
        self.assertEqual(negative["failed"], 4)
        self.assertEqual(positive["passed"], 4)
        self.assertTrue(negative["adapter_result_sha256"] == sha256_bytes(negative_evidence["adapter_result_raw"]))
        self.assertTrue(positive["reward_file_sha256"] == sha256_bytes(positive_evidence["reward_file_raw"]))

        projected = _verify_result_from_reward_bridge(
            negative, command="synthetic verifier", stdout="wrapper completed", stderr="",
            returncode=0, timed_out=False, reward_path="/synthetic/reward.txt",
            observation="Verifier completed", started_at=1.0, finished_at=1.25,
        )
        self.assertIs(type(projected.reward), float)
        self.assertEqual(projected.reward, 0.0)
        self.assertEqual(projected.reward_text, "0")
        self.assertEqual(projected.returncode, 0)
        self.assertEqual(projected.duration_s, 0.25)

    def test_rejects_noncanonical_or_nonstring_rewards(self):
        invalid_values = ["00", "0.0", "2", "", 0, 1, False, True, None]
        for invalid in invalid_values:
            with self.subTest(invalid=invalid):
                evidence = _evidence("pristine")
                adapter = json.loads(evidence["adapter_result_raw"])
                adapter["reward"] = invalid
                adapter["classification"]["reward"] = invalid
                evidence["adapter_result_raw"] = json.dumps(
                    adapter, sort_keys=True, separators=(",", ":")
                ).encode("utf-8") + b"\n"
                with self.assertRaises(RewardBridgeError):
                    normalize_adapter_evidence(
                        **evidence,
                        expected_test_sha256=SYNTHETIC_TEST_SHA256,
                        expected_case_id_sha256=SYNTHETIC_CASE_IDS,
                        negative_absence_allowlist=SYNTHETIC_NEGATIVE_POLICY,
                    )

    def test_rejects_status_reward_file_and_evidence_hash_disagreement(self):
        evidence = _evidence("pristine")
        evidence["reward_file_raw"] = b"1\n"
        with self.assertRaises(RewardBridgeError):
            normalize_adapter_evidence(
                **evidence, expected_test_sha256=SYNTHETIC_TEST_SHA256,
                expected_case_id_sha256=SYNTHETIC_CASE_IDS,
                negative_absence_allowlist=SYNTHETIC_NEGATIVE_POLICY,
            )

        evidence = _evidence("pristine")
        adapter = json.loads(evidence["adapter_result_raw"])
        adapter["status"] = "VALID_POSITIVE"
        evidence["adapter_result_raw"] = json.dumps(adapter, sort_keys=True).encode() + b"\n"
        with self.assertRaises(RewardBridgeError):
            normalize_adapter_evidence(
                **evidence, expected_test_sha256=SYNTHETIC_TEST_SHA256,
                expected_case_id_sha256=SYNTHETIC_CASE_IDS,
                negative_absence_allowlist=SYNTHETIC_NEGATIVE_POLICY,
            )

        evidence = _evidence("pristine")
        evidence["junit_raw"] += b" "
        with self.assertRaises(RewardBridgeError):
            normalize_adapter_evidence(
                **evidence, expected_test_sha256=SYNTHETIC_TEST_SHA256,
                expected_case_id_sha256=SYNTHETIC_CASE_IDS,
                negative_absence_allowlist=SYNTHETIC_NEGATIVE_POLICY,
            )

    def test_rejects_invalid_pytest_counts_and_bridge_tampering(self):
        evidence = _evidence("pristine")
        evidence["pytest_returncode_raw"] = b"0\n"
        with self.assertRaises(RewardBridgeError):
            normalize_adapter_evidence(
                **evidence, expected_test_sha256=SYNTHETIC_TEST_SHA256,
                expected_case_id_sha256=SYNTHETIC_CASE_IDS,
                negative_absence_allowlist=SYNTHETIC_NEGATIVE_POLICY,
            )

        record, evidence = _bridge("pristine")
        bridge_raw = canonical_bridge_bytes(
            record, expected_test_sha256=SYNTHETIC_TEST_SHA256,
            expected_case_id_sha256=SYNTHETIC_CASE_IDS,
        )
        tampered = json.loads(bridge_raw)
        tampered["normalized_reward"] = 1
        with self.assertRaises(RewardBridgeError):
            reconcile_reward_bridge_files(
                tampered, **evidence,
                expected_test_sha256=SYNTHETIC_TEST_SHA256,
                expected_case_id_sha256=SYNTHETIC_CASE_IDS,
            )

        positive, _ = _bridge("reference")
        positive["phase"] = "pristine"
        from handoff.task152.runtime.task152_reward_bridge import validate_reward_bridge_record
        with self.assertRaises(RewardBridgeError):
            validate_reward_bridge_record(
                positive, expected_test_sha256=SYNTHETIC_TEST_SHA256,
                expected_case_id_sha256=SYNTHETIC_CASE_IDS,
            )

    def test_rejects_non_scored_state_and_boolean_numeric_projection(self):
        for status, raw_reward, reward, written in (
            ("TIMEOUT", None, None, False),
            ("VALID_NEGATIVE", "0", False, True),
            ("VALID_NEGATIVE", "0", 0.0, True),
            ("VALID_POSITIVE", "0", 0, True),
        ):
            with self.subTest(status=status, reward=reward):
                with self.assertRaises(RewardBridgeError):
                    validate_reward_projection(
                        status=status, raw_reward=raw_reward,
                        reward=reward, reward_written=written,
                    )

    def test_synthetic_capture_finalize_and_task153_receipt_roundtrip(self):
        bridge, evidence = _bridge("pristine")
        bridge_raw = canonical_bridge_bytes(
            bridge, expected_test_sha256=SYNTHETIC_TEST_SHA256,
            expected_case_id_sha256=SYNTHETIC_CASE_IDS,
        )
        bridge_sha = sha256_bytes(bridge_raw)

        with tempfile.TemporaryDirectory(prefix="task154-bridge-e2e-") as temporary:
            root = Path(temporary)
            capture_manifest, capture_check, capture_root = _synthetic_capture(root, bridge)
            bridge_file = root / "docker_evidence" / "verifier_reward_bridge.json"
            bridge_file.parent.mkdir()
            bridge_file.write_bytes(bridge_raw)
            rechecked = reconcile_reward_bridge_files(
                json.loads(bridge_file.read_bytes()), **evidence,
                expected_test_sha256=SYNTHETIC_TEST_SHA256,
                expected_case_id_sha256=SYNTHETIC_CASE_IDS,
            )
            self.assertEqual(rechecked, bridge)
            self.assertEqual(capture_check["status"], "UNSIGNED_CAPTURE_VALID")
            self.assertFalse(capture_check["observed_receipt_issued"])

            runtime_hashes = {
                "task153_runner": hashlib.sha256(b"runner").hexdigest(),
                "task152_adapter": hashlib.sha256(b"adapter").hexdigest(),
                "task152_reward_bridge": hashlib.sha256(b"bridge source").hexdigest(),
            }
            artifact_hashes = {
                "generation_log_sha256": hashlib.sha256(b"generation").hexdigest(),
                "action_log_sha256": hashlib.sha256(b"action").hexdigest(),
                "observation_sha256": hashlib.sha256(b"observation").hexdigest(),
                "runtime_manifest_sha256": hashlib.sha256(b"runtime manifest").hexdigest(),
                "event_log_sha256": capture_manifest["event_log_sha256"],
                "verifier_reward_bridge_sha256": bridge_sha,
            }
            facts = {
                "network": "none", "privileged": False, "gpu_device_requests": 0,
                "docker_socket_mount_present": False, "reference_mount_present": False,
                "process_identity": {"uid": 0, "gid": 0, "cap_eff": "0x2"},
                "cap_drop_normalized": ["ALL"], "cap_add_normalized": ["DAC_OVERRIDE"],
                "memory_bytes": 2 * 1024**3, "pids_limit": 256,
                "pytest_environment": _pytest_environment(),
            }
            adapter = SimpleNamespace(
                evidence_path=root / "docker_evidence",
                container_facts=facts,
                cleanup_status="OWNED_CONTAINER_ABSENT",
                docker_root_free_before_bytes=50 * 1024**3,
                docker_root_free_after_bytes=49 * 1024**3,
                snapshot_sha256=hashlib.sha256(b"initial snapshot").hexdigest(),
            )
            payload = task153_runner._receipt_payload(
                run_id="task153-task154-synthetic-001",
                execution_commit="a" * 40,
                source_sha=task153_runner.FROZEN_TREE_SHA256,
                runtime_hashes=runtime_hashes,
                adapter=adapter,
                capture_check=capture_check,
                capture_manifest=capture_manifest,
                reward_bridge=bridge,
                reward_bridge_sha256=bridge_sha,
                artifact_hashes=artifact_hashes,
                expected_test_sha256=SYNTHETIC_TEST_SHA256,
                expected_case_id_sha256=SYNTHETIC_CASE_IDS,
                expected_test_count=4,
            )
            receipt = seal_receipt(payload)
            checked = validate_receipt(receipt)
            self.assertEqual(checked["verifier"]["reward"], 0)
            self.assertEqual(checked["verifier"]["raw_reward"], "0")
            self.assertEqual(checked["verifier"]["reward_bridge_sha256"], bridge_sha)
            self.assertEqual(checked["capture"]["status"], "UNSIGNED_CAPTURE_VALID")
            self.assertEqual(checked["evidence_class"], "SYNTHETIC_FIXTURE")
            self.assertFalse(checked["model"]["model_loaded"])
            self.assertFalse(checked["model"]["gpu_used"])
            self.assertTrue((capture_root / "capture_manifest.json").is_file())

            tampered = copy.deepcopy(receipt)
            tampered.pop("receipt_integrity_sha256")
            tampered["verifier"]["raw_reward"] = "1"
            with self.assertRaises(Task153ReceiptError):
                seal_receipt(tampered)

    def test_task153_receipt_keeps_non_scored_execution_rewardless(self):
        bridge, evidence = _bridge("pristine")
        bridge_sha = sha256_bytes(canonical_bridge_bytes(
            bridge, expected_test_sha256=SYNTHETIC_TEST_SHA256,
            expected_case_id_sha256=SYNTHETIC_CASE_IDS,
        ))
        with tempfile.TemporaryDirectory(prefix="task154-nonscored-") as temporary:
            root = Path(temporary)
            capture_manifest, capture_check, _capture_root = _synthetic_capture(root, bridge)
            runtime_hashes = {
                "task153_runner": hashlib.sha256(b"runner").hexdigest(),
                "task152_adapter": hashlib.sha256(b"adapter").hexdigest(),
                "task152_reward_bridge": hashlib.sha256(b"bridge source").hexdigest(),
            }
            artifact_hashes = {
                name: hashlib.sha256(name.encode()).hexdigest()
                for name in (
                    "generation_log_sha256", "action_log_sha256", "observation_sha256",
                    "runtime_manifest_sha256", "event_log_sha256",
                    "verifier_reward_bridge_sha256",
                )
            }
            artifact_hashes["event_log_sha256"] = capture_manifest["event_log_sha256"]
            facts = {
                "network": "none", "privileged": False, "gpu_device_requests": 0,
                "docker_socket_mount_present": False, "reference_mount_present": False,
                "process_identity": {"uid": 0, "gid": 0, "cap_eff": "0x2"},
                "cap_drop_normalized": ["ALL"], "cap_add_normalized": ["DAC_OVERRIDE"],
                "memory_bytes": 2 * 1024**3, "pids_limit": 256,
                "pytest_environment": _pytest_environment(),
            }
            adapter = SimpleNamespace(
                evidence_path=root / "docker_evidence",
                container_facts=facts, cleanup_status="OWNED_CONTAINER_ABSENT",
                docker_root_free_before_bytes=50 * 1024**3,
                docker_root_free_after_bytes=49 * 1024**3,
                snapshot_sha256=hashlib.sha256(b"snapshot").hexdigest(),
            )
            payload = task153_runner._receipt_payload(
                run_id="task153-task154-synthetic-002", execution_commit="b" * 40,
                source_sha=task153_runner.FROZEN_TREE_SHA256,
                runtime_hashes=runtime_hashes, adapter=adapter,
                capture_check=capture_check, capture_manifest=capture_manifest,
                reward_bridge=bridge, reward_bridge_sha256=bridge_sha,
                artifact_hashes=artifact_hashes,
                expected_test_sha256=SYNTHETIC_TEST_SHA256,
                expected_case_id_sha256=SYNTHETIC_CASE_IDS,
            )
            payload["status"] = "FAILED"
            payload["verifier"].update({
                "status": "TIMEOUT", "phase": "pristine", "reward": None, "raw_reward": None,
                "reward_written": False, "reward_file_sha256": None,
                "reward_bridge_sha256": None, "pytest_returncode": 124,
                "test_count": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0,
            })
            payload["capture"].update({
                "status": "INCOMPLETE", "manifest_sha256": None,
                "event_log_sha256": None, "event_chain_tip_sha256": None,
            })
            payload["artifacts"]["verifier_reward_bridge_sha256"] = None
            receipt = seal_receipt(payload)
            self.assertEqual(validate_receipt(receipt)["verifier"]["status"], "TIMEOUT")

            invalid = copy.deepcopy(payload)
            invalid["verifier"]["reward"] = 0
            invalid["verifier"]["raw_reward"] = "0"
            invalid["verifier"]["reward_written"] = True
            invalid["verifier"]["reward_file_sha256"] = hashlib.sha256(b"0\n").hexdigest()
            invalid["verifier"]["reward_bridge_sha256"] = bridge_sha
            invalid["artifacts"]["verifier_reward_bridge_sha256"] = bridge_sha
            with self.assertRaises(Task153ReceiptError):
                seal_receipt(invalid)


if __name__ == "__main__":
    unittest.main()
