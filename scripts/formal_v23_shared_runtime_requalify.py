#!/usr/bin/env python3
"""Run the bounded Formal v2.3 repaired-runtime gate and requalification.

This script is deliberately model-free.  It reuses the pre-repair SIF bytes
through read-only symlinks, records a fresh qualification row under a new
root, and only seeds the continuation runner after the deterministic 8-task
gate and complete 86-row replay have passed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from formal_v22_endless_fresh_runtime_qualify import sha256  # noqa: E402
from formal_v23_clean_pool_qualification import (  # noqa: E402
    SOURCE_COMMIT,
    append_jsonl,
    load_tasks,
    qualify_one,
    read_jsonl,
    tree_sha256,
    validate_source,
)


RUNTIME_VERSION = "formal-v23-qualification-runtime-20260921-r1"
RELAY_VERSION = "formal-v23-shared-runtime-repair-20260921-r1"
OLD_QUALIFIED_RANKS = (1, 14, 28, 41, 55, 68, 82)
EXPECTED_OLD_ROWS = 86
EXPECTED_OLD_QUALIFIED = 82
EXPECTED_OLD_FAILURES = 3
EXPECTED_OLD_BLOCKERS = 1


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    with temporary.open("a", encoding="utf-8") as handle:
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def row_sha256(row: dict[str, Any]) -> str:
    return canonical_sha(row)


def runtime_manifest(repo: Path, output: Path) -> str:
    relative_files = (
        "scripts/formal_v22_endless_fresh_runtime_qualify.py",
        "scripts/formal_v23_clean_pool_qualification.py",
        "scripts/formal_v23_shared_runtime_requalify.py",
        "src/terminal_rlsd/termigen_env.py",
        "tools/endless/formal_v23_apt_get_relay.sh",
    )
    files = []
    for relative in relative_files:
        path = repo / relative
        if not path.is_file():
            raise RuntimeError(f"runtime file missing: {path}")
        files.append({"path": relative, "bytes": path.stat().st_size, "sha256": sha256(path)})
    git_commit = "unknown"
    try:
        git_commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=repo, text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        pass
    payload: dict[str, Any] = {
        "schema_version": "formal_v23_runtime_manifest_v1",
        "runtime_version": RUNTIME_VERSION,
        "source_commit": SOURCE_COMMIT,
        "runtime_repo_git_commit": git_commit,
        "files": files,
        "policy": {
            "task_source_immutable": True,
            "sif_bytes_reused_read_only": True,
            "model_calls": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "formal_evaluation_trajectories": 0,
        },
    }
    payload["manifest_sha256"] = canonical_sha(payload)
    atomic_json(output, payload)
    return str(payload["manifest_sha256"])


def old_rows(old_root: Path) -> dict[str, dict[str, Any]]:
    rows = read_jsonl(old_root / "evidence/raw_qualification.jsonl")
    if len(rows) != EXPECTED_OLD_ROWS:
        raise RuntimeError(f"expected {EXPECTED_OLD_ROWS} old rows, found {len(rows)}")
    counts: dict[str, int] = {}
    for row in rows.values():
        status = str(row.get("status"))
        counts[status] = counts.get(status, 0) + 1
    if counts.get("RUNTIME_QUALIFIED") != EXPECTED_OLD_QUALIFIED:
        raise RuntimeError(f"old qualified count mismatch: {counts}")
    blocker_count = sum(count for status, count in counts.items() if status.startswith("BLOCKED_"))
    if blocker_count != EXPECTED_OLD_BLOCKERS:
        raise RuntimeError(f"old blocker status count mismatch: {counts}")
    failure_count = len(rows) - EXPECTED_OLD_QUALIFIED - blocker_count
    if failure_count != EXPECTED_OLD_FAILURES:
        raise RuntimeError(f"old failure count mismatch: {counts}")
    return rows


def selected_gate_rows(rows: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    qualified = sorted(
        (row for row in rows.values() if row.get("status") == "RUNTIME_QUALIFIED"),
        key=lambda row: int(row["ordered_index"]),
    )
    if len(qualified) != EXPECTED_OLD_QUALIFIED:
        raise RuntimeError("cannot select repair gate from a non-canonical old panel")
    selected = [qualified[rank - 1] for rank in OLD_QUALIFIED_RANKS]
    selected.append(next(row for row in rows.values() if int(row["ordered_index"]) == 218))
    selected.sort(key=lambda row: int(row["ordered_index"]))
    if len({row["task_id"] for row in selected}) != 8:
        raise RuntimeError("repair gate selection contains duplicate task identities")
    return selected


def ensure_sif(old_root: Path, phase_root: Path, row: dict[str, Any]) -> Path:
    task_id = str(row["task_id"])
    source = old_root / "sif" / f"{task_id}.sif"
    if not source.is_file():
        raise RuntimeError(f"historical SIF missing for {task_id}: {source}")
    old_sif = row.get("sif") or {}
    expected_bytes = int(old_sif.get("bytes", -1))
    expected_sha = str(old_sif.get("sha256", ""))
    if source.stat().st_size != expected_bytes or sha256(source) != expected_sha:
        raise RuntimeError(f"historical SIF identity mismatch for {task_id}")
    target = phase_root / "sif" / f"{task_id}.sif"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() or target.is_symlink():
        if target.is_symlink() and target.resolve() == source.resolve():
            return target
        raise RuntimeError(f"refusing to replace an existing repaired SIF link: {target}")
    target.symlink_to(source)
    return target


def validate_identity(
    *, old_root: Path, phase_root: Path, ordered: dict[int, dict[str, Any]],
    staged_root: Path, source_bases: list[Path], row: dict[str, Any],
) -> dict[str, Any]:
    idx = int(row["ordered_index"])
    item = ordered[idx]
    if str(row["source_task_tree_sha256"]) != str(item["task_tree_sha256"]):
        raise RuntimeError(f"source tree identity changed for {row['task_id']}")
    sif = ensure_sif(old_root, phase_root, row)
    task_dir = staged_root / str(row["task_id"])
    candidates = [base / str(row["task_id"]) for base in source_bases if (base / str(row["task_id"])).is_dir()]
    if len(candidates) != 1:
        raise RuntimeError(f"expected one canonical source for {row['task_id']}, found {candidates}")
    validate_source(item, task_dir, candidates[0])
    return {"item": item, "task_dir": task_dir, "source_dir": candidates[0], "sif": sif}


def qualify_repaired(
    *, phase_root: Path, old_root: Path, ordered: dict[int, dict[str, Any]],
    staged_root: Path, source_bases: list[Path], old_row: dict[str, Any],
    qualifier: Path, apptainer: Path, python_bin: Path, relay: Path,
    relay_manifest_sha256: str, runtime_manifest_sha256: str,
    qualifier_timeout_s: float, phase_label: str,
) -> dict[str, Any]:
    identity = validate_identity(
        old_root=old_root, phase_root=phase_root, ordered=ordered,
        staged_root=staged_root, source_bases=source_bases, row=old_row,
    )
    row = qualify_one(
        root=phase_root,
        task_id=str(old_row["task_id"]),
        ordered_index=int(old_row["ordered_index"]),
        task_dir=identity["task_dir"],
        sif_root=phase_root / "sif",
        runtime_root=phase_root / "runtime",
        qualifier=qualifier,
        apptainer=apptainer,
        python_bin=python_bin,
        dependency_relay=relay,
        source_tree_sha256=str(identity["item"]["task_tree_sha256"]),
        qualifier_timeout_s=qualifier_timeout_s,
        runtime_version=RUNTIME_VERSION,
        runtime_manifest_sha256=runtime_manifest_sha256,
        relay_version=RELAY_VERSION,
        relay_manifest_sha256=relay_manifest_sha256,
    )
    row.update(
        {
            "old_row_sha256": row_sha256(old_row),
            "old_status": old_row.get("status"),
            "repair_phase": phase_label,
            "canonical_source_path": str(identity["source_dir"]),
            "staged_runtime_path": str(identity["task_dir"]),
            "sif_identity_reused_read_only": True,
        }
    )
    return row


def all_zero(row: dict[str, Any]) -> bool:
    return all(int(row.get(key, 0)) == 0 for key in (
        "model_calls", "target_model_reward_rollouts", "optimizer_updates",
        "critic_calls", "teacher_forwards", "formal_evaluation_trajectories",
    ))


def pass_gate_row(row: dict[str, Any], *, relay_manifest_sha256: str, runtime_manifest_sha256: str) -> bool:
    timeout = row.get("timeout_contract") or {}
    declared = timeout.get("declared_verifier_timeout_sec")
    effective = timeout.get("effective_verifier_timeout_sec")
    return (
        row.get("status") == "RUNTIME_QUALIFIED"
        and row.get("pristine_verifier", {}).get("reward") == 0.0
        and row.get("reference_solution", {}).get("status") == "PASS"
        and row.get("final_verifier", {}).get("reward") == 1.0
        and declared is not None and float(declared) == float(effective)
        and row.get("relay_manifest_sha256") == relay_manifest_sha256
        and row.get("runtime_manifest_sha256") == runtime_manifest_sha256
        and all_zero(row)
    )


def phase_dirs(root: Path, label: str) -> Path:
    path = root / label
    for child in ("sif", "runtime", "logs", "evidence", "task_runs"):
        (path / child).mkdir(parents=True, exist_ok=True)
    repo_link = path / "repo"
    if not repo_link.exists():
        repo_link.symlink_to(REPO_ROOT, target_is_directory=True)
    elif not repo_link.is_symlink() or repo_link.resolve() != REPO_ROOT.resolve():
        raise RuntimeError(f"unexpected phase repo link: {repo_link}")
    return path


def run_gate(args: argparse.Namespace, *, relay_manifest_sha256: str, runtime_manifest_sha256: str) -> int:
    root = args.root.resolve()
    old_root = args.old_root.resolve()
    ordered = load_tasks(args.ordered_universe.resolve())
    rows = old_rows(old_root)
    selected = selected_gate_rows(rows)
    gate = phase_dirs(root, "repair_gate")
    atomic_json(root / "evidence/repair_gate_selection.json", {
        "schema_version": "formal_v23_repair_gate_selection_v1",
        "selected": [{"ordered_index": int(row["ordered_index"]), "task_id": row["task_id"], "old_row_sha256": row_sha256(row)} for row in selected],
        "qualified_rank_rule": list(OLD_QUALIFIED_RANKS),
        "index_218_included": True,
        "relay_manifest_sha256": relay_manifest_sha256,
        "runtime_manifest_sha256": runtime_manifest_sha256,
    })
    rows_path = root / "evidence/repair_gate_rows.jsonl"
    existing = read_jsonl(rows_path)
    repaired: list[dict[str, Any]] = []
    for old_row in selected:
        task_id = str(old_row["task_id"])
        if task_id in existing:
            row = existing[task_id]
        else:
            print(json.dumps({"event": "repair_gate_start", "ordered_index": old_row["ordered_index"], "task_id": task_id}, sort_keys=True), flush=True)
            row = qualify_repaired(
                phase_root=gate, old_root=old_root, ordered=ordered,
                staged_root=args.staged_root.resolve(), source_bases=[p.resolve() for p in args.source_base],
                old_row=old_row, qualifier=args.qualifier.resolve(), apptainer=args.apptainer.resolve(),
                python_bin=args.python_bin.resolve(), relay=args.relay.resolve(),
                relay_manifest_sha256=relay_manifest_sha256, runtime_manifest_sha256=runtime_manifest_sha256,
                qualifier_timeout_s=args.qualifier_timeout_s, phase_label="REPAIR_GATE",
            )
            append_jsonl(rows_path, row)
        repaired.append(row)
        print(json.dumps({"event": "repair_gate_row", "ordered_index": old_row["ordered_index"], "task_id": task_id, "status": row.get("status")}, sort_keys=True), flush=True)
    passed = [pass_gate_row(row, relay_manifest_sha256=relay_manifest_sha256, runtime_manifest_sha256=runtime_manifest_sha256) for row in repaired]
    summary = {
        "schema_version": "formal_v23_shared_runtime_repair_gate_v1",
        "status": "FORMAL_V23_SHARED_RUNTIME_REPAIR_GATE_PASS" if all(passed) else "FORMAL_V23_SHARED_RUNTIME_REPAIR_GATE_FAILED",
        "rows": len(repaired),
        "pass_count": sum(passed),
        "selected_task_ids": [row["task_id"] for row in repaired],
        "row_statuses": {row["task_id"]: row.get("status") for row in repaired},
        "relay_manifest_sha256": relay_manifest_sha256,
        "runtime_manifest_sha256": runtime_manifest_sha256,
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
    }
    atomic_json(root / "evidence/repair_gate_summary.json", summary)
    atomic_json(root / "evidence/state.json", summary)
    print(json.dumps(summary, sort_keys=True), flush=True)
    return 0 if all(passed) else 10


def run_replay(args: argparse.Namespace, *, relay_manifest_sha256: str, runtime_manifest_sha256: str) -> int:
    root = args.root.resolve()
    old_root = args.old_root.resolve()
    gate_summary = json.loads((root / "evidence/repair_gate_summary.json").read_text(encoding="utf-8"))
    if gate_summary.get("status") != "FORMAL_V23_SHARED_RUNTIME_REPAIR_GATE_PASS":
        raise SystemExit("cannot replay before an 8/8 repair gate PASS")
    if gate_summary.get("relay_manifest_sha256") != relay_manifest_sha256 or gate_summary.get("runtime_manifest_sha256") != runtime_manifest_sha256:
        raise SystemExit("repair gate manifest identity mismatch")
    ordered = load_tasks(args.ordered_universe.resolve())
    rows = old_rows(old_root)
    replay = phase_dirs(root, "replay86")
    rows_path = root / "evidence/replay86_rows.jsonl"
    existing = read_jsonl(rows_path)
    repaired: list[dict[str, Any]] = []
    for old_row in sorted(rows.values(), key=lambda row: int(row["ordered_index"])):
        task_id = str(old_row["task_id"])
        if task_id in existing:
            row = existing[task_id]
        else:
            print(json.dumps({"event": "replay_start", "ordered_index": old_row["ordered_index"], "task_id": task_id}, sort_keys=True), flush=True)
            row = qualify_repaired(
                phase_root=replay, old_root=old_root, ordered=ordered,
                staged_root=args.staged_root.resolve(), source_bases=[p.resolve() for p in args.source_base],
                old_row=old_row, qualifier=args.qualifier.resolve(), apptainer=args.apptainer.resolve(),
                python_bin=args.python_bin.resolve(), relay=args.relay.resolve(),
                relay_manifest_sha256=relay_manifest_sha256, runtime_manifest_sha256=runtime_manifest_sha256,
                qualifier_timeout_s=args.qualifier_timeout_s, phase_label="REPLAY_86",
            )
            append_jsonl(rows_path, row)
        repaired.append(row)
        print(json.dumps({"event": "replay_row", "ordered_index": old_row["ordered_index"], "task_id": task_id, "status": row.get("status")}, sort_keys=True), flush=True)
    allowed = {"RUNTIME_QUALIFIED", "RUNTIME_QUALIFICATION_FAILED", "TASK_SPECIFIC_VERIFIER_CONTRACT_FAILURE"}
    blockers = [row for row in repaired if row.get("status") not in allowed]
    identities_ok = all(
        row.get("relay_manifest_sha256") == relay_manifest_sha256
        and row.get("runtime_manifest_sha256") == runtime_manifest_sha256
        and all_zero(row)
        for row in repaired
    )
    passed = len(repaired) == EXPECTED_OLD_ROWS and not blockers and identities_ok
    summary = {
        "schema_version": "formal_v23_single_runtime_requalification_v1",
        "status": "FORMAL_V23_SINGLE_RUNTIME_REQUALIFICATION_PASS" if passed else "FORMAL_V23_SINGLE_RUNTIME_REQUALIFICATION_BLOCKED",
        "rows": len(repaired),
        "status_counts": {status: sum(row.get("status") == status for row in repaired) for status in sorted({str(row.get("status")) for row in repaired})},
        "blocker_task_ids": [row["task_id"] for row in blockers],
        "relay_manifest_sha256": relay_manifest_sha256,
        "runtime_manifest_sha256": runtime_manifest_sha256,
        "counters_zero": identities_ok,
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
    }
    atomic_json(root / "evidence/replay86_summary.json", summary)
    atomic_json(root / "evidence/state.json", summary)
    if not passed:
        print(json.dumps(summary, sort_keys=True), flush=True)
        return 11

    raw_path = root / "evidence/raw_qualification.jsonl"
    if raw_path.exists() and raw_path.stat().st_size:
        raise SystemExit(f"refusing to seed a non-empty continuation ledger: {raw_path}")
    builds_path = root / "evidence/builds.jsonl"
    for row in repaired:
        seeded = dict(row)
        seeded["role_attempt"] = "REPAIRED_RUNTIME_REPLAY"
        append_jsonl(raw_path, seeded)
        sif_path = old_root / "sif" / f"{row['task_id']}.sif"
        append_jsonl(builds_path, {
            "task_id": row["task_id"], "ordered_index": int(row["ordered_index"]),
            "status": "REUSED_EXISTING_SIF",
            "sif_path": str(sif_path), "sif_bytes": sif_path.stat().st_size,
            "sif_sha256": sha256(sif_path),
            "runtime_version": runtime_manifest_sha256,
            "relay_manifest_sha256": relay_manifest_sha256,
        })
    atomic_json(root / "evidence/state.json", {**summary, "status": "REPLAY_PASS_READY_FOR_CONTINUATION"})
    print(json.dumps({"event": "replay_seeded", "rows": len(repaired), "status": "REPLAY_PASS_READY_FOR_CONTINUATION"}, sort_keys=True), flush=True)
    return 0


def run_continuation(args: argparse.Namespace, *, relay_manifest_sha256: str, runtime_manifest_sha256: str) -> int:
    root = args.root.resolve()
    replay_summary = json.loads((root / "evidence/replay86_summary.json").read_text(encoding="utf-8"))
    if replay_summary.get("status") != "FORMAL_V23_SINGLE_RUNTIME_REQUALIFICATION_PASS":
        raise SystemExit("cannot continue before complete 86-row replay PASS")
    command = [
        str(args.python_bin.resolve()), str(args.clean_pool_runner.resolve()),
        "--root", str(root), "--ordered-universe", str(args.ordered_universe.resolve()),
        "--blind-proposal", str(args.blind_proposal.resolve()),
        "--training-proposal", str(args.training_proposal.resolve()),
        "--staged-root", str(args.staged_root.resolve()),
        "--qualifier", str(args.qualifier.resolve()), "--apptainer", str(args.apptainer.resolve()),
        "--python", str(args.python_bin.resolve()), "--dependency-relay", str(args.relay.resolve()),
        "--runtime-version", RUNTIME_VERSION,
        "--runtime-manifest-sha256", runtime_manifest_sha256,
        "--relay-version", RELAY_VERSION,
        "--relay-manifest-sha256", relay_manifest_sha256,
    ]
    for source in args.source_base:
        command.extend(["--source-base", str(source.resolve())])
    log = root / "logs/phase_a_continuation.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    runner_repo = args.clean_pool_runner.resolve().parents[1]
    with log.open("w", encoding="utf-8") as handle:
        handle.write("$ " + " ".join(command) + "\n")
        handle.flush()
        proc = subprocess.run(
            command, cwd=root,
            env={**os.environ, **{"PYTHONPATH": str(runner_repo / "src") + ":" + str(runner_repo / "scripts")}},
            stdout=handle, stderr=subprocess.STDOUT, text=True, check=False,
        )
        handle.flush()
        os.fsync(handle.fileno())
    atomic_json(root / "evidence/continuation_process.json", {
        "returncode": proc.returncode,
        "log": str(log),
        "runtime_version": RUNTIME_VERSION,
        "runtime_manifest_sha256": runtime_manifest_sha256,
        "relay_manifest_sha256": relay_manifest_sha256,
        "model_calls": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
    })
    return proc.returncode


def main() -> int:
    os.umask(0o022)
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("gate", "replay86", "continue"), required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--old-root", type=Path, required=True)
    parser.add_argument("--ordered-universe", type=Path, required=True)
    parser.add_argument("--staged-root", type=Path, required=True)
    parser.add_argument("--source-base", type=Path, action="append", required=True)
    parser.add_argument("--qualifier", type=Path, required=True)
    parser.add_argument("--clean-pool-runner", type=Path, required=True)
    parser.add_argument("--blind-proposal", type=Path, required=True)
    parser.add_argument("--training-proposal", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--python", dest="python_bin", type=Path, required=True)
    parser.add_argument("--relay", type=Path, required=True)
    parser.add_argument("--relay-manifest", type=Path, required=True)
    parser.add_argument("--runtime-manifest", type=Path, required=True)
    parser.add_argument("--qualifier-timeout-s", type=float, default=3600.0)
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    relay_manifest = json.loads(args.relay_manifest.resolve().read_text(encoding="utf-8"))
    relay_manifest_sha256 = str(relay_manifest["manifest_sha256"])
    runtime_manifest_sha256 = runtime_manifest(REPO_ROOT, args.runtime_manifest.resolve())
    if args.phase == "gate":
        return run_gate(args, relay_manifest_sha256=relay_manifest_sha256, runtime_manifest_sha256=runtime_manifest_sha256)
    if args.phase == "replay86":
        return run_replay(args, relay_manifest_sha256=relay_manifest_sha256, runtime_manifest_sha256=runtime_manifest_sha256)
    return run_continuation(args, relay_manifest_sha256=relay_manifest_sha256, runtime_manifest_sha256=runtime_manifest_sha256)


if __name__ == "__main__":
    raise SystemExit(main())
