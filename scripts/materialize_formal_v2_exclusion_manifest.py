#!/usr/bin/env python3
"""Collect the repository's historical task/hash exclusion boundary.

This is intentionally conservative: every task identity and every 64-hex
artifact hash found in the archived protocol/evidence tree is excluded.  It
does not infer new scientific labels from task contents.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


TASK_RE = re.compile(r"task_\d{6}_[0-9a-f]{8}")
HASH_RE = re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    roots = [args.repo / name for name in ("docs", "data", "codex")]
    task_origins: dict[str, set[str]] = {}
    task_ids: set[str] = set()
    artifact_hashes: set[str] = set()
    source_files: list[dict[str, object]] = []
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(p for p in root.rglob("*") if p.is_file()):
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            ids = sorted(set(TASK_RE.findall(text)))
            hashes = sorted(set(HASH_RE.findall(text)))
            rel = str(path.relative_to(args.repo))
            # The new Formal-v2 candidate pool is the object being checked;
            # never let its own materialization artifacts contaminate the
            # historical exclusion boundary.
            if rel.startswith("docs/evidence/formal_v2/"):
                continue
            if not ids and not hashes:
                continue
            source_files.append({"path": rel, "task_ids": ids, "artifact_hashes": hashes})
            for task_id in ids:
                task_ids.add(task_id)
                task_origins.setdefault(task_id, set()).add(rel)
            artifact_hashes.update(hashes)

    manifest = {
        "schema_version": 1,
        "status": "FORMAL_V2_EXCLUSION_BOUNDARY_MATERIALIZED",
        "scope": ["Formal v1", "Task 11", "Task 13", "Task 14", "Task 15", "Task 16", "historical engineering/smoke evidence"],
        "source_files": source_files,
        "excluded_task_ids": [
            {"task_id": task_id, "origins": sorted(task_origins[task_id])}
            for task_id in sorted(task_ids)
        ],
        "excluded_artifact_sha256": sorted(artifact_hashes),
        "task_id_count": len(task_ids),
        "artifact_hash_count": len(artifact_hashes),
        "collision_rule": "reject candidate task identity or any candidate artifact hash matching either exclusion set",
    }
    payload = json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(payload, encoding="utf-8")
    print(json.dumps({"task_id_count": len(task_ids), "artifact_hash_count": len(artifact_hashes), "sha256": hashlib.sha256(payload.encode()).hexdigest()}, sort_keys=True))


if __name__ == "__main__":
    main()
