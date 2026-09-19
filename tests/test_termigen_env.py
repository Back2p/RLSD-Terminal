from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess

import pytest

from terminal_rlsd import OuterLifecycleTimeoutError, TermiGenSifEnv, VerifierContractError


@dataclass
class FakeRunner:
    calls: list[tuple[list[str], dict]]
    responses: list[subprocess.CompletedProcess[str]]

    def __call__(self, args, **kwargs):
        self.calls.append((list(args), kwargs))
        if not self.responses:
            return subprocess.CompletedProcess(args, 0, "", "")
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


def make_env(
    tmp_path: Path,
    runner: FakeRunner,
    *,
    agent_timeout_s: float | None = None,
    verifier_timeout_s: float | None = None,
    journal_path: Path | None = None,
) -> TermiGenSifEnv:
    return TermiGenSifEnv(
        sif_path=tmp_path / "task.sif",
        task_id="task smoke",
        tests_path=tmp_path / "tests",
        runtime_root=tmp_path / "runtime",
        apptainer_path=tmp_path / "apptainer",
        source_commit="source-commit",
        sif_sha256="sif-sha",
        runner=runner,
        validate_paths=False,
        agent_timeout_s=agent_timeout_s,
        verifier_timeout_s=verifier_timeout_s,
        journal_path=journal_path,
    )


def test_step_ordering_and_action_observation_trace(tmp_path):
    runner = FakeRunner(
        calls=[],
        responses=[
            subprocess.CompletedProcess([], 0, "started", ""),
            subprocess.CompletedProcess([], 0, "one\n", ""),
            subprocess.CompletedProcess([], 0, "two\n", "warn\n"),
            subprocess.CompletedProcess([], 0, "stopped", ""),
        ],
    )
    env = make_env(tmp_path, runner)
    assert env.reset().startswith("episode_")
    first = env.step("echo one")
    second = env.step("echo two")
    assert [first.turn_index, second.turn_index] == [0, 1]
    assert env.environment_action_texts == ("echo one", "echo two")
    assert env.observation_texts == ("one\n", "two\n\n[stderr]\nwarn\n")
    env.close()
    assert len(runner.calls) == 4


def test_nonzero_return_code_is_retained(tmp_path):
    runner = FakeRunner(
        calls=[],
        responses=[
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 7, "out", "err"),
        ],
    )
    env = make_env(tmp_path, runner)
    env.reset()
    result = env.step("false")
    assert result.returncode == 7
    assert result.timed_out is False
    assert result.stdout == "out"
    assert result.stderr == "err"


def test_timeout_is_explicit_and_bounded(tmp_path):
    runner = FakeRunner(
        calls=[],
        responses=[
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.TimeoutExpired(cmd="fake", timeout=0.01, output="partial", stderr="late"),
        ],
    )
    env = make_env(tmp_path, runner)
    env.reset()
    result = env.step("sleep 1", timeout_s=0.01)
    assert result.timed_out is True
    assert result.returncode == 124
    assert "timed out" in result.stderr


def test_inner_timeout_preserves_episode_for_next_command(tmp_path):
    runner = FakeRunner(
        calls=[],
        responses=[
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 124, "partial", "[TERMINAL_RLSD_COMMAND_TIMEOUT]"),
            subprocess.CompletedProcess([], 0, "alive", ""),
            subprocess.CompletedProcess([], 0, "", ""),
        ],
    )
    env = make_env(tmp_path, runner, agent_timeout_s=0.01)
    env.reset()
    timed = env.step("sleep 100")
    assert timed.timed_out is True
    assert timed.returncode == 124
    assert "TERMINAL_RLSD_COMMAND_TIMEOUT" in timed.observation
    alive = env.step("printf alive")
    assert alive.timed_out is False
    assert alive.stdout == "alive"
    env.close()


def test_outer_watchdog_fails_closed_and_force_cleans_owned_instance(tmp_path):
    runner = FakeRunner(
        calls=[],
        responses=[
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.TimeoutExpired(cmd="apptainer", timeout=30),
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 0, "", ""),
        ],
    )
    env = make_env(tmp_path, runner, agent_timeout_s=0.01)
    env.reset()
    with pytest.raises(OuterLifecycleTimeoutError):
        env.step("hang")
    assert env.active is False
    assert any("--force" in args for args, _ in runner.calls)


def test_verifier_missing_reward_fails_closed(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test.sh").write_text("#!/bin/bash\n", encoding="utf-8")
    runner = FakeRunner(
        calls=[],
        responses=[
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 1, "", "failed"),
            subprocess.CompletedProcess([], 1, "", "missing"),
        ],
    )
    env = make_env(tmp_path, runner, verifier_timeout_s=0.01)
    env.reset()
    with pytest.raises(VerifierContractError):
        env.verify()
    env.close()


def test_pre_step_journal_is_written_before_adapter_step(tmp_path):
    runner = FakeRunner(
        calls=[],
        responses=[
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 0, "ok", ""),
            subprocess.CompletedProcess([], 0, "", ""),
        ],
    )
    journal = tmp_path / "runtime" / "turn_journal.jsonl"
    env = make_env(tmp_path, runner, journal_path=journal)
    env.reset()
    env.journal_pre_step(
        turn_index=0,
        raw_assistant_text="<command>echo ok</command>",
        action_type="command",
        command="echo ok",
    )
    record = journal.read_text(encoding="utf-8").strip()
    assert '"command": "echo ok"' in record
    assert '"tests_exposed_to_student": false' in record
    env.step("echo ok")
    env.close()


def test_cleanup_is_idempotent_and_invalid_lifecycle_is_clear(tmp_path):
    runner = FakeRunner(calls=[], responses=[subprocess.CompletedProcess([], 0, "", "")])
    env = make_env(tmp_path, runner)
    with pytest.raises(RuntimeError, match=r"reset\(\) first"):
        env.step("pwd")
    env.close()
    env.reset()
    env.close()
    env.close()
    assert env.active is False


def test_verifier_material_is_hidden_until_verify_and_step_closes_afterward(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test.sh").write_text("#!/bin/bash\necho 0 > /logs/verifier/reward.txt\n", encoding="utf-8")
    runner = FakeRunner(
        calls=[],
        responses=[
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 0, "0\n", ""),
            subprocess.CompletedProcess([], 0, "", ""),
        ],
    )
    env = make_env(tmp_path, runner)
    env.reset()
    env.step("test ! -e /tests/test.sh && test ! -e /logs/verifier/reward.txt")
    assert "-B" not in runner.calls[0][0]
    assert "-B" not in runner.calls[1][0]

    assert env._episode_root is not None
    reward_path = env._episode_root / "logs" / "verifier" / "reward.txt"
    verification = env.verify()
    assert verification.reward == 0.0
    assert all("-B" not in args for args, _ in runner.calls)
    assert reward_path.read_text(encoding="utf-8") == "0\n"
    with pytest.raises(RuntimeError, match=r"forbidden after verify"):
        env.step("pwd")
    env.close()


def test_provenance_bridge_forwards_ordered_text_without_tokenizer_claim(tmp_path):
    runner = FakeRunner(
        calls=[],
        responses=[
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 0, "obs1", ""),
            subprocess.CompletedProcess([], 0, "obs2", ""),
        ],
    )
    env = make_env(tmp_path, runner)
    env.reset()
    env.step("action-1")
    env.step("action-2")
    record = env.build_provenance(
        response_token_ids=[10, 11, 12, 13, 14, 15],
        loss_mask=[0, 1, 1, 0, 1, 0],
        terminal_reward=0.0,
        trajectory_advantage=0.0,
    )
    assert record.turns[0].environment_action_text == "action-1"
    assert record.turns[1].environment_action_text == "action-2"
    assert [turn.observation_text for turn in record.turns] == ["obs1", "obs2"]
    assert record.loss_mask == (0, 1, 1, 0, 1, 0)
