import json
import importlib.util
from pathlib import Path

import pytest

from terminal_rlsd import (
    HierarchicalCreditConfig,
    TurnCreditConfig,
    assert_teacher_targets_equal,
    attach_token_credit_evidence,
    build_trajectory_provenance,
    estimate_turn_credit,
    build_hierarchical_terminal_rlsd_advantages,
    validate_provenance,
)
from terminal_rlsd.hindsight_credit import (
    HindsightCreditConfig,
    estimate_hindsight_turn_credit,
    parse_hindsight_credit,
)


_TRAIN_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "turn_credit_pilot_train.py"
_TRAIN_SPEC = importlib.util.spec_from_file_location("turn_credit_pilot_train", _TRAIN_SCRIPT)
_TRAIN_MODULE = importlib.util.module_from_spec(_TRAIN_SPEC)
assert _TRAIN_SPEC and _TRAIN_SPEC.loader
_TRAIN_SPEC.loader.exec_module(_TRAIN_MODULE)


def make_record(*, rollout_id="r0", group_id="g0", advantage=1.0, nlls=(1.0, 2.0)):
    response = list(range(100, 108))
    mask = [0, 0, 1, 1, 0, 1, 1, 0]
    return build_trajectory_provenance(
        task_id="task_smoke",
        rollout_id=rollout_id,
        group_id=group_id,
        seed=11,
        condition="smoke",
        terminal_reward=1.0 if advantage > 0 else 0.0,
        trajectory_advantage=advantage,
        response_token_ids=response,
        loss_mask=mask,
        termination_reason="stop",
        action_texts=["<command>a</command>", "<action>done</action>"],
        observation_texts=["obs-1", "obs-2"],
        student_log_probs=[-0.5, -0.5, -nlls[0], -nlls[0], -0.2, -nlls[1], -nlls[1], -0.1],
        teacher_target_response_ids=response,
    )


def test_paired_rollout_seed_is_method_independent_and_turn_specific():
    seed = _TRAIN_MODULE._paired_rollout_seed
    first = seed(17, "task_a", 2, 3, 0)
    assert first == seed(17, "task_a", 2, 3, 0)
    assert first == seed(17, "task_a", 2, 3, 0)  # same identity across all four methods
    assert first != seed(17, "task_a", 2, 3, 1)
    assert first != seed(17, "task_a", 2, 2, 0)


def test_loss_mask_runs_and_round_trip_preserve_multiturn_mapping():
    record = make_record()
    validate_provenance(record)
    assert record.prefix_end == 2
    assert [(turn.action_start, turn.action_end) for turn in record.turns] == [(2, 4), (5, 7)]
    assert record.turns[0].observation_token_ids == (104,)
    assert record.turns[1].observation_token_ids == (107,)
    restored = type(record).from_dict(json.loads(json.dumps(record.to_dict())))
    assert restored.to_dict() == record.to_dict()


def test_observation_template_tokens_never_receive_action_credit():
    record = make_record()
    for turn in record.turns:
        assert all(value == 1 for value in record.loss_mask[turn.action_start : turn.action_end])
        assert all(value == 0 for value in record.loss_mask[turn.observation_start : turn.observation_end])


def test_teacher_target_ids_must_match_student_response():
    assert_teacher_targets_equal([1, 2], [1, 2])
    with pytest.raises(ValueError, match="teacher target response IDs"):
        assert_teacher_targets_equal([1, 2], [1, 3])


def test_disabled_estimator_reports_explicit_baseline_fallback():
    result, diagnostics = estimate_turn_credit(None, [make_record()], TurnCreditConfig())
    assert diagnostics["fallback"] == "feature_disabled_episode_advantage_broadcast"
    assert result[("r0", 0)] == 1.0
    assert result[("r0", 1)] == 1.0


def test_enabled_estimator_has_finite_nontrivial_turn_variation():
    positive = make_record(rollout_id="r0", group_id="g", advantage=1.0, nlls=(1.0, 3.0))
    negative = make_record(rollout_id="r1", group_id="g", advantage=-1.0, nlls=(2.0, 1.0))
    result, diagnostics = estimate_turn_credit(
        None,
        [positive, negative],
        TurnCreditConfig(enabled=True, mix=0.5, criticality_clip=1.0),
    )
    assert diagnostics["feature_enabled"] is True
    assert diagnostics["nontrivial_turn_variation"] is True
    assert all(value == value and abs(value) < 10 for value in result.values())


def test_enabled_estimator_fails_closed_without_student_nll():
    record = build_trajectory_provenance(
        task_id="task",
        rollout_id="r",
        group_id="g",
        seed=None,
        condition="smoke",
        terminal_reward=0.0,
        trajectory_advantage=0.0,
        response_token_ids=[1, 2],
        loss_mask=[1, 0],
        termination_reason="length",
    )
    with pytest.raises(ValueError, match="student mean_nll"):
        estimate_turn_credit(None, [record], TurnCreditConfig(enabled=True))


def test_one_turn_and_homogeneous_advantage_are_stable():
    record = build_trajectory_provenance(
        task_id="task",
        rollout_id="r",
        group_id="g",
        seed=None,
        condition="smoke",
        terminal_reward=0.0,
        trajectory_advantage=0.0,
        response_token_ids=[1, 2, 3],
        loss_mask=[0, 1, 0],
        termination_reason="stop",
        student_log_probs=[-1.0, -2.0, -1.0],
    )
    result, diagnostics = estimate_turn_credit(None, [record], TurnCreditConfig(enabled=True))
    assert result[("r", 0)] == 0.0
    assert diagnostics["groups"]["g"]["homogeneous_criticality"] is True


def test_hindsight_parser_requires_exact_bounded_records():
    config = HindsightCreditConfig()
    rows = parse_hindsight_credit(
        '[{"turn_index": 0, "credit_score": -0.2, "uncertainty": 0.1}, '
        '{"turn_index": 1, "credit_score": 0.4, "uncertainty": 0.2}]',
        2,
        config,
    )
    assert [int(row["turn_index"]) for row in rows] == [0, 1]
    with pytest.raises(ValueError, match="exactly"):
        parse_hindsight_credit(
            '[{"turn_index": 0, "credit_score": 0.0, "uncertainty": 0.1, "extra": 1}]',
            1,
            config,
        )
    with pytest.raises(ValueError, match="out of range"):
        parse_hindsight_credit(
            '[{"turn_index": 0, "credit_score": 2.0, "uncertainty": 0.1}]',
            1,
            config,
        )


def test_hindsight_transform_preserves_zero_and_has_bounded_turn_variation():
    config = HindsightCreditConfig(beta=0.5, criticality_clip=1.0)
    values, diagnostics = estimate_hindsight_turn_credit(
        [1.0, -1.0],
        {
            "r0": [
                {"turn_index": 0, "credit_score": -1.0, "uncertainty": 0.0},
                {"turn_index": 1, "credit_score": 1.0, "uncertainty": 0.0},
            ],
            "r1": [{"turn_index": 0, "credit_score": 0.0, "uncertainty": 0.0}],
        },
        {"r0": 2, "r1": 1},
        config,
    )
    assert values[("r0", 0)] != values[("r0", 1)]
    assert values[("r1", 0)] == -1.0
    assert diagnostics["critic_fallback_count"] == 0
    zero_values, _ = estimate_hindsight_turn_credit(
        [0.0],
        {"r0": [{"turn_index": 0, "credit_score": 1.0, "uncertainty": 0.0}]},
        {"r0": 1},
        config,
    )
    assert zero_values[("r0", 0)] == 0.0


def _hierarchical_record(*, with_teacher_targets=True):
    response = [10, 11, 12, 13, 14, 15]
    return build_trajectory_provenance(
        task_id="task_hierarchical",
        rollout_id="r0",
        group_id="g0",
        seed=13,
        condition="hindsight_turn_plus_rlsd_token",
        terminal_reward=1.0,
        trajectory_advantage=2.0,
        response_token_ids=response,
        loss_mask=[1, 1, 0, 1, 1, 0],
        termination_reason="stop",
        student_log_probs=[0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        teacher_log_probs=[0.4, -0.4, 9.0, 0.2, -0.2, 9.0],
        teacher_target_response_ids=response if with_teacher_targets else None,
    )


def test_hierarchical_uses_turn_sign_and_zeroes_observation_credit():
    import torch

    record = _hierarchical_record()
    result, diagnostics = build_hierarchical_terminal_rlsd_advantages(
        torch.tensor([[0.4, -0.4, 9.0, 0.2, -0.2, 9.0]]),
        torch.zeros((1, 6)),
        torch.full((1, 6), 2.0),
        torch.tensor([[1, 1, 0, 1, 1, 0]]),
        [record],
        {("r0", 0): 1.0, ("r0", 1): -1.0},
        HierarchicalCreditConfig(),
    )
    # Turn 1 is negative even though the episode advantage is positive.  The
    # second turn must therefore use sign(A_turn), not sign(A_episode).
    assert result[0, :2].tolist() == pytest.approx([1.1, 0.9])
    assert result[0, 3:5].tolist() == pytest.approx([-0.9093654, -1.1])
    assert torch.equal(result[0, [2, 5]], torch.zeros(2))
    assert diagnostics["sign_source"] == "A_turn"
    assert diagnostics["teacher_target_ids_equal_student"] is True
    assert diagnostics["nontrivial_turn_variation"] is True
    assert diagnostics["nontrivial_token_variation"] is True
    assert diagnostics["observation_tokens_zero_credit"] is True


def test_hierarchical_zero_turn_cannot_invent_token_credit():
    import torch

    record = _hierarchical_record()
    result, diagnostics = build_hierarchical_terminal_rlsd_advantages(
        torch.tensor([[3.0, -3.0, 9.0, 3.0, -3.0, 9.0]]),
        torch.zeros((1, 6)),
        torch.ones((1, 6)),
        torch.tensor([[1, 1, 0, 1, 1, 0]]),
        [record],
        {("r0", 0): 0.0, ("r0", 1): 0.0},
    )
    assert torch.equal(result, torch.zeros_like(result))
    assert diagnostics["zero_turn_preserved"] is True


def test_hierarchical_fails_closed_without_teacher_target_identity():
    import torch

    record = _hierarchical_record(with_teacher_targets=False)
    with pytest.raises(ValueError, match="teacher target IDs"):
        build_hierarchical_terminal_rlsd_advantages(
            torch.zeros((1, 6)),
            torch.zeros((1, 6)),
            torch.ones((1, 6)),
            torch.tensor([[1, 1, 0, 1, 1, 0]]),
            [record],
            {("r0", 0): 1.0, ("r0", 1): 1.0},
        )


def test_hierarchical_fails_closed_on_teacher_target_mismatch():
    from dataclasses import replace
    import torch

    record = replace(_hierarchical_record(), teacher_target_response_ids=(10, 11, 12, 13, 14, 99))
    with pytest.raises(ValueError, match="differ from student"):
        build_hierarchical_terminal_rlsd_advantages(
            torch.zeros((1, 6)),
            torch.zeros((1, 6)),
            torch.ones((1, 6)),
            torch.tensor([[1, 1, 0, 1, 1, 0]]),
            [record],
            {("r0", 0): 1.0, ("r0", 1): 1.0},
        )


def test_token_credit_evidence_preserves_turn_credit_provenance():
    record = _hierarchical_record()
    updated = attach_token_credit_evidence(
        record,
        {
            0: {
                "teacher_student_delta": [0.1, -0.1],
                "raw_token_weight": [1.1, 0.9],
                "clipped_token_weight": [1.1, 0.9],
                "effective_multiplier": [1.05, 0.95],
                "token_advantage": [1.05, 0.95],
                "critic_score": 0.8,
                "critic_z": 1.0,
                "turn_advantage": 1.0,
                "critic_fallback": False,
            },
            1: {
                "teacher_student_delta": [0.2, -0.2],
                "raw_token_weight": [0.8, 1.2],
                "clipped_token_weight": [0.8, 1.2],
                "effective_multiplier": [0.9, 1.1],
                "token_advantage": [-0.9, -1.1],
                "critic_score": -0.4,
                "critic_z": -1.0,
                "turn_advantage": -1.0,
                "critic_fallback": False,
            },
        },
    )
    assert updated.turns[0].critic_score == 0.8
    assert updated.turns[1].turn_advantage == -1.0
    assert updated.turns[0].critic_fallback is False
    assert updated.to_dict()["turns"][0]["critic_z"] == 1.0
