from __future__ import annotations

import importlib.util
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "runtime/task118_posthoc_eval.py"
SPEC = importlib.util.spec_from_file_location("task118_posthoc_eval_test", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
task118 = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = task118
SPEC.loader.exec_module(task118)


def frozen_keys():
    return [
        (f"task-{i:02d}", seed, slot)
        for i in range(10)
        for seed, slot in ((311, 0), (311, 1), (313, 0), (313, 1))
    ]


class Task118IdentityAndPairingTests(unittest.TestCase):
    def test_cuda_visibility_gate_keeps_preflight_cpu_only_and_launch_gpu_ready(self):
        task118._validate_cuda_visibility(
            cpu_only=True, visible_devices="", device_count=0,
            cuda_available=False, cuda_initialized=False,
        )
        task118._validate_cuda_visibility(
            cpu_only=False, visible_devices=None, device_count=8,
            cuda_available=True, cuda_initialized=False,
        )
        with self.assertRaisesRegex(task118.Task118Error, "CPU-only preflight"):
            task118._validate_cuda_visibility(
                cpu_only=True, visible_devices="0,1,2,3,4,5,6,7", device_count=8,
                cuda_available=True, cuda_initialized=False,
            )
        with self.assertRaisesRegex(task118.Task118Error, "all eight authorized GPUs"):
            task118._validate_cuda_visibility(
                cpu_only=False, visible_devices="", device_count=0,
                cuda_available=False, cuda_initialized=False,
            )

    def _m3_harness_records(self):
        manifest = {"evaluation": {"seed": 311, "temperature": 0.6}}
        adapter_sha = "3bf806123707dfa024b0fca030186ddcec835bf5b1d0f0437ee0ebeb2048125a"
        expected_model = {
            "path": str(task118.M3_ROOT),
            "tree_sha256": task118.M3_TREE_SHA256,
            "config_sha256": task118.M3_CONFIG_SHA256,
        }
        started = {"evaluation_runtime": {
            "claim_sha256": task118.M3_CLAIM_SHA256,
            "task86_frozen_manifest_sha256": task118.FROZEN_MANIFEST_SHA256,
            "pinned_n20_evaluator_core_sha256": task118.N20_CORE_SHA256,
        }}
        preflight = {
            "status": "TASK86_M3_EVAL_PREFLIGHT_PASS_NO_MODEL_CALL",
            "condition": "TASK86_M3_M2_AFTER_FIVE_GRPO_UPDATES",
            "evaluation_manifest_sha256": task118.FROZEN_MANIFEST_SHA256,
            "evaluator_harness_sha256": task118.HARNESS_SHA256,
            "evaluator_script_sha256": task118.HARNESS_SHA256,
            "n20_eval_core_sha256": task118.N20_CORE_SHA256,
            "m3_adapter_sha256": adapter_sha,
            "model": expected_model,
            "evaluation_settings_sha256": task118.canonical_sha(manifest["evaluation"]),
        }
        claim = {
            "status": "TASK86_M3_EVAL_CLAIM_CONSUMED",
            "condition": preflight["condition"],
            "evaluation_manifest_sha256": task118.FROZEN_MANIFEST_SHA256,
            "evaluator_harness_sha256": task118.HARNESS_SHA256,
            "evaluator_core_sha256": task118.N20_CORE_SHA256,
            "m3_adapter_sha256": adapter_sha,
            "model": expected_model,
            "preflight_sha256": task118.M3_PREFLIGHT_SHA256,
        }
        return started, manifest, preflight, claim

    def test_historical_m3_harness_can_be_proven_from_preflight_and_claim(self):
        started, manifest, preflight, claim = self._m3_harness_records()
        proof = task118._validate_historical_m3_harness_records(
            started, manifest, preflight, claim, task118.M3_PREFLIGHT_SHA256,
        )
        self.assertEqual(proof["evaluator_harness_sha256"], task118.HARNESS_SHA256)
        self.assertIn("RUN_STARTED omitted", proof["binding_source"])

    def test_historical_m3_harness_rejects_sidecar_mismatch(self):
        started, manifest, preflight, claim = self._m3_harness_records()
        claim["evaluator_harness_sha256"] = "0" * 64
        with self.assertRaisesRegex(task118.Task118Error, "binding did not pass"):
            task118._validate_historical_m3_harness_records(
                started, manifest, preflight, claim, task118.M3_PREFLIGHT_SHA256,
            )

    def test_historical_m3_harness_rejects_embedded_conflict(self):
        started, manifest, preflight, claim = self._m3_harness_records()
        started["evaluation_runtime"]["task86_harness_sha256"] = "0" * 64
        with self.assertRaisesRegex(task118.Task118Error, "binding did not pass"):
            task118._validate_historical_m3_harness_records(
                started, manifest, preflight, claim, task118.M3_PREFLIGHT_SHA256,
            )

    def test_historical_m3_harness_rejects_preflight_file_hash_mismatch(self):
        started, manifest, preflight, claim = self._m3_harness_records()
        with self.assertRaisesRegex(task118.Task118Error, "binding did not pass"):
            task118._validate_historical_m3_harness_records(
                started, manifest, preflight, claim, "0" * 64,
            )

    def test_exact_40_slot_grid_is_unique_and_ordered(self):
        keys = frozen_keys()
        self.assertEqual(len(keys), 40)
        self.assertEqual(len(set(keys)), 40)
        self.assertEqual(keys[0], ("task-00", 311, 0))
        self.assertEqual(keys[-1], ("task-09", 313, 1))

    def test_pair_counts_preserve_all_four_cells(self):
        keys = frozen_keys()
        left = {key: int(i < 20) for i, key in enumerate(keys)}
        right = {key: int(i < 20 or 20 <= i < 23) for i, key in enumerate(keys)}
        self.assertEqual(task118.pair_counts(left, right), {
            "both_success": 20, "m0_only": 0, "m2_only": 3, "both_fail": 17,
        })

    def test_pair_counts_name_m3_only_cell_correctly(self):
        keys = frozen_keys()
        m0 = {key: int(i < 20) for i, key in enumerate(keys)}
        m3 = {key: int(i < 16 or 20 <= i < 28) for i, key in enumerate(keys)}
        self.assertEqual(task118.pair_counts(m0, m3, "M0", "M3"), {
            "both_success": 16, "m0_only": 4, "m3_only": 8, "both_fail": 12,
        })

    def test_accepted_historical_m0_m2_m3_pairings_pass_as_a_set(self):
        keys = frozen_keys()
        maps = {
            "M0": {key: int(i < 20) for i, key in enumerate(keys)},
            "M2": {key: int(i < 9) for i, key in enumerate(keys)},
            "M3": {key: int(i < 16 or 20 <= i < 28) for i, key in enumerate(keys)},
        }
        task118._validate_historical_summaries_and_maps({"baselines": {"baseline_trajectory_maps": maps}})

    def test_pair_counts_reject_different_slot_sets(self):
        left = {frozen_keys()[0]: 1}
        right = {frozen_keys()[1]: 1}
        with self.assertRaisesRegex(task118.Task118Error, "identical slot keys"):
            task118.pair_counts(left, right)

    def test_transition_rows_use_explicit_comparator_candidate_columns(self):
        keys = frozen_keys()
        candidate = {key: int(i < 22) for i, key in enumerate(keys)}
        comparator = {key: int(i < 20) for i, key in enumerate(keys)}
        rows = task118.build_transition_rows({"M0": comparator, "candidate": candidate}, "candidate", ("M0",))
        self.assertEqual(rows, [{
            "candidate": "candidate", "comparator": "M0", "both_success": 20,
            "comparator_only": 0, "candidate_only": 2, "both_fail": 18,
        }])
        self.assertEqual(set(rows[0]), {"candidate", "comparator", "both_success", "comparator_only", "candidate_only", "both_fail"})

    def test_completed_summary_matches_verifier_rewards(self):
        rewards = {key: int(i < 17) for i, key in enumerate(frozen_keys())}
        summary = {
            "status": task118.SUMMARY_STATUS, "completed_trajectories": 40,
            "model_calls": 201, "success_count": 17, "success_rate": 17 / 40,
        }
        self.assertEqual(task118.validate_completed_summary(summary, rewards), 201)

    def test_completed_summary_rejects_mismatched_counts_and_nan(self):
        rewards = {key: int(i < 17) for i, key in enumerate(frozen_keys())}
        summary = {
            "status": task118.SUMMARY_STATUS, "completed_trajectories": 40,
            "model_calls": 201, "success_count": 18, "success_rate": 18 / 40,
        }
        with self.assertRaisesRegex(task118.Task118Error, "disagree"):
            task118.validate_completed_summary(summary, rewards)
        summary["success_count"] = 17
        summary["success_rate"] = math.nan
        with self.assertRaisesRegex(task118.Task118Error, "disagree"):
            task118.validate_completed_summary(summary, rewards)

    def test_completed_summary_rejects_request_budget_overflow(self):
        rewards = {key: int(i < 17) for i, key in enumerate(frozen_keys())}
        summary = {
            "status": task118.SUMMARY_STATUS, "completed_trajectories": 40,
            "model_calls": 321, "success_count": 17, "success_rate": 17 / 40,
        }
        with self.assertRaisesRegex(task118.Task118Error, "320-request"):
            task118.validate_completed_summary(summary, rewards)

    def test_historical_trajectory_rows_require_exact_key_order(self):
        keys = frozen_keys()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "trajectories.jsonl"
            path.write_text("".join(json.dumps({"task_id": t, "eval_seed": s, "eval_slot": p, "reward": 1}) + "\n" for t, s, p in keys))
            result = task118._load_historical_trajectories(path, task118.sha256_file(path), keys)
            self.assertEqual(len(result), 40)
            self.assertEqual(sum(result.values()), 40)

    def test_historical_trajectory_rows_reject_wrong_file_hash(self):
        keys = frozen_keys()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "trajectories.jsonl"
            path.write_text("{}\n")
            with self.assertRaisesRegex(task118.Task118Error, "missing or changed"):
                task118._load_historical_trajectories(path, "0" * 64, keys)

    def test_historical_trajectory_rows_reject_duplicate_or_missing_slot(self):
        keys = frozen_keys()
        bad = keys.copy()
        bad[-1] = bad[-2]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "trajectories.jsonl"
            path.write_text("".join(json.dumps({"task_id": t, "eval_seed": s, "eval_slot": p, "reward": 0}) + "\n" for t, s, p in bad))
            with self.assertRaisesRegex(task118.Task118Error, "key/order mismatch"):
                task118._load_historical_trajectories(path, task118.sha256_file(path), keys)

    def test_historical_trajectory_rows_reject_nonbinary_reward(self):
        keys = frozen_keys()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "trajectories.jsonl"
            rows = [{"task_id": t, "eval_seed": s, "eval_slot": p, "reward": 0} for t, s, p in keys]
            rows[2]["reward"] = 0.5
            path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            with self.assertRaisesRegex(task118.Task118Error, "not binary"):
                task118._load_historical_trajectories(path, task118.sha256_file(path), keys)

    def test_inventory_is_deterministic_and_hashes_contents(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve() / "model"
            root.mkdir()
            (root / "config.json").write_text("{}\n")
            (root / "weights.safetensors").write_bytes(b"weights")
            first = task118.inventory(root)
            second = task118.inventory(root)
            self.assertEqual(first, second)
            self.assertEqual([row["path"] for row in first[1]], ["config.json", "weights.safetensors"])

    def test_sha256_helper_accepts_module_style_string_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "module.py"
            path.write_text("value = 1\n")
            self.assertEqual(task118.sha256_file(path), task118.sha256_file(str(path)))

    def test_fixed_interpreter_check_accepts_samefile_symlink_but_not_wrong_path(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            real = root / "python-real"
            link = root / "python"
            real.write_text("runtime")
            link.symlink_to(real)
            task118.validate_fixed_python_executable(str(link), link)
            with self.assertRaisesRegex(task118.Task118Error, "fixed Task86 Python executable path"):
                task118.validate_fixed_python_executable(str(real), link)

    def test_historical_harness_binding_accepts_only_known_task86_field_names(self):
        digest = task118.HARNESS_SHA256
        self.assertEqual(task118.historical_task86_harness_sha({"task86_harness_sha256": digest}), digest)
        self.assertEqual(task118.historical_task86_harness_sha({"task86_paired_harness_sha256": digest}), digest)
        self.assertIsNone(task118.historical_task86_harness_sha({"other": digest}))

    def test_inventory_rejects_symlinked_model_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve() / "real"
            root.mkdir()
            link = Path(temp) / "link"
            link.symlink_to(root, target_is_directory=True)
            with self.assertRaisesRegex(task118.Task118Error, "real directory"):
                task118.inventory(link)

    def test_claim_like_json_creation_is_exclusive(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "receipt.json"
            task118.write_exclusive_json(path, {"status": "first"})
            with self.assertRaises(FileExistsError):
                task118.write_exclusive_json(path, {"status": "overwrite"})
            self.assertEqual(json.loads(path.read_text())["status"], "first")


if __name__ == "__main__":
    unittest.main(verbosity=2)
