#!/usr/bin/env python3
"""Validate and aggregate the Formal v2.2 difficulty-calibration evidence.

This utility deliberately does not run a model.  It validates an existing
four-rollout coarse screen and the required four-rollout extension for every
coarse candidate, then emits a compact, auditable calibration manifest.  The
same checks can be reused for a future fresh pool by pointing the script at a
new candidate manifest and screen-results file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any


PREFERRED_MIN = 1
PREFERRED_MAX = 6


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"{path}:{line_number}: expected JSON object")
        rows.append(value)
    return rows


def classify_coarse(successes: int, rollouts: int) -> str:
    if rollouts != 4:
        raise ValueError(f"coarse screen must have exactly 4 rollouts, got {rollouts}")
    if successes == 0:
        return "HARD"
    if successes == 4:
        return "EASY"
    if 1 <= successes <= 3:
        return "CANDIDATE"
    raise ValueError(f"invalid coarse success count: {successes}/{rollouts}")


def classify_final(successes: int, rollouts: int) -> str:
    if rollouts != 8:
        raise ValueError(f"candidate qualification must have 8 total rollouts, got {rollouts}")
    if PREFERRED_MIN <= successes <= PREFERRED_MAX:
        return "PREFERRED_RL_REGION"
    if successes == 0:
        return "FLOOR_0_OF_8"
    if successes == 7:
        return "CEILING_BOUNDARY_7_OF_8"
    if successes == 8:
        return "EASY_8_OF_8"
    raise ValueError(f"unexpected final success count: {successes}/8")


def aggregate(
    candidate_path: Path,
    results_path: Path,
    *,
    evidence_kind: str,
    allow_outside_pool: bool = False,
) -> dict[str, Any]:
    candidates = read_jsonl(candidate_path)
    results = read_jsonl(results_path)
    if not candidates:
        raise ValueError("candidate manifest is empty")

    ranks = [int(row["candidate_selection_rank"]) for row in candidates]
    if ranks != list(range(1, len(candidates) + 1)):
        raise ValueError(f"candidate ranks are not contiguous: {ranks}")
    candidate_by_id = {str(row["task_id"]): row for row in candidates}
    if len(candidate_by_id) != len(candidates):
        raise ValueError("candidate manifest contains duplicate task IDs")

    result_by_id: dict[str, dict[str, Any]] = {}
    outside_pool_rows: list[dict[str, Any]] = []
    for row in results:
        task_id = str(row["task_id"])
        if task_id in result_by_id:
            raise ValueError(f"duplicate screen result for {task_id}")
        if task_id not in candidate_by_id:
            if not allow_outside_pool:
                raise ValueError(f"screen result is outside candidate manifest: {task_id}")
            outside_pool_rows.append(
                {
                    "task_id": task_id,
                    "origin": row.get("origin"),
                    "reason": "historical screen row outside the selected candidate manifest",
                }
            )
            continue
        if row.get("build") != "PASS" or row.get("verifier") != "PASS":
            raise ValueError(f"task is not structurally usable: {task_id}")
        result_by_id[task_id] = row

    missing = sorted(set(candidate_by_id) - set(result_by_id))
    if missing:
        raise ValueError(f"missing screen results: {missing}")

    task_rows: list[dict[str, Any]] = []
    coarse_counts: Counter[str] = Counter()
    final_counts: Counter[str] = Counter()
    for candidate in candidates:
        task_id = str(candidate["task_id"])
        result = result_by_id[task_id]
        coarse_rollouts = int(result.get("discovery_rollouts", 0))
        coarse_successes = int(result.get("discovery_successes", -1))
        coarse_class = classify_coarse(coarse_successes, coarse_rollouts)
        stage_b_rollouts = result.get("confirmation_rollouts")
        stage_b_successes = result.get("confirmation_successes")
        final_rollouts = coarse_rollouts
        final_successes = coarse_successes
        final_class = "NOT_APPLICABLE"
        if coarse_class == "CANDIDATE":
            if stage_b_rollouts is None or stage_b_successes is None:
                raise ValueError(f"candidate lacks Stage B extension: {task_id}")
            if int(stage_b_rollouts) != 4:
                raise ValueError(f"candidate extension must have 4 rollouts: {task_id}")
            final_rollouts = int(result.get("total_rollouts", -1))
            final_successes = int(result.get("total_successes", -1))
            if final_rollouts != 8 or final_successes != coarse_successes + int(stage_b_successes):
                raise ValueError(f"inconsistent Stage B totals: {task_id}")
            final_class = classify_final(final_successes, final_rollouts)
        elif stage_b_rollouts is not None or stage_b_successes is not None:
            raise ValueError(f"non-candidate unexpectedly has Stage B data: {task_id}")

        coarse_counts[coarse_class] += 1
        if final_class != "NOT_APPLICABLE":
            final_counts[final_class] += 1
        task_rows.append(
            {
                "candidate_selection_rank": int(candidate["candidate_selection_rank"]),
                "task_id": task_id,
                "official_source_path": candidate["official_source_path"],
                "official_source_revision": candidate["official_source_revision"],
                "task_artifact_digest": candidate["task_artifact_digest"],
                "verifier_artifact_digest": candidate["verifier_artifact_digest"],
                "reference_solution_sha256": candidate["reference_solution_sha256"],
                "build": result["build"],
                "verifier": result["verifier"],
                "coarse_successes": coarse_successes,
                "coarse_rollouts": coarse_rollouts,
                "coarse_class": coarse_class,
                "extension_successes": stage_b_successes,
                "extension_rollouts": stage_b_rollouts,
                "total_successes": final_successes,
                "total_rollouts": final_rollouts,
                "final_class": final_class,
                "success_rate": final_successes / final_rollouts,
                "screen_seed": result.get("screen_seed"),
                "screen_max_turns": result.get("screen_max_turns"),
                "container_runtime_failures": result.get("container_runtime_failures"),
            }
        )

    task_rows.sort(key=lambda row: row["candidate_selection_rank"])
    result_config = {
        key: results[0].get(key)
        for key in ("screen_seed", "screen_max_turns")
        if key in results[0]
    }
    return {
        "schema_version": 1,
        "audit_kind": evidence_kind,
        "calibration_protocol": {
            "stage_a": "4 rollouts per candidate task",
            "stage_a_classes": {
                "EASY": "4/4",
                "CANDIDATE": "1-3/4",
                "HARD": "0/4",
            },
            "stage_b": "4 additional rollouts for every Stage A CANDIDATE",
            "preferred_rl_region": "1/8 through 6/8 inclusive",
        },
        "candidate_count": len(candidates),
        "screen_result_count": len(results),
        "screen_rows_used": len(result_by_id),
        "screen_rows_outside_selected_pool": outside_pool_rows,
        "coarse_class_counts": dict(sorted(coarse_counts.items())),
        "qualified_final_class_counts": dict(sorted(final_counts.items())),
        "preferred_task_count": sum(
            int(row["final_class"] == "PREFERRED_RL_REGION") for row in task_rows
        ),
        "execution_config_observed": result_config,
        "candidate_manifest_sha256": sha256_file(candidate_path),
        "screen_results_sha256": sha256_file(results_path),
        "tasks": task_rows,
        "future_formal_reuse": {
            "eligible": False,
            "reason": "All candidate identities were already used by historical Task 10 screening/formal selection; exclude from a fresh v2.2 pool.",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate-manifest", type=Path, required=True)
    parser.add_argument("--screen-results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--evidence-kind", default="HISTORICAL_TASK10_REUSE")
    parser.add_argument(
        "--allow-outside-pool",
        action="store_true",
        help="record, but exclude, screen rows whose task IDs are not in the candidate manifest",
    )
    args = parser.parse_args()
    value = aggregate(
        args.candidate_manifest,
        args.screen_results,
        evidence_kind=args.evidence_kind,
        allow_outside_pool=args.allow_outside_pool,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "candidate_count": value["candidate_count"],
        "preferred_task_count": value["preferred_task_count"],
        "output": str(args.output),
    }, sort_keys=True))


if __name__ == "__main__":
    main()
