from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import torch


def _load_module():
    path = Path(__file__).resolve().parents[1] / "scripts" / "turn_credit_pilot_train.py"
    spec = importlib.util.spec_from_file_location("turn_credit_pilot_train_worker_identity", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class _Experience:
    def __init__(self):
        self.num_actions = 4
        self.metadata = {
            "teacher_target_response_ids": [[11, 12, 13], [21, 22]],
            "turn_metadata": [
                {
                    "task_id": "task_a",
                    "rollout_id": "rollout_a",
                    "response_ids": [11, 12, 13],
                },
                {
                    "task_id": "task_b",
                    "rollout_id": "rollout_b",
                    "response_ids": [21, 22],
                },
            ],
        }
        # Student layout follows SkyRL: prompt | response | right response padding.
        self.sequences = torch.tensor(
            [
                [1, 2, 3, 11, 12, 13, 0],
                [4, 5, 6, 21, 22, 0, 0],
            ],
            dtype=torch.long,
        )
        # Teacher may have a different privileged prefix, but its final
        # num_actions region must contain the exact sampled response IDs.
        self.teacher_sequences = torch.tensor(
            [
                [90, 91, 92, 93, 11, 12, 13, 0],
                [80, 81, 82, 83, 21, 22, 0, 0],
            ],
            dtype=torch.long,
        )


def test_worker_identity_verifies_metadata_teacher_tensor_and_student_tensor():
    module = _load_module()
    experience = _Experience()

    rows = module._verify_worker_teacher_student_identity(experience)

    assert [row["response_token_count"] for row in rows] == [3, 2]
    assert rows[0]["sampled_response_token_ids"] == [11, 12, 13]
    assert rows[0]["metadata_target_token_ids"] == [11, 12, 13]
    assert rows[0]["teacher_tensor_target_token_ids"] == [11, 12, 13]
    assert rows[0]["student_tensor_response_token_ids"] == [11, 12, 13]


def test_worker_identity_fails_on_teacher_tensor_mismatch():
    module = _load_module()
    experience = _Experience()
    experience.teacher_sequences[0, -4] = 99

    with pytest.raises(ValueError, match="teacher tensor target suffix differs"):
        module._verify_worker_teacher_student_identity(experience)


def test_worker_identity_fails_on_student_tensor_mismatch():
    module = _load_module()
    experience = _Experience()
    experience.sequences[1, -4] = 99

    with pytest.raises(ValueError, match="student tensor response region differs"):
        module._verify_worker_teacher_student_identity(experience)


def test_worker_identity_fails_on_metadata_mismatch():
    module = _load_module()
    experience = _Experience()
    experience.metadata["teacher_target_response_ids"][0][1] = 99

    with pytest.raises(ValueError, match="teacher target metadata differs"):
        module._verify_worker_teacher_student_identity(experience)
