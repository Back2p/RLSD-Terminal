#!/usr/bin/env python3
"""Reserve Task 16 blind identities before any base-model reward screening."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


CANDIDATES = [
    ("task_000000_3486180d", "generation/generated_final", "model_generated"),
    ("task_000000_3edeb64e", "generation/generated_final", "model_generated"),
    ("task_000000_5bc210dd", "generation/generated_final", "model_generated"),
    ("task_000000_d7c3f57d", "generation/generated_final", "model_generated"),
    ("task_000000_4f4cab71", "generation/generated_safe", "model_generated_safe"),
    ("task_000000_8e562345", "generation/generated_safe", "model_generated_safe"),
    ("task_000000_9fdb2890", "generation/generated_safe", "model_generated_safe"),
    ("task_000000_8f0f80f8", "generation/generated_safe2", "model_generated_safe2"),
    ("task_000000_c29fe900", "generation/generated_safe2", "model_generated_safe2"),
    ("task_000000_09214935", "generation/generated_manual", "manual_deterministic"),
    ("task_000000_5e17151b", "generation/generated_manual", "manual_deterministic"),
]

EXCLUDED_MANIFEST = [
    "docs/evidence/task15/task_exclusion_manifest.json",
    "evidence/task15/task_exclusion_manifest.json",
    "project/docs/evidence/task15/task_exclusion_manifest.json",
]
SELECTION_SALT = "task16-hierarchical-gating-pilot-v1"
SMOKE_EXCLUSIONS = {"task_000000_0033979a", "task_000000_003d339f"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_prior_exclusions(project_root: Path) -> set[str]:
    for rel in EXCLUDED_MANIFEST:
        path = project_root / rel
        if path.exists():
            payload = json.loads(path.read_text())
            return set(payload.get("excluded_task_ids", [])) | SMOKE_EXCLUSIONS
    return set(SMOKE_EXCLUSIONS)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project-root", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    root = args.project_root.resolve()
    excluded = read_prior_exclusions(root)
    rows = []
    for task_id, rel_root, source in CANDIDATES:
        if task_id in excluded:
            raise SystemExit(f"candidate unexpectedly excluded: {task_id}")
        task = (root / rel_root / task_id).resolve()
        required = [
            task / "task.json",
            task / "test_initial_state.py",
            task / "test_final_state.py",
            task / "container.def",
            task / "container.sif",
        ]
        if not all(path.is_file() for path in required):
            missing = [str(path) for path in required if not path.is_file()]
            raise SystemExit(f"missing task artifacts for {task_id}: {missing}")
        small_hashes = {
            path.name: sha256_file(path)
            for path in required
            if path.name != "container.sif"
        }
        image = task / "container.sif"
        rows.append({
            "task_id": task_id,
            "source": source,
            "relative_root": rel_root,
            "artifact_hashes": small_hashes,
            "container_sha256": sha256_file(image),
            "container_bytes": image.stat().st_size,
        })

    rows.sort(key=lambda row: hashlib.sha256(
        f"{SELECTION_SALT}::{row['task_id']}".encode()
    ).hexdigest())
    if len(rows) < 10:
        raise SystemExit(f"need at least 10 verifier-valid candidates, found {len(rows)}")
    blind = rows[:6]
    training_candidates = rows[6:]
    payload = {
        "schema_version": 1,
        "status": "IDENTITY_RESERVED_BEFORE_REWARD_SCREENING",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "selection_salt": SELECTION_SALT,
        "prior_exclusion_manifest": "docs/evidence/task15/task_exclusion_manifest.json",
        "prior_excluded_task_count": len(excluded),
        "blind_primary_evaluation": {
            "task_ids": [row["task_id"] for row in blind],
            "reward_screening": "FORBIDDEN_BEFORE_FINAL_EVALUATION",
            "difficulty_selection": "NOT_USED",
        },
        "training_candidate_pool": {
            "task_ids": [row["task_id"] for row in training_candidates],
            "reward_screening": "ALLOWED_AFTER_IDENTITY_RESERVATION",
        },
        "candidate_records": rows,
        "screening": {"status": "NOT_RUN", "screened_task_ids": []},
        "manual_candidate_note": "Manual deterministic candidates are explicitly labeled in source.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(json.dumps({
        "status": payload["status"],
        "blind_task_ids": payload["blind_primary_evaluation"]["task_ids"],
        "training_candidate_ids": payload["training_candidate_pool"]["task_ids"],
        "output": str(args.output),
    }, sort_keys=True))


if __name__ == "__main__":
    main()
