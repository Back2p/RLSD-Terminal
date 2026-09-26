from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import torch


def _load_module():
    path = Path(__file__).resolve().parents[1] / "scripts" / "turn_credit_pilot_train.py"
    spec = importlib.util.spec_from_file_location("turn_credit_pilot_actor_mask", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _experience():
    return SimpleNamespace(
        # Pinned SkyRL's batch_to_experience maps response_mask to action_mask.
        action_mask=torch.tensor(
            [[1, 1, 1, 1, 0, 0], [1, 1, 1, 0, 0, 0]], dtype=torch.int64
        ),
        loss_mask=torch.tensor(
            [[1, 0, 1, 0, 0, 0], [0, 1, 0, 0, 0, 0]], dtype=torch.float32
        ),
        metadata={
            "turn_metadata": [
                {
                    "task_id": "task_a",
                    "rollout_id": "rollout_a",
                    "response_ids": [11, 12, 13, 14],
                    "loss_mask": [1, 0, 1, 0],
                },
                {
                    "task_id": "task_b",
                    "rollout_id": "rollout_b",
                    "response_ids": [21, 22, 23],
                    "loss_mask": [0, 1, 0],
                },
            ]
        },
    )


def test_positive_multiturn_experience_mask_is_attested_without_mutation():
    module = _load_module()
    experience = _experience()
    response_before = experience.action_mask.clone()
    loss_before = experience.loss_mask.clone()

    evidence = module._verify_worker_actor_loss_mask(experience)

    assert evidence["row_count"] == 2
    assert evidence["response_token_count"] == 7
    assert evidence["action_loss_token_count"] == 3
    assert evidence["observation_nonaction_token_count"] == 4
    assert evidence["nonresponse_actor_loss_nonzero_count"] == 0
    assert evidence["observation_actor_loss_nonzero_count"] == 0
    assert evidence["max_abs_loss_mask_on_observation"] == 0.0
    assert evidence["experience_loss_mask_matches_rollout_metadata"] is True
    assert [row["observation_nonaction_token_count"] for row in evidence["row_attestations"]] == [2, 2]
    assert all(row["rollout_loss_mask_matches_experience"] for row in evidence["row_attestations"])
    assert torch.equal(experience.action_mask, response_before)
    assert torch.equal(experience.loss_mask, loss_before)


def test_nonzero_observation_and_nonresponse_loss_mask_fail_closed():
    module = _load_module()
    experience = _experience()
    experience.loss_mask[0, 1] = 1.0  # rollout provenance identifies this as observation/non-action
    experience.loss_mask[1, 5] = 1.0  # response_mask excludes this position

    with pytest.raises(module.ActorLossMaskAttestationError) as caught:
        module._verify_worker_actor_loss_mask(experience)

    evidence = caught.value.evidence
    assert evidence["observation_actor_loss_nonzero_count"] == 1
    assert evidence["nonresponse_actor_loss_nonzero_count"] == 1
    assert evidence["max_abs_loss_mask_on_observation"] == 1.0
    assert evidence["experience_loss_mask_matches_rollout_metadata"] is False
    assert evidence["row_attestations"][0]["observation_nonzero_indices"] == [1]
    assert evidence["row_attestations"][1]["nonresponse_nonzero_indices"] == [5]


def test_nonbinary_rollout_provenance_mask_fails_closed():
    module = _load_module()
    experience = _experience()
    experience.metadata["turn_metadata"][0]["loss_mask"][1] = 0.5

    with pytest.raises(module.ActorLossMaskAttestationError, match="must be binary"):
        module._verify_worker_actor_loss_mask(experience)


def test_worker_persists_mask_attestation_before_parent_training():
    source = (Path(__file__).resolve().parents[1] / "scripts" / "turn_credit_pilot_train.py").read_text(
        encoding="utf-8"
    )
    worker_start = source.index("class TurnCreditPolicyWorker(FSDPPolicyRayActorBase):")
    method_start = source.index("def training_step(self, experience, global_step, local_step, accumulation_steps):", worker_start)
    method_end = source.index("async def init_weight_sync_state", method_start)
    method = source[method_start:method_end]
    verify_index = method.index("_verify_worker_actor_loss_mask(experience)")
    success_event_index = method.index('"event": "actor_loss_mask_verified_pre_optimizer"')
    parent_index = method.index("super().training_step(")
    return_status_index = method.index('status["terminal_rlsd/actor_mask_verified_pre_optimizer"]')
    assert verify_index < success_event_index < parent_index < return_status_index
    assert "actor_loss_mask_attestation_failed_pre_optimizer" in method
    assert 'status["terminal_rlsd/observation_actor_loss_mask_zero"] = 1.0' in method


def test_attestation_append_flushes_and_fsyncs(tmp_path, monkeypatch):
    module = _load_module()
    destination = tmp_path / "accounting.jsonl"
    fsync_fds = []
    monkeypatch.setattr(module.os, "fsync", lambda fd: fsync_fds.append(fd))

    module._append_identity_evidence(
        str(destination),
        {"event": "actor_loss_mask_verified_pre_optimizer", "observation_nonaction_token_count": 4},
    )

    assert fsync_fds
    records = [json.loads(line) for line in destination.read_text(encoding="utf-8").splitlines()]
    assert records == [
        {"event": "actor_loss_mask_verified_pre_optimizer", "observation_nonaction_token_count": 4}
    ]
