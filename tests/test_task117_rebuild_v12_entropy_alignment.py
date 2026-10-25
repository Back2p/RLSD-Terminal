from __future__ import annotations

import math

import pytest
import torch
import torch.nn.functional as F

import turn_credit_pilot_train as trainer_module
from terminal_rlsd.task86_turnwise import (
    SYNTHETIC_SAMPLED_TOKEN_SOURCE,
    compute_turnwise_actor_objective,
    make_turn_record,
    pack_turnwise_examples,
)


def _entropy(logits, *, requires_grad=False):
    if not requires_grad:
        logits = logits.detach()
    log_probs = F.log_softmax(logits.float(), dim=-1)
    return -(log_probs.exp() * log_probs).sum(dim=-1)


def _policy_loss(new_log_probs, old_log_probs, advantages, *, loss_mask):
    ratio = torch.exp(new_log_probs - old_log_probs)
    clipped = torch.clamp(ratio, 0.8, 1.2)
    surrogate = torch.minimum(ratio * advantages, clipped * advantages)
    mask = loss_mask.to(dtype=surrogate.dtype)
    loss = -(surrogate * mask).sum() / mask.sum()
    clip_ratio = (((clipped != ratio).to(mask.dtype) * mask).sum() / mask.sum())
    return loss, clip_ratio


def _episode(prompt_lengths, action_lengths):
    episode_id = "v12-shape-repro"
    task_id = "task86-v12-cpu-fixture"
    turns = []
    for turn_index, (prompt_length, action_length) in enumerate(
        zip(prompt_lengths, action_lengths)
    ):
        prompt = [1 + (turn_index % 2)] * prompt_length
        action = [3 + (index % 10) for index in range(action_length)]
        turns.append(
            make_turn_record(
                episode_id=episode_id,
                task_id=task_id,
                turn_index=turn_index,
                sampling_prompt_messages=[
                    {"role": "user", "content": f"v12 fixture turn {turn_index}"}
                ],
                sampling_prompt_token_ids=prompt,
                sampled_action_token_ids=action,
                sampled_token_source=SYNTHETIC_SAMPLED_TOKEN_SOURCE,
                generated_action=f"<command>fixture-{turn_index}</command>",
                environment_action=f"fixture-{turn_index}",
                observations=[{"role": "user", "content": "fixture observation"}],
                stop_reason="stop",
                step_reward=0.0,
                returncode=0,
            )
        )
    return {
        "rollout_id": episode_id,
        "task_id": task_id,
        "group_id": task_id,
        "turns": turns,
    }


class _SequenceParallelActor(torch.nn.Module):
    """CPU stub for pinned Actor.forward's local-logits/gathered-score contract."""

    def __init__(self, *, sequence_parallel_size=2, rank=0, expose_entropy=True, bad_scores=False):
        super().__init__()
        self.scale = torch.nn.Parameter(torch.tensor(0.37))
        self.sequence_parallel_size = sequence_parallel_size
        self.rank = rank
        self.expose_entropy = expose_entropy
        self.bad_scores = bad_scores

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
        batch_size, sequence_length = sequences.shape
        vocab_size = 17
        positions = torch.arange(sequence_length, dtype=torch.float32).view(1, -1, 1)
        vocab = torch.arange(vocab_size, dtype=torch.float32).view(1, 1, -1)
        full_logits = (
            torch.cos(positions * 0.013 + vocab * 0.17)
            + self.scale * (positions * 0.001 + vocab * 0.015)
        ).expand(batch_size, -1, -1) / float(temperature)
        action_logits = full_logits[:, -num_actions - 1 : -1, :]
        target_ids = sequences[:, -num_actions:]
        scores = F.log_softmax(action_logits.float(), dim=-1).gather(
            -1, target_ids.unsqueeze(-1)
        ).squeeze(-1)
        if self.bad_scores:
            scores = scores[:, :-1]
        if not return_output:
            return scores

        local_width = (sequence_length + self.sequence_parallel_size - 1) // self.sequence_parallel_size
        padded_length = local_width * self.sequence_parallel_size
        if padded_length > sequence_length:
            full_logits_for_shards = torch.cat(
                [
                    full_logits,
                    full_logits.new_zeros((batch_size, padded_length - sequence_length, vocab_size)),
                ],
                dim=1,
            )
        else:
            full_logits_for_shards = full_logits
        left = self.rank * local_width
        local_logits = full_logits_for_shards[:, left : left + local_width, :]
        output = {"logits": local_logits}
        if self.expose_entropy:
            # SkyRL computes local full-vocabulary entropy, gathers/unpads it
            # across sequence-parallel ranks, then restores the input layout.
            output["entropy"] = _entropy(full_logits, requires_grad=False)
        return scores, output


def _inputs(episodes):
    packed = pack_turnwise_examples(episodes, pad_token_id=0)
    mask = torch.tensor(packed["loss_mask"], dtype=torch.float32)
    old = torch.zeros_like(mask)
    advantages = torch.linspace(0.2, 0.8, mask.numel()).reshape_as(mask)
    teacher = torch.full_like(mask, -0.25)
    return packed, mask, old, advantages, teacher


def _run_student(model, episodes):
    packed, mask, old, advantages, teacher = _inputs(episodes)
    events = []
    backward_calls = []

    def backward(loss):
        backward_calls.append(float(loss.detach().item()))
        loss.backward()

    result = trainer_module._task86_student_chunked_backward(
        model,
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
        backward_fn=backward,
        entropy_fn=_entropy,
        pad_token_id=0,
        temperature=1.0,
        microbatch_size=1,
        device="cpu",
        autocast_enabled=False,
        on_chunk=events.append,
    )
    return result, events, backward_calls, packed, mask, old, advantages, teacher


@pytest.mark.parametrize(
    "prompt_length,action_length,rank,expected_local_entropy_length",
    [(648, 1447, 0, 1047), (648, 1447, 1, 1047), (872, 1136, 0, 1003), (872, 1136, 1, 1003)],
)
def test_sequence_parallel_entropy_uses_gathered_token_positions_and_preserves_gradient(
    prompt_length, action_length, rank, expected_local_entropy_length
):
    episode = _episode([prompt_length], [action_length])
    packed, mask, old, advantages, teacher = _inputs([episode])
    sequences = torch.tensor(packed["sequences"], dtype=torch.long)
    attention = torch.tensor(packed["attention_mask"], dtype=torch.long)
    model = _SequenceParallelActor(sequence_parallel_size=2, rank=rank)
    scores, output = model(
        sequences,
        action_length,
        attention_mask=attention,
        temperature=1.0,
        return_output=True,
        compute_entropy=True,
    )

    # Reproduce the exact v11 failure on the pinned local-shard output.
    legacy_action_logits = output["logits"][:, -action_length - 1 : -1, :]
    legacy_entropy = _entropy(legacy_action_logits, requires_grad=False)
    assert legacy_entropy.shape == (1, expected_local_entropy_length)
    with pytest.raises(RuntimeError, match="size of tensor"):
        legacy_entropy * mask

    local_width = output["logits"].shape[1]
    expected_global_action_state_start = prompt_length - 1
    actual_local_global_start = rank * local_width
    assert actual_local_global_start != expected_global_action_state_start

    baseline = compute_turnwise_actor_objective(
        actor_loss_fn=_policy_loss,
        student_log_probs=scores,
        old_log_probs=old,
        advantages=advantages,
        loss_mask=mask,
        episode_indices=[0],
        episode_count=1,
        teacher_log_probs=teacher,
        terminal_rlsd_enabled=True,
        rlsd_lambda=0.5,
        rlsd_clip_range=0.2,
    )
    baseline["policy_loss"].backward()
    baseline_gradient = model.scale.grad.detach().clone()

    chunk_model = _SequenceParallelActor(sequence_parallel_size=2, rank=rank)
    result, events, backward_calls, _packed, _mask, _old, _advantages, _teacher = _run_student(
        chunk_model, [episode]
    )
    expected_entropy = output["entropy"][:, -action_length - 1 : -1]
    expected_metric = float((expected_entropy * mask).sum().item() / mask.sum().item())
    aligned_entropy, alignment = trainer_module._task86_aligned_action_entropy(
        output,
        sequences,
        action_length,
        action_mask=mask,
        entropy_fn=_entropy,
    )

    assert alignment == {
        "status": "AVAILABLE",
        "source": "model_gathered_full_sequence_entropy",
        "reason": None,
    }
    torch.testing.assert_close(aligned_entropy, expected_entropy, rtol=0, atol=0)
    assert result["entropy_metric_available"] is True
    assert result["entropy_unavailable_chunks"] == 0
    assert math.isclose(result["policy_entropy"], expected_metric, rel_tol=1e-6, abs_tol=1e-7)
    assert events[0]["status"] == "SUCCESS"
    assert events[0]["entropy_metric"] == {
        "status": "AVAILABLE",
        "source": "model_gathered_full_sequence_entropy",
        "reason": None,
        "action_token_count": action_length,
    }
    assert len(backward_calls) == 1
    assert math.isclose(result["policy_loss"], float(baseline["policy_loss"].detach()), rel_tol=2e-6, abs_tol=2e-7)
    torch.testing.assert_close(chunk_model.scale.grad, baseline_gradient, rtol=2e-6, atol=2e-7)
    for key, value in baseline["rlsd_metrics"].items():
        assert math.isclose(result["rlsd_metrics"][key], value, rel_tol=2e-6, abs_tol=2e-7)


def test_full_sequence_logits_fallback_uses_exact_action_slice():
    episode = _episode([7], [5])
    model = _SequenceParallelActor(sequence_parallel_size=1, expose_entropy=False)
    result, events, backward_calls, *_ = _run_student(model, [episode])
    assert result["entropy_metric_available"] is True
    assert result["policy_entropy"] is not None
    assert events[0]["entropy_metric"]["source"] == "full_sequence_logits"
    assert len(backward_calls) == 1


def test_unavailable_entropy_is_explicit_nonfatal_and_not_logged_as_zero_or_none():
    episode = _episode([9], [6])
    model = _SequenceParallelActor(sequence_parallel_size=2, expose_entropy=False)
    result, events, backward_calls, *_ = _run_student(model, [episode])
    assert result["policy_entropy"] is None
    assert result["entropy_metric_available"] is False
    assert result["entropy_unavailable_chunks"] == 1
    assert events[0]["entropy_metric"]["status"] == "UNAVAILABLE"
    assert "actor_logits_not_full_sequence" in events[0]["entropy_metric"]["reason"]
    assert len(backward_calls) == 1

    status_metrics = trainer_module._task86_student_status_metrics(result)
    assert status_metrics["task86/policy_entropy_available"] == 0.0
    assert status_metrics["task86/policy_entropy_unavailable_chunks"] == 1.0
    assert "policy_entropy" not in status_metrics
    assert all(value is not None and math.isfinite(value) for value in status_metrics.values())


def test_heterogeneous_turn_records_complete_production_worker_path():
    episode = _episode([8, 13, 6], [4, 7, 3])
    model = _SequenceParallelActor(sequence_parallel_size=2, rank=1)
    result, events, backward_calls, *_ = _run_student(model, [episode])
    assert len(events) == 3
    assert all(event["status"] == "SUCCESS" for event in events)
    assert all(event["entropy_metric"]["status"] == "AVAILABLE" for event in events)
    assert len(backward_calls) == 3
    assert result["diagnostics"]["turn_count"] == 3
    assert result["entropy_metric_available"] is True
    assert torch.isfinite(torch.tensor(result["policy_loss"]))
    status_metrics = trainer_module._task86_student_status_metrics(result)
    assert status_metrics["task86/policy_entropy_available"] == 1.0
    assert "policy_entropy" in status_metrics


def test_student_action_score_mask_mismatch_remains_a_hard_stop_before_backward():
    episode = _episode([8], [5])
    model = _SequenceParallelActor(sequence_parallel_size=2, bad_scores=True)
    with pytest.raises(RuntimeError, match="Student scores do not align"):
        _run_student(model, [episode])
    assert model.scale.grad is None


def test_entropy_action_mask_shape_mismatch_is_not_cropped_or_padded():
    episode = _episode([8], [5])
    packed, mask, *_ = _inputs([episode])
    sequences = torch.tensor(packed["sequences"], dtype=torch.long)
    output = {
        "entropy": torch.ones_like(sequences, dtype=torch.float32),
        "logits": torch.ones((1, sequences.shape[1] // 2, 17), dtype=torch.float32),
    }
    with pytest.raises(ValueError, match="Action mask shape"):
        trainer_module._task86_aligned_action_entropy(
            output,
            sequences,
            5,
            action_mask=mask[:, :-1],
            entropy_fn=_entropy,
        )
