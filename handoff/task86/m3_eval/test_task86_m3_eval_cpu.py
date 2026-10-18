import unittest

from task86_m3_eval import (
    M3_VLLM_HF_OVERRIDES,
    M3_CONFIG_METADATA_ONLY_FIELDS,
    EXPECTED_N20_EVAL_CORE_SHA256,
    M3EvalError,
    canonical_sha,
    expected_grid,
    validate_execution_plan_bindings,
    validate_m3_export_inventory,
    validate_config_pair,
    validate_frozen_grid,
)


class Task86M3EvalCpuTests(unittest.TestCase):
    def setUp(self):
        self.tasks = [f"task-{i}" for i in range(10)]
        self.entries = [
            {"order": i, "task_id": task, "seed": seed, "slot": slot}
            for i, (task, seed, slot) in enumerate(expected_grid(self.tasks))
        ]

    def test_exact_frozen_40_slot_grid_passes(self):
        validate_frozen_grid(self.entries, self.tasks)

    def test_reordered_entry_fails(self):
        entries = list(self.entries)
        entries[0], entries[1] = entries[1], entries[0]
        with self.assertRaises(M3EvalError):
            validate_frozen_grid(entries, self.tasks)

    def test_duplicate_slot_fails(self):
        entries = list(self.entries)
        entries[-1] = dict(entries[-2])
        with self.assertRaises(M3EvalError):
            validate_frozen_grid(entries, self.tasks)

    def test_task_set_must_be_ten_unique_ids(self):
        with self.assertRaises(M3EvalError):
            expected_grid(self.tasks[:-1])
        with self.assertRaises(M3EvalError):
            expected_grid([*self.tasks[:-1], self.tasks[0]])

    def test_only_known_fsdp_export_metadata_differences_are_allowed(self):
        m2 = {"model_type": "qwen3", "architectures": ["Qwen3ForCausalLM"], "torch_dtype": "bfloat16", "use_cache": True, "pad_token_id": None, "hidden_size": 4096}
        m3 = {"model_type": "qwen3", "architectures": ["FSDPQwen3ForCausalLM"], "torch_dtype": "float32", "use_cache": False, "pad_token_id": 151643, "hidden_size": 4096}
        differences = validate_config_pair(m2, m3)
        self.assertEqual(set(differences), M3_CONFIG_METADATA_ONLY_FIELDS)

    def test_unexpected_config_difference_fails(self):
        m2 = {"model_type": "qwen3", "architectures": ["Qwen3ForCausalLM"], "torch_dtype": "bfloat16", "use_cache": True, "pad_token_id": None, "hidden_size": 4096}
        m3 = {"model_type": "qwen3", "architectures": ["FSDPQwen3ForCausalLM"], "torch_dtype": "float32", "use_cache": False, "pad_token_id": 151643, "hidden_size": 8192}
        with self.assertRaises(M3EvalError):
            validate_config_pair(m2, m3)

    def test_m3_uses_native_qwen3_vllm_architecture_override(self):
        self.assertEqual(M3_VLLM_HF_OVERRIDES, {"architectures": ["Qwen3ForCausalLM"]})

    def test_n20_core_hash_is_a_pinned_sha256(self):
        self.assertEqual(EXPECTED_N20_EVAL_CORE_SHA256, "bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272")

    def test_execution_plan_canonical_self_hash_matches_three_receipts(self):
        plan = {"scope": "fixed", "rollouts": 80, "optimizer_updates": 5}
        plan["plan_sha256"] = canonical_sha(plan)
        self.assertEqual(
            validate_execution_plan_bindings(plan, [plan["plan_sha256"]] * 3),
            plan["plan_sha256"],
        )

    def test_execution_plan_rejects_mutation_or_mismatched_receipt(self):
        plan = {"scope": "fixed", "rollouts": 80, "optimizer_updates": 5}
        plan["plan_sha256"] = canonical_sha(plan)
        mutated = dict(plan, rollouts=160)
        with self.assertRaises(M3EvalError):
            validate_execution_plan_bindings(mutated, [plan["plan_sha256"]] * 3)
        with self.assertRaises(M3EvalError):
            validate_execution_plan_bindings(plan, [plan["plan_sha256"], "0" * 64, plan["plan_sha256"]])

    def test_exact_m3_export_inventory_passes(self):
        from task86_m3_eval import M3_EXPECTED_EXPORT_FILES

        rows = [
            {"path": path, "size_bytes": 5_000_000_000 if path.endswith(".safetensors") else 1, "sha256": "a" * 64}
            for path in sorted(M3_EXPECTED_EXPORT_FILES)
        ]
        total = sum(row["size_bytes"] for row in rows)
        validate_m3_export_inventory(rows, total)

    def test_m3_export_inventory_rejects_missing_or_unexpected_files(self):
        from task86_m3_eval import M3_EXPECTED_EXPORT_FILES

        rows = [
            {"path": path, "size_bytes": 5_000_000_000 if path.endswith(".safetensors") else 1, "sha256": "a" * 64}
            for path in sorted(M3_EXPECTED_EXPORT_FILES)
        ]
        total = sum(row["size_bytes"] for row in rows)
        with self.assertRaises(M3EvalError):
            validate_m3_export_inventory(rows[:-1], total)
        extra = [*rows, {"path": "untracked.bin", "size_bytes": 1, "sha256": "b" * 64}]
        with self.assertRaises(M3EvalError):
            validate_m3_export_inventory(extra, total + 1)


if __name__ == "__main__":
    unittest.main()
