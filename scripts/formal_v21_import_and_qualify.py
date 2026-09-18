#!/usr/bin/env python3
"""Offline import and model-free structural qualification for one candidate."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import traceback

from terminal_rlsd import TermiGenSifEnv


SOURCE_COMMIT = "03bddac74ada2fa344df0e93b4a3ace2034294d1"
EMERGENCY_FLOOR = 60_000_000_000


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def tree_sha256(root: Path) -> str:
    h = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix().encode()
        h.update(len(rel).to_bytes(8, "big"))
        h.update(rel)
        h.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
    return h.hexdigest()


def instance_list(apptainer: Path) -> str:
    result = subprocess.run(
        [str(apptainer), "instance", "list"],
        text=True,
        capture_output=True,
        check=False,
    )
    return (result.stdout or "") + (result.stderr or "")


def step_summary(step: object) -> dict[str, object]:
    data = step.to_dict()
    return {
        "turn_index": data["turn_index"],
        "command_sha256": hashlib.sha256(str(data["command"]).encode()).hexdigest(),
        "returncode": data["returncode"],
        "observation_sha256": hashlib.sha256(str(data["observation"]).encode()).hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--relay-manifest", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--sif", type=Path, required=True)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    args.project_root.mkdir(parents=True, exist_ok=True)
    args.runtime_root.mkdir(parents=True, exist_ok=True)
    import_log = args.project_root / "logs" / f"{args.sif.stem}.import.log"
    qualification_log = args.project_root / "logs" / f"{args.sif.stem}.qualification.log"
    import_log.parent.mkdir(parents=True, exist_ok=True)

    relay = json.loads(args.relay_manifest.read_text(encoding="utf-8"))
    task_id = relay["task_id"]
    task_root = args.source_root / "environments_harbor" / task_id
    free_before = shutil.disk_usage("/mnt/data").free
    evidence: dict[str, object] = {
        "schema_version": "formal_v21_structural_qualification_v1",
        "ordered_index": relay["ordered_index"],
        "task_id": task_id,
        "source_commit": relay["source_commit"],
        "task_tree_sha256": relay["task_tree_sha256"],
        "instruction_sha256": relay["instruction_sha256"],
        "task_toml_sha256": relay["task_toml_sha256"],
        "dockerfile_sha256": relay["dockerfile_sha256"],
        "tests_tree_sha256": relay["tests_tree_sha256"],
        "test_sh_sha256": relay["test_sh_sha256"],
        "archive": {
            "path": str(args.archive),
            "name": args.archive.name,
            "bytes": args.archive.stat().st_size if args.archive.is_file() else 0,
            "sha256": sha256(args.archive) if args.archive.is_file() else None,
            "expected_bytes": relay.get("archive_bytes"),
            "expected_sha256": relay.get("archive_sha256"),
        },
        "sif": {"path": str(args.sif), "bytes": 0, "sha256": None},
        "free_before_bytes": free_before,
        "free_after_bytes": None,
        "status": "STRUCTURAL_FAILURE",
        "failure_stage": None,
        "failure_class": None,
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "formal_evaluation_trajectories": 0,
    }

    def finish() -> int:
        evidence["free_after_bytes"] = shutil.disk_usage("/mnt/data").free
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps(evidence, indent=2, sort_keys=True))
        return 0

    if free_before < EMERGENCY_FLOOR:
        evidence["failure_stage"] = "storage_pre_import"
        evidence["failure_class"] = "BLOCKED_STORAGE_GATE"
        return finish()
    if relay.get("source_commit") != SOURCE_COMMIT:
        evidence["failure_stage"] = "identity"
        evidence["failure_class"] = "SOURCE_COMMIT_MISMATCH"
        return finish()
    if not args.archive.is_file() or not args.relay_manifest.is_file():
        evidence["failure_stage"] = "archive"
        evidence["failure_class"] = "MISSING_RELAY_ARTIFACT"
        return finish()
    if evidence["archive"]["sha256"] != relay.get("archive_sha256") or evidence["archive"]["bytes"] != relay.get("archive_bytes"):
        evidence["failure_stage"] = "archive"
        evidence["failure_class"] = "ARCHIVE_HASH_OR_SIZE_MISMATCH"
        return finish()
    if not task_root.is_dir():
        evidence["failure_stage"] = "identity"
        evidence["failure_class"] = "SERVER_SOURCE_TASK_MISSING"
        return finish()

    checks = {
        "task_tree_sha256": tree_sha256(task_root),
        "instruction_sha256": sha256(task_root / "instruction.md"),
        "task_toml_sha256": sha256(task_root / "task.toml"),
        "dockerfile_sha256": sha256(task_root / "environment" / "Dockerfile"),
        "tests_tree_sha256": tree_sha256(task_root / "tests"),
        "test_sh_sha256": sha256(task_root / "tests" / "test.sh"),
    }
    for key, observed in checks.items():
        if observed != relay[key]:
            evidence["failure_stage"] = "identity"
            evidence["failure_class"] = f"{key.upper()}_MISMATCH"
            evidence["observed_identity"] = checks
            return finish()

    if args.sif.exists():
        evidence["failure_stage"] = "import"
        evidence["failure_class"] = "REFUSING_SIF_OVERWRITE"
        return finish()

    cache = args.project_root / "cache"
    tmp = args.project_root / "tmp"
    cache.mkdir(parents=True, exist_ok=True)
    tmp.mkdir(parents=True, exist_ok=True)
    import_env = dict(os.environ)
    import_env.update({
        "APPTAINER_CACHEDIR": str(cache),
        "APPTAINER_TMPDIR": str(tmp),
        "APPTAINER_IGNORE_SUBUID": "1",
        "TMPDIR": str(tmp),
    })
    imported = subprocess.run(
        [
            str(args.apptainer), "build", "--ignore-subuid", "--fakeroot",
            "--disable-cache", str(args.sif), f"docker-archive:{args.archive}",
        ],
        text=True,
        capture_output=True,
        env=import_env,
        check=False,
    )
    import_log.write_text((imported.stdout or "") + (imported.stderr or ""), encoding="utf-8")
    evidence["import"] = {
        "returncode": imported.returncode,
        "log_path": str(import_log),
        "log_sha256": sha256(import_log),
        "network_used": False,
    }
    if imported.returncode != 0 or not args.sif.is_file():
        evidence["failure_stage"] = "offline_sif_import"
        evidence["failure_class"] = "OFFLINE_SIF_IMPORT_FAILED"
        return finish()
    evidence["sif"] = {
        "path": str(args.sif),
        "bytes": args.sif.stat().st_size,
        "sha256": sha256(args.sif),
    }

    apptainer = args.apptainer
    tests = task_root / "tests"
    marker = f"/tmp/formal_v21_structural_marker_{relay['ordered_index']}"
    instances_seen: list[str] = []
    checks_evidence: dict[str, object] = {}
    env = TermiGenSifEnv(
        sif_path=args.sif,
        task_id=task_id,
        tests_path=tests,
        runtime_root=args.runtime_root,
        apptainer_path=apptainer,
        source_commit=SOURCE_COMMIT,
        sif_sha256=evidence["sif"]["sha256"],
    )
    try:
        evidence["failure_stage"] = "student_isolation"
        first_id = env.reset()
        hidden = env.step("test ! -e /tests/test.sh && test ! -e /logs/verifier/reward.txt")
        if hidden.returncode != 0:
            raise RuntimeError("student verifier material was visible")
        checks_evidence["student_phase_isolation"] = {
            "status": "PASS",
            "episode_id": first_id,
            "step": step_summary(hidden),
        }

        evidence["failure_stage"] = "pristine_verifier"
        pristine = env.verify()
        if not pristine.runnable or pristine.reward != 0.0:
            raise RuntimeError(f"pristine verifier contract failed: {pristine.to_dict()}")
        checks_evidence["pristine_verifier"] = {
            "status": "PASS",
            "runnable": pristine.runnable,
            "reward": pristine.reward,
            "returncode": pristine.returncode,
        }
    except Exception as exc:
        evidence["failure_class"] = "PRISTINE_ALREADY_SOLVED_OR_VERIFIER_CONTRACT"
        evidence["error"] = str(exc)
        evidence["traceback"] = traceback.format_exc()
    finally:
        try:
            env.close()
        except Exception as exc:
            evidence.setdefault("cleanup_errors", []).append(str(exc))
        instances_seen.append(instance_list(apptainer))

    if "pristine_verifier" not in checks_evidence:
        evidence["checks"] = checks_evidence
        qualification_log.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        evidence["qualification_log"] = str(qualification_log)
        return finish()

    env = TermiGenSifEnv(
        sif_path=args.sif,
        task_id=task_id,
        tests_path=tests,
        runtime_root=args.runtime_root,
        apptainer_path=apptainer,
        source_commit=SOURCE_COMMIT,
        sif_sha256=evidence["sif"]["sha256"],
    )
    try:
        evidence["failure_stage"] = "persistent_state"
        episode_id = env.reset()
        first = env.step(f"printf 'formal-v21-structural-smoke\\n' > {marker}; cat {marker}")
        second = env.step(f"test -f {marker} && cat {marker}")
        if first.returncode != 0 or second.returncode != 0 or "formal-v21-structural-smoke" not in second.observation:
            raise RuntimeError("persistent marker did not survive across turns")
        verification = env.verify()
        if not verification.runnable or verification.reward not in (0.0, 1.0):
            raise RuntimeError(f"same-episode verifier was not runnable: {verification.to_dict()}")
        try:
            env.step("pwd")
        except RuntimeError as exc:
            post_verify_blocked = "forbidden after verify" in str(exc)
        else:
            post_verify_blocked = False
        if not post_verify_blocked:
            raise RuntimeError("post-verify step was not blocked")
        checks_evidence["persistent_episode"] = {
            "status": "PASS",
            "episode_id": episode_id,
            "steps": [step_summary(step) for step in env.steps],
            "verification_runnable": verification.runnable,
            "verification_reward": verification.reward,
            "post_verify_step_blocked": post_verify_blocked,
        }
    except Exception as exc:
        evidence["failure_stage"] = "persistent_state"
        evidence["failure_class"] = "PERSISTENT_EPISODE_CONTRACT"
        evidence["error"] = str(exc)
        evidence["traceback"] = traceback.format_exc()
    finally:
        try:
            env.close()
        except Exception as exc:
            evidence.setdefault("cleanup_errors", []).append(str(exc))
        instances_seen.append(instance_list(apptainer))

    if "persistent_episode" not in checks_evidence:
        evidence["checks"] = checks_evidence
        qualification_log.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        evidence["qualification_log"] = str(qualification_log)
        return finish()

    env = TermiGenSifEnv(
        sif_path=args.sif,
        task_id=task_id,
        tests_path=tests,
        runtime_root=args.runtime_root,
        apptainer_path=apptainer,
        source_commit=SOURCE_COMMIT,
        sif_sha256=evidence["sif"]["sha256"],
    )
    try:
        evidence["failure_stage"] = "fresh_reset"
        episode_id = env.reset()
        fresh = env.step(
            f"test ! -e {marker} && test ! -e /tests/test.sh && test ! -e /logs/verifier/reward.txt"
        )
        if fresh.returncode != 0:
            raise RuntimeError("fresh reset retained marker or verifier material")
        checks_evidence["fresh_reset"] = {
            "status": "PASS",
            "episode_id": episode_id,
            "step": step_summary(fresh),
        }
    except Exception as exc:
        evidence["failure_stage"] = "fresh_reset"
        evidence["failure_class"] = "RESET_ISOLATION_CONTRACT"
        evidence["error"] = str(exc)
        evidence["traceback"] = traceback.format_exc()
    finally:
        try:
            env.close()
        except Exception as exc:
            evidence.setdefault("cleanup_errors", []).append(str(exc))
        instances_seen.append(instance_list(apptainer))

    task_lower = task_id.lower()
    teardown_ok = all(task_lower not in output.lower() for output in instances_seen)
    evidence["checks"] = checks_evidence
    evidence["teardown"] = {
        "status": "PASS" if teardown_ok else "FAIL",
        "adapter_owned_instances": 0 if teardown_ok else "UNKNOWN",
        "instance_list_sha256": [hashlib.sha256(text.encode()).hexdigest() for text in instances_seen],
    }
    if "fresh_reset" in checks_evidence and teardown_ok and not evidence.get("cleanup_errors"):
        evidence["status"] = "STRUCTURALLY_QUALIFIED"
        evidence["failure_stage"] = None
        evidence["failure_class"] = None
    else:
        evidence["failure_stage"] = evidence.get("failure_stage") or "teardown"
        evidence["failure_class"] = evidence.get("failure_class") or "TEARDOWN_CONTRACT"
    qualification_log.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    evidence["qualification_log"] = str(qualification_log)
    return finish()


if __name__ == "__main__":
    raise SystemExit(main())

