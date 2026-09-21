#!/usr/bin/env python3
"""Model-free triage for Formal v2.3 r1 requalification anomalies."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time
from typing import Any


RUNTIME_VERSION = "formal-v23-qualification-runtime-20260921-r1"
RELAY_VERSION = "formal-v23-shared-runtime-repair-20260921-r1"
SOURCE_COMMIT = "99f4c74b75faacf21e53d3dc01df170902e924cb"
BLOCKER_IDS = ("task_000000_bd9b4fcf", "task_000000_ae44ef80")
REQUIRED_SOURCE_FILES = (
    "task.toml",
    "tests/test.sh",
    "tests/test_final_state.py",
    "environment/container.def",
    "solution/solve.sh",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def append_jsonl(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def tail_excerpt(path: Path, lines: int = 80) -> str | None:
    if not path.is_file():
        return None
    content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(content[-lines:])


def file_fingerprint(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"path": str(path), "exists": False}
    return {
        "path": str(path),
        "exists": True,
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def source_dir(source_bases: list[Path], task_id: str) -> Path:
    candidates = [base / task_id for base in source_bases if (base / task_id).is_dir()]
    if len(candidates) != 1:
        raise RuntimeError(f"expected one source directory for {task_id}, found {candidates}")
    return candidates[0]


def source_fingerprints(directory: Path) -> dict[str, Any]:
    return {relative: file_fingerprint(directory / relative) for relative in REQUIRED_SOURCE_FILES}


def compact_row(row: dict[str, Any], *, source_bases: list[Path]) -> dict[str, Any]:
    task_id = str(row["task_id"])
    log = Path(str(row.get("qualifier_log_path", "")))
    source = source_dir(source_bases, task_id)
    sif = row.get("sif") or {}
    return {
        "task_id": task_id,
        "ordered_index": int(row["ordered_index"]),
        "status": row.get("status"),
        "old_status": row.get("old_status"),
        "row_sha256": canonical_sha(row),
        "source_task_tree_sha256": row.get("source_task_tree_sha256"),
        "canonical_source_path": str(source),
        "source_files": source_fingerprints(source),
        "sif": {
            "path": sif.get("path"),
            "bytes": sif.get("bytes"),
            "sha256": sif.get("sha256"),
        },
        "runtime_version": row.get("runtime_version"),
        "runtime_manifest_sha256": row.get("runtime_manifest_sha256"),
        "relay_version": row.get("relay_version"),
        "relay_manifest_sha256": row.get("relay_manifest_sha256"),
        "timeout_contract": row.get("timeout_contract"),
        "pristine_verifier": row.get("pristine_verifier"),
        "reference_solution": row.get("reference_solution"),
        "final_verifier": row.get("final_verifier"),
        "reset_isolation": row.get("reset_isolation"),
        "teardown": row.get("teardown"),
        "qualifier_returncode": row.get("qualifier_returncode"),
        "qualifier_log": {
            "path": str(log),
            "exists": log.is_file(),
            "bytes": log.stat().st_size if log.is_file() else None,
            "sha256": sha256_file(log) if log.is_file() else None,
            "tail": tail_excerpt(log),
        },
    }


def command_env(root: Path) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "APPTAINER_CACHEDIR": str(root / "cache"),
            "APPTAINER_TMPDIR": str(root / "tmp"),
            "TMPDIR": str(root / "tmp"),
            "APPTAINER_IGNORE_SUBUID": "1",
            "PYTHONUNBUFFERED": "1",
            "PYTHONPATH": str(root / "repo" / "src"),
        }
    )
    return env


def build_instance_contract(
    relay: Path, manifest: dict[str, Any], host_log: Path | None = None
) -> tuple[tuple[str, ...], dict[str, str]]:
    binds = [
        f"{relay / 'root_local_bin'}:/root/.local/bin:ro",
        f"{relay / 'apt_archives'}:/var/cache/apt/archives",
        f"{relay / 'uv_cache'}:/root/.cache/uv",
    ]
    environment = {str(k): str(v) for k, v in manifest["instance_environment"].items()}
    if host_log is not None:
        host_log.parent.mkdir(parents=True, exist_ok=True)
        host_log.touch()
        binds.append(f"{host_log}:/tmp/formal_v23_apt_relay.log")
        environment["FORMAL_V23_APT_RELAY_LOG"] = "/tmp/formal_v23_apt_relay.log"
    return tuple(binds), environment


def diagnostic_command() -> str:
    return r"""set -eu
printf 'PATH=%s\nHOME=%s\n' "$PATH" "$HOME"
printf 'FORMAL_V23_RELAY_BIN='
printenv FORMAL_V23_RELAY_BIN || true
test ! -e /tests
test ! -e /logs/verifier/reward.txt
for name in apt-get curl env uv uvx; do
  path=$(command -v "$name" || true)
  printf 'RESOLVE_%s=%s\n' "$name" "$path"
  if [ -n "$path" ]; then sha256sum "$path"; fi
done
printf 'UV_CACHE_TOP_LEVEL\n'
find /root/.cache/uv -maxdepth 2 -mindepth 1 -printf '%y %p\n' | sort | head -80
"""


def run_diagnostic(
    *,
    task_id: str,
    row: dict[str, Any],
    source: Path,
    sif: Path,
    triage_root: Path,
    apptainer: Path,
    relay: Path,
    relay_manifest: dict[str, Any],
) -> dict[str, Any]:
    # Diagnostic-only: outside the six fixed qualification repetitions.
    from terminal_rlsd.termigen_env import (
        OuterLifecycleTimeoutError,
        TermiGenSifEnv,
        VerifierContractError,
    )

    timeout = float((row.get("timeout_contract") or {}).get("effective_verifier_timeout_sec", 300.0))
    tests = source / "tests"
    sif_sha = str((row.get("sif") or {}).get("sha256"))
    base_env = triage_root / "diagnostics" / task_id
    base_env.mkdir(parents=True, exist_ok=True)
    host_log = base_env / "apt_relay.log"
    binds, environment = build_instance_contract(relay, relay_manifest, host_log)
    output: dict[str, Any] = {
        "task_id": task_id,
        "ordered_index": int(row["ordered_index"]),
        "runtime_version": RUNTIME_VERSION,
        "runtime_manifest_sha256": row.get("runtime_manifest_sha256"),
        "relay_version": RELAY_VERSION,
        "relay_manifest_sha256": row.get("relay_manifest_sha256"),
        "diagnostic_only": True,
        "episodes": [],
    }

    def one_episode(label: str, run_solution_first: bool = False) -> None:
        episode_root = base_env / label
        env = TermiGenSifEnv(
            sif_path=sif,
            task_id=task_id,
            tests_path=tests,
            runtime_root=episode_root,
            apptainer_path=apptainer,
            source_commit=SOURCE_COMMIT,
            sif_sha256=sif_sha,
            agent_timeout_s=timeout,
            verifier_timeout_s=timeout,
            instance_binds=binds,
            instance_environment=environment,
        )
        episode: dict[str, Any] = {"label": label}
        try:
            episode["episode_id"] = env.reset()
            introspection = env.step(
                env._with_instance_environment(diagnostic_command()),  # type: ignore[attr-defined]
                timeout_s=timeout,
            )
            episode["introspection"] = introspection.to_dict()
            if run_solution_first:
                solution = (source / "solution" / "solve.sh").read_text(encoding="utf-8")
                solution_step = env.step(
                    f"bash -lc {shlex.quote(solution)}", timeout_s=timeout
                )
                episode["reference_solution_step"] = solution_step.to_dict()
            try:
                verification = env.verify(timeout_s=timeout)
                episode["verifier"] = verification.to_dict()
            except (VerifierContractError, OuterLifecycleTimeoutError, RuntimeError) as exc:
                episode["verifier"] = {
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

    one_episode("pristine")
    if task_id == "task_000000_bd9b4fcf":
        one_episode("reference_then_final", run_solution_first=True)
    output["apt_relay_log"] = file_fingerprint(host_log)
    if host_log.is_file():
        output["apt_relay_log"]["text"] = host_log.read_text(encoding="utf-8", errors="replace")
    return output


def run_probe(
    *,
    rep_root: Path,
    row: dict[str, Any],
    staged_root: Path,
    replay_root: Path,
    qualifier: Path,
    apptainer: Path,
    python_bin: Path,
    relay: Path,
    runtime_manifest_sha256: str,
    relay_manifest_sha256: str,
    timeout_s: float,
) -> dict[str, Any]:
    task_id = str(row["task_id"])
    ordered_index = int(row["ordered_index"])
    rep_root.mkdir(parents=True, exist_ok=True)
    repo_link = rep_root / "repo"
    if not repo_link.exists() and not repo_link.is_symlink():
        repo_link.symlink_to(qualifier.resolve().parents[1], target_is_directory=True)
    task_root = rep_root / "task_root"
    task_root.mkdir(parents=True, exist_ok=True)
    task_link = task_root / task_id
    if not task_link.exists():
        task_link.symlink_to(staged_root / task_id, target_is_directory=True)
    sif_root = rep_root / "sif"
    sif_root.mkdir(parents=True, exist_ok=True)
    source_sif = replay_root / "replay86" / "sif" / f"{task_id}.sif"
    target_sif = sif_root / f"{task_id}.sif"
    if target_sif.is_symlink() and not target_sif.exists():
        target_sif.unlink()
    if not target_sif.exists():
        target_sif.symlink_to(source_sif)
    output = rep_root / "evidence" / "qualifier.json"
    log = rep_root / "logs" / "qualifier.log"
    runtime_root = rep_root / "runtime"
    command = [
        str(python_bin),
        str(qualifier),
        "--task-root",
        str(task_root),
        "--sif-root",
        str(sif_root),
        "--runtime-root",
        str(runtime_root),
        "--apptainer",
        str(apptainer),
        "--source-commit",
        SOURCE_COMMIT,
        "--dependency-relay",
        str(relay),
        "--output",
        str(output),
        "--runtime-version",
        RUNTIME_VERSION,
        "--runtime-manifest-sha256",
        runtime_manifest_sha256,
        "--relay-version",
        RELAY_VERSION,
        "--relay-manifest-sha256",
        relay_manifest_sha256,
    ]
    log.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with log.open("w", encoding="utf-8") as handle:
        handle.write("$ " + " ".join(shlex.quote(item) for item in command) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
        try:
            proc = subprocess.run(
                command,
                cwd=rep_root,
                env=command_env(rep_root),
                stdout=handle,
                stderr=subprocess.STDOUT,
                text=True,
                check=False,
                timeout=timeout_s,
            )
            returncode: int | None = proc.returncode
        except subprocess.TimeoutExpired:
            returncode = None
        handle.flush()
        os.fsync(handle.fileno())
    payload = json.loads(output.read_text(encoding="utf-8")) if output.is_file() else None
    tasks = payload.get("tasks", []) if payload else []
    if len(tasks) != 1:
        raise RuntimeError(f"probe output missing exactly one task row: {output}")
    probe_row = tasks[0]
    return {
        "task_id": task_id,
        "ordered_index": ordered_index,
        "started_at": started,
        "finished_at": time.time(),
        "wall_seconds": time.time() - started,
        "returncode": returncode,
        "status": probe_row.get("status"),
        "probe_row": probe_row,
        "output_path": str(output),
        "output_sha256": sha256_file(output),
        "log_path": str(log),
        "log_sha256": sha256_file(log),
        "log_tail": tail_excerpt(log),
        "runtime_manifest_sha256": runtime_manifest_sha256,
        "relay_manifest_sha256": relay_manifest_sha256,
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
    }


def main() -> int:
    os.umask(0o022)
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--replay-root", type=Path, required=True)
    parser.add_argument("--old-root", type=Path, required=True)
    parser.add_argument("--ordered-universe", type=Path, required=True)
    parser.add_argument("--staged-root", type=Path, required=True)
    parser.add_argument("--source-base", type=Path, action="append", required=True)
    parser.add_argument("--qualifier", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--python", dest="python_bin", type=Path, required=True)
    parser.add_argument("--relay", type=Path, required=True)
    parser.add_argument("--relay-manifest", type=Path, required=True)
    parser.add_argument("--runtime-manifest", type=Path, required=True)
    parser.add_argument("--probe-timeout-s", type=float, default=3600.0)
    args = parser.parse_args()

    root = args.root.resolve()
    replay_root = args.replay_root.resolve()
    old_root = args.old_root.resolve()
    source_bases = [path.resolve() for path in args.source_base]
    root.mkdir(parents=True, exist_ok=True)
    replay_rows_path = replay_root / "evidence" / "replay86_rows.jsonl"
    replay_rows = read_jsonl(replay_rows_path)
    replay_summary_path = replay_root / "evidence" / "replay86_summary.json"
    replay_summary = json.loads(replay_summary_path.read_text(encoding="utf-8"))
    runtime_manifest = json.loads(args.runtime_manifest.resolve().read_text(encoding="utf-8"))
    relay_manifest = json.loads(args.relay_manifest.resolve().read_text(encoding="utf-8"))
    anomaly_rows = [row for row in replay_rows if row.get("status") != "RUNTIME_QUALIFIED"]
    if len(replay_rows) != 86 or len(anomaly_rows) != 5:
        raise SystemExit(
            f"expected stopped 86-row replay with five anomalies, got {len(replay_rows)} and {len(anomaly_rows)}"
        )

    summary_fingerprint = file_fingerprint(replay_summary_path)
    ledger_fingerprint = file_fingerprint(replay_rows_path)
    old_rows = {
        row["task_id"]: row
        for row in read_jsonl(old_root / "evidence" / "raw_qualification.jsonl")
    }
    compact_anomalies = []
    for row in sorted(anomaly_rows, key=lambda item: int(item["ordered_index"])):
        old = old_rows.get(row["task_id"])
        compact = compact_row(row, source_bases=source_bases)
        compact["pre_repair_status"] = old.get("status") if old else None
        compact["pre_repair_row_sha256"] = canonical_sha(old) if old else None
        compact["pre_repair_final_verifier"] = old.get("final_verifier") if old else None
        compact["pre_repair_reference_solution"] = old.get("reference_solution") if old else None
        compact_anomalies.append(compact)

    qualified = [row for row in replay_rows if row.get("status") == "RUNTIME_QUALIFIED"]
    tests_hash_to_rows: dict[str, list[dict[str, Any]]] = {}
    for row in qualified:
        source = source_dir(source_bases, str(row["task_id"]))
        digest = sha256_file(source / "tests" / "test.sh")
        tests_hash_to_rows.setdefault(digest, []).append(row)
    comparisons = []
    for blocker_id in BLOCKER_IDS:
        blocker = next(row for row in replay_rows if row["task_id"] == blocker_id)
        source = source_dir(source_bases, blocker_id)
        test_hash = sha256_file(source / "tests" / "test.sh")
        candidates = sorted(
            tests_hash_to_rows.get(test_hash, []),
            key=lambda item: int(item["ordered_index"]),
        )
        comparisons.append(
            {
                "blocker_task_id": blocker_id,
                "blocker_ordered_index": int(blocker["ordered_index"]),
                "canonical_tests_test_sh_sha256": test_hash,
                "passing_comparison": compact_row(candidates[0], source_bases=source_bases)
                if candidates
                else None,
                "passing_comparison_candidates": [
                    {"task_id": item["task_id"], "ordered_index": int(item["ordered_index"])}
                    for item in candidates[:10]
                ],
            }
        )

    snapshot = {
        "schema_version": "formal_v23_r1_stopped_replay_snapshot_v1",
        "replay_summary": replay_summary,
        "replay_summary_file": summary_fingerprint,
        "replay_ledger_file": ledger_fingerprint,
        "runtime_manifest": {
            "runtime_version": runtime_manifest.get("runtime_version"),
            "manifest_sha256": runtime_manifest.get("manifest_sha256"),
        },
        "relay_manifest": {
            "relay_version": relay_manifest.get("relay_version"),
            "manifest_sha256": relay_manifest.get("manifest_sha256"),
        },
        "row_count": len(replay_rows),
        "row_status_counts": {
            status: sum(row.get("status") == status for row in replay_rows)
            for status in sorted({str(row.get("status")) for row in replay_rows})
        },
        "all_rows_compact": [
            {
                "task_id": row.get("task_id"),
                "ordered_index": int(row["ordered_index"]),
                "status": row.get("status"),
                "old_status": row.get("old_status"),
                "row_sha256": canonical_sha(row),
                "source_task_tree_sha256": row.get("source_task_tree_sha256"),
                "sif_sha256": (row.get("sif") or {}).get("sha256"),
                "sif_bytes": (row.get("sif") or {}).get("bytes"),
                "timeout_contract": row.get("timeout_contract"),
            }
            for row in sorted(replay_rows, key=lambda item: int(item["ordered_index"]))
        ],
        "anomalies": compact_anomalies,
        "same_verifier_comparisons": comparisons,
        "counters": {
            "model_calls": 0,
            "target_model_reward_rollouts": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "formal_evaluation_trajectories": 0,
        },
        "ordered_index_219_plus_started": False,
    }
    atomic_json(root / "evidence" / "stopped_replay_snapshot.json", snapshot)

    probe_path = root / "evidence" / "blocker_reprobes.jsonl"
    existing = {
        (record.get("task_id"), int(record.get("repetition", -1)))
        for record in read_jsonl(probe_path)
    }
    for blocker_id in BLOCKER_IDS:
        row = next(item for item in replay_rows if item["task_id"] == blocker_id)
        for repetition in range(1, 4):
            key = (blocker_id, repetition)
            if key in existing:
                continue
            rep_root = root / "reprobes" / blocker_id / f"rep_{repetition:02d}"
            result = run_probe(
                rep_root=rep_root,
                row=row,
                staged_root=args.staged_root.resolve(),
                replay_root=replay_root,
                qualifier=args.qualifier.resolve(),
                apptainer=args.apptainer.resolve(),
                python_bin=args.python_bin.resolve(),
                relay=args.relay.resolve(),
                runtime_manifest_sha256=str(runtime_manifest["manifest_sha256"]),
                relay_manifest_sha256=str(relay_manifest["manifest_sha256"]),
                timeout_s=args.probe_timeout_s,
            )
            result["repetition"] = repetition
            result["original_replay_status"] = row.get("status")
            append_jsonl(probe_path, result)
            existing.add(key)
            print(
                json.dumps(
                    {
                        "event": "blocker_reprobe",
                        "task_id": blocker_id,
                        "repetition": repetition,
                        "status": result["status"],
                    },
                    sort_keys=True,
                ),
                flush=True,
            )

    reprobes = read_jsonl(probe_path)
    patterns = {}
    for blocker_id in BLOCKER_IDS:
        rows = [record for record in reprobes if record.get("task_id") == blocker_id]
        statuses = [
            record.get("status")
            for record in sorted(rows, key=lambda item: int(item["repetition"]))
        ]
        if len(statuses) != 3:
            pattern = "INCOMPLETE"
        elif all(status == "BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY" for status in statuses):
            pattern = "3_OF_3_BLOCKED_DETERMINISTIC"
        elif all(status == "RUNTIME_QUALIFIED" for status in statuses):
            pattern = "3_OF_3_PASS_TRANSIENT_REPLAY_NOT_PROVEN"
        else:
            pattern = "MIXED_PASS_BLOCK_RUNTIME_NONDETERMINISM"
        patterns[blocker_id] = {"statuses": statuses, "classification": pattern}
    atomic_json(
        root / "evidence" / "blocker_reprobe_summary.json",
        {
            "schema_version": "formal_v23_r1_blocker_reprobe_summary_v1",
            "repetitions_per_blocker": 3,
            "patterns": patterns,
            "runtime_version": RUNTIME_VERSION,
            "runtime_manifest_sha256": runtime_manifest["manifest_sha256"],
            "relay_version": RELAY_VERSION,
            "relay_manifest_sha256": relay_manifest["manifest_sha256"],
            "counters": snapshot["counters"],
        },
    )

    # Diagnostic-only path introspection and verifier stdout/stderr capture is
    # intentionally run after the six fixed repetitions.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    diagnostics = {}
    for blocker_id in BLOCKER_IDS:
        row = next(item for item in replay_rows if item["task_id"] == blocker_id)
        source = source_dir(source_bases, blocker_id)
        sif = replay_root / "replay86" / "sif" / f"{blocker_id}.sif"
        diagnostics[blocker_id] = run_diagnostic(
            task_id=blocker_id,
            row=row,
            source=source,
            sif=sif,
            triage_root=root,
            apptainer=args.apptainer.resolve(),
            relay=args.relay.resolve(),
            relay_manifest=relay_manifest,
        )
    atomic_json(
        root / "evidence" / "blocker_diagnostics.json",
        {
            "schema_version": "formal_v23_r1_blocker_diagnostics_v1",
            "diagnostic_only": True,
            "runtime_version": RUNTIME_VERSION,
            "runtime_manifest_sha256": runtime_manifest["manifest_sha256"],
            "relay_version": RELAY_VERSION,
            "relay_manifest_sha256": relay_manifest["manifest_sha256"],
            "tasks": diagnostics,
            "counters": snapshot["counters"],
        },
    )

    aggregate = "REQUALIFICATION_ANOMALIES_UNRESOLVED"
    if any(
        value["classification"] == "MIXED_PASS_BLOCK_RUNTIME_NONDETERMINISM"
        for value in patterns.values()
    ):
        aggregate = "R1_RUNTIME_NONDETERMINISTIC_REPAIR_REQUIRED"
    elif any(
        value["classification"] == "3_OF_3_PASS_TRANSIENT_REPLAY_NOT_PROVEN"
        for value in patterns.values()
    ):
        aggregate = "R1_RUNTIME_NONDETERMINISTIC_REPAIR_REQUIRED"
    atomic_json(
        root / "evidence" / "aggregate_triage.json",
        {
            "schema_version": "formal_v23_r1_anomaly_aggregate_v1",
            "aggregate_status_preliminary": aggregate,
            "replay_status": replay_summary.get("status"),
            "replay_status_counts": replay_summary.get("status_counts"),
            "blocker_reprobe_patterns": patterns,
            "failure_rows": [
                {
                    "task_id": item["task_id"],
                    "ordered_index": int(item["ordered_index"]),
                    "pre_repair_status": item.get("old_status"),
                    "r1_status": item.get("status"),
                    "classification": "UNRESOLVED_FAILURE",
                }
                for item in compact_anomalies
                if item.get("status") == "RUNTIME_QUALIFICATION_FAILED"
            ],
            "counters": snapshot["counters"],
            "ordered_index_219_plus_started": False,
        },
    )
    print(
        json.dumps(
            {"event": "triage_complete", "aggregate_status_preliminary": aggregate},
            sort_keys=True,
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
