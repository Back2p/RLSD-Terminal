from __future__ import annotations

import json
import ast
import inspect
import sys
import unittest
from pathlib import Path

from terminal_rlsd.r3_sft import canonical_sha

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    import r3_train_sft_protocol193 as protocol193
    import r3_train_sft_protocol196 as protocol196
finally:
    sys.path.remove(str(SCRIPTS))


class Protocol196ScientificParityTests(unittest.TestCase):
    def test_frozen_manifest_execution_commit_is_not_the_new_source_head(self):
        self.assertEqual(protocol196.BASE_COMMIT, "35cd6df836a0ded088a5f9dc01c8762868f8e60a")
        protocol196.require_frozen_base_execution_commit(
            {"r3_execution_commit": protocol196.BASE_COMMIT}, label="test manifest"
        )
        with self.assertRaisesRegex(RuntimeError, "frozen base execution commit"):
            protocol196.require_frozen_base_execution_commit(
                {"r3_execution_commit": "0" * 40}, label="test manifest"
            )

    def test_training_config_is_byte_canonical_identical_to_protocol193(self):
        self.assertEqual(protocol196.TRAINING_CONFIG, protocol193.TRAINING_CONFIG)
        self.assertEqual(
            canonical_sha(protocol196.TRAINING_CONFIG),
            canonical_sha(protocol193.TRAINING_CONFIG),
        )

    def test_frozen_scientific_scalar_fields_are_unchanged(self):
        for name in (
            "MODEL_DIR",
            "DATA_DIR",
            "MANIFEST",
            "JSONL",
            "ENDPOINT_MANIFEST",
            "BASE_ENDPOINT_SUMMARY",
            "BASE_ENDPOINT_SEAL",
            "BASE_ENDPOINT_TRAJECTORIES",
            "BASE_ENDPOINT_ASSISTANT_OUTPUTS",
            "EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256",
            "EXPECTED_MODEL_CONFIG_SHA256",
            "EXPECTED_PROTOCOL187_EXECUTION_MANIFEST_SHA256",
            "SEED",
            "EPOCHS",
            "GLOBAL_BATCH",
            "LEARNING_RATE",
            "MAX_GRAD_NORM",
        ):
            with self.subTest(field=name):
                self.assertEqual(getattr(protocol196, name), getattr(protocol193, name))

    def test_only_execution_identity_roots_and_distributed_topology_diverge(self):
        self.assertEqual(protocol193.EXPECTED_GPU_COUNT, 8)
        self.assertEqual(protocol196.EXPECTED_GPU_COUNT, 8)
        self.assertEqual(protocol196.EXPECTED_WORLD_SIZE, 8)
        self.assertEqual(protocol193.GLOBAL_BATCH, protocol196.GLOBAL_BATCH)
        self.assertNotEqual(protocol193.RUN_DIR, protocol196.RUN_DIR)
        self.assertNotEqual(protocol193.SFT_ENDPOINT_RUN, protocol196.SFT_ENDPOINT_RUN)
        self.assertNotEqual(
            protocol193.PROTOCOL193_EXECUTION_MANIFEST,
            protocol196.PROTOCOL196_EXECUTION_MANIFEST,
        )
        self.assertNotEqual(protocol193.PREFLIGHT, protocol196.PREFLIGHT)

    def test_scientific_config_canonical_payload_is_json_stable(self):
        payload = json.dumps(protocol196.TRAINING_CONFIG, sort_keys=True, separators=(",", ":"))
        self.assertEqual(payload, json.dumps(protocol193.TRAINING_CONFIG, sort_keys=True, separators=(",", ":")))

    def test_training_calls_shared_padding_and_fsdp_helpers(self):
        tree = ast.parse(inspect.getsource(protocol196.train))
        calls = {
            node.func.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertIn("expand_global_batch_for_world_size", calls)
        self.assertIn("load_and_wrap_qwen3_for_protocol196", calls)

    def test_dispatch_contract_targets_eight_ranks_and_all_devices(self):
        self.assertTrue(protocol196.RELATED_PROCESS_RE.search("r3_train_sft_protocol196.py --run"))
        source = inspect.getsource(protocol196.require_protocol196_training_dispatch)
        self.assertIn("--nproc_per_node=8", source)
        self.assertIn("0,1,2,3,4,5,6,7", source)


if __name__ == "__main__":
    unittest.main()
