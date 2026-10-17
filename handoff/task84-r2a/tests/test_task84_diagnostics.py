import ast
import array
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "candidate" / "skyrl_train"))

import task84_diagnostics as diag  # noqa: E402


def valid_rollout_kwargs(**overrides):
    values = {
        "rollout_uid": "r-valid",
        "task_id": "t-valid",
        "update": 1,
        "training_prompt_ids": [1, 2],
        "training_response_ids": [10, 11, 90],
        "expected_training_response_ids": [10, 11, 90],
        "response_mask": [1, 1, 1],
        "loss_mask": [1, 1, 0],
        "turn_span_mapping_valid": True,
        "template_mirror_exact": True,
        "rendered_token_ids_equal_training_response": True,
        "template_mapping_error": None,
        "independent_region_mapping_status": "PASS",
        "token_regions": [
            {"region": "action", "turn_index": 0},
            {"region": "action", "turn_index": 0},
            {"region": "observation", "turn_index": 0},
        ],
        "turns": [
            {
                "turn_index": 0,
                "action_start": 0,
                "action_end": 2,
                "sampled_token_ids": [10, 11],
                "sampling_prompt_token_ids": [1, 2],
            }
        ],
        "old_logprobs": [-1.0, -2.0, -3.0],
        "current_logprobs": [-1.1, -2.1, -3.1],
        "reference_logprobs": [-1.2, -2.2, -3.2],
        "require_reference_logprobs": True,
    }
    values.update(overrides)
    return values


class AlignmentTests(unittest.TestCase):
    def test_exact_sampled_training_identity_and_masks(self):
        result = diag.alignment_summary([8, 9, 10], [8, 9, 10], [1, 1, 0], [1, 1, 0])
        self.assertTrue(result["pass"])
        self.assertEqual(result["loss_mask_count"], 2)

    def test_reports_retokenization_mismatch_without_hiding_it(self):
        result = diag.alignment_summary([8, 9, 10], [8, 99, 10], [1, 1, 1], [1, 1, 1])
        self.assertFalse(result["pass"])
        self.assertEqual(result["sampled_id_mismatch_positions"], [1])

    def test_reports_sampled_training_length_mismatch(self):
        result = diag.alignment_summary([8, 9], [8, 9, 10], [1, 1, 1], [1, 1, 1])
        self.assertFalse(result["pass"])
        self.assertFalse(result["sampled_training_length_equal"])

    def test_loss_mask_outside_response_is_failure(self):
        result = diag.alignment_summary([1, 2], [1, 2], [1, 0], [1, 1])
        self.assertFalse(result["pass"])
        self.assertEqual(result["response_loss_mask_violations"], [1])

    def test_token_events_bind_uid_turn_position_and_all_logprobs(self):
        summary, events = diag.token_events(
            rollout_uid="uid-a",
            task_id="task-a",
            update=3,
            sampled_response_ids=[11, 12, 13],
            training_response_ids=[11, 12, 13],
            response_mask=[1, 1, 1],
            loss_mask=[1, 1, 0],
            turns=[
                {
                    "turn_index": 0,
                    "action_start": 0,
                    "action_end": 2,
                    "observation_start": 2,
                    "observation_end": 3,
                    "sampled_token_ids": [11, 12],
                }
            ],
            old_logprobs=[-1, -2, -3],
            current_logprobs=[-1.1, -2.1, -3.1],
            reference_logprobs=[-1.2, -2.2, -3.2],
            behavior_logprobs=[-0.8, -1.8, -2.8],
        )
        self.assertTrue(summary["pass"])
        self.assertEqual(events[1]["rollout_uid"], "uid-a")
        self.assertEqual(events[1]["turn_index"], 0)
        self.assertEqual(events[1]["token_position"], 1)
        self.assertEqual(events[1]["sampled_token_id"], 12)
        self.assertEqual(events[1]["old_logprob"], -2.0)
        self.assertEqual(events[1]["current_logprob"], -2.1)
        self.assertEqual(events[1]["reference_logprob"], -2.2)
        self.assertEqual(events[1]["behavior_logprob"], -1.8)
        self.assertEqual(events[2]["region"], "observation")
        self.assertIsNone(events[2]["sampled_token_id"])

    def test_rollout_token_records_join_turn_spans_and_all_logprob_views(self):
        summary, events = diag.rollout_token_records(
            rollout_uid="r-1",
            task_id="t-1",
            update=1,
            training_response_ids=[10, 11, 90, 20],
            response_mask=[1, 1, 1, 1],
            loss_mask=[1, 1, 0, 1],
            token_regions=[
                {"region": "action", "turn_index": 0},
                {"region": "action", "turn_index": 0},
                {"region": "observation", "turn_index": 0},
                {"region": "action", "turn_index": 1},
            ],
            turns=[
                {"turn_index": 0, "action_start": 0, "action_end": 2, "sampled_token_ids": [10, 11]},
                {"turn_index": 1, "action_start": 3, "action_end": 4, "sampled_token_ids": [21]},
            ],
            old_logprobs=[-1.0, -2.0, -3.0, -4.0],
            current_logprobs=[-1.1, -2.1, -3.1, -4.1],
            reference_logprobs=[-1.2, -2.2, -3.2, -4.2],
            policy_version=0,
            ppo_pass=0,
        )
        self.assertFalse(summary["pass"])
        self.assertTrue(summary["turn_identity_checks"][0]["pass"])
        self.assertFalse(summary["turn_identity_checks"][1]["pass"])
        self.assertEqual(events[2]["region"], "observation")
        self.assertIsNone(events[2]["sampled_token_id"])
        self.assertEqual(events[3]["sampled_token_id"], 21)
        self.assertEqual(events[3]["training_token_id"], 20)
        self.assertFalse(events[3]["sampled_token_matches_training"])
        self.assertEqual(events[0]["old_logprob"], -1.0)
        self.assertEqual(events[0]["reference_logprob"], -1.2)

    def test_rollout_records_verify_each_sampling_context_and_masked_ppo_ratio(self):
        summary, events = diag.rollout_token_records(
            rollout_uid="r-context",
            task_id="t-context",
            update=1,
            training_prompt_ids=[1, 2],
            training_response_ids=[10, 11, 90, 20],
            expected_training_response_ids=[10, 11, 90, 20],
            response_mask=[1, 1, 1, 1],
            loss_mask=[1, 1, 0, 1],
            token_regions=[
                {"region": "action", "turn_index": 0},
                {"region": "action", "turn_index": 0},
                {"region": "observation", "turn_index": 0},
                {"region": "action", "turn_index": 1},
            ],
            turns=[
                {
                    "turn_index": 0,
                    "action_start": 0,
                    "action_end": 2,
                    "sampled_token_ids": [10, 11],
                    "sampling_prompt_token_ids": [1, 2],
                },
                {
                    "turn_index": 1,
                    "action_start": 3,
                    "action_end": 4,
                    "sampled_token_ids": [20],
                    "sampling_prompt_token_ids": [1, 2, 10, 11, 90],
                },
            ],
            old_logprobs=[-1.0, -1.0, -1.0, -1.0],
            current_logprobs=[-0.5, -0.5, 5.0, -0.5],
            reference_logprobs=[-1.2, -1.2, -1.2, -1.2],
            advantages=[1.0, 1.0, -1.0, 1.0],
            clip_eps_low=0.2,
            clip_eps_high=0.2,
            turn_span_mapping_valid=True,
            template_mirror_exact=True,
            rendered_token_ids_equal_training_response=True,
            template_mapping_error=None,
            independent_region_mapping_status="PASS",
        )
        self.assertTrue(summary["pass"])
        self.assertTrue(summary["all_turn_contexts_equal"])
        self.assertEqual(
            [row["sampling_prompt_equals_training_prefix_before_action"] for row in summary["turn_context_identity_checks"]],
            [True, True],
        )
        self.assertTrue(events[0]["ppo_ratio_outside_clip"])
        self.assertFalse(events[2]["loss_mask"])
        self.assertEqual(events[2]["ppo_raw_log_ratio"], 6.0)
        self.assertEqual(events[2]["ppo_effective_log_ratio_after_loss_mask"], 0.0)
        self.assertEqual(events[2]["ppo_ratio"], 1.0)
        self.assertFalse(events[2]["ppo_ratio_outside_clip"])

    def test_rollout_context_mismatch_is_not_repaired_by_token_match(self):
        summary, _ = diag.rollout_token_records(
            rollout_uid="r-context-mismatch",
            task_id="t-context-mismatch",
            update=1,
            training_prompt_ids=[1],
            training_response_ids=[2],
            response_mask=[1],
            loss_mask=[1],
            token_regions=[{"region": "action", "turn_index": 0}],
            turns=[
                {
                    "turn_index": 0,
                    "action_start": 0,
                    "action_end": 1,
                    "sampled_token_ids": [2],
                    "sampling_prompt_token_ids": [1, 99],
                }
            ],
        )
        self.assertTrue(summary["turn_identity_checks"][0]["pass"])
        self.assertFalse(summary["all_turn_contexts_equal"])
        self.assertFalse(summary["pass"])

    def test_observation_token_cannot_enter_actor_loss_even_when_response_mask_is_one(self):
        args = valid_rollout_kwargs(loss_mask=[1, 1, 1])
        summary, _ = diag.rollout_token_records(**args)
        self.assertEqual(summary["loss_mask_outside_validated_action_span_or_wrong_region"], [2])
        self.assertFalse(summary["token_identity_pass"])
        self.assertFalse(summary["pass"])

    def test_template_token_cannot_enter_actor_loss_even_inside_response_axis(self):
        args = valid_rollout_kwargs(
            loss_mask=[1, 1, 1],
            token_regions=[
                {"region": "action", "turn_index": 0},
                {"region": "action", "turn_index": 0},
                {"region": "template", "turn_index": 0},
            ],
        )
        summary, _ = diag.rollout_token_records(**args)
        self.assertEqual(summary["loss_mask_outside_validated_action_span_or_wrong_region"], [2])
        self.assertFalse(summary["token_identity_pass"])
        self.assertFalse(summary["pass"])

    def test_prompt_token_cannot_enter_actor_loss_even_if_present_on_response_axis(self):
        args = valid_rollout_kwargs(
            loss_mask=[1, 1, 1],
            token_regions=[
                {"region": "action", "turn_index": 0},
                {"region": "action", "turn_index": 0},
                {"region": "context", "turn_index": None},
            ],
        )
        summary, _ = diag.rollout_token_records(**args)
        self.assertEqual(summary["loss_mask_outside_validated_action_span_or_wrong_region"], [2])
        self.assertFalse(summary["token_identity_pass"])
        self.assertFalse(summary["pass"])

    def test_token_identity_pass_is_distinct_from_probability_validation(self):
        args = valid_rollout_kwargs(old_logprobs=None)
        summary, _ = diag.rollout_token_records(**args)
        self.assertTrue(summary["token_identity_pass"])
        self.assertFalse(summary["probability_validation_pass"])
        self.assertFalse(summary["pass"])

    def test_reference_logprobs_are_not_required_when_kl_is_inactive(self):
        args = valid_rollout_kwargs(
            reference_logprobs=None,
            require_reference_logprobs=False,
        )
        summary, _ = diag.rollout_token_records(**args)
        self.assertTrue(summary["token_identity_pass"])
        self.assertTrue(summary["probability_validation_pass"])
        self.assertTrue(summary["probability_checks"]["reference_logprobs"]["not_checked_because_kl_inactive"])
        self.assertTrue(summary["pass"])

    def test_actor_loss_probability_gate_rejects_missing_old_current_and_active_reference(self):
        cases = (
            ("old", {"old_logprobs": None}, "old_logprobs_invalid"),
            ("current", {"current_logprobs": None}, "current_logprobs_invalid"),
            (
                "reference_active",
                {"reference_logprobs": None, "require_reference_logprobs": True},
                "reference_logprobs_invalid",
            ),
        )
        for name, overrides, expected_error in cases:
            with self.subTest(name=name):
                summary, _ = diag.rollout_token_records(**valid_rollout_kwargs(**overrides))
                self.assertTrue(summary["token_identity_pass"])
                self.assertFalse(summary["probability_validation_pass"])
                self.assertIn(expected_error, summary["probability_validation_errors"])

    def test_actor_loss_probability_gate_rejects_nonfinite_old_current_and_reference(self):
        cases = (
            ("old_nan", {"old_logprobs": [float("nan"), -2.0, -3.0]}, "old_logprobs_invalid"),
            ("current_inf", {"current_logprobs": [-1.1, float("inf"), -3.1]}, "current_logprobs_invalid"),
            (
                "reference_nan",
                {"reference_logprobs": [-1.2, float("nan"), -3.2]},
                "reference_logprobs_invalid",
            ),
        )
        for name, overrides, expected_error in cases:
            with self.subTest(name=name):
                summary, _ = diag.rollout_token_records(**valid_rollout_kwargs(**overrides))
                self.assertTrue(summary["token_identity_pass"])
                self.assertFalse(summary["probability_validation_pass"])
                self.assertIn(expected_error, summary["probability_validation_errors"])

    def test_actor_loss_probability_gate_rejects_all_required_vector_length_mismatches(self):
        cases = (
            ("old_short", {"old_logprobs": [-1.0, -2.0]}, "old_logprobs_invalid"),
            ("current_long", {"current_logprobs": [-1.1, -2.1, -3.1, -4.1]}, "current_logprobs_invalid"),
            ("reference_short", {"reference_logprobs": [-1.2, -2.2]}, "reference_logprobs_invalid"),
        )
        for name, overrides, expected_error in cases:
            with self.subTest(name=name):
                summary, _ = diag.rollout_token_records(**valid_rollout_kwargs(**overrides))
                self.assertTrue(summary["token_identity_pass"])
                self.assertFalse(summary["probability_validation_pass"])
                self.assertIn(expected_error, summary["probability_validation_errors"])

    def test_actor_loss_probability_gate_rejects_overflowed_ppo_ratio(self):
        summary, _ = diag.rollout_token_records(
            **valid_rollout_kwargs(old_logprobs=[-1000.0, -2.0, -3.0])
        )
        self.assertTrue(summary["token_identity_pass"])
        self.assertFalse(summary["probability_validation_pass"])
        self.assertIn("nonfinite_ppo_ratio", summary["probability_validation_errors"])

    def test_unmatched_raw_turn_length_is_not_partial_identity(self):
        _, events = diag.token_events(
            rollout_uid="uid-a",
            task_id=None,
            update=1,
            sampled_response_ids=[1, 2, 3],
            training_response_ids=[1, 2, 3],
            response_mask=[1, 1, 1],
            loss_mask=[1, 1, 0],
            turns=[
                {"turn_index": 0, "action_start": 0, "action_end": 2,
                 "observation_start": 2, "observation_end": 3,
                 "sampled_token_ids": [1, 2, 3]}
            ],
        )
        self.assertIsNone(events[0]["sampled_token_id"])
        self.assertIsNone(events[1]["sampled_token_matches_training"])

    def test_overlapping_turn_spans_fail_closed(self):
        with self.assertRaises(ValueError):
            diag.token_events(
                rollout_uid="u", task_id=None, update=1,
                sampled_response_ids=[1, 2], training_response_ids=[1, 2],
                response_mask=[1, 1], loss_mask=[1, 1],
                turns=[
                    {"turn_index": 0, "action_start": 0, "action_end": 2,
                     "observation_start": 2, "observation_end": 2},
                    {"turn_index": 1, "action_start": 1, "action_end": 2,
                     "observation_start": 2, "observation_end": 2},
                ],
            )


class PackingTests(unittest.TestCase):
    def test_row_metadata_slices_16_to_8_to_1_without_reordering(self):
        fields = {
            "uids": [f"uid-{i}" for i in range(16)],
            "turn_metadata": [{"row": i} for i in range(16)],
            "teacher_target_response_ids": [[i] for i in range(16)],
            "task84_row_records": [{"row": i, "token_ids": [i, i + 1]} for i in range(16)],
        }
        shards = {key: diag.slice_row_aligned(value, 8, 16) for key, value in fields.items()}
        self.assertEqual([len(x) for x in shards["uids"]], [8, 8])
        for key, chunks in shards.items():
            self.assertEqual(chunks[0] + chunks[1], fields[key])
        microbatches = [
            diag.slice_row_aligned(shard, 1, len(shard))
            for shard in shards["task84_row_records"]
        ]
        self.assertEqual([chunk[0]["row"] for chunk in microbatches[0]], list(range(8)))
        self.assertEqual([chunk[0]["row"] for chunk in microbatches[1]], list(range(8, 16)))

    def test_row_metadata_length_mismatch_is_rejected(self):
        with self.assertRaises(ValueError):
            diag.slice_row_aligned(["a", "b"], 1, 16)

    def test_position_reset_produces_sample_boundaries(self):
        self.assertEqual(diag.packed_boundaries([0, 1, 2, 0, 1, 2, 3, 0, 1]), [0, 3, 7, 9])

    def test_position_ids_without_initial_reset_fail(self):
        with self.assertRaises(ValueError):
            diag.packed_boundaries([1, 2, 0, 1])

    def test_qwen3_template_mirror_exposes_turn_and_observation_regions(self):
        messages = [
            {"role": "assistant", "content": "<think>private</think>run a.sh"},
            {"role": "user", "content": "OK"},
            {"role": "assistant", "content": "done"},
        ]
        rendered, regions = diag.qwen3_message_char_regions(messages, [1])
        expected = "\n".join(
            [
                "<|im_start|>assistant",
                "run a.sh<|im_end|>",
                "<|im_start|>user",
                "OK<|im_end|>",
                "<|im_start|>assistant",
                "done<|im_end|>",
            ]
        ) + "\n"
        self.assertEqual(rendered, expected)
        self.assertEqual(
            [x["region"] for x in regions],
            ["template", "action", "template", "template", "observation", "template", "template", "action", "template"],
        )
        action_regions = [x for x in regions if x["region"] == "action"]
        self.assertEqual(rendered[action_regions[0]["char_start"]:action_regions[0]["char_end"]], "run a.sh<|im_end|>")

    def test_mask_spans_are_half_open_and_ordered(self):
        self.assertEqual(diag.contiguous_mask_spans([0, 1, 1, 0, 1, 0]), [(1, 3), (4, 5)])

    def test_action_predictors_never_score_cross_sample_target(self):
        # Each row is [prompt(2), response(3)]; response token 2 is observation.
        predictors = diag.packed_actor_predictors(
            [2, 2], [3, 3], [[1, 1, 0], [1, 1, 1]]
        )
        self.assertEqual([p["predictor_position"] for p in predictors], [1, 2, 6, 7, 8])
        self.assertTrue(all(not p["crosses_sample_boundary"] for p in predictors))
        # A's final packed input token at index 4 predicts B's first prompt token;
        # it is not in the response/action predictor set.
        self.assertNotIn(4, [p["predictor_position"] for p in predictors])

    def test_packed_roll_has_cross_sample_slot_but_padding_mask_excludes_it(self):
        # Model the pinned sequence: row A has a shorter response than row B.
        # Its last packed token predicts B's first token after torch.roll(-1),
        # but that predictor lands in A's padded response slot and must be masked.
        predictors = diag.packed_actor_predictors(
            [2, 2], [2, 3], [[1, 1, 0], [1, 1, 1]]
        )
        boundary = [p for p in predictors if p.get("crosses_sample_boundary")]
        self.assertEqual(len(boundary), 1)
        self.assertEqual(boundary[0]["row"], 0)
        self.assertEqual(boundary[0]["response_index"], 2)
        self.assertFalse(boundary[0]["selected_by_loss_mask"])
        self.assertFalse(
            diag.loss_mask_selects_packed_boundary([2, 2], [2, 3], [[1, 1, 0], [1, 1, 1]])
        )
        self.assertTrue(
            diag.loss_mask_selects_packed_boundary([2, 2], [2, 3], [[1, 1, 1], [1, 1, 1]])
        )

    def test_action_predictor_requires_nonempty_prompt(self):
        with self.assertRaises(ValueError):
            diag.packed_actor_predictors([0], [1], [[1]])


class ProbabilityAndSyncTests(unittest.TestCase):
    def test_temperature_only_is_not_nucleus_behavior_distribution(self):
        logits = [4.0, 3.0, 2.0, 1.0, 0.0, -1.0]
        temperature_only = diag.reference_logprobs(logits, 0.7, top_p=1.0)
        nucleus = diag.reference_logprobs(logits, 0.7, top_p=0.95)
        self.assertNotEqual(temperature_only, nucleus)
        self.assertTrue(any(value == float("-inf") for value in nucleus))
        self.assertAlmostEqual(sum(__import__("math").exp(x) for x in nucleus if x != float("-inf")), 1.0)

    def test_b0_u1_b1_requires_two_fresh_16_row_batches_and_one_update(self):
        task_groups = {0: [f"b0-task-{i}" for i in range(4)], 1: [f"b1-task-{i}" for i in range(4)]}
        budget = diag.B0U1B1RolloutBudget(task_groups)

        def rows(prefix, tasks):
            return [
                {
                    "rollout_uid": f"{prefix}-uid-{i}",
                    "task_id": tasks[i // 4],
                    "turn_count": 8,
                    "max_turn_new_tokens": 4096,
                    "new_token_count": 8 * 4096,
                    "generation_request_count": 8,
                }
                for i in range(16)
            ]

        budget.assert_rollout_version_allowed(0)
        budget.validate_task_group(0, [row["task_id"] for row in rows("b0", task_groups[0])])
        budget.record_rollout_batch(0, rows("b0", task_groups[0]))
        with self.assertRaisesRegex(RuntimeError, "requires one successfully applied U1"):
            budget.assert_rollout_version_allowed(1)
        budget.record_optimizer_result(attempts=1, applied=1)
        budget.assert_rollout_version_allowed(1)
        budget.record_rollout_batch(1, rows("b1", task_groups[1]))
        self.assertEqual(sum(batch["rollout_count"] for batch in budget.batches.values()), 32)
        self.assertEqual(sum(batch["turn_count"] for batch in budget.batches.values()), 256)
        self.assertEqual(sum(batch["new_token_count"] for batch in budget.batches.values()), 1_048_576)
        self.assertEqual(sum(batch["generation_request_count"] for batch in budget.batches.values()), 256)
        with self.assertRaisesRegex(RuntimeError, "may occur only once"):
            budget.assert_rollout_version_allowed(1)

    def test_b0_u1_b1_rejects_wrong_frozen_group_reused_uid_and_extra_update(self):
        budget = diag.B0U1B1RolloutBudget({0: [f"t{i}" for i in range(4)], 1: [f"u{i}" for i in range(4)]})
        wrong_tasks = [f"wrong{i // 4}" for i in range(16)]
        with self.assertRaisesRegex(RuntimeError, "frozen 4x4 group"):
            budget.validate_task_group(0, wrong_tasks)
        rows = [
            {"rollout_uid": f"uid-{i}", "task_id": f"t{i // 4}"}
            for i in range(16)
        ]
        budget.record_rollout_batch(0, rows)
        with self.assertRaisesRegex(RuntimeError, "exactly one applied optimizer update"):
            budget.record_optimizer_result(attempts=2, applied=2)
        with self.assertRaisesRegex(RuntimeError, "exactly one optimizer attempt"):
            diag.B0U1B1RolloutBudget().record_optimizer_result(attempts=1, applied=1)

        fresh = diag.B0U1B1RolloutBudget({0: [f"t{i}" for i in range(4)], 1: [f"u{i}" for i in range(4)]})
        fresh.record_rollout_batch(0, rows)
        fresh.record_optimizer_result(attempts=1, applied=1)
        reused = [
            {"rollout_uid": f"uid-{i}", "task_id": f"u{i // 4}"}
            for i in range(16)
        ]
        with self.assertRaisesRegex(RuntimeError, "fresh rollout UIDs"):
            fresh.record_rollout_batch(1, reused)

    def test_b0_u1_b1_caps_turn_and_token_budget(self):
        budget = diag.B0U1B1RolloutBudget()
        rows = [
            {
                "rollout_uid": f"uid-{i}",
                "task_id": f"task-{i // 4}",
                "turn_count": 9 if i == 0 else 1,
                "max_turn_new_tokens": 4097 if i == 0 else 1,
                "new_token_count": 4097,
                "generation_request_count": 1,
            }
            for i in range(16)
        ]
        with self.assertRaisesRegex(RuntimeError, "H8 turn cap"):
            budget.record_rollout_batch(0, rows)

    def test_expected_task_ids_are_loaded_strictly_from_env_json(self):
        keys = (diag.TASK84_B0_TASK_IDS_ENV, diag.TASK84_B1_TASK_IDS_ENV)
        with patch.dict(os.environ, {keys[0]: '["a","b","c","d"]', keys[1]: '["e","f","g","h"]'}):
            self.assertEqual(diag.frozen_task_ids_from_env(0), ("a", "b", "c", "d"))
            self.assertEqual(diag.frozen_task_ids_from_env(1), ("e", "f", "g", "h"))
        with patch.dict(os.environ, {keys[0]: '["a","a","c","d"]'}):
            with self.assertRaisesRegex(RuntimeError, "four unique"):
                diag.frozen_task_ids_from_env(0)

    def test_one_optimizer_update_guard_blocks_second_forward_and_step(self):
        guard = diag.OneOptimizerUpdateGuard()
        guard.before_policy_forward()
        guard.before_optimizer_step()
        guard.record_optimizer_result(applied=True)
        with self.assertRaisesRegex(RuntimeError, "refusing policy forward"):
            guard.before_policy_forward()
        with self.assertRaisesRegex(RuntimeError, "refusing a second optimizer"):
            guard.before_optimizer_step()

    def test_unapplied_optimizer_attempt_does_not_authorize_b1(self):
        budget = diag.B0U1B1RolloutBudget()
        rows = [
            {"rollout_uid": f"uid-{i}", "task_id": f"task-{i // 4}"}
            for i in range(16)
        ]
        budget.record_rollout_batch(0, rows)
        with self.assertRaisesRegex(RuntimeError, "exactly one applied optimizer update"):
            budget.record_optimizer_result(attempts=1, applied=0)

    def test_every_ray_worker_guard_must_be_enabled_and_fresh_before_b0(self):
        ready = [
            {"worker_id": "node:1", "guard_enabled": True, "optimizer_attempts": 0, "optimizer_applied": 0},
            {"worker_id": "node:2", "guard_enabled": True, "optimizer_attempts": 0, "optimizer_applied": 0},
        ]
        self.assertEqual(diag.validate_task84_worker_guard_status(ready, 2), ready)
        with self.assertRaisesRegex(RuntimeError, "every policy worker"):
            diag.validate_task84_worker_guard_status([ready[0], {**ready[1], "guard_enabled": False}], 2)
        with self.assertRaisesRegex(RuntimeError, "duplicate worker IDs"):
            diag.validate_task84_worker_guard_status([ready[0], {**ready[1], "worker_id": "node:1"}], 2)

    def test_top_p_one_matches_temperature_softmax(self):
        logits = [1.2, -0.4, 0.0]
        self.assertEqual(
            diag.reference_logprobs(logits, 0.7, top_p=1.0),
            diag.reference_logprobs(logits, 0.7, top_p=None),
        )

    def test_parameter_manifest_hash_is_order_invariant_but_value_sensitive(self):
        a = [("w1", "bf16", [2], b"ab"), ("w2", "bf16", [1], b"c")]
        b = list(reversed(a))
        self.assertEqual(diag.parameter_manifest_sha256(a), diag.parameter_manifest_sha256(b))
        changed = [("w1", "bf16", [2], b"ax"), a[1]]
        self.assertNotEqual(diag.parameter_manifest_sha256(a), diag.parameter_manifest_sha256(changed))

    def test_tensor_manifest_hash_is_order_invariant_and_payload_bound(self):
        a = [
            {"name": "w1", "dtype": "bf16", "shape": [2], "tensor_sha256": "a"},
            {"name": "w2", "dtype": "bf16", "shape": [1], "tensor_sha256": "b"},
        ]
        self.assertEqual(diag.tensor_manifest_sha256(a), diag.tensor_manifest_sha256(list(reversed(a))))
        changed = [dict(a[0], tensor_sha256="c"), a[1]]
        self.assertNotEqual(diag.tensor_manifest_sha256(a), diag.tensor_manifest_sha256(changed))

    def test_sync_ack_validation_requires_version_content_shape_and_unique_workers(self):
        ack = {
            "task84_load_ack": True,
            "task84_policy_version": 2,
            "name": "layer.weight",
            "dtype": "bfloat16",
            "shape": [2, 3],
            "tensor_sha256": "digest",
            "worker_gpu_uuid": "gpu-a",
        }
        self.assertEqual(
            diag.validate_tensor_acks(
                [ack], name="layer.weight", dtype="bfloat16", shape=[2, 3], version=2, digest="digest"
            ),
            {"gpu-a"},
        )
        with self.assertRaises(ValueError):
            diag.validate_tensor_acks(
                [dict(ack, task84_policy_version=1)],
                name="layer.weight",
                dtype="bfloat16",
                shape=[2, 3],
                version=2,
                digest="digest",
            )
        with self.assertRaises(ValueError):
            diag.validate_tensor_acks(
                [ack, ack], name="layer.weight", dtype="bfloat16", shape=[2, 3], version=2, digest="digest"
            )

    def test_nested_ray_ack_responses_flatten_without_dropping_dicts(self):
        self.assertEqual(diag.flatten_records([[{"a": 1}], None, [{"b": 2}]]), [{"a": 1}, {"b": 2}])

    def test_parameter_delta_summary_distinguishes_changed_and_identical_snapshots(self):
        before = {"manifest_sha256": "a", "sampled_values": {"w": [1.0, 2.0]}}
        after = {"manifest_sha256": "b", "sampled_values": {"w": [1.5, 2.0]}}
        changed = diag.parameter_delta_summary(before, after)
        self.assertTrue(changed["parameter_manifest_changed"])
        self.assertEqual(changed["sampled_changed_value_count"], 1)
        self.assertAlmostEqual(changed["sampled_delta_l2"], 0.5)
        same = diag.parameter_delta_summary(before, before)
        self.assertFalse(same["parameter_manifest_changed"])
        self.assertEqual(same["sampled_delta_max_abs"], 0.0)

    def test_local_parameter_snapshot_invokes_real_helper_and_counts_parameters(self):
        class NumpyBytes:
            def __init__(self, raw):
                self.raw = raw

            def tobytes(self):
                return self.raw

        class FakeTensor:
            def __init__(self, values):
                self.values = list(values)
                self.shape = (len(self.values),)
                self.dtype = "float32"

            def detach(self):
                return self

            def cpu(self):
                return self

            def contiguous(self):
                return self

            def view(self, _dtype):
                return self

            def numpy(self):
                return NumpyBytes(array.array("f", self.values).tobytes())

            def reshape(self, *_shape):
                return self

            def numel(self):
                return len(self.values)

            def __getitem__(self, indices):
                if isinstance(indices, list):
                    return FakeTensor([self.values[index] for index in indices])
                return self.values[indices]

            def float(self):
                return self

            def tolist(self):
                return list(self.values)

        snapshot = diag.local_parameter_snapshot(
            [("weight", FakeTensor([1.0, 2.0, 3.0]))], byte_view_dtype="uint8"
        )
        self.assertEqual(snapshot["parameter_count"], 1)
        self.assertEqual(snapshot["local_element_count"], 3)
        self.assertEqual(len(snapshot["manifest_sha256"]), 64)
        self.assertEqual(snapshot["sampled_values"]["weight"], [1.0, 2.0, 3.0])

    def test_all_rank_update_status_accepts_unchanged_local_shard(self):
        workers = [
            {
                "worker_id": "node:rank0",
                "guard_enabled": True,
                "optimizer_attempts": 1,
                "optimizer_applied": 1,
                "parameter_manifest_changed": True,
            },
            {
                "worker_id": "node:rank1",
                "guard_enabled": True,
                "optimizer_attempts": 1,
                "optimizer_applied": 1,
                "parameter_manifest_changed": False,
            },
        ]
        self.assertEqual(diag.validate_task84_worker_update_status(workers, 2), workers)

    def test_all_rank_update_status_rejects_rank0_only_or_skipped_rank_evidence(self):
        workers = [
            {
                "worker_id": "node:rank0",
                "guard_enabled": True,
                "optimizer_attempts": 1,
                "optimizer_applied": 1,
                "parameter_manifest_changed": True,
            },
            {
                "worker_id": "node:rank1",
                "guard_enabled": True,
                "optimizer_attempts": 1,
                "optimizer_applied": 1,
                "parameter_manifest_changed": False,
            },
        ]
        with self.assertRaisesRegex(RuntimeError, "expected post-update status"):
            diag.validate_task84_worker_update_status(workers[:1], 2)
        with self.assertRaisesRegex(RuntimeError, "every policy worker"):
            diag.validate_task84_worker_update_status(
                [workers[0], {**workers[1], "optimizer_applied": 0}], 2
            )
        with self.assertRaisesRegex(RuntimeError, "no policy worker"):
            diag.validate_task84_worker_update_status(
                [{**worker, "parameter_manifest_changed": False} for worker in workers], 2
            )
        with self.assertRaisesRegex(RuntimeError, "duplicate worker IDs"):
            diag.validate_task84_worker_update_status(
                [workers[0], {**workers[1], "worker_id": workers[0]["worker_id"]}], 2
            )

    def test_sync_ack_alone_does_not_pass(self):
        result = diag.sync_certificate(
            expected_version=1, source_manifest_sha256="src", loaded_version=1,
            loaded_manifest_sha256="different", request_version=1, sync_ack=True,
        )
        self.assertTrue(result["sync_ack"])
        self.assertFalse(result["pass"])

    def test_sync_requires_version_and_content_match(self):
        result = diag.sync_certificate(
            expected_version=1, source_manifest_sha256="same", loaded_version=1,
            loaded_manifest_sha256="same", request_version=1, sync_ack=True,
        )
        self.assertTrue(result["pass"])
        stale = diag.sync_certificate(
            expected_version=1, source_manifest_sha256="same", loaded_version=0,
            loaded_manifest_sha256="same", request_version=1, sync_ack=True,
        )
        self.assertFalse(stale["pass"])

    def test_event_writer_appends_canonical_line_and_fsyncs_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            diag.append_jsonl_fsync(path, {"event": "pre", "update": 1})
            diag.append_jsonl_fsync(path, {"event": "post", "update": 1})
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual([row["event"] for row in rows], ["pre", "post"])

    def test_diagnostic_module_has_no_model_or_gpu_imports(self):
        tree = ast.parse((ROOT / "candidate" / "skyrl_train" / "task84_diagnostics.py").read_text())
        imports = {
            alias.name.split(".")[0]
            for node in ast.walk(tree)
            if isinstance(node, (ast.Import, ast.ImportFrom))
            for alias in node.names
        }
        self.assertFalse(imports & {"torch", "ray", "vllm", "transformers"})


if __name__ == "__main__":
    unittest.main()
