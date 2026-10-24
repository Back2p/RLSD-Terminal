from __future__ import annotations

import copy
import asyncio
import builtins
import hashlib
import json
import os
from pathlib import Path
import sys
import types

import pytest

from terminal_rlsd.task159_smoke import (
    ExactOptimizerStepGuard,
    SMOKE_RUN_ID,
    TASK86_FIRST_UPDATE_TASK_IDS,
    _mask_runs,
    build_task86_smoke_worker_env,
    encode_task86_action_response,
    validate_hindsight_update_signal,
    validate_rlsd_update_signal,
    validate_short_ipc_plan,
    validate_single_update_budget,
    token_ids_sha256,
)
from turn_credit_pilot_train import (
    _load_cli_config,
    _task159_install_optimizer_step_guard,
    _task159_run_task86_turnwise_training_step,
)


def _task159_p2re1_config_dir() -> Path:
    configured = os.environ.get("TASK159_P2RE1_CONFIG_DIR")
    return Path(configured) if configured else Path(__file__).parents[1] / "configs/task159_p2re1_seed17"


def _positive_rlsd_metrics(*, action_ratio=0.13, action_targets_only=None):
    result = {
        "terminal_rlsd/teacher_forward_time": 0.02,
        "terminal_rlsd/delta_abs_mean": 0.15,
        "terminal_rlsd/delta_nonzero_ratio": 0.95,
        "terminal_rlsd/effective_weight_changed_ratio": 0.42,
        "terminal_rlsd/effective_advantage_changed_ratio": 0.39,
        "terminal_rlsd/action_token_ratio": action_ratio,
        "policy_update_steps": 1.0,
    }
    if action_targets_only is not None:
        result["task86/action_targets_only"] = action_targets_only
    return result


def test_action_target_only_matrix_requires_explicit_task86_marker():
    assert validate_rlsd_update_signal(
        _positive_rlsd_metrics(action_ratio=1.0, action_targets_only=1.0)
    )["task86/action_targets_only"] == 1.0
    with pytest.raises(ValueError, match="explicit Task86 action_targets_only marker"):
        validate_rlsd_update_signal(_positive_rlsd_metrics(action_ratio=1.0))


@pytest.mark.parametrize("marker", [True, "1", 2, -1])
def test_action_target_only_marker_rejects_unreviewed_types_and_values(marker):
    with pytest.raises(ValueError, match="marker must be numeric 0/1"):
        validate_rlsd_update_signal(
            _positive_rlsd_metrics(action_ratio=1.0, action_targets_only=marker)
        )


class FakeTokenizer:
    def __init__(self, ids: list[int], mask: list[int], *, im_end_id: int | None = None):
        self.ids = ids
        self.mask = mask
        self.eos_token_id = im_end_id
        self.im_end_id = im_end_id

    def convert_tokens_to_ids(self, token):
        assert token == "<|im_end|>"
        return self.im_end_id

    def convert_ids_to_tokens(self, token_id):
        return "<|im_end|>" if token_id == self.im_end_id else "<|unknown|>"

    def apply_chat_template(self, messages, **kwargs):
        assert kwargs["return_assistant_tokens_mask"] is True
        return {"input_ids": self.ids, "assistant_masks": self.mask}


def _messages():
    return [
        {"role": "assistant", "content": "<action>one</action>"},
        {"role": "user", "content": "observation one"},
        {"role": "assistant", "content": "<action>two</action>"},
    ]


def test_task86_mask_is_aligned_to_exact_response_suffix():
    messages = _messages()
    ids = [10, 11, 12, 20, 21, 22, 23]
    mask = [1, 1, 0, 0, 1, 1, 0]
    actual_ids, actual_mask = encode_task86_action_response(
        FakeTokenizer(ids, mask),
        messages,
        custom_chat_template="{% generation %}assistant-only{% endgeneration %}",
        use_conversation_multi_turn=True,
        actual_response_ids=ids,
        sampled_action_token_ids=[[10, 11], [21, 22]],
        expected_action_message_count=2,
        max_response_tokens=6,
    )
    assert actual_ids == ids[:6]
    assert actual_mask == mask[:6]
    assert actual_mask == [1, 1, 0, 0, 1, 1]


def test_task86_mask_excludes_only_verified_template_added_im_end():
    messages = _messages()
    sampled = [[10, 11], [21, 22]]
    ids = [10, 11, 99, 20, 21, 22, 99]
    mask = [1, 1, 1, 0, 1, 1, 1]
    actual_ids, actual_mask = encode_task86_action_response(
        FakeTokenizer(ids, mask, im_end_id=99),
        messages,
        custom_chat_template="{% generation %}assistant-only{% endgeneration %}",
        use_conversation_multi_turn=True,
        actual_response_ids=ids,
        sampled_action_token_ids=sampled,
        expected_action_message_count=2,
        max_response_tokens=len(ids),
    )
    assert actual_ids == ids
    assert actual_mask == [1, 1, 0, 0, 1, 1, 0]
    assert [ids[start:end] for start, end in _mask_runs(actual_mask)] == sampled


def test_task86_mask_rejects_unverified_template_suffix_and_wrong_marker_identity():
    messages = _messages()
    kwargs = {
        "custom_chat_template": "{% generation %}assistant-only{% endgeneration %}",
        "use_conversation_multi_turn": True,
        "actual_response_ids": [10, 11, 98, 20, 21, 22, 99],
        "sampled_action_token_ids": [[10, 11], [21, 22]],
        "expected_action_message_count": 2,
        "max_response_tokens": 16,
    }
    with pytest.raises(ValueError, match="verified template-added"):
        encode_task86_action_response(
            FakeTokenizer(kwargs["actual_response_ids"], [1, 1, 1, 0, 1, 1, 1], im_end_id=99),
            messages,
            **kwargs,
        )

    wrong_identity = dict(kwargs)
    wrong_identity["actual_response_ids"] = [10, 11, 99, 20, 21, 22, 99]
    with pytest.raises(ValueError, match="verified template-added"):
        encode_task86_action_response(
            FakeTokenizer(wrong_identity["actual_response_ids"], [1, 1, 1, 0, 1, 1, 1], im_end_id=98),
            messages,
            **wrong_identity,
        )


def test_task86_mask_rejects_raw_parser_markup_when_history_is_postprocessed():
    # Production TermiGen history uses the parsed command body, while vLLM
    # sampled the full <command>...</command> response. Never coerce these
    # different token sequences into a seemingly aligned Actor mask.
    with pytest.raises(ValueError, match="original sampled vLLM token IDs"):
        encode_task86_action_response(
            FakeTokenizer([10, 11, 99, 20, 21, 22, 99], [1, 1, 1, 0, 1, 1, 1], im_end_id=99),
            _messages(),
            custom_chat_template="{% generation %}assistant-only{% endgeneration %}",
            use_conversation_multi_turn=True,
            actual_response_ids=[10, 11, 99, 20, 21, 22, 99],
            sampled_action_token_ids=[[30, 31, 32], [40, 41, 42]],
            expected_action_message_count=2,
            max_response_tokens=16,
        )


@pytest.mark.parametrize(
    "kwargs, tokenizer, messages, match",
    [
        ({"custom_chat_template": "plain template"}, FakeTokenizer([1, 2, 3], [1, 0, 1]), _messages(), "generation-aware"),
        ({"use_conversation_multi_turn": False}, FakeTokenizer([1, 2, 3], [1, 0, 1]), _messages(), "multi-turn"),
        ({}, FakeTokenizer([1, 2, 3], [0, 0, 0]), _messages(), "all-zero"),
        ({}, FakeTokenizer([1, 2, 3], [1, 0]), _messages(), "mask length"),
        ({}, FakeTokenizer([1, 2, 3], [1, 1, 0]), _messages(), "spans"),
    ],
)
def test_task86_mask_contract_rejects_unproven_alignment(kwargs, tokenizer, messages, match):
    params = {
        "custom_chat_template": "{% generation %}x{% endgeneration %}",
        "use_conversation_multi_turn": True,
        **kwargs,
    }
    with pytest.raises(ValueError, match=match):
        encode_task86_action_response(
            tokenizer,
            messages,
            actual_response_ids=[1, 2, 3],
            sampled_action_token_ids=[[1], [3]],
            expected_action_message_count=2,
            max_response_tokens=16,
            **params,
        )


def test_task86_mask_contract_rejects_response_id_drift_and_truncation_to_zero():
    with pytest.raises(ValueError, match="actual generation suffix"):
        encode_task86_action_response(
            FakeTokenizer([1, 2, 3], [1, 0, 1]),
            _messages(),
            custom_chat_template="{% generation %}x{% endgeneration %}",
            use_conversation_multi_turn=True,
            actual_response_ids=[1, 2, 4],
            sampled_action_token_ids=[[1], [3]],
            expected_action_message_count=2,
            max_response_tokens=16,
        )
    with pytest.raises(ValueError, match="truncation would alter the sampled"):
        encode_task86_action_response(
            FakeTokenizer([1, 2, 3, 4], [1, 1, 0, 1]),
            _messages(),
            custom_chat_template="{% generation %}x{% endgeneration %}",
            use_conversation_multi_turn=True,
            actual_response_ids=[1, 2, 3, 4],
            sampled_action_token_ids=[[1, 2], [4]],
            expected_action_message_count=2,
            max_response_tokens=2,
        )


def test_task86_mask_rejects_retokenized_span_that_differs_from_sampled_vllm_ids():
    with pytest.raises(ValueError, match="original sampled vLLM token IDs"):
        encode_task86_action_response(
            FakeTokenizer([10, 11, 12, 20, 21, 22, 23], [1, 1, 0, 0, 1, 1, 0]),
            _messages(),
            custom_chat_template="{% generation %}assistant-only{% endgeneration %}",
            use_conversation_multi_turn=True,
            actual_response_ids=[10, 11, 12, 20, 21, 22, 23],
            sampled_action_token_ids=[[10, 99], [21, 22]],
            expected_action_message_count=2,
            max_response_tokens=16,
        )


def test_p2re1_sampled_turn_probe_uses_production_turn_packer_and_normalized_history(tmp_path):
    from scripts.task159_p2_smoke_runtime import _sampled_turn_action_probe

    class ByteTokenizer:
        pad_token_id = 0
        eos_token_id = 1

        @staticmethod
        def _encode(text):
            return [value + 10 for value in text.encode("utf-8")]

        def __call__(self, text, *, add_special_tokens=False):
            assert add_special_tokens is False
            return {"input_ids": self._encode(text)}

        def decode(self, token_ids, *, skip_special_tokens, clean_up_tokenization_spaces):
            assert skip_special_tokens is True
            assert clean_up_tokenization_spaces is False
            return bytes(value - 10 for value in token_ids).decode("utf-8")

        def apply_chat_template(self, messages, *, add_generation_prompt, tokenize, **kwargs):
            assert tokenize is True
            return_dict = kwargs.pop("return_dict", False)
            assert kwargs in ({}, {"add_special_tokens": False})
            serialized = "\n".join(f"<{row['role']}>{row['content']}" for row in messages)
            if add_generation_prompt:
                serialized += "\n<assistant>"
            input_ids = self._encode(serialized)
            return {"input_ids": input_ids} if return_dict else input_ids

    class SyntheticSkyRLGymGenerator:
        def _update_engine_input_chat_history(
            self, history, chat_end_index, loss_mask, input_ids, output, new_obs
        ):
            del chat_end_index, loss_mask, input_ids
            updated = [dict(row) for row in history]
            updated.append({"role": "assistant", "content": output})
            updated.extend(dict(row) for row in new_obs)
            token_ids = self.tokenizer.apply_chat_template(
                updated, add_generation_prompt=False, tokenize=True
            )
            return updated, len(updated), [], token_ids

    model_path = tmp_path / "tokenizer"
    model_path.mkdir()
    result = _sampled_turn_action_probe(
        config={
            "task86": {
                "turn_representation_schema": "task86_sampled_turn_v1",
                "model_path": str(model_path),
            }
        },
        project_root=Path(__file__).parents[1],
        tokenizer=ByteTokenizer(),
        template="{% generation %}assistant{% endgeneration %}",
        template_override={"status": "SYNTHETIC_FIXTURE_ONLY"},
        generator_cls=SyntheticSkyRLGymGenerator,
    )

    assert result["status"] == "TASK159_P2R_E1_SAMPLED_TURN_ACTION_MASK_PASS"
    assert result["synthetic_turn_count"] == 2
    assert result["normalized_history_actions_differ_from_raw_sampled_targets"] is True
    assert result["actor_prompt_target_positions_exact"] is True
    assert result["observation_and_template_tokens_outside_actor_targets"] is True
    assert result["normalized_command_substitution_rejected"] is True
    assert result["mismatched_turn2_prompt_rejected"] is True


def test_token_ids_hash_binds_order_and_rejects_coercible_values():
    assert token_ids_sha256([4, 8, 15]) != token_ids_sha256([4, 15, 8])
    with pytest.raises(TypeError):
        token_ids_sha256([True])


def test_task159_vllm_capture_preserves_original_completion_token_ids():
    from types import SimpleNamespace

    from terminal_rlsd.task159_vllm_capture import _postprocess_outputs_with_token_ids, validate_captured_output

    outputs = [
        SimpleNamespace(
            outputs=[SimpleNamespace(text="<command>pwd</command>", finish_reason="stop", token_ids=[11, 12, 13])]
        ),
        SimpleNamespace(
            outputs=[SimpleNamespace(text="<command>ls</command>", finish_reason="length", token_ids=[21, 22])]
        ),
    ]
    captured = _postprocess_outputs_with_token_ids(None, outputs)
    assert captured["response_token_ids"] == [[11, 12, 13], [21, 22]]
    assert validate_captured_output(captured) == {
        "status": "RAW_VLLM_TOKEN_OUTPUT_CONTRACT_PASS",
        "response_count": 2,
    }


def test_task159_vllm_capture_rejects_missing_or_coercible_completion_ids():
    from types import SimpleNamespace

    from terminal_rlsd.task159_vllm_capture import _postprocess_outputs_with_token_ids, validate_captured_output

    missing = [SimpleNamespace(outputs=[SimpleNamespace(text="x", finish_reason="stop")])]
    with pytest.raises(RuntimeError, match="omitted original sampled token IDs"):
        _postprocess_outputs_with_token_ids(None, missing)

    boolean_id = [SimpleNamespace(outputs=[SimpleNamespace(text="x", finish_reason="stop", token_ids=[True])])]
    with pytest.raises(TypeError, match="integer values"):
        _postprocess_outputs_with_token_ids(None, boolean_id)

    with pytest.raises(ValueError, match="equal lengths"):
        validate_captured_output({"responses": ["x"], "stop_reasons": [], "response_token_ids": [[1]]})


def test_task159_vllm_client_adapter_preserves_one_engine_result():
    from terminal_rlsd.task159_vllm_capture import _single_engine_generate_with_raw_tokens

    class FakeEngine:
        async def generate(self, _input_batch):
            return {"responses": ["action"], "stop_reasons": ["stop"], "response_token_ids": [[42, 43]]}

    class FakeClient:
        engines = [FakeEngine()]

    result = asyncio.run(
        _single_engine_generate_with_raw_tokens(
            FakeClient(),
            {"prompts": [[1, 2]], "sampling_params": {"temperature": 0.0}},
        )
    )
    assert result["response_token_ids"] == [[42, 43]]

    FakeClient.engines = [FakeEngine(), FakeEngine()]
    with pytest.raises(RuntimeError, match="exactly one inference engine"):
        asyncio.run(_single_engine_generate_with_raw_tokens(FakeClient(), {"prompts": [[1]]}))


def test_task159_smoke_audit_helpers_bind_critic_and_actual_action_token_identity():
    from scripts.task159_p2_smoke_runtime import (
        _actor_loss_mask_audit,
        _critic_event_contract,
        _optimizer_step_event_audit,
        _rlsd_rank_metric_audit,
        _sampled_action_token_binding,
        _turn_credit_audit,
    )

    rollout_ids = [f"rollout-{index:02d}" for index in range(16)]
    started = {
        "schema": "task159_p2_critic_request_v1",
        "run_id": SMOKE_RUN_ID,
        "execution_commit": "a" * 40,
        "status": "STARTED",
        "requested_trajectory_count": 16,
        "trajectory_ids": [f"critic-{value}" for value in rollout_ids],
    }
    completed = {
        **started,
        "status": "COMPLETED",
        "returned_trajectory_count": 16,
    }
    assert _critic_event_contract(
        [started, completed],
        run_id=SMOKE_RUN_ID,
        execution_commit="a" * 40,
        expected_trajectory_ids=rollout_ids,
    )["pass"] is True
    assert _critic_event_contract(
        [started, {**completed, "execution_commit": "b" * 40}],
        run_id=SMOKE_RUN_ID,
        execution_commit="a" * 40,
        expected_trajectory_ids=rollout_ids,
    )["pass"] is False

    action_ids = [7, 8, 9]
    row = {
        "metadata": {
            "sampled_action_token_id_sha256": [token_ids_sha256(action_ids)],
            "sampled_action_token_counts": [len(action_ids)],
        },
        "turns": [{"action_token_ids": action_ids}],
    }
    assert _sampled_action_token_binding([row]) == {"pass": True, "verified_turn_count": 1}
    changed = copy.deepcopy(row)
    changed["turns"][0]["action_token_ids"][1] = 99
    assert _sampled_action_token_binding([changed])["pass"] is False

    turn_row = {
        "rollout_id": "rollout-a",
        "turns": [{"turn_index": 0, "action_token_ids": action_ids}],
    }
    turn_diagnostics = [
        {
            "turn_credit_records": [
                {
                    "rollout_id": "rollout-a",
                    "turn_index": 0,
                    "action_token_count": len(action_ids),
                    "episode_advantage": 0.5,
                    "turn_advantage": 0.75,
                    "critic_score": 0.8,
                }
            ]
        }
    ]
    assert _turn_credit_audit([turn_row], turn_diagnostics)["pass"] is True
    assert _turn_credit_audit([turn_row], [])["pass"] is False

    mask_row = {
        "response_token_ids": [1, 2, 3, 4, 5, 6, 7],
        "loss_mask": [0, 1, 1, 0, 0, 1, 0],
        "turns": [
            {"action_start": 1, "action_end": 3},
            {"action_start": 5, "action_end": 6},
        ],
    }
    assert _actor_loss_mask_audit([mask_row])["pass"] is True
    observation_in_loss = copy.deepcopy(mask_row)
    observation_in_loss["loss_mask"][3] = 1
    assert _actor_loss_mask_audit([observation_in_loss])["pass"] is False
    missing_action_mask = copy.deepcopy(mask_row)
    missing_action_mask["loss_mask"][2] = 0
    assert _actor_loss_mask_audit([missing_action_mask])["pass"] is False
    all_action_mask = {
        "response_token_ids": [1, 2],
        "loss_mask": [1, 1],
        "turns": [{"action_start": 0, "action_end": 2}],
    }
    assert _actor_loss_mask_audit([all_action_mask])["pass"] is False

    metric_values = {
        "terminal_rlsd/teacher_forward_time": 0.02,
        "terminal_rlsd/delta_abs_mean": 0.15,
        "terminal_rlsd/delta_nonzero_ratio": 0.95,
        "terminal_rlsd/effective_weight_changed_ratio": 0.42,
        "terminal_rlsd/effective_advantage_changed_ratio": 0.39,
        "terminal_rlsd/action_token_ratio": 0.13,
        "policy_update_steps": 1.0,
    }
    summaries = [
        {
            "run_id": SMOKE_RUN_ID,
            "execution_commit": "a" * 40,
            "rank": rank,
            "rlsd_activation_metrics": metric_values,
        }
        for rank in range(4)
    ]
    assert _rlsd_rank_metric_audit(summaries, run_id=SMOKE_RUN_ID, execution_commit="a" * 40)["pass"] is True
    duplicate_rank = copy.deepcopy(summaries)
    duplicate_rank[3]["rank"] = 2
    assert _rlsd_rank_metric_audit(duplicate_rank, run_id=SMOKE_RUN_ID, execution_commit="a" * 40)["pass"] is False
    zero_signal = copy.deepcopy(summaries)
    zero_signal[0]["rlsd_activation_metrics"]["terminal_rlsd/effective_advantage_changed_ratio"] = 0.0
    assert _rlsd_rank_metric_audit(zero_signal, run_id=SMOKE_RUN_ID, execution_commit="a" * 40)["pass"] is False

    optimizer_events = [
        {
            "schema": "task159_p2_optimizer_step_event_v1",
            "run_id": SMOKE_RUN_ID,
            "execution_commit": "a" * 40,
            "rank": rank,
            "attempt": 1,
            "status": status,
        }
        for rank in range(4)
        for status in ("STARTED", "COMPLETED")
    ]
    assert _optimizer_step_event_audit(
        optimizer_events, run_id=SMOKE_RUN_ID, execution_commit="a" * 40
    )["pass"] is True
    duplicate_optimizer_event = copy.deepcopy(optimizer_events)
    duplicate_optimizer_event[-1]["rank"] = 2
    assert _optimizer_step_event_audit(
        duplicate_optimizer_event, run_id=SMOKE_RUN_ID, execution_commit="a" * 40
    )["pass"] is False


def test_short_ipc_path_budget_accepts_short_root_and_rejects_long_root():
    result = validate_short_ipc_plan("/mnt/data/ywj/t159p2c24/i")
    assert result["ray_socket_worst_case_bytes"] <= result["max_path_bytes"]
    assert result["vllm_ipc_worst_case_bytes"] <= result["max_path_bytes"]
    with pytest.raises(ValueError, match="exceeds"):
        validate_short_ipc_plan("/mnt/data/ywj/" + "long-component-" * 8)


def test_worker_runtime_environment_is_explicit_and_does_not_override_ray_gpu_assignment():
    env = build_task86_smoke_worker_env(
        base_env={"PATH": "/usr/local/bin:/usr/bin", "LD_LIBRARY_PATH": "/usr/local/lib"},
        pythonpath_roots=["/workspace/src", "/frozen/skyrl"],
        helper_root="/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/x86_64",
        ipc_parent="/mnt/data/ywj/t159p2c24/i",
        tmp_parent="/mnt/data/ywj/t159p2c24/m",
        run_root="/mnt/data/ywj/task159_p2_c_smoke_20261024/canary-001",
    )
    assert env["RAY_TMPDIR"] == env["VLLM_RPC_BASE_PATH"]
    assert env["RAY_TMPDIR"] == "/mnt/data/ywj/t159p2c24/i"
    assert "/utils/sbin" not in env["PATH"]
    assert "/utils/lib" in env["LD_LIBRARY_PATH"]
    assert "CUDA_VISIBLE_DEVICES" not in env
    with pytest.raises(ValueError, match="APPTAINERENV"):
        build_task86_smoke_worker_env(
            base_env={"APPTAINERENV_PATH": "/tmp"},
            pythonpath_roots=["/workspace/src"],
            helper_root="/helper",
            ipc_parent="/mnt/data/ywj/t159p2c24/i",
            tmp_parent="/mnt/data/ywj/t159p2c24/m",
            run_root="/run",
        )


def test_task159_materializer_cli_maps_p1_config_to_production_function(monkeypatch, capsys):
    import sys

    from scripts import materialize_task159_p2_smoke as materializer

    captured = {}

    def fake_materialize(**kwargs):
        captured.update(kwargs)
        return {"status": "SYNTHETIC_ARGUMENT_BINDING_CHECK"}

    monkeypatch.setattr(materializer, "materialize", fake_materialize)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "materialize_task159_p2_smoke.py",
            "--project-root",
            "/tmp/task159-project",
            "--p1-config",
            "/tmp/task159-project/configs/p1.json",
            "--output-dir",
            "/tmp/task159-preclaim",
            "--execution-commit",
            "a" * 40,
        ],
    )
    assert materializer.main() == 0
    assert captured == {
        "project_root": Path("/tmp/task159-project"),
        "p1_config_path": Path("/tmp/task159-project/configs/p1.json"),
        "output_dir": Path("/tmp/task159-preclaim"),
        "execution_commit": "a" * 40,
    }
    assert '"status": "SYNTHETIC_ARGUMENT_BINDING_CHECK"' in capsys.readouterr().out


def _write_p2re1_auditor_fixture(root: Path, *, fault: str | None = None) -> dict:
    import hashlib

    from scripts import task159_p2_smoke_runtime as runtime
    from terminal_rlsd.task159_smoke import P2R_E1_SMOKE_RUN_ID, P2R_E1_SMOKE_SCHEMA

    run_root = root / "run"
    metrics = run_root / "metrics"
    evidence = metrics / "terminal_rlsd_evidence"
    actor_root = evidence / "actor_turn_positions"
    optimizer_root = evidence / "optimizer_step_events"
    checkpoint_root = run_root / "checkpoints"
    export_root = run_root / "exports"
    for path in (metrics, actor_root, optimizer_root, checkpoint_root, export_root):
        path.mkdir(parents=True, exist_ok=True)
    run_id, commit = P2R_E1_SMOKE_RUN_ID, "a" * 40
    task_ids = list(TASK86_FIRST_UPDATE_TASK_IDS)

    def sha(label: str) -> str:
        return hashlib.sha256(label.encode()).hexdigest()

    episodes, credit_batches, expected_turns = [], [], {}
    for task_index, task_id in enumerate(task_ids):
        for slot in range(4):
            rollout_id = f"synthetic-rollout-{task_index}-{slot}"
            turns, credits, scores = [], [], [0.2, 0.3]
            episode_advantage = -1.0 if slot % 2 == 0 else 1.0
            for turn_index, score in enumerate(scores):
                prompt_sha, action_sha = sha(f"prompt:{rollout_id}:{turn_index}"), sha(f"action:{rollout_id}:{turn_index}")
                turns.append({
                    "turn_index": turn_index,
                    "sampling_prompt_token_ids_sha256": prompt_sha,
                    "sampling_prompt_message_sha256": sha(f"messages:{rollout_id}:{turn_index}"),
                    "sampled_action_token_ids_sha256": action_sha,
                    "sampled_action_token_count": 3,
                    "sampled_token_source": "task159_vllm_capture.response_token_ids",
                    "termination_token_policy": "preserve_exact_returned_completion_ids_no_append_or_strip",
                    "action_mask_token_count": 3,
                    "observation_sha256": sha(f"observation:{rollout_id}:{turn_index}"),
                    "stop_reason": "stop", "step_reward": 0.0, "returncode": 0,
                    "timed_out": False, "critic_score": score,
                    "turn_advantage": episode_advantage * (1.0 if fault == "credit_no_signal" else 1.0 + 0.1 * turn_index),
                })
                expected_turns[(rollout_id, task_id, turn_index)] = {
                    "prompt_sha256": prompt_sha, "action_sha256": action_sha, "action_token_count": 3,
                }
                credits.append({
                    "task_id": task_id, "rollout_id": rollout_id, "turn_index": turn_index,
                    "sampled_action_token_ids_sha256": action_sha, "action_token_count": 3,
                    "episode_advantage": episode_advantage,
                    "turn_advantage": episode_advantage * (1.0 if fault == "credit_no_signal" else 1.0 + 0.1 * turn_index),
                    "critic_score": score, "critic_fallback": False,
                })
            episodes.append({
                "turn_representation_schema": "task86_sampled_turn_v1", "task_id": task_id,
                "rollout_id": rollout_id, "group_id": task_id, "seed": 17,
                "schedule_update": 1, "sample_index": slot, "rollout_slot": slot,
                "rollout_sampling_seeds": [17000 + task_index * 100 + slot * 10 + i for i in range(2)],
                "terminal_reward": float(slot % 2), "stop_reason": "stop",
                "critic_valid": True, "critic_fallback_reason": None,
                "critic_scores": scores, "turns": turns,
            })
            credit_batches.append(credits)
    if fault == "missing_turn":
        episodes[0]["turns"].pop()
        episodes[0]["critic_scores"].pop()
        credit_batches[0].pop()
    action_tokens = sum(turn["sampled_action_token_count"] for episode in episodes for turn in episode["turns"])
    turn_count = sum(len(episode["turns"]) for episode in episodes)
    diagnostics = {
        "condition": "hierarchical", "episode_count": 16, "turn_count": turn_count,
        "action_token_count": action_tokens, "nontrivial_turn_variation": True,
        "critic_fallback_count": 0, "critic_invalid_ratio": 0.0,
        "critic_score_range_mean": 0.1, "all_advantages_zero": False,
        "changed_action_token_fraction": 0.0 if fault == "credit_no_signal" else 0.5,
        "action_span_ownership_pass": True,
        "episode_grouping_preserved": True, "teacher_target_ids_equal_student": True,
    }
    (metrics / "provenance.jsonl").write_text(json.dumps({
        "schema": "task86_turnwise_credit_provenance_v1", "global_step": 1,
        "diagnostics": diagnostics, "episodes": episodes, "turn_credit_records": credit_batches,
    }, sort_keys=True) + "\n", encoding="utf-8")

    critic_ids = [episode["rollout_id"] for episode in episodes]
    if fault == "critic_count":
        critic_ids = critic_ids[:-1]
    critic_events = [{
        "schema": "task159_p2_critic_request_v1", "run_id": run_id,
        "execution_commit": commit, "status": "STARTED",
        "requested_trajectory_count": len(critic_ids),
        "turn_count": 2,
        "trajectory_ids": [f"critic-{value}" for value in critic_ids],
    }, {
        "schema": "task159_p2_critic_request_v1", "run_id": run_id,
        "execution_commit": commit, "status": "COMPLETED",
        "requested_trajectory_count": len(critic_ids), "returned_trajectory_count": len(critic_ids),
        "turn_count": 2,
        "trajectory_ids": [f"critic-{value}" for value in critic_ids],
    }]
    (metrics / "critic_events.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in critic_events), encoding="utf-8"
    )

    for rank in range(4):
        rank_episodes = episodes[rank * 4 : (rank + 1) * 4]
        receipt_turns, ranges, cursor = [], [], 0
        for local_index, episode in enumerate(rank_episodes):
            start = cursor
            for turn in episode["turns"]:
                action_start, count = 5, turn["sampled_action_token_count"]
                receipt_turns.append({
                    "episode_index": local_index, "episode_id": episode["rollout_id"],
                    "task_id": episode["task_id"], "turn_index": turn["turn_index"],
                    "prompt_token_ids_sha256": turn["sampling_prompt_token_ids_sha256"],
                    "prompt_token_count": 12,
                    "target_token_ids_sha256": turn["sampled_action_token_ids_sha256"],
                    "target_token_count": count,
                    "action_target_positions": [action_start, action_start + count],
                    "action_logprob_positions": [action_start - 1, action_start + count - 1],
                    "action_loss_token_count": count, "non_action_target_token_count": 0,
                })
                cursor += 1
            ranges.append([start, cursor])
        receipt = {
            "schema": "task86_actor_turn_position_receipt_v1", "valid_turn_count": len(receipt_turns),
            "episode_turn_ranges": ranges,
            "action_loss_token_count": sum(row["action_loss_token_count"] for row in receipt_turns),
            "non_action_target_token_count": 0, "turns": receipt_turns,
            "run_id": run_id, "execution_commit": commit, "rank": rank,
            "global_step": 1, "local_step": 0,
        }
        (actor_root / f"rank_{rank:02d}_global_000001_local_000000.json").write_text(
            json.dumps(receipt, sort_keys=True), encoding="utf-8"
        )

        if fault == "credit_no_signal" or (fault == "missing_optimizer" and rank == 3):
            continue
        summary = {
            "schema": "task159_p2_optimizer_rank_summary_v1", "run_id": run_id,
            "execution_commit": commit, "rank": rank, "attempts": 1, "completed": 1,
            "training_microbatches": 8, "teacher_forward_calls": 8, "policy_update_steps": 1.0,
            "rlsd_activation_metrics": {
                "terminal_rlsd/teacher_forward_time": 0.02,
                "terminal_rlsd/delta_abs_mean": 0.15,
                "terminal_rlsd/delta_nonzero_ratio": 0.95,
                "terminal_rlsd/effective_weight_changed_ratio": 0.42,
                "terminal_rlsd/effective_advantage_changed_ratio": 0.39,
                "terminal_rlsd/action_token_ratio": 0.25, "policy_update_steps": 1.0,
            },
        }
        (optimizer_root / f"rank_{rank:02d}_summary.json").write_text(json.dumps(summary), encoding="utf-8")
        for status in ("STARTED", "COMPLETED"):
            if fault in {"credit_no_signal", "update_failed"} or (fault == "missing_optimizer" and rank == 3 and status == "COMPLETED"):
                continue
            event = {
                "schema": "task159_p2_optimizer_step_event_v1", "run_id": run_id,
                "execution_commit": commit, "rank": rank, "attempt": 1,
                "status": status, "error_type": None,
            }
            (optimizer_root / f"rank_{rank:02d}_attempt_01_{status.lower()}.json").write_text(
                json.dumps(event), encoding="utf-8"
            )
    if fault in {"hash_mismatch", "prompt_hash_mismatch"}:
        receipt_path = actor_root / "rank_00_global_000001_local_000000.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        field = "target_token_ids_sha256" if fault == "hash_mismatch" else "prompt_token_ids_sha256"
        receipt["turns"][0][field] = "0" * 64
        receipt_path.write_text(json.dumps(receipt, sort_keys=True), encoding="utf-8")
    if fault != "no_artifact":
        for rank in range(4):
            (checkpoint_root / f"rank_{rank}.bin").write_bytes(b"synthetic-checkpoint-fixture")
        (export_root / "config.json").write_text('{"fixture":true}', encoding="utf-8")

    config = {
        "task86": {
            "execution_commit": commit, "model_identity": {"tree_sha256": "c" * 64},
            "ordered_task_ids_by_update": {"1": task_ids},
            "smoke_budget": {
                "schema": P2R_E1_SMOKE_SCHEMA, "run_id": run_id,
                "expected_gradient_accumulation_steps": 8,
                "student_generation_request_upper_bound": 128,
            },
            "smoke_runtime": {
                "run_id": run_id, "run_root": str(runtime.P2R_E1_RUN_ROOT),
                "ipc_parent": str(runtime.P2R_E1_IPC_PARENT), "tmp_parent": str(runtime.P2R_E1_TMP_PARENT),
                "ray_temp_dir": str(runtime.P2R_E1_IPC_PARENT / "ray"),
                "claim_path": str(runtime.P2R_E1_RUN_ROOT / "TASK159_P2R_E1_C_SMOKE_CLAIM.json"),
                "consumption_marker": str(runtime.P2R_E1_RUN_ROOT / "TASK159_P2R_E1_ONE_SHOT_CONSUMED.json"),
                "run_started_path": str(runtime.P2R_E1_RUN_ROOT / "RUN_STARTED.json"),
                "result_path": str(runtime.P2R_E1_RUN_ROOT / "TASK159_P2R_E1_C_SMOKE_RESULT.json"),
            },
        },
        "trainer": {
            "seed": 17, "turn_credit": {"provenance_path": str(metrics / "provenance.jsonl")},
            "terminal_rlsd": {"evidence_dir": str(evidence)},
            "ckpt_path": str(checkpoint_root), "export_path": str(export_root),
        },
    }
    return {"config": config, "run_root": run_root}


def test_task159_p2re1_auditor_accepts_episode_turn_schema_and_rejects_regressions(tmp_path):
    from scripts.task159_p2_smoke_runtime import audit_run

    positive = _write_p2re1_auditor_fixture(tmp_path / "positive")
    result = audit_run(
        run_root=positive["run_root"], config=positive["config"], returncode=0,
        timed_out=False, config_sha256="b" * 64,
        gpu_samples=[{"compute_processes": ["synthetic-fixture-only"]}],
    )
    assert result["auditor_schema"] == "task159_p2r_e1_postrun_audit_v1"
    assert result["status"] == "SUCCESS", result["checks"]
    assert result["execution_state"] == "FULL_SUCCESS"
    assert result["rollout_count"] == 16 and result["turn_count"] == 32
    assert result["actor_turn_position_contract"]["pass"] is True
    assert result["optimizer_event_contract"]["pass"] is True
    assert result["formal_evaluation"] is False

    for fault in ("missing_turn", "hash_mismatch", "prompt_hash_mismatch", "missing_optimizer", "critic_count"):
        case = _write_p2re1_auditor_fixture(tmp_path / fault, fault=fault)
        rejected = audit_run(
            run_root=case["run_root"], config=case["config"], returncode=0,
            timed_out=False, config_sha256="b" * 64,
            gpu_samples=[{"compute_processes": ["synthetic-fixture-only"]}],
        )
        assert rejected["status"] == "FAILED", fault
        assert rejected["execution_state"] != "FULL_SUCCESS", fault

    rollout_only = _write_p2re1_auditor_fixture(tmp_path / "rollout-only", fault="update_failed")
    result = audit_run(
        run_root=rollout_only["run_root"], config=rollout_only["config"], returncode=1,
        timed_out=False, config_sha256="b" * 64, gpu_samples=[],
    )
    assert result["execution_state"] == "ROLLOUTS_PRODUCED_UPDATE_FAILED"

    no_signal = _write_p2re1_auditor_fixture(tmp_path / "no-signal", fault="credit_no_signal")
    result = audit_run(
        run_root=no_signal["run_root"], config=no_signal["config"], returncode=1,
        timed_out=False, config_sha256="b" * 64, gpu_samples=[],
    )
    assert result["execution_state"] == "CREDIT_PATH_RAN_NO_EFFECTIVE_SIGNAL"

    postrun_incomplete = _write_p2re1_auditor_fixture(tmp_path / "postrun-incomplete", fault="no_artifact")
    result = audit_run(
        run_root=postrun_incomplete["run_root"], config=postrun_incomplete["config"], returncode=0,
        timed_out=False, config_sha256="b" * 64,
        gpu_samples=[{"compute_processes": ["synthetic-fixture-only"]}],
    )
    assert result["execution_state"] == "OPTIMIZER_UPDATED_POSTRUN_INCOMPLETE"


def test_runtime_directory_must_be_private_and_owned(tmp_path: Path):
    from terminal_rlsd.task159_smoke import audit_private_runtime_directory

    target = tmp_path / "private"
    target.mkdir(mode=0o700)
    target.chmod(0o700)
    audit_private_runtime_directory(target)
    target.chmod(0o755)
    with pytest.raises(ValueError, match="mode 0700"):
        audit_private_runtime_directory(target)


def test_p2re1_runtime_profile_binds_its_own_paths_and_artifact_names():
    from scripts.task159_p2_smoke_runtime import _runtime_profile

    root = _task159_p2re1_config_dir()
    config = json.loads((root / "TASK159_P2R_E1_C_SMOKE_SEED17_UPDATE01_RESOLVED.json").read_text())
    manifest = json.loads((root / "TASK159_P2R_E1_CONFIG_MANIFEST.json").read_text())
    profile = _runtime_profile(config, manifest)
    assert profile["namespace"] == "TASK159_P2R_E1"
    assert profile["run_id"] == "task159-p2r-e1-c-smoke-seed17-update01"
    assert profile["claim_name"] == "TASK159_P2R_E1_C_SMOKE_CLAIM.json"
    assert profile["consumption_name"] == "TASK159_P2R_E1_ONE_SHOT_CONSUMED.json"
    assert profile["result_name"] == "TASK159_P2R_E1_C_SMOKE_RESULT.json"
    config["task86"]["smoke_runtime"]["claim_path"] = "/tmp/legacy-claim.json"
    with pytest.raises(RuntimeError, match="claim_path"):
        _runtime_profile(config, manifest)


def test_p2re1_gpu_launch_requires_exact_unexpired_external_authorization(tmp_path, monkeypatch):
    import time

    from scripts import task159_p2_smoke_runtime as runtime
    from terminal_rlsd.task159_smoke import P2R_E1_SMOKE_RUN_ID

    config_root = _task159_p2re1_config_dir()
    config = json.loads((config_root / "TASK159_P2R_E1_C_SMOKE_SEED17_UPDATE01_RESOLVED.json").read_text())
    config_sha = runtime.sha256_file(
        config_root / "TASK159_P2R_E1_C_SMOKE_SEED17_UPDATE01_RESOLVED.json"
    )
    execution_commit = config["task86"]["execution_commit"]
    auth_path = tmp_path / "authorization.json"
    monkeypatch.setattr(runtime, "P2R_E1_AUTHORIZATION_PATH", auth_path)
    now = time.time()
    record = {
        "schema": "TASK159_P2R_E1_GPU_SMOKE_AUTHORIZATION_V1",
        "status": "APPROVED_FOR_SINGLE_UPDATE_C_SMOKE",
        "run_id": P2R_E1_SMOKE_RUN_ID,
        "execution_commit": execution_commit,
        "resolved_config_sha256": config_sha,
        "model_tree_sha256": runtime.EXPECTED_MODEL_TREE_SHA256,
        "task86_schedule_sha256": runtime.EXPECTED_TASK86_SCHEDULE_SHA256,
        "gpu_indices": list(range(8)),
        "full_machine_exclusive_8x4090": True,
        "max_optimizer_updates": 1,
        "max_rollouts": 16,
        "scope": "single Task159-P2R-E1 C-group update smoke only",
        "authorization_id": "authorization-20261024-01",
        "authorized_by": "Supervisor",
        "approved_at_unix": now - 1,
        "expires_at_unix": now + 3600,
    }
    auth_path.write_text(json.dumps(record))
    validated = runtime._validate_p2re1_gpu_authorization(
        auth_path,
        config=config,
        config_sha256=config_sha,
        execution_commit=execution_commit,
    )
    assert validated["authorization_id"] == record["authorization_id"]
    assert len(validated["approval_sha256"]) == 64
    record["resolved_config_sha256"] = "0" * 64
    auth_path.write_text(json.dumps(record))
    with pytest.raises(RuntimeError, match="missing or mismatched"):
        runtime._validate_p2re1_gpu_authorization(
            auth_path,
            config=config,
            config_sha256=config_sha,
            execution_commit=execution_commit,
        )

    run_root = Path(config["task86"]["smoke_runtime"]["run_root"])
    assert not run_root.exists()
    with pytest.raises(RuntimeError, match="requires a separate exact-scope"):
        runtime._run_once(
            config_root / "TASK159_P2R_E1_C_SMOKE_SEED17_UPDATE01_RESOLVED.json",
            config_root / "TASK159_P2R_E1_CONFIG_MANIFEST.json",
            execution_commit,
        )
    assert not run_root.exists()


def test_resolved_config_loader_does_not_import_hydra(tmp_path, monkeypatch):
    config_path = tmp_path / "resolved.json"
    config_path.write_text("{}", encoding="utf-8")
    loaded = []

    class FakeOmegaConf:
        @staticmethod
        def load(path):
            loaded.append(path)
            return {"loaded": True}

    omega_module = types.ModuleType("omegaconf")
    omega_module.OmegaConf = FakeOmegaConf
    monkeypatch.setitem(sys.modules, "omegaconf", omega_module)
    original_import = builtins.__import__

    def reject_hydra(name, *args, **kwargs):
        if name == "hydra":
            raise AssertionError("resolved-config path must not import Hydra")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", reject_hydra)
    args = types.SimpleNamespace(
        resolved_config=str(config_path),
        config_dir=None,
        config_name="unused",
        overrides=[],
    )

    assert _load_cli_config(args) == {"loaded": True}
    assert loaded == [str(config_path.resolve())]


def test_trainer_startup_check_uses_exact_python_cwd_and_environment(tmp_path, monkeypatch):
    from scripts import task159_p2_smoke_runtime as runtime

    cwd = tmp_path.resolve()
    trainer = tmp_path / "trainer.py"
    trainer.write_text("", encoding="utf-8")
    config = tmp_path / "resolved.json"
    config.write_text("{}", encoding="utf-8")
    python = tmp_path / "python"
    python.symlink_to(sys.executable)
    python_launcher = os.path.abspath(python)
    command = [python_launcher, str(trainer), "--resolved-config", str(config)]
    env = {"PYTHONPATH": "/frozen/src:/frozen/skyrl", "CUDA_VISIBLE_DEVICES": "0,1"}
    config_sha = hashlib.sha256(config.read_bytes()).hexdigest()
    payload = {
        "schema": "TASK159_TRAINER_STARTUP_CHECK_V1",
        "status": "PASS",
        "resolved_config_sha256": config_sha,
        "python_executable": python_launcher,
        "cwd": str(cwd),
        "hydra_required_for_resolved_config": False,
        "ray_initialized": False,
        "cuda_initialized": False,
        "model_loaded": False,
        "trainer_instantiated": False,
    }
    observed = {}

    def fake_run(args, **kwargs):
        observed["args"] = args
        observed.update(kwargs)
        return types.SimpleNamespace(
            returncode=0,
            stdout=runtime.TRAINER_STARTUP_CHECK_PREFIX + json.dumps(payload) + "\n",
            stderr="",
        )

    monkeypatch.setattr(runtime.subprocess, "run", fake_run)
    result = runtime._run_trainer_startup_check(
        command,
        cwd=cwd,
        env=env,
        expected_config_sha256=config_sha,
    )

    assert result == payload
    assert observed["args"] == [python_launcher, str(trainer), "--startup-check", "--resolved-config", str(config)]
    assert observed["cwd"] == cwd
    assert observed["env"] == env
    assert observed["timeout"] == 180


def test_trainer_startup_check_rejects_ray_cuda_or_model_initialization(tmp_path, monkeypatch):
    from scripts import task159_p2_smoke_runtime as runtime

    cwd = tmp_path.resolve()
    trainer = tmp_path / "trainer.py"
    trainer.write_text("", encoding="utf-8")
    config = tmp_path / "resolved.json"
    config.write_text("{}", encoding="utf-8")
    python = tmp_path / "python"
    python.symlink_to(sys.executable)
    python_launcher = os.path.abspath(python)
    config_sha = hashlib.sha256(config.read_bytes()).hexdigest()
    payload = {
        "schema": "TASK159_TRAINER_STARTUP_CHECK_V1",
        "status": "PASS",
        "resolved_config_sha256": config_sha,
        "python_executable": python_launcher,
        "cwd": str(cwd),
        "hydra_required_for_resolved_config": False,
        "ray_initialized": False,
        "cuda_initialized": True,
        "model_loaded": False,
        "trainer_instantiated": False,
    }
    monkeypatch.setattr(
        runtime.subprocess,
        "run",
        lambda *args, **kwargs: types.SimpleNamespace(
            returncode=0,
            stdout=runtime.TRAINER_STARTUP_CHECK_PREFIX + json.dumps(payload) + "\n",
            stderr="",
        ),
    )

    with pytest.raises(RuntimeError, match="failed or mismatched contract"):
        runtime._run_trainer_startup_check(
            [python_launcher, str(trainer), "--resolved-config", str(config)],
            cwd=cwd,
            env={},
            expected_config_sha256=config_sha,
        )


def test_sha256_closeout_manifest_is_flushed_and_matches_run_files(tmp_path):
    from scripts import task159_p2_smoke_runtime as runtime

    run_root = tmp_path / "run"
    (run_root / "logs").mkdir(parents=True)
    (run_root / "RUN_STARTED.json").write_bytes(b"started\n")
    (run_root / "logs" / "trainer.stderr.log").write_bytes(b"failed before model load\n")

    manifest_path = runtime._write_sha256_manifest(run_root)
    rows = [line.split("  ", 1) for line in manifest_path.read_text(encoding="utf-8").splitlines()]
    observed = {relative: digest for digest, relative in rows}
    assert observed == {
        "RUN_STARTED.json": hashlib.sha256(b"started\n").hexdigest(),
        "logs/trainer.stderr.log": hashlib.sha256(b"failed before model load\n").hexdigest(),
    }
    assert manifest_path.stat().st_size > 0


def _smoke_config():
    config_path = Path(__file__).parents[1] / "configs/task159_seed17/TASK159_HIERARCHICAL_SEED17_RESOLVED.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    task86 = config["task86"]
    trainer = config["trainer"]
    task86.update(
        {
            "expected_updates": 1,
            "expected_rollouts_per_arm": 16,
            "rollouts_per_prompt": 4,
            "turn_representation_schema": "task86_sampled_turn_v1",
            "ordered_task_ids_by_update": {"1": list(TASK86_FIRST_UPDATE_TASK_IDS)},
            "training_parquet": "/tmp/preclaim/task86-update1.parquet",
            "smoke_budget": {
                "schema": "task159_p2_c_hierarchical_update1_v1",
                "run_id": SMOKE_RUN_ID,
                "expected_updates": 1,
                "expected_rollouts_per_arm": 16,
                "rollouts_per_prompt": 4,
                "max_optimizer_steps_per_policy_rank": 1,
                "expected_gradient_accumulation_steps": 8,
                "critic_max_trajectory_requests": 16,
                "student_generation_request_upper_bound": 128,
            },
            "smoke_runtime": {
                "run_id": SMOKE_RUN_ID,
                "gpu_ids": list(range(8)),
            },
        }
    )
    config["data"]["train_data"] = [task86["training_parquet"]]
    config["data"]["val_data"] = []
    trainer["turn_credit"]["condition"] = "hierarchical"
    trainer["turn_credit"]["max_critic_invalid_ratio"] = 0.0
    trainer["turn_credit"]["critic_max_trajectory_requests"] = 16
    trainer["train_batch_size"] = 4
    trainer["epochs"] = 1
    trainer["update_epochs_per_batch"] = 1
    trainer["policy_mini_batch_size"] = 4
    trainer["micro_train_batch_size_per_gpu"] = 1
    trainer["seed"] = 17
    trainer["eval_before_train"] = False
    trainer["eval_interval"] = -1
    trainer["terminal_rlsd"]["enabled"] = True
    trainer["terminal_rlsd"]["oracle_required"] = True
    config["turn_credit"]["condition"] = "hierarchical"
    config["turn_credit"]["critic_max_trajectory_requests"] = 16
    config["generator"]["max_turns"] = 8
    config["generator"]["n_samples_per_prompt"] = 4
    task_rows = [
        {
            "extra_info": {
                "schedule_update": 1,
                "task_id": task_id,
                "oracle_guideline": f"frozen train-only guide for {task_id}",
            }
        }
        for task_id in TASK86_FIRST_UPDATE_TASK_IDS
    ]
    return config, task_rows


def test_resolved_smoke_config_proves_exactly_one_optimizer_update():
    config, rows = _smoke_config()
    result = validate_single_update_budget(config, rows)
    assert result["rollouts"] == 16
    assert result["max_student_generation_requests"] == 128
    assert result["optimizer_steps_per_rank"] == 1
    assert result["global_optimizer_updates"] == 1


def test_p2r_e1_smoke_identity_is_independent_and_requires_explicit_profile():
    from terminal_rlsd.task159_smoke import P2R_E1_SMOKE_RUN_ID, P2R_E1_SMOKE_SCHEMA

    config, rows = _smoke_config()
    budget = config["task86"]["smoke_budget"]
    budget.update({"run_id": P2R_E1_SMOKE_RUN_ID, "schema": P2R_E1_SMOKE_SCHEMA})
    config["task86"]["smoke_runtime"]["run_id"] = P2R_E1_SMOKE_RUN_ID
    with pytest.raises(ValueError, match="selected frozen profile"):
        validate_single_update_budget(config, rows)
    result = validate_single_update_budget(config, rows, expected_run_id=P2R_E1_SMOKE_RUN_ID)
    assert result["run_id"] == P2R_E1_SMOKE_RUN_ID
    assert result["optimizer_steps_per_rank"] == 1

    budget["schema"] = "task159_p2_c_hierarchical_update1_v1"
    with pytest.raises(ValueError, match="matching versioned"):
        validate_single_update_budget(config, rows, expected_run_id=P2R_E1_SMOKE_RUN_ID)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda c, r: c["trainer"].update({"epochs": 2}),
        lambda c, r: c["trainer"].update({"train_batch_size": 8}),
        lambda c, r: c["trainer"].update({"policy_mini_batch_size": 2}),
        lambda c, r: c["task86"]["smoke_budget"].update({"expected_updates": 2}),
        lambda c, r: c["turn_credit"].update({"critic_max_trajectory_requests": 80}),
        lambda c, r: c["trainer"]["terminal_rlsd"].update({"enabled": False}),
        lambda c, r: c["data"].update({"val_data": ["/dev40.parquet"]}),
        lambda c, r: r[0]["extra_info"].update({"task_id": "task_000000_unfrozen"}),
        lambda c, r: r[0]["extra_info"].update({"oracle_guideline": ""}),
    ],
)
def test_one_update_budget_rejects_changed_schedule_or_method(mutate):
    config, rows = _smoke_config()
    config = copy.deepcopy(config)
    rows = copy.deepcopy(rows)
    mutate(config, rows)
    with pytest.raises(ValueError):
        validate_single_update_budget(config, rows)


def _valid_critic_rows():
    result = []
    for index in range(16):
        scores = [0.0, 0.5]
        result.append(
            {
                "critic_valid": True,
                "critic_records": [
                    {"turn_index": turn, "credit_score": score, "uncertainty": 0.1}
                    for turn, score in enumerate(scores)
                ],
                "turns": [{}, {}],
            }
        )
    return result


def test_hindsight_gate_requires_complete_valid_nontrivial_signal():
    rows = _valid_critic_rows()
    diagnostics = {
        "critic_fallback_count": 0,
        "critic_invalid_ratio": 0.0,
        "all_advantages_zero": False,
        "action_span_ownership_pass": True,
        "changed_action_token_fraction": 0.25,
    }
    assert validate_hindsight_update_signal(rows, diagnostics)["critic_valid_count"] == 16
    for field, value in (
        ("critic_fallback_count", 1),
        ("critic_invalid_ratio", 1 / 16),
        ("all_advantages_zero", True),
        ("action_span_ownership_pass", False),
        ("changed_action_token_fraction", 0.0),
    ):
        bad = dict(diagnostics)
        bad[field] = value
        with pytest.raises(ValueError):
            validate_hindsight_update_signal(rows, bad)
    invalid = _valid_critic_rows()
    invalid[7]["critic_valid"] = False
    with pytest.raises(ValueError):
        validate_hindsight_update_signal(invalid, diagnostics)


def test_optimizer_guard_calls_once_and_blocks_second_call_before_side_effect():
    calls = []
    events = []
    guard = ExactOptimizerStepGuard(
        lambda value: calls.append(value) or value + 1,
        max_steps=1,
        on_event=lambda attempt, status, error_type=None: events.append((attempt, status, error_type)),
    )
    assert guard(4) == 5
    with pytest.raises(RuntimeError, match="before optimizer invocation"):
        guard(8)
    assert calls == [4]
    assert guard.attempts == 2
    assert guard.completed == 1
    assert events == [
        (1, "STARTED", None),
        (1, "COMPLETED", None),
        (2, "BLOCKED_BEFORE_OPTIMIZER_STEP", None),
    ]


def test_task86_production_dispatch_installs_guard_before_optimizer_and_counts_teacher(tmp_path, monkeypatch):
    from types import SimpleNamespace

    class FakeTorch:
        grad_enabled = True
        distributed = SimpleNamespace(is_initialized=lambda: False, get_rank=lambda: 0)

        @classmethod
        def is_grad_enabled(cls):
            return cls.grad_enabled

    monkeypatch.setitem(__import__("sys").modules, "torch", FakeTorch)

    class HookHandle:
        def __init__(self, callbacks, callback):
            self.callbacks = callbacks
            self.callback = callback

        def remove(self):
            self.callbacks.remove(self.callback)

    class FakePolicyModel:
        def __init__(self):
            self.callbacks = []

        def register_forward_pre_hook(self, callback):
            self.callbacks.append(callback)
            return HookHandle(self.callbacks, callback)

        def __call__(self):
            for callback in list(self.callbacks):
                callback(self, ())

    raw_optimizer_calls = []
    model = FakePolicyModel()
    budget = {
        "run_id": "task159-p2r-e1-c-smoke-seed17-update01",
        "max_optimizer_steps_per_policy_rank": 1,
        "expected_gradient_accumulation_steps": 8,
    }
    worker = SimpleNamespace(
        cfg=SimpleNamespace(
            trainer=SimpleNamespace(
                terminal_rlsd=SimpleNamespace(evidence_dir=str(tmp_path / "evidence"))
            ),
            task86=SimpleNamespace(execution_commit="a" * 40),
        ),
        strategy=SimpleNamespace(optimizer_step=lambda: raw_optimizer_calls.append("step")),
        model=model,
    )
    worker._task159_p2_budget = lambda: budget
    worker._task159_p2_optimizer_step_guard = lambda: _task159_install_optimizer_step_guard(worker)

    def task86_turnwise_step(_experience, _global_step, local_step, _accumulation_steps):
        FakeTorch.grad_enabled = True
        model()  # Student forward.
        FakeTorch.grad_enabled = False
        model()  # The C-group no-grad Teacher forward.
        FakeTorch.grad_enabled = True
        if local_step == 7:
            worker.strategy.optimizer_step()
        return {"local_step": local_step}

    worker._task86_turnwise_training_step = task86_turnwise_step
    for local_step in range(8):
        result = _task159_run_task86_turnwise_training_step(
            worker, object(), 1, local_step, 8
        )
        assert result == {"local_step": local_step}

    state = worker._task159_p2_optimizer_guard_state
    guard = worker._task159_p2_optimizer_guard
    assert raw_optimizer_calls == ["step"]
    assert state["training_microbatches"] == 8
    assert state["teacher_no_grad_forwards"] == 8
    assert guard.attempts == guard.completed == 1

    with pytest.raises(RuntimeError, match="before optimizer invocation"):
        worker.strategy.optimizer_step()
    assert raw_optimizer_calls == ["step"]
    assert guard.attempts == 2
    assert guard.completed == 1
    events = sorted(path.name for path in (tmp_path / "evidence/optimizer_step_events").glob("*.json"))
    assert events == [
        "rank_00_attempt_01_completed.json",
        "rank_00_attempt_01_started.json",
        "rank_00_attempt_02_blocked_before_optimizer_step.json",
    ]
