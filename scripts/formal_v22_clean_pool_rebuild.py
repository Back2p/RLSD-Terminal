#!/usr/bin/env python3
"""Build the Meeting 108/109 clean-pool rebuild evidence.

This is a model-free, read-only transformation of committed evidence.  It
does not inspect a task container, start a runtime, call a model, read a
reward, or mutate server artifacts.  The generated split manifests are
proposals only and are deliberately marked as not frozen.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


TASK_RE = re.compile(r"task_\d{6}_[0-9a-z]+")
DATASET = "obiwan96/endless-terminals"
DATASET_REVISION = "26ecf78458e7f756e4d06780d5fbf3dd78e91815"
ORDER_SALT = "formal-v22-endless-credit-v1"
PROTOCOL = "docs/96_MEETING_108_109_CLEAN_POOL_PROTOCOL_REBUILD.md"


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def task_ids(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for item in value.values():
            found.update(task_ids(item))
    elif isinstance(value, list):
        for item in value:
            found.update(task_ids(item))
    elif isinstance(value, str):
        found.update(TASK_RE.findall(value))
    return found


def read_task_list(payload: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = payload.get(key, [])
    if not isinstance(value, list):
        return []
    return [row for row in value if isinstance(row, dict) and row.get("task_id")]


def evidence_ref(path: str, root: Path) -> dict[str, Any]:
    p = root / path
    return {"path": path, "sha256": sha256_file(p), "bytes": p.stat().st_size}


def row_copy(row: dict[str, Any], *, role: str, reason: str) -> dict[str, Any]:
    return {
        "task_id": row["task_id"],
        "ordered_index": row.get("ordered_index"),
        "source_relative_path": row.get("source_relative_path"),
        "task_tree_sha256": row.get("task_tree_sha256"),
        "order_key": row.get("order_key"),
        "required_files": row.get("required_files", {}),
        "missing_required_files": row.get("missing_required_files", []),
        "source_file_count": row.get("source_file_count"),
        "proposal_role": role,
        "selection_reason": reason,
        "runtime_qualification_status": "PENDING_NEW_MODEL_FREE_RUNTIME_QUALIFICATION",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    root = args.repo_root.resolve()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    ev = root / "docs/evidence/formal_v22"

    ordered_path = ev / "endless_v22_ordered_universe.json"
    runtime_path = ev / "endless_v22_runtime_qualified_120.json"
    split_path = ev / "endless_v22_formal_split.json"
    window_path = ev / "endless_v22_training_screen_window_frozen.json"
    execution_path = ev / "endless_v22_difficulty_execution_manifest.json"
    health_path = ev / "endless_v22_interim_health_audit.json"
    exclusions_path = ev / "endless_v22_source_exclusions.json"
    formal_v21_path = root / "docs/evidence/formal_v21/formal_v21_exclusion_manifest.json"
    formal_poc_path = root / "docs/evidence/formal_poc_v1/formal_results_analysis.json"
    task15_path = root / "docs/evidence/task15/task_exclusion_manifest.json"
    task16_paths = [
        root / "docs/evidence/task16/identity_manifest.json",
        root / "docs/evidence/task16/task16_extension_provenance.json",
        root / "docs/evidence/task16/task16_training_pool_manifest.json",
        root / "docs/evidence/task16/final/identity_manifest.server.json",
    ]

    ordered_payload = load(ordered_path)
    runtime_payload = load(runtime_path)
    split_payload = load(split_path)
    window_payload = load(window_path)
    execution_payload = load(execution_path)
    health_payload = load(health_path)
    exclusions_payload = load(exclusions_path)
    task15_payload = load(task15_path)
    ordered_rows = sorted(ordered_payload["tasks"], key=lambda row: row["ordered_index"])
    by_id = {row["task_id"]: row for row in ordered_rows}
    runtime_rows = {row["task_id"]: row for row in runtime_payload["tasks"]}
    split_rows = (
        read_task_list(split_payload, "blind_primary")
        + read_task_list(split_payload, "blind_alternates")
        + read_task_list(split_payload, "training_screen_tasks")
    )
    old_split_ids = {row["task_id"] for row in split_rows}
    old_window_rows = read_task_list(window_payload, "tasks")
    old_window_ids = {row["task_id"] for row in old_window_rows}
    actual_screened_rows = [
        row for row in health_payload.get("audit_g_per_task", [])
        if isinstance(row, dict) and row.get("screen_rank") is not None
    ]
    index_to_id = {row["ordered_index"]: row["task_id"] for row in ordered_rows}
    actual_screened_ids = {
        index_to_id[row["ordered_index"]]
        for row in actual_screened_rows
        if row.get("ordered_index") in index_to_id
    }
    planned_not_called_ids = old_window_ids - actual_screened_ids

    def manifest_ids(path: Path) -> set[str]:
        return task_ids(load(path)) if path.exists() else set()

    formal_v21_ids = manifest_ids(formal_v21_path) & set(by_id)
    formal_poc_ids = manifest_ids(formal_poc_path) & set(by_id)
    task14_ids = set(task15_payload.get("excluded_sources", {}).get("task_14_training", []))
    task14_ids.update(task15_payload.get("excluded_sources", {}).get("task_14_evaluation", []))
    task15_ids = set(task15_payload.get("planned_subsets", {}).get("engineering_smoke", []))
    task15_ids &= set(by_id)
    task16_ids: set[str] = set()
    for path in task16_paths:
        task16_ids.update(manifest_ids(path) & set(by_id))

    # A conservative clean boundary: do not reuse any identity that appeared
    # in a prior v2.2 split/window, even if the old key was never executed.
    # This avoids silently converting a planned old experiment into a clean one.
    conservative_excluded = (
        old_split_ids
        | formal_v21_ids
        | formal_poc_ids
        | task14_ids
        | task15_ids
        | task16_ids
    )

    source_excluded_ids = {
        row.get("task_id") for row in exclusions_payload.get("excluded_tasks", [])
        if isinstance(row, dict) and row.get("task_id")
    }
    available_ids = set(by_id)
    clean_source_ids = sorted(
        available_ids - conservative_excluded,
        key=lambda task_id: by_id[task_id]["ordered_index"],
    )

    # Deterministic proposal only.  Runtime qualification must be rerun later;
    # no current model-free qualification is silently inherited for these rows.
    blind_primary_ids = clean_source_ids[12:28]
    blind_alternate_ids = clean_source_ids[28:36]
    training_screen_ids = clean_source_ids[36:132]

    known_exposure: dict[str, dict[str, Any]] = {}
    for task_id, row in by_id.items():
        runtime = runtime_rows.get(task_id)
        flags = {
            "historical_formal_v1_exposure": task_id in formal_poc_ids,
            "historical_task14_exposure": task_id in task14_ids,
            "historical_task15_exposure": task_id in task15_ids,
            "historical_task16_exposure": task_id in task16_ids,
            "historical_formal_v21_exposure": task_id in formal_v21_ids,
            "historical_dev_exposure": False,
            "historical_qwen_screening_exposure": task_id in actual_screened_ids,
            "historical_screening_window_membership": task_id in old_window_ids,
            "invalidated_144_membership": task_id in actual_screened_ids,
            "unresumed_624_membership": task_id in planned_not_called_ids,
            "historical_v22_split_membership": task_id in old_split_ids,
            "source_exclusion_membership": task_id in source_excluded_ids,
        }
        reasons: list[str] = []
        for key, present in flags.items():
            if present:
                reasons.append(key)
        if task_id in actual_screened_ids:
            eligibility_reason = "EXCLUDE_CLEAN_BOUNDARY_ACTUAL_INVALIDATED_SCREENING_EXPOSURE"
        elif task_id in conservative_excluded:
            eligibility_reason = "EXCLUDE_CLEAN_BOUNDARY_PRIOR_PROTOCOL_OR_EXPOSURE_MANIFEST"
        else:
            eligibility_reason = "PROVISIONALLY_ELIGIBLE_PENDING_NEW_RUNTIME_QUALIFICATION"
        known_exposure[task_id] = {
            "task_id": task_id,
            "source": {
                "dataset": DATASET,
                "dataset_revision": DATASET_REVISION,
                "source_relative_path": row.get("source_relative_path"),
                "task_tree_sha256": row.get("task_tree_sha256"),
                "ordered_index": row.get("ordered_index"),
                "order_key": row.get("order_key"),
            },
            "runtime_qualification": {
                "current_v22_status": runtime.get("qualification_status") if runtime else "NOT_CURRENTLY_QUALIFIED",
                "current_v22_qualified_rank": runtime.get("qualified_rank") if runtime else None,
                "current_v22_sif": runtime.get("sif") if runtime else None,
                "must_not_be_reused_as_new_qualification": task_id in runtime_rows,
            },
            "exposure_flags": flags,
            "exposure_evidence": {
                "formal_v21_manifest": str(formal_v21_path.relative_to(root)) if task_id in formal_v21_ids else None,
                "formal_poc_v1_manifest": str(formal_poc_path.relative_to(root)) if task_id in formal_poc_ids else None,
                "task14_manifest": str(task15_path.relative_to(root)) if task_id in task14_ids else None,
                "task15_manifest": str(task15_path.relative_to(root)) if task_id in task15_ids else None,
                "task16_manifests": [str(p.relative_to(root)) for p in task16_paths if task_id in manifest_ids(p)],
                "v22_screen_manifest": str(execution_path.relative_to(root)) if task_id in old_window_ids else None,
                "v22_actual_outcome_audit": str(health_path.relative_to(root)) if task_id in actual_screened_ids else None,
            },
            "eligibility": {
                "eligible_for_new_dev": task_id not in conservative_excluded,
                "eligible_for_new_train": task_id not in conservative_excluded,
                "eligible_for_new_blind": task_id not in conservative_excluded,
                "decision": eligibility_reason,
                "reasons": reasons,
            },
        }

    def proposal(name: str, ids: list[str], role: str, extra_reason: str) -> dict[str, Any]:
        rows = [row_copy(by_id[task_id], role=role, reason=extra_reason) for task_id in ids]
        return {
            "schema_version": "formal_v22_clean_pool_proposal_v1",
            "status": "PROPOSED_NOT_FROZEN_SUPERVISOR_REVIEW_REQUIRED",
            "proposal_name": name,
            "selection_basis": {
                "dataset": DATASET,
                "dataset_revision": DATASET_REVISION,
                "ordered_universe_path": str(ordered_path.relative_to(root)),
                "ordered_universe_sha256": sha256_file(ordered_path),
                "order_salt": ORDER_SALT,
                "selection_formula": "ordered_index ascending after conservative historical-boundary exclusion",
                "conservative_exclusion_rule": "exclude prior v2.2 split/window and all known historical formal manifests before selecting",
                "runtime_qualification_required_before_future_model_call": True,
            },
            "counts": {"task_count": len(rows), "source_candidate_count_before_selection": len(clean_source_ids)},
            "counters": {
                "model_calls": 0,
                "qwen_screening_requests": 0,
                "optimizer_updates": 0,
                "critic_calls": 0,
                "teacher_forwards": 0,
                "formal_evaluation_trajectories": 0,
            },
            "tasks": rows,
        }

    # The DEV calibration manifest must use identities already consumed as
    # DEV/canary assets.  It must not silently turn new clean candidates into
    # DEV tasks.  The failed materialization task is recorded separately and
    # excluded from this calibration proposal.
    readiness = load(root / "docs/evidence/formal_v22/endless_environment_readiness_manifest.json")
    materialization = load(root / "docs/evidence/formal_v22/endless_fresh_pool_materialization_manifest.json")
    dev_rows: list[dict[str, Any]] = []
    canary = readiness["candidate"]
    dev_rows.append({
        "task_id": canary["task_id"],
        "dev_role": "DEV_CANARY",
        "source_commit": readiness["sources"]["official_repository_commit"],
        "dataset_revision": readiness["sources"]["dataset_revision"],
        "asset_manifest_sha256": canary.get("asset_manifest_sha256"),
        "runtime_status": "RUNTIME_QUALIFIED",
        "evidence_path": "docs/evidence/formal_v22/endless_environment_readiness_manifest.json",
        "selection_reason": "previously consumed DEV canary; permanently excluded from future formal pool",
    })
    failed_dev_rows: list[dict[str, Any]] = []
    for task in materialization["tasks"]:
        row = {
            "task_id": task["task_id"],
            "dev_role": "DEV_RUNTIME_CALIBRATION",
            "dataset_revision": materialization["source"]["hf_revision"],
            "sif_bytes": task.get("sif_bytes"),
            "sif_sha256": task.get("sif_sha256"),
            "runtime_status": task["status"],
            "evidence_path": "docs/evidence/formal_v22/endless_fresh_pool_materialization_manifest.json",
            "selection_reason": "previously consumed DEV-only fresh-pool materialization task",
        }
        if task["status"] == "RUNTIME_QUALIFIED":
            dev_rows.append(row)
        else:
            failed_dev_rows.append(row)
    dev_manifest = {
        "schema_version": "formal_v22_dev_only_manifest_proposal_v1",
        "status": "PROPOSED_DEV_ONLY_ALREADY_EXPOSED_SUPERVISOR_REVIEW_REQUIRED",
        "purpose": "H8-vs-H16 design-only calibration; identities cannot enter clean formal train/eval",
        "selection_rule": "readiness canary plus all previously materialized fresh-pool tasks with RUNTIME_QUALIFIED status; exclude candidate-specific verifier failures",
        "source_evidence": [
            evidence_ref("docs/evidence/formal_v22/endless_environment_readiness_manifest.json", root),
            evidence_ref("docs/evidence/formal_v22/endless_fresh_pool_materialization_manifest.json", root),
        ],
        "task_count": len(dev_rows),
        "tasks": dev_rows,
        "excluded_dev_failures": failed_dev_rows,
        "counters": {
            "model_calls": 0,
            "qwen_screening_requests": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "formal_evaluation_trajectories": 0,
        },
    }

    proposals = {
        "dev_manifest": dev_manifest,
        "blind_manifest": {
            **proposal(
                "meeting_108_109_clean_blind_eval_proposal",
                blind_primary_ids + blind_alternate_ids,
                "BLIND_PRIMARY_OR_ALTERNATE",
                "next 24 clean-boundary candidates: first 16 primary, next 8 alternates",
            ),
            "blind_primary_count": len(blind_primary_ids),
            "blind_alternate_count": len(blind_alternate_ids),
            "blind_primary_task_ids": blind_primary_ids,
            "blind_alternate_task_ids": blind_alternate_ids,
            "blind_model_screening_allowed_before_supervisor_freeze": False,
        },
        "training_manifest": {
            **proposal(
                "meeting_108_109_training_screen_proposal",
                training_screen_ids,
                "TRAINING_SCREEN_CANDIDATE",
                "next 96 clean-boundary candidates after proposed DEV and blind identities",
            ),
            "difficulty_rule_status": "UNFROZEN_SUPERVISOR_DECISION_REQUIRED",
            "candidate_rule_options": ["1-6/8 broad mixed candidate", "2-6/8 core mixed candidate"],
            "model_screening_allowed_before_supervisor_freeze": False,
        },
    }

    source_refs = [
        evidence_ref(str(ordered_path.relative_to(root)), root),
        evidence_ref(str(runtime_path.relative_to(root)), root),
        evidence_ref(str(split_path.relative_to(root)), root),
        evidence_ref(str(window_path.relative_to(root)), root),
        evidence_ref(str(execution_path.relative_to(root)), root),
        evidence_ref(str(health_path.relative_to(root)), root),
        evidence_ref(str(exclusions_path.relative_to(root)), root),
    ]
    ledger = {
        "schema_version": "formal_v22_clean_pool_provenance_contamination_ledger_v1",
        "status": "MODEL_FREE_PROVISIONAL_LEDGER_SUPERVISOR_REVIEW_REQUIRED",
        "protocol": {"path": PROTOCOL, "sha256": sha256_file(root / PROTOCOL)},
        "dataset": {"name": DATASET, "revision": DATASET_REVISION, "ordered_candidate_count": len(ordered_rows)},
        "historical_boundary": {
            "old_v22_actual_screened_task_count": len(actual_screened_ids),
            "old_v22_invalidated_rollout_count": 144,
            "old_v22_unresumed_task_count": len(planned_not_called_ids),
            "old_v22_unresumed_rollout_count": 624,
            "old_v22_split_task_count": len(old_split_ids),
            "formal_v21_overlap_task_count": len(formal_v21_ids),
            "formal_poc_v1_overlap_task_count": len(formal_poc_ids),
            "task15_overlap_task_count": len(task15_ids),
            "task16_overlap_task_count": len(task16_ids),
            "conservative_excluded_from_new_proposals": len(conservative_excluded),
            "clean_boundary_candidate_count": len(clean_source_ids),
        },
        "source_evidence": source_refs,
        "selection_policy": {
            "order": "current committed ordered universe order",
            "exclude_prior_v22_split_window": True,
            "exclude_known_historical_manifest_overlap": True,
            "exclude_source_exclusions_already_absent_from_ordered_universe": True,
            "runtime_qualification": "must be re-established for selected identities in a later model-free gate",
            "new_blind_freeze_before_qwen": True,
        },
        "tasks": [known_exposure[task_id] for task_id in sorted(by_id, key=lambda t: by_id[t]["ordered_index"])],
    }

    ledger_path = out / "formal_v22_clean_pool_provenance_contamination_ledger.json"
    ledger_path.write_text(json.dumps(ledger, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for key, payload in proposals.items():
        path = out / f"formal_v22_{key}_proposal.json"
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    summary = {
        "ordered_candidates": len(ordered_rows),
        "current_runtime_qualified": len(runtime_rows),
        "actual_invalidated_screened_tasks": len(actual_screened_ids),
        "old_unresumed_task_id_count": len(planned_not_called_ids),
        "old_formal_split_tasks": len(old_split_ids),
        "known_historical_overlap": {
            "formal_v21": len(formal_v21_ids),
        "formal_poc_v1": len(formal_poc_ids),
            "task14": len(task14_ids & set(by_id)),
            "task15": len(task15_ids),
            "task16": len(task16_ids),
        },
        "conservative_excluded": len(conservative_excluded),
        "clean_boundary_candidates": len(clean_source_ids),
        "proposal_counts": {key: len(value["tasks"]) for key, value in proposals.items()},
        "output_sha256": {
            "ledger": sha256_file(ledger_path),
            **{key: sha256_file(out / f"formal_v22_{key}_proposal.json") for key in proposals},
        },
    }
    (out / "formal_v22_clean_pool_rebuild_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
