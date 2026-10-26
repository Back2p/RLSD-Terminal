#!/usr/bin/env python3
"""Metadata-only Task36 pool audit. Never emits task IDs or task content."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PHASE_A = ROOT / "docs/evidence/formal_v23/phase_a"
V22 = ROOT / "docs/evidence/formal_v22/meeting_108_109_clean_pool"
V12_CONFIG = (
    ROOT
    / "handoff/task35_20261026/evidence/raw/"
    / "TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V12.json"
)

POOL_FILES = {
    "blind_primary": "blind_primary_16.json",
    "blind_alternate": "blind_alternate_8.json",
    "training_screen": "training_screen_96.json",
}
EXPECTED_COUNTS = {"blind_primary": 16, "blind_alternate": 8, "training_screen": 96}


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rows(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    return list(manifest.get("records", manifest.get("entries", manifest.get("tasks", []))))


def _ids(rows: list[dict[str, Any]]) -> set[str]:
    return {str(row["task_id"]) for row in rows if row.get("task_id") is not None}


def _tree_hashes(rows: list[dict[str, Any]]) -> set[str]:
    result: set[str] = set()
    for row in rows:
        value = row.get("task_tree_sha256", row.get("source_tree_sha256"))
        if value:
            result.add(str(value))
    return result


def _sif_hashes(rows: list[dict[str, Any]]) -> set[str]:
    result: set[str] = set()
    for row in rows:
        value = row.get("sif_sha256")
        if value is None and isinstance(row.get("sif"), dict):
            value = row["sif"].get("sha256")
        if value:
            result.add(str(value))
    return result


def _all_zero_counters(manifest: dict[str, Any]) -> bool:
    counters = {
        key: value
        for key, value in manifest.items()
        if key.endswith("_calls")
        or key.endswith("_forwards")
        or key.endswith("_updates")
        or key.endswith("_trajectories")
        or key.endswith("_rollouts")
        or key.endswith("_requests")
    }
    counters.update(manifest.get("counters", {}))
    return all(value == 0 for value in counters.values())


def _exposure_counts(rows: list[dict[str, Any]], ledger_by_id: dict[str, dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        ledger_row = ledger_by_id.get(str(row.get("task_id")))
        if ledger_row is None:
            continue
        for flag, value in ledger_row.get("exposure_flags", {}).items():
            if value:
                counts[flag] = counts.get(flag, 0) + 1
    return dict(sorted(counts.items()))


def _proposal_ids(path: Path) -> set[str]:
    return _ids(_rows(_read_json(path)))


def audit_pool(
    *,
    root: Path = ROOT,
    r4_manifest: dict[str, Any] | None = None,
    r4_manifest_sha256: str | None = None,
) -> dict[str, Any]:
    phase_a = root / "docs/evidence/formal_v23/phase_a"
    v22 = root / "docs/evidence/formal_v22/meeting_108_109_clean_pool"
    v12_config_path = (
        root
        / "handoff/task35_20261026/evidence/raw/"
        / "TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V12.json"
    )
    manifests = {role: _read_json(phase_a / filename) for role, filename in POOL_FILES.items()}
    rows_by_role = {role: _rows(manifest) for role, manifest in manifests.items()}
    ids_by_role = {role: _ids(rows) for role, rows in rows_by_role.items()}
    trees_by_role = {role: _tree_hashes(rows) for role, rows in rows_by_role.items()}
    sifs_by_role = {role: _sif_hashes(rows) for role, rows in rows_by_role.items()}

    ledger_path = v22 / "formal_v22_clean_pool_provenance_contamination_ledger.json"
    ledger = _read_json(ledger_path)
    ledger_by_id = {str(row["task_id"]): row for row in ledger["tasks"]}
    old_blind_ids = _proposal_ids(v22 / "formal_v22_blind_manifest_proposal.json")
    old_train_ids = _proposal_ids(v22 / "formal_v22_training_manifest_proposal.json")
    old_dev_ids = _proposal_ids(v22 / "formal_v22_dev_manifest_proposal.json")

    config = _read_json(v12_config_path)
    schedule = config["task86"]["ordered_task_ids_by_update"]
    scheduled_ids = {str(task_id) for task_list in schedule.values() for task_id in task_list}
    scheduled_occurrences = sum(len(task_list) for task_list in schedule.values())

    r4_rows = _rows(r4_manifest) if r4_manifest is not None else []
    r4_ids = _ids(r4_rows)
    r4_trees = _tree_hashes(r4_rows)
    r4_sifs = _sif_hashes(r4_rows)

    pairwise_overlap: dict[str, dict[str, int]] = {}
    role_names = list(POOL_FILES)
    for i, left in enumerate(role_names):
        for right in role_names[i + 1 :]:
            key = f"{left}__{right}"
            pairwise_overlap[key] = {
                "task_id": len(ids_by_role[left] & ids_by_role[right]),
                "task_tree_sha256": len(trees_by_role[left] & trees_by_role[right]),
            }

    role_summary: dict[str, Any] = {}
    for role, rows in rows_by_role.items():
        manifest_path = phase_a / POOL_FILES[role]
        manifest = manifests[role]
        role_summary[role] = {
            "count": len(rows),
            "unique_task_id_count": len(ids_by_role[role]),
            "unique_task_tree_count": len(trees_by_role[role]),
            "unique_sif_count": len(sifs_by_role[role]),
            "manifest_sha256": _sha256_file(manifest_path),
            "dataset_revision": manifest.get("dataset_revision"),
            "model_free_status": manifest.get("status"),
            "all_model_and_training_counters_zero": _all_zero_counters(manifest),
            "historical_exposure_flag_counts": _exposure_counts(rows, ledger_by_id),
            "overlap_with_prior_v22_blind_proposal": len(ids_by_role[role] & old_blind_ids),
            "overlap_with_prior_v22_training_proposal": len(ids_by_role[role] & old_train_ids),
            "overlap_with_prior_v22_dev_proposal": len(ids_by_role[role] & old_dev_ids),
            "overlap_with_task86_train_schedule": len(ids_by_role[role] & scheduled_ids),
            "overlap_with_task86_step3_dev40_ids": len(ids_by_role[role] & r4_ids)
            if r4_manifest is not None
            else None,
            "overlap_with_task86_step3_dev40_task_trees": len(trees_by_role[role] & r4_trees)
            if r4_manifest is not None
            else None,
            "overlap_with_task86_step3_dev40_sif_hashes": len(sifs_by_role[role] & r4_sifs)
            if r4_manifest is not None
            else None,
        }

    internal_checks = {
        "expected_counts_match": all(
            role_summary[role]["count"] == EXPECTED_COUNTS[role] for role in EXPECTED_COUNTS
        ),
        "ids_unique_within_role": all(
            role_summary[role]["unique_task_id_count"] == role_summary[role]["count"]
            for role in role_summary
        ),
        "task_trees_unique_within_role": all(
            role_summary[role]["unique_task_tree_count"] == role_summary[role]["count"]
            for role in role_summary
        ),
        "roles_disjoint_by_id_and_tree": all(
            values["task_id"] == 0 and values["task_tree_sha256"] == 0
            for values in pairwise_overlap.values()
        ),
        "common_dataset_revision": len(
            {manifest.get("dataset_revision") for manifest in manifests.values()}
        )
        == 1,
        "all_phase_a_counters_zero": all(
            role_summary[role]["all_model_and_training_counters_zero"] for role in role_summary
        ),
        "no_recorded_historical_outcome_exposure": all(
            not role_summary[role]["historical_exposure_flag_counts"] for role in role_summary
        ),
        "blind_roles_disjoint_from_task86_train_schedule": all(
            role_summary[role]["overlap_with_task86_train_schedule"] == 0
            for role in ("blind_primary", "blind_alternate")
        ),
        "blind_roles_disjoint_from_task86_step3_dev40": r4_manifest is not None
        and all(
            role_summary[role]["overlap_with_task86_step3_dev40_ids"] == 0
            and role_summary[role]["overlap_with_task86_step3_dev40_task_trees"] == 0
            for role in ("blind_primary", "blind_alternate")
        ),
    }

    identity_overlap = sum(
        role_summary[role]["overlap_with_prior_v22_blind_proposal"] for role in ("blind_primary", "blind_alternate")
    )
    outcome_untouched_but_identity_exposed = identity_overlap > 0

    return {
        "schema": "TASK36_EVALUATION_SPLIT_PROVENANCE_V1",
        "scope": "metadata_only_no_task_content_or_answer_files_opened",
        "dataset": {
            "name": "obiwan96/endless-terminals",
            "revision": manifests["blind_primary"].get("dataset_revision"),
        },
        "candidate_roles": role_summary,
        "pairwise_role_overlap_counts": pairwise_overlap,
        "task86_train_schedule": {
            "update_count": len(schedule),
            "task_occurrence_count": scheduled_occurrences,
            "unique_task_count": len(scheduled_ids),
            "source_config_sha256": _sha256_file(v12_config_path),
        },
        "historical_pool_context": {
            "prior_v22_blind_proposal_task_count": len(old_blind_ids),
            "prior_v22_training_proposal_task_count": len(old_train_ids),
            "prior_v22_dev_proposal_task_count": len(old_dev_ids),
            "blind_candidate_prior_identity_overlap_count": identity_overlap,
            "blind_candidate_prior_dev_proposal_overlap_count": sum(
                role_summary[role]["overlap_with_prior_v22_dev_proposal"]
                for role in ("blind_primary", "blind_alternate")
            ),
            "blind_identity_confidentiality": "EXPOSED_IN_PRIOR_REPOSITORY_PROPOSAL_MANIFESTS"
            if outcome_untouched_but_identity_exposed
            else "NO_PRIOR_PROPOSAL_IDENTITY_OVERLAP_FOUND",
            "recorded_model_outcome_exposure": "NONE_IN_LEDGER_FOR_SELECTED_CANDIDATES"
            if internal_checks["no_recorded_historical_outcome_exposure"]
            else "PRESENT_OR_UNRESOLVED",
            "old_v22_actual_screened_task_count": ledger["historical_boundary"].get(
                "old_v22_actual_screened_task_count"
            ),
            "old_v22_invalidated_rollout_count": ledger["historical_boundary"].get(
                "old_v22_invalidated_rollout_count"
            ),
            "old_v22_unresumed_rollout_count": ledger["historical_boundary"].get(
                "old_v22_unresumed_rollout_count"
            ),
        },
        "step3_dev40_metadata": {
            "manifest_sha256": r4_manifest_sha256,
            "slot_count": len(r4_rows) if r4_manifest is not None else None,
            "available_for_comparison": r4_manifest is not None,
        },
        "checks": internal_checks,
        "blindness_interpretation": "OUTCOME_UNTOUCHED_BUT_NOT_STRICTLY_IDENTITY_BLIND"
        if outcome_untouched_but_identity_exposed
        else "NO_PRIOR_IDENTITY_EXPOSURE_FOUND",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--r4-manifest", type=Path)
    parser.add_argument("--r4-manifest-sha256")
    args = parser.parse_args()
    manifest = _read_json(args.r4_manifest) if args.r4_manifest else None
    r4_sha256 = _sha256_file(args.r4_manifest) if args.r4_manifest else None
    if args.r4_manifest_sha256 and r4_sha256 != args.r4_manifest_sha256:
        parser.error("R4 manifest SHA256 does not match the supplied frozen identity")
    result = audit_pool(
        r4_manifest=manifest,
        r4_manifest_sha256=r4_sha256,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if all(result["checks"].values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
