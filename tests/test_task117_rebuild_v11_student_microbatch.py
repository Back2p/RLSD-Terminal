from __future__ import annotations

import json
import weakref
from pathlib import Path

import pytest
import torch
import torch.distributed as dist
import torch.multiprocessing as mp
import torch.nn.functional as F

import turn_credit_pilot_train as trainer_module
from terminal_rlsd.task160_training import validate_task160_update_progress
from terminal_rlsd.task86_turnwise import (
    SYNTHETIC_SAMPLED_TOKEN_SOURCE,
    attach_teacher_guideline_context,
    build_turn_advantage_tensor,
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
        content_size = sum(len(str(row.get("content", ""))) for row in messages)
        return {"input_ids": [801, 802 + content_size % 11, 803]}


class _ToyCausalScorer(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.embedding = torch.nn.Embedding(2048, 16)
        self.head = torch.nn.Linear(16, 2048, bias=False)
        self.calls: list[dict[str, object]] = []
        self.logit_refs: list[weakref.ReferenceType] = []
        self.previous_logits_alive: list[bool] = []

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
        del attention_mask, kwargs
        if self.logit_refs:
            self.previous_logits_alive.append(self.logit_refs[-1]() is not None)
        self.calls.append(
            {
                "grad_enabled": torch.is_grad_enabled(),
                "autocast_enabled": torch.is_autocast_enabled("cpu"),
                "batch_size": int(sequences.shape[0]),
                "sequence_width": int(sequences.shape[1]),
            }
        )
        target_ids = sequences[:, -num_actions:]
        full_logits = self.head(self.embedding(sequences)) / float(temperature)
        self.logit_refs.append(weakref.ref(full_logits))
        action_logits = full_logits[:, -num_actions - 1 : -1, :]
        scores = F.log_softmax(action_logits.float(), dim=-1).gather(
            -1, target_ids.unsqueeze(-1)
        ).squeeze(-1)
        if return_output:
            return scores, {"logits": full_logits}
        return scores


def _policy_loss(new_log_probs, old_log_probs, advantages, *, loss_mask):
    ratio = torch.exp(new_log_probs - old_log_probs)
    clipped_ratio = torch.clamp(ratio, 0.8, 1.2)
    surrogate_1 = ratio * advantages
    surrogate_2 = clipped_ratio * advantages
    loss = -torch.minimum(surrogate_1, surrogate_2)
    mask = loss_mask.to(dtype=loss.dtype)
    loss = (loss * mask).sum() / mask.sum()
    clip_ratio = (((-surrogate_2) > (-surrogate_1)).to(mask.dtype) * mask).sum() / mask.sum()
    return loss, clip_ratio


def _entropy(logits, *, requires_grad=False):
    if not requires_grad:
        logits = logits.detach()
    log_probs = F.log_softmax(logits.float(), dim=-1)
    return -(log_probs.exp() * log_probs).sum(dim=-1)


def _make_episode(episode_id: str, turn_count: int) -> dict:
    turns = []
    for index in range(turn_count):
        prompt = [10, 11, 12] + [13 + index] * (index * 2)
        action = [200 + index, 230 + index, 260 + index][: index + 1]
        turns.append(
            make_turn_record(
                episode_id=episode_id,
                task_id="task86-v11-cpu-fixture",
                turn_index=index,
                sampling_prompt_messages=[
                    {"role": "system", "content": "fixture system"},
                    {"role": "user", "content": f"observation {index}"},
                ],
                sampling_prompt_token_ids=prompt,
                sampled_action_token_ids=action,
                sampled_token_source=SYNTHETIC_SAMPLED_TOKEN_SOURCE,
                generated_action=f"<command>fixture-{index}</command>",
                environment_action=f"fixture-{index}",
                observations=[{"role": "user", "content": f"result {index}"}],
                stop_reason="stop",
                step_reward=0.0,
                returncode=0,
            )
        )
    episode = {
        "rollout_id": episode_id,
        "task_id": "task86-v11-cpu-fixture",
        "group_id": "task86-v11-cpu-fixture",
        "turns": turns,
    }
    attach_teacher_guideline_context(
        episode,
        guideline="frozen train-only fixture guideline",
        tokenizer=_Tokenizer(),
        guideline_prefix="Teacher-only: ",
    )
    for turn in turns:
        turn["turn_advantage"] = [0.25, -0.4, 0.9][turn["turn_index"] % 3]
    return episode


def _all_batch_inputs(episodes):
    packed = pack_turnwise_examples(episodes, pad_token_id=0)
    device = torch.device("cpu")
    loss_mask = torch.tensor(packed["loss_mask"], dtype=torch.float32, device=device)
    old = torch.zeros_like(loss_mask)
    reference = torch.linspace(-0.5, 0.3, loss_mask.numel()).reshape_as(loss_mask)
    advantages = build_turn_advantage_tensor(
        episodes, pad_to=int(packed["response_length"]), device=device
    )
    owners = packed["episode_indices"][: packed["valid_turn_count"]]
    return packed, loss_mask, old, reference, advantages, owners


@pytest.mark.parametrize("microbatch_size", [1, 2])
@pytest.mark.parametrize("use_kl_estimator_k3", [False, True])
def test_chunked_student_loss_and_gradient_match_full_batch(
    microbatch_size, use_kl_estimator_k3
):
    torch.manual_seed(1731)
    episodes = [_make_episode("episode-a", 3), _make_episode("episode-b", 2)]
    packed, mask, old, reference, advantages, owners = _all_batch_inputs(episodes)
    initial = _ToyCausalScorer().state_dict()
    full_model = _ToyCausalScorer()
    full_model.load_state_dict(initial)
    chunk_model = _ToyCausalScorer()
    chunk_model.load_state_dict(initial)
    teacher_scores, _, teacher_diagnostics = trainer_module._task86_teacher_forward_chunked(
        full_model,
        episodes,
        pad_token_id=0,
        temperature=0.9,
        microbatch_size=1,
        device="cpu",
    )
    assert teacher_diagnostics["forward_calls"] == sum(len(ep["turns"]) for ep in episodes)
    assert not teacher_scores.requires_grad

    sequences = torch.tensor(packed["sequences"], dtype=torch.long)
    attention_mask = torch.tensor(packed["attention_mask"], dtype=torch.long)
    with torch.autocast(dtype=torch.bfloat16, device_type="cpu", enabled=False):
        full_scores, full_output = full_model(
            sequences,
            int(packed["response_length"]),
            attention_mask=attention_mask,
            temperature=0.9,
            return_output=True,
            compute_entropy=True,
        )
    full_objective = compute_turnwise_actor_objective(
        actor_loss_fn=_policy_loss,
        student_log_probs=full_scores,
        old_log_probs=old,
        advantages=advantages,
        loss_mask=mask,
        episode_indices=owners,
        episode_count=len(episodes),
        teacher_log_probs=teacher_scores,
        reference_log_probs=reference,
        terminal_rlsd_enabled=True,
        rlsd_lambda=0.5,
        rlsd_clip_range=0.2,
        use_kl_loss=True,
        use_kl_estimator_k3=use_kl_estimator_k3,
    )
    full_loss = (full_objective["policy_loss"] + 0.17 * full_objective["kl_loss"]) / 3
    full_action_logits = full_output["logits"][:, -int(packed["response_length"]) - 1 : -1, :]
    full_entropy = (_entropy(full_action_logits) * mask).sum() / mask.sum()
    full_loss.backward()
    full_gradients = {
        name: parameter.grad.detach().clone()
        for name, parameter in full_model.named_parameters()
    }

    chunk_model.calls.clear()
    chunk_events: list[dict[str, object]] = []
    chunked = trainer_module._task86_student_chunked_backward(
        chunk_model,
        episodes,
        actor_loss_fn=_policy_loss,
        old_log_probs=old,
        advantages=advantages,
        loss_mask=mask,
        teacher_log_probs=teacher_scores,
        reference_log_probs=reference,
        terminal_rlsd_enabled=True,
        rlsd_lambda=0.5,
        rlsd_clip_range=0.2,
        use_kl_loss=True,
        use_kl_estimator_k3=use_kl_estimator_k3,
        kl_loss_coef=0.17,
        loss_reduction="token_mean",
        accumulation_steps=3,
        backward_fn=lambda loss: loss.backward(),
        entropy_fn=_entropy,
        pad_token_id=0,
        temperature=0.9,
        microbatch_size=microbatch_size,
        device="cpu",
        autocast_enabled=False,
        on_chunk=chunk_events.append,
    )

    torch.testing.assert_close(
        torch.tensor(chunked["policy_loss"]), full_objective["policy_loss"].detach(),
        rtol=2e-5, atol=2e-6,
    )
    torch.testing.assert_close(
        torch.tensor(chunked["kl_loss"]), full_objective["kl_loss"].detach(),
        rtol=2e-5, atol=2e-6,
    )
    torch.testing.assert_close(
        torch.tensor(chunked["policy_entropy"]), full_entropy.detach(),
        rtol=2e-5, atol=2e-6,
    )
    torch.testing.assert_close(
        torch.tensor(chunked["clip_ratio"]), torch.tensor(full_objective["clip_ratio"]),
        rtol=2e-5, atol=2e-6,
    )
    for key, value in full_objective["rlsd_metrics"].items():
        torch.testing.assert_close(
            torch.tensor(chunked["rlsd_metrics"][key]), torch.tensor(value),
            rtol=2e-5, atol=2e-6,
        )
    for name, parameter in chunk_model.named_parameters():
        torch.testing.assert_close(
            parameter.grad,
            full_gradients[name],
            rtol=3e-5,
            atol=3e-6,
            msg=lambda message: f"gradient mismatch at {name}: {message}",
        )
    assert chunked["diagnostics"]["forward_calls"] == chunked["diagnostics"]["global_chunk_count"]
    assert 0.0 <= chunked["diagnostics"]["padding_ratio"] < 1.0
    assert chunked["rlsd_metrics"]["effective_weight_changed_ratio"] > 0.0
    assert all(call["grad_enabled"] and not call["autocast_enabled"] for call in chunk_model.calls)
    assert not any(chunk_model.previous_logits_alive)
    assert len(chunk_events) == chunked["diagnostics"]["global_chunk_count"]
    assert all(event["status"] == "SUCCESS" and not event["dummy"] for event in chunk_events)
    assert all(
        set(event["memory"])
        == {"before_forward", "after_forward", "after_backward", "after_release"}
        for event in chunk_events
    )


def test_student_chunked_path_keeps_production_bf16_autocast_by_default():
    episode = _make_episode("bf16-default", 2)
    packed, mask, old, _reference, advantages, _owners = _all_batch_inputs([episode])
    model = _ToyCausalScorer()
    trainer_module._task86_student_chunked_backward(
        model,
        [episode],
        actor_loss_fn=_policy_loss,
        old_log_probs=old,
        advantages=advantages,
        loss_mask=mask,
        teacher_log_probs=None,
        reference_log_probs=None,
        terminal_rlsd_enabled=False,
        rlsd_lambda=0.5,
        rlsd_clip_range=0.2,
        use_kl_loss=False,
        use_kl_estimator_k3=False,
        kl_loss_coef=0.0,
        loss_reduction="token_mean",
        accumulation_steps=1,
        backward_fn=lambda loss: loss.backward(),
        entropy_fn=_entropy,
        pad_token_id=0,
        temperature=1.0,
        microbatch_size=1,
        device="cpu",
    )
    assert model.calls
    assert all(call["grad_enabled"] and call["autocast_enabled"] for call in model.calls)


def test_student_chunk_failure_keeps_phase_and_memory_event():
    episode = _make_episode("backward-failure", 1)
    _packed, mask, old, _reference, advantages, _owners = _all_batch_inputs([episode])
    events: list[dict[str, object]] = []

    def fail_backward(_loss):
        raise RuntimeError("injected backward failure")

    with pytest.raises(RuntimeError, match="injected backward failure"):
        trainer_module._task86_student_chunked_backward(
            _ToyCausalScorer(),
            [episode],
            actor_loss_fn=_policy_loss,
            old_log_probs=old,
            advantages=advantages,
            loss_mask=mask,
            teacher_log_probs=None,
            reference_log_probs=None,
            terminal_rlsd_enabled=False,
            rlsd_lambda=0.5,
            rlsd_clip_range=0.2,
            use_kl_loss=False,
            use_kl_estimator_k3=False,
            kl_loss_coef=0.0,
            loss_reduction="token_mean",
            accumulation_steps=1,
            backward_fn=fail_backward,
            entropy_fn=_entropy,
            pad_token_id=0,
            temperature=1.0,
            microbatch_size=1,
            device="cpu",
            autocast_enabled=False,
            on_chunk=events.append,
        )
    assert len(events) == 1
    assert events[0]["status"] == "FAILED"
    assert events[0]["failure_phase"] == "backward"
    assert events[0]["error"] == "injected backward failure"
    assert "after_release" in events[0]["memory"]


def _distributed_student_worker(rank: int, world_size: int, init_method: str, output_dir: str) -> None:
    dist.init_process_group("gloo", init_method=init_method, rank=rank, world_size=world_size)
    try:
        torch.manual_seed(919)
        episodes = [_make_episode(f"rank-{rank}", 3 if rank == 0 else 1)]
        packed, mask, old, reference, advantages, owners = _all_batch_inputs(episodes)
        initial = _ToyCausalScorer().state_dict()
        baseline = torch.nn.parallel.DistributedDataParallel(_ToyCausalScorer())
        baseline.module.load_state_dict(initial)
        chunked_model = torch.nn.parallel.DistributedDataParallel(_ToyCausalScorer())
        chunked_model.module.load_state_dict(initial)
        flat_turns = [turn for episode in episodes for turn in episode["turns"]]
        teacher = torch.full_like(mask, -1.4)

        seqs = torch.tensor(packed["sequences"], dtype=torch.long)
        attention = torch.tensor(packed["attention_mask"], dtype=torch.long)
        with torch.autocast(dtype=torch.bfloat16, device_type="cpu", enabled=False):
            scores, _ = baseline(
                seqs,
                int(packed["response_length"]),
                attention_mask=attention,
                temperature=1.0,
                return_output=True,
                compute_entropy=True,
            )
        objective = compute_turnwise_actor_objective(
            actor_loss_fn=_policy_loss,
            student_log_probs=scores,
            old_log_probs=old,
            advantages=advantages,
            loss_mask=mask,
            episode_indices=owners,
            episode_count=1,
            teacher_log_probs=teacher,
            terminal_rlsd_enabled=True,
            rlsd_lambda=0.5,
            rlsd_clip_range=0.2,
        )
        objective["policy_loss"].backward()
        baseline_gradients = {
            name: parameter.grad.detach().clone()
            for name, parameter in baseline.module.named_parameters()
        }
        chunked_model.module.calls.clear()
        chunk_events: list[dict[str, object]] = []
        result = trainer_module._task86_student_chunked_backward(
            chunked_model,
            episodes,
            actor_loss_fn=_policy_loss,
            old_log_probs=old,
            advantages=advantages,
            loss_mask=mask,
            teacher_log_probs=teacher,
            reference_log_probs=None,
            terminal_rlsd_enabled=True,
            rlsd_lambda=0.5,
            rlsd_clip_range=0.2,
            use_kl_loss=False,
            use_kl_estimator_k3=False,
            kl_loss_coef=0.0,
            loss_reduction="token_mean",
            accumulation_steps=1,
            backward_fn=lambda loss: loss.backward(),
            entropy_fn=_entropy,
            pad_token_id=0,
            temperature=1.0,
            microbatch_size=1,
            device="cpu",
            autocast_enabled=False,
            on_chunk=chunk_events.append,
        )
        max_gradient_difference = max(
            float((parameter.grad - baseline_gradients[name]).abs().max().item())
            for name, parameter in chunked_model.module.named_parameters()
        )
        assert max_gradient_difference < 3e-6
        assert result["diagnostics"]["global_chunk_count"] == 3
        assert result["diagnostics"]["forward_calls"] == 3
        assert result["diagnostics"]["dummy_forward_calls"] == (2 if rank == 1 else 0)
        assert len(chunked_model.module.calls) == 3
        Path(output_dir, f"rank_{rank}.json").write_text(
            json.dumps(
                {
                    "forward_calls": len(chunked_model.module.calls),
                    "dummy_forward_calls": result["diagnostics"]["dummy_forward_calls"],
                    "max_gradient_difference": max_gradient_difference,
                    "turn_count": result["diagnostics"]["turn_count"],
                    "chunk_events": chunk_events,
                },
                sort_keys=True,
            ),
            encoding="utf-8",
        )
    finally:
        dist.destroy_process_group()


def test_distributed_ranks_coordinate_chunked_student_forward_and_backward(tmp_path):
    output_dir = tmp_path / "rank-results"
    output_dir.mkdir()
    init_file = tmp_path / "gloo-init"
    mp.spawn(
        _distributed_student_worker,
        args=(2, f"file://{init_file}", str(output_dir)),
        nprocs=2,
        join=True,
    )
    result_rows = [
        json.loads((output_dir / f"rank_{rank}.json").read_text(encoding="utf-8"))
        for rank in range(2)
    ]
    assert [row["forward_calls"] for row in result_rows] == [3, 3]
    assert [row["dummy_forward_calls"] for row in result_rows] == [0, 2]
    assert all(row["max_gradient_difference"] < 3e-6 for row in result_rows)
    assert all(len(row["chunk_events"]) == 3 for row in result_rows)
    assert all(
        event["status"] == "SUCCESS"
        for row in result_rows
        for event in row["chunk_events"]
    )


class _ProgressWorkerFixture:
    """Exercise the same guarded Worker wrapper and counters as production."""

    def __init__(self, model):
        self.model = model
        self.state = {
            "training_microbatches": 0,
            "teacher_no_grad_forwards": 0,
            "teacher_scored_training_microbatches": 0,
            "teacher_real_forward_calls": 0,
            "teacher_dummy_forward_calls": 0,
        }

    def _task159_p2_budget(self):
        return {"schema": "task160_c_training_budget_v1"}

    def _task159_p2_optimizer_step_guard(self):
        return self.state


def _distributed_teacher_progress_worker(
    rank: int, world_size: int, init_method: str, output_dir: str
) -> None:
    dist.init_process_group("gloo", init_method=init_method, rank=rank, world_size=world_size)
    try:
        model = _ToyCausalScorer()
        worker = _ProgressWorkerFixture(model)
        local_turn_count = 8 if rank == 0 else 3
        for microbatch_index in range(8):
            episode = _make_episode(
                f"rank-{rank}-microbatch-{microbatch_index}", local_turn_count
            )

            def production_teacher_step():
                _scores, _elapsed, diagnostics = trainer_module._task86_teacher_forward_chunked(
                    model,
                    [episode],
                    pad_token_id=0,
                    temperature=1.0,
                    microbatch_size=1,
                    device="cpu",
                )
                trainer_module._task159_record_task86_teacher_progress(
                    worker.state, diagnostics
                )

            trainer_module._task159_run_guarded_training_step(
                worker, production_teacher_step
            )

        state = worker.state
        progress = validate_task160_update_progress(
            global_step=1,
            max_updates=5,
            completed_optimizer_steps=1,
            attempted_optimizer_steps=1,
            training_microbatches=state["training_microbatches"],
            teacher_scored_training_microbatches=state[
                "teacher_scored_training_microbatches"
            ],
            teacher_no_grad_forwards=state["teacher_no_grad_forwards"],
            teacher_real_forward_calls=state["teacher_real_forward_calls"],
            teacher_dummy_forward_calls=state["teacher_dummy_forward_calls"],
            microbatches_per_update=8,
        )
        Path(output_dir, f"teacher_rank_{rank}.json").write_text(
            json.dumps(
                {
                    "progress": progress,
                    "model_forward_calls": len(model.calls),
                    "all_model_calls_no_grad": all(
                        not call["grad_enabled"] for call in model.calls
                    ),
                },
                sort_keys=True,
            ),
            encoding="utf-8",
        )
    finally:
        dist.destroy_process_group()


def test_production_worker_teacher_progress_accepts_multi_turn_multi_rank_first_update(
    tmp_path,
):
    output_dir = tmp_path / "teacher-progress-results"
    output_dir.mkdir()
    init_file = tmp_path / "teacher-progress-gloo-init"
    mp.spawn(
        _distributed_teacher_progress_worker,
        args=(2, f"file://{init_file}", str(output_dir)),
        nprocs=2,
        join=True,
    )
    rows = [
        json.loads((output_dir / f"teacher_rank_{rank}.json").read_text(encoding="utf-8"))
        for rank in range(2)
    ]
    rank0, rank1 = [row["progress"] for row in rows]
    assert [rank0["training_microbatches"], rank1["training_microbatches"]] == [8, 8]
    assert [
        rank0["teacher_scored_training_microbatches"],
        rank1["teacher_scored_training_microbatches"],
    ] == [8, 8]
    assert [rank0["teacher_real_forward_calls"], rank1["teacher_real_forward_calls"]] == [64, 24]
    assert [rank0["teacher_dummy_forward_calls"], rank1["teacher_dummy_forward_calls"]] == [0, 40]
    assert [rank0["teacher_no_grad_forwards"], rank1["teacher_no_grad_forwards"]] == [64, 64]
    assert all(row["all_model_calls_no_grad"] for row in rows)

    for row in rows:
        progress = row["progress"]
        with pytest.raises(ValueError, match="Teacher-scored microbatch"):
            validate_task160_update_progress(
                global_step=1,
                max_updates=5,
                completed_optimizer_steps=1,
                attempted_optimizer_steps=1,
                training_microbatches=8,
                teacher_scored_training_microbatches=7,
                teacher_no_grad_forwards=progress["teacher_no_grad_forwards"],
                teacher_real_forward_calls=progress["teacher_real_forward_calls"],
                teacher_dummy_forward_calls=progress["teacher_dummy_forward_calls"],
                microbatches_per_update=8,
            )
