#!/usr/bin/env python3
"""Extend the historical Formal-v2 exclusion boundary for the v2.1 audit."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--historical", type=Path, required=True)
    parser.add_argument("--failed-v2", type=Path, required=True)
    parser.add_argument(
        "--additional-jsonl",
        action="append",
        default=[],
        type=Path,
        help="Append task IDs and artifact hashes from prior candidate manifests.",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    historical = json.loads(args.historical.read_text(encoding="utf-8"))
    failed = json.loads(args.failed_v2.read_text(encoding="utf-8"))
    task_origins: dict[str, set[str]] = {}
    task_ids: set[str] = set()
    artifact_hashes: set[str] = set(historical.get("excluded_artifact_sha256", []))
    for row in historical.get("excluded_task_ids", []):
        task_id = row["task_id"]
        task_ids.add(task_id)
        task_origins.setdefault(task_id, set()).update(row.get("origins", []))
    failed_ids: list[str] = []
    failed_hashes: set[str] = set()
    for row in failed.get("candidates", []):
        task_id = row["task_id"]
        failed_ids.append(task_id)
        task_ids.add(task_id)
        task_origins.setdefault(task_id, set()).add("formal_v2_failed_36_candidate_pool")
        failed_hashes.add(row["task_identity_sha256"])
        failed_hashes.add(row["definition_hash"])
        failed_hashes.update(value for value in row.get("artifact_hashes", {}).values() if value)
        for key in ("build_log_sha256", "container_sif_sha256"):
            if row.get(key):
                failed_hashes.add(row[key])
    artifact_hashes.update(failed_hashes)
    additional_task_counts: dict[str, int] = {}
    for manifest_path in args.additional_jsonl:
        count = 0
        for line in manifest_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            task_id = row.get("task_id")
            if not task_id:
                continue
            count += 1
            task_ids.add(task_id)
            task_origins.setdefault(task_id, set()).add(f"additional_manifest:{manifest_path.name}")
            for key, value in row.items():
                if "sha256" in key.lower() and isinstance(value, str) and value:
                    artifact_hashes.add(value)
        additional_task_counts[manifest_path.name] = count
    manifest = {
        "schema_version": 1,
        "status": "FORMAL_V21_UNIFIED_EXCLUSION_BOUNDARY",
        "historical_manifest": str(args.historical),
        "failed_formal_v2_manifest": str(args.failed_v2),
        "excluded_task_ids": [
            {"task_id": task_id, "origins": sorted(task_origins[task_id])}
            for task_id in sorted(task_ids)
        ],
        "excluded_artifact_sha256": sorted(artifact_hashes),
        "historical_task_id_count": len(historical.get("excluded_task_ids", [])),
        "failed_formal_v2_task_id_count": len(failed_ids),
        "unified_task_id_count": len(task_ids),
        "historical_artifact_hash_count": len(historical.get("excluded_artifact_sha256", [])),
        "failed_formal_v2_artifact_hash_count": len(failed_hashes),
        "unified_artifact_hash_count": len(artifact_hashes),
        "failed_formal_v2_task_ids": sorted(failed_ids),
        "additional_manifest_task_counts": additional_task_counts,
        "collision_rule": "reject candidate task identity or any task/reference/verifier/source artifact hash matching this boundary",
    }
    payload = json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(payload, encoding="utf-8")
    print(json.dumps({"task_id_count": len(task_ids), "artifact_hash_count": len(artifact_hashes), "sha256": hashlib.sha256(payload.encode()).hexdigest()}, sort_keys=True))


if __name__ == "__main__":
    main()
