from __future__ import annotations

import asyncio
import errno
import hashlib
import json
import os
from pathlib import Path
import stat
from typing import Any

import pytest

from terminal_rlsd import TermiGenSkyRLEnv
import terminal_rlsd.interaction_recorder as recorder_module
from terminal_rlsd.interaction_recorder import (
    EpisodeIdentity,
    InteractionEvidenceRecorder,
    InteractionRecorderContractError,
    InteractionRecorderWriteError,
    sha256_json,
)


def synthetic_identity(task_id: str = "task-synthetic") -> dict[str, Any]:
    return {
        "run_id": "task104-cpu-fixture",
        "task_id": task_id,
        "seed": 17,
        "slot_id": 3,
        "environment": {
            "env_class": "synthetic_termigen_fixture",
            "sif_sha256": "1" * 64,
            "verifier_sha256": "2" * 64,
        },
        "code": {
            "source_commit": "fixture-commit",
            "source_sha256": "3" * 64,
            "parser_source": "synthetic_parser_fixture",
            "parser_sha256": "4" * 64,
        },
    }


def load_events(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def assert_hash_chain(events: list[dict[str, Any]]) -> None:
    previous = None
    for index, record in enumerate(events):
        assert record["event_index"] == index
        assert record["previous_event_sha256"] == previous
        event_hash = record.pop("event_sha256")
        encoded = json.dumps(
            record,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        assert hashlib.sha256(encoded).hexdigest() == event_hash
        record["event_sha256"] = event_hash
        previous = event_hash


def fail_os_write_on(monkeypatch, call_number: int):
    real_write = os.write
    calls = 0

    def injected_write(fd, data):
        nonlocal calls
        calls += 1
        if calls == call_number:
            raise OSError(errno.ENOSPC, "synthetic disk full")
        return real_write(fd, data)

    monkeypatch.setattr(recorder_module.os, "write", injected_write)
    return lambda: calls


class SyntheticVerification:
    evidence_origin = "synthetic_fixture"

    def __init__(self):
        self.reward = 1.0
        self.observation = "synthetic verifier: success"

    def to_dict(self):
        return {
            "command": "synthetic verifier fixture",
            "stdout": "fixture pass",
            "stderr": "",
            "returncode": 0,
            "timed_out": False,
            "reward": self.reward,
            "reward_text": "1.0",
            "observation": self.observation,
        }


class SyntheticAdapter:
    evidence_origin = "synthetic_fixture"

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.active = False
        self.commands: list[str] = []
        self.agent_timeout_s = None
        self.verifier_timeout_s = None

    def reset(self):
        self.active = True

    def step(self, command, timeout_s=None):
        self.commands.append(command)
        return type(
            "SyntheticStep",
            (),
            {
                "command": command,
                "stdout": "listed: alpha.txt",
                "stderr": "fixture warning",
                "returncode": 7,
                "timed_out": False,
                "observation": "listed: alpha.txt\n[stderr]\nfixture warning",
            },
        )()

    def verify(self, timeout_s=None):
        return SyntheticVerification()

    def close(self):
        self.active = False


class SyntheticPinnedAgentLoop:
    """CPU fixture preserving the pinned SkyRL agent_loop hook order.

    The pinned upstream class is not vendored in this repository.  The exact
    production hook is supplied separately as a patch against SkyRL fc591709;
    this fixture exercises the same calls against the real project environment
    wrapper and a fake inference client.
    """

    def __init__(self, env: TermiGenSkyRLEnv, responses: list[str]):
        self.env = env
        self.responses = list(responses)
        self.model_requests: list[dict[str, Any]] = []

    async def run(self, trajectory_id: str):
        self.env.bind_interaction_identity(trajectory_id)
        history, _ = self.env.init([{"role": "system", "content": "fixture system"}])
        reward = None
        done = False
        turn_index = 0
        while not done:
            model_input = {
                "prompts": [history],
                "trajectory_ids": [trajectory_id],
                "sampling_params": {"temperature": 0.7},
            }
            self.env.record_model_input(
                turn_index=turn_index,
                input_kind="conversation",
                model_input=model_input,
            )
            # This call is the fake equivalent of inference_engine_client.generate.
            self.model_requests.append(model_input)
            output = self.responses.pop(0)
            step_output = self.env.step(output)
            new_obs = step_output["observations"]
            self.env.record_generator_feedback(turn_index=turn_index, observation=new_obs)
            reward = step_output["reward"]
            done = step_output["done"]
            history = history + [{"role": "assistant", "content": output}] + new_obs
            if not done:
                turn_index += 1
        self.env.close()
        self.env.record_generator_episode_end(
            trajectory_id=trajectory_id,
            stop_reason="stop",
            reward=reward,
            response_ids=[11, 12],
            loss_mask=[1, 1],
            prompt_ids=[3, 4],
        )
        return reward


def make_env(tmp_path: Path, *, trajectory_dir: Path | None = None) -> TermiGenSkyRLEnv:
    evidence_dir = trajectory_dir or (tmp_path / "receipts")
    info = {
        "task_id": "task-synthetic",
        "task_instruction": "list the files and verify",
        "sif_path": str(tmp_path / "unused.sif"),
        "tests_path": str(tmp_path / "unused-tests"),
        "runtime_root": str(tmp_path / "unused-runtime"),
        "apptainer_path": str(tmp_path / "unused-apptainer"),
        "source_commit": "fixture-commit",
    }
    return TermiGenSkyRLEnv(
        extras={
            "max_turns": 4,
            "extra_info": info,
            "interaction_evidence": {
                "directory": str(evidence_dir),
                "identity": synthetic_identity(),
            },
        },
        adapter_factory=SyntheticAdapter,
    )


def test_synthetic_generator_feedback_equals_persisted_and_next_model_input(tmp_path):
    env = make_env(tmp_path)
    generator = SyntheticPinnedAgentLoop(
        env,
        [
            "<think>inspect</think><command>ls</command>",
            "<action>done</action>",
        ],
    )

    reward = asyncio.run(generator.run("trajectory-cpu-0001"))

    assert reward == 1.0
    receipt = tmp_path / "receipts" / "episode_trajectory-cpu-0001.jsonl"
    events = load_events(receipt)
    assert_hash_chain(events)
    expected_identity = {
        **synthetic_identity(),
        "trajectory_id": "trajectory-cpu-0001",
    }
    assert all(event["identity"] == expected_identity for event in events)
    by_type = {}
    for event in events:
        by_type.setdefault(event["event_type"], []).append(event["payload"])

    first_feedback = by_type["tool_feedback"][0]["next_observation"]["value"]
    generator_feedback = by_type["generator_feedback"][0]["observation"]
    next_model_prompt = generator.model_requests[1]["prompts"][0]
    assert first_feedback == generator_feedback
    assert first_feedback == next_model_prompt[-1:]
    assert by_type["tool_feedback"][0]["next_observation_sha256"] == sha256_json(generator_feedback)
    assert by_type["model_input"][1]["model_input"] == generator.model_requests[1]

    action = by_type["assistant_action"][0]
    assert action["raw_action"] == "<think>inspect</think><command>ls</command>"
    assert action["parser_result"]["action_type"] == "command"
    tool = by_type["tool_feedback"][0]
    assert tool["command"]["value"] == "ls"
    assert tool["stdout"]["value"] == "listed: alpha.txt"
    assert tool["stderr"]["value"] == "fixture warning"
    assert tool["returncode"]["value"] == 7
    assert tool["cwd"]["status"] == "NOT_CAPTURED"

    verifier = by_type["verifier_result"][0]
    assert verifier["evidence_origin"] == "synthetic_fixture"
    assert verifier["hidden_assertions"]["status"] == "NOT_EXPOSED"
    assert verifier["result"]["reward"]["value"] == 1.0
    completed = by_type["generator_result_completed"][0]
    assert completed["reward"]["value"] == 1.0
    assert completed["generation_result"]["response_ids_count"] == 2
    assert stat.S_IMODE(receipt.stat().st_mode) == 0o600


def test_parser_rejection_is_recorded_and_tool_fields_are_not_applicable(tmp_path):
    env = make_env(tmp_path)
    env.bind_interaction_identity("trajectory-cpu-0011")
    env.init([{"role": "system", "content": "fixture system"}])

    result = env.step("not a terminal action")

    assert result["done"] is False
    assert env.adapter is None
    events = load_events(tmp_path / "receipts" / "episode_trajectory-cpu-0011.jsonl")
    action = next(event["payload"] for event in events if event["event_type"] == "assistant_action")
    feedback = next(event["payload"] for event in events if event["event_type"] == "tool_feedback")
    assert action["parser_result"]["action_type"] == "invalid"
    assert action["raw_action"] == "not a terminal action"
    assert feedback["tool_status"] == "NOT_APPLICABLE"
    assert feedback["stdout"]["status"] == "NOT_APPLICABLE"
    assert feedback["returncode"]["status"] == "NOT_APPLICABLE"
    assert feedback["next_observation"]["value"] == result["observations"]


def test_identity_requires_environment_and_code_hashes(tmp_path):
    malformed = synthetic_identity()
    malformed["code"].pop("parser_sha256")
    with pytest.raises(InteractionRecorderContractError, match="parser_sha256"):
        EpisodeIdentity.from_mapping(malformed, "trajectory-cpu-0002")
    malformed = synthetic_identity()
    malformed["environment"].pop("verifier_sha256")
    with pytest.raises(InteractionRecorderContractError, match="verifier_sha256"):
        EpisodeIdentity.from_mapping(malformed, "trajectory-cpu-0002b")


def test_receipt_is_exclusive_and_never_overwrites(tmp_path):
    identity = EpisodeIdentity.from_mapping(synthetic_identity(), "trajectory-cpu-0003")
    path = tmp_path / "episode.jsonl"
    InteractionEvidenceRecorder(path, identity)
    before = path.read_bytes()
    with pytest.raises(InteractionRecorderWriteError, match="cannot create new receipt"):
        InteractionEvidenceRecorder(path, identity)
    assert path.read_bytes() == before


def test_unavailable_fields_are_explicit_and_synthetic_verifier_is_not_hidden_truth(tmp_path):
    identity = EpisodeIdentity.from_mapping(synthetic_identity(), "trajectory-cpu-0004")
    recorder = InteractionEvidenceRecorder(tmp_path / "episode.jsonl", identity)
    recorder.record_tool_feedback(
        turn_index=0,
        stdout=None,
        stderr=None,
        returncode=None,
        timed_out=None,
        next_observation=[{"role": "user", "content": "parse failed"}],
        command=None,
        tool_status="NOT_APPLICABLE",
    )
    recorder.record_verifier_result(
        result={"reward": None},
        evidence_origin="synthetic_fixture",
    )
    events = load_events(tmp_path / "episode.jsonl")
    tool = events[1]["payload"]
    assert tool["stdout"]["status"] == "NOT_APPLICABLE"
    assert tool["returncode"]["status"] == "NOT_APPLICABLE"
    verifier = events[2]["payload"]
    assert verifier["result"]["reward"]["status"] == "NOT_CAPTURED"
    assert verifier["hidden_assertions"]["status"] == "NOT_EXPOSED"


def test_unbound_evidence_mode_fails_in_env_init_before_model_request(tmp_path):
    env = make_env(tmp_path)
    with pytest.raises(InteractionRecorderContractError, match="bind trajectory identity"):
        env.init([{"role": "system", "content": "fixture system"}])


def test_receipt_creation_failure_prevents_first_model_request(tmp_path):
    existing = tmp_path / "receipts" / "episode_trajectory-cpu-0006.jsonl"
    existing.parent.mkdir(parents=True)
    existing.write_text("existing evidence\n", encoding="utf-8")
    env = make_env(tmp_path)
    generator = SyntheticPinnedAgentLoop(env, ["<command>ls</command>"])
    with pytest.raises(InteractionRecorderWriteError, match="cannot create new receipt"):
        asyncio.run(generator.run("trajectory-cpu-0006"))
    assert generator.model_requests == []
    assert existing.read_text(encoding="utf-8") == "existing evidence\n"


def test_model_input_write_failure_prevents_model_request(tmp_path, monkeypatch):
    env = make_env(tmp_path)
    generator = SyntheticPinnedAgentLoop(env, ["<command>ls</command>"])
    # episode_started is write 1; the exact model_input receipt is write 2.
    calls = fail_os_write_on(monkeypatch, 2)
    with pytest.raises(InteractionRecorderWriteError, match="could not durably append"):
        asyncio.run(generator.run("trajectory-cpu-0010"))
    assert calls() == 2
    assert generator.model_requests == []
    assert env.adapter is None


def test_feedback_write_failure_blocks_next_model_request(tmp_path, monkeypatch):
    env = make_env(tmp_path)
    generator = SyntheticPinnedAgentLoop(
        env,
        ["<command>ls</command>", "<action>done</action>"],
    )
    # Event writes: episode_started, model_input, assistant_action,
    # tool_feedback, then generator_feedback.  Fail on the last write.
    calls = fail_os_write_on(monkeypatch, 5)
    with pytest.raises(InteractionRecorderWriteError, match="could not durably append"):
        asyncio.run(generator.run("trajectory-cpu-0007"))
    assert calls() == 5
    assert len(generator.model_requests) == 1
    assert env._interaction_recorder is not None
    assert env._interaction_recorder._poisoned is True


def test_action_receipt_failure_prevents_tool_side_effect(tmp_path, monkeypatch):
    env = make_env(tmp_path)
    env.bind_interaction_identity("trajectory-cpu-0008")
    env.init([{"role": "system", "content": "fixture system"}])
    # The recorder is already initialized; this first injected write is the
    # assistant_action event, which must precede adapter creation/execution.
    calls = fail_os_write_on(monkeypatch, 1)
    with pytest.raises(InteractionRecorderWriteError, match="could not durably append"):
        env.step("<command>ls</command>")
    assert calls() == 1
    assert env.adapter is None


def test_event_payload_hash_is_canonical(tmp_path):
    identity = EpisodeIdentity.from_mapping(synthetic_identity(), "trajectory-cpu-0009")
    recorder = InteractionEvidenceRecorder(tmp_path / "episode.jsonl", identity)
    first = recorder.record_model_input(
        turn_index=0,
        input_kind="conversation",
        model_input={"prompts": [[{"role": "user", "content": "évidence"}]]},
    )
    assert first["payload"]["model_input_sha256"] == sha256_json(
        {"prompts": [[{"role": "user", "content": "évidence"}]]}
    )
    assert_hash_chain(load_events(tmp_path / "episode.jsonl"))
