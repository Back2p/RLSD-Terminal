from __future__ import annotations

import ast
import inspect
from pathlib import Path
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import r3_protocol194_executor as executor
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
