from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/task106_real_env_smoke.py"
SPEC = importlib.util.spec_from_file_location("task106_real_env_smoke_under_test", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
task106 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(task106)


def _append(events, event_type, payload):
    previous = events[-1]["event_sha256"] if events else None
    identity = {
        "run_id": "task106-train-only-real-environment-smoke-20261020",
        "task_id": task106.TASK_ID,
        "seed": 17,
        "slot_id": 0,
        "trajectory_id": "task106-uuid",
        "environment": {"env_class": "test", "sif_sha256": "1" * 64,
                        "verifier_sha256": "2" * 64},
        "code": {"source_commit": "test", "source_sha256": "3" * 64,
                 "parser_source": "test", "parser_sha256": "4" * 64},
    }
    base = {
        "schema_version": 1,
        "event_index": len(events),
        "event_type": event_type,
        "recorded_at": "2026-10-20T00:00:00+00:00",
        "identity": identity,
        "previous_event_sha256": previous,
        "payload": payload,
    }
    events.append({**base, "event_sha256": hashlib.sha256(task106.canonical_json(base)).hexdigest()})


def _receipt(tmp_path, *, reward=0.0, with_command=False, break_observation=False,
             remove_completion=False, tamper_hash=False):
    events = []
    request0 = {"prompts": [[{"role": "user", "content": "frozen task"}]],
                "trajectory_ids": ["task106-uuid"], "sampling_params": {"temperature": 0.0}}
    request1 = {"prompts": [[{"role": "user", "content": "frozen task"},
                             {"role": "assistant", "content": "<command>ref</command>"},
                             {"role": "user", "content": "actual observation"}]],
                "trajectory_ids": ["task106-uuid"], "sampling_params": {"temperature": 0.0}}
    requests = [request0, request1] if with_command else [request0]
    _append(events, "episode_started", {"identity": {"task_id": task106.TASK_ID}})
    for index, request in enumerate(requests):
        _append(events, "model_input", {"turn_index": index, "input_kind": "conversation",
                                        "model_input": request,
                                        "model_input_sha256": task106.sha256_json(request)})
        if with_command and index == 0:
            _append(events, "assistant_action", {"turn_index": 0, "raw_action": "<command>ref</command>",
                                                  "parser_result": {"action_type": "command",
                                                                    "command": "ref"}})
            observation = [{"role": "user", "content": "actual observation"}]
            stored = [{"role": "user", "content": "wrong observation"}] if break_observation else observation
            _append(events, "tool_feedback", {
                "turn_index": 0,
                "tool_status": "EXECUTED",
                "command": {"status": "AVAILABLE", "value": "ref"},
                "stdout": {"status": "AVAILABLE", "value": "out"},
                "stderr": {"status": "AVAILABLE", "value": ""},
                "returncode": {"status": "AVAILABLE", "value": 0},
                "timed_out": {"status": "AVAILABLE", "value": False},
                "cwd": {"status": "NOT_CAPTURED", "value": None},
                "next_observation": {"status": "AVAILABLE", "value": stored},
                "next_observation_sha256": task106.sha256_json(stored),
            })
            _append(events, "generator_feedback", {"turn_index": 0, "observation": observation,
                                                    "observation_sha256": task106.sha256_json(observation)})
        elif not with_command:
            _append(events, "assistant_action", {"turn_index": 0, "raw_action": "<action>done</action>",
                                                  "parser_result": {"action_type": "done", "command": None}})
            observation = [{"role": "user", "content": "pristine verifier failed"}]
            _append(events, "tool_feedback", {
                "turn_index": 0, "tool_status": "NOT_APPLICABLE",
                "next_observation": {"status": "AVAILABLE", "value": observation},
                "next_observation_sha256": task106.sha256_json(observation),
            })
            _append(events, "generator_feedback", {"turn_index": 0, "observation": observation,
                                                    "observation_sha256": task106.sha256_json(observation)})
        else:
            _append(events, "assistant_action", {"turn_index": 1, "raw_action": "<action>done</action>",
                                                  "parser_result": {"action_type": "done", "command": None}})
            observation = [{"role": "user", "content": "Verifier passed"}]
            _append(events, "tool_feedback", {"turn_index": 1, "tool_status": "NOT_APPLICABLE",
                                               "next_observation": {"status": "AVAILABLE", "value": observation},
                                               "next_observation_sha256": task106.sha256_json(observation)})
            _append(events, "generator_feedback", {"turn_index": 1, "observation": observation,
                                                    "observation_sha256": task106.sha256_json(observation)})
    _append(events, "verifier_result", {"status": "COMPLETED", "evidence_origin": "TermiGenSifEnv.verify",
                                        "result": {"reward": {"status": "AVAILABLE", "value": reward}},
                                        "hidden_assertions": {"status": "NOT_EXPOSED", "value": None}})
    if not remove_completion:
        _append(events, "generator_result_completed", {
            "termination_reason": "stop", "reward": {"status": "AVAILABLE", "value": reward},
            "environment_done": {"status": "AVAILABLE", "value": True},
            "generation_result": {"response_ids_count": 2},
        })
    if tamper_hash:
        events[1]["payload"]["turn_index"] = 100
    path = tmp_path / "receipt.jsonl"
    path.write_text("".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events), encoding="utf-8")
    return path, SimpleNamespace(requests=requests)


def test_pristine_negative_receipt_requires_real_zero_reward(tmp_path):
    path, client = _receipt(tmp_path, reward=0.0)
    result = task106._verify_receipt(path, expected_reward=0.0,
                                    expected_command_sha256=None, client=client)
    assert result["hash_chain_valid"] is True
    assert result["tool_command_count"] == 0


def test_reference_receipt_requires_real_tool_feedback_and_observation_binding(tmp_path):
    path, client = _receipt(tmp_path, reward=1.0, with_command=True)
    result = task106._verify_receipt(path, expected_reward=1.0,
                                    expected_command_sha256=hashlib.sha256(b"ref").hexdigest(),
                                    client=client)
    assert result["tool_command_count"] == 1
    assert result["inference_request_count"] == 2


def test_reference_rejects_observation_not_used_by_next_request(tmp_path):
    path, client = _receipt(tmp_path, reward=1.0, with_command=True, break_observation=True)
    with pytest.raises(task106.GateError, match="feedback"):
        task106._verify_receipt(path, expected_reward=1.0,
                                expected_command_sha256=hashlib.sha256(b"ref").hexdigest(),
                                client=client)


def test_receipt_without_generator_completion_is_not_complete(tmp_path):
    path, client = _receipt(tmp_path, reward=0.0, remove_completion=True)
    with pytest.raises(task106.GateError, match="completion"):
        task106._verify_receipt(path, expected_reward=0.0,
                                expected_command_sha256=None, client=client)


def test_receipt_hash_chain_tampering_is_rejected(tmp_path):
    path, client = _receipt(tmp_path, reward=0.0, tamper_hash=True)
    with pytest.raises(task106.GateError, match="hash"):
        task106._verify_receipt(path, expected_reward=0.0,
                                expected_command_sha256=None, client=client)


@pytest.mark.parametrize("bind", ["/x:/y:rw", "/x:/y:ro", "/x:/y:invalid"])
def test_bind_parser_requires_explicit_mode(bind):
    if bind.endswith(":rw") or bind.endswith(":ro"):
        assert task106._split_bind(bind)[2] == bind.rsplit(":", 1)[1]
    else:
        with pytest.raises(task106.GateError):
            task106._split_bind(bind)
