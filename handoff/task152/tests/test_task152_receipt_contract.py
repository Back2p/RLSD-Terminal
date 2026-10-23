from __future__ import annotations

import copy
import unittest

from handoff.task152.runtime.task152_receipt_contract import (
    SCHEMA, Task152ReceiptError, canonical_bytes, seal_receipt, sha256_bytes,
    validate_receipt,
)


def h(value: str) -> str:
    return sha256_bytes(value.encode("utf-8"))


def payload() -> dict:
    return {
        "schema": SCHEMA,
        "status": "ENGINEERING_CANARY_COMPLETE",
        "run_class": "ENGINEERING_CANARY",
        "evidence_class": "EXPLORATORY_UNAUTHENTICATED",
        "run_id": "task152-engineering-test-001",
        "execution_commit": "a" * 40,
        "task": {
            "task_id": "task_000000_f592bd63", "ordered_index": 134,
            "source_tree_sha256": h("source"),
        },
        "runtime": {"runner": h("runner"), "docker_adapter": h("adapter")},
        "sources": {
            "generation": "SYNTHETIC_FIXTURE",
            "action_parser": "STAGE0A_PRODUCTION",
            "environment": "TASK152_REAL_DOCKER_CPU_ADAPTER",
            "observation": "REAL_DOCKER_STDOUT_STDERR",
            "verifier": "TASK132_FROZEN_VERIFIER_ADAPTER",
            "closeout": "TASK150_UNSIGNED_PRODUCER_CAPTURE",
        },
        "execution_facts": {
            "claim_created": False, "model_loaded": False, "gpu_used": False,
            "reference_executed": False, "formal_evaluation_started": False,
            "docker_builds": 0, "docker_pulls": 0,
            "task151_protocol_slots_executed": 0,
        },
        "capture": {
            "status": "UNSIGNED_CAPTURE_VALID",
            "evidence_class": "UNSIGNED_PENDING_PRODUCER_AUTH",
            "signing_status": "PRODUCTION_PROVENANCE_PENDING",
            "observed_receipt_issued": False, "claim_created": False,
            "model_loaded_by_test": False, "gpu_used": False,
            "signatures_present": False, "request_count": 2,
            "tool_action_count": 1, "observation_count": 1,
            "event_count": 6, "manifest_sha256": h("manifest"),
            "event_log_sha256": h("events"), "event_chain_tip_sha256": h("tip"),
        },
        "docker": {
            "image_id": "sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334",
            "network": "none", "privileged": False,
            "gpu_device_requests": 0, "cuda_visible_devices_empty": True,
            "reference_mount_present": False, "docker_socket_mount_present": False,
            "cleanup_status": "OWNED_CONTAINER_ABSENT", "uid": 0, "gid": 0,
            "cap_eff_hex": "0x2", "memory_bytes": 2 * 1024**3,
            "cap_drop_configured": ["ALL"], "cap_add_configured": ["CAP_DAC_OVERRIDE"],
            "cap_drop_normalized": ["ALL"], "cap_add_normalized": ["DAC_OVERRIDE"],
            "pids_limit": 256, "root_free_before_bytes": 50 * 1024**3,
            "root_free_after_bytes": 49 * 1024**3,
            "initial_snapshot_sha256": h("snapshot"),
        },
        "action": {
            "source": "SYNTHETIC_MODEL_OUTPUT_PARSED_BY_STAGE0A",
            "returncode": 0, "timed_out": False,
            "command_sha256": h("command"), "stdout_sha256": h("stdout"),
            "stderr_sha256": h("stderr"), "observation_sha256": h("observation"),
            "generation_request_count": 2,
        },
        "verifier": {
            "status": "VALID_NEGATIVE", "phase": "pristine", "reward": 0,
            "raw_reward": "0", "reward_written": True,
            "reward_file_sha256": h("reward file"), "reward_bridge_sha256": h("reward bridge"),
            "frozen_test_sha256": "4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15",
            "test_count": 4, "execution_errors": 0, "skipped": 0,
            "passed": 0, "failed": 4, "pytest_returncode": 1,
            "junit_sha256": h("junit"), "stdout_sha256": h("pytest stdout"),
            "stderr_sha256": h("pytest stderr"), "adapter_result_sha256": h("adapter result"),
        },
        "protocol_reference": {
            "schema": "TASK151_PRELIMINARY_2TASK_PROTOCOL_V1",
            "sha256": "d3d6f088dc527d15b3adf8186622205c13bb3d1753a469cb4cbcb473f8ca0611",
            "status": "FROZEN_NOT_EXECUTED", "planned_slots": 24,
            "executed_slots": 0,
        },
        "limitations": [
            "Synthetic inference only.", "No model weights were loaded.",
            "No Claim was created.", "Capture is unsigned.",
        ],
    }


def resign(receipt: dict) -> dict:
    value = copy.deepcopy(receipt)
    value.pop("receipt_sha256", None)
    value["receipt_sha256"] = sha256_bytes(canonical_bytes(value) + b"\n")
    return value


class Task152ReceiptContractTests(unittest.TestCase):
    def test_engineering_receipt_is_valid_and_unscored_as_model_evidence(self):
        receipt = seal_receipt(payload())
        checked = validate_receipt(receipt)
        self.assertEqual(checked["run_class"], "ENGINEERING_CANARY")
        self.assertEqual(checked["sources"]["generation"], "SYNTHETIC_FIXTURE")
        self.assertFalse(checked["execution_facts"]["model_loaded"])
        self.assertFalse(checked["capture"]["observed_receipt_issued"])

    def test_cannot_claim_authenticated_observed_capture(self):
        value = payload()
        value["capture"]["evidence_class"] = "OBSERVED_AUTHENTICATED"
        with self.assertRaises(Task152ReceiptError):
            seal_receipt(value)

    def test_cannot_claim_model_gpu_or_formal_claim_execution(self):
        for field, bad_value in (("model_loaded", True), ("gpu_used", True), ("claim_created", True)):
            with self.subTest(field=field):
                value = payload()
                value["execution_facts"][field] = bad_value
                with self.assertRaises(Task152ReceiptError):
                    seal_receipt(value)

    def test_reference_mount_and_task151_slot_execution_are_rejected(self):
        value = payload()
        value["docker"]["reference_mount_present"] = True
        with self.assertRaises(Task152ReceiptError):
            seal_receipt(value)

        value = payload()
        value["protocol_reference"]["executed_slots"] = 1
        with self.assertRaises(Task152ReceiptError):
            seal_receipt(value)

    def test_capability_prefix_is_normalized_but_extra_capabilities_are_rejected(self):
        receipt = seal_receipt(payload())
        checked = validate_receipt(receipt)
        self.assertEqual(checked["docker"]["cap_add_normalized"], ["DAC_OVERRIDE"])

        value = payload()
        value["docker"]["cap_add_configured"] = ["CAP_DAC_OVERRIDE", "CAP_SYS_ADMIN"]
        value["docker"]["cap_add_normalized"] = ["DAC_OVERRIDE", "SYS_ADMIN"]
        with self.assertRaises(Task152ReceiptError):
            seal_receipt(value)

    def test_receipt_digest_detects_post_seal_mutation(self):
        receipt = seal_receipt(payload())
        tampered = copy.deepcopy(receipt)
        tampered["action"]["returncode"] = 127
        with self.assertRaises(Task152ReceiptError):
            validate_receipt(tampered)

    def test_verifier_execution_error_cannot_be_recorded_as_negative(self):
        value = payload()
        value["verifier"]["execution_errors"] = 1
        with self.assertRaises(Task152ReceiptError):
            seal_receipt(value)

    def test_reward_bridge_requires_exact_raw_status_and_phase_mapping(self):
        for updates in (
            {"raw_reward": "00"},
            {"raw_reward": "1"},
            {"phase": "reference"},
            {"reward": False},
        ):
            with self.subTest(updates=updates):
                value = payload()
                value["verifier"].update(updates)
                with self.assertRaises(Task152ReceiptError):
                    seal_receipt(value)


if __name__ == "__main__":
    unittest.main()
