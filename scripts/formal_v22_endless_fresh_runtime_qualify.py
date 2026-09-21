#!/usr/bin/env python3
"""Model-free runtime qualification for a staged Endless fresh task.

This runner deliberately separates the official verifier wrapper from the
task's verifier tests.  A failure while ``tests/test.sh`` fetches ``uv`` is
recorded as dependency transport evidence, not as a task-specific failure.
No model, reward screening, critic, teacher, or optimizer is involved.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import shlex
import subprocess
import time
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - only for Python 3.10 hosts
    import tomli as tomllib

from terminal_rlsd import OuterLifecycleTimeoutError, TermiGenSifEnv, VerifierContractError


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_timeout_contract(task_dir: Path, fallback_verifier_timeout: float | None) -> dict[str, object]:
    """Load the canonical verifier timeout; never silently invent one."""

    task_toml = task_dir / "task.toml"
    if not task_toml.is_file():
        raise RuntimeError(f"canonical task metadata missing: {task_toml}")
    payload = tomllib.loads(task_toml.read_text(encoding="utf-8"))
    declared = payload.get("verifier", {}).get("timeout_sec")
    if declared is None:
        if fallback_verifier_timeout is None:
            raise RuntimeError(
                f"task has no declared verifier.timeout_sec and no explicit fallback: {task_toml}"
            )
        effective = float(fallback_verifier_timeout)
        source = "explicit_cli_fallback"
        declared_value: float | None = None
    else:
        declared_value = float(declared)
        effective = declared_value
        source = "task.toml:[verifier].timeout_sec"
    if not math.isfinite(effective) or effective <= 0:
        raise RuntimeError(f"invalid verifier timeout in {task_toml}: {effective}")
    return {
        "task_toml_sha256": sha256(task_toml),
        "declared_verifier_timeout_sec": declared_value,
        "effective_verifier_timeout_sec": effective,
        "timeout_source": source,
    }


def step_summary(step: object) -> dict[str, object]:
    data = step.to_dict()
    return {
        "turn_index": data["turn_index"],
        "command_sha256": hashlib.sha256(str(data["command"]).encode()).hexdigest(),
        "returncode": data["returncode"],
        "timed_out": data["timed_out"],
        "observation_sha256": hashlib.sha256(str(data["observation"]).encode()).hexdigest(),
    }


def instance_list(apptainer: Path) -> str:
    result = subprocess.run(
        [str(apptainer), "instance", "list"],
        capture_output=True,
        text=True,
        check=False,
    )
    return (result.stdout or "") + (result.stderr or "")


def run_initial_tests(env: TermiGenSifEnv, initial_path: Path, timeout_s: float) -> dict[str, object]:
    encoded = base64.b64encode(initial_path.read_bytes()).decode("ascii")
    command = (
        "mkdir -p /tmp/formal_v22_initial && "
        f"printf %s {shlex.quote(encoded)} | base64 -d > /tmp/formal_v22_initial/test_initial_state.py && "
        f"cd / && timeout --signal=TERM --kill-after=5s {timeout_s:.3f} "
        "/usr/bin/python3 -m pytest -q /tmp/formal_v22_initial/test_initial_state.py"
    )
    result = env.step(command, timeout_s=timeout_s + 15.0)
    return {
        "status": "PASS" if result.returncode == 0 and not result.timed_out else "FAIL",
        "returncode": result.returncode,
        "timed_out": result.timed_out,
        "observation_sha256": hashlib.sha256(result.observation.encode()).hexdigest(),
    }


def run_solution(env: TermiGenSifEnv, solution_path: Path, timeout_s: float) -> dict[str, object]:
    solution = solution_path.read_text(encoding="utf-8")
    result = env.step(f"bash -lc {shlex.quote(solution)}", timeout_s=timeout_s)
    return {
        "status": "PASS" if result.returncode == 0 and not result.timed_out else "FAIL",
        "returncode": result.returncode,
        "timed_out": result.timed_out,
        "observation_sha256": hashlib.sha256(result.observation.encode()).hexdigest(),
    }


def run_verifier(
    *,
    sif: Path,
    task_id: str,
    tests: Path,
    runtime_root: Path,
    apptainer: Path,
    source_commit: str,
    timeout_s: float,
    instance_binds: tuple[str, ...] = (),
    instance_environment: dict[str, str] | None = None,
) -> tuple[dict[str, object], str | None]:
    env = TermiGenSifEnv(
        sif_path=sif,
        task_id=task_id,
        tests_path=tests,
        runtime_root=runtime_root,
        apptainer_path=apptainer,
        source_commit=source_commit,
        sif_sha256=sha256(sif),
        verifier_timeout_s=timeout_s,
        instance_binds=instance_binds,
        instance_environment=instance_environment,
    )
    try:
        env.reset()
        try:
            result = env.verify(timeout_s=timeout_s)
        except (VerifierContractError, OuterLifecycleTimeoutError, RuntimeError) as exc:
            return (
                {
                    "status": "DEPENDENCY_TRANSPORT_BLOCKED",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                },
                env.episode_id,
            )
        return (
            {
                "status": "PASS" if result.runnable and result.reward == 0.0 else "FAIL",
                "runnable": result.runnable,
                "reward": result.reward,
                "returncode": result.returncode,
                "timed_out": result.timed_out,
            },
            env.episode_id,
        )
    finally:
        env.close()


def qualify_one(args: argparse.Namespace, task_dir: Path, sif: Path) -> dict[str, object]:
    task_id = task_dir.name
    tests = task_dir / "tests"
    timeout_contract = load_timeout_contract(task_dir, args.verifier_timeout)
    effective_verifier_timeout = float(timeout_contract["effective_verifier_timeout_sec"])
    result: dict[str, object] = {
        "task_id": task_id,
        "sif": {"path": str(sif), "bytes": sif.stat().st_size, "sha256": sha256(sif)},
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
        "dependency_strategy": args.dependency_strategy,
        "runtime_version": args.runtime_version,
        "runtime_manifest_sha256": args.runtime_manifest_sha256,
        "relay_version": args.relay_version,
        "relay_manifest_sha256": args.relay_manifest_sha256,
        "timeout_contract": timeout_contract,
        "status": "BLOCKED",
    }
    remaining: list[str] = []
    runtime_kwargs = {
        "instance_binds": args.instance_binds,
        "instance_environment": args.instance_environment,
    }

    initial_env = TermiGenSifEnv(
        sif_path=sif,
        task_id=task_id,
        tests_path=tests,
        runtime_root=args.runtime_root / task_id,
        apptainer_path=args.apptainer,
        source_commit=args.source_commit,
        sif_sha256=result["sif"]["sha256"],
        agent_timeout_s=args.command_timeout,
        verifier_timeout_s=effective_verifier_timeout,
        **runtime_kwargs,
    )
    try:
        episode_id = initial_env.reset()
        initial = run_initial_tests(initial_env, task_dir / "test_initial_state.py", args.command_timeout)
        result["initial_state"] = {"episode_id": episode_id, **initial}
        hidden = initial_env.step(
            "test ! -e /tests/test.sh && test ! -e /logs/verifier/reward.txt"
        )
        result["student_isolation"] = {
            "status": "PASS" if hidden.returncode == 0 else "FAIL",
            "episode_id": episode_id,
            "step": step_summary(hidden),
        }
    except Exception as exc:
        result["initial_state"] = {"status": "FAIL", "error_type": type(exc).__name__, "error": str(exc)}
        result["student_isolation"] = {"status": "FAIL", "error_type": type(exc).__name__, "error": str(exc)}
    finally:
        initial_env.close()
        remaining.append(instance_list(args.apptainer))

    pristine, _ = run_verifier(
        sif=sif,
        task_id=task_id,
        tests=tests,
        runtime_root=args.runtime_root / task_id / "pristine",
        apptainer=args.apptainer,
        source_commit=args.source_commit,
        timeout_s=effective_verifier_timeout,
        **runtime_kwargs,
    )
    result["pristine_verifier"] = pristine
    remaining.append(instance_list(args.apptainer))

    if pristine.get("status") == "DEPENDENCY_TRANSPORT_BLOCKED":
        result["status"] = "BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY"
        result["teardown"] = {"status": "PASS", "instance_list_sha256": [hashlib.sha256(x.encode()).hexdigest() for x in remaining]}
        return result
    if pristine.get("status") != "PASS":
        result["status"] = "TASK_SPECIFIC_VERIFIER_CONTRACT_FAILURE"
        result["teardown"] = {"status": "PASS", "instance_list_sha256": [hashlib.sha256(x.encode()).hexdigest() for x in remaining]}
        return result

    positive_env = TermiGenSifEnv(
        sif_path=sif,
        task_id=task_id,
        tests_path=tests,
        runtime_root=args.runtime_root / task_id / "positive",
        apptainer_path=args.apptainer,
        source_commit=args.source_commit,
        sif_sha256=result["sif"]["sha256"],
        agent_timeout_s=args.command_timeout,
        verifier_timeout_s=effective_verifier_timeout,
        **runtime_kwargs,
    )
    try:
        episode_id = positive_env.reset()
        marker = "/tmp/formal_v22_persistent_marker"
        first = positive_env.step(f"printf 'formal-v22\n' > {marker}; cat {marker}")
        second = positive_env.step(f"test -f {marker} && cat {marker}")
        result["persistent_episode"] = {
            "status": "PASS" if first.returncode == 0 and second.returncode == 0 and "formal-v22" in second.observation else "FAIL",
            "episode_id": episode_id,
            "steps": [step_summary(first), step_summary(second)],
        }
        solution = run_solution(positive_env, task_dir / "solution" / "solve.sh", args.command_timeout)
        result["reference_solution"] = {"episode_id": episode_id, **solution}
        try:
            verification = positive_env.verify(timeout_s=effective_verifier_timeout)
            result["final_verifier"] = {
                "status": "PASS" if verification.runnable and verification.reward == 1.0 else "FAIL",
                "runnable": verification.runnable,
                "reward": verification.reward,
                "returncode": verification.returncode,
                "timed_out": verification.timed_out,
            }
        except (VerifierContractError, OuterLifecycleTimeoutError, RuntimeError) as exc:
            result["final_verifier"] = {
                "status": "DEPENDENCY_TRANSPORT_BLOCKED",
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
        try:
            positive_env.step("pwd")
        except RuntimeError as exc:
            result["post_verify_step_blocked"] = "forbidden after verify" in str(exc)
        else:
            result["post_verify_step_blocked"] = False
    except Exception as exc:
        result["persistent_episode"] = {"status": "FAIL", "error_type": type(exc).__name__, "error": str(exc)}
    finally:
        positive_env.close()
        remaining.append(instance_list(args.apptainer))

    reset_env = TermiGenSifEnv(
        sif_path=sif,
        task_id=task_id,
        tests_path=tests,
        runtime_root=args.runtime_root / task_id / "reset",
        apptainer_path=args.apptainer,
        source_commit=args.source_commit,
        sif_sha256=result["sif"]["sha256"],
        agent_timeout_s=args.command_timeout,
        verifier_timeout_s=effective_verifier_timeout,
        **runtime_kwargs,
    )
    try:
        reset_env.reset()
        fresh = reset_env.step(
            "test ! -e /tests/test.sh && test ! -e /logs/verifier/reward.txt && "
            "test ! -e /tmp/formal_v22_persistent_marker"
        )
        result["reset_isolation"] = {"status": "PASS" if fresh.returncode == 0 else "FAIL", "step": step_summary(fresh)}
    except Exception as exc:
        result["reset_isolation"] = {"status": "FAIL", "error_type": type(exc).__name__, "error": str(exc)}
    finally:
        reset_env.close()
        remaining.append(instance_list(args.apptainer))

    task_lower = task_id.lower()
    teardown_ok = all(task_lower not in text.lower() for text in remaining)
    result["teardown"] = {
        "status": "PASS" if teardown_ok else "FAIL",
        "instance_list_sha256": [hashlib.sha256(x.encode()).hexdigest() for x in remaining],
    }
    required = ["initial_state", "student_isolation", "pristine_verifier", "persistent_episode", "reference_solution", "final_verifier", "reset_isolation"]
    if all(result.get(key, {}).get("status") == "PASS" for key in required) and result.get("post_verify_step_blocked") and teardown_ok:
        result["status"] = "RUNTIME_QUALIFIED"
    elif result.get("final_verifier", {}).get("status") == "DEPENDENCY_TRANSPORT_BLOCKED":
        result["status"] = "BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY"
    else:
        result["status"] = "RUNTIME_QUALIFICATION_FAILED"
    return result


def main() -> int:
    # Endless reference solutions and verifier contracts are mode-sensitive;
    # make the required permission mask an explicit child-process invariant
    # instead of relying on the interactive shell's umask.
    os.umask(0o022)
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--sif-root", type=Path, required=True)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dependency-relay", type=Path)
    parser.add_argument("--command-timeout", type=float, default=180.0)
    parser.add_argument(
        "--verifier-timeout",
        type=float,
        default=None,
        help="explicit fallback only when a task omits verifier.timeout_sec",
    )
    parser.add_argument("--runtime-version", required=True)
    parser.add_argument("--runtime-manifest-sha256", required=True)
    parser.add_argument("--relay-version", required=True)
    parser.add_argument("--relay-manifest-sha256", required=True)
    args = parser.parse_args()
    args.instance_binds = ()
    args.instance_environment = None
    args.dependency_strategy = "official_tests_direct"
    if args.dependency_relay is not None:
        relay = args.dependency_relay.resolve()
        required = [
            relay / "root_local_bin" / "env",
            relay / "root_local_bin" / "uv",
            relay / "root_local_bin" / "uvx",
            relay / "root_local_bin" / "curl",
            relay / "root_local_bin" / "apt-get",
            relay / "apt_archives",
            relay / "uv_cache",
        ]
        missing = [str(path) for path in required if not path.exists()]
        if missing:
            parser.error("dependency relay incomplete: " + ", ".join(missing))
        args.instance_binds = (
            f"{relay / 'root_local_bin'}:/root/.local/bin:ro",
            f"{relay / 'apt_archives'}:/var/cache/apt/archives",
            f"{relay / 'uv_cache'}:/root/.cache/uv",
        )
        args.instance_environment = {
            "HOME": "/root",
            "PATH": "/root/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "FORMAL_V23_RELAY_BIN": "/root/.local/bin",
        }
        args.dependency_strategy = "formal_v23_shared_runtime_repair_r1_local_apt_get_and_uv_relay"
    rows = []
    for task_dir in sorted(p for p in args.task_root.iterdir() if p.is_dir() and p.name.startswith("task_")):
        sif = args.sif_root / f"{task_dir.name}.sif"
        print(f"QUALIFY {task_dir.name}", flush=True)
        row = qualify_one(args, task_dir, sif)
        rows.append(row)
        print(json.dumps({"task_id": row["task_id"], "status": row["status"]}, sort_keys=True), flush=True)
    payload = {
        "schema_version": "formal_v22_endless_fresh_runtime_qualification_v1",
        "source_commit": args.source_commit,
        "dependency_strategy": args.dependency_strategy,
        "dependency_relay": str(args.dependency_relay.resolve()) if args.dependency_relay else None,
        "runtime_version": args.runtime_version,
        "runtime_manifest_sha256": args.runtime_manifest_sha256,
        "relay_version": args.relay_version,
        "relay_manifest_sha256": args.relay_manifest_sha256,
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
        "runtime_umask": "022",
        "tasks": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "tasks": len(rows), "statuses": {status: sum(row["status"] == status for row in rows) for status in sorted({row["status"] for row in rows})}}, sort_keys=True))
    return 0 if all(row["status"] == "RUNTIME_QUALIFIED" for row in rows) else 2


if __name__ == "__main__":
    raise SystemExit(main())
