#!/usr/bin/env python3
"""Model-free source-resolution preflight for the frozen Formal v2.3 screen.

This tool only resolves and hashes already-frozen task assets.  It never imports
the model, vLLM, Ray, SkyRL, a critic, a teacher, or an optimizer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any


SCHEMA = "formal_v23_h8_source_resolution_manifest_v1"
STATUS = "FORMAL_V23_H8_SOURCE_RESOLUTION_MODEL_FREE_PASS"
EXPECTED_TASKS = 96
REQUIRED_FILES = (
    "environment/container.def",
    "environment/task.json",
    "environment/test_initial_state.py",
    "instruction.md",
    "task.toml",
    "solution/solve.sh",
    "tests/test.sh",
    "tests/test_final_state.py",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_sha256(root: Path) -> str:
    """Exactly match formal_v23_clean_pool_qualification.tree_sha256."""
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def write_fsync_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def write_fsync_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def fail(message: str) -> "NoReturn":
    raise SystemExit(f"FORMAL_SCREEN_SOURCE_ASSET_INTEGRITY_BLOCKED: {message}")


def resolve_source(
    phase_row: dict[str, Any],
    source_roots: list[Path],
    expected_tree_sha256: str,
) -> tuple[Path, str, list[str]]:
    """Resolve by frozen provenance and exact bytes, never by outcome."""
    candidates: list[tuple[Path, str]] = []
    historical_value = str(phase_row.get("canonical_source_path") or "").strip()
    if historical_value:
        candidates.append((Path(historical_value), "phase_a_historical_canonical_source"))
    relative = str(phase_row.get("source_relative_path") or "").strip()
    if not relative:
        fail(f"missing frozen source-relative path for {phase_row.get('task_id')}")
    for root in source_roots:
        candidates.append((root / relative, f"pinned_source_root:{root}"))

    matching: list[tuple[Path, str]] = []
    existing_candidates: list[str] = []
    for candidate, provenance in candidates:
        if not candidate.is_dir():
            continue
        existing_candidates.append(str(candidate))
        try:
            if tree_sha256(candidate) == expected_tree_sha256:
                matching.append((candidate, provenance))
        except OSError:
            continue
    if not matching:
        fail(
            f"no exact source tree for {phase_row.get('task_id')}; "
            f"existing_candidates={existing_candidates}"
        )
    selected, provenance = matching[0]
    return selected, provenance, [str(path) for path, _ in matching]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--screen-manifest", type=Path, required=True)
    parser.add_argument("--phase-training-manifest", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, action="append", required=True)
    parser.add_argument("--output-manifest", type=Path, required=True)
    parser.add_argument("--output-ledger", type=Path, required=True)
    parser.add_argument("--output-summary", type=Path, required=True)
    args = parser.parse_args()

    screen = json.loads(args.screen_manifest.read_text(encoding="utf-8"))
    phase = json.loads(args.phase_training_manifest.read_text(encoding="utf-8"))
    tasks = screen.get("screening_tasks")
    phase_records = phase.get("records")
    if not isinstance(tasks, list) or len(tasks) != EXPECTED_TASKS:
        fail("frozen screening manifest does not contain 96 tasks")
    if not isinstance(phase_records, list) or len(phase_records) != EXPECTED_TASKS:
        fail("Phase-A training-screen manifest does not contain 96 records")

    by_task: dict[str, dict[str, Any]] = {}
    for row in phase_records:
        task_id = str(row.get("task_id", ""))
        if not task_id or task_id in by_task:
            fail(f"duplicate/invalid Phase-A task identity: {task_id}")
        by_task[task_id] = row

    records: list[dict[str, Any]] = []
    for task in sorted(tasks, key=lambda item: int(item["screen_rank"])):
        task_id = str(task["task_id"])
        phase_row = by_task.get(task_id)
        if phase_row is None:
            fail(f"task absent from Phase-A training-screen manifest: {task_id}")
        if int(phase_row["rank"]) != int(task["screen_rank"]):
            fail(f"rank mismatch for {task_id}")
        if int(phase_row["ordered_index"]) != int(task["ordered_index"]):
            fail(f"ordered-index mismatch for {task_id}")
        if phase_row.get("task_tree_sha256") != task.get("task_tree_sha256"):
            fail(f"task-tree identity mismatch for {task_id}")
        if phase_row.get("source_relative_path") != task.get("source_relative_task_path"):
            fail(f"source-relative identity mismatch for {task_id}")
        if phase_row.get("sif", {}).get("sha256") != task.get("sif", {}).get("sha256"):
            fail(f"SIF identity mismatch for {task_id}")
        if int(phase_row.get("sif", {}).get("bytes", -1)) != int(task.get("sif", {}).get("bytes", -2)):
            fail(f"SIF byte-count mismatch for {task_id}")

        source_path, provenance, matching_sources = resolve_source(
            phase_row,
            args.source_root,
            str(task["task_tree_sha256"]),
        )
        missing = [relative for relative in REQUIRED_FILES if not (source_path / relative).is_file()]
        if missing:
            fail(f"required source files missing for {task_id}: {missing}")
        actual_tree = tree_sha256(source_path)
        if actual_tree != task["task_tree_sha256"]:
            fail(f"source tree hash mismatch for {task_id}: {actual_tree}")

        instruction = source_path / "instruction.md"
        task_json = source_path / "environment/task.json"
        task_toml = source_path / "task.toml"
        tests_root = source_path / "tests"
        if not any(tests_root.iterdir()):
            fail(f"tests subtree is empty for {task_id}")
        sif_path = Path(task["sif"]["path"])
        if not sif_path.is_file() or sif_path.stat().st_size != int(task["sif"]["bytes"]):
            fail(f"SIF size gate failed for {task_id}: {sif_path}")
        sif_hash = sha256_file(sif_path)
        if sif_hash != task["sif"]["sha256"]:
            fail(f"SIF hash gate failed for {task_id}: {sif_hash}")

        records.append(
            {
                "screen_rank": int(task["screen_rank"]),
                "ordered_index": int(task["ordered_index"]),
                "task_id": task_id,
                "qualified_rank": int(task["qualified_rank"]),
                "primary_family": task.get("primary_family"),
                # Keep the protocol-facing frozen name and the runner-facing
                # compatibility alias. Both are copied from the frozen task
                # manifest; neither is inferred from screening outcomes.
                "task_tree_sha256": task["task_tree_sha256"],
                "frozen_task_tree_sha256": task["task_tree_sha256"],
                "frozen_type_record_sha256": task.get("type_record_sha256"),
                "resolved_canonical_source_path": str(source_path),
                "source_resolution_provenance": provenance,
                "matching_exact_source_paths": matching_sources,
                "phase_a_canonical_source_path": phase_row.get("canonical_source_path"),
                "phase_a_qualification_row_sha256": phase_row.get("qualification_row_sha256"),
                "source_relative_task_path": task["source_relative_task_path"],
                "instruction_path": str(instruction),
                "instruction_sha256": sha256_file(instruction),
                "task_json_path": str(task_json),
                "task_json_sha256": sha256_file(task_json),
                "task_toml_path": str(task_toml),
                "task_toml_sha256": sha256_file(task_toml),
                "tests_path": str(tests_root),
                "tests_tree_sha256": tree_sha256(tests_root),
                "recomputed_task_tree_sha256": actual_tree,
                "task_tree_sha256_match": actual_tree == task["task_tree_sha256"],
                "sif": {
                    "path": str(sif_path),
                    "bytes": int(task["sif"]["bytes"]),
                    "sha256": sif_hash,
                    "frozen_sha256": task["sif"]["sha256"],
                },
                "model_calls": 0,
                "target_model_reward_rollouts": 0,
                "optimizer_updates": 0,
                "critic_calls": 0,
                "teacher_forwards": 0,
                "formal_evaluation_trajectories": 0,
            }
        )

    body: dict[str, Any] = {
        "schema_version": SCHEMA,
        "status": STATUS,
        "screening_manifest_sha256": screen["canonical_manifest_sha256"],
        "phase_training_manifest_sha256": sha256_file(args.phase_training_manifest),
        "source_roots": [str(root) for root in args.source_root],
        "record_count": len(records),
        "records": records,
        "replacement_ordered_indices_audited": [253, 254, 255, 256],
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
    }
    body["canonical_manifest_sha256"] = canonical_sha(body)
    write_fsync_json(args.output_manifest, body)
    write_fsync_jsonl(
        args.output_ledger,
        [
            {
                "screen_rank": row["screen_rank"],
                "ordered_index": row["ordered_index"],
                "task_id": row["task_id"],
                "status": "SOURCE_RESOLUTION_PASS",
                "resolved_canonical_source_path": row["resolved_canonical_source_path"],
                "recomputed_task_tree_sha256": row["recomputed_task_tree_sha256"],
                "instruction_sha256": row["instruction_sha256"],
                "task_json_sha256": row["task_json_sha256"],
                "task_toml_sha256": row["task_toml_sha256"],
                "tests_tree_sha256": row["tests_tree_sha256"],
                "sif_sha256": row["sif"]["sha256"],
                "model_calls": 0,
            }
            for row in records
        ],
    )
    write_fsync_json(
        args.output_summary,
        {
            "schema_version": "formal_v23_h8_source_resolution_preflight_summary_v1",
            "status": "FORMAL_SCREEN_SOURCE_RESOLUTION_REPAIR_PASS",
            "records": len(records),
            "source_resolution_manifest_sha256": body["canonical_manifest_sha256"],
            "replacement_ordered_indices": [253, 254, 255, 256],
            "model_calls": 0,
            "target_model_reward_rollouts": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "formal_evaluation_trajectories": 0,
        },
    )
    print(json.dumps({
        "status": "FORMAL_SCREEN_SOURCE_RESOLUTION_REPAIR_PASS",
        "records": len(records),
        "source_resolution_manifest_sha256": body["canonical_manifest_sha256"],
        "model_calls": 0,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
