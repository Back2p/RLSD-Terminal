"""CPU-only smoke for the real pinned Task86 environment parser call site.

Run in the frozen Task86 Python 3.12.14 environment with its pinned
PYTHONPATH. The adapter is a local in-process stub; no SIF, model, GPU, or
container is started.
"""

from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path

import terminal_rlsd.termigen_skyrl_env as frozen_env_module
from task90_action_parser import install_task90_parser
from test_task90_action_parser import TRAIN_DERIVED_RESPONSE, EXPECTED_RECOVERED_COMMAND


EXPECTED_ENV_REALPATH = Path(
    "/mnt/data/ywj/formal_v23_shared_runtime_repair_20260921/"
    "repo/src/terminal_rlsd/termigen_skyrl_env.py"
)
EXPECTED_ENV_SHA256 = "416ff8d7d1c72aeac8a856c4024c22533889a0ff845bfd3ef7890a52ff47d7ce"


class _Result:
    observation = "stub observation"
    returncode = 0
    timed_out = False


class _FakeAdapter:
    def __init__(self) -> None:
        self.commands: list[str] = []
        self.agent_timeout_s = None
        self.verifier_timeout_s = None

    def reset(self) -> None:
        pass

    def step(self, command: str, timeout_s: int | None = None) -> _Result:
        self.commands.append(command)
        return _Result()

    def close(self) -> None:
        pass


class Task90RuntimeInjectionTests(unittest.TestCase):
    def test_frozen_module_identity_and_real_step_uses_injected_parser(self) -> None:
        actual_path = Path(frozen_env_module.__file__).resolve()
        self.assertEqual(actual_path, EXPECTED_ENV_REALPATH)
        self.assertEqual(hashlib.sha256(actual_path.read_bytes()).hexdigest(), EXPECTED_ENV_SHA256)
        self.assertTrue(sys.version_info[:2] == (3, 12))

        fake = _FakeAdapter()
        original = install_task90_parser(frozen_env_module)
        info = {
            "task_id": "task90_cpu_fixture",
            "task_instruction": "CPU parser wiring fixture",
            "sif_path": "/unused/not-opened.sif",
            "tests_path": "/unused/not-opened-tests",
            "runtime_root": "/unused/not-opened-runtime",
            "apptainer_path": "/unused/not-opened-apptainer",
            "source_commit": "cpu-fixture-only",
        }
        env = frozen_env_module.TermiGenSkyRLEnv(
            extras={"extra_info": info, "max_turns": 3},
            adapter_factory=lambda **_kwargs: fake,
        )
        out = env.step(TRAIN_DERIVED_RESPONSE)
        self.assertEqual(fake.commands, [EXPECTED_RECOVERED_COMMAND])
        self.assertEqual(out["postprocessed_action"], EXPECTED_RECOVERED_COMMAND)

        legal = "<think>fixture</think><command>mkdir -p /tmp/unchanged</command>"
        self.assertEqual(
            frozen_env_module.extract_terminal_action(legal), original(legal)
        )


if __name__ == "__main__":
    unittest.main()
