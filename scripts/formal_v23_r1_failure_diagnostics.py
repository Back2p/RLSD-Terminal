#!/usr/bin/env python3
"""Targeted, model-free diagnostics for the three r1 failure rows.

This script is deliberately separate from the fixed blocker reprobe runner. It
does not retry either blocker and it does not change the r1 runtime/relay. Each
failure task receives one diagnostic episode so the reference-solution and
final-verifier observations are preserved with their exact r1 hashes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import sys
import time
from typing import Any


RUNTIME_VERSION = "formal-v23-qualification-runtime-20260921-r1"
RELAY_VERSION = "formal-v23-shared-runtime-repair-20260921-r1"
SOURCE_COMMIT = "99f4c74b75faacf21e53d3dc01df170902e924cb"
FAILURE_IDS = (
    "task_000000_17347837",
    "task_000000_8ee6f46a",
    "task_000000_da7d6415",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def source_dir(source_bases: list[Path], task_id: str) -> Path:
    candidates = [base / task_id for base in source_bases if (base / task_id).is_dir()]
    if len(candidates) != 1:
        raise RuntimeError(f"expected one source directory for {task_id}, found {candidates}")
    return candidates[0]


def fingerprint(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"path": str(path), "exists": False}
    return {"path": str(path), "exists": True, "bytes": path.stat().st_size, "sha256": sha256_file(path)}


def diagnostic_command() -> str:
    return r"""set -eu
printf 'PATH=%s\nHOME=%s\n' "$PATH" "$HOME"
printf 'FORMAL_V23_RELAY_BIN='
printenv FORMAL_V23_RELAY_BIN || true
test ! -e /tests
test ! -e /logs/verifier/reward.txt
for name in apt-get curl env uv uvx pip python python3 file; do
  path=$(command -v "$name" || true)
  printf 'RESOLVE_%s=%s\n' "$name" "$path"
  if [ -n "$path" ]; then sha256sum "$path" || true; fi
done
"""


def inspection_command(task_id: str) -> str:
    if task_id == "task_000000_17347837":
        return r"""set +e
printf '%s\n' '--- task-specific command resolution ---'
command -v file || true
file --version 2>&1 || true
ls -la /home/user /home/user/repositories 2>&1 || true
"""
    if task_id == "task_000000_8ee6f46a":
        return r"""set +e
printf '%s\n' '--- task-specific final-state inspection ---'
ls -la /home/user/restore_test /home/user/restore_test/restore_snapshot 2>&1 || true
for path in /home/user/restore_test/restore_snapshot/etc/timezone /home/user/restore_test/restore_snapshot/etc/locale.conf /home/user/restore_test/validation.log; do
  printf 'FILE=%s\n' "$path"
  if [ -f "$path" ]; then sed -n '1,20p' "$path"; else echo MISSING; fi
done
"""
    if task_id == "task_000000_da7d6415":
        return r"""set +e
printf '%s\n' '--- task-specific package-state inspection ---'
command -v pip || true
pip --version 2>&1 || true
python -m pip --version 2>&1 || true
printf '%s\n' 'PIP_FREEZE_SORTED_SHA256'
python -m pip freeze 2>&1 | sort | sha256sum || true
printf '%s\n' 'SAVED_FILE'
if [ -f /home/user/archives/pip_packages_backup.txt ]; then cat /home/user/archives/pip_packages_backup.txt; else echo MISSING; fi
"""
    raise ValueError(f"unsupported failure task: {task_id}")


def build_instance_contract(relay: Path, manifest: dict[str, Any], host_log: Path) -> tuple[tuple[str, ...], dict[str, str]]:
    binds = (
        f"{relay / 'root_local_bin'}:/root/.local/bin:ro",
        f"{relay / 'apt_archives'}:/var/cache/apt/archives",
        f"{relay / 'uv_cache'}:/root/.cache/uv",
        f"{host_log}:/tmp/formal_v23_apt_relay.log",
    )
    environment = {str(k): str(v) for k, v in manifest["instance_environment"].items()}
    environment["FORMAL_V23_APT_RELAY_LOG"] = "/tmp/formal_v23_apt_relay.log"
    return binds, environment


def run_one(
    *,
    root: Path,
    row: dict[str, Any],
    source: Path,
    sif: Path,
    apptainer: Path,
    relay: Path,
    relay_manifest: dict[str, Any],
) -> dict[str, Any]:
    from terminal_rlsd.termigen_env import OuterLifecycleTimeoutError, TermiGenSifEnv, VerifierContractError

    task_id = str(row["task_id"])
    timeout = float((row.get("timeout_contract") or {}).get("effective_verifier_timeout_sec", 300.0))
    task_root = root / "failure_diagnostics" / task_id
    task_root.mkdir(parents=True, exist_ok=True)
    host_log = task_root / "apt_relay.log"
    host_log.touch()
    binds, environment = build_instance_contract(relay, relay_manifest, host_log)
    output: dict[str, Any] = {
        "schema_version": "formal_v23_r1_failure_diagnostic_v1",
        "diagnostic_only": True,
        "task_id": task_id,
        "ordered_index": int(row["ordered_index"]),
        "pre_repair_status": row.get("old_status"),
        "r1_status": row.get("status"),
        "runtime_version": RUNTIME_VERSION,
        "runtime_manifest_sha256": row.get("runtime_manifest_sha256"),
        "relay_version": RELAY_VERSION,
        "relay_manifest_sha256": row.get("relay_manifest_sha256"),
        "source_task_tree_sha256": row.get("source_task_tree_sha256"),
        "sif": row.get("sif"),
        "timeout_contract": row.get("timeout_contract"),
        "episodes": [],
    }
    env = TermiGenSifEnv(
        sif_path=sif,
        task_id=task_id,
        tests_path=source / "tests",
        runtime_root=task_root / "episode",
        apptainer_path=apptainer,
        source_commit=SOURCE_COMMIT,
        sif_sha256=str((row.get("sif") or {}).get("sha256")),
        agent_timeout_s=timeout,
        verifier_timeout_s=timeout,
        instance_binds=binds,
        instance_environment=environment,
    )
    episode: dict[str, Any] = {}
    try:
        episode["episode_id"] = env.reset()
        introspection = env.step(env._with_instance_environment(diagnostic_command()), timeout_s=timeout)  # type: ignore[attr-defined]
        episode["introspection"] = introspection.to_dict()
        solution = (source / "solution" / "solve.sh").read_text(encoding="utf-8")
        solution_step = env.step(f"bash -lc {shlex.quote(solution)}", timeout_s=timeout)
        episode["reference_solution_step"] = solution_step.to_dict()
        inspection = env.step(env._with_instance_environment(inspection_command(task_id)), timeout_s=timeout)  # type: ignore[attr-defined]
        episode["post_solution_inspection"] = inspection.to_dict()
        try:
            verification = env.verify(timeout_s=timeout)
            episode["final_verifier"] = verification.to_dict()
        except (VerifierContractError, OuterLifecycleTimeoutError, RuntimeError) as exc:
            episode["final_verifier"] = {
                "status": "EXCEPTION",
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
    finally:
        try:
            env.close()
        except Exception as exc:  # pragma: no cover
            episode["close_error"] = {"type": type(exc).__name__, "error": str(exc)}
    output["episodes"].append(episode)
    output["apt_relay_log"] = fingerprint(host_log)
    if host_log.is_file():
        output["apt_relay_log"]["text"] = host_log.read_text(encoding="utf-8", errors="replace")
    return output


def main() -> int:
    os.umask(0o022)
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--replay-root", type=Path, required=True)
    parser.add_argument("--staged-root", type=Path, required=True)
    parser.add_argument("--source-base", type=Path, action="append", required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--relay", type=Path, required=True)
    parser.add_argument("--relay-manifest", type=Path, required=True)
    args = parser.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    root = args.root.resolve()
    replay_root = args.replay_root.resolve()
    source_bases = [path.resolve() for path in args.source_base]
    ledger_candidates = (
        replay_root / "evidence" / "replay86_rows.jsonl",
        replay_root / "replay86" / "evidence" / "replay86_rows.jsonl",
    )
    ledger = next((candidate for candidate in ledger_candidates if candidate.is_file()), None)
    if ledger is None:
        raise FileNotFoundError(f"replay86 ledger not found in {ledger_candidates}")
    rows = {row["task_id"]: row for row in read_jsonl(ledger)}
    relay_manifest = json.loads(args.relay_manifest.resolve().read_text(encoding="utf-8"))
    outputs = []
    for task_id in FAILURE_IDS:
        row = rows[task_id]
        source = source_dir(source_bases, task_id)
        sif = replay_root / "replay86" / "sif" / f"{task_id}.sif"
        outputs.append(
            run_one(
                root=root,
                row=row,
                source=source,
                sif=sif,
                apptainer=args.apptainer.resolve(),
                relay=args.relay.resolve(),
                relay_manifest=relay_manifest,
            )
        )
    payload = {
        "schema_version": "formal_v23_r1_failure_diagnostics_v1",
        "diagnostic_only": True,
        "runtime_version": RUNTIME_VERSION,
        "runtime_manifest_sha256": rows[FAILURE_IDS[0]]["runtime_manifest_sha256"],
        "relay_version": RELAY_VERSION,
        "relay_manifest_sha256": rows[FAILURE_IDS[0]]["relay_manifest_sha256"],
        "tasks": outputs,
        "counters": {
            "model_calls": 0,
            "target_model_reward_rollouts": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "formal_evaluation_trajectories": 0,
        },
    }
    atomic_json(root / "evidence" / "failure_diagnostics.json", payload)
    print(json.dumps({"event": "failure_diagnostics_complete", "tasks": FAILURE_IDS}, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
