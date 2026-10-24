from __future__ import annotations

from copy import deepcopy
import json
import os
from types import SimpleNamespace
from pathlib import Path

import pytest

import terminal_rlsd.task159_vllm_capture as capture
from scripts.turn_credit_pilot_train import _task86_step_after_token_binding
from terminal_rlsd.task86_turnwise import (
    VLLM_SAMPLED_TOKEN_SOURCE_V2,
    attach_teacher_guideline_context,
    make_turn_record,
    validate_teacher_turn_targets,
)


FROZEN_SAMPLING_PARAMS = {
    "include_stop_str_in_output": True,
    "max_generate_length": 4096,
    "min_p": 0.0,
    "stop": ["</command>", "</action>"],
    "temperature": 0.7,
    "top_k": -1,
    "top_p": 0.95,
}


class _FailIfDecoded:
    def decode(self, *_args, **_kwargs):
        raise AssertionError("Task162 vLLM pair binding must not locally re-decode target IDs")

    def apply_chat_template(self, messages, **_kwargs):
        return {"input_ids": [17, 100 + len(messages), 29]}


def _completion(text: str, token_ids: list[int], *, stop_reason=None, finish_reason="stop"):
    completion_type = type("CompletionOutput", (), {"__module__": "vllm.outputs"})
    completion = completion_type()
    completion.index = 0
    completion.text = text
    completion.token_ids = token_ids
    completion.finish_reason = finish_reason
    completion.stop_reason = stop_reason
    return SimpleNamespace(request_id="request-fixture", outputs=[completion])


def _actual_vllm_completion_fixture(text: str, token_ids: list[int], *, stop_reason=None):
    """Use vLLM's concrete CompletionOutput type without starting an engine."""
    from vllm.outputs import CompletionOutput

    completion = CompletionOutput(
        index=0,
        text=text,
        token_ids=token_ids,
        cumulative_logprob=0.0,
        logprobs=None,
        finish_reason="stop",
        stop_reason=stop_reason,
    )
    return SimpleNamespace(request_id="vllm-output-fixture", outputs=[completion])


def _captured_pair(monkeypatch, text="<command>echo ok</command>", token_ids=None, *, stop_reason="</command>"):
    monkeypatch.setattr(capture, "_vllm_version", lambda: "0.9.2")
    if token_ids is None:
        token_ids = [501, 502, 503]
    raw = capture._postprocess_outputs_with_token_ids(
        None,
        [_completion(text, list(token_ids), stop_reason=stop_reason)],
    )
    return capture.bind_captured_output_to_request(
        raw,
        request_prompt_token_ids=[41, 42, 43],
        request_sampling_params=FROZEN_SAMPLING_PARAMS,
    )


def test_vllm_pair_binding_accepts_official_text_without_local_retokenization(monkeypatch):
    text = "<command>echo ok</command>"
    sampled_ids = [501, 502, 503]
    captured = _captured_pair(monkeypatch, text, sampled_ids)
    calls = []

    binding, result = _task86_step_after_token_binding(
        lambda action: calls.append(action) or {"done": True},
        captured,
        expected_parser_text=text,
        request_prompt_token_ids=[41, 42, 43],
        request_sampling_params=FROZEN_SAMPLING_PARAMS,
        tokenizer=_FailIfDecoded(),
        token_text_binding_schema=capture.VLLM_TEXT_TOKEN_BINDING_SCHEMA,
    )
    assert binding["schema"] == "task162_vllm_completion_text_token_pair_v1"
    assert binding["sampled_action_token_ids_sha256"] == capture._token_ids_sha256(sampled_ids)
    assert calls == [text]
    assert result["done"] is True


def test_exact_parser_text_is_checked_before_environment_side_effect(monkeypatch):
    captured = _captured_pair(monkeypatch)
    calls = []
    with pytest.raises(ValueError, match="parser input differs"):
        _task86_step_after_token_binding(
            lambda action: calls.append(action),
            captured,
            expected_parser_text="<command>different</command>",
            request_prompt_token_ids=[41, 42, 43],
            request_sampling_params=FROZEN_SAMPLING_PARAMS,
            tokenizer=_FailIfDecoded(),
            token_text_binding_schema=capture.VLLM_TEXT_TOKEN_BINDING_SCHEMA,
        )
    assert calls == []


@pytest.mark.parametrize("mutation", ["text", "token_ids", "prompt", "sampling_params"])
def test_invalid_text_token_or_request_binding_fails_before_env_step(monkeypatch, mutation):
    captured = _captured_pair(monkeypatch)
    prompt_ids = [41, 42, 43]
    params = deepcopy(FROZEN_SAMPLING_PARAMS)
    if mutation == "text":
        captured["responses"][0] += " "
    elif mutation == "token_ids":
        captured["response_token_ids"][0] = [999, 998]
    elif mutation == "prompt":
        prompt_ids = [41, 42, 44]
    else:
        params["include_stop_str_in_output"] = False
    calls = []
    with pytest.raises((ValueError, TypeError)):
        _task86_step_after_token_binding(
            lambda action: calls.append(action),
            captured,
            expected_parser_text=captured["responses"][0],
            request_prompt_token_ids=prompt_ids,
            request_sampling_params=params,
            tokenizer=_FailIfDecoded(),
            token_text_binding_schema=capture.VLLM_TEXT_TOKEN_BINDING_SCHEMA,
        )
    assert calls == []


def test_unversioned_mismatch_fails_before_env_step():
    text = "<command>echo ok</command>"
    output = {"responses": [text], "response_token_ids": [[501, 502]], "stop_reasons": ["stop"]}
    calls = []

    class WrongDecode:
        def decode(self, *_args, **_kwargs):
            return "<command>different</command>"

    with pytest.raises(ValueError, match="parser input text differs"):
        _task86_step_after_token_binding(
            lambda action: calls.append(action),
            output,
            expected_parser_text=text,
            request_prompt_token_ids=[41],
            request_sampling_params=FROZEN_SAMPLING_PARAMS,
            tokenizer=WrongDecode(),
            token_text_binding_schema=None,
        )
    assert calls == []


def test_turn_record_and_teacher_keep_the_original_sampled_ids(monkeypatch):
    text = "<command>echo ok</command>"
    sampled_ids = [501, 502, 503]
    captured = _captured_pair(monkeypatch, text, sampled_ids)
    binding = capture.validate_vllm_completion_binding(
        captured,
        response_index=0,
        generated_action=text,
        sampled_action_token_ids=sampled_ids,
        request_prompt_token_ids=[41, 42, 43],
        request_sampling_params=FROZEN_SAMPLING_PARAMS,
    )
    turn = make_turn_record(
        episode_id="episode-fixture",
        task_id="task-fixture",
        turn_index=0,
        sampling_prompt_messages=[{"role": "user", "content": "fixture prompt"}],
        sampling_prompt_token_ids=[41, 42, 43],
        sampled_action_token_ids=sampled_ids,
        sampled_token_source=VLLM_SAMPLED_TOKEN_SOURCE_V2,
        generated_action=text,
        environment_action="echo ok",
        observations=[{"role": "user", "content": "fixture observation"}],
        stop_reason="stop",
        step_reward=0.0,
        returncode=0,
        completion_text_binding=binding,
    )
    episode = {"rollout_id": "episode-fixture", "task_id": "task-fixture", "turns": [turn]}
    attach_teacher_guideline_context(
        episode,
        guideline="frozen TRAIN-only fixture guideline",
        tokenizer=_FailIfDecoded(),
        guideline_prefix="Teacher-only: ",
    )
    validate_teacher_turn_targets(episode)
    assert turn["sampled_action_token_ids"] == sampled_ids
    assert turn["teacher_target_response_ids"] == sampled_ids
    assert turn["environment_action"] == "echo ok"
    assert turn["generated_action"] == text


def test_binding_hash_and_turn_record_reject_post_capture_mutation(monkeypatch):
    text = "<command>echo ok</command>"
    ids = [501, 502, 503]
    captured = _captured_pair(monkeypatch, text, ids)
    binding = capture.validate_vllm_completion_binding(
        captured,
        response_index=0,
        generated_action=text,
        sampled_action_token_ids=ids,
        request_prompt_token_ids=[41, 42, 43],
        request_sampling_params=FROZEN_SAMPLING_PARAMS,
    )
    corrupted = dict(binding)
    corrupted["sampled_action_token_ids_sha256"] = capture._token_ids_sha256([7, 8])
    with pytest.raises(ValueError, match="binding hash mismatch"):
        capture.validate_captured_output(
            {**captured, "completion_text_bindings": [corrupted]},
            require_text_bindings=True,
        )


def test_real_qwen3_tokenizer_and_frozen_sampling_boundaries(monkeypatch):
    tokenizer_path = Path(
        os.environ.get(
            "TASK162_QWEN3_TOKENIZER_PATH",
            "/mnt/data/ywj/task117_posthoc_cpu_merge_20261021/models/M2_POSTHOC_CANDIDATE",
        )
    )
    config_path = Path(
        os.environ.get(
            "TASK162_FROZEN_CONFIG_PATH",
            "/mnt/data/ywj/task161_c_hindsight_rlsd_seed17_20261024/artifacts/TASK161_C_HIERARCHICAL_SEED17_RESOLVED_002c293d.json",
        )
    )
    if not tokenizer_path.is_dir() or not config_path.is_file():
        pytest.skip("controlled Task117 tokenizer/config are available only on the authorized server")

    from transformers import AutoTokenizer
    from importlib.metadata import version

    config = json.loads(config_path.read_text(encoding="utf-8"))
    sampling = config["generator"]["sampling_params"]
    assert sampling["stop"] == ["</command>", "</action>"]
    assert sampling["include_stop_str_in_output"] is True
    assert sampling["max_generate_length"] == 4096
    tokenizer = AutoTokenizer.from_pretrained(
        tokenizer_path,
        local_files_only=True,
        trust_remote_code=False,
    )
    monkeypatch.setattr(capture, "_vllm_version", lambda: version("vllm"))
    prompt_ids = [101, 202, 303]

    # Normal completion and the frozen included-stop-string boundary.
    action = "<command>printf task162</command>"
    action_ids = tokenizer.encode(action, add_special_tokens=False)
    assert tokenizer.decode(
        action_ids, skip_special_tokens=True, clean_up_tokenization_spaces=False
    ) == action
    stop_pair = capture.bind_captured_output_to_request(
        capture._postprocess_outputs_with_token_ids(
            None,
            [_actual_vllm_completion_fixture(action, action_ids, stop_reason="</command>")],
        ),
        request_prompt_token_ids=prompt_ids,
        request_sampling_params=sampling,
    )
    stop_binding = capture.validate_vllm_completion_binding(
        stop_pair,
        response_index=0,
        generated_action=action,
        sampled_action_token_ids=action_ids,
        request_prompt_token_ids=prompt_ids,
        request_sampling_params=sampling,
    )
    assert stop_binding["stop_reason"] == "</command>"
    assert "</command>" in sampling["stop"]

    # Special-token boundary: the raw sampled IDs retain EOS, while the
    # authoritative vLLM parser text can omit a skipped special token.
    eos_id = tokenizer.eos_token_id
    assert isinstance(eos_id, int)
    ids_with_eos = [*action_ids, eos_id]
    assert tokenizer.decode(
        ids_with_eos, skip_special_tokens=True, clean_up_tokenization_spaces=False
    ) == action
    assert tokenizer.decode(
        ids_with_eos, skip_special_tokens=False, clean_up_tokenization_spaces=False
    ) != action
    special_pair = capture.bind_captured_output_to_request(
        capture._postprocess_outputs_with_token_ids(
            None,
            [_actual_vllm_completion_fixture(action, ids_with_eos, stop_reason=eos_id)],
        ),
        request_prompt_token_ids=prompt_ids,
        request_sampling_params=sampling,
    )
    special_binding = capture.validate_vllm_completion_binding(
        special_pair,
        response_index=0,
        generated_action=action,
        sampled_action_token_ids=ids_with_eos,
        request_prompt_token_ids=prompt_ids,
        request_sampling_params=sampling,
    )
    assert special_binding["sampled_action_token_ids_sha256"] == capture._token_ids_sha256(ids_with_eos)

    # The Student and Teacher both keep the exact original sequence, including
    # the terminal special token; no parser-text retokenization is permitted.
    turn = make_turn_record(
        episode_id="episode-qwen3-fixture",
        task_id="task-qwen3-fixture",
        turn_index=0,
        sampling_prompt_messages=[{"role": "user", "content": "controlled synthetic prompt"}],
        sampling_prompt_token_ids=prompt_ids,
        sampled_action_token_ids=ids_with_eos,
        sampled_token_source=VLLM_SAMPLED_TOKEN_SOURCE_V2,
        generated_action=action,
        environment_action="printf task162",
        observations=[{"role": "user", "content": "controlled synthetic observation"}],
        stop_reason="stop",
        step_reward=0.0,
        returncode=0,
        completion_text_binding=special_binding,
    )
    episode = {
        "rollout_id": "episode-qwen3-fixture",
        "task_id": "task-qwen3-fixture",
        "turns": [turn],
    }
    attach_teacher_guideline_context(
        episode,
        guideline="controlled TRAIN-only fixture guideline",
        tokenizer=tokenizer,
        guideline_prefix="Teacher-only: ",
    )
    validate_teacher_turn_targets(episode)
    assert turn["sampled_action_token_ids"] == ids_with_eos
    assert turn["teacher_target_response_ids"] == ids_with_eos

    wrong_ids = [*action_ids[:-1], action_ids[-1] + 1]
    with pytest.raises(ValueError, match="exact captured vLLM completion IDs"):
        capture.validate_vllm_completion_binding(
            special_pair,
            response_index=0,
            generated_action=action,
            sampled_action_token_ids=wrong_ids,
            request_prompt_token_ids=prompt_ids,
            request_sampling_params=sampling,
        )
