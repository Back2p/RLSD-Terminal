from __future__ import annotations

from types import SimpleNamespace

import pytest

from terminal_rlsd.task86_turnwise import (
    make_episode_reward_carrier,
    attach_teacher_guideline_context,
    attach_turn_scores,
    build_turn_position_receipt,
    pack_turnwise_examples,
    redacted_turn_provenance,
    require_production_sampled_token_source,
    SYNTHETIC_SAMPLED_TOKEN_SOURCE,
    validate_decoded_action_binding,
    validate_teacher_turn_targets,
    validate_turn_sampling_binding,
    validate_turn_score_binding,
)
from terminal_rlsd.task86_turnwise import make_turn_record
from scripts.turn_credit_pilot_train import _task86_mesh_dp_size


class TinyTokenizer:
    eos_token = "<eos>"
    eos_token_id = 2

    def __init__(self):
        self.vocab: dict[str, int] = {}

    def _encode(self, text: str) -> list[int]:
        tokens = text.split()
        result = []
        for token in tokens:
            result.append(self.vocab.setdefault(token, len(self.vocab) + 10))
        return result or [3]

    def apply_chat_template(self, messages, **kwargs):
        assert kwargs == {
            "add_generation_prompt": True,
            "add_special_tokens": False,
            "return_dict": True,
            "tokenize": True,
        }
        serialized = "\n".join(f"{message['role']}:{message['content']}" for message in messages)
        return {"input_ids": self._encode(serialized)}

    def decode(self, token_ids, *, skip_special_tokens, clean_up_tokenization_spaces):
        del skip_special_tokens, clean_up_tokenization_spaces
        inverse = {value: key for key, value in self.vocab.items()}
        return " ".join(inverse[int(value)] for value in token_ids)


def _turn(episode_id: str, index: int, prompt_ids: list[int], response_ids: list[int]):
    return make_turn_record(
        episode_id=episode_id,
        task_id="task-synthetic",
        turn_index=index,
        sampling_prompt_messages=[
            {"role": "system", "content": "synthetic system"},
            {"role": "user", "content": "synthetic prompt" if index == 0 else "normalized history"},
        ],
        sampling_prompt_token_ids=prompt_ids,
        sampled_action_token_ids=response_ids,
        sampled_token_source=SYNTHETIC_SAMPLED_TOKEN_SOURCE,
        generated_action="<command>ls -la</command>" if index == 0 else "<command>pwd</command>",
        environment_action="ls -la" if index == 0 else "pwd",
        observations=[{"role": "user", "content": f"synthetic observation {index}"}],
        stop_reason="stop",
        step_reward=0.0,
        returncode=0,
    )


def _episode(episode_id: str, turns):
    return {
        "rollout_id": episode_id,
        "task_id": "task-synthetic",
        "group_id": "task-synthetic",
        "turns": turns,
    }


def test_episode_reward_carrier_is_active_for_grpo_but_not_an_actor_target():
    carrier = make_episode_reward_carrier(2)
    assert carrier == {
        "schema": "task86_episode_reward_carrier_v1",
        "response_ids": [2],
        "response_mask": [1],
        "loss_mask": [0],
        "actor_target": False,
    }
    with pytest.raises(ValueError, match="non-negative integer EOS"):
        make_episode_reward_carrier(True)


def test_raw_sampled_action_ids_are_not_replaced_with_parsed_command_ids():
    turn = _turn("ep-1", 0, [1, 2], [31, 32, 33])
    validate_turn_sampling_binding(
        turn,
        request_prompt_token_ids=[1, 2],
        engine_response_token_ids=[31, 32, 33],
    )
    with pytest.raises(ValueError, match="raw inference-engine completion"):
        validate_turn_sampling_binding(
            turn,
            request_prompt_token_ids=[1, 2],
            engine_response_token_ids=[7, 8],  # the re-tokenized bare command is a different target
        )


def test_synthetic_sampled_ids_cannot_enter_production_training_batch():
    episode = _episode("ep-1", [_turn("ep-1", 0, [1, 2], [31, 32])])
    with pytest.raises(ValueError, match="refuses synthetic sampled-token provenance"):
        require_production_sampled_token_source([episode])


def test_turn_two_prompt_is_bound_to_its_own_normalized_history():
    turn = _turn("ep-1", 1, [4, 5, 6, 7], [41, 42])
    validate_turn_sampling_binding(
        turn,
        request_prompt_token_ids=[4, 5, 6, 7],
        engine_response_token_ids=[41, 42],
    )
    with pytest.raises(ValueError, match="exact inference request"):
        validate_turn_sampling_binding(
            turn,
            request_prompt_token_ids=[4, 5, 6, 99],
            engine_response_token_ids=[41, 42],
        )


def test_decoded_parser_input_must_match_original_sampled_ids():
    tokenizer = TinyTokenizer()
    action = "<command>ls -la</command>"
    ids = tokenizer._encode(action)
    turn = _turn("ep-1", 0, [1], ids)
    validate_decoded_action_binding(turn, tokenizer=tokenizer, generated_action=action)
    with pytest.raises(ValueError, match="parser input text"):
        validate_decoded_action_binding(turn, tokenizer=tokenizer, generated_action="ls -la")


def test_teacher_scores_reuse_student_targets_but_not_student_prompt():
    tokenizer = TinyTokenizer()
    episode = _episode("ep-1", [_turn("ep-1", 0, [1, 2], [31, 32])])
    attach_teacher_guideline_context(
        episode,
        guideline="frozen TRAIN-only guideline",
        tokenizer=tokenizer,
        guideline_prefix="Teacher-only: ",
    )
    validate_teacher_turn_targets(episode)
    turn = episode["turns"][0]
    assert turn["teacher_prompt_token_ids"] != turn["sampling_prompt_token_ids"]
    assert turn["teacher_target_response_ids"] == turn["sampled_action_token_ids"]
    turn["teacher_target_response_ids"] = [999]
    with pytest.raises(ValueError, match="Teacher context/target"):
        validate_teacher_turn_targets(episode)


def test_packing_maps_each_turn_to_its_exact_action_span_and_preserves_episode_grouping():
    first = _episode("ep-1", [_turn("ep-1", 0, [1, 2], [31, 32, 33]), _turn("ep-1", 1, [1, 2, 3, 4], [41, 42])])
    second = _episode("ep-2", [_turn("ep-2", 0, [5, 6, 7], [51, 52, 53, 54])])
    packed = pack_turnwise_examples([first, second], pad_token_id=0, dispatch_multiple=2)
    assert packed["episode_turn_ranges"] == [(0, 2), (2, 3)]
    assert packed["episode_indices"] == [0, 0, 1, -1]
    assert packed["turn_indices"] == [0, 1, 0, -1]
    assert packed["valid_turn_count"] == 3
    assert packed["padding_row_count"] == 1
    for index in range(packed["valid_turn_count"]):
        start, end = packed["position_spans"][index]["action_target_positions"]
        response = packed["response_ids"][index][: packed["response_lengths"][index]]
        assert packed["sequences"][index][start:end] == response
        assert packed["loss_mask"][index][: packed["response_lengths"][index]] == [1] * len(response)
        assert packed["position_spans"][index]["valid_turn"] is True
        logprob_start, logprob_end = packed["position_spans"][index]["action_logprob_positions"]
        assert packed["sequences"][index][logprob_start + 1 : logprob_end + 1] == response
    assert sum(packed["loss_mask"][-1]) == 0
    assert packed["position_spans"][-1]["valid_turn"] is False
    assert packed["turn_identity_map"][-1]["valid_turn"] is False


def test_actual_dp_size_drives_padding_and_padding_rows_are_not_training_targets():
    # Eight actor workers can all report a DP world size of four. Counting
    # distinct values would incorrectly dispatch with multiple=1.
    group = SimpleNamespace(
        actor_infos=[SimpleNamespace(rank=SimpleNamespace(dp_size=4)) for _ in range(8)]
    )
    dp_size = _task86_mesh_dp_size(group, label="policy score")
    assert dp_size == 4

    episodes = [
        _episode("ep-1", [_turn("ep-1", 0, [1, 2], [31]), _turn("ep-1", 1, [1, 2, 3], [32])]),
        _episode("ep-2", [_turn("ep-2", 0, [4, 5], [41])]),
        _episode("ep-3", [_turn("ep-3", 0, [6, 7], [51]), _turn("ep-3", 1, [6, 7, 8], [52])]),
    ]
    packed = pack_turnwise_examples(episodes, pad_token_id=0, dispatch_multiple=dp_size)

    assert packed["valid_turn_count"] == 5
    assert packed["padding_row_count"] == 3
    assert len(packed["sequences"]) == 8
    assert packed["episode_turn_ranges"] == [(0, 2), (2, 3), (3, 5)]
    assert packed["episode_indices"] == [0, 0, 1, 2, 2, -1, -1, -1]
    assert packed["turn_indices"] == [0, 1, 0, 0, 1, -1, -1, -1]
    assert all(sum(mask) > 0 for mask in packed["loss_mask"][:5])
    assert all(sum(mask) == 0 for mask in packed["loss_mask"][5:])
    assert all(span["valid_turn"] is False for span in packed["position_spans"][5:])


def test_mesh_dp_size_rejects_inconsistent_rank_metadata():
    group = SimpleNamespace(
        actor_infos=[
            SimpleNamespace(rank=SimpleNamespace(dp_size=4)),
            SimpleNamespace(rank=SimpleNamespace(dp_size=2)),
        ]
    )
    with pytest.raises(RuntimeError, match="inconsistent data-parallel"):
        _task86_mesh_dp_size(group, label="policy score")


def test_packer_rejects_action_mask_that_includes_non_action_template_positions():
    episode = _episode("ep-1", [_turn("ep-1", 0, [1, 2], [31, 32])])
    episode["turns"][0]["action_mask"] = [1, 0]
    with pytest.raises(ValueError, match="action mask"):
        pack_turnwise_examples([episode], pad_token_id=0)


def test_actor_position_receipt_binds_episode_turn_prompt_target_and_logprob_positions():
    episode = _episode("ep-1", [_turn("ep-1", 0, [1, 2], [31, 32]), _turn("ep-1", 1, [1, 2, 3], [41])])
    packed = pack_turnwise_examples([episode], pad_token_id=0)
    receipt = build_turn_position_receipt([episode], packed)
    assert receipt["schema"] == "task86_actor_turn_position_receipt_v1"
    assert receipt["episode_turn_ranges"] == [[0, 2]]
    assert receipt["valid_turn_count"] == 2
    assert receipt["non_action_target_token_count"] == 0
    assert [item["turn_index"] for item in receipt["turns"]] == [0, 1]
    assert all(item["action_loss_token_count"] == item["target_token_count"] for item in receipt["turns"])
    packed["turn_identity_map"][1]["target_token_ids_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="does not bind"):
        build_turn_position_receipt([episode], packed)


def test_redacted_provenance_keeps_hashes_but_not_raw_prompt_action_or_observation():
    episode = _episode("ep-1", [_turn("ep-1", 0, [1, 2], [31, 32])])
    redacted = redacted_turn_provenance([episode])[0]
    serialized = str(redacted)
    assert "<command>ls -la</command>" not in serialized
    assert "synthetic observation 0" not in serialized
    assert "sampling_prompt_messages" not in serialized
    assert redacted["turn_representation_schema"] == "task86_sampled_turn_v1"
    assert redacted["turns"][0]["sampled_action_token_count"] == 2


def test_old_policy_score_binding_detects_prompt_or_target_drift():
    episode = _episode("ep-1", [_turn("ep-1", 0, [1, 2], [31, 32])])
    attach_turn_scores([episode], [[-0.1, -0.2]], field="old_action_log_probs")
    turn = episode["turns"][0]
    validate_turn_score_binding(turn, score_field="old_action_log_probs")
    turn["sampling_prompt_token_ids"][-1] = 99
    with pytest.raises(ValueError, match="prompt token hash mismatch"):
        validate_turn_score_binding(turn, score_field="old_action_log_probs")


def test_real_skyrl_policy_loss_action_targets_only_has_no_padding_target_gradient():
    torch = pytest.importorskip("torch")
    pytest.importorskip("skyrl_train.workers.worker")
    from skyrl_train.workers.worker import PolicyLoss

    policy_loss = PolicyLoss(loss_reduction="token_mean")
    student = torch.tensor([[-0.2, -0.4, 0.0], [-0.1, -0.3, -0.5]], requires_grad=True)
    old = torch.tensor([[-0.25, -0.35, 0.0], [-0.15, -0.25, -0.45]])
    advantage = torch.tensor([[1.0, 1.0, 0.0], [-0.5, -0.5, -0.5]])
    mask = torch.tensor([[1.0, 1.0, 0.0], [1.0, 1.0, 1.0]])
    loss, _ = policy_loss(student, old, advantage, loss_mask=mask)
    loss.backward()
    assert torch.all(student.grad[mask == 0] == 0)
    assert torch.all(torch.isfinite(student.grad[mask == 1]))
    assert torch.any(student.grad[mask == 1] != 0)
