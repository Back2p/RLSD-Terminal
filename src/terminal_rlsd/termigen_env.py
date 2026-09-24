"""Persistent, model-independent TermiGen SIF environment primitive.

The adapter deliberately knows nothing about Ray, SkyRL, CUDA, or tokenizers.
One Apptainer instance owns one episode filesystem.  Each ``step`` launches a
shell command in that same instance, so filesystem mutations survive across
turns while the host-side trace remains ordered and auditable.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import time
from typing import Any, Callable, Mapping, Sequence
import uuid


CommandRunner = Callable[..., subprocess.CompletedProcess[str]]


class OuterLifecycleTimeoutError(RuntimeError):
    """The host-side Apptainer lifecycle watchdog fired."""


class VerifierContractError(RuntimeError):
    """The verifier did not complete with a trustworthy numeric reward."""


def _default_runner(args: Sequence[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
    return subprocess.run(list(args), **kwargs)


def _bounded(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    omitted = len(value) - limit
    return value[:limit] + f"\n...[truncated {omitted} characters]"


def _as_text(value: Any) -> str:
    """Normalize subprocess/test-double stream values to text."""

    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _safe_component(value: str) -> str:
    component = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._")
    return component or "termigen"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _positive_timeout(name: str, value: float | None) -> float | None:
    if value is None:
        return None
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a finite positive number")
    return value


@dataclass(frozen=True)
class StepResult:
    """One ordered command turn and its bounded observation."""

    turn_index: int
    command: str
    stdout: str
    stderr: str
    returncode: int
    timed_out: bool
    observation: str
    started_at: float
    finished_at: float
    duration_s: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "turn_index": self.turn_index,
            "command": self.command,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "returncode": self.returncode,
            "timed_out": self.timed_out,
            "observation": self.observation,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_s": self.duration_s,
        }


@dataclass(frozen=True)
class VerifyResult:
    """Terminal verifier result from the same persistent episode instance."""

    command: str
    stdout: str
    stderr: str
    returncode: int
    timed_out: bool
    reward: float | None
    reward_text: str | None
    reward_path: str
    observation: str
    started_at: float
    finished_at: float
    duration_s: float

    @property
    def runnable(self) -> bool:
        return self.reward is not None

    def to_dict(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "returncode": self.returncode,
            "timed_out": self.timed_out,
            "reward": self.reward,
            "reward_text": self.reward_text,
            "reward_path": self.reward_path,
            "observation": self.observation,
            "runnable": self.runnable,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_s": self.duration_s,
        }


class TermiGenSifEnv:
    """Run one persistent terminal episode inside a project-owned SIF.

    ``reset`` starts a long-lived Apptainer instance without creating verifier
    material. ``step`` uses ``apptainer exec instance://...`` for each command;
    unlike unrelated fresh ``exec --writable-tmpfs`` calls, all commands see
    the same instance overlay. ``verify`` injects the frozen test files only
    at verification time into that same instance, then reads the reward back
    to the host evidence directory. Apptainer instance namespaces do not
    reliably accept new binds on a later ``instance exec``; late injection
    preserves the same isolation contract without silently exposing tests.
    """

    def __init__(
        self,
        *,
        sif_path: str | os.PathLike[str],
        task_id: str,
        tests_path: str | os.PathLike[str],
        runtime_root: str | os.PathLike[str],
        apptainer_path: str | os.PathLike[str],
        source_commit: str,
        sif_sha256: str | None = None,
        max_output_chars: int = 16_000,
        runner: CommandRunner | None = None,
        validate_paths: bool = True,
        agent_timeout_s: float | None = None,
        verifier_timeout_s: float | None = None,
        journal_path: str | os.PathLike[str] | None = None,
        journal_context: Mapping[str, Any] | None = None,
        outer_watchdog_grace_s: float = 30.0,
        instance_binds: Sequence[str] = (),
        instance_environment: Mapping[str, str] | None = None,
    ) -> None:
        self.sif_path = Path(sif_path)
        self.task_id = str(task_id)
        self.tests_path = Path(tests_path)
        self.runtime_root = Path(runtime_root)
        self.apptainer_path = Path(apptainer_path)
        self.source_commit = str(source_commit)
        self.sif_sha256 = sif_sha256
        self.max_output_chars = int(max_output_chars)
        self._runner = runner or _default_runner
        if self.max_output_chars <= 0:
            raise ValueError("max_output_chars must be positive")
        if validate_paths:
            if not self.sif_path.is_file():
                raise FileNotFoundError(f"SIF not found: {self.sif_path}")
            if not self.tests_path.is_dir():
                raise FileNotFoundError(f"tests directory not found: {self.tests_path}")
            if not self.apptainer_path.is_file() or not os.access(self.apptainer_path, os.X_OK):
                raise FileNotFoundError(f"Apptainer binary not executable: {self.apptainer_path}")
        if self.sif_sha256 is None and self.sif_path.is_file():
            self.sif_sha256 = _sha256(self.sif_path)
        self.agent_timeout_s = _positive_timeout("agent_timeout_s", agent_timeout_s)
        self.verifier_timeout_s = _positive_timeout("verifier_timeout_s", verifier_timeout_s)
        self.journal_path = Path(journal_path) if journal_path is not None else None
        self.journal_context = dict(journal_context or {})
        self.outer_watchdog_grace_s = _positive_timeout(
            "outer_watchdog_grace_s", outer_watchdog_grace_s
        )
        assert self.outer_watchdog_grace_s is not None
        self.instance_binds = tuple(str(bind) for bind in instance_binds)
        self.instance_environment = {
            str(key): str(value) for key, value in (instance_environment or {}).items()
        }
        self._instance_name: str | None = None
        self._episode_id: str | None = None
        self._episode_root: Path | None = None
        self._stdio_capture_index = 0
        self._steps: list[StepResult] = []
        self._verification: VerifyResult | None = None
        self._termination_reason: str | None = None

    @property
    def active(self) -> bool:
        return self._instance_name is not None

    @property
    def episode_id(self) -> str | None:
        return self._episode_id

    @property
    def steps(self) -> tuple[StepResult, ...]:
        return tuple(self._steps)

    @property
    def verification(self) -> VerifyResult | None:
        return self._verification

    @property
    def termination_reason(self) -> str | None:
        return self._termination_reason

    @property
    def environment_action_texts(self) -> tuple[str, ...]:
        return tuple(step.command for step in self._steps)

    @property
    def observation_texts(self) -> tuple[str, ...]:
        return tuple(step.observation for step in self._steps)

    def _run(self, args: Sequence[str], timeout_s: float | None = None) -> subprocess.CompletedProcess[str]:
        kwargs: dict[str, Any] = {
            "capture_output": True,
            "text": True,
            "check": False,
        }
        if timeout_s is not None:
            kwargs["timeout"] = timeout_s
        return self._runner(args, **kwargs)

    def _append_event(self, event_type: str, payload: Mapping[str, Any]) -> None:
        if self._episode_root is None:
            return
        path = self._episode_root / "recovery_events.jsonl"
        record = {"event": event_type, "timestamp": time.time(), **dict(payload)}
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def journal_pre_step(
        self,
        *,
        turn_index: int,
        raw_assistant_text: str,
        action_type: str,
        command: str | None,
    ) -> None:
        """Persist a model action before any project-owned command starts."""

        if self.journal_path is None:
            return
        self.journal_path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            **self.journal_context,
            "episode_id": self._episode_id,
            "turn_index": int(turn_index),
            "raw_assistant_text": raw_assistant_text,
            "action_type": action_type,
            "command": command,
            "timestamp": time.time(),
            "tests_exposed_to_student": False,
        }
        with self.journal_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def reset(self) -> str:
        """Start a new clean episode and return its unique episode ID."""

        if self.active:
            raise RuntimeError("episode is active; close() before reset()")
        self.runtime_root.mkdir(parents=True, exist_ok=True)
        episode_id = f"episode_{uuid.uuid4().hex}"
        episode_root = self.runtime_root / "episodes" / episode_id
        logs_root = episode_root / "logs"
        logs_root.mkdir(parents=True, exist_ok=False)
        # The frozen Harbor test script writes its numeric reward here. Keep
        # the directory episode-local, but do not bind it during student
        # interaction. ``verify`` adds the logs bind only for its one exec.
        (logs_root / "verifier").mkdir(parents=True, exist_ok=False)
        instance_name = f"termigen_{_safe_component(self.task_id)}_{uuid.uuid4().hex[:12]}"
        start_command = [
            str(self.apptainer_path),
            "instance",
            "start",
            # The frozen Endless verifier wrapper may install a small runtime
            # dependency (curl/uv) during verification.  Start the instance
            # with the same project-owned root-mapped fakeroot mode used for
            # SIF materialization so that package installation is possible
            # without sudo or any system-level configuration change.  Do not
            # repeat --fakeroot on instance exec: Apptainer cannot re-enter a
            # live fakeroot instance that way, while plain exec still retains
            # the instance's root-mapped uid.
            "--ignore-subuid",
            "--fakeroot",
            "--cleanenv",
            "--containall",
            "--writable-tmpfs",
        ]
        for bind in self.instance_binds:
            start_command.extend(["--bind", bind])
        start_command.extend([
            str(self.sif_path),
            instance_name,
            "/bin/sh",
            "-c",
            "while :; do sleep 3600; done",
        ])
        try:
            result = self._run(start_command)
        except Exception:
            self._safe_remove_episode_root(episode_root)
            raise
        if result.returncode != 0:
            self._safe_remove_episode_root(episode_root)
            details = _bounded((result.stdout or "") + (result.stderr or ""), self.max_output_chars)
            raise RuntimeError(f"failed to start Apptainer instance ({result.returncode}): {details}")
        self._instance_name = instance_name
        self._episode_id = episode_id
        self._episode_root = episode_root
        self._stdio_capture_index = 0
        self._steps = []
        self._verification = None
        self._termination_reason = None
        return episode_id

    def _require_active(self) -> str:
        if not self.active:
            raise RuntimeError("episode is not active; call reset() first")
        assert self._instance_name is not None
        return self._instance_name

    def _execute_in_instance(
        self,
        command: str,
        *,
        inner_timeout_s: float | None = None,
        outer_timeout_s: float | None = None,
    ) -> tuple[subprocess.CompletedProcess[str], bool, float, float]:
        instance_name = self._require_active()
        started_at = time.time()
        try:
            exec_command = [
                str(self.apptainer_path),
                "exec",
                "--cleanenv",
                "--containall",
            ]
            task_shell_command = f"/bin/bash -lc {shlex.quote(command)}"
            if inner_timeout_s is not None:
                seconds = f"{inner_timeout_s:.3f}".rstrip("0").rstrip(".")
                task_shell_command = (
                    f"timeout --signal=TERM --kill-after=5s {seconds} "
                    f"{task_shell_command}"
                )
            effective_command = self._wrap_task_stdio_capture(task_shell_command)
            exec_command.extend(
                [
                    f"instance://{instance_name}",
                    "/bin/bash",
                    "-lc",
                    effective_command,
                ]
            )
            result = self._run_exec_with_regular_capture(
                exec_command,
                timeout_s=outer_timeout_s,
            )
            timed_out = bool(
                inner_timeout_s is not None
                and result.returncode == 124
                and "[TERMINAL_RLSD_COMMAND_TIMEOUT]" in (result.stderr or "")
            )
        except subprocess.TimeoutExpired as exc:
            self._append_event(
                "outer_lifecycle_timeout",
                {
                    "command": command,
                    "inner_timeout_s": inner_timeout_s,
                    "outer_timeout_s": outer_timeout_s,
                },
            )
            try:
                self._force_close_owned_instance()
            except Exception as force_error:
                raise OuterLifecycleTimeoutError(
                    f"outer Apptainer watchdog fired and force cleanup failed: {force_error}"
                ) from force_error
            raise OuterLifecycleTimeoutError(
                f"outer Apptainer watchdog fired for command: {command!r}"
            ) from exc
        finished_at = time.time()
        return result, timed_out, started_at, finished_at

    @staticmethod
    def _wrap_task_stdio_capture(task_shell_command: str) -> str:
        """Spool task output inside the instance before relaying it to Apptainer.

        Apptainer's ``instance exec`` has its own stream-forwarding pipes even
        when the host redirects its descriptors to regular files. A background
        *compound* shell list can retain those container-side pipes although
        the foreground task shell has returned. Redirect the complete timed
        task shell (not just its final simple command) to private, episode-local
        temporary files, then relay those files after the timed shell exits.
        This leaves the student's command bytes and process tree unchanged; it
        only changes the adapter-owned stdio boundary.
        """

        return (
            "umask 077; "
            "capture_dir=$(mktemp -d /tmp/terminal-rlsd-stdio.XXXXXX) || exit 125; "
            'stdout_file="$capture_dir/stdout"; '
            'stderr_file="$capture_dir/stderr"; '
            f'{task_shell_command} >"$stdout_file" 2>"$stderr_file"; '
            "rc=$?; "
            "if [ \"$rc\" -eq 124 ]; then "
            "printf '%s\\n' '[TERMINAL_RLSD_COMMAND_TIMEOUT]' >>\"$stderr_file\"; "
            "fi; "
            'if [ -r "$stdout_file" ]; then cat "$stdout_file"; fi; '
            'if [ -r "$stderr_file" ]; then cat "$stderr_file" >&2; fi; '
            'rm -f "$stdout_file" "$stderr_file"; '
            'rmdir "$capture_dir"; '
            'exit "$rc"'
        )

    def _run_exec_with_regular_capture(
        self,
        args: Sequence[str],
        *,
        timeout_s: float | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Run one instance exec without exposing a host pipe to descendants.

        ``subprocess.run(capture_output=True)`` is unsafe for terminal-agent
        commands that intentionally start a background process: the child
        inherits the pipe and the host waits for EOF even after the foreground
        shell has returned.  Redirecting the host-side descriptors to
        episode-local regular files keeps the exact command and its process
        group unchanged while making command completion independent of
        descendant pipe ownership.

        The files are deliberately host-side evidence files, not container
        mounts.  Therefore this plumbing does not expose verifier material to
        the student instance.  Test doubles that return stdout/stderr instead
        of writing redirected descriptors remain supported as a compatibility
        fallback for the model-free adapter tests.
        """

        if self._episode_root is None:
            raise RuntimeError("episode root is not available for command capture")
        capture_root = self._episode_root / "command_stdio"
        capture_root.mkdir(parents=True, exist_ok=True)
        command_index = self._stdio_capture_index
        self._stdio_capture_index += 1
        stdout_path = capture_root / f"command_{command_index:04d}.stdout"
        stderr_path = capture_root / f"command_{command_index:04d}.stderr"
        kwargs: dict[str, Any] = {
            "stdout": None,
            "stderr": None,
            "text": True,
            "check": False,
        }
        if timeout_s is not None:
            kwargs["timeout"] = timeout_s

        try:
            with stdout_path.open("w+b") as stdout_handle, stderr_path.open("w+b") as stderr_handle:
                kwargs["stdout"] = stdout_handle
                kwargs["stderr"] = stderr_handle
                result = self._runner(args, **kwargs)
                stdout_handle.flush()
                stderr_handle.flush()
        except subprocess.TimeoutExpired:
            # Preserve the existing fail-closed outer watchdog path.  The
            # caller owns event recording and instance teardown.
            raise

        def read_capture(path: Path) -> str:
            try:
                return path.read_text(encoding="utf-8", errors="replace")
            except FileNotFoundError:
                return ""

        captured_stdout = read_capture(stdout_path)
        captured_stderr = read_capture(stderr_path)
        # A fake runner may return strings rather than honoring stdout/stderr
        # file descriptors.  Real subprocess.run returns None for redirected
        # streams, so this fallback cannot duplicate real output.
        if not captured_stdout:
            captured_stdout = _as_text(getattr(result, "stdout", None))
        if not captured_stderr:
            captured_stderr = _as_text(getattr(result, "stderr", None))
        return subprocess.CompletedProcess(
            list(args),
            int(result.returncode),
            captured_stdout,
            captured_stderr,
        )

    def _with_instance_environment(self, command: str) -> str:
        if not self.instance_environment:
            return command
        assignments = " ".join(
            f"{shlex.quote(key)}={shlex.quote(value)}"
            for key, value in sorted(self.instance_environment.items())
        )
        # ``-l`` would let /etc/profile replace the project-owned PATH before
        # the frozen verifier executes its dependency wrapper.  A non-login
        # shell preserves the explicit per-episode environment while leaving
        # the verifier script itself byte-for-byte unchanged.
        return f"/usr/bin/env {assignments} /bin/bash -c {shlex.quote(command)}"

    def _stage_verifier_material(self, timeout_s: float | None = None) -> None:
        """Copy tests into the live instance only immediately before verify.

        The DEV and formal isolation contract requires that ``/tests`` and
        ``/logs`` do not exist during student interaction.  Apptainer 1.5.x
        does not reliably apply new binds to an already-started instance, so
        the verifier inputs are transferred into the instance overlay at the
        verifier boundary instead.  Test files are encoded as base64 in
        bounded shell commands; no model or student action participates.
        """

        files = sorted(path for path in self.tests_path.rglob("*") if path.is_file())
        if not files:
            raise FileNotFoundError(f"no verifier files found under {self.tests_path}")
        reset_command = "rm -rf /tests /logs && mkdir -p /tests /logs/verifier"
        result, timed_out, _, _ = self._execute_in_instance(
            reset_command,
            inner_timeout_s=timeout_s,
            outer_timeout_s=self._outer_timeout(timeout_s),
        )
        if timed_out or result.returncode != 0:
            raise RuntimeError("failed to create late verifier staging directories")
        for path in files:
            relative = path.relative_to(self.tests_path)
            target = Path("/tests") / relative
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            command = (
                f"mkdir -p {shlex.quote(str(target.parent))} && "
                f"printf %s {shlex.quote(encoded)} | base64 -d > {shlex.quote(str(target))}"
            )
            result, timed_out, _, _ = self._execute_in_instance(
                command,
                inner_timeout_s=timeout_s,
                outer_timeout_s=self._outer_timeout(timeout_s),
            )
            if timed_out or result.returncode != 0:
                raise RuntimeError(f"failed to stage verifier file: {relative}")

    def step(self, command: str, timeout_s: float | None = None) -> StepResult:
        """Execute one shell command in the persistent episode instance."""

        self._require_active()
        if self._verification is not None:
            raise RuntimeError("step() is forbidden after verify()")
        if not isinstance(command, str) or not command.strip():
            raise ValueError("command must be a non-empty string")
        if timeout_s is not None and timeout_s <= 0:
            raise ValueError("timeout_s must be positive")
        effective_timeout = _positive_timeout(
            "command timeout", timeout_s if timeout_s is not None else self.agent_timeout_s
        )
        result, timed_out, started_at, finished_at = self._execute_in_instance(
            command,
            inner_timeout_s=effective_timeout,
            outer_timeout_s=self._outer_timeout(effective_timeout),
        )
        stdout = _bounded(result.stdout or "", self.max_output_chars)
        stderr = _bounded(result.stderr or "", self.max_output_chars)
        observation_parts = []
        if stdout:
            observation_parts.append(stdout)
        if stderr:
            observation_parts.append(f"[stderr]\n{stderr}")
        observation = _bounded("\n".join(observation_parts), self.max_output_chars)
        step = StepResult(
            turn_index=len(self._steps),
            command=command,
            stdout=stdout,
            stderr=stderr,
            returncode=int(result.returncode),
            timed_out=timed_out,
            observation=observation,
            started_at=started_at,
            finished_at=finished_at,
            duration_s=finished_at - started_at,
        )
        self._steps.append(step)
        return step

    def verify(self, timeout_s: float | None = None) -> VerifyResult:
        """Run the frozen verifier without stopping or resetting the instance."""

        self._require_active()
        if self._verification is not None:
            raise RuntimeError("verify() may only be called once per episode")
        assert self._episode_root is not None
        effective_timeout = _positive_timeout(
            "verifier timeout", timeout_s if timeout_s is not None else self.verifier_timeout_s
        )
        self._stage_verifier_material(effective_timeout)
        result, timed_out, started_at, finished_at = self._execute_in_instance(
            self._with_instance_environment("/bin/bash /tests/test.sh"),
            inner_timeout_s=effective_timeout,
            outer_timeout_s=self._outer_timeout(effective_timeout),
        )
        if timed_out:
            raise VerifierContractError("verifier command timed out")
        stdout = _bounded(result.stdout or "", self.max_output_chars)
        stderr = _bounded(result.stderr or "", self.max_output_chars)
        observation_parts = []
        if stdout:
            observation_parts.append(stdout)
        if stderr:
            observation_parts.append(f"[stderr]\n{stderr}")
        reward_path = self._episode_root / "logs" / "verifier" / "reward.txt"  # type: ignore[operator]
        reward_text: str | None = None
        reward: float | None = None
        reward_read, reward_timed_out, _, _ = self._execute_in_instance(
            "cat /logs/verifier/reward.txt",
            inner_timeout_s=effective_timeout,
            outer_timeout_s=self._outer_timeout(effective_timeout),
        )
        if not reward_timed_out and reward_read.returncode == 0:
            reward_text = (reward_read.stdout or "").strip()
            try:
                reward = float(reward_text)
            except ValueError:
                reward = None
            if reward_text:
                reward_path.parent.mkdir(parents=True, exist_ok=True)
                reward_path.write_text(reward_text + "\n", encoding="utf-8")
        if reward_timed_out or reward_read.returncode != 0 or reward is None:
            self._append_event(
                "verifier_contract_failure",
                {
                    "command_returncode": int(result.returncode),
                    "reward_read_returncode": int(reward_read.returncode),
                    "reward_timed_out": reward_timed_out,
                    "reward_text": reward_text,
                },
            )
            raise VerifierContractError(
                "verifier did not produce a readable finite numeric reward"
            )
        verification = VerifyResult(
            command="/bin/bash /tests/test.sh",
            stdout=stdout,
            stderr=stderr,
            returncode=int(result.returncode),
            timed_out=timed_out,
            reward=reward,
            reward_text=reward_text,
            reward_path=str(reward_path),
            observation=_bounded("\n".join(observation_parts), self.max_output_chars),
            started_at=started_at,
            finished_at=finished_at,
            duration_s=finished_at - started_at,
        )
        self._verification = verification
        self._termination_reason = "verifier_complete"
        return verification

    def provenance_fields(self) -> dict[str, Any]:
        """Expose text-only fields expected by the existing provenance layer."""

        if self._episode_id is None:
            raise RuntimeError("episode has not been reset")
        reward = None if self._verification is None else self._verification.reward
        return {
            "task_id": self.task_id,
            "rollout_id": self._episode_id,
            "group_id": self._episode_id,
            "seed": None,
            "condition": "termigen_sif",
            "terminal_reward": reward,
            "termination_reason": self._termination_reason,
            "environment_action_texts": self.environment_action_texts,
            "observation_texts": self.observation_texts,
            "turn_count": len(self._steps),
            "source_commit": self.source_commit,
            "sif_sha256": self.sif_sha256,
        }

    def build_provenance(
        self,
        *,
        response_token_ids: Sequence[int],
        loss_mask: Sequence[int],
        trajectory_advantage: float,
        terminal_reward: float | None = None,
        condition: str = "termigen_sif",
        seed: int | None = None,
        group_id: str | None = None,
    ) -> Any:
        """Bridge the text trace into ``build_trajectory_provenance``.

        Token IDs and ``loss_mask`` are intentionally supplied by the future
        rollout layer.  This helper does not tokenize text or claim tokenizer
        alignment; it only forwards the ordered environment fields.
        """

        from .provenance import build_trajectory_provenance

        fields = self.provenance_fields()
        reward = terminal_reward if terminal_reward is not None else fields["terminal_reward"]
        if reward is None:
            raise RuntimeError("terminal verifier reward is not available")
        return build_trajectory_provenance(
            task_id=fields["task_id"],
            rollout_id=fields["rollout_id"],
            group_id=group_id or fields["group_id"],
            seed=seed,
            condition=condition,
            terminal_reward=float(reward),
            trajectory_advantage=float(trajectory_advantage),
            response_token_ids=response_token_ids,
            loss_mask=loss_mask,
            termination_reason=fields["termination_reason"] or "unknown",
            action_texts=fields["environment_action_texts"],
            environment_action_texts=fields["environment_action_texts"],
            observation_texts=fields["observation_texts"],
        )

    def close(self) -> None:
        """Stop the instance once; repeated calls are safe."""

        if not self.active:
            return
        assert self._instance_name is not None
        instance_name = self._instance_name
        graceful_error: Exception | None = None
        try:
            result = self._run(
                [str(self.apptainer_path), "instance", "stop", instance_name],
                timeout_s=30,
            )
            if result.returncode != 0:
                details = _bounded((result.stdout or "") + (result.stderr or ""), self.max_output_chars)
                graceful_error = RuntimeError(
                    f"failed to stop Apptainer instance ({result.returncode}): {details}"
                )
        except Exception as exc:
            graceful_error = exc
        if graceful_error is not None:
            self._force_close_owned_instance()
        self._instance_name = None

    def _outer_timeout(self, inner_timeout_s: float | None) -> float | None:
        if inner_timeout_s is None:
            return None
        assert self.outer_watchdog_grace_s is not None
        return inner_timeout_s + self.outer_watchdog_grace_s

    def _force_close_owned_instance(self) -> None:
        """Force-stop and verify only this adapter-owned instance."""

        instance_name = self._instance_name
        if instance_name is None:
            return
        try:
            result = self._run(
                [str(self.apptainer_path), "instance", "stop", "--force", instance_name],
                timeout_s=30,
            )
            if result.returncode != 0:
                details = _bounded((result.stdout or "") + (result.stderr or ""), self.max_output_chars)
                raise RuntimeError(f"force stop failed for owned instance: {details}")
            listed = self._run(
                [str(self.apptainer_path), "instance", "list"],
                timeout_s=30,
            )
            output = (listed.stdout or "") + "\n" + (listed.stderr or "")
            if any(instance_name == token for line in output.splitlines() for token in line.split()):
                raise RuntimeError(f"owned Apptainer instance remains after force stop: {instance_name}")
        finally:
            self._instance_name = None

    def _safe_remove_episode_root(self, episode_root: Path) -> None:
        # A failed start has no live instance and only its project-owned empty
        # episode directory is removed. Successful episodes retain logs.
        try:
            if episode_root.exists():
                for child in sorted(episode_root.rglob("*"), reverse=True):
                    if child.is_file() or child.is_symlink():
                        child.unlink()
                    elif child.is_dir():
                        child.rmdir()
                episode_root.rmdir()
        except OSError:
            pass

    def __enter__(self) -> "TermiGenSifEnv":
        self.reset()
        return self

    def __exit__(self, exc_type: Any, exc_value: Any, traceback: Any) -> None:
        self.close()


__all__ = ["StepResult", "TermiGenSifEnv", "VerifyResult"]
