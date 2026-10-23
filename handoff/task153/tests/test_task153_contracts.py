from __future__ import annotations

import copy
import json
from pathlib import Path
import tempfile
import unittest

from handoff.task152.runtime.task152_docker_adapter import (
    IMAGE_ID,
    FROZEN_ACTION,
    TASK153_FIXED_ACTION,
    TASK_ID,
    Task152DockerAdapter,
    Task152DockerError,
    validate_pytest_environment_probe,
)
from handoff.task153.runtime.task153_docker_adapter import Task153DockerAdapter
from handoff.task153.runtime.task153_execution_receipt import (
    SCHEMA,
    Task153ReceiptError,
    canonical_bytes,
    seal_receipt,
    sha256_bytes,
    validate_receipt,
)
from handoff.task153.runtime.task153_canary_runner import (
    TASK153_PARENT_NAME,
    Task153CanaryError,
    run_canary,
)


def h(value: str) -> str:
    return sha256_bytes(value.encode("utf-8"))


def pytest_probe() -> dict:
    distributions = {
        "pytest": "8.4.1", "pluggy": "1.6.0", "iniconfig": "2.3.0",
        "packaging": "25.0", "pygments": "2.19.2",
    }
    return {
        "python": "3.12.15",
        "sys_path": ["/task132-deps", "/usr/local/lib/python3.12"],
        "distributions": distributions,
        "metadata_paths": {name: f"/task132-deps/{name}-dist-info/METADATA" for name in distributions},
        "pytest_module": "/task132-deps/pytest/__init__.py",
    }


def complete_receipt() -> dict:
    return {
        "schema": SCHEMA,
        "status": "COMPLETE",
        "run_class": "ENGINEERING_CANARY",
        "evidence_class": "SYNTHETIC_FIXTURE",
        "run_id": "task153-canary-001",
        "execution_commit": "a" * 40,
        "authorization": {
            "source": "SUPERVISOR_TASK153_INSTRUCTION",
            "authorization_record_sha256": h("task153 authorization instruction"),
            "claim_created": False,
            "claim_id": None,
            "approved_by": "user-supervisor-instruction",
            "scope": "CPU-only engineering canary; no model, GPU, Reference, or evaluation slots",
        },
        "task": {
            "task_id": TASK_ID,
            "ordered_index": 134,
            "source_tree_sha256": "b" * 64,
            "image_id": IMAGE_ID,
        },
        "runtime": {"task153_runner": h("runner"), "task153_adapter": h("adapter")},
        "model": {
            "condition": "M0", "model_tree_sha256": None,
            "tokenizer_tree_sha256": None, "model_loaded": False,
            "gpu_used": False, "gpu_uuids": [],
        },
        "generation": {"source": "SYNTHETIC_FIXTURE", "request_count": 2, "response_count": 2},
        "sources": {
            "generation": "SYNTHETIC_FIXTURE",
            "agent_loop": "STAGE0A_PRODUCTION",
            "action_parser": "STAGE0A_PRODUCTION",
            "environment": "TERMIGEN_REAL_DOCKER",
            "observation": "DOCKER_EXECUTION_OUTPUT",
            "verifier": "TASK132_FROZEN_VERIFIER",
            "closeout": "TASK150_UNSIGNED_CAPTURE",
        },
        "execution_facts": {
            "claim_created": False, "model_loaded": False, "gpu_used": False,
            "reference_executed": False, "formal_evaluation_started": False,
            "docker_builds": 0, "docker_pulls": 0,
            "task151_protocol_slots_executed": 0,
        },
        "protocol": {
            "schema": "TASK151_PRELIMINARY_2TASK_PROTOCOL_V1",
            "sha256": "d3d6f088dc527d15b3adf8186622205c13bb3d1753a469cb4cbcb473f8ca0611",
            "status": "FROZEN_NOT_EXECUTED", "planned_slots": 24,
            "executed_slots": 0, "slot": None,
        },
        "docker": {
            "network": "none", "privileged": False, "gpu_device_requests": 0,
            "docker_socket_mount_present": False, "reference_mount_present": False,
            "cleanup_status": "OWNED_CONTAINER_ABSENT", "uid": 0, "gid": 0,
            "cap_eff_hex": "0x2", "cap_drop": ["ALL"], "cap_add": ["DAC_OVERRIDE"],
            "memory_bytes": 2 * 1024**3, "pids_limit": 256,
            "root_free_before_bytes": 50 * 1024**3, "root_free_after_bytes": 49 * 1024**3,
            "initial_snapshot_sha256": h("snapshot"),
            "pytest_environment": pytest_probe(),
        },
        "verifier": {
            "status": "VALID_NEGATIVE", "phase": "pristine", "reward": 0, "raw_reward": "0",
            "reward_written": True,
            "test_sha256": "4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15",
            "test_count": 4, "passed": 0, "failed": 4, "errors": 0, "skipped": 0,
            "pytest_returncode": 1, "junit_sha256": h("junit"),
            "stdout_sha256": h("pytest stdout"), "stderr_sha256": h("pytest stderr"),
            "adapter_result_sha256": h("adapter result"),
            "reward_file_sha256": h("reward file"),
            "reward_bridge_sha256": h("reward bridge"),
        },
        "capture": {
            "status": "UNSIGNED_CAPTURE_VALID",
            "signing_status": "PRODUCTION_PROVENANCE_PENDING",
            "signatures_present": False, "observed_receipt_issued": False,
            "manifest_sha256": h("manifest"), "event_log_sha256": h("event log"),
            "event_chain_tip_sha256": h("chain tip"), "request_count": 2,
            "tool_action_count": 1, "observation_count": 1, "event_count": 6,
        },
        "artifacts": {
            "generation_log_sha256": h("generation log"),
            "action_log_sha256": h("action log"),
            "observation_sha256": h("observation"),
            "runtime_manifest_sha256": h("runtime manifest"),
            "event_log_sha256": h("event log"),
            "verifier_reward_bridge_sha256": h("reward bridge"),
        },
        "limitations": [
            "Synthetic inference; this is not a model score.",
            "Unsigned receipt integrity digest is not producer authentication.",
            "Task151 preliminary slots were not executed.",
        ],
    }


class Task153DockerPreflightTests(unittest.TestCase):
    def test_runtime_probe_proves_python_pytest_and_metadata_mount(self):
        checked = validate_pytest_environment_probe(pytest_probe())
        self.assertEqual(checked["distributions"]["pytest"], "8.4.1")

    def test_runtime_probe_rejects_env_only_or_wrong_metadata(self):
        value = pytest_probe()
        value["metadata_paths"]["pytest"] = "/usr/lib/python3/dist-packages/pytest-8.4.1.dist-info/METADATA"
        with self.assertRaises(Task152DockerError):
            validate_pytest_environment_probe(value)
        value = pytest_probe()
        value["distributions"]["pytest"] = "8.3.0"
        with self.assertRaises(Task152DockerError):
            validate_pytest_environment_probe(value)
        value = pytest_probe()
        value["pytest_module"] = None
        with self.assertRaises(Task152DockerError):
            validate_pytest_environment_probe(value)

    def test_old_default_namespace_is_unchanged_and_task153_is_separate(self):
        config = {
            "task_id": TASK_ID, "image_id": IMAGE_ID,
            "task_source": "/tmp/source", "tests_path": "/tmp/source/tests",
            "runtime_path": "/tmp/runtime", "dependencies_path": "/tmp/deps",
            "evidence_path": "/tmp/evidence", "logs_path": "/tmp/logs",
            "run_id": "canary-001",
        }
        old = Task152DockerAdapter(config=config)
        new = Task153DockerAdapter(config=config)
        self.assertTrue(old.container_name.startswith("task152-canary-"))
        self.assertTrue(new.container_name.startswith("task153-canary-"))
        self.assertEqual(old.owner_namespace, "task152")
        self.assertEqual(new.owner_namespace, "task153")
        self.assertFalse(old.require_pytest_environment)
        self.assertTrue(new.require_pytest_environment)
        self.assertEqual(old.fixed_action, FROZEN_ACTION)
        self.assertEqual(new.fixed_action, TASK153_FIXED_ACTION)

    def test_task153_cannot_disable_metadata_preflight_or_claim_task152_namespace(self):
        config = {
            "task_id": TASK_ID, "image_id": IMAGE_ID,
            "task_source": "/tmp/source", "tests_path": "/tmp/source/tests",
            "runtime_path": "/tmp/runtime", "dependencies_path": "/tmp/deps",
            "evidence_path": "/tmp/evidence", "logs_path": "/tmp/logs",
            "run_id": "canary-001", "require_pytest_environment": False,
        }
        with self.assertRaises(Task152DockerError):
            Task153DockerAdapter(config=config)
        config["require_pytest_environment"] = True
        config["owner_namespace"] = "task152"
        with self.assertRaises(Task152DockerError):
            Task153DockerAdapter(config=config)

    def test_task153_runner_rejects_non_dedicated_run_root_before_preflight(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / TASK153_PARENT_NAME / "canary-001"
            with self.assertRaises(Task153CanaryError):
                run_canary(
                    expected_commit="a" * 40,
                    run_root=root,
                    task_source=Path(directory) / "task-source",
                    task132_runtime=Path(directory) / "runtime",
                    dependencies=Path(directory) / "dependencies",
                )
            self.assertFalse(root.exists())


class Task153ExecutionReceiptTests(unittest.TestCase):
    def test_complete_synthetic_engineering_closeout_is_explicitly_non_model_evidence(self):
        receipt = seal_receipt(complete_receipt())
        checked = validate_receipt(receipt)
        self.assertEqual(checked["evidence_class"], "SYNTHETIC_FIXTURE")
        self.assertFalse(checked["model"]["model_loaded"])
        self.assertFalse(checked["execution_facts"]["gpu_used"])
        self.assertEqual(checked["protocol"]["executed_slots"], 0)

    def test_synthetic_cannot_be_relabelled_as_exploratory_or_authenticated(self):
        value = complete_receipt()
        value["evidence_class"] = "EXPLORATORY_UNAUTHENTICATED"
        with self.assertRaises(Task153ReceiptError):
            seal_receipt(value)
        value = complete_receipt()
        value["evidence_class"] = "OBSERVED_AUTHENTICATED"
        with self.assertRaises(Task153ReceiptError):
            seal_receipt(value)

    def test_non_scored_runtime_failure_has_no_reward(self):
        value = complete_receipt()
        value["status"] = "FAILED"
        value["generation"]["response_count"] = 1
        value["verifier"].update({
            "status": "RUNTIME_FAILURE", "reward": None, "raw_reward": None,
            "reward_written": False, "reward_file_sha256": None,
            "reward_bridge_sha256": None,
        })
        value["capture"].update({
            "status": "INCOMPLETE", "manifest_sha256": None,
            "event_log_sha256": None, "event_chain_tip_sha256": None,
            "request_count": 2, "tool_action_count": 0,
            "observation_count": 0, "event_count": 2,
        })
        receipt = seal_receipt(value)
        self.assertIsNone(receipt["verifier"]["reward"])
        self.assertFalse(receipt["verifier"]["reward_written"])

    def test_non_scored_status_cannot_carry_zero_reward(self):
        value = complete_receipt()
        value["status"] = "FAILED"
        value["verifier"].update({
            "status": "TIMEOUT", "reward": 0, "reward_written": False,
        })
        with self.assertRaises(Task153ReceiptError):
            seal_receipt(value)

    def test_authentication_claim_cannot_be_faked_by_hash(self):
        value = complete_receipt()
        value["evidence_class"] = "OBSERVED_AUTHENTICATED"
        value["capture"]["signatures_present"] = True
        with self.assertRaises(Task153ReceiptError):
            seal_receipt(value)

    def test_real_unauthenticated_pilot_requires_an_exact_frozen_schedule_slot(self):
        protocol_path = Path(__file__).resolve().parents[2] / "task151" / "config" / "TASK151_PRELIMINARY_2TASK_PROTOCOL_V1.json"
        protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
        schedule = protocol["execution_schedule"]
        env135 = next(row for row in protocol["environments"] if row["ordered_index"] == 135)
        m0 = next(row for row in protocol["model_condition_order"] if row["name"] == "M0")
        value = complete_receipt()
        value["run_class"] = "PRELIMINARY_PILOT"
        value["evidence_class"] = "EXPLORATORY_UNAUTHENTICATED"
        value["authorization"].update({
            "claim_created": True,
            "claim_id": "task153-future-authorized-claim",
            "approved_by": "explicit user supervisor instruction",
        })
        value["task"].update({
            "task_id": "task_000000_77c55706", "ordered_index": 135,
            "source_tree_sha256": env135["task_source_tree_sha256"],
            "image_id": env135["image_id"],
        })
        value["model"].update({
            "model_tree_sha256": m0["frozen_tree_sha256"],
            "tokenizer_tree_sha256": "e" * 64,
            "model_loaded": True, "gpu_used": True,
            "gpu_uuids": ["GPU-00000000-0000-0000-0000-000000000001"],
        })
        value["generation"]["source"] = "VLLM_PRODUCTION"
        value["sources"]["generation"] = "VLLM_PRODUCTION"
        value["verifier"]["test_sha256"] = env135["verifier_sha256"]
        value["execution_facts"].update({
            "claim_created": True, "model_loaded": True, "gpu_used": True,
            "formal_evaluation_started": True,
            "task151_protocol_slots_executed": 1,
        })
        slot = {
            "condition": "M0", "task_id": "task_000000_77c55706",
            "seed": 311, "slot": 0,
        }
        value["protocol"].update({
            "status": "ONE_PRELIMINARY_SLOT_EXECUTED",
            "executed_slots": 1, "slot": slot,
        })
        value["capture"].update({
            "signatures_present": False,
            "observed_receipt_issued": False,
        })
        receipt = seal_receipt(value, protocol_schedule=schedule)
        self.assertEqual(validate_receipt(receipt, protocol_schedule=schedule)["evidence_class"],
                         "EXPLORATORY_UNAUTHENTICATED")

        value["protocol"]["slot"] = {**slot, "seed": 999}
        with self.assertRaises(Task153ReceiptError):
            seal_receipt(value, protocol_schedule=schedule)

    def test_integrity_digest_detects_post_seal_mutation(self):
        receipt = seal_receipt(complete_receipt())
        tampered = copy.deepcopy(receipt)
        tampered["verifier"]["reward"] = 1
        with self.assertRaises(Task153ReceiptError):
            validate_receipt(tampered)

    def test_complete_receipt_rejects_cross_artifact_event_log_mismatch(self):
        value = complete_receipt()
        value["artifacts"]["event_log_sha256"] = h("different event log")
        with self.assertRaises(Task153ReceiptError):
            seal_receipt(value)


if __name__ == "__main__":
    unittest.main()
