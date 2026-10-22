from __future__ import annotations

import hashlib
import importlib.util
import csv
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
RUNTIME = Path(__file__).parents[1] / "runtime/task121_posthoc_validator.py"
SPEC = importlib.util.spec_from_file_location("task121_posthoc_validator", RUNTIME)
assert SPEC is not None and SPEC.loader is not None
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)

FIXTURE_PATH = Path(__file__).parents[1] / "evidence/TASK121_FROZEN_BASELINE_HELPER_OUTPUT.json"
TRAJECTORIES_PATH = ROOT / "handoff/task120/evidence/final_run/trajectories.jsonl"
TRAJECTORIES_SHA256 = "4ef9b5f54ee1d889ca9b0b6b8126a8daec3726de78e3c8c148cfc3c382084e56"
PAIRED_CSV_PATH = Path(__file__).parents[1] / "TASK121_PAIRED_TASK_ANALYSIS.csv"
VERDICT_PATH = Path(__file__).parents[1] / "TASK121_POSTHOC_DEV40_VERDICT.json"


def frozen_inputs():
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    tasks = fixture["manifest_projection"]["heldout_eval_task_ids"]
    seed_slots = fixture["manifest_projection"]["seed_slot_order"]
    manifest_entries = [
        {"task_id": task_id, "seed": seed, "slot": slot}
        for task_id in tasks
        for seed, slot in seed_slots
    ]
    # Lossless expansion of _historical_baselines()'s actual list-of-lists return.
    helper_ordered_keys = [list(row) for row in fixture["helper_projection"]["ordered_slot_keys"]]
    return fixture, manifest_entries, helper_ordered_keys


class Task121FrozenEvidenceTests(unittest.TestCase):
    def test_task120_real_file_and_frozen_helper_projection_reconcile(self):
        fixture, manifest_entries, helper_keys = frozen_inputs()
        self.assertEqual(fixture["source"]["task118_runner_sha256"], "5c7d885b850361ceac7717e80a886d1e599df0afe9dc5f23a01b179c0a7e856d")
        self.assertEqual(fixture["source"]["manifest_sha256"], "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4")
        keys = validator.validate_key_contract(manifest_entries, helper_keys)
        canonical = json.dumps(keys, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        self.assertEqual(hashlib.sha256(canonical).hexdigest(), fixture["source"]["ordered_slot_keys_sha256"])
        rewards_by_model = fixture["helper_projection"]["baseline_reward_bits_in_helper_key_order"]
        self.assertEqual({name: bits.count("1") for name, bits in rewards_by_model.items()}, {"M0": 20, "M2": 9, "M3": 24})
        raw = TRAJECTORIES_PATH.read_bytes()
        rewards, counts = validator.validate_trajectory_jsonl(
            raw, expected_sha256=TRAJECTORIES_SHA256, expected_keys=keys
        )
        self.assertEqual(counts, {"jsonl_rows": 41, "metadata_rows": 1, "trajectory_rows": 40, "successes": 28})
        self.assertEqual(sum(rewards.values()), 28)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), TRAJECTORIES_SHA256)

    def test_list_and_tuple_keys_normalize_from_actual_helper_output(self):
        _, manifest_entries, helper_keys = frozen_inputs()
        manifest_keys = validator.validate_key_contract(manifest_entries, helper_keys)
        self.assertEqual(manifest_keys, [validator.normalize_key(key) for key in helper_keys])
        self.assertEqual(validator.normalize_key(helper_keys[0]), manifest_keys[0])
        self.assertEqual(validator.normalize_key(tuple(helper_keys[0])), manifest_keys[0])

    def test_key_normalizer_rejects_wrong_shape_and_types(self):
        for key in ("task,311,0", ["task", 311], ["task", True, 0], ["task", 311, 0.0], ["", 311, 0]):
            with self.subTest(key=key), self.assertRaises(validator.Task121ValidationError):
                validator.normalize_key(key)

    def test_manifest_helper_order_mismatch_is_rejected(self):
        _, manifest_entries, helper_keys = frozen_inputs()
        helper_keys[0], helper_keys[1] = helper_keys[1], helper_keys[0]
        with self.assertRaisesRegex(validator.Task121ValidationError, "manifest order"):
            validator.validate_key_contract(manifest_entries, helper_keys)

    def test_duplicate_or_missing_manifest_slot_is_rejected(self):
        _, manifest_entries, helper_keys = frozen_inputs()
        with self.assertRaisesRegex(validator.Task121ValidationError, "40 unique"):
            validator.validate_key_contract(manifest_entries[:-1], helper_keys[:-1])
        bad_entries = list(manifest_entries)
        bad_entries[-1] = dict(bad_entries[-2])
        with self.assertRaisesRegex(validator.Task121ValidationError, "40 unique"):
            validator.validate_key_contract(bad_entries, helper_keys)

    def test_file_created_metadata_is_filtered_not_counted_as_trajectory(self):
        fixture, manifest_entries, helper_keys = frozen_inputs()
        keys = validator.validate_key_contract(manifest_entries, helper_keys)
        rows = [{"event": "file_created"}]
        rows.extend({"task_id": task, "eval_seed": seed, "eval_slot": slot, "reward": int(i < 28)}
                    for i, (task, seed, slot) in enumerate(keys))
        raw = ("\n".join(json.dumps(row) for row in rows) + "\n").encode()
        rewards, counts = validator.validate_trajectory_jsonl(
            raw, expected_sha256=hashlib.sha256(raw).hexdigest(), expected_keys=keys
        )
        self.assertEqual(counts["jsonl_rows"], 41)
        self.assertEqual(counts["metadata_rows"], 1)
        self.assertEqual(counts["trajectory_rows"], 40)
        self.assertEqual(sum(rewards.values()), 28)

    def test_reordered_missing_and_duplicate_trajectory_slots_fail(self):
        _, manifest_entries, helper_keys = frozen_inputs()
        keys = validator.validate_key_contract(manifest_entries, helper_keys)
        for bad_keys in (list(reversed(keys)), keys[:-1], keys[:-1] + [keys[-2]]):
            raw = ("\n".join(json.dumps({"task_id": t, "eval_seed": s, "eval_slot": p, "reward": 0})
                               for t, s, p in bad_keys) + "\n").encode()
            with self.subTest(key_count=len(bad_keys)), self.assertRaisesRegex(validator.Task121ValidationError, "key/order mismatch"):
                validator.validate_trajectory_jsonl(raw, expected_sha256=hashlib.sha256(raw).hexdigest(), expected_keys=keys)

    def test_nonbinary_rewards_fail_closed(self):
        _, manifest_entries, helper_keys = frozen_inputs()
        keys = validator.validate_key_contract(manifest_entries, helper_keys)
        for invalid in (True, 0.0, 2, -1):
            rows = [{"task_id": t, "eval_seed": s, "eval_slot": p, "reward": 0} for t, s, p in keys]
            rows[2]["reward"] = invalid
            raw = ("\n".join(json.dumps(row) for row in rows) + "\n").encode()
            with self.subTest(reward=invalid), self.assertRaisesRegex(validator.Task121ValidationError, "binary integer"):
                validator.validate_trajectory_jsonl(raw, expected_sha256=hashlib.sha256(raw).hexdigest(), expected_keys=keys)

    def test_metadata_must_be_unique_and_precede_trajectories(self):
        _, manifest_entries, helper_keys = frozen_inputs()
        keys = validator.validate_key_contract(manifest_entries, helper_keys)
        sample = {"task_id": keys[0][0], "eval_seed": keys[0][1], "eval_slot": keys[0][2], "reward": 0}
        for rows in ([sample, {"event": "file_created"}], [{"event": "file_created"}, {"event": "file_created"}]+[sample]):
            raw = ("\n".join(json.dumps(row) for row in rows) + "\n").encode()
            with self.subTest(rows=rows), self.assertRaises(validator.Task121ValidationError):
                validator.validate_trajectory_jsonl(raw, expected_sha256=hashlib.sha256(raw).hexdigest(), expected_keys=keys)

    def test_trajectory_file_sha_mismatch_is_rejected(self):
        raw = TRAJECTORIES_PATH.read_bytes()
        _, manifest_entries, helper_keys = frozen_inputs()
        keys = validator.validate_key_contract(manifest_entries, helper_keys)
        with self.assertRaisesRegex(validator.Task121ValidationError, "SHA256 mismatch"):
            validator.validate_trajectory_jsonl(raw, expected_sha256="0" * 64, expected_keys=keys)

    def test_paired_csv_matches_candidate_and_frozen_baseline_maps(self):
        _, manifest_entries, helper_keys = frozen_inputs()
        keys = validator.validate_key_contract(manifest_entries, helper_keys)
        rewards, _ = validator.validate_trajectory_jsonl(
            TRAJECTORIES_PATH.read_bytes(), expected_sha256=TRAJECTORIES_SHA256, expected_keys=keys
        )
        fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        baselines = {
            name: {key: int(bit) for key, bit in zip(keys, bits, strict=True)}
            for name, bits in fixture["helper_projection"]["baseline_reward_bits_in_helper_key_order"].items()
        }
        with PAIRED_CSV_PATH.open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 40)
        self.assertEqual(
            [(r["task_id"], int(r["seed"]), int(r["slot"])) for r in rows], keys
        )
        for row in rows:
            key = (row["task_id"], int(row["seed"]), int(row["slot"]))
            self.assertEqual(int(row["candidate_reward"]), rewards[key])
            for model, field in (("M0", "M0_reward"), ("M2", "old_M2_reward"), ("M3", "M3_reward")):
                self.assertEqual(int(row[field]), baselines[model][key])

    def test_machine_verdict_preserves_failure_and_posthoc_boundary(self):
        verdict = json.loads(VERDICT_PATH.read_text(encoding="utf-8"))
        self.assertEqual(verdict["schema"], "TASK121_POSTHOC_DEV40_VERDICT_V1")
        self.assertEqual(verdict["verdict"], "POSTHOC_EVAL_DATA_ACCEPTED")
        self.assertEqual(verdict["task120_runner_status"], "FAILED / ONE_SHOT_CONSUMED")
        self.assertFalse(verdict["task120_completion_receipt_exists"])
        self.assertEqual(verdict["trajectory_audit"]["jsonl_rows_including_metadata"], 41)
        self.assertEqual(verdict["trajectory_audit"]["actual_trajectory_rows"], 40)
        self.assertEqual(verdict["trajectory_audit"]["successes"], 28)
        self.assertEqual(verdict["runtime_aggregates"]["summary_generation_requests"], 172)


if __name__ == "__main__":
    unittest.main(verbosity=2)
