#!/usr/bin/env python3
"""Run exactly one final-verifier-only recovery for a frozen task.

This script intentionally does not run initial tests, student isolation,
reference solution, persistence, reset checks, or any model path. It validates
the raw blocked row and SIF identity, creates one fresh verifier instance, and
executes only ``reset -> verify`` with the frozen verifier timeout.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from terminal_rlsd import OuterLifecycleTimeoutError, TermiGenSifEnv, VerifierContractError


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def instance_list(apptainer: Path) -> str:
    import subprocess

    result = subprocess.run(
        [str(apptainer), "instance", "list"],
        capture_output=True,
        text=True,
        check=False,
    )
    return (result.stdout or "") + (result.stderr or "")


def atomic_write(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        handle.write(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def main() -> int:
    os.umask(0o022)
    parser = argparse.ArgumentParser()
    parser.add_argument("--ordered-universe", type=Path, required=True)
    parser.add_argument("--raw-runtime-ledger", type=Path, required=True)
    parser.add_argument("--ordered-index", type=int, required=True)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--sif-root", type=Path, required=True)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--dependency-relay", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verifier-timeout", type=float, default=240.0)
    args = parser.parse_args()

    ordered = json.loads(args.ordered_universe.read_text(encoding="utf-8"))
    target = next(row for row in ordered["tasks"] if int(row["ordered_index"]) == args.ordered_index)
    task_id = str(target["task_id"])
    raw_rows = [json.loads(line) for line in args.raw_runtime_ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
    raw_matches = [row for row in raw_rows if int(row.get("ordered_index", -1)) == args.ordered_index]
    if len(raw_matches) != 1:
        raise SystemExit(f"expected one raw row for ordered index {args.ordered_index}, found {len(raw_matches)}")
    raw = raw_matches[0]
    if raw.get("task_id") != task_id:
        raise SystemExit("raw task identity differs from ordered universe")
    if raw.get("status") != "BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY":
        raise SystemExit(f"raw status is not recoverable: {raw.get('status')}")

    task_dir = args.task_root / task_id
    tests = task_dir / "tests"
    sif = args.sif_root / f"{task_id}.sif"
    if not task_dir.is_dir() or not tests.is_dir() or not sif.is_file():
        raise SystemExit("target task/tests/SIF path is incomplete")
    actual_sif_sha = sha256(sif)
    actual_sif_bytes = sif.stat().st_size
    raw_sif = raw.get("sif", {})
    if actual_sif_sha != raw_sif.get("sha256") or actual_sif_bytes != raw_sif.get("bytes"):
        raise SystemExit("SIF identity differs from the original blocked attempt")
    if target["task_tree_sha256"] != raw.get("source_task_tree_sha256"):
        raise SystemExit("source tree identity differs from ordered universe")

    relay = args.dependency_relay.resolve()
    required = [
        relay / "root_local_bin" / "env",
        relay / "root_local_bin" / "uv",
        relay / "root_local_bin" / "uvx",
        relay / "root_local_bin" / "curl",
        relay / "apt_archives",
        relay / "uv_cache",
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise SystemExit("dependency relay incomplete: " + ", ".join(missing))
    binds = (
        f"{relay / 'root_local_bin'}:/root/.local/bin:ro",
        f"{relay / 'apt_archives'}:/var/cache/apt/archives",
        f"{relay / 'uv_cache'}:/root/.cache/uv",
    )
    environment = {
        "HOME": "/root",
        "PATH": "/root/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    }

    before = instance_list(args.apptainer)
    started = time.time()
    verifier: dict[str, Any]
    episode_id: str | None = None
    env = TermiGenSifEnv(
        sif_path=sif,
        task_id=task_id,
        tests_path=tests,
        runtime_root=args.runtime_root / task_id,
        apptainer_path=args.apptainer,
        source_commit=args.source_commit,
        sif_sha256=actual_sif_sha,
        verifier_timeout_s=args.verifier_timeout,
        instance_binds=binds,
        instance_environment=environment,
    )
    try:
        episode_id = env.reset()
        try:
            result = env.verify(timeout_s=args.verifier_timeout)
        except (VerifierContractError, OuterLifecycleTimeoutError, RuntimeError) as exc:
            verifier = {
                "status": "DEPENDENCY_TRANSPORT_BLOCKED",
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
        else:
            verifier = {
                "status": "PASS" if result.runnable and result.reward == 1.0 else "FAIL",
                "runnable": result.runnable,
                "reward": result.reward,
                "returncode": result.returncode,
                "timed_out": result.timed_out,
            }
    finally:
        env.close()
    after = instance_list(args.apptainer)
    teardown_ok = task_id.lower() not in after.lower()
    # This recovery is triggered by a blocked *pristine* final verifier.  A
    # pristine verifier is expected to return reward=0; recovery success means
    # the verifier ran to a normal, non-timeout result with a runnable test
    # contract, not that the untouched task received reward=1.
    verifier_ran_normally = (
        verifier.get("runnable") is True
        and verifier.get("returncode") == 0
        and verifier.get("timed_out") is False
    )
    if verifier_ran_normally and teardown_ok:
        status = "RUNTIME_QUALIFIED"
    else:
        status = "BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY"
    payload = {
        "schema_version": "formal_v22_endless_external_verifier_recovery_v1",
        "recovery_attempt": 1,
        "ordered_index": args.ordered_index,
        "task_id": task_id,
        "status": status,
        "raw_attempt_status": raw["status"],
        "raw_runtime_ledger": str(args.raw_runtime_ledger),
        "source_commit": args.source_commit,
        "source_task_tree_sha256": target["task_tree_sha256"],
        "sif": {"path": str(sif), "bytes": actual_sif_bytes, "sha256": actual_sif_sha},
        "runtime_configuration": {
            "verifier_timeout_s": args.verifier_timeout,
            "dependency_strategy": "project_owned_uv_relay_and_writable_apt_cache",
            "instance_binds": list(binds),
        },
        "reset": {"status": "PASS", "episode_id": episode_id},
        "final_verifier": verifier,
        "teardown": {
            "status": "PASS" if teardown_ok else "FAIL",
            "before_instance_list_sha256": hashlib.sha256(before.encode()).hexdigest(),
            "after_instance_list_sha256": hashlib.sha256(after.encode()).hexdigest(),
        },
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
        "started_at": started,
        "finished_at": time.time(),
    }
    atomic_write(args.output, payload)
    print(json.dumps({"status": status, "task_id": task_id, "final_verifier": verifier}, sort_keys=True))
    return 0 if status == "RUNTIME_QUALIFIED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
