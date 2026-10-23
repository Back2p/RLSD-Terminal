#!/usr/bin/env python3
"""Read-only fingerprints for sealed Task153/Task155 records.

The report intentionally emits only statuses, counts, and digests. It never
opens a Docker connection and never writes below either historical run root.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


TASK153_RUN_ROOT = Path("/mnt/data/ywj/task153_real_docker_verifier_20261023/canary-001")
TASK153_MARKER = TASK153_RUN_ROOT.parent / "TASK153_ENGINEERING_CANARY_CONSUMED.json"
TASK155_RUN_ROOT = Path("/mnt/data/ywj/task155_reward_bridge_canary_20261023/canary-001")
TASK155_MARKER = TASK155_RUN_ROOT.parent / "TASK155_ENGINEERING_CANARY_CONSUMED.json"


class HistoryAuditError(RuntimeError):
    """A sealed historical run is absent, malformed, or unexpectedly changed."""


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _file_sha(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise HistoryAuditError("a sealed history file is absent or symlinked")
    return _sha(path.read_bytes())


def _tree_digest(root: Path) -> tuple[int, str]:
    if root.is_symlink() or not root.is_dir():
        raise HistoryAuditError("a sealed historical run root is absent or symlinked")
    rows: list[tuple[str, int, str]] = []
    for path in sorted(root.rglob("*"), key=lambda value: value.relative_to(root).as_posix()):
        if path.is_symlink():
            raise HistoryAuditError("a sealed historical run contains a symlink")
        if path.is_file():
            raw = path.read_bytes()
            rows.append((path.relative_to(root).as_posix(), len(raw), _sha(raw)))
    digest = hashlib.sha256()
    for relative, size, file_sha in rows:
        encoded = relative.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
        digest.update(size.to_bytes(8, "big"))
        digest.update(bytes.fromhex(file_sha))
    return len(rows), digest.hexdigest()


def _json_file(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise HistoryAuditError("a sealed historical identity record is absent or symlinked")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HistoryAuditError("a sealed historical identity record is malformed") from exc
    if not isinstance(value, dict):
        raise HistoryAuditError("a sealed historical identity record is not an object")
    return value


def snapshot_run(*, label: str, run_root: Path, marker_path: Path,
                 expected_failure_status: str, failure_name: str, receipt_name: str,
                 expected_run_id: str) -> dict[str, Any]:
    run_started_path = run_root / "RUN_STARTED.json"
    failure_path = run_root / failure_name
    marker = _json_file(marker_path)
    started = _json_file(run_started_path)
    failure = _json_file(failure_path)
    if (marker.get("run_id") != expected_run_id
            or started.get("run_id") != expected_run_id
            or marker.get("preflight_status") != "PRECLAIM_PASS"
            or started.get("preflight_status") != "PRECLAIM_PASS"
            or failure.get("status") != expected_failure_status
            or failure.get("run_id") != expected_run_id):
        raise HistoryAuditError(f"{label} sealed run state differs from the expected failure")
    file_count, tree_sha = _tree_digest(run_root)
    receipt_path = run_root / receipt_name
    if receipt_path.exists() or receipt_path.is_symlink():
        raise HistoryAuditError(f"{label} unexpectedly contains a completion receipt")
    if any(failure.get(field) is True for field in
           ("claim_created", "model_loaded", "gpu_used")):
        raise HistoryAuditError(f"{label} failure record overstates execution")
    return {
        "status": "ENGINEERING_CANARY_FAILED / ONE_SHOT_CONSUMED",
        "failure_receipt_status": failure["status"],
        "run_id": expected_run_id,
        "run_root_file_count": file_count,
        "run_root_tree_sha256": tree_sha,
        "consumed_marker_sha256": _file_sha(marker_path),
        "run_started_sha256": _file_sha(run_started_path),
        "failure_receipt_sha256": _file_sha(failure_path),
        "completion_receipt_absent": True,
        "claim_created_recorded": "claim_created" in failure,
        "claim_created": failure.get("claim_created"),
        "model_loaded_recorded": "model_loaded" in failure,
        "model_loaded": failure.get("model_loaded"),
        "gpu_used_recorded": "gpu_used" in failure,
        "gpu_used": failure.get("gpu_used"),
    }


def snapshot() -> dict[str, Any]:
    task153 = snapshot_run(
        label="task153", run_root=TASK153_RUN_ROOT, marker_path=TASK153_MARKER,
        expected_failure_status="ENGINEERING_CANARY_FAILED",
        failure_name="TASK153_ENGINEERING_CANARY_FAILURE.json",
        receipt_name="TASK153_REAL_DOCKER_VERIFIER_RESULT.json",
        expected_run_id="task153-canary-001",
    )
    task155 = snapshot_run(
        label="task155", run_root=TASK155_RUN_ROOT, marker_path=TASK155_MARKER,
        expected_failure_status="ENGINEERING_CANARY_FAILED / ONE_SHOT_CONSUMED",
        failure_name="TASK155_ENGINEERING_CANARY_FAILURE.json",
        receipt_name="TASK155_CPU_CANARY_RESULT.json",
        expected_run_id="task155-canary-001",
    )
    return {
        "schema": "TASK156_HISTORICAL_INVARIANCE_SNAPSHOT_V1",
        "status": "READ_ONLY_AUDIT_PASS",
        "task153": task153,
        "task155": task155,
    }


if __name__ == "__main__":
    print(json.dumps(snapshot(), sort_keys=True, indent=2))
