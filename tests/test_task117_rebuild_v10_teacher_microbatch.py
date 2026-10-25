from __future__ import annotations

import json
from pathlib import Path

import torch
import torch.distributed as dist
import torch.multiprocessing as mp
import torch.nn.functional as F

import turn_credit_pilot_train as trainer_module
from terminal_rlsd.task86_turnwise import (
    SYNTHETIC_SAMPLED_TOKEN_SOURCE,
    attach_teacher_guideline_context,
    compute_turnwise_actor_objective,
    make_turn_record,
    pack_turnwise_examples,
    pack_turnwise_records,
    token_ids_sha256,
)


class _Tokenizer:
    def apply_chat_template(self, messages, **kwargs):
        assert kwargs == {
            "add_generation_prompt": True,
            "add_special_tokens": False,
            "return_dict": True,
            "tokenize": True,
        }
        content_length = sum(len(str(row.get("content", ""))) for row in messages)
        return {"input_ids": [101] + [110 + (content_length % 10)] * (content_length % 7 + 1) + [102]}


class _ToyCausalScorer(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.embedding = torch.nn.Embedding(512, 12)
        self.head = torch.nn.Linear(12, 512, bias=False)
        self.calls: list[dict[str, object]] = []

    def forward(
        self,
        sequences,
        num_actions,
        *,
        attention_mask,
        temperature,
        return_output,
        **kwargs,
    ):
        self.calls.append(
            {
                "grad_enabled": torch.is_grad_enabled(),
                "autocast_enabled": torch.is_autocast_enabled("cpu"),
                "batch_size": int(sequences.shape[0]),
                "sequence_width": int(sequences.shape[1]),
            }
        )
        context_ids = sequences[:, -num_actions - 1 : -1]
        target_ids = sequences[:, -num_actions:]
        logits = self.head(self.embedding(context_ids)) / float(temperature)
        scores = F.log_softmax(logits.float(), dim=-1).gather(
            -1, target_ids.unsqueeze(-1)
        ).squeeze(-1)
        if return_output:
            return scores, {"logits": logits}
        return scores


def _episode(turn_count: int = 3) -> dict:
    episode_id = "v10-cpu-teacher-microbatch"
    turns = []
    for index in range(turn_count):
        prompt_ids = [11, 12] + [13] * (index * 2)
        action_ids = [31 + index, 41 + index, 51 + index][: index + 1]
        turns.append(
            make_turn_record(
                episode_id=episode_id,
                task_id="task86-v10-fixture",
                turn_index=index,
                sampling_prompt_messages=[
                    {"role": "system", "content": "fixture system"},
                    {"role": "user", "content": f"turn {index} observation " + "x" * index},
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
        "task_id": "task86-v10-fixture",
        "group_id": "task86-v10-fixture",
        "turns": turns,
    }
    attach_teacher_guideline_context(
        episode,
        guideline="frozen TRAIN-only guideline",
        tokenizer=_Tokenizer(),
        guideline_prefix="Teacher-only: ",
    )
    return episode


def _actor_loss(new_log_probs, old_log_probs, advantages, *, loss_mask):
    ratio = torch.exp(new_log_probs - old_log_probs)
    return -((ratio * advantages * loss_mask).sum() / loss_mask.sum()), new_log_probs.new_zeros(())


def test_production_teacher_then_student_path_chunks_locally_and_backprops_rlsd():
    episode = _episode()
    student_packed = pack_turnwise_examples([episode], pad_token_id=0)
    teacher_packed = pack_turnwise_examples(
        [episode], pad_token_id=0, prompt_field="teacher_prompt_token_ids"
    )
    student_targets = [turn["sampled_action_token_ids"] for turn in episode["turns"]]
    assert student_packed["response_ids"] == [
        row + [0] * (student_packed["response_length"] - len(row))
        for row in student_targets
    ]
    assert [turn["teacher_target_response_ids"] for turn in episode["turns"]] == student_targets
    assert all(
        turn["teacher_prompt_token_ids_sha256"]
        == token_ids_sha256(turn["teacher_prompt_token_ids"])
        for turn in episode["turns"]
    )

    packed_turn_rows = [
        (0, turn) for turn in episode["turns"]
    ]
    first_local_batch = pack_turnwise_records(
        packed_turn_rows[:1], pad_token_id=0, prompt_field="teacher_prompt_token_ids"
    )
    second_local_batch = pack_turnwise_records(
        packed_turn_rows[1:2], pad_token_id=0, prompt_field="teacher_prompt_token_ids"
    )
    assert first_local_batch["sequences"][0] != second_local_batch["sequences"][0]
    assert first_local_batch["sequences"][0] == (
        episode["turns"][0]["teacher_prompt_token_ids"]
        + episode["turns"][0]["sampled_action_token_ids"]
    )
    assert first_local_batch["loss_mask"][0] == [1] * len(student_targets[0])

    model = _ToyCausalScorer()
    full_teacher_scores, _ = trainer_module._task86_teacher_forward(
        model,
        torch.tensor(teacher_packed["sequences"], dtype=torch.long),
        teacher_packed["response_length"],
        attention_mask=torch.tensor(teacher_packed["attention_mask"], dtype=torch.long),
        temperature=1.0,
    )
    model.calls.clear()

    student_sequences = torch.tensor(student_packed["sequences"], dtype=torch.long)
    student_attention_mask = torch.tensor(student_packed["attention_mask"], dtype=torch.long)
    student_scores, student_output, teacher_scores, _, diagnostics = (
        trainer_module._task86_teacher_then_student_forward(
            model,
            [episode],
            student_sequences,
            student_attention_mask,
            student_packed["response_length"],
            pad_token_id=0,
            temperature=1.0,
            terminal_rlsd_enabled=True,
            teacher_microbatch_size=1,
        )
    )

    assert diagnostics["teacher"]["forward_calls"] == len(episode["turns"])
    assert diagnostics["teacher"]["dummy_forward_calls"] == 0
    assert diagnostics["teacher"]["max_prompt_length"] == max(
        len(turn["teacher_prompt_token_ids"]) for turn in episode["turns"]
    )
    assert [call["grad_enabled"] for call in model.calls] == [False] * 3 + [True]
    assert all(call["autocast_enabled"] for call in model.calls)
    assert student_output["logits"].shape[0] == student_sequences.shape[0]
    assert student_scores.shape == teacher_scores.shape == (
        len(episode["turns"]), student_packed["response_length"]
    )
    for row_index, target_length in enumerate(student_packed["response_lengths"]):
        torch.testing.assert_close(
            teacher_scores[row_index, :target_length],
            full_teacher_scores[row_index, :target_length],
            rtol=1e-5,
            atol=1e-6,
        )
    assert not teacher_scores.requires_grad

    loss_mask = torch.tensor(student_packed["loss_mask"], dtype=torch.float32)
    old_log_probs = torch.zeros_like(student_scores)
    advantages = torch.tensor([[1.0] * student_scores.shape[1]] * len(episode["turns"]))
    objective = compute_turnwise_actor_objective(
        actor_loss_fn=_actor_loss,
        student_log_probs=student_scores,
        old_log_probs=old_log_probs,
        advantages=advantages,
        loss_mask=loss_mask,
        episode_indices=student_packed["episode_indices"],
        episode_count=1,
        teacher_log_probs=teacher_scores,
        terminal_rlsd_enabled=True,
        rlsd_lambda=0.5,
        rlsd_clip_range=0.2,
    )
    assert objective["rlsd_metrics"]["delta_abs_mean"] > 0.0
    objective["policy_loss"].backward()
    assert model.head.weight.grad is not None
    assert torch.count_nonzero(model.head.weight.grad).item() > 0


def _distributed_teacher_worker(rank: int, world_size: int, init_method: str, output_dir: str) -> None:
    dist.init_process_group("gloo", init_method=init_method, rank=rank, world_size=world_size)
    try:
        model = _ToyCausalScorer()
        episode = _episode(turn_count=3 if rank == 0 else 1)
        scores, _, diagnostics = trainer_module._task86_teacher_forward_chunked(
            model,
            [episode],
            pad_token_id=0,
            temperature=1.0,
            microbatch_size=1,
        )
        Path(output_dir, f"rank_{rank}.json").write_text(
            json.dumps(
                {
                    "calls": len(model.calls),
                    "score_rows": int(scores.shape[0]),
                    "dummy_calls": diagnostics["dummy_forward_calls"],
                }
            ),
            encoding="utf-8",
        )
    finally:
        dist.destroy_process_group()


def test_distributed_ranks_make_equal_teacher_forward_calls(tmp_path):
    output_dir = tmp_path / "rank_results"
    output_dir.mkdir()
    init_file = tmp_path / "gloo_init"
    mp.spawn(
        _distributed_teacher_worker,
        args=(2, f"file://{init_file}", str(output_dir)),
        nprocs=2,
        join=True,
    )
    rank_rows = [
        json.loads((output_dir / f"rank_{rank}.json").read_text(encoding="utf-8"))
        for rank in range(2)
    ]
    assert [row["calls"] for row in rank_rows] == [3, 3]
    assert [row["score_rows"] for row in rank_rows] == [3, 1]
    assert [row["dummy_calls"] for row in rank_rows] == [0, 2]
