#!/usr/bin/env python3
"""Model-free Formal v2.3 clean-pool qualification and deterministic freeze.

This runner implements Protocol 99's two-level selection rule without importing
Qwen, vLLM, Ray, a critic, a teacher, or an optimizer.  It is intentionally
restartable: raw per-task qualification rows are append-only, while the final
role manifests are written only after all required roles have been filled.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import time
from typing import Any


SOURCE_COMMIT = "99f4c74b75faacf21e53d3dc01df170902e924cb"
DATASET_REVISION = "26ecf78458e7f756e4d06780d5fbf3dd78e91815"
PRIMARY_COUNT = 16
ALTERNATE_COUNT = 8
TRAINING_COUNT = 96


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, path)


def append_jsonl(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def read_jsonl(path: Path) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return result
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        task_id = str(row["task_id"])
        if task_id in result:
            raise RuntimeError(f"duplicate raw qualification row at {path}:{line_number}: {task_id}")
        result[task_id] = row
    return result


def command_env(root: Path) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "APPTAINER_CACHEDIR": str(root / "cache"),
            "APPTAINER_TMPDIR": str(root / "tmp"),
            "TMPDIR": str(root / "tmp"),
            "APPTAINER_IGNORE_SUBUID": "1",
            "PYTHONUNBUFFERED": "1",
        }
    )
    return env


def load_tasks(path: Path) -> dict[int, dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {int(row["ordered_index"]): row for row in payload["tasks"]}


def proposal_rows(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return sorted(payload["tasks"], key=lambda row: int(row["ordered_index"]))


def validate_source(item: dict[str, Any], task_dir: Path, source_dir: Path) -> None:
    if not task_dir.is_dir():
        raise RuntimeError(f"missing staged task directory: {task_dir}")
    if not source_dir.is_dir():
        raise RuntimeError(f"missing canonical source task directory: {source_dir}")
    expected = str(item["task_tree_sha256"])
    actual = tree_sha256(source_dir)
    if actual != expected:
        raise RuntimeError(f"canonical source tree hash mismatch for {item['task_id']}: {actual} != {expected}")
    required = (
        "environment/container.def",
        "environment/task.json",
        "environment/test_initial_state.py",
        "instruction.md",
        "task.toml",
        "solution/solve.sh",
        "tests/test.sh",
        "tests/test_final_state.py",
    )
    missing = [relative for relative in required if not (source_dir / relative).is_file()]
    if missing:
        raise RuntimeError(f"required source files missing for {item['task_id']}: {missing}")


def build_sif(
    *, root: Path, task_id: str, task_dir: Path, sif_path: Path, apptainer: Path,
    log_path: Path, timeout_s: float,
) -> dict[str, Any]:
    started = time.time()
    if sif_path.is_file() and sif_path.stat().st_size > 0:
        return {
            "status": "REUSED_EXISTING_SIF",
            "sif_path": str(sif_path),
            "sif_bytes": sif_path.stat().st_size,
            "sif_sha256": sha256_file(sif_path),
            "log_path": str(log_path),
            "started_at": started,
            "finished_at": time.time(),
        }
    sif_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        str(apptainer), "build", "--ignore-subuid", "--fakeroot", "--disable-cache",
        str(sif_path), "container.def",
    ]
    try:
        with log_path.open("w", encoding="utf-8") as handle:
            handle.write("$ " + " ".join(shlex.quote(x) for x in command) + "\n")
            handle.flush()
            proc = subprocess.run(
                command, cwd=task_dir, env=command_env(root), stdout=handle,
                stderr=subprocess.STDOUT, text=True, check=False, timeout=timeout_s,
            )
            handle.flush()
            os.fsync(handle.fileno())
    except subprocess.TimeoutExpired:
        return {
            "status": "BUILD_TIMEOUT_INFRA_REVIEW",
            "sif_path": str(sif_path), "log_path": str(log_path),
            "started_at": started, "finished_at": time.time(),
        }
    if proc.returncode != 0 or not sif_path.is_file() or sif_path.stat().st_size == 0:
        return {
            "status": "BUILD_FAILURE_REVIEW",
            "returncode": proc.returncode, "sif_path": str(sif_path),
            "log_path": str(log_path), "started_at": started, "finished_at": time.time(),
        }
    return {
        "status": "BUILD_PASS", "returncode": proc.returncode,
        "sif_path": str(sif_path), "sif_bytes": sif_path.stat().st_size,
        "sif_sha256": sha256_file(sif_path), "log_path": str(log_path),
        "started_at": started, "finished_at": time.time(),
    }


def qualify_one(
    *, root: Path, task_id: str, ordered_index: int, task_dir: Path, sif_root: Path,
    runtime_root: Path, qualifier: Path, apptainer: Path, python_bin: Path,
    dependency_relay: Path, source_tree_sha256: str, qualifier_timeout_s: float,
    runtime_version: str, runtime_manifest_sha256: str, relay_version: str,
    relay_manifest_sha256: str,
) -> dict[str, Any]:
    task_run = root / "task_runs" / f"{ordered_index:04d}_{task_id}"
    task_run.mkdir(parents=True, exist_ok=True)
    link = task_run / task_id
    if not link.exists():
        link.symlink_to(task_dir)
    output = root / "evidence" / "per_task" / f"{ordered_index:04d}_{task_id}.json"
    log = root / "logs" / f"{ordered_index:04d}_{task_id}.qualification.log"
    command = [
        str(python_bin), str(qualifier), "--task-root", str(task_run),
        "--sif-root", str(sif_root), "--runtime-root", str(runtime_root / task_id),
        "--apptainer", str(apptainer), "--source-commit", SOURCE_COMMIT,
        "--dependency-relay", str(dependency_relay), "--output", str(output),
        "--runtime-version", runtime_version,
        "--runtime-manifest-sha256", runtime_manifest_sha256,
        "--relay-version", relay_version,
        "--relay-manifest-sha256", relay_manifest_sha256,
    ]
    log.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with log.open("w", encoding="utf-8") as handle:
        handle.write("$ " + " ".join(shlex.quote(x) for x in command) + "\n")
        handle.flush()
        try:
            proc = subprocess.run(
                command, cwd=root, env={**command_env(root), "PYTHONPATH": str(root / "repo" / "src")},
                stdout=handle, stderr=subprocess.STDOUT, text=True, check=False,
                timeout=qualifier_timeout_s,
            )
            returncode = proc.returncode
        except subprocess.TimeoutExpired:
            returncode = None
        handle.flush()
        os.fsync(handle.fileno())
    if not output.is_file():
        return {
            "task_id": task_id, "ordered_index": ordered_index,
            "status": "QUALIFIER_PROCESS_TIMEOUT_OR_MISSING_OUTPUT",
            "qualifier_returncode": returncode, "qualifier_log_path": str(log),
            "qualifier_output_path": str(output), "source_task_tree_sha256": source_tree_sha256,
            "started_at": started, "finished_at": time.time(),
        }
    payload = json.loads(output.read_text(encoding="utf-8"))
    rows = payload.get("tasks", [])
    if len(rows) != 1 or rows[0].get("task_id") != task_id:
        raise RuntimeError(f"qualifier output identity mismatch for {task_id}: {output}")
    row = dict(rows[0])
    row.update(
        {
            "ordered_index": ordered_index,
            "source_task_tree_sha256": source_tree_sha256,
            "qualifier_returncode": returncode,
            "qualifier_log_path": str(log),
            "qualifier_output_path": str(output),
            "model_calls": 0,
            "target_model_reward_rollouts": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "formal_evaluation_trajectories": 0,
            "started_at": started,
            "finished_at": time.time(),
        }
    )
    return row


def is_candidate_specific_failure(row: dict[str, Any]) -> bool:
    return row.get("status") in {
        "TASK_SPECIFIC_VERIFIER_CONTRACT_FAILURE",
        "RUNTIME_QUALIFICATION_FAILED",
    }


def main() -> int:
    os.umask(0o022)
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--ordered-universe", type=Path, required=True)
    ap.add_argument("--blind-proposal", type=Path, required=True)
    ap.add_argument("--training-proposal", type=Path, required=True)
    ap.add_argument("--staged-root", type=Path, required=True)
    ap.add_argument("--source-base", type=Path, action="append", required=True)
    ap.add_argument("--qualifier", type=Path, required=True)
    ap.add_argument("--apptainer", type=Path, required=True)
    ap.add_argument("--python", dest="python_bin", type=Path, required=True)
    ap.add_argument("--dependency-relay", type=Path, required=True)
    ap.add_argument("--runtime-version", required=True)
    ap.add_argument("--runtime-manifest-sha256", required=True)
    ap.add_argument("--relay-version", required=True)
    ap.add_argument("--relay-manifest-sha256", required=True)
    ap.add_argument("--build-timeout-s", type=float, default=1800.0)
    ap.add_argument("--qualifier-timeout-s", type=float, default=2400.0)
    args = ap.parse_args()

    root = args.root.resolve()
    for path in (root / "cache", root / "tmp", root / "sif", root / "runtime", root / "evidence"):
        path.mkdir(parents=True, exist_ok=True)
    ordered = load_tasks(args.ordered_universe)
    blind_rows = proposal_rows(args.blind_proposal)
    training_rows = proposal_rows(args.training_proposal)
    primary = [row for row in blind_rows if row.get("proposal_role") == "BLIND_PRIMARY_OR_ALTERNATE"][:PRIMARY_COUNT]
    alternates = blind_rows[PRIMARY_COUNT:PRIMARY_COUNT + ALTERNATE_COUNT]
    if len(primary) != PRIMARY_COUNT or len(alternates) != ALTERNATE_COUNT or len(training_rows) != TRAINING_COUNT:
        raise SystemExit("proposal counts do not match Protocol 99")
    initial_ids = {row["task_id"] for row in blind_rows + training_rows}
    replacements = [ordered[index] for index in sorted(ordered) if index > 252 and ordered[index]["task_id"] not in initial_ids]
    raw_path = root / "evidence" / "raw_qualification.jsonl"
    raw = read_jsonl(raw_path)
    build_path = root / "evidence" / "builds.jsonl"
    builds = read_jsonl(build_path)
    events = root / "evidence" / "events.jsonl"
    used_replacements: list[dict[str, Any]] = []
    stop_reason: str | None = None
    next_replacement = 0

    def obtain(item: dict[str, Any], role: str) -> dict[str, Any]:
        nonlocal stop_reason
        task_id = str(item["task_id"])
        idx = int(item["ordered_index"])
        if task_id in raw:
            row = dict(raw[task_id])
            row["role_attempt"] = role
            return row
        task_dir = args.staged_root / task_id
        source_candidates = [base / task_id for base in args.source_base if (base / task_id).is_dir()]
        if len(source_candidates) != 1:
            raise RuntimeError(f"expected exactly one canonical source for {task_id}, found {source_candidates}")
        source_dir = source_candidates[0]
        validate_source(item, task_dir, source_dir)
        sif = root / "sif" / f"{task_id}.sif"
        build = builds.get(task_id)
        if build is None:
            build = build_sif(
                root=root, task_id=task_id, task_dir=task_dir, sif_path=sif,
                apptainer=args.apptainer, log_path=root / "logs" / f"{idx:04d}_{task_id}.build.log",
                timeout_s=args.build_timeout_s,
            )
            append_jsonl(build_path, {"task_id": task_id, "ordered_index": idx, "source_task_tree_sha256": item["task_tree_sha256"], **build})
            builds[task_id] = build
        if build.get("status") not in {"BUILD_PASS", "REUSED_EXISTING_SIF"}:
            row = {
                "task_id": task_id, "ordered_index": idx, "status": build["status"],
                "source_task_tree_sha256": item["task_tree_sha256"], "build": build,
                "model_calls": 0, "target_model_reward_rollouts": 0, "optimizer_updates": 0,
                "critic_calls": 0, "teacher_forwards": 0, "formal_evaluation_trajectories": 0,
            }
        else:
            row = qualify_one(
                root=root, task_id=task_id, ordered_index=idx, task_dir=task_dir,
                sif_root=root / "sif", runtime_root=root / "runtime", qualifier=args.qualifier,
                apptainer=args.apptainer, python_bin=args.python_bin,
                dependency_relay=args.dependency_relay, source_tree_sha256=item["task_tree_sha256"],
                qualifier_timeout_s=args.qualifier_timeout_s,
                runtime_version=args.runtime_version,
                runtime_manifest_sha256=args.runtime_manifest_sha256,
                relay_version=args.relay_version,
                relay_manifest_sha256=args.relay_manifest_sha256,
            )
            if row.get("sif", {}).get("sha256") and build.get("sif_sha256") != row["sif"]["sha256"]:
                raise RuntimeError(f"SIF hash mismatch after qualification for {task_id}")
        row["source_relative_path"] = item.get("source_relative_path", task_id)
        row["source_task_tree_sha256"] = item["task_tree_sha256"]
        row["canonical_source_path"] = str(source_dir)
        row["staged_runtime_path"] = str(task_dir)
        row["role_attempt"] = role
        append_jsonl(raw_path, row)
        raw[task_id] = row
        append_jsonl(events, {"event": "qualified_candidate_recorded", "task_id": task_id, "ordered_index": idx, "role": role, "status": row.get("status"), "timestamp": time.time()})
        print(json.dumps({"event": "candidate", "ordered_index": idx, "task_id": task_id, "role": role, "status": row.get("status")}, sort_keys=True), flush=True)
        if not is_candidate_specific_failure(row) and row.get("status") != "RUNTIME_QUALIFIED":
            stop_reason = f"INFRA_OR_INTEGRITY_BLOCKED:{row.get('status')}:{task_id}"
        return row

    def next_qualified_replacement(role: str) -> dict[str, Any] | None:
        nonlocal next_replacement
        while next_replacement < len(replacements):
            item = replacements[next_replacement]
            next_replacement += 1
            row = obtain(item, role)
            used_replacements.append({"item": item, "row": row, "role": role})
            if stop_reason:
                return None
            if row.get("status") == "RUNTIME_QUALIFIED":
                return row
        return None

    primary_rows = [obtain(item, "BLIND_PRIMARY_PROPOSAL") for item in primary]
    alternate_rows = [obtain(item, "BLIND_ALTERNATE_PROPOSAL") for item in alternates]
    if stop_reason:
        atomic_json(root / "evidence" / "state.json", {"status": "BLOCKED", "reason": stop_reason, "model_calls": 0})
        return 2
    primary_failures = sum(row.get("status") != "RUNTIME_QUALIFIED" for row in primary_rows)
    qualified_alt = [row for row in alternate_rows if row.get("status") == "RUNTIME_QUALIFIED"]
    needed_alt_qualified = primary_failures + ALTERNATE_COUNT
    while len(qualified_alt) < needed_alt_qualified:
        row = next_qualified_replacement("BLIND_RESERVE_REPLACEMENT")
        if stop_reason:
            atomic_json(root / "evidence" / "state.json", {"status": "BLOCKED", "reason": stop_reason, "model_calls": 0})
            return 2
        if row is None:
            atomic_json(root / "evidence" / "state.json", {"status": "CLEAN_POOL_RUNTIME_QUALIFICATION_INCOMPLETE", "reason": "replacement stream exhausted while filling blind reserve", "model_calls": 0})
            return 3
        qualified_alt.append(row)
    primary_final = [row for row in primary_rows if row.get("status") == "RUNTIME_QUALIFIED"] + qualified_alt[:primary_failures]
    alternate_final = qualified_alt[primary_failures:primary_failures + ALTERNATE_COUNT]
    if len(primary_final) != PRIMARY_COUNT or len(alternate_final) != ALTERNATE_COUNT:
        raise RuntimeError("blind role allocation failed")

    training_final: list[dict[str, Any]] = []
    for item in training_rows:
        row = obtain(item, "TRAINING_SCREEN_PROPOSAL")
        if stop_reason:
            atomic_json(root / "evidence" / "state.json", {"status": "BLOCKED", "reason": stop_reason, "model_calls": 0})
            return 2
        if row.get("status") == "RUNTIME_QUALIFIED":
            training_final.append(row)
    while len(training_final) < TRAINING_COUNT:
        row = next_qualified_replacement("TRAINING_REPLACEMENT")
        if stop_reason:
            atomic_json(root / "evidence" / "state.json", {"status": "BLOCKED", "reason": stop_reason, "model_calls": 0})
            return 2
        if row is None:
            atomic_json(root / "evidence" / "state.json", {"status": "CLEAN_POOL_RUNTIME_QUALIFICATION_INCOMPLETE", "reason": "replacement stream exhausted while filling training pool", "model_calls": 0, "qualified_counts": {"blind_primary": len(primary_final), "blind_alternate": len(alternate_final), "training": len(training_final)}})
            return 3
        training_final.append(row)

    def manifest(name: str, rows: list[dict[str, Any]], role: str) -> dict[str, Any]:
        records = []
        for rank, row in enumerate(rows, 1):
            item = ordered[int(row["ordered_index"])]
            records.append({
                "rank": rank, "ordered_index": int(row["ordered_index"]), "task_id": row["task_id"],
                "source_relative_path": item.get("source_relative_path", row["task_id"]),
                "task_tree_sha256": item["task_tree_sha256"], "sif": row.get("sif"),
                "status": row.get("status"), "qualification_row_sha256": hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
                "role": role, "replacement": int(row["ordered_index"]) > 252,
                "runtime_version": row.get("runtime_version"),
                "runtime_manifest_sha256": row.get("runtime_manifest_sha256"),
                "relay_version": row.get("relay_version"),
                "relay_manifest_sha256": row.get("relay_manifest_sha256"),
                "timeout_contract": row.get("timeout_contract"),
            })
        return {
            "schema_version": "formal_v23_clean_pool_manifest_v1", "status": "FROZEN_MODEL_FREE",
            "manifest_name": name, "dataset_revision": DATASET_REVISION,
            "source_commit": SOURCE_COMMIT, "records": records, "model_calls": 0,
            "target_model_reward_rollouts": 0, "optimizer_updates": 0, "critic_calls": 0,
            "teacher_forwards": 0, "formal_evaluation_trajectories": 0,
        }

    output = root / "evidence" / "manifests"
    primary_manifest = manifest("formal_v23_clean_blind_primary_16", primary_final, "BLIND_PRIMARY")
    alternate_manifest = manifest("formal_v23_clean_blind_alternate_8", alternate_final, "BLIND_ALTERNATE")
    training_manifest = manifest("formal_v23_clean_training_screen_96", training_final, "TRAINING_SCREEN")
    for filename, payload in (("blind_primary_16.json", primary_manifest), ("blind_alternate_8.json", alternate_manifest), ("training_screen_96.json", training_manifest)):
        atomic_json(output / filename, payload)
    summary = {
        "schema_version": "formal_v23_clean_pool_qualification_summary_v1",
        "status": "PHASE_A_COMPLETE_MODEL_FREE",
        "ordered_universe": str(args.ordered_universe),
        "blind_primary_count": len(primary_final), "blind_alternate_count": len(alternate_final), "training_screen_count": len(training_final),
        "initial_primary_attempts": len(primary_rows), "initial_alternate_attempts": len(alternate_rows), "initial_training_attempts": len(training_rows),
        "replacement_attempts": len(used_replacements),
        "replacement_ordered_indices": [int(x["item"]["ordered_index"]) for x in used_replacements],
        "manifests": {name: {"path": str(output / filename), "sha256": sha256_file(output / filename)} for name, filename in (("blind_primary", "blind_primary_16.json"), ("blind_alternate", "blind_alternate_8.json"), ("training_screen", "training_screen_96.json"))},
        "counters": {"model_calls": 0, "target_model_reward_rollouts": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0, "formal_evaluation_trajectories": 0},
    }
    atomic_json(root / "evidence" / "phase_a_summary.json", summary)
    atomic_json(root / "evidence" / "state.json", {"status": "PHASE_A_COMPLETE_MODEL_FREE", "summary": summary})
    print(json.dumps(summary, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
