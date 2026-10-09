"""Execute the same model-free gate used before Task43 smoke/diagnostic launch."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from task43_harness import PreflightPlan, PreflightError, LiveOps, run_model_free_preflight

ROOT = Path("/mnt/data/ywj/formal_v23_task43_grpo_contract_20261009T145329Z")
RESULT = ROOT / "stageA" / "TASK43_LIVE_PREFLIGHT_001.json"
TASKBOOK_SHA256 = "b26defe9c3cd5ab3337108a97203c427bda35069cd5bb53ec7b65e9e5748872b"


def fsync_exclusive(path: Path, payload: dict) -> str:
    encoded = (json.dumps(payload, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        view = memoryview(encoded)
        while view:
            view = view[os.write(fd, view):]
        os.fsync(fd)
    finally:
        os.close(fd)
    parent_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)
    return hashlib.sha256(encoded).hexdigest()


def main() -> int:
    plan = PreflightPlan(
        expected_host="lh4090-node031",
        task_root=ROOT,
        output_root=ROOT / "stageB_smoke_attempt001",
        claim_paths=(ROOT / "DIAGNOSTIC_CLAIM.json", ROOT / "TRAIN_CLAIM.json"),
        model_path=Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B"),
        config_path=Path("/mnt/data/ywj/formal_v23_task36_same_temperature_20261008T150239Z/config.json"),
        expected_config_sha256="4d4e2abffc76f124450dbd742ee2df584d9a4699c7db056d2f17c7062edb7e3a",
        absolute_deadline_epoch=1791602960,
        expected_file_sha256=((
            Path("/mnt/data/ywj/formal_v23_task41_grpo_contract_20261009T125721Z/stageB_first_mixed_batch.json"),
            "fde193e8322eae13ac10c6c668a3c4584bee5c297f40fc680a017fe956559115",
        ),),
        disk_guard_bytes=1_000_000_000_000,
        reservation_bytes=2_000_000_000,
    )
    error = None
    result = None
    try:
        result = run_model_free_preflight(plan, LiveOps())
    except BaseException as exc:
        error = {"type": type(exc).__name__, "message": str(exc)[:2000]}
    helper_path = HERE / "task43_harness.py"
    payload = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "status": "PASS" if error is None else "FAIL",
        "taskbook_sha256": TASKBOOK_SHA256,
        "preflight_helper_path": str(helper_path),
        "preflight_helper_sha256": hashlib.sha256(helper_path.read_bytes()).hexdigest(),
        "result_path": str(RESULT),
        "preflight": result,
        "exception": error,
        "model_calls": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "evaluation_trajectories": 0,
        "ray_init_calls": 0,
        "cuda_context_created": False,
        "claim_created": False,
    }
    payload["sha256"] = fsync_exclusive(RESULT, payload)
    print(json.dumps(payload, sort_keys=True, indent=2))
    return 0 if payload["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
