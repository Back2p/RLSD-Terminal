from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import shlex
import signal
import socket
import subprocess
import time

from terminal_rlsd import TermiGenSifEnv


@dataclass
class LocalApptainerRunner:
    """Small local process model for adapter stdio/lifecycle regression tests.

    It models the only behavior needed here: ``instance exec`` runs a shell
    in a new process group, Apptainer forwards its own stdout/stderr pipes, and
    ``instance stop`` tears down that group. The adapter still owns host-side
    stdout/stderr capture, so a background shell retaining Apptainer's pipe
    exercises the nested capture boundary as well as the host regular files.
    """

    active_instance: str | None = None
    process_groups: list[int] = field(default_factory=list)
    processes: list[subprocess.Popen] = field(default_factory=list)
    calls: list[tuple[list[str], dict]] = field(default_factory=list)

    def __call__(self, args, **kwargs):
        args = list(args)
        self.calls.append((args, kwargs))
        if len(args) >= 3 and args[1:3] == ["instance", "start"]:
            self.active_instance = args[-4]
            return subprocess.CompletedProcess(args, 0, "", "")
        if len(args) >= 3 and args[1:3] == ["instance", "list"]:
            listing = "" if self.active_instance is None else f"{self.active_instance}\n"
            return subprocess.CompletedProcess(args, 0, listing, "")
        if len(args) >= 3 and args[1:3] == ["instance", "stop"]:
            for process_group in list(self.process_groups):
                try:
                    os.killpg(process_group, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            for process in self.processes:
                try:
                    process.wait(timeout=0.2)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait()
                except ProcessLookupError:
                    pass
            self.process_groups.clear()
            self.processes.clear()
            self.active_instance = None
            return subprocess.CompletedProcess(args, 0, "", "")
        if len(args) >= 2 and args[1] == "exec":
            command = args[-1]
            # The macOS test host does not ship GNU ``timeout``. Model its
            # normal exec path in a shell function and return 124 for the one
            # explicit timeout-marker test below.
            timeout_stub = r"""
timeout() {
  while [ "$#" -gt 0 ] && [[ "$1" == --* ]]; do shift; done
  [ "$#" -gt 0 ] && shift
  if [[ "$*" == *"sleep 1"* ]]; then return 124; fi
  "$@"
}
"""
            process = subprocess.Popen(
                ["/bin/bash", "-c", timeout_stub + "\n" + command],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=False,
                start_new_session=True,
            )
            process_group = os.getpgid(process.pid)
            self.process_groups.append(process_group)
            self.processes.append(process)
            try:
                stdout, stderr = process.communicate(timeout=kwargs.get("timeout"))
            except subprocess.TimeoutExpired:
                # Match Apptainer's pipe-forwarder: the foreground process may
                # have exited while a background compound-list child still
                # owns the stream. The adapter's instance teardown owns cleanup.
                raise
            if kwargs.get("stdout") is not None:
                kwargs["stdout"].write(stdout)
            if kwargs.get("stderr") is not None:
                kwargs["stderr"].write(stderr)
            return subprocess.CompletedProcess(args, process.returncode, None, None)
        return subprocess.CompletedProcess(args, 0, "", "")


def make_env(
    tmp_path: Path,
    runner: LocalApptainerRunner,
    *,
    agent_timeout_s: float | None = None,
    outer_watchdog_grace_s: float = 30.0,
):
    return TermiGenSifEnv(
        sif_path=tmp_path / "task.sif",
        task_id="stdio smoke",
        tests_path=tmp_path / "tests",
        runtime_root=tmp_path / "runtime",
        apptainer_path=tmp_path / "apptainer",
        source_commit="source-commit",
        sif_sha256="sif-sha",
        runner=runner,
        validate_paths=False,
        agent_timeout_s=agent_timeout_s,
        outer_watchdog_grace_s=outer_watchdog_grace_s,
    )


def free_tcp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_foreground_stdio_and_return_code_are_unchanged(tmp_path):
    runner = LocalApptainerRunner()
    env = make_env(tmp_path, runner)
    env.reset()
    result = env.step("printf out; printf err >&2; exit 7")
    assert result.stdout == "out"
    assert result.stderr == "err"
    assert result.returncode == 7
    assert result.timed_out is False
    env.close()


def test_background_http_server_returns_and_survives_next_turn(tmp_path):
    runner = LocalApptainerRunner()
    env = make_env(tmp_path, runner)
    served = tmp_path / "served"
    served.mkdir()
    (served / "marker.txt").write_text("stdio-ok\n", encoding="utf-8")
    port = free_tcp_port()
    command = f"python3 -m http.server {port} --directory {shlex.quote(str(served))} &"

    env.reset()
    started = time.monotonic()
    try:
        first = env.step(command)
        elapsed = time.monotonic() - started
        assert elapsed < 3.0
        assert first.command == command
        assert first.returncode == 0
        assert env.active
        exec_calls = [call for call in runner.calls if call[0][1] == "exec"]
        effective_command = exec_calls[0][0][-1]
        quoted_action = f"/bin/bash -lc {shlex.quote(command)}"
        assert quoted_action in effective_command
        assert f'{quoted_action} >"$stdout_file" 2>"$stderr_file"' in effective_command
        assert "capture_output" not in exec_calls[0][1]
        assert exec_calls[0][1]["stdout"] is not None
        assert exec_calls[0][1]["stderr"] is not None

        probe_code = (
            "import time, urllib.request\n"
            f"u='http://127.0.0.1:{port}/marker.txt'\n"
            "last=None\n"
            "for _ in range(30):\n"
            "    try:\n"
            "        print(urllib.request.urlopen(u, timeout=0.2).read().decode(), end='')\n"
            "        break\n"
            "    except Exception as exc:\n"
            "        last=exc\n"
            "        time.sleep(0.05)\n"
            "else:\n"
            "    raise last\n"
        )
        second = env.step("python3 -c " + shlex.quote(probe_code))
        assert second.returncode == 0
        assert "stdio-ok" in second.stdout
    finally:
        env.close()

    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.1)
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                break
        time.sleep(0.05)
    else:
        raise AssertionError("background HTTP server survived adapter teardown")
    assert runner.process_groups == []


def test_background_writer_does_not_hold_host_capture(tmp_path):
    runner = LocalApptainerRunner()
    env = make_env(tmp_path, runner)
    command = (
        "python3 -c "
        + shlex.quote(
            "import sys,time; "
            "[ (print('stdout-line', flush=True), "
            "print('stderr-line', file=sys.stderr, flush=True), time.sleep(0.01)) "
            "for _ in range(1000) ]"
        )
        + " &"
    )
    env.reset()
    started = time.monotonic()
    result = env.step(command)
    assert time.monotonic() - started < 3.0
    assert result.returncode == 0
    assert env.active
    env.close()
    assert runner.process_groups == []


def test_background_compound_and_list_does_not_hold_apptainer_pipe(tmp_path):
    runner = LocalApptainerRunner()
    env = make_env(
        tmp_path,
        runner,
        agent_timeout_s=0.05,
        outer_watchdog_grace_s=0.3,
    )
    command = "cd /tmp && sleep 300 &> /dev/null &"
    env.reset()
    started = time.monotonic()
    try:
        result = env.step(command)
        assert time.monotonic() - started < 2.0
        assert result.command == command
        assert result.returncode == 0
        assert env.active
        exec_calls = [call for call in runner.calls if call[0][1] == "exec"]
        effective_command = exec_calls[0][0][-1]
        quoted_action = f"/bin/bash -lc {shlex.quote(command)}"
        assert quoted_action in effective_command
        assert f'{quoted_action} >"$stdout_file" 2>"$stderr_file"' in effective_command
        alive = env.step("printf alive")
        assert alive.returncode == 0
        assert alive.stdout == "alive"
    finally:
        env.close()
    assert runner.process_groups == []


def test_inner_timeout_marker_and_episode_survive_stdio_repair(tmp_path):
    runner = LocalApptainerRunner()
    env = make_env(tmp_path, runner, agent_timeout_s=0.05)
    env.reset()
    timed = env.step("sleep 1")
    assert timed.timed_out is True
    assert timed.returncode == 124
    assert "TERMINAL_RLSD_COMMAND_TIMEOUT" in timed.stderr
    effective_command = next(call[0][-1] for call in runner.calls if call[0][1] == "exec")
    marker_append = ">>\"$stderr_file\""
    stderr_relay = 'cat "$stderr_file" >&2'
    assert marker_append in effective_command
    assert effective_command.index(marker_append) < effective_command.index(stderr_relay)
    alive = env.step("printf alive")
    assert alive.returncode == 0
    assert alive.stdout == "alive"
    env.close()
