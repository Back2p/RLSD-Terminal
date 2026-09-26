import hashlib
import json

import torch
import pytest

from attach_oracle_guidelines import attach_guideline, load_guidelines
from terminal_rlsd import build_teacher_batch, build_terminal_rlsd_advantages


class FakeTokenizer:
    pad_token_id = 0

    def apply_chat_template(self, messages, tokenize, add_generation_prompt):
        assert tokenize is True
        assert add_generation_prompt is False
        # A deterministic template surrogate; the important invariant is that
        # the teacher prefix is longer and the response is copied verbatim.
        return [len(messages), sum(len(message["content"]) for message in messages)]


def test_lambda_zero_and_one_follow_formula():
    teacher = torch.tensor([[0.0, 1.0, -1.0]])
    student = torch.tensor([[0.0, 0.0, 0.0]])
    advantages = torch.tensor([[2.0, 2.0, -2.0]])
    mask = torch.ones_like(advantages)

    baseline, _ = build_terminal_rlsd_advantages(teacher, student, advantages, mask, 0.0, 0.2)
    assert torch.equal(baseline, advantages)

    actual, _ = build_terminal_rlsd_advantages(teacher, student, advantages, mask, 1.0, 0.2)
    expected = advantages * torch.tensor([[1.0, 1.2, 1.2]])
    assert torch.allclose(actual, expected)

    mixed, _ = build_terminal_rlsd_advantages(teacher, student, advantages, mask, 0.5, 0.2)
    assert torch.allclose(mixed, (advantages + expected) / 2)


def test_positive_negative_and_zero_advantage_direction():
    teacher = torch.tensor([[1.0, -1.0, 1.0, -1.0]])
    student = torch.zeros_like(teacher)
    advantages = torch.tensor([[2.0, 2.0, -2.0, -2.0]])
    result, _ = build_terminal_rlsd_advantages(teacher, student, advantages, torch.ones_like(teacher), 1.0, 10.0)
    assert result[0, 0] > advantages[0, 0]  # positive A, teacher supports token
    assert result[0, 1] < advantages[0, 1]  # positive A, teacher disfavors token
    assert result[0, 2] > advantages[0, 2]  # negative A, teacher supports token
    assert result[0, 3] < advantages[0, 3]  # negative A, teacher disfavors token

    zero, _ = build_terminal_rlsd_advantages(
        teacher, student, torch.zeros_like(teacher), torch.ones_like(teacher), 1.0, 0.2
    )
    assert torch.equal(zero, torch.zeros_like(teacher))


def test_multiturn_loss_mask_is_the_only_credit_mask():
    # [A1 A1][O1 O1 O1][A2 A2][O2][A3]
    mask = torch.tensor([[1, 1, 0, 0, 0, 1, 1, 0, 1]], dtype=torch.float)
    teacher = torch.tensor([[0.4, -0.4, 99.0, 99.0, 99.0, 0.2, -0.2, 99.0, 0.1]])
    student = torch.zeros_like(teacher)
    advantages = torch.ones_like(teacher)
    result, metrics = build_terminal_rlsd_advantages(teacher, student, advantages, mask, 1.0, 10.0)
    assert torch.equal(result[mask == 0], advantages[mask == 0])
    assert metrics["action_token_ratio"] == pytest.approx(5 / 9)

    # The existing actor reduction must still ignore observations.
    log_probs = torch.tensor([[1.0, 1.0, 100.0, 100.0, 100.0, 1.0, 1.0, 100.0, 1.0]], requires_grad=True)
    loss = -(log_probs * result * mask).sum() / mask.sum()
    loss.backward()
    assert torch.equal(log_probs.grad[mask == 0], torch.zeros_like(log_probs.grad[mask == 0]))


def test_direct_rlsd_reports_nontrivial_action_weight_without_changing_non_action_values():
    teacher = torch.tensor([[0.3, -0.3, 99.0, 0.2, -0.2, 99.0]])
    student = torch.zeros_like(teacher)
    advantages = torch.tensor([[1.0, 1.0, 7.0, -1.0, -1.0, 7.0]])
    mask = torch.tensor([[1, 1, 0, 1, 1, 0]], dtype=torch.float)

    result, metrics = build_terminal_rlsd_advantages(teacher, student, advantages, mask, 0.5, 0.2)

    assert metrics["nontrivial_token_weight_variation"] is True
    assert metrics["nontrivial_token_weight_fraction"] > 0.0
    assert metrics["nontrivial_token_advantage_variation"] is True
    assert metrics["outside_action_advantages_unchanged"] is True
    assert torch.equal(result[mask == 0], advantages[mask == 0])


def test_padding_alignment_preserves_exact_multiturn_response_suffix():
    prompts = [
        [{"role": "system", "content": "S"}, {"role": "user", "content": "Q1"}],
        [{"role": "system", "content": "S"}, {"role": "user", "content": "Q2 longer"}],
    ]
    responses = [[11, 12, 13, 14], [21, 22]]
    batch = build_teacher_batch(
        FakeTokenizer(), prompts, responses, ["fix port", "restart service"]
    )
    assert batch.input_ids.shape[0] == 2
    assert batch.attention_mask.shape == batch.input_ids.shape
    for row, (start, end) in enumerate(batch.target_slices):
        assert batch.input_ids[row, start:end].tolist() == batch.target_response_ids[row]
        assert batch.target_response_ids[row] == responses[row]
    assert batch.input_ids.shape[1] > max(map(len, responses))


def test_feature_flag_off_and_homogeneous_groups_are_baseline_safe():
    rewards = torch.tensor([1.0, 1.0, 0.0, 0.0])
    # A centered GRPO group with homogeneous outcomes has no useful signal.
    for group in (rewards[:2], rewards[2:]):
        centered = group - group.mean()
        assert torch.equal(centered, torch.zeros_like(centered))

    advantages = torch.tensor([[1.0, 1.0], [-1.0, -1.0]])
    mask = torch.ones_like(advantages)
    teacher = torch.tensor([[9.0, -9.0], [9.0, -9.0]])
    student = torch.zeros_like(teacher)
    disabled = advantages.clone()
    transformed, _ = build_terminal_rlsd_advantages(teacher, student, disabled, mask, 0.0, 0.2)
    assert torch.equal(transformed, disabled)


def test_oracle_sidecar_stays_out_of_student_prompt(tmp_path):
    oracle_path = tmp_path / "oracle.jsonl"
    oracle_path.write_text(
        '{"task_id":"task_1","oracle_guideline":"check port","source":"verified_solution"}\n',
        encoding="utf-8",
    )
    guidelines = load_guidelines(oracle_path)
    row = {
        "task_dir": "/tmp/task_1",
        "prompt": [{"role": "user", "content": "original question"}],
        "extra_info": {"max_time": 1},
    }
    attached = attach_guideline(row, guidelines)
    assert attached["extra_info"]["oracle_guideline"] == "check port"
    assert "oracle_guideline" not in attached["prompt"][0]["content"]


def test_canonical_monday_guideline_manifest_is_hash_checked_and_sidecar_only(tmp_path):
    records = []
    for index in range(40):
        records.append(
            {
                "task_id": f"task_{index:02d}",
                "role": "TRAIN36" if index < 36 else "DEV4_METHOD_GATE",
                "oracle_guideline": f"verified solution {index}",
                "teacher_only": True,
                "student_prompt_inclusion": False,
            }
        )
    payload = {
        "schema_version": "formal_v23_monday_teacher_guideline_manifest_v1",
        "status": "MONDAY_TEACHER_GUIDELINES_40_OF_40_FROZEN_BEFORE_MODEL_CALL",
        "coverage": {"train36": 36, "DEV4": 4, "total": 40},
        "duplicate_task_count": 0,
        "records": records,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["canonical_manifest_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    path = tmp_path / "monday_guidelines.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    guidelines = load_guidelines(path)
    assert len(guidelines) == 40
    row = {
        "task_id": "task_00",
        "prompt": [{"role": "user", "content": "unchanged student task"}],
        "extra_info": {"task_id": "task_00", "other": "metadata"},
    }
    prompt_before = json.dumps(row["prompt"], sort_keys=True)
    attached = attach_guideline(row, guidelines)
    assert json.dumps(attached["prompt"], sort_keys=True) == prompt_before
    assert attached["extra_info"]["oracle_guideline"] == "verified solution 0"
    assert "oracle_guideline" not in attached["prompt"][0]["content"]

    payload["records"][0]["oracle_guideline"] = "tampered"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="canonical SHA256 mismatch"):
        load_guidelines(path)
