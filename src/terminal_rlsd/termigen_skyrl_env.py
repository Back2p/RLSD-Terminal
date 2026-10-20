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
from .interaction_recorder import (
    EpisodeIdentity,
    InteractionEvidenceRecorder,
    InteractionRecorderContractError,
    sha256_json,
)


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
        self._interaction_evidence_config = extras.get("interaction_evidence")
        self._interaction_recorder: InteractionEvidenceRecorder | None = None
        self._interaction_trajectory_id: str | None = None
        if self._interaction_evidence_config is not None:
            if not isinstance(self._interaction_evidence_config, dict):
                raise InteractionRecorderContractError("interaction_evidence must be an object")
            directory = self._interaction_evidence_config.get("directory")
            identity = self._interaction_evidence_config.get("identity")
            if not isinstance(directory, str) or not directory.strip():
                raise InteractionRecorderContractError(
                    "interaction_evidence.directory must be a non-empty path"
                )
            if not isinstance(identity, dict):
                raise InteractionRecorderContractError("interaction_evidence.identity must be an object")
            if str(identity.get("task_id", "")) != str(info.get("task_id", "")):
                raise InteractionRecorderContractError(
                    "interaction evidence task_id must match the environment task_id"
                )
        self.task_id = str(info["task_id"])
        self.task_instruction = str(info.get("task_instruction", "")).strip()
        if not self.task_instruction and info.get("instruction_path"):
            self.task_instruction = Path(info["instruction_path"]).read_text(encoding="utf-8").strip()
        if not self.task_instruction:
            raise ValueError("TermiGen SkyRL wrapper requires frozen task_instruction")
        self.max_turns = int(extras.get("max_turns", info.get("max_turns", 4)))
        self._adapter_factory = adapter_factory or TermiGenSifEnv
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

    def bind_interaction_identity(self, trajectory_id: str) -> None:
        """Bind the generator's trajectory ID before its first model request.

        This method is a no-op unless the explicit Task104 evidence config is
        supplied.  When enabled, receipt creation is exclusive and durable;
        failure propagates before the generator can call the model.
        """

        if self._interaction_evidence_config is None:
            return
        if self._interaction_recorder is not None:
            raise InteractionRecorderContractError("interaction identity is already bound")
        identity = EpisodeIdentity.from_mapping(
            self._interaction_evidence_config["identity"], str(trajectory_id)
        )
        if identity.task_id != self.task_id:
            raise InteractionRecorderContractError("bound task_id differs from environment task_id")
        path = Path(self._interaction_evidence_config["directory"]) / f"episode_{trajectory_id}.jsonl"
        self._interaction_recorder = InteractionEvidenceRecorder(path, identity)
        self._interaction_trajectory_id = str(trajectory_id)

    def record_model_input(self, *, turn_index: int, input_kind: str, model_input: Any) -> None:
        """Persist the exact prompt/ID payload immediately before inference."""

        recorder = self._require_interaction_recorder()
        if recorder is not None:
            self._persist_evidence(
                recorder.record_model_input,
                turn_index=turn_index,
                input_kind=input_kind,
                model_input=model_input,
            )

    def record_generator_feedback(self, *, turn_index: int, observation: Any) -> None:
        """Persist the exact ``new_obs`` value consumed by SkyRL generator code."""

        recorder = self._require_interaction_recorder()
        if recorder is not None:
            self._persist_evidence(
                recorder.record_generator_feedback,
                turn_index=turn_index,
                observation=observation,
            )

    def record_generator_episode_end(
        self,
        *,
        trajectory_id: str,
        stop_reason: str,
        reward: Any,
        response_ids: List[int],
        loss_mask: List[int],
        prompt_ids: List[int],
    ) -> None:
        """Record completion only after SkyRL has built its return values."""

        recorder = self._require_interaction_recorder()
        if recorder is not None:
            if str(trajectory_id) != self._interaction_trajectory_id:
                raise InteractionRecorderContractError("generator end trajectory ID mismatch")
            # Normalize tokenizer outputs to JSON-native integers without
            # changing their values.  A conversion failure must not create a
            # completion marker.
            response_values = [int(token) for token in response_ids]
            mask_values = [int(value) for value in loss_mask]
            prompt_values = [int(token) for token in prompt_ids]
            generation_result = {
                "response_ids_count": len(response_values),
                "response_ids_sha256": sha256_json(response_values),
                "loss_mask_count": len(mask_values),
                "loss_mask_sha256": sha256_json(mask_values),
                "prompt_ids_count": len(prompt_values),
                "prompt_ids_sha256": sha256_json(prompt_values),
            }
            self._persist_evidence(
                recorder.record_episode_end,
                termination_reason=stop_reason,
                reward=reward,
                environment_done=self._done,
                generation_result=generation_result,
            )

    def record_generator_episode_abort(
        self, *, trajectory_id: str, stage: str, error_type: str
    ) -> None:
        """Persist a known generator exception as incomplete, never successful."""

        recorder = self._require_interaction_recorder()
        if recorder is not None:
            if str(trajectory_id) != self._interaction_trajectory_id:
                raise InteractionRecorderContractError("generator abort trajectory ID mismatch")
            self._persist_evidence(
                recorder.record_episode_abort,
                stage=stage,
                error_type=error_type,
            )

    def _persist_evidence(self, writer: Callable[..., Any], **kwargs: Any) -> Any:
        """Stop this owned environment if evidence persistence fails."""

        try:
            return writer(**kwargs)
        except Exception as evidence_error:
            try:
                self.close()
            except Exception as cleanup_error:  # preserve the evidence failure
                if hasattr(evidence_error, "add_note"):
                    evidence_error.add_note(f"environment cleanup also failed: {cleanup_error}")
            raise

    def _require_interaction_recorder(self) -> InteractionEvidenceRecorder | None:
        if self._interaction_evidence_config is None:
            return None
        if self._interaction_recorder is None:
            raise InteractionRecorderContractError(
                "generator must bind trajectory identity before model or tool interaction"
            )
        return self._interaction_recorder

    def _record_action(self, turn_index: int, raw_text: str, action: Dict[str, Optional[str]]) -> None:
        recorder = self._require_interaction_recorder()
        if recorder is not None:
            self._persist_evidence(
                recorder.record_action,
                turn_index=turn_index,
                raw_action=raw_text,
                parser_result={
                    "status": "AVAILABLE",
                    "parser_source": self.PARSER_SOURCE,
                    "action_type": action["type"],
                    "command": action["command"],
                },
            )

    def _record_tool_feedback(
        self,
        *,
        turn_index: int,
        observation: List[Dict[str, str]],
        command: Any = None,
        stdout: Any = None,
        stderr: Any = None,
        returncode: Any = None,
        timed_out: Any = None,
        tool_status: str = "NOT_APPLICABLE",
    ) -> None:
        recorder = self._require_interaction_recorder()
        if recorder is not None:
            self._persist_evidence(
                recorder.record_tool_feedback,
                turn_index=turn_index,
                stdout=stdout,
                stderr=stderr,
                returncode=returncode,
                timed_out=timed_out,
                next_observation=observation,
                command=command,
                cwd=None,
                tool_status=tool_status,
            )

    def init(self, prompt: List[Dict[str, str]]) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
        """Return the supplied system prompt plus exactly one frozen user task."""

        # In evidence mode, an unpatched generator must fail before its first
        # inference request rather than discover the missing hook after a tool
        # action has already run.
        self._require_interaction_recorder()
        history = [dict(message) for message in prompt]
        if not history or history[-1].get("role") != "user" or history[-1].get("content") != self.task_instruction:
            history.append({"role": "user", "content": self.task_instruction})
        return history, {"task_id": self.task_id, "parser_source": self.PARSER_SOURCE}

    def _ensure_adapter(self) -> TermiGenSifEnv:
        if self.adapter is None:
            self.adapter = self._adapter_factory(**self._adapter_kwargs)
            self.adapter.reset()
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
        except Exception as exc:
            self._verification_called = True
            self._done = True
            try:
                recorder = self._require_interaction_recorder()
                if recorder is not None:
                    recorder.record_verifier_error(
                        error_type=type(exc).__name__,
                        message=str(exc),
                        evidence_origin=getattr(adapter, "evidence_origin", "environment_adapter"),
                    )
            finally:
                try:
                    adapter.close()
                finally:
                    raise
        self._verification_called = True
        self._done = True
        try:
            recorder = self._require_interaction_recorder()
            if recorder is not None:
                verification_fields = verification.to_dict() if hasattr(verification, "to_dict") else {
                    "reward": getattr(verification, "reward", None),
                    "observation": getattr(verification, "observation", None),
                }
                recorder.record_verifier_result(
                    result=verification_fields,
                    evidence_origin=getattr(adapter, "evidence_origin", "environment_adapter"),
                    status="COMPLETED" if verification.reward is not None else "INCOMPLETE",
                )
        except Exception:
            self.close()
            raise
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
        self._require_interaction_recorder()
        action = extract_terminal_action(model_output)
        turn_index = len(self.turn_records)
        self.turns = turn_index + 1
        self._record_action(turn_index, model_output, action)

        if action["type"] == "done":
            reward, observation = self._finish()
            observation_payload = self._observation(observation or "Verifier completed.")
            self.turn_records.append(
                {
                    "turn_index": turn_index,
                    "raw_assistant_text": model_output,
                    "postprocessed_action": None,
                    "observation": observation,
                    "parser_result": action,
                    "stdout": None,
                    "stderr": None,
                    "returncode": None,
                    "terminal": True,
                }
            )
            self._record_tool_feedback(
                turn_index=turn_index,
                observation=observation_payload,
                tool_status="NOT_APPLICABLE",
            )
            self.close()
            return {
                "observations": observation_payload,
                "reward": reward,
                "done": True,
                "metadata": {"parser": self.PARSER_SOURCE, "terminal_verifier": True, "returncode": None},
                "postprocessed_action": None,
            }

        if action["type"] != "command":
            observation = self.INVALID_MESSAGE
            observation_payload = self._observation(observation)
            self.turn_records.append(
                {
                    "turn_index": turn_index,
                    "raw_assistant_text": model_output,
                    "postprocessed_action": None,
                    "observation": observation,
                    "parser_result": action,
                    "stdout": None,
                    "stderr": None,
                    "returncode": None,
                    "terminal": False,
                }
            )
            if len(self.turn_records) >= self.max_turns:
                reward, final_observation = self._finish()
                observation_payload = self._observation(final_observation or observation)
                self._record_tool_feedback(
                    turn_index=turn_index,
                    observation=observation_payload,
                    tool_status="NOT_APPLICABLE",
                )
                self.close()
                return {
                    "observations": observation_payload,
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
            self._record_tool_feedback(
                turn_index=turn_index,
                observation=observation_payload,
                tool_status="NOT_APPLICABLE",
            )
            return {
                "observations": observation_payload,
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
        self.turn_records.append(
            {
                "turn_index": turn_index,
                "raw_assistant_text": model_output,
                "postprocessed_action": command,
                "observation": observation,
                "parser_result": action,
                "stdout": getattr(result, "stdout", None),
                "stderr": getattr(result, "stderr", None),
                "returncode": result.returncode,
                "timed_out": bool(getattr(result, "timed_out", False)),
                "terminal": False,
            }
        )
        if len(self.turn_records) >= self.max_turns:
            reward, final_observation = self._finish()
            observation_payload = self._observation(final_observation or observation)
            self._record_tool_feedback(
                turn_index=turn_index,
                observation=observation_payload,
                command=command,
                stdout=getattr(result, "stdout", None),
                stderr=getattr(result, "stderr", None),
                returncode=result.returncode,
                timed_out=bool(getattr(result, "timed_out", False)),
                tool_status="EXECUTED",
            )
            self.close()
            return {
                "observations": observation_payload,
                "reward": reward,
                "done": True,
                "metadata": {"parser": self.PARSER_SOURCE, "terminal_verifier": True, "returncode": result.returncode},
                "postprocessed_action": command,
            }
        observation_payload = self._observation(observation)
        self._record_tool_feedback(
            turn_index=turn_index,
            observation=observation_payload,
            command=command,
            stdout=getattr(result, "stdout", None),
            stderr=getattr(result, "stderr", None),
            returncode=result.returncode,
            timed_out=bool(getattr(result, "timed_out", False)),
            tool_status="EXECUTED",
        )
        return {
            "observations": observation_payload,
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
