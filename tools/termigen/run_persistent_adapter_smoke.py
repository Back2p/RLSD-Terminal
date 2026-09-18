#!/usr/bin/env python3
"""Run the bounded persistent TermiGen adapter smoke on the lab server.

This script intentionally uses only deterministic shell commands.  It does
not import a model, tokenizer, Ray, or CUDA stack.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time

from terminal_rlsd import TermiGenSifEnv


TASK_ID = "R_package_dependency_missing_medium"
SOURCE_COMMIT = "03bddac74ada2fa344df0e93b4a3ace2034294d1"
SIF_SHA256 = "3ada442106af3eeffd0003b0544a81214d0c852a6b8722a54f748e4bc9df0bfa"
MARKER = "/tmp/termigen_adapter_smoke_marker"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def instance_output(apptainer: Path) -> str:
    result = subprocess.run(
        [str(apptainer), "instance", "list"],
        capture_output=True,
        text=True,
        check=False,
    )
    return (result.stdout or "") + (result.stderr or "")


def step_evidence(step) -> dict:
    return {
        "turn_index": step.turn_index,
        "command": step.command,
        "command_sha256": hashlib.sha256(step.command.encode()).hexdigest(),
        "returncode": step.returncode,
        "timed_out": step.timed_out,
        "observation_sha256": hashlib.sha256(step.observation.encode()).hexdigest(),
        "observation_excerpt": step.observation[:240],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sif", required=True, type=Path)
    parser.add_argument("--tests", required=True, type=Path)
    parser.add_argument("--runtime-root", required=True, type=Path)
    parser.add_argument("--apptainer", required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    free_before = shutil.disk_usage("/mnt/data").free
    if args.source_commit != SOURCE_COMMIT:
        raise SystemExit(f"source commit mismatch: {args.source_commit}")
    observed_sif_sha256 = sha256(args.sif)
    if observed_sif_sha256 != SIF_SHA256:
        raise SystemExit(f"SIF SHA256 mismatch: {observed_sif_sha256}")

    env = TermiGenSifEnv(
        sif_path=args.sif,
        task_id=TASK_ID,
        tests_path=args.tests,
        runtime_root=args.runtime_root,
        apptainer_path=args.apptainer,
        source_commit=args.source_commit,
        sif_sha256=observed_sif_sha256,
    )

    episode_one = {}
    episode_two = {}
    remaining_instances = []
    try:
        episode_one_id = env.reset()
        first = env.step("pwd")
        assert first.returncode == 0, first.to_dict()
        second = env.step("printf 'termigen-adapter-smoke\\n' > /tmp/termigen_adapter_smoke_marker; cat /tmp/termigen_adapter_smoke_marker")
        assert second.returncode == 0, second.to_dict()
        assert "termigen-adapter-smoke" in second.observation, second.to_dict()
        third = env.step("test -f /tmp/termigen_adapter_smoke_marker && cat /tmp/termigen_adapter_smoke_marker")
        assert third.returncode == 0, third.to_dict()
        assert "termigen-adapter-smoke" in third.observation, third.to_dict()
        verification_one = env.verify()
        assert verification_one.runnable, verification_one.to_dict()
        assert verification_one.reward == 0.0, verification_one.to_dict()
        record = env.build_provenance(
            response_token_ids=list(range(12)),
            loss_mask=[0, 1, 1, 0, 0, 1, 0, 0, 1, 1, 0, 0],
            trajectory_advantage=0.0,
        )
        episode_one = {
            "episode_id": episode_one_id,
            "steps": [step_evidence(step) for step in env.steps],
            "verification": {
                "returncode": verification_one.returncode,
                "reward": verification_one.reward,
                "reward_text": verification_one.reward_text,
                "runnable": verification_one.runnable,
            },
            "persistence_assertion": "PASS",
            "provenance_bridge": {
                "turn_count": len(record.turns),
                "action_texts_count": len(record.turns),
                "observation_texts_count": len(record.turns),
                "loss_mask_preserved": list(record.loss_mask) == [0, 1, 1, 0, 0, 1, 0, 0, 1, 1, 0, 0],
                "real_tokenizer_alignment_validated": False,
            },
        }
    finally:
        env.close()
        remaining_instances.append(instance_output(args.apptainer))

    try:
        episode_two_id = env.reset()
        clean = env.step("test ! -e /tmp/termigen_adapter_smoke_marker")
        assert clean.returncode == 0, clean.to_dict()
        pwd = env.step("pwd")
        assert pwd.returncode == 0, pwd.to_dict()
        episode_two = {
            "episode_id": episode_two_id,
            "steps": [step_evidence(step) for step in env.steps],
            "reset_marker_absence_assertion": "PASS",
        }
    finally:
        env.close()
        remaining_instances.append(instance_output(args.apptainer))

    free_after = shutil.disk_usage("/mnt/data").free
    no_adapter_instance = all(TASK_ID.lower() not in output.lower() for output in remaining_instances)
    payload = {
        "schema_version": "termigen_adapter_smoke_v1",
        "status": "TERMIGEN_ADAPTER_SMOKE_PASS" if no_adapter_instance else "BLOCKED_PERSISTENT_EPISODE_RUNTIME",
        "task_id": TASK_ID,
        "source_commit": args.source_commit,
        "sif_sha256": observed_sif_sha256,
        "apptainer_version": subprocess.run(
            [str(args.apptainer), "--version"], capture_output=True, text=True, check=False
        ).stdout.strip(),
        "persistent_runtime_mechanism": "one Apptainer instance per episode; exec instance://name per turn",
        "episode_one": episode_one,
        "episode_two": episode_two,
        "remaining_adapter_owned_instances": 0 if no_adapter_instance else "UNKNOWN",
        "remaining_instance_output_sha256": [
            hashlib.sha256(output.encode()).hexdigest() for output in remaining_instances
        ],
        "server_free_before_bytes": free_before,
        "server_free_after_bytes": free_after,
        "server_network_used": False,
        "target_model_reward_rollouts": 0,
        "critic_teacher_forwards": 0,
        "optimizer_updates": 0,
        "new_identities_consumed": 0,
        "generated_at_unix": time.time(),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if payload["status"] == "TERMIGEN_ADAPTER_SMOKE_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
