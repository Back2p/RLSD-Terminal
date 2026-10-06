import ast
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import r3_protocol192_rehearsal as rehearsal

ROOT = Path(__file__).resolve().parents[1]


class Protocol192RecoveryTests(unittest.TestCase):
    def test_entire_train_function_has_only_protocol_identity_changes(self):
        old = (ROOT / "scripts/r3_train_sft.py").read_text()
        new = (ROOT / "scripts/r3_train_sft_protocol192.py").read_text()
        old = old.replace("protocol190", "protocol192").replace("PROTOCOL190", "PROTOCOL192").replace("Protocol190", "Protocol192")
        def function(source):
            return next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "train")
        self.assertEqual(ast.dump(function(old)), ast.dump(function(new)))

    def test_scientific_payload_and_endpoint_manifest_are_unchanged(self):
        ex, trainer, _ = rehearsal.modules()
        auth, binding = rehearsal.payloads(ex, trainer)
        old = json.loads((rehearsal.EVIDENCE / "protocol190_20261005/R3_PROTOCOL190_MODEL_CALL_AUTHORIZED.json").read_text())
        for key in ("training_config", "training_manifest_sha256", "training_jsonl_sha256",
                    "model_inventory_sha256", "model_config_sha256", "endpoint_manifest_sha256",
                    "runtime_identity", "base_endpoint_evidence_sha256", "one_shot"):
            self.assertEqual(auth[key], old[key])
        self.assertEqual(len(auth["source_bindings"]), 12)
        self.assertEqual(auth["source_bindings"], binding["execution_source_sha256"])

    def test_production_roots_and_supervisor_namespace_are_distinct(self):
        ex, _, supervisor = rehearsal.modules()
        self.assertIn("protocol192", str(ex.RUN_ROOT))
        self.assertIn("protocol192", str(ex.ENDPOINT_ROOT))
        self.assertTrue(supervisor.approved_session_name(ex.JOB_TRAIN))
        self.assertFalse(supervisor.approved_session_name("r3_sft_protocol190_training_seed17"))

    def test_bad_attestation_never_creates_authorization(self):
        ex, trainer, _ = rehearsal.modules()
        base = {"status": "R3_PROTOCOL192_INTEGRATED_PREMODEL_PASS",
                "source_bindings": trainer.execution_source_hashes(),
                "production_roots_absent": True, "model_loads": 0, "optimizer_updates": 0,
                "generation_requests": 0, "endpoint_trajectories": 0,
                "ranks": [{"rank": i, "status": "PREMODEL_BOUNDARY_REACHED",
                           "cuda_initialized": False, "loader_calls": {"tokenizer": 0, "model": 0},
                           "backend_calls": ["nccl->gloo"]} for i in range(4)]}
        for case in ("source", "rank", "cuda", "loader", "counter"):
            candidate = copy.deepcopy(base)
            if case == "source": candidate["source_bindings"]["trainer"] = "0" * 64
            if case == "rank": candidate["ranks"][3]["rank"] = 0
            if case == "cuda": candidate["ranks"][0]["cuda_initialized"] = True
            if case == "loader": candidate["ranks"][0]["loader_calls"]["model"] = 1
            if case == "counter": candidate["optimizer_updates"] = 1
            with self.subTest(case=case), patch.object(ex, "read_json", return_value=candidate), patch.object(ex, "write_new_json") as write:
                with self.assertRaises(RuntimeError): rehearsal.seal(Path("unused.json"))
                write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
