from __future__ import annotations

import ast
import copy
import json
import math
from pathlib import Path
from types import SimpleNamespace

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


class _AttrMap(dict):
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


def _attr_map(value):
    if isinstance(value, dict):
        return _AttrMap({key: _attr_map(item) for key, item in value.items()})
    if isinstance(value, list):
        return [_attr_map(item) for item in value]
    return value


class _ProductionWorkerBase:
    """Minimal SkyRL base contract; production override remains unmodified."""

    def ppo_train(self, train_data):
        del train_data
        return SimpleNamespace(
            metadata={"train_status": {**self.last_status, "policy_update_steps": 1.0}}
        )


def _production_worker_harness_class():
    """Compile the checked-in Worker methods into a CPU-only test subclass."""

    source_path = Path(trainer_module.__file__)
    source_tree = ast.parse(source_path.read_text(encoding="utf-8"))
    production_node = next(
        node
        for node in ast.walk(source_tree)
        if isinstance(node, ast.ClassDef) and node.name == "TurnCreditPolicyWorker"
    )
    required = {
        "_task159_p2_budget",
        "_task159_p2_optimizer_step_guard",
        "training_step",
        "_task86_turnwise_training_step",
        "ppo_train",
    }
    methods = [
        copy.deepcopy(node)
        for node in production_node.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name in required
    ]
    assert {node.name for node in methods} == required
    harness_node = ast.ClassDef(
        name="CPUProductionWorkerHarness",
        bases=[ast.Name(id="_ProductionWorkerBase", ctx=ast.Load())],
        keywords=[],
        body=methods,
        decorator_list=[],
    )
    module = ast.fix_missing_locations(ast.Module(body=[harness_node], type_ignores=[]))
    namespace = dict(vars(trainer_module))
    namespace["_ProductionWorkerBase"] = _ProductionWorkerBase
    exec(compile(module, str(source_path), "exec"), namespace)
    return namespace["CPUProductionWorkerHarness"]


class _ContextSensitiveSequenceParallelActor(torch.nn.Module):
    """CPU stand-in for pinned local-logits/full-sequence-entropy outputs."""

    def __init__(self, *, rank=1, sequence_parallel_size=2):
        super().__init__()
        self.scale = torch.nn.Parameter(torch.tensor(0.31))
        self.rank = rank
        self.sequence_parallel_size = sequence_parallel_size
        self.grad_enabled_calls: list[bool] = []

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
        self.grad_enabled_calls.append(torch.is_grad_enabled())
        batch, width = sequences.shape
        vocab_size = 512
        positions = torch.arange(width, dtype=torch.float32).view(1, -1, 1)
        vocab = torch.linspace(-1.0, 1.0, vocab_size).view(1, 1, -1)
        prompt_width = width - num_actions
        prompt_context = sequences[:, :prompt_width].float().mean(dim=1).view(batch, 1, 1)
        full_logits = (
            torch.cos(positions * 0.021 + vocab * 0.37)
            + self.scale * (positions * 0.001 + vocab * 0.11)
            + prompt_context * vocab * 0.002
        ) / float(temperature)
        action_logits = full_logits[:, -num_actions - 1 : -1, :]
        targets = sequences[:, -num_actions:]
        scores = F.log_softmax(action_logits.float(), dim=-1).gather(
            -1, targets.unsqueeze(-1)
        ).squeeze(-1)
        if not return_output:
            return scores

        local_width = (width + self.sequence_parallel_size - 1) // self.sequence_parallel_size
        padded_width = local_width * self.sequence_parallel_size
        if padded_width != width:
            full_logits = torch.cat(
                [full_logits, full_logits.new_zeros((batch, padded_width - width, vocab_size))],
                dim=1,
            )
        left = self.rank * local_width
        local_logits = full_logits[:, left : left + local_width, :]
        full_logits_for_entropy = full_logits[:, :width, :]
        return scores, {
            "logits": local_logits,
            "entropy": _entropy(full_logits_for_entropy, requires_grad=False),
        }


class _ProductionActorWrapper(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.actor = _ContextSensitiveSequenceParallelActor()
        self.model = SimpleNamespace(config=SimpleNamespace(pad_token_id=0))

    def forward(self, *args, **kwargs):
        return self.actor(*args, **kwargs)


class _CPUWorkerStrategy:
    def __init__(self):
        self.optimizer_calls = 0
        self.backward_calls = 0

    def backward(self, loss, model, optimizer):
        del model, optimizer
        self.backward_calls += 1
        loss.backward()

    def optimizer_step(self, optimizer, model, scheduler, *, name):
        assert name == "actor"
        self.optimizer_calls += 1
        optimizer.step()
        optimizer.zero_grad(set_to_none=True)
        return torch.tensor(0.25)


class _CPUExperience:
    def __init__(self, episode):
        self.metadata = {
            "turn_representation_schema": "task86_sampled_turn_v1",
            "turn_metadata": [episode],
            "terminal_rlsd_missing_oracle_ratio": 0.0,
        }
        self.sequences = torch.zeros((1, 2), dtype=torch.long)
        self.info = {}

    def to_device(self, device):
        assert device == 0


def _cpu_production_episode():
    from terminal_rlsd.task86_turnwise import (
        attach_teacher_guideline_context,
        attach_turn_scores,
    )

    episode = _episode([8, 13], [4, 7])

    class WorkerTokenizer:
        def apply_chat_template(self, messages, **kwargs):
            assert kwargs == {
                "add_generation_prompt": True,
                "add_special_tokens": False,
                "return_dict": True,
                "tokenize": True,
            }
            content_size = sum(len(str(row.get("content", ""))) for row in messages)
            return {"input_ids": [801, 802 + content_size % 11, 803]}

    attach_teacher_guideline_context(
        episode,
        guideline="frozen TRAIN-only worker fixture guideline",
        tokenizer=WorkerTokenizer(),
        guideline_prefix="Teacher-only: ",
    )
    for turn, advantage in zip(episode["turns"], (0.7, -0.4), strict=True):
        turn["turn_advantage"] = advantage
    attach_turn_scores(
        [episode], [[0.0] * 4, [0.0] * 7], field="old_action_log_probs"
    )
    return episode


def test_actual_production_worker_reaches_backward_optimizer_and_update_receipt(
    tmp_path, monkeypatch
):
    """Execute actual nested Worker methods with CPU model/runtime stand-ins."""

    real_device = torch.device

    def cpu_device(*args, **kwargs):
        if args and args[0] == "cuda":
            return real_device("cpu")
        return real_device(*args, **kwargs)

    monkeypatch.setattr(torch.cuda, "current_device", lambda: 0)
    monkeypatch.setattr(torch, "device", cpu_device)

    run_id = "task117-rebuild-c-v12-seed17-five-updates"
    evidence = tmp_path / "evidence"
    cfg = _attr_map(
        {
            "task86": {
                "execution_commit": "a" * 40,
                "training_budget": {
                    "schema": "task160_c_training_budget_v1",
                    "run_id": run_id,
                    "expected_updates": 5,
                    "expected_rollouts": 80,
                    "expected_gradient_accumulation_steps_per_update": 1,
                    "max_optimizer_steps_per_policy_rank": 5,
                },
            },
            "trainer": {
                "ckpt_path": str(tmp_path / "checkpoints"),
                "terminal_rlsd": {
                    "enabled": True,
                    "evidence_dir": str(evidence),
                    "teacher_forward_microbatch_size": 1,
                    "student_backward_microbatch_size": 1,
                    "lambda": 0.5,
                    "reweight_clip_range": 0.2,
                },
                "algorithm": {
                    "use_kl_loss": False,
                    "use_kl_estimator_k3": False,
                    "kl_loss_coef": 0.0,
                    "loss_reduction": "token_mean",
                },
            },
            "generator": {"sampling_params": {"temperature": 1.0}},
            "turn_credit": {"condition": "hierarchical"},
        }
    )

    Worker = _production_worker_harness_class()
    worker = Worker()
    worker.cfg = cfg
    worker.model = _ProductionActorWrapper()
    worker.strategy = _CPUWorkerStrategy()
    worker.optimizer = torch.optim.SGD(worker.model.parameters(), lr=0.01)
    worker.scheduler = SimpleNamespace(get_last_lr=lambda: [0.01])
    worker.actor_loss_fn = _policy_loss
    worker.record_memory = False
    worker.last_status = {}

    experience = _CPUExperience(_cpu_production_episode())
    before = worker.model.actor.scale.detach().clone()
    worker.last_status = worker.training_step(
        experience, global_step=1, local_step=0, accumulation_steps=1
    )

    assert worker.strategy.backward_calls == 2
    assert worker.strategy.optimizer_calls == 1
    assert not torch.equal(before, worker.model.actor.scale.detach())
    assert worker.model.actor.grad_enabled_calls == [False, False, True, True]
    state = worker._task159_p2_optimizer_guard_state
    assert state["training_microbatches"] == 1
    assert state["teacher_scored_training_microbatches"] == 1
    assert state["teacher_real_forward_calls"] == 2
    assert state["teacher_no_grad_forwards"] == 2
    assert state["teacher_dummy_forward_calls"] == 0
    assert worker.last_status["task86/policy_entropy_available"] == 1.0
    assert worker.last_status["task86/action_targets_only"] == 1.0
    assert worker.last_status["terminal_rlsd/delta_abs_mean"] > 0.0
    assert worker.last_status["terminal_rlsd/effective_weight_changed_ratio"] > 0.0

    experience.metadata["global_step"] = 1
    output = worker.ppo_train(experience)
    receipt_path = evidence / "optimizer_step_events" / "rank_00_update_01_gate.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert output.metadata["train_status"]["policy_update_steps"] == 1.0
    assert receipt["schema"] == "task160_c_update_gate_receipt_v1"
    assert receipt["status"] == "UPDATE_SIGNAL_PASS"
    assert receipt["progress"]["completed_optimizer_steps"] == 1
    assert receipt["progress"]["teacher_real_forward_calls"] == 2
    assert receipt["rlsd_activation_metrics"]["terminal_rlsd/delta_abs_mean"] > 0.0

    state["teacher_no_grad_forwards"] += 1
    with pytest.raises(ValueError, match="observed no-grad model calls differ"):
        worker.ppo_train(experience)
    assert worker.strategy.optimizer_calls == 1
    assert json.loads(receipt_path.read_text(encoding="utf-8")) == receipt

    chunks = [
        json.loads(line)
        for line in (evidence / "student_chunk_memory" / "rank_00.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert [event["status"] for event in chunks] == ["SUCCESS", "SUCCESS"]
    assert all(event["entropy_metric"]["status"] == "AVAILABLE" for event in chunks)
    position_receipt = next((evidence / "actor_turn_positions").glob("*.json"))
    assert json.loads(position_receipt.read_text(encoding="utf-8"))["valid_turn_count"] == 2
