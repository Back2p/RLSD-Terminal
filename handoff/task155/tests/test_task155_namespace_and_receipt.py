from __future__ import annotations

import copy
import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for _path in (ROOT, ROOT / "src"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from handoff.task152.runtime.task152_docker_adapter import (
    FROZEN_ACTION,
    IMAGE_ID,
    TASK153_FIXED_ACTION,
    TASK155_FIXED_ACTION,
    TASK_ID,
    Task152DockerAdapter,
    Task152DockerError,
)
from handoff.task153.runtime.task153_docker_adapter import Task153DockerAdapter
from handoff.task153.runtime.task153_execution_receipt import (
    Task153ReceiptError,
    validate_receipt,
)
from handoff.task153.tests.test_task153_contracts import complete_receipt
from handoff.task155.runtime.task155_canary_runner import (
    TASK155_PARENT,
    TASK155_RUN_ROOT,
    _assert_task155_paths,
    run_canary,
)
from handoff.task155.runtime.task155_docker_adapter import Task155DockerAdapter
from handoff.task155.runtime.task155_execution_receipt import (
    AUTHORIZATION_SCOPE,
    AUTHORIZATION_SOURCE,
    SCHEMA,
    TASK155_RUN_ID,
    Task155ReceiptError,
    authorization_record_bytes,
    seal_task155_receipt,
    validate_task155_receipt,
)


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _adapter_config(run_id: str = "canary-001") -> dict:
    return {
        "task_id": TASK_ID,
        "image_id": IMAGE_ID,
        "task_source": "/tmp/task155/source",
        "tests_path": "/tmp/task155/source/tests",
        "runtime_path": "/tmp/task155/runtime",
        "dependencies_path": "/tmp/task155/deps",
        "evidence_path": "/tmp/task155/evidence",
        "logs_path": "/tmp/task155/logs",
        "run_id": run_id,
    }


def _task155_payload():
    execution_commit = "a" * 40
    authorization_raw = authorization_record_bytes(execution_commit)
    payload = complete_receipt()
    payload["schema"] = SCHEMA
    payload["run_id"] = TASK155_RUN_ID
    payload["execution_commit"] = execution_commit
    payload["authorization"] = {
        "source": AUTHORIZATION_SOURCE,
        "authorization_record_sha256": hashlib.sha256(authorization_raw).hexdigest(),
        "claim_created": False,
        "claim_id": None,
        "approved_by": "direct-user-task155-instruction",
        "scope": AUTHORIZATION_SCOPE,
    }
    payload["runtime"]["task155_runner"] = _hash("task155 runner")
    return payload, authorization_raw


class Task155NamespaceTests(unittest.TestCase):
    def test_task152_and_task153_defaults_remain_unchanged_task155_is_separate(self):
        legacy = Task152DockerAdapter(config=_adapter_config())
        task153 = Task153DockerAdapter(config=_adapter_config())
        task155 = Task155DockerAdapter(config=_adapter_config(TASK155_RUN_ID))

        self.assertEqual((legacy.owner_namespace, legacy.fixed_action), ("task152", FROZEN_ACTION))
        self.assertEqual((task153.owner_namespace, task153.fixed_action), ("task153", TASK153_FIXED_ACTION))
        self.assertEqual((task155.owner_namespace, task155.fixed_action), ("task155", TASK155_FIXED_ACTION))
        self.assertFalse(legacy.require_pytest_environment)
        self.assertTrue(task153.require_pytest_environment)
        self.assertTrue(task155.require_pytest_environment)
        self.assertTrue(legacy.container_name.startswith("task152-canary-"))
        self.assertTrue(task153.container_name.startswith("task153-canary-"))
        self.assertTrue(task155.container_name.startswith("task155-canary-task155-canary-001-"))

    def test_wrappers_reject_foreign_namespace_or_action(self):
        config = _adapter_config(TASK155_RUN_ID)
        config["owner_namespace"] = "task153"
        with self.assertRaises(Task152DockerError):
            Task155DockerAdapter(config=config)
        config = _adapter_config(TASK155_RUN_ID)
        config["fixed_action"] = TASK153_FIXED_ACTION
        with self.assertRaises(Task152DockerError):
            Task155DockerAdapter(config=config)
        config = _adapter_config(TASK155_RUN_ID)
        config["require_pytest_environment"] = False
        with self.assertRaises(Task152DockerError):
            Task155DockerAdapter(config=config)
        config = _adapter_config(TASK155_RUN_ID)
        config["owner_namespace"] = "task155"
        with self.assertRaises(Task152DockerError):
            Task153DockerAdapter(config=config)

    def test_task155_run_target_is_fixed_and_failed_gate_does_not_consume(self):
        marker_path = TASK155_PARENT / "TASK155_ENGINEERING_CANARY_CONSUMED.json"
        if marker_path.is_symlink():
            self.fail("Task155 historical consumption marker is unexpectedly symlinked")
        marker_before = (hashlib.sha256(marker_path.read_bytes()).hexdigest()
                         if marker_path.is_file() else None)
        with self.assertRaises(Exception):
            _assert_task155_paths(
                run_root=Path("/tmp/not-task155/canary-001"),
                task_source=Path("/tmp/source"),
                task132_runtime=Path("/tmp/runtime"),
                dependencies=Path("/tmp/deps"),
            )
        with self.assertRaises(Exception):
            run_canary(
                expected_commit="a" * 40,
                run_root=Path("/tmp/not-task155/canary-001"),
            )
        self.assertEqual(TASK155_RUN_ROOT, TASK155_PARENT / "canary-001")
        self.assertEqual(
            hashlib.sha256(marker_path.read_bytes()).hexdigest()
            if marker_path.is_file() else None,
            marker_before,
        )


class Task155ReceiptTests(unittest.TestCase):
    def test_task155_direct_authorization_seals_and_reads_back(self):
        payload, authorization_raw = _task155_payload()
        receipt = seal_task155_receipt(
            payload, authorization_record_raw=authorization_raw,
        )
        checked = validate_task155_receipt(
            receipt, authorization_record_raw=authorization_raw,
        )
        self.assertEqual(checked["schema"], "TASK155_REAL_EXECUTION_RECEIPT_V1")
        self.assertEqual(checked["run_id"], TASK155_RUN_ID)
        self.assertEqual(checked["authorization"]["source"], AUTHORIZATION_SOURCE)
        self.assertFalse(checked["authorization"]["claim_created"])
        self.assertEqual(checked["verifier"]["raw_reward"], "0")
        self.assertEqual(checked["verifier"]["reward"], 0)

    def test_task153_default_contract_does_not_accept_task155_receipt(self):
        payload, authorization_raw = _task155_payload()
        receipt = seal_task155_receipt(payload, authorization_record_raw=authorization_raw)
        with self.assertRaises(Task153ReceiptError):
            validate_receipt(receipt)
        with self.assertRaises(Task153ReceiptError):
            validate_receipt(receipt, run_namespace="task153")

    def test_task155_rejects_wrong_namespace_authorization_bytes_and_scope(self):
        payload, authorization_raw = _task155_payload()
        receipt = seal_task155_receipt(payload, authorization_record_raw=authorization_raw)
        with self.assertRaises(Task155ReceiptError):
            validate_task155_receipt(receipt, authorization_record_raw=authorization_raw + b" ")

        forged_source = copy.deepcopy(receipt)
        forged_source["authorization"]["source"] = "SUPERVISOR_TASK153_INSTRUCTION"
        with self.assertRaises(Task155ReceiptError):
            validate_task155_receipt(forged_source, authorization_record_raw=authorization_raw)

        forged_scope = copy.deepcopy(receipt)
        forged_scope["authorization"]["scope"] = "unbounded execution"
        with self.assertRaises(Task155ReceiptError):
            validate_task155_receipt(forged_scope, authorization_record_raw=authorization_raw)

        forged_run = copy.deepcopy(receipt)
        forged_run["run_id"] = "task153-canary-001"
        with self.assertRaises(Task155ReceiptError):
            validate_task155_receipt(forged_run, authorization_record_raw=authorization_raw)

    def test_task155_refuses_authenticated_or_overbroad_execution_claims(self):
        payload, authorization_raw = _task155_payload()
        payload["evidence_class"] = "OBSERVED_AUTHENTICATED"
        with self.assertRaises(Task155ReceiptError):
            seal_task155_receipt(payload, authorization_record_raw=authorization_raw)

        payload, authorization_raw = _task155_payload()
        payload["execution_facts"]["gpu_used"] = True
        with self.assertRaises(Task155ReceiptError):
            seal_task155_receipt(payload, authorization_record_raw=authorization_raw)


if __name__ == "__main__":
    unittest.main()
