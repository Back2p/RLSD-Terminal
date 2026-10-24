from __future__ import annotations

from unittest.mock import Mock

import torch

import turn_credit_pilot_train as trainer_module
from terminal_rlsd.task86_turnwise import (
    SYNTHETIC_SAMPLED_TOKEN_SOURCE,
    attach_teacher_guideline_context,
    compute_turnwise_actor_objective,
    make_turn_record,
    pack_turnwise_examples,
)


class _Tokenizer:
    def apply_chat_template(self, messages, **kwargs):
        assert kwargs == {
            "add_generation_prompt": True,
            "add_special_tokens": False,
            "return_dict": True,
            "tokenize": True,
        }
        return {"input_ids": [101, 200 + len(messages), 102]}


def _episode():
    episode_id = "cpu-teacher-episode"
    prompts = [[11, 12], [11, 12, 13, 14]]
    actions = [[31, 32], [41, 42, 43]]
    turns = []
    for index, (prompt_ids, action_ids) in enumerate(zip(prompts, actions, strict=True)):
        turns.append(
            make_turn_record(
                episode_id=episode_id,
                task_id="task86-cpu-fixture",
                turn_index=index,
                sampling_prompt_messages=[
                    {"role": "system", "content": "fixture system"},
                    {"role": "user", "content": f"fixture turn {index}"},
                ],
                sampling_prompt_token_ids=prompt_ids,
                sampled_action_token_ids=action_ids,
                sampled_token_source=SYNTHETIC_SAMPLED_TOKEN_SOURCE,
                generated_action=f"<command>fixture-{index}</command>",
                environment_action=f"fixture-{index}",
                observations=[{"role": "user", "content": f"observation {index}"}],
                stop_reason="stop",
                step_reward=0.0,
                returncode=0,
            )
        )
    episode = {
        "rollout_id": episode_id,
        "task_id": "task86-cpu-fixture",
        "group_id": "task86-cpu-fixture",
        "turns": turns,
    }
    attach_teacher_guideline_context(
        episode,
        guideline="CPU fixture TRAIN-only guideline",
        tokenizer=_Tokenizer(),
        guideline_prefix="Teacher-only: ",
    )
    return episode


def test_production_teacher_forward_and_rlsd_objective_are_cpu_aligned(monkeypatch):
    episode = _episode()
    student_packed = pack_turnwise_examples([episode], pad_token_id=0)
    teacher_packed = pack_turnwise_examples(
        [episode], pad_token_id=0, prompt_field="teacher_prompt_token_ids"
    )

    expected_targets = [turn["sampled_action_token_ids"] for turn in episode["turns"]]
    student_targets = [
        row[:length]
        for row, length in zip(
            student_packed["response_ids"], student_packed["response_lengths"], strict=True
        )
    ]
    assert student_targets == expected_targets
    assert teacher_packed["response_ids"] == student_packed["response_ids"]
    assert teacher_packed["episode_turn_ranges"] == student_packed["episode_turn_ranges"]
    assert all(
        turn["teacher_target_response_ids"] == turn["sampled_action_token_ids"]
        for turn in episode["turns"]
    )

    class _CpuTeacher:
        def __call__(self, sequences, num_actions, *, attention_mask, temperature, return_output):
            assert torch.is_grad_enabled() is False
            assert sequences.device.type == "cpu"
            assert attention_mask.device.type == "cpu"
            assert temperature == 1.0
            assert return_output is False
            assert num_actions == teacher_packed["response_length"]
            return torch.full(
                (sequences.shape[0], num_actions), -0.25, dtype=torch.float32
            )

    clock = Mock(side_effect=[10.0, 10.125])
    monkeypatch.setattr(trainer_module.time, "perf_counter", clock)
    teacher_scores, elapsed = trainer_module._task86_teacher_forward(
        _CpuTeacher(),
        torch.tensor(teacher_packed["sequences"], dtype=torch.long),
        teacher_packed["response_length"],
        attention_mask=torch.tensor(teacher_packed["attention_mask"], dtype=torch.long),
        temperature=1.0,
    )
    assert clock.call_count == 2
    assert elapsed == 0.125
    assert tuple(teacher_scores.shape) == (
        teacher_packed["valid_turn_count"],
        teacher_packed["response_length"],
    )

    loss_mask = torch.tensor(student_packed["loss_mask"], dtype=torch.float32)
    student_scores = torch.full_like(teacher_scores, -0.5, requires_grad=True)
    old_scores = torch.zeros_like(student_scores)
    advantages = torch.ones_like(loss_mask)

    def actor_loss(new_log_probs, old_log_probs, pg_advantages, *, loss_mask):
        ratio = torch.exp(new_log_probs - old_log_probs)
        loss = -((ratio * pg_advantages * loss_mask).sum() / loss_mask.sum())
        return loss, loss.new_zeros(())

    objective = compute_turnwise_actor_objective(
        actor_loss_fn=actor_loss,
        student_log_probs=student_scores,
        old_log_probs=old_scores,
        advantages=advantages,
        loss_mask=loss_mask,
        episode_indices=student_packed["episode_indices"],
        episode_count=1,
        teacher_log_probs=teacher_scores,
        terminal_rlsd_enabled=True,
        rlsd_lambda=0.5,
        rlsd_clip_range=0.2,
    )
    assert objective["advantages_for_pg"].shape == loss_mask.shape
    assert objective["rlsd_metrics"]["effective_weight_changed_ratio"] > 0.0
    assert objective["rlsd_metrics"]["effective_advantage_changed_ratio"] > 0.0
    assert torch.equal(
        objective["advantages_for_pg"][loss_mask == 0], advantages[loss_mask == 0]
    )
    objective["policy_loss"].backward()
    assert student_scores.grad is not None
    assert torch.count_nonzero(student_scores.grad[loss_mask == 0]).item() == 0
    assert torch.count_nonzero(student_scores.grad[loss_mask == 1]).item() > 0

