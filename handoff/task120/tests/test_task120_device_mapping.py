from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path


RUNTIME = Path(__file__).parents[1] / "runtime"
MAP_SPEC = importlib.util.spec_from_file_location(
    "task120_gpu_device_map_test", RUNTIME / "task120_gpu_device_map.py",
)
assert MAP_SPEC is not None and MAP_SPEC.loader is not None
device_map = importlib.util.module_from_spec(MAP_SPEC)
sys.modules[MAP_SPEC.name] = device_map
sys.modules["task120_gpu_device_map"] = device_map
MAP_SPEC.loader.exec_module(device_map)

RUNNER_SPEC = importlib.util.spec_from_file_location(
    "task120_posthoc_eval_test", RUNTIME / "task120_posthoc_eval.py",
)
assert RUNNER_SPEC is not None and RUNNER_SPEC.loader is not None
runner = importlib.util.module_from_spec(RUNNER_SPEC)
sys.modules[RUNNER_SPEC.name] = runner
RUNNER_SPEC.loader.exec_module(runner)


def sample_inventory():
    return [
        {
            "index": i,
            "uuid": uuid_value,
            "pci_bus_id": f"00000000:{i * 0x20 + 1:02x}:00.0",
            "name": "NVIDIA GeForce RTX 4090",
            "memory_total_mib": 23028,
            "memory_used_mib": 0,
            "utilization_gpu_pct": 0,
        }
        for i, uuid_value in enumerate(device_map.EXPECTED_GPU_UUIDS)
    ]


class NvidiaInventoryParsingTests(unittest.TestCase):
    def test_parses_nvidia_smi_csv_without_units(self):
        raw = "0, GPU-test, 00000000:01:00.0, NVIDIA GeForce RTX 4090, 23028, 0, 0\n"
        rows = device_map.parse_nvidia_smi_inventory(raw)
        self.assertEqual(rows[0]["index"], 0)
        self.assertEqual(rows[0]["memory_total_mib"], 23028)
        self.assertEqual(rows[0]["utilization_gpu_pct"], 0)

    def test_rejects_missing_inventory_columns(self):
        with self.assertRaises(device_map.DeviceMapError):
            device_map.parse_nvidia_smi_inventory("0,GPU-test,00000000:01:00.0\n")

    def test_rejects_invalid_pci_address(self):
        with self.assertRaises(device_map.DeviceMapError):
            device_map.parse_pci_bus_id("not-a-pci-address")


class DeviceIdentityComparisonTests(unittest.TestCase):
    def setUp(self):
        self.cuda = {
            "cuda_logical_ordinal": 0,
            "uuid": device_map.EXPECTED_GPU_UUIDS[0],
            "pci_bus_id": "0000:01:00.0",
        }
        self.nvml = {
            "index": 0,
            "uuid": device_map.EXPECTED_GPU_UUIDS[0],
            "pci_bus_id": "00000000:01:00.0",
        }

    def test_zero_padding_difference_is_equivalent(self):
        result = device_map.compare_device_identity(self.cuda, self.nvml)
        self.assertTrue(result["identity_match"])
        self.assertEqual(result["cuda_pci_numeric"], [0, 1, 0, 0])
        self.assertEqual(result["nvml_pci_numeric"], [0, 1, 0, 0])
        self.assertEqual(result["cuda_pci_bus_id_raw"], "0000:01:00.0")
        self.assertEqual(result["nvml_pci_bus_id_raw"], "00000000:01:00.0")

    def test_hexadecimal_case_difference_is_equivalent(self):
        self.cuda["pci_bus_id"] = "0000:0a:0B.0"
        self.nvml["pci_bus_id"] = "00000000:0A:0b.0"
        self.assertTrue(device_map.compare_device_identity(self.cuda, self.nvml)["identity_match"])

    def test_bus_difference_is_rejected(self):
        self.nvml["pci_bus_id"] = "00000000:02:00.0"
        self.assertFalse(device_map.compare_device_identity(self.cuda, self.nvml)["identity_match"])

    def test_domain_difference_is_rejected(self):
        self.cuda["pci_bus_id"] = "0001:01:00.0"
        self.assertFalse(device_map.compare_device_identity(self.cuda, self.nvml)["identity_match"])

    def test_device_difference_is_rejected(self):
        self.cuda["pci_bus_id"] = "0000:01:01.0"
        self.assertFalse(device_map.compare_device_identity(self.cuda, self.nvml)["identity_match"])

    def test_function_difference_is_rejected(self):
        self.cuda["pci_bus_id"] = "0000:01:00.1"
        self.assertFalse(device_map.compare_device_identity(self.cuda, self.nvml)["identity_match"])

    def test_uuid_difference_is_rejected_even_when_pci_matches(self):
        self.cuda["uuid"] = device_map.EXPECTED_GPU_UUIDS[1]
        result = device_map.compare_device_identity(self.cuda, self.nvml)
        self.assertTrue(result["pci_match_all_four_fields"])
        self.assertFalse(result["uuid_match"])
        self.assertFalse(result["identity_match"])

    def test_invalid_pci_is_recorded_and_rejected(self):
        self.cuda["pci_bus_id"] = "invalid"
        result = device_map.compare_device_identity(self.cuda, self.nvml)
        self.assertFalse(result["identity_match"])
        self.assertIn("cuda", result["pci_parse_errors"])
        self.assertIsNone(result["cuda_pci_numeric"])


class VerifiedGpuIndexMappingTests(unittest.TestCase):
    def test_maps_authorized_uuids_to_numeric_cuda_ordinals(self):
        plan = device_map.build_verified_index_map(sample_inventory())
        self.assertEqual(plan["cuda_device_order"], "PCI_BUS_ID")
        self.assertEqual(plan["visible_device_indices"], list(range(8)))
        self.assertEqual(plan["cuda_visible_devices"], "0,1,2,3,4,5,6,7")
        self.assertEqual(plan["authorized_uuid_order"], list(device_map.EXPECTED_GPU_UUIDS))

    def test_preserves_frozen_uuid_order_when_inventory_arrives_reordered(self):
        rows = list(reversed(sample_inventory()))
        plan = device_map.build_verified_index_map(rows)
        self.assertEqual(plan["visible_device_indices"], list(range(8)))
        self.assertEqual(
            [row["uuid"] for row in plan["inventory_by_authorized_uuid"]],
            list(device_map.EXPECTED_GPU_UUIDS),
        )

    def test_rejects_missing_or_extra_gpu(self):
        rows = sample_inventory()
        with self.assertRaisesRegex(device_map.DeviceMapError, "exactly the eight"):
            device_map.build_verified_index_map(rows[:-1])
        rows[-1]["uuid"] = "GPU-unapproved"
        with self.assertRaisesRegex(device_map.DeviceMapError, "UUID set"):
            device_map.build_verified_index_map(rows)

    def test_rejects_duplicate_physical_identity(self):
        rows = sample_inventory()
        rows[-1]["index"] = rows[0]["index"]
        with self.assertRaisesRegex(device_map.DeviceMapError, "unique integers"):
            device_map.build_verified_index_map(rows)

    def test_rejects_nvml_index_that_disagrees_with_pci_order(self):
        rows = sample_inventory()
        rows[0]["index"], rows[1]["index"] = rows[1]["index"], rows[0]["index"]
        with self.assertRaisesRegex(device_map.DeviceMapError, "PCI_BUS_ID ordinals"):
            device_map.build_verified_index_map(rows)

    def test_rejects_duplicate_pci_bus_id(self):
        rows = sample_inventory()
        rows[-1]["pci_bus_id"] = rows[0]["pci_bus_id"]
        with self.assertRaisesRegex(device_map.DeviceMapError, "not unique"):
            device_map.build_verified_index_map(rows)


class Task120GateTests(unittest.TestCase):
    def test_task120_has_fresh_claim_schema_and_distinct_paths(self):
        self.assertEqual(runner.CLAIM_SCHEMA, "TASK120_DEV40_EVAL_CLAIM_V1")
        self.assertIn("task120", str(runner.CLAIM_PATH))
        self.assertNotIn("task118_posthoc_sft_dev40", str(runner.CLAIM_PATH))
        self.assertIn("task120", str(runner.RUN_ROOT))

    def test_claim_hash_matches_exclusive_json_serialization(self):
        record = {"schema": runner.CLAIM_SCHEMA, "status": "TASK120_EVAL_CLAIM_CONSUMED", "x": 1}
        import hashlib, json
        expected = hashlib.sha256((json.dumps(record, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()).hexdigest()
        self.assertEqual(runner.claim_file_sha256(record), expected)

    def test_launch_refuses_to_change_device_map_after_torch_import(self):
        from unittest.mock import patch
        with patch.dict(sys.modules, {"torch": object()}):
            with self.assertRaisesRegex(runner.Task120Error, "after torch/vLLM import"):
                runner._prepare_launch_environment()

    def test_source_binds_real_probe_and_frozen_core_without_launching(self):
        self.assertEqual(runner.EXPECTED_N20_CORE_SHA256, "bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272")
        self.assertEqual(runner.EXPECTED_MANIFEST_SHA256, "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4")
        self.assertTrue(runner.PROBE_SCRIPT.is_file())

    def test_deployment_bundle_binds_exact_runtime_sources(self):
        import json
        deployment = json.loads((RUNTIME / "TASK120_DEPLOYMENT.json").read_text())
        self.assertEqual(deployment["schema"], "TASK120_DEPLOYMENT_V1")
        self.assertEqual(deployment["runner_sha256"], runner.sha256_file(RUNTIME / "task120_posthoc_eval.py"))
        self.assertEqual(deployment["device_map_sha256"], runner.sha256_file(RUNTIME / "task120_gpu_device_map.py"))
        self.assertEqual(deployment["device_probe_sha256"], runner.sha256_file(RUNTIME / "task120_vllm_device_probe.py"))
        self.assertNotIn("PENDING", str(deployment))

    def test_gpu_identity_ignores_volatile_memory_and_utilization_only(self):
        before = device_map.build_verified_index_map(sample_inventory())
        after = device_map.build_verified_index_map(sample_inventory())
        for row in after["inventory_by_authorized_uuid"]:
            row["memory_used_mib"] = 3
            row["utilization_gpu_pct"] = 1
        self.assertEqual(
            runner._stable_gpu_mapping_identity(before),
            runner._stable_gpu_mapping_identity(after),
        )
        after["inventory_by_authorized_uuid"][0]["pci_bus_id"] = "00000000:02:00.0"
        self.assertNotEqual(
            runner._stable_gpu_mapping_identity(before),
            runner._stable_gpu_mapping_identity(after),
        )

    def test_task120_is_bound_to_task119_final_baseline(self):
        import json
        deployment = json.loads((RUNTIME / "TASK120_DEPLOYMENT.json").read_text())
        self.assertEqual(runner.EXPECTED_BASE_COMMIT, "d5e2f0de3a7613fdcd3a095d387a6685bd203bdc")
        self.assertEqual(deployment["base_commit"], runner.EXPECTED_BASE_COMMIT)
        self.assertEqual(deployment["branch"], runner.EXPECTED_BRANCH)

    def test_extracts_captured_probe_after_vllm_startup_info(self):
        import json
        record = {
            "schema": "TASK120_REAL_VLLM_DEVICE_PROBE_V1",
            "status": "PASS_NO_MODEL_LOAD_NO_GENERATION",
            "device_identity_checks": [{"identity_match": True} for _ in range(8)],
        }
        stdout = "INFO vLLM platform auto-detected cuda\n" + json.dumps(record, indent=2)
        self.assertEqual(runner._extract_captured_probe_record(stdout), record)

    def test_captured_probe_parser_rejects_missing_task120_record(self):
        with self.assertRaisesRegex(runner.Task120Error, "contains no Task120 real-device probe JSON"):
            runner._extract_captured_probe_record('{"schema":"OTHER"}')

    def test_reconciliation_uses_separate_status_namespace_and_never_reuses_claim(self):
        self.assertNotEqual(runner.STATUS_ROOT, runner.INITIAL_STATUS_ROOT)
        self.assertEqual(runner.STATUS_ROOT.name, "revision_03")
        self.assertIn("revision_03", str(runner.CLAIM_PATH))
        self.assertIn("TASK120_DEVICE_PROBE.json", str(runner.PROBE_PATH))


if __name__ == "__main__":
    unittest.main(verbosity=2)
