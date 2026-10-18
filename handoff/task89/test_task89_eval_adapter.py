from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


SOURCE = Path(__file__).with_name("task89_eval_adapter.py")
SPEC = importlib.util.spec_from_file_location("task89_eval_adapter_test_subject", SOURCE)
assert SPEC is not None and SPEC.loader is not None
ADAPTER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ADAPTER)


def schedule_fixture():
    groups = []
    rollouts = []
    for update in range(1, 6):
        group = [{"schedule_update": update, "task_id": f"task-{update}-{slot}"} for slot in range(4)]
        groups.append(group)
        for task in group:
            for sample in range(4):
                rollouts.append({
                    "rollout_id": f"rollout-{update}-{task['task_id']}-{sample}",
                    "schedule_update": update,
                    "task_id": task["task_id"],
                    "sample_index": sample,
                })
    return groups, rollouts


class Task89EvalAdapterTests(unittest.TestCase):
    def test_training_rollout_slots_match_five_update_schedule(self):
        groups, rollouts = schedule_fixture()
        ADAPTER.validate_task89_rollout_events(rollouts, groups)

    def test_duplicate_rollout_uid_fails_closed(self):
        groups, rollouts = schedule_fixture()
        rollouts[-1]["rollout_id"] = rollouts[0]["rollout_id"]
        with self.assertRaises(ADAPTER.M3EvalError):
            ADAPTER.validate_task89_rollout_events(rollouts, groups)

    def test_missing_or_reused_schedule_slot_fails_closed(self):
        groups, rollouts = schedule_fixture()
        rollouts.pop()
        with self.assertRaises(ADAPTER.M3EvalError):
            ADAPTER.validate_task89_rollout_events(rollouts, groups)

    def test_extra_training_task_in_update_fails_closed(self):
        groups, rollouts = schedule_fixture()
        groups[0][0]["task_id"] = "not-in-the-frozen-loader-group"
        with self.assertRaises(ADAPTER.M3EvalError):
            ADAPTER.validate_task89_rollout_events(rollouts, groups)

    def test_only_fsdps_architecture_label_may_differ(self):
        base = {"model_type": "qwen3", "architectures": ["Qwen3ForCausalLM"], "hidden_size": 4096}
        candidate = {"model_type": "qwen3", "architectures": ["FSDPQwen3ForCausalLM"], "hidden_size": 4096}
        differences = ADAPTER.validate_config_pair(base, candidate)
        self.assertEqual(set(differences), {"architectures"})

    def test_scientific_config_difference_fails_closed(self):
        base = {"model_type": "qwen3", "architectures": ["Qwen3ForCausalLM"], "hidden_size": 4096}
        candidate = {"model_type": "qwen3", "architectures": ["FSDPQwen3ForCausalLM"], "hidden_size": 2048}
        with self.assertRaises(ADAPTER.M3EvalError):
            ADAPTER.validate_config_pair(base, candidate)

    def test_frozen_eval_paths_are_task89_only(self):
        self.assertIn("task89_m3_lr3e7_20261019", str(ADAPTER.STATUS_ROOT))
        self.assertIn("task89_m3_lr3e7_20261019", str(ADAPTER.RUN_ROOT))
        self.assertIn("TASK89_EVAL_CLAIM.json", str(ADAPTER.CLAIM_PATH))
        self.assertEqual(ADAPTER.EXPECTED_FROZEN_EVAL_MANIFEST_SHA256,
                         "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4")
        self.assertEqual(ADAPTER.MAX_TRAJECTORIES, 40)
        self.assertEqual(ADAPTER.MAX_MODEL_CALLS, 320)


if __name__ == "__main__":
    unittest.main()
