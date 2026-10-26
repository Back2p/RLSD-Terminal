#!/usr/bin/env python3
"""Freeze Task39 replacement IDs from metadata only; never inspect task answers."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tomllib
from typing import Any


SELECTION_PREFIX = "TASK39_REPLACEMENT_POOL_V1|2026-10-27|"
EXPECTED_CANDIDATES = 96
EXPECTED_CLEAN = 90
POOL_SIZE = 16
MODEL_COUNTERS = (
    "model_calls",
    "target_model_reward_rollouts",
    "formal_evaluation_trajectories",
    "optimizer_updates",
    "teacher_forwards",
    "critic_calls",
)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
IDENTITY_INDEX_KEYS = {"schema", "purpose", "source_manifest_sha256", "records"}
IDENTITY_ROW_KEYS = {"task_id", "task_tree_sha256", "sif_sha256"}
IDENTITY_COUNTS = {
    "task86_train10": 10,
    "step3_dev40": 10,
    "task39_quarantined_primary16": 16,
}


class ReplacementPoolError(RuntimeError):
    """A fail-closed metadata-only pool gate error."""


def _read_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        raise ReplacementPoolError("metadata JSON could not be read") from None


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except Exception:
        raise ReplacementPoolError("metadata file could not be hashed") from None
    return digest.hexdigest()


def _sha(value: Any, label: str) -> str:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise ReplacementPoolError(f"invalid {label} identity digest")
    return value


def project_candidate_metadata(row: Any) -> dict[str, Any]:
    """Copy only predeclared identity fields; ignore all other row contents."""
    if not isinstance(row, dict):
        raise ReplacementPoolError("candidate metadata row is not an object")
    task_id = row.get("task_id")
    if not isinstance(task_id, str) or not task_id or "/" in task_id or "\\" in task_id:
        raise ReplacementPoolError("candidate metadata has no safe task identity")
    if row.get("role") != "TRAINING_SCREEN" or row.get("status") != "RUNTIME_QUALIFIED":
        raise ReplacementPoolError("candidate is outside the frozen training-screen role")
    sif = row.get("sif")
    if not isinstance(sif, dict):
        raise ReplacementPoolError("candidate has no frozen source SIF identity")
    source_path = row.get("source_relative_path")
    if not isinstance(source_path, str) or not source_path or Path(source_path).is_absolute():
        raise ReplacementPoolError("candidate has no safe relative source path")
    if ".." in Path(source_path).parts:
        raise ReplacementPoolError("candidate source path is not confined")
    size = sif.get("bytes")
    if type(size) is not int or size <= 0:
        raise ReplacementPoolError("candidate has an invalid source SIF size")
    return {
        "task_id": task_id,
        "task_tree_sha256": _sha(row.get("task_tree_sha256"), "source-tree"),
        "source_relative_path": source_path,
        "prior_sif_sha256": _sha(sif.get("sha256"), "prior SIF"),
        "prior_sif_bytes": size,
        "role": "TRAINING_SCREEN",
        "status": "RUNTIME_QUALIFIED",
    }


def read_task_timeout_sec(task_root: Path) -> int:
    """Read only task.toml [verifier].timeout_sec, never task.json or solutions."""
    try:
        with (task_root / "task.toml").open("rb") as handle:
            document = tomllib.load(handle)
    except Exception:
        raise ReplacementPoolError("task.toml verifier timeout metadata is unavailable") from None
    verifier = document.get("verifier")
    timeout = verifier.get("timeout_sec") if isinstance(verifier, dict) else None
    if type(timeout) is not int or timeout <= 0:
        raise ReplacementPoolError("task.toml verifier timeout must be a positive integer")
    return timeout


def read_identity_index(
    path: Path, expected_purpose: str, expected_count: int,
) -> tuple[dict[str, set[str]], str]:
    """Read a normalized identity-only index with an exact, answer-free schema."""
    document = _read_json(path)
    if not isinstance(document, dict) or set(document) != IDENTITY_INDEX_KEYS:
        raise ReplacementPoolError("identity index schema is not the allowlisted format")
    if document.get("schema") != "task39_identity_index_v1" or document.get("purpose") != expected_purpose:
        raise ReplacementPoolError("identity index purpose or schema mismatch")
    source_sha = _sha(document.get("source_manifest_sha256"), "source manifest")
    rows = document.get("records")
    if not isinstance(rows, list):
        raise ReplacementPoolError("identity index records are malformed")
    if len(rows) != expected_count:
        raise ReplacementPoolError("identity index record count differs from the frozen source")
    identities = {"task_id": set(), "task_tree_sha256": set(), "sif_sha256": set()}
    for row in rows:
        if not isinstance(row, dict) or set(row) != IDENTITY_ROW_KEYS:
            raise ReplacementPoolError("identity index row is not the allowlisted format")
        task_id = row.get("task_id")
        if not isinstance(task_id, str) or not task_id or "/" in task_id or "\\" in task_id:
            raise ReplacementPoolError("identity index contains an invalid task identity")
        identities["task_id"].add(task_id)
        identities["task_tree_sha256"].add(_sha(row.get("task_tree_sha256"), "source-tree"))
        identities["sif_sha256"].add(_sha(row.get("sif_sha256"), "SIF"))
    if any(len(values) != len(rows) for values in identities.values()):
        raise ReplacementPoolError("identity index contains duplicate identities")
    return identities, source_sha


def _ledger_exposure(ledger_row: Any) -> bool:
    if not isinstance(ledger_row, dict):
        raise ReplacementPoolError("exposure ledger row is malformed")
    source = ledger_row.get("source")
    flags = ledger_row.get("exposure_flags")
    if not isinstance(source, dict) or not isinstance(flags, dict):
        raise ReplacementPoolError("exposure ledger lacks identity or exposure flags")
    if any(type(value) is not bool for value in flags.values()):
        raise ReplacementPoolError("exposure flags must be explicit booleans")
    evidence = ledger_row.get("exposure_evidence")
    if not isinstance(evidence, dict):
        raise ReplacementPoolError("exposure evidence metadata is malformed")
    # This is the only outcome-bearing evidence field in this ledger; do not
    # read or serialize any referenced artifact contents.
    return any(flags.values()) or evidence.get("v22_actual_outcome_audit") is not None


def selection_digest(task_id: str, task_tree_sha256: str) -> str:
    payload = f"{SELECTION_PREFIX}{task_id}|{task_tree_sha256}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def select_replacement_pool(
    *,
    candidate_document: dict[str, Any],
    exposure_document: dict[str, Any],
    blocked_identity_sets: list[dict[str, set[str]]],
    expected_candidate_count: int = EXPECTED_CANDIDATES,
    expected_clean_count: int = EXPECTED_CLEAN,
    pool_size: int = POOL_SIZE,
) -> list[dict[str, Any]]:
    """Cross-check manifests by ID/tree/SIF, then hash-rank before any model output."""
    if not isinstance(candidate_document, dict) or not isinstance(exposure_document, dict):
        raise ReplacementPoolError("candidate or exposure metadata is malformed")
    if candidate_document.get("manifest_name") != "formal_v23_forward_only_training_screen_96":
        raise ReplacementPoolError("unexpected candidate-universe manifest")
    records = candidate_document.get("records")
    ledger_rows = exposure_document.get("tasks")
    if not isinstance(records, list) or not isinstance(ledger_rows, list):
        raise ReplacementPoolError("candidate or exposure record list is unavailable")
    if len(records) != expected_candidate_count:
        raise ReplacementPoolError("candidate universe count differs from its frozen size")

    counter_values = [candidate_document.get(key) for key in MODEL_COUNTERS]
    if any(type(value) is not int or value != 0 for value in counter_values):
        raise ReplacementPoolError("candidate-universe model exposure counters are nonzero or missing")

    ledger_by_id: dict[str, dict[str, Any]] = {}
    for row in ledger_rows:
        if not isinstance(row, dict) or not isinstance(row.get("task_id"), str):
            raise ReplacementPoolError("exposure ledger identity rows are malformed")
        if row["task_id"] in ledger_by_id:
            raise ReplacementPoolError("exposure ledger has duplicate task identities")
        ledger_by_id[row["task_id"]] = row

    block_ids = set().union(*(item["task_id"] for item in blocked_identity_sets))
    block_trees = set().union(*(item["task_tree_sha256"] for item in blocked_identity_sets))
    block_sifs = set().union(*(item["sif_sha256"] for item in blocked_identity_sets))
    seen_ids: set[str] = set()
    seen_trees: set[str] = set()
    seen_sifs: set[str] = set()
    eligible: list[dict[str, Any]] = []

    for raw in records:
        candidate = project_candidate_metadata(raw)
        task_id = candidate["task_id"]
        tree = candidate["task_tree_sha256"]
        sif = candidate["prior_sif_sha256"]
        if task_id in seen_ids or tree in seen_trees or sif in seen_sifs:
            raise ReplacementPoolError("candidate universe contains duplicate task/tree/SIF identities")
        seen_ids.add(task_id)
        seen_trees.add(tree)
        seen_sifs.add(sif)

        ledger = ledger_by_id.get(task_id)
        if ledger is None:
            raise ReplacementPoolError("candidate is absent from the historical exposure ledger")
        ledger_source = ledger.get("source")
        if not isinstance(ledger_source, dict) or ledger_source.get("task_tree_sha256") != tree:
            raise ReplacementPoolError("candidate tree identity differs from the historical exposure ledger")
        if _ledger_exposure(ledger):
            continue
        if task_id in block_ids or tree in block_trees or sif in block_sifs:
            continue
        candidate["selection_sha256"] = selection_digest(task_id, tree)
        eligible.append(candidate)

    if len(eligible) != expected_clean_count:
        raise ReplacementPoolError(
            f"eligible candidate count is {len(eligible)}; expected {expected_clean_count}; no pool frozen"
        )
    if not 1 <= pool_size <= len(eligible):
        raise ReplacementPoolError("requested pool size is outside the eligible candidate count")
    eligible.sort(key=lambda row: (row["selection_sha256"], row["task_id"], row["task_tree_sha256"]))
    selected = []
    for index, row in enumerate(eligible[:pool_size], start=1):
        selected.append({**row, "selection_order": index})
    return selected


def _write_exclusive(path: Path, value: Any) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(path, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        raise ReplacementPoolError("replacement manifest could not be written atomically") from None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-manifest", type=Path, required=True)
    parser.add_argument("--exposure-ledger", type=Path, required=True)
    parser.add_argument("--task86-identity-index", type=Path, required=True)
    parser.add_argument("--step3-dev40-identity-index", type=Path, required=True)
    parser.add_argument("--quarantined-primary-identity-index", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    indexes = [
        read_identity_index(
            args.task86_identity_index, "task86_train10", IDENTITY_COUNTS["task86_train10"],
        ),
        read_identity_index(
            args.step3_dev40_identity_index, "step3_dev40", IDENTITY_COUNTS["step3_dev40"],
        ),
        read_identity_index(
            args.quarantined_primary_identity_index,
            "task39_quarantined_primary16",
            IDENTITY_COUNTS["task39_quarantined_primary16"],
        ),
    ]
    candidate_document = _read_json(args.candidate_manifest)
    exposure_document = _read_json(args.exposure_ledger)
    selected = select_replacement_pool(
        candidate_document=candidate_document,
        exposure_document=exposure_document,
        blocked_identity_sets=[identity for identity, _ in indexes],
    )
    output = {
        "schema": "task39_replacement_pool_preregistration_v1",
        "status": "FROZEN_BEFORE_MODEL_OUTPUT",
        "result_label": "TASK39_REPLACEMENT_POOL_OUTCOME_HELDOUT_NOT_STRICT_IDENTITY_BLIND",
        "candidate_manifest_sha256": file_sha256(args.candidate_manifest),
        "exposure_ledger_sha256": file_sha256(args.exposure_ledger),
        "identity_index_sha256": {
            "task86_train10": indexes[0][1],
            "step3_dev40": indexes[1][1],
            "quarantined_primary16": indexes[2][1],
        },
        "selection_prefix": SELECTION_PREFIX,
        "expected_clean_candidates": EXPECTED_CLEAN,
        "pool_size": POOL_SIZE,
        "slots_per_task_per_arm": 4,
        "selected": selected,
        "answer_content_read": False,
        "task_content_output": False,
        "heldout_tests_or_verifier_executed": False,
    }
    _write_exclusive(args.output, output)
    print(f"REPLACEMENT_POOL_FROZEN count={len(selected)} output={args.output}", flush=True)


if __name__ == "__main__":
    main()
