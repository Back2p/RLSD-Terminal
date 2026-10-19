import unittest

from task91_train_feedback_audit import analyze_run, compare_runs


class Task91TrainFeedbackAuditTests(unittest.TestCase):
    def make_trajectory(self, rollout_id, reward, observations, seeds=(1, 2)):
        turns = []
        for index, observation in enumerate(observations):
            turns.append(
                {
                    "observation_text": observation,
                    "action_text": f"action-{index}",
                    "environment_action_text": "" if "Could not parse" in observation else f"cmd-{index}",
                }
            )
        return {
            "rollout_id": rollout_id,
            "task_id": "train-task-a",
            "terminal_reward": reward,
            "metadata": {"schedule_update": 1, "sample_index": 0, "rollout_sampling_seeds": list(seeds)},
            "turns": turns,
        }

    def test_generic_missing_workdir_warning_is_not_command_not_found(self):
        trajectory = self.make_trajectory("r1", 0, ["WARNING: chdir /mnt/data/ywj: no such file or directory"])
        result = analyze_run("fixture", "fixture.jsonl", [{"global_step": 1, "trajectories": [trajectory]}], "0" * 64, 1)
        self.assertEqual(result["signals"]["shell_command_not_found"]["matched_rollouts"], 0)

    def test_parser_rejection_is_aggregated_without_using_reward_as_trigger(self):
        trajectories = [
            self.make_trajectory("r1", 1, ["Could not parse a single <command>...</command> or <action>done</action>", "ok"]),
            self.make_trajectory("r2", 0, ["Could not parse a single <command>...</command> or <action>done</action>"]),
        ]
        result = analyze_run("fixture", "fixture.jsonl", [{"global_step": 1, "trajectories": trajectories}], "0" * 64, 1)
        signal = result["signals"]["parser_rejection"]
        self.assertEqual(signal["matched_rollouts"], 2)
        self.assertEqual(signal["matched_rollout_terminal_reward_counts"], {"0": 1, "1": 1})
        self.assertEqual(signal["matched_turns_with_empty_environment_action"], 2)
        self.assertEqual(signal["matched_turns_followed_by_later_nonempty_environment_action"], 1)

    def test_schedule_key_overlap_is_not_called_identical_rollout(self):
        left_t = self.make_trajectory("left", 1, ["a"], seeds=(1, 2))
        right_t = self.make_trajectory("right", 0, ["b"], seeds=(9, 10))
        left = analyze_run("left", "left.jsonl", [{"global_step": 1, "trajectories": [left_t]}], "0" * 64, 1)
        right = analyze_run("right", "right.jsonl", [{"global_step": 1, "trajectories": [right_t]}], "1" * 64, 1)
        comparison = compare_runs(left, right)
        self.assertEqual(comparison["common_task_update_sample_keys"], 1)
        self.assertEqual(comparison["identical_rollout_sampling_seed_sequences"], 0)
        self.assertEqual(comparison["identical_full_action_observation_transcript_hashes"], 0)


if __name__ == "__main__":
    unittest.main()
