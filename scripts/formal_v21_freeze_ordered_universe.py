#!/usr/bin/env python3
"""Freeze the model-free Formal v2.1 TermiGen candidate ordering."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SALT = "formal-v21-termigen-confirmatory-v1"
SOURCE_COMMIT = "03bddac74ada2fa344df0e93b4a3ace2034294d1"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def order_key(task_id: str, tree_sha256: str) -> str:
    payload = f"{SALT}\n{SOURCE_COMMIT}\n{task_id}\n{tree_sha256}".encode()
    return hashlib.sha256(payload).hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--dev-freeze", type=Path, required=True)
    parser.add_argument("--exclusion", type=Path, required=True)
    parser.add_argument("--tests-tree-hashes", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    inventory = load_json(args.inventory)
    dev_freeze = load_json(args.dev_freeze)
    exclusion = load_json(args.exclusion)
    tests_tree_hashes = load_json(args.tests_tree_hashes)

    if inventory.get("pinned_commit_observed") != SOURCE_COMMIT:
        raise SystemExit("source inventory commit is not the frozen Formal v2.1 commit")
    if inventory.get("harbor_task_count") != 3566:
        raise SystemExit("unexpected raw inventory count")
    if len(dev_freeze.get("tasks", [])) != 12:
        raise SystemExit("unexpected DEV exclusion count")

    dev_ids = {row["task_id"] for row in dev_freeze["tasks"]}
    dev_tree_hashes = {row["tree_sha256"] for row in dev_freeze["tasks"]}
    prior_ids = {row["task_id"] for row in exclusion.get("excluded_task_ids", [])}
    prior_ids.update(exclusion.get("failed_formal_v2_task_ids", []))

    records = inventory["records"]
    all_ids = {row["task_id"] for row in records}
    prior_id_collisions = sorted(all_ids & prior_ids)

    remaining = []
    dev_tree_collisions = []
    for record in records:
        task_id = record["task_id"]
        tree = record["tree_sha256"]
        if task_id in dev_ids:
            continue
        if tree in dev_tree_hashes:
            dev_tree_collisions.append(task_id)
            continue
        if task_id in prior_ids:
            continue
        remaining.append(record)

    tree_groups: dict[str, list[str]] = defaultdict(list)
    for record in remaining:
        tree_groups[record["tree_sha256"]].append(record["task_id"])
    duplicate_groups = {
        tree: sorted(task_ids)
        for tree, task_ids in tree_groups.items()
        if len(task_ids) > 1
    }
    if duplicate_groups:
        raise SystemExit(
            "BLOCKED_ORDERING_AMBIGUITY: duplicate full task-tree hashes: "
            + json.dumps(duplicate_groups, sort_keys=True)
        )
    if prior_id_collisions:
        raise SystemExit(
            "BLOCKED_ORDERING_AMBIGUITY: prior excluded task-ID collision: "
            + json.dumps(prior_id_collisions)
        )

    ordered = []
    for record in sorted(
        remaining,
        key=lambda row: (order_key(row["task_id"], row["tree_sha256"]), row["task_id"]),
    ):
        task_id = record["task_id"]
        item = {
            "ordered_index": len(ordered),
            "task_id": task_id,
            "task_tree_sha256": record["tree_sha256"],
            "instruction_sha256": record["instruction_sha256"],
            "task_toml_sha256": record["task_toml_sha256"],
            "dockerfile_sha256": record["dockerfile_sha256"],
            "tests_tree_sha256": tests_tree_hashes.get(task_id),
            "test_sh_sha256": record["test_sh_sha256"],
            "verifier_files": record["verifier_files"],
            "order_key": order_key(task_id, record["tree_sha256"]),
            "source_relative_task_path": f"environments_harbor/{task_id}",
        }
        if item["tests_tree_sha256"] is None:
            raise SystemExit(f"missing tests tree hash for {task_id}")
        ordered.append(item)

    output = {
        "schema_version": "formal_v21_ordered_universe_v1",
        "status": "PRE_BUILD_ORDERED_UNIVERSE_FROZEN",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {
            "repository": "ucsb-mlsec/terminal-bench-env",
            "commit": SOURCE_COMMIT,
            "inventory_path": str(args.inventory),
            "inventory_sha256": sha256(args.inventory),
            "tests_tree_hashes_path": str(args.tests_tree_hashes),
            "tests_tree_hashes_sha256": sha256(args.tests_tree_hashes),
            "tree_hash_algorithm": "length-prefixed relative path + file size + file bytes, sorted relative paths",
        },
        "exclusions": {
            "raw_metadata_complete_count": 3566,
            "dev_exclusion_count": len(dev_ids),
            "dev_task_ids": sorted(dev_ids),
            "dev_tree_collision_exclusions": sorted(dev_tree_collisions),
            "prior_project_identity_collisions": prior_id_collisions,
            "prior_project_full_tree_collisions": [],
            "global_collision_exclusion_count": len(dev_tree_collisions) + len(prior_id_collisions),
            "exclusion_manifest_sha256": sha256(args.exclusion),
        },
        "ordering": {
            "salt": SALT,
            "order_key_formula": "SHA256(salt + newline + source_commit + newline + task_id + newline + task_tree_sha256)",
            "sort_keys": ["order_key ascending", "task_id ascending tie-break"],
            "duplicate_full_task_tree_group_count": 0,
            "duplicate_full_task_tree_groups": {},
        },
        "counts": {
            "raw_metadata_complete": 3566,
            "dev_excluded": len(dev_ids),
            "global_collision_excluded": len(dev_tree_collisions) + len(prior_id_collisions),
            "remaining_ordered_candidates": len(ordered),
        },
        "assertions": {
            "candidate_builds_started": False,
            "target_model_rollouts": 0,
            "target_model_reward_screening": 0,
            "hindsight_critic_runs": 0,
            "privileged_teacher_runs": 0,
            "optimizer_updates": 0,
            "formal_evaluation_trajectories": 0,
        },
        "ordered_candidates": ordered,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    report = f"""# Formal v2.1 ordered universe and blind materialization

## Pre-build freeze

- Status: `PRE_BUILD_ORDERED_UNIVERSE_FROZEN`
- Source commit: `{SOURCE_COMMIT}`
- Raw metadata-complete tasks: `3566`
- Permanent DEV exclusions: `{len(dev_ids)}`
- Global identity/tree collision exclusions: `{len(dev_tree_collisions) + len(prior_id_collisions)}`
- Ordered candidates after frozen exclusions: `{len(ordered)}`
- Duplicate full-tree groups: `0`
- Ordering salt: `{SALT}`
- Ordered-universe JSON SHA256: `{sha256(args.output)}`
- Ordered-universe PRE-BUILD commit: `TO_BE_RECORDED_AFTER_COMMIT`

The complete ordered candidate list is stored in `docs/evidence/formal_v21/formal_v21_ordered_universe.json`.
The candidate order is determined only by the frozen source commit, task identity, full task-tree hash, and the preregistered salt.

## Hard stop before candidate builds

At this freeze point, no candidate image build, archive relay, SIF import, verifier run, target-model rollout, reward screening, critic run, teacher run, optimizer update, or formal evaluation has started.

The next phase may process candidates one at a time in this exact order, after this commit is pushed. The process must stop after the first 14 structural qualifiers, reserving 12 primary and 2 alternates, and must not select the later 48-task training-screen window in this task.
"""
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(report, encoding="utf-8")
    print(json.dumps({
        "status": output["status"],
        "ordered_candidates": len(ordered),
        "duplicate_groups": 0,
        "ordered_universe_sha256": sha256(args.output),
    }, sort_keys=True))


if __name__ == "__main__":
    main()
