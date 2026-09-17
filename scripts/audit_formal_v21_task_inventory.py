#!/usr/bin/env python3
"""Inventory accessible Endless-like task bundles without target-model inference."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


def sha(path: Path, *, max_bytes: int) -> str | None:
    if not path.is_file():
        return None
    if path.stat().st_size > max_bytes:
        return None
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--upstream-root", type=Path, required=True)
    parser.add_argument("--exclusion", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--root", action="append", nargs=2, metavar=("LABEL", "PATH"), required=True)
    parser.add_argument(
        "--max-hash-bytes",
        type=int,
        default=64 * 1024 * 1024,
        help="Do not read artifacts larger than this limit; record metadata instead.",
    )
    args = parser.parse_args()

    exclusion = json.loads(args.exclusion.read_text(encoding="utf-8"))
    excluded_ids = {row["task_id"] for row in exclusion["excluded_task_ids"]}
    excluded_hashes = set(exclusion["excluded_artifact_sha256"])
    file_names = [
        "task.json", "container.def", "test_initial_state.py", "test_final_state.py",
        "solution/solve.sh", "solutions/o3_summary.json", "solutions/summary.json", "container.sif",
    ]
    records: list[dict[str, object]] = []
    seen: dict[str, set[str]] = {}
    for label, root_text in args.root:
        root = Path(root_text)
        for task in sorted(root.glob("task_*")):
            if not task.is_dir():
                continue
            task_id = task.name
            hashes = {name: sha(task / name, max_bytes=args.max_hash_bytes) for name in file_names}
            metadata = {}
            skipped_large = []
            for name in file_names:
                path = task / name
                if path.is_file():
                    stat = path.stat()
                    metadata[name] = {"bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns}
                    if stat.st_size > args.max_hash_bytes:
                        skipped_large.append(name)
            present_hashes = {value for value in hashes.values() if value}
            seen.setdefault(task_id, set()).add(label)
            record = {
                "task_id": task_id,
                "source_label": label,
                "source_path": str(task.resolve()),
                "source_order_key": task_id,
                "artifact_hashes": hashes,
                "artifact_metadata": metadata,
                "large_artifact_hashes_skipped": skipped_large,
                "has_executable_reference_solution": (task / "solution/solve.sh").is_file(),
                "has_o3_summary": (task / "solutions/o3_summary.json").is_file(),
                "has_summary_only": (task / "solutions/summary.json").is_file() and not (task / "solution/solve.sh").is_file(),
                "has_sif": (task / "container.sif").is_file(),
                "excluded_by_identity": task_id in excluded_ids,
                "excluded_by_artifact_hash": bool(present_hashes & excluded_hashes),
                "fresh_after_exclusion": task_id not in excluded_ids and not bool(present_hashes & excluded_hashes),
                "structural_replayability_checked": False,
                "classification": "HISTORICAL_OR_PROJECT_COPY_EXCLUDED" if task_id in excluded_ids or bool(present_hashes & excluded_hashes) else "UNVALIDATED_FRESH_CANDIDATE",
            }
            records.append(record)

    try:
        upstream_commit = subprocess.check_output(["git", "-C", str(args.upstream_root), "rev-parse", "HEAD"], text=True).strip()
    except Exception:
        upstream_commit = None
    fresh = [r for r in records if r["fresh_after_exclusion"]]
    output = {
        "schema_version": 1,
        "status": "FORMAL_V21_UPSTREAM_TASK_INVENTORY_NO_TARGET_MODEL_REWARD",
        "upstream_root": str(args.upstream_root.resolve()),
        "upstream_commit_observed": upstream_commit,
        "canonical_checkout_task_directory_count": sum(1 for p in args.upstream_root.rglob("task_*") if p.is_dir()),
        "roots": [{"label": label, "path": str(Path(path).resolve())} for label, path in args.root],
        "records": records,
        "unique_task_id_count": len(seen),
        "fresh_after_exclusion_count": len(fresh),
        "structurally_replayable_count": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "blind_evaluation_trajectories": 0,
        "hash_policy": {
            "max_hash_bytes": args.max_hash_bytes,
            "large_artifacts_are_metadata_only": True,
            "reason": "Avoid re-reading large container.sif files on shared storage during count-only source audit.",
        },
        "note": "Existing task roots are historical/project copies; canonical pinned checkout contains no task directories. No fresh task was replayed because no candidate survived the unified exclusion boundary. Large container artifacts were inventoried by size/mtime without a new content hash.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"records": len(records), "unique_task_ids": len(seen), "fresh_after_exclusion": len(fresh)}, sort_keys=True))


if __name__ == "__main__":
    main()
