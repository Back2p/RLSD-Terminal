#!/usr/bin/env python3
"""Model-free, real-Apptainer reproducer for Formal v2.3 rank99 lifecycle.

This diagnostic intentionally uses the frozen rank99 SIF and the same
TermiGenSifEnv implementation as Batch-1. The subprocess runner applies a
short diagnostic-only cap to instance exec calls, so a background service
cannot remain exposed for the production 330-second outer timeout. The exact
student command bytes and the adapter's 300-second inner timeout remain
unchanged. All created instances are closed by exact instance name.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any


CASES = [
    ("A_exact_sudo_repo_api", "sudo python3 /home/user/repo_api.py &> /dev/null &", "repo_api"),
    ("B_no_sudo_repo_api", "python3 /home/user/repo_api.py &> /dev/null &", "repo_api"),
    ("C_sudo_sleep", "sudo sleep 300 &> /dev/null &", "sleep"),
    ("D_plain_sleep", "sleep 300 &> /dev/null &", "sleep"),
    (
        "E_loopback_http_server",
        "python3 -m http.server 18765 --bind 127.0.0.1 &> /dev/null &",
        "http",
    ),
    # The failure event's actual timed-out command differed from the original
    # model action: the agent retried without sudo and prefixed a cd/AND-list.
    # Keep this exact event command as a separately named reproduction case.
    (
        "F_exact_logged_failed_shell_command",
        "cd /home/user && python3 /home/user/repo_api.py &> /dev/null &",
        "repo_api",
    ),
    (
        "G_cd_and_background_sleep_control",
        "cd /home/user && sleep 300 &> /dev/null &",
        "sleep",
    ),
    (
        "H_background_stdout_stderr_writer",
        "python3 -c 'import sys,time; print(\"writer-lifecycle-probe\",flush=True); "
        "print(\"writer-stderr-probe\",file=sys.stderr,flush=True); time.sleep(3)' &",
        "writer",
    ),
    (
        "I_foreground_stdout_stderr_and_nonzero_exit",
        "printf 'foreground-out'; printf 'foreground-err' >&2; exit 7",
        "alive",
    ),
    ("J_genuine_foreground_timeout", "sleep 300", "alive"),
    (
        "K_verifier_material_isolation",
        "test ! -e /tests && test ! -e /logs && printf verifier-material-isolated",
        "verifier",
    ),
]


def _decode(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _write_text(path: Path, value: Any) -> None:
    path.write_text(_decode(value), encoding="utf-8")


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _capture_instance_list(apptainer: str) -> dict[str, Any]:
    try:
        result = subprocess.run(
            [apptainer, "instance", "list"],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        return {
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    except Exception as exc:  # diagnostic evidence, not test harness failure
        return {"exception": f"{type(exc).__name__}: {exc}"}


def _host_process_snapshot(instance_name: str) -> str:
    result = subprocess.run(
        ["ps", "-eo", "pid=,ppid=,pgid=,stat=,args="],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    lines = [line for line in result.stdout.splitlines() if instance_name in line]
    return "\n".join(lines)


def _inside_process_snapshot(apptainer: str, instance_name: str) -> dict[str, Any]:
    command = [
        apptainer,
        "exec",
        "--cleanenv",
        "--containall",
        f"instance://{instance_name}",
        "/bin/bash",
        "-lc",
        "ps -eo pid,ppid,pgid,stat,args",
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=3,
        )
        return {
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    except Exception as exc:
        return {"exception": f"{type(exc).__name__}: {exc}"}


def _follow_up(kind: str, apptainer: str, instance_name: str) -> dict[str, Any]:
    if kind == "repo_api":
        command = (
            "python3 -c 'import urllib.request; "
            "r=urllib.request.urlopen(\"http://127.0.0.1:9123/api/v1/artifacts\", timeout=2); "
            "print(r.status); print(r.read().decode())'"
        )
    elif kind == "sleep":
        command = "ps -eo pid,ppid,pgid,stat,args | grep '[s]leep 300'"
    elif kind == "writer":
        command = "ps -eo pid,ppid,pgid,stat,args | grep '[w]riter-lifecycle-probe'"
    elif kind == "alive":
        command = "printf next-turn-ok"
    else:
        command = (
            "python3 -c 'import urllib.request; "
            "r=urllib.request.urlopen(\"http://127.0.0.1:18765/\", timeout=2); "
            "print(r.status); print(r.read(160).decode(errors=\"replace\"))'"
        )
    argv = [
        apptainer,
        "exec",
        "--cleanenv",
        "--containall",
        f"instance://{instance_name}",
        "/bin/bash",
        "-lc",
        command,
    ]
    try:
        result = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        return {
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    except Exception as exc:
        return {"exception": f"{type(exc).__name__}: {exc}"}


def _run_case(
    *,
    case_id: str,
    command: str,
    follow_kind: str,
    args: argparse.Namespace,
    adapter_class: type,
    output_root: Path,
) -> dict[str, Any]:
    case_root = output_root / case_id
    calls_root = case_root / "subprocess_capture"
    runtime_root = case_root / "runtime"
    calls_root.mkdir(parents=True, exist_ok=False)
    runtime_root.mkdir(parents=True, exist_ok=False)

    tests_path = Path(args.tests_path)
    verifier_fixture_sha256: str | None = None
    if follow_kind == "verifier":
        tests_path = case_root / "verifier_fixture"
        tests_path.mkdir(parents=True, exist_ok=False)
        verifier_file = tests_path / "test.sh"
        verifier_file.write_text(
            "#!/bin/bash\nprintf '0\\n' > /logs/verifier/reward.txt\n",
            encoding="utf-8",
        )
        verifier_fixture_sha256 = _file_sha256(verifier_file)

    call_records: list[dict[str, Any]] = []
    call_lock = threading.Lock()

    def recorded_runner(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        call_index = len(call_records) + 1
        record: dict[str, Any] = {
            "call_index": call_index,
            "argv": [str(item) for item in argv],
            "configured_timeout_sec": kwargs.get("timeout"),
        }
        # Safety cap applies only to the host's instance exec wait. In
        # particular, the exact rank99 command still contains inner timeout
        # 300 and the same outer-timeout arithmetic; only this harness's
        # wait is bounded to avoid prolonged service exposure.
        is_instance_exec = (
            len(argv) > 1
            and str(argv[1]) == "exec"
            and any(str(item).startswith("instance://") for item in argv)
        )
        if is_instance_exec and kwargs.get("timeout") is not None:
            kwargs["timeout"] = min(float(kwargs["timeout"]), args.exec_safety_cap_sec)
        record["effective_diagnostic_timeout_sec"] = kwargs.get("timeout")
        record["diagnostic_cap_applied"] = (
            is_instance_exec
            and record["effective_diagnostic_timeout_sec"]
            != record["configured_timeout_sec"]
        )
        record["started_at_epoch"] = time.time()
        try:
            result = subprocess.run(argv, **kwargs)
            record.update(
                {
                    "finished_at_epoch": time.time(),
                    "returncode": result.returncode,
                    "stdout_path": str(calls_root / f"call_{call_index:02d}.stdout.txt"),
                    "stderr_path": str(calls_root / f"call_{call_index:02d}.stderr.txt"),
                }
            )
            _write_text(calls_root / f"call_{call_index:02d}.stdout.txt", result.stdout)
            _write_text(calls_root / f"call_{call_index:02d}.stderr.txt", result.stderr)
            with call_lock:
                call_records.append(record)
            return result
        except subprocess.TimeoutExpired as exc:
            record.update(
                {
                    "finished_at_epoch": time.time(),
                    "exception": "TimeoutExpired",
                    "stdout_path": str(calls_root / f"call_{call_index:02d}.stdout.txt"),
                    "stderr_path": str(calls_root / f"call_{call_index:02d}.stderr.txt"),
                }
            )
            _write_text(calls_root / f"call_{call_index:02d}.stdout.txt", exc.stdout)
            _write_text(calls_root / f"call_{call_index:02d}.stderr.txt", exc.stderr)
            with call_lock:
                call_records.append(record)
            raise

    result: dict[str, Any] = {
        "case_id": case_id,
        "command_bytes_utf8": command.encode("utf-8").hex(),
        "command_text": command,
        "agent_timeout_sec": 300,
        "step_timeout_sec": 2 if case_id == "J_genuine_foreground_timeout" else 300,
        "adapter_outer_grace_sec": 30,
        "verifier_fixture_sha256": verifier_fixture_sha256,
        "diagnostic_exec_safety_cap_sec": args.exec_safety_cap_sec,
        "runtime_root": str(runtime_root),
        "instance_list_before": _capture_instance_list(args.apptainer),
        "started_at_epoch": time.time(),
    }
    env = adapter_class(
        sif_path=args.sif,
        task_id=args.task_id,
        tests_path=tests_path,
        runtime_root=runtime_root,
        apptainer_path=args.apptainer,
        source_commit=args.source_commit,
        sif_sha256=args.sif_sha256,
        agent_timeout_s=300,
        verifier_timeout_s=300,
        outer_watchdog_grace_s=30,
        runner=recorded_runner,
        validate_paths=True,
    )
    step_result: dict[str, Any]
    try:
        result["episode_id"] = env.reset()
        instance_name = env._instance_name
        result["instance_name"] = instance_name
        if not instance_name:
            raise RuntimeError("adapter did not expose its owned instance name")

        pool = ThreadPoolExecutor(max_workers=1)
        step_timeout_s = 2 if case_id == "J_genuine_foreground_timeout" else 300
        future = pool.submit(env.step, command, step_timeout_s)
        host_snapshots: list[dict[str, Any]] = []
        inner_snapshot: dict[str, Any] | None = None
        milestones = (0.25, 1.0, 3.0, 8.0, args.exec_safety_cap_sec - 0.5)
        seen: set[float] = set()
        step_started = time.monotonic()
        while not future.done():
            elapsed = time.monotonic() - step_started
            for milestone in milestones:
                if milestone not in seen and elapsed >= milestone:
                    seen.add(milestone)
                    host_snapshots.append(
                        {
                            "elapsed_sec": round(elapsed, 3),
                            "processes": _host_process_snapshot(instance_name),
                        }
                    )
            if inner_snapshot is None and elapsed >= 1.0:
                inner_snapshot = _inside_process_snapshot(args.apptainer, instance_name)
            if elapsed > args.exec_safety_cap_sec + 20:
                # Last-resort cleanup is still scoped to the unique instance
                # created by this case; never select by user, command, or PID.
                env._force_close_owned_instance()
                break
            time.sleep(0.05)
        step_finished = time.monotonic()
        result["step_wall_seconds"] = round(step_finished - step_started, 3)
        result["host_process_snapshots"] = host_snapshots
        result["inside_process_snapshot"] = inner_snapshot
        try:
            outcome = future.result(timeout=1)
            step_result = {
                "status": "RETURNED",
                "returncode": outcome.returncode,
                "timed_out": outcome.timed_out,
                "stdout": outcome.stdout,
                "stderr": outcome.stderr,
                "observation": outcome.observation,
            }
        except Exception as exc:
            cause = exc.__cause__
            step_result = {
                "status": "RAISED",
                "exception": f"{type(exc).__name__}: {exc}",
                "cause_type": type(cause).__name__ if cause else None,
                "cause_stdout": _decode(getattr(cause, "stdout", None)) if cause else "",
                "cause_stderr": _decode(getattr(cause, "stderr", None)) if cause else "",
            }
        result["step"] = step_result

        if step_result.get("status") == "RETURNED" and follow_kind == "verifier":
            try:
                verification = env.verify(timeout_s=30)
                result["verification"] = {
                    "status": "RETURNED",
                    "returncode": verification.returncode,
                    "timed_out": verification.timed_out,
                    "reward": verification.reward,
                    "reward_text": verification.reward_text,
                    "stdout": verification.stdout,
                    "stderr": verification.stderr,
                }
            except Exception as exc:
                result["verification"] = {
                    "status": "RAISED",
                    "exception": f"{type(exc).__name__}: {exc}",
                }
        if step_result.get("status") == "RETURNED" and follow_kind in {"repo_api", "sleep", "http", "writer", "alive"}:
            result["next_turn_check"] = _follow_up(follow_kind, args.apptainer, instance_name)
        elif step_result.get("status") == "RETURNED" and follow_kind == "verifier":
            result["next_turn_check"] = {"not_run": "verifier finalized the episode"}
        else:
            result["next_turn_check"] = {"not_run": "initial step did not return normally"}

        result["instance_list_before_close"] = _capture_instance_list(args.apptainer)
        result["host_processes_before_close"] = _host_process_snapshot(instance_name)
        try:
            env.close()
            result["adapter_close"] = "returned"
        except Exception as exc:
            result["adapter_close"] = f"{type(exc).__name__}: {exc}"
        result["instance_list_after_close"] = _capture_instance_list(args.apptainer)
        result["host_processes_after_close"] = _host_process_snapshot(instance_name)
    finally:
        if env.active:
            try:
                env.close()
            except Exception as exc:
                result["finally_close_error"] = f"{type(exc).__name__}: {exc}"
        result["finished_at_epoch"] = time.time()
        result["duration_sec"] = round(result["finished_at_epoch"] - result["started_at_epoch"], 3)
        result["subprocess_calls"] = call_records
        (case_root / "case_result.json").write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        if "pool" in locals():
            pool.shutdown(wait=True, cancel_futures=False)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime-code-root", required=True)
    parser.add_argument("--sif", required=True)
    parser.add_argument("--task-id", default="task_000000_f624c286")
    parser.add_argument("--tests-path", required=True)
    parser.add_argument("--apptainer", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--sif-sha256", required=True)
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--exec-safety-cap-sec", type=float, default=15.0)
    args = parser.parse_args()

    output_root = Path(args.output_root)
    output_root.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(Path(args.runtime_code_root) / "src"))
    from terminal_rlsd.termigen_env import TermiGenSifEnv

    all_results: list[dict[str, Any]] = []
    for case_id, command, follow_kind in CASES:
        all_results.append(
            _run_case(
                case_id=case_id,
                command=command,
                follow_kind=follow_kind,
                args=args,
                adapter_class=TermiGenSifEnv,
                output_root=output_root,
            )
        )
    summary = {
        "schema_version": "formal_v23_rank99_lifecycle_reproducer_v1",
        "model_calls": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "sif_path": args.sif,
        "sif_sha256": args.sif_sha256,
        "apptainer": args.apptainer,
        "runtime_code_root": args.runtime_code_root,
        "exec_safety_cap_sec": args.exec_safety_cap_sec,
        "cases": all_results,
    }
    (output_root / "reproducer_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "status": "MODEL_FREE_REPRODUCER_COMPLETE",
        "cases": [
            {
                "case_id": case["case_id"],
                "step_status": case.get("step", {}).get("status"),
                "step_exception": case.get("step", {}).get("exception"),
                "wall_sec": case.get("step_wall_seconds"),
                "next_turn_check": case.get("next_turn_check"),
                "instance_after_close": case.get("instance_list_after_close"),
            }
            for case in all_results
        ],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
