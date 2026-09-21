from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from terminal_rlsd import TermiGenSkyRLEnv, extract_terminal_action


def test_parser_matches_frozen_endless_contract():
    assert extract_terminal_action("<think>x</think><command>echo hi</command>") == {
        "type": "command",
        "command": "echo hi",
    }
    assert extract_terminal_action("<command>first</command><command>last</command>") == {
        "type": "command",
        "command": "last",
    }
    assert extract_terminal_action("<action>done</action>") == {"type": "done", "command": None}
    assert extract_terminal_action("not a terminal action") == {"type": "invalid", "command": None}


@dataclass
class FakeVerification:
    reward: float = 0.0
    observation: str = "verified"

    def to_dict(self):
        return {"reward": self.reward, "observation": self.observation}


class FakeAdapter:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.active = False
        self.commands = []
        self.agent_timeout_s = None
        self.verifier_timeout_s = None

    def reset(self):
        self.active = True

    def step(self, command, timeout_s=None):
        self.commands.append(command)
        return type("Step", (), {"observation": f"ran:{command}", "returncode": 0})()

    def verify(self, timeout_s=None):
        return FakeVerification()

    def close(self):
        self.active = False


def test_wrapper_preserves_raw_and_postprocessed_action_and_terminal_lifecycle(tmp_path: Path):
    env = TermiGenSkyRLEnv(
        extras={
            "max_turns": 2,
            "extra_info": {
                "task_id": "dev",
                "task_instruction": "do the task",
                "sif_path": str(tmp_path / "task.sif"),
                "tests_path": str(tmp_path / "tests"),
                "runtime_root": str(tmp_path / "runtime"),
                "apptainer_path": str(tmp_path / "apptainer"),
                "source_commit": "source",
            },
        },
        adapter_factory=FakeAdapter,
    )
    history, metadata = env.init([{"role": "system", "content": "system"}])
    assert history[-1] == {"role": "user", "content": "do the task"}
    assert metadata["parser_source"] == env.PARSER_SOURCE
    first = env.step("<think>x</think><command> echo one </command>")
    assert first["reward"] == 0.0 and first["done"] is False
    assert first["postprocessed_action"] == "echo one"
    second = env.step("<action>done</action>")
    assert second["reward"] == 0.0 and second["done"] is True
    assert env.turn_records[0]["raw_assistant_text"].startswith("<think>")
    assert env.turn_records[0]["postprocessed_action"] == "echo one"
    assert env._verification_called is True


def test_wrapper_propagates_frozen_dependency_relay_contract(tmp_path: Path):
    binds = ("/project/relay/bin:/root/.local/bin:ro",)
    environment = {"HOME": "/root", "PATH": "/project/relay/bin:/usr/bin"}
    env = TermiGenSkyRLEnv(
        extras={
            "max_turns": 1,
            "extra_info": {
                "task_id": "dev",
                "task_instruction": "do the task",
                "sif_path": str(tmp_path / "task.sif"),
                "tests_path": str(tmp_path / "tests"),
                "runtime_root": str(tmp_path / "runtime"),
                "apptainer_path": str(tmp_path / "apptainer"),
                "source_commit": "source",
                "instance_binds": list(binds),
                "instance_environment": environment,
            },
        },
        adapter_factory=FakeAdapter,
    )
    assert env._adapter_kwargs["instance_binds"] == binds
    assert env._adapter_kwargs["instance_environment"] == environment
