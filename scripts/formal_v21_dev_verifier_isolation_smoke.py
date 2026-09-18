#!/usr/bin/env python3
"""Prove that formal student interaction cannot see verifier material.

This is a scripted pre-Qwen gate. It exercises only the frozen DEV SIF and
the project-owned TermiGen adapter; it performs no model inference.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import time

from terminal_rlsd import TermiGenSifEnv


SOURCE_COMMIT = "03bddac74ada2fa344df0e93b4a3ace2034294d1"
TASK_ID = "R_package_dependency_missing_medium"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def instances(apptainer: Path) -> str:
    result = subprocess.run(
        [str(apptainer), "instance", "list"],
        capture_output=True,
        text=True,
        check=False,
    )
    return (result.stdout or "") + (result.stderr or "")


def step_summary(step) -> dict:
    return {
        "turn_index": step.turn_index,
        "command": step.command,
        "command_sha256": hashlib.sha256(step.command.encode()).hexdigest(),
        "returncode": step.returncode,
        "observation_sha256": hashlib.sha256(step.observation.encode()).hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sif", required=True, type=Path)
    parser.add_argument("--tests", required=True, type=Path)
    parser.add_argument("--runtime-root", required=True, type=Path)
    parser.add_argument("--apptainer", required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--expected-sif-sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    if args.source_commit != SOURCE_COMMIT:
        raise SystemExit(f"source commit mismatch: {args.source_commit}")
    observed_sif_sha256 = sha256(args.sif)
    if observed_sif_sha256 != args.expected_sif_sha256:
        raise SystemExit(f"SIF SHA256 mismatch: {observed_sif_sha256}")

    marker = "/tmp/formal_v21_isolation_marker"
    quoted_marker = shlex.quote(marker)
    free_before = shutil.disk_usage("/mnt/data").free
    env = TermiGenSifEnv(
        sif_path=args.sif,
        task_id=TASK_ID,
        tests_path=args.tests,
        runtime_root=args.runtime_root,
        apptainer_path=args.apptainer,
        source_commit=args.source_commit,
        sif_sha256=observed_sif_sha256,
    )
    evidence: dict = {
        "schema_version": "formal_v21_verifier_isolation_smoke_v1",
        "task_id": TASK_ID,
        "source_commit": args.source_commit,
        "sif_sha256": observed_sif_sha256,
        "model_calls": 0,
        "optimizer_updates": 0,
        "confirmatory_identities_touched": 0,
    }
    remaining = []
    try:
        first_episode = env.reset()
        hidden = env.step(
            "test ! -e /tests/test.sh && test ! -e /logs/verifier/reward.txt"
        )
        assert hidden.returncode == 0, hidden.to_dict()
        marker_step = env.step(
            f"printf 'isolation-marker\\n' > {quoted_marker}; cat {quoted_marker}"
        )
        assert marker_step.returncode == 0, marker_step.to_dict()
        marker_seen = env.step(f"test -f {quoted_marker} && cat {quoted_marker}")
        assert marker_seen.returncode == 0, marker_seen.to_dict()
        assert "isolation-marker" in marker_seen.observation

        verification = env.verify()
        assert verification.runnable, verification.to_dict()
        assert verification.reward == 0.0, verification.to_dict()
        try:
            env.step("pwd")
        except RuntimeError as exc:
            post_verify_step_blocked = "forbidden after verify" in str(exc)
        else:
            post_verify_step_blocked = False
        assert post_verify_step_blocked

        evidence["episode_one"] = {
            "episode_id": first_episode,
            "student_phase_tests_hidden": True,
            "student_steps": [step_summary(step) for step in env.steps],
            "verification": {
                "runnable": verification.runnable,
                "reward": verification.reward,
                "reward_text": verification.reward_text,
                "returncode": verification.returncode,
            },
            "post_verify_step_blocked": post_verify_step_blocked,
        }
    finally:
        env.close()
        remaining.append(instances(args.apptainer))

    try:
        second_episode = env.reset()
        fresh = env.step(
            f"test ! -e /tests/test.sh && "
            f"test ! -e /logs/verifier/reward.txt && "
            f"test ! -e {quoted_marker}"
        )
        assert fresh.returncode == 0, fresh.to_dict()
        evidence["episode_two"] = {
            "episode_id": second_episode,
            "fresh_reset_tests_hidden": True,
            "marker_absent": True,
            "student_steps": [step_summary(step) for step in env.steps],
        }
    finally:
        env.close()
        remaining.append(instances(args.apptainer))

    free_after = shutil.disk_usage("/mnt/data").free
    task_lower = TASK_ID.lower()
    owned_instances_zero = all(task_lower not in text.lower() for text in remaining)
    evidence.update(
        {
            "status": (
                "VERIFIER_ISOLATION_SCRIPTED_PASS"
                if owned_instances_zero
                else "BLOCKED_VERIFIER_ISOLATION"
            ),
            "remaining_adapter_owned_instances": 0 if owned_instances_zero else "UNKNOWN",
            "remaining_instance_output_sha256": [
                hashlib.sha256(text.encode()).hexdigest() for text in remaining
            ],
            "server_free_before_bytes": free_before,
            "server_free_after_bytes": free_after,
            "server_network_used": False,
            "generated_at_unix": time.time(),
        }
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(evidence, indent=2, sort_keys=True))
    return 0 if evidence["status"] == "VERIFIER_ISOLATION_SCRIPTED_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
