"""Project-owned SkyRL text environment wrapper for TermiGen SIF episodes.

The wrapper intentionally leaves pinned SkyRL unchanged. Its parser mirrors
the frozen Endless terminal contract from ``generator/sample_solutions.py``:
one ``<command>...</command>`` or one ``<action>done</action>`` per turn.
Verifier material is never mentioned in the prompt and is only reached by
``TermiGenSifEnv.verify`` at the terminal boundary.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from skyrl_gym.envs.base_text_env import BaseTextEnv, BaseTextEnvStepOutput
except ImportError:  # pragma: no cover - lightweight local import fallback
    BaseTextEnvStepOutput = Dict[str, Any]  # type: ignore[misc,assignment]

    class BaseTextEnv:  # type: ignore[no-redef]
        def __init__(self) -> None:
            self.turns = 0


from .termigen_env import TermiGenSifEnv


ENDLESS_PARSER_SOURCE = "generator/sample_solutions.py::_extract_action"
ENDLESS_SYSTEM_MESSAGE = """You are a highly capable Linux terminal agent operating strictly via a single-shell-command interface.
Goal: Complete the user's task.

Detailed Instructions:
- Output exactly one of the following per turn after you think in the <think> </think> tags:
  1) <command>THE_SINGLE_SHELL_COMMAND</command>
  XOR (XOR means you can only respond with one of the two)
  2) <action>done</action>
- Don't use interactive commands and confirmations; use non-interactive flags.
- Prefer simple, robust CLI tools; write files explicitly when needed.
- If you believe the task is solved, emit <action>done</action>.
- You should run commands interactively to see the output and then write the command. Don't just pipe the commands.
- Only your first command in command tags will be executed. So don't respond with multiple commands.
- Verify your solution once you are done. Eg: you can use cat to see the input and the output.
- Do not just write long bash scripts. Write the commands that you would write in a terminal.
- Only respond with one of <command>...</command> or <action>done</action> after you think in the <think> </think> tags.
- Plan and simulate your actions in <think> </think> tags before you respond with <command>...</command>.
""".strip()

DONE_RE = re.compile(r"<action>\s*done\s*</action>", flags=re.IGNORECASE)
COMMAND_RE = re.compile(r"<command>\s*(.*?)\s*</command>", flags=re.IGNORECASE | re.DOTALL)


def extract_terminal_action(response: str) -> Dict[str, Optional[str]]:
    """Use the pinned Endless parser behavior, including last-command choice."""

    if DONE_RE.search(response):
        return {"type": "done", "command": None}
    matches = COMMAND_RE.findall(response)
    if matches:
        command = matches[-1].strip()
        if command.lower() == "done":
            return {"type": "done", "command": None}
        return {"type": "command", "command": command}
    return {"type": "invalid", "command": None}


class TermiGenSkyRLEnv(BaseTextEnv):
    """Map one TermiGen episode to the pinned SkyRL text-environment API."""

    PARSER_SOURCE = ENDLESS_PARSER_SOURCE
    INVALID_MESSAGE = (
        "Could not parse a single <command>...</command> or <action>done</action>. "
        "Please respond with exactly one of those."
    )

    def __init__(
        self,
        env_config: Dict[str, Any] | None = None,
        extras: Dict[str, Any] | None = None,
        *,
        adapter_factory: Callable[..., TermiGenSifEnv] | None = None,
    ) -> None:
        super().__init__()
        del env_config
        extras = extras or {}
        info = dict(extras.get("extra_info", {}))
        self.task_id = str(info["task_id"])
        self.task_instruction = str(info.get("task_instruction", "")).strip()
        if not self.task_instruction and info.get("instruction_path"):
            self.task_instruction = Path(info["instruction_path"]).read_text(encoding="utf-8").strip()
        if not self.task_instruction:
            raise ValueError("TermiGen SkyRL wrapper requires frozen task_instruction")
        self.max_turns = int(extras.get("max_turns", info.get("max_turns", 4)))
        self._adapter_factory = adapter_factory or TermiGenSifEnv
        capture_root = info.get("task150_capture_root")
        capture_identity = info.get("task150_capture_identity")
        if (capture_root is None) != (capture_identity is None):
            raise ValueError("Task150 capture root and identity must be supplied together")
        self._receipt_capture = None
        if capture_root is not None:
            try:
                from handoff.task150.runtime.task150_producer_capture import Task150ProducerCapture
            except ModuleNotFoundError:
                # Runtime workers may start with only the project source package
                # on sys.path; opt-in capture resolves the repository root once.
                import sys
                repo_root = Path(__file__).resolve().parents[2]
                if str(repo_root) not in sys.path:
                    sys.path.insert(0, str(repo_root))
                from handoff.task150.runtime.task150_producer_capture import Task150ProducerCapture
            self._receipt_capture = Task150ProducerCapture.open(Path(capture_root), capture_identity)
        self._adapter_kwargs = {
            "sif_path": info["sif_path"],
            "task_id": self.task_id,
            "tests_path": info["tests_path"],
            "runtime_root": info["runtime_root"],
            "apptainer_path": info["apptainer_path"],
            "source_commit": info["source_commit"],
            "sif_sha256": info.get("sif_sha256"),
            "agent_timeout_s": info.get("agent_timeout_sec"),
            "verifier_timeout_s": info.get("verifier_timeout_sec"),
            "journal_path": info.get("journal_path"),
            "instance_binds": tuple(str(value) for value in info.get("instance_binds", ())),
            "instance_environment": {
                str(key): str(value)
                for key, value in (info.get("instance_environment") or {}).items()
            },
            "journal_context": {
                "screen_rank": info.get("screen_rank"),
                "rollout_slot": info.get("rollout_slot"),
                "effective_seed": info.get("effective_seed"),
                "task_id": self.task_id,
            },
        }
        self.adapter: TermiGenSifEnv | None = None
        self.turn_records: list[dict[str, Any]] = []
        self._done = False
        self._verification_called = False

    def init(self, prompt: List[Dict[str, str]]) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
        """Return the supplied system prompt plus exactly one frozen user task."""

        history = [dict(message) for message in prompt]
        if not history or history[-1].get("role") != "user" or history[-1].get("content") != self.task_instruction:
            history.append({"role": "user", "content": self.task_instruction})
        return history, {"task_id": self.task_id, "parser_source": self.PARSER_SOURCE}

    def _ensure_adapter(self) -> TermiGenSifEnv:
        if self.adapter is None:
            self.adapter = self._adapter_factory(**self._adapter_kwargs)
            episode_id = self.adapter.reset()
            if self._receipt_capture is not None:
                self._receipt_capture.record_episode(
                    getattr(self.adapter, "episode_id", None) or episode_id
                )
        return self.adapter

    @staticmethod
    def _observation(content: str) -> list[dict[str, str]]:
        return [{"role": "user", "content": content}]

    def _finish(self) -> tuple[float, str]:
        if self._verification_called:
            raise RuntimeError("TermiGen verifier may only run once")
        adapter = self._ensure_adapter()
        try:
            verifier_timeout = getattr(adapter, "verifier_timeout_s", None)
            verification = adapter.verify(timeout_s=verifier_timeout)
            if self._receipt_capture is not None:
                self._receipt_capture.record_verifier(verification)
        except Exception:
            self._verification_called = True
            self._done = True
            try:
                adapter.close()
            finally:
                raise
        self._verification_called = True
        self._done = True
        if verification.reward is None:
            try:
                adapter.close()
            finally:
                raise RuntimeError(f"TermiGen verifier did not produce numeric reward: {verification.to_dict()}")
        return float(verification.reward), verification.observation

    def step(self, model_output: str) -> BaseTextEnvStepOutput:
        if self._done:
            raise RuntimeError("step() is forbidden after terminal verification")
        if not isinstance(model_output, str):
            raise TypeError("model_output must be text")
        action = extract_terminal_action(model_output)
        turn_index = len(self.turn_records)
        self.turns = turn_index + 1

        if action["type"] == "done":
            reward, observation = self._finish()
            self.turn_records.append(
                {
                    "turn_index": turn_index,
                    "raw_assistant_text": model_output,
                    "postprocessed_action": None,
                    "observation": observation,
                    "returncode": None,
                    "terminal": True,
                }
            )
            self.close()
            return {
                "observations": self._observation(observation or "Verifier completed."),
                "reward": reward,
                "done": True,
                "metadata": {"parser": self.PARSER_SOURCE, "terminal_verifier": True, "returncode": None},
                "postprocessed_action": None,
            }

        if action["type"] != "command":
            observation = self.INVALID_MESSAGE
            self.turn_records.append(
                {
                    "turn_index": turn_index,
                    "raw_assistant_text": model_output,
                    "postprocessed_action": None,
                    "observation": observation,
                    "returncode": None,
                    "terminal": False,
                }
            )
            if len(self.turn_records) >= self.max_turns:
                reward, final_observation = self._finish()
                self.close()
                return {
                    "observations": self._observation(final_observation or observation),
                    "reward": reward,
                    "done": True,
                    "metadata": {
                        "parser": self.PARSER_SOURCE,
                        "terminal_verifier": True,
                        "invalid_action": True,
                        "returncode": None,
                    },
                    "postprocessed_action": None,
                }
            return {
                "observations": self._observation(observation),
                "reward": 0.0,
                "done": False,
                "metadata": {"parser": self.PARSER_SOURCE, "invalid_action": True, "returncode": None},
                "postprocessed_action": None,
            }

        command = action["command"] or ""
        adapter = self._ensure_adapter()
        if hasattr(adapter, "journal_pre_step"):
            adapter.journal_pre_step(
                turn_index=turn_index,
                raw_assistant_text=model_output,
                action_type="command",
                command=command,
            )
        agent_timeout = getattr(adapter, "agent_timeout_s", None)
        result = adapter.step(command, timeout_s=agent_timeout)
        observation = result.observation or "(no output)"
        stdout = str(getattr(result, "stdout", "") or "")
        stderr = str(getattr(result, "stderr", "") or "")
        timed_out = bool(getattr(result, "timed_out", False))
        if self._receipt_capture is not None:
            self._receipt_capture.record_tool_result(
                f"action_{turn_index}", command=command, stdout=stdout, stderr=stderr,
                returncode=int(result.returncode), timed_out=timed_out,
                observation=observation,
            )
        self.turn_records.append(
            {
                "turn_index": turn_index,
                "raw_assistant_text": model_output,
                "postprocessed_action": command,
                "stdout": stdout,
                "stderr": stderr,
                "observation": observation,
                "returncode": result.returncode,
                "timed_out": timed_out,
                "terminal": False,
            }
        )
        if len(self.turn_records) >= self.max_turns:
            reward, final_observation = self._finish()
            self.close()
            return {
                "observations": self._observation(final_observation or observation),
                "reward": reward,
                "done": True,
                "metadata": {"parser": self.PARSER_SOURCE, "terminal_verifier": True, "returncode": result.returncode},
                "postprocessed_action": command,
            }
        return {
            "observations": self._observation(observation),
            "reward": 0.0,
            "done": False,
            "metadata": {"parser": self.PARSER_SOURCE, "terminal_verifier": False, "returncode": result.returncode},
            "postprocessed_action": command,
        }

    def finalize(self) -> tuple[float, str]:
        """Run the isolated verifier at a fixed runtime terminal boundary.

        SkyRL's pinned generator can hit its frozen input cap immediately
        after a valid student turn. This boundary records a length stop and
        verifies the already-completed episode without fabricating an extra
        assistant action or changing the response token sequence.
        """

        if self._done:
            raise RuntimeError("TermiGen episode is already terminal")
        result = self._finish()
        self.close()
        return result

    def close(self) -> None:
        if self.adapter is not None and self.adapter.active:
            self.adapter.close()


__all__ = [
    "ENDLESS_PARSER_SOURCE",
    "ENDLESS_SYSTEM_MESSAGE",
    "TermiGenSkyRLEnv",
    "extract_terminal_action",
]
