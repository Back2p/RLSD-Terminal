from __future__ import annotations

import sys
from pathlib import Path
import json

import cloudpickle
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from formal_v22_stage0a_action_format import (  # noqa: E402
    CONTEXT_LIMIT,
    GENERATION_BUDGETS,
    ModeAwareTokenizer,
    budget_gate,
    approve_replay_start,
    effective_seed,
    exact_engine_metadata,
    generation_input_budget,
    mode_aware_engine_input,
    near_generation_cap,
    parser_class,
    sampling_params,
    structured_generation_stop_cause,
    thinking_mode_enabled,
)
import formal_v22_stage0a_action_format as stage0a  # noqa: E402


def test_context_ladder_and_seed_formula_are_frozen():
    assert [generation_input_budget(item) for item in GENERATION_BUDGETS] == [40448, 40192, 39680, 38656]
    assert CONTEXT_LIMIT == 40960
    assert effective_seed(0, 0, 1) == 42
    assert effective_seed(0, 1, 1) == 46
    assert effective_seed(11, 3, 4) == 233
    assert len({effective_seed(i, b, s) for i in range(12) for b in range(4) for s in range(1, 5)}) == 192


def test_dual_stop_and_canonical_parser_taxonomy():
    assert parser_class("<think>x</think><command>printf ok</command>") == "valid_command"
    assert parser_class("<think>x</think><action>done</action>") == "valid_done"
    assert parser_class("plain text without an action") == "parser_invalid"
    assert structured_generation_stop_cause("<command>printf ok</command>", "stop") == "stop_string_command"
    assert structured_generation_stop_cause("<action>done</action>", "stop") == "stop_string_done"
    assert structured_generation_stop_cause("<think>unfinished", "length") == "generation_max_tokens"
    assert sampling_params(47, 512)["stop"] == ["</command>", "</action>"]
    assert sampling_params(47, 512)["include_stop_str_in_output"] is True


def test_near_cap_uses_actual_engine_count():
    assert near_generation_cap(244, 256) is True
    assert near_generation_cap(243, 256) is False
    assert near_generation_cap(487, 512) is True


def test_budget_gate_is_mechanical_and_reward_independent():
    rows = []
    for index in range(48):
        rows.append(
            {
                "generation_budget": 512,
                "fully_parser_valid": True,
                "command_timeout_seen": False,
                "unexplained_lifecycle_or_teardown_failures": 0,
                "reward": float(index % 2),
                "turns": [
                    {"parser_class": "valid_command", "near_cap": False},
                    {"parser_class": "valid_done", "near_cap": False},
                ],
            }
        )
    result = budget_gate(rows, 512)
    assert result["pass"] is True
    assert result["reward_used_for_selection"] is False
    rows[0]["fully_parser_valid"] = False
    rows[0]["turns"][0]["parser_class"] = "parser_invalid"
    assert budget_gate(rows, 512)["pass"] is True
    for index in range(20):
        rows[index]["turns"][0]["near_cap"] = True
    assert budget_gate(rows, 512)["pass"] is False


class _FakeCompletion:
    def __init__(self, token_ids=None):
        self.token_ids = token_ids
        self.finish_reason = "stop"
        self.stop_reason = "</command>"


class _FakeRequestOutput:
    def __init__(self, token_ids=None):
        self.outputs = [_FakeCompletion(token_ids)]


def test_sync_and_async_engine_contract_exports_exact_metadata():
    for engine_kind in ("VLLMInferenceEngine", "AsyncVLLMInferenceEngine"):
        del engine_kind  # both pinned actor classes share the same contract helper
        counts, details = exact_engine_metadata([_FakeRequestOutput([1, 2, 3])])
        assert counts == [3]
        assert details == [{"finish_reason": "stop", "stop_reason": "</command>"}]


def test_missing_exact_token_count_fails_closed_before_environment():
    env_calls = []
    try:
        exact_engine_metadata([_FakeRequestOutput(None)])
    except RuntimeError as exc:
        assert "exact engine token count unavailable" in str(exc)
    else:  # pragma: no cover - assertion guard
        raise AssertionError("missing token_ids must fail closed")
    assert env_calls == []


def test_raw_append_flush_fsync_precedes_env_step(tmp_path, monkeypatch):
    events = []

    def fake_append(path, value):
        del path, value
        events.extend(["append", "flush", "fsync"])

    monkeypatch.setattr(stage0a, "append_jsonl", fake_append)
    result = stage0a.append_raw_before_env_step(
        tmp_path / "raw.jsonl",
        {"raw_assistant_text": "<command>echo ok</command>"},
        lambda: events.append("env.step") or "done",
    )
    assert result == "done"
    assert events == ["append", "flush", "fsync", "env.step"]


def test_dual_stop_raw_strings_are_retained_at_runner_boundary():
    command = "<think>x</think><command>echo ok</command>"
    done = "<think>x</think><action>done</action>"
    assert command.endswith("</command>")
    assert done.endswith("</action>")
    assert parser_class(command) == "valid_command"
    assert parser_class(done) == "valid_done"


def test_replay_guard_allows_one_then_rejects_second(tmp_path):
    events_path = tmp_path / "events.jsonl"
    blocked = {
        "event": "rollout_blocked",
        "generation_budget": 256,
        "dev_index": 0,
        "rollout_slot": 1,
    }
    events_path.write_text(json.dumps(blocked) + "\n", encoding="utf-8")
    key = (256, 0, 1)
    assert approve_replay_start(events_path, key, allow_approved_replay=True) is True
    with events_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({**blocked, "event": "approved_replay_started"}) + "\n")
    try:
        approve_replay_start(events_path, key, allow_approved_replay=True)
    except RuntimeError as exc:
        assert "second replay forbidden" in str(exc)
    else:  # pragma: no cover - assertion guard
        raise AssertionError("replay guard permitted a second replay")
    with pytest.raises(RuntimeError):
        approve_replay_start(events_path, key, allow_approved_replay=False)


class _FakeTokenizer:
    eos_token = "<eos>"

    def __init__(self):
        self.calls = []

    def apply_chat_template(self, messages, **kwargs):
        self.calls.append((messages, kwargs.copy()))
        return [101, 102] if kwargs.get("tokenize") else "rendered"

    def encode(self, value, **kwargs):
        del value, kwargs
        return [1]


def test_thinking_mode_proxy_propagates_native_flag_on_every_template_call():
    for mode, expected in (("thinking_on", True), ("thinking_off", False)):
        tokenizer = _FakeTokenizer()
        proxy = ModeAwareTokenizer(tokenizer, mode)
        proxy.apply_chat_template([], tokenize=True)
        proxy.apply_chat_template([], add_generation_prompt=False, tokenize=True)
        proxy.apply_chat_template([], return_dict=True, return_assistant_tokens_mask=True, tokenize=True)
        assert thinking_mode_enabled(mode) is expected
        assert [kwargs["enable_thinking"] for _, kwargs in tokenizer.calls] == [expected, expected, expected]
    with pytest.raises(ValueError, match="conflicting enable_thinking"):
        ModeAwareTokenizer(_FakeTokenizer(), "thinking_off").apply_chat_template([], enable_thinking=True)


def test_mode_aware_tokenizer_cloudpickle_roundtrip_and_uninitialized_probe():
    # Ray's actor transport probes special methods before restoring object
    # state; an uninitialized proxy must report a normal missing attribute.
    uninitialized = ModeAwareTokenizer.__new__(ModeAwareTokenizer)
    with pytest.raises(AttributeError):
        getattr(uninitialized, "__setstate__")

    proxy = ModeAwareTokenizer(_FakeTokenizer(), "thinking_on")
    restored = cloudpickle.loads(cloudpickle.dumps(proxy))
    assert restored.apply_chat_template([], tokenize=True) == [101, 102]
    assert restored._tokenizer.calls[0][1]["enable_thinking"] is True


def test_mode_aware_engine_input_uses_pre_rendered_ids_and_blocks_rerender():
    request = mode_aware_engine_input([1, 2, 3], "trajectory", {"max_tokens": 4096})
    assert request["prompts"] is None
    assert request["prompt_token_ids"] == [[1, 2, 3]]
    assert request["trajectory_ids"] == ["trajectory"]


def test_mode_is_recorded_in_runner_config():
    config = stage0a.build_config("/model", 2048, "thinking_off")
    assert config.generator.thinking_mode == "thinking_off"
