#!/usr/bin/env python3
"""Resolve an already-executed pristine verifier recovery without rerunning it."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ordered-universe", type=Path, required=True)
    parser.add_argument("--raw-runtime-ledger", type=Path, required=True)
    parser.add_argument("--recovery-output", type=Path, required=True)
    parser.add_argument("--ordered-index", type=int, required=True)
    parser.add_argument("--output-ledger", type=Path, required=True)
    parser.add_argument("--resolution-output", type=Path, required=True)
    args = parser.parse_args()

    ordered = json.loads(args.ordered_universe.read_text(encoding="utf-8"))
    ordered_index = args.ordered_index
    target = next(row for row in ordered["tasks"] if int(row["ordered_index"]) == ordered_index)
    task_id = str(target["task_id"])
    raw_rows = read_jsonl(args.raw_runtime_ledger)
    matches = [row for row in raw_rows if int(row.get("ordered_index", -1)) == ordered_index]
    if len(matches) != 1:
        raise SystemExit(f"expected one raw row for ordered index {ordered_index}, found {len(matches)}")
    raw = matches[0]
    if raw.get("task_id") != task_id or raw.get("status") != "BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY":
        raise SystemExit(f"raw row is not the frozen index{ordered_index} blocked identity")

    recovery = json.loads(args.recovery_output.read_text(encoding="utf-8"))
    if recovery.get("ordered_index") != ordered_index or recovery.get("task_id") != task_id:
        raise SystemExit("recovery identity mismatch")
    if recovery.get("recovery_attempt") != 1:
        raise SystemExit("unexpected recovery attempt number")
    if recovery.get("source_task_tree_sha256") != target["task_tree_sha256"]:
        raise SystemExit("recovery source hash differs from frozen universe")
    if recovery.get("sif", {}).get("sha256") != raw.get("sif", {}).get("sha256"):
        raise SystemExit("recovery SIF hash differs from raw attempt")
    if recovery.get("sif", {}).get("bytes") != raw.get("sif", {}).get("bytes"):
        raise SystemExit("recovery SIF size differs from raw attempt")

    verifier = recovery.get("final_verifier", {})
    # Index 61 failed at the pristine verifier stage.  reward=0 is the
    # expected negative pristine outcome; the recovery gate is transport and
    # runnability, not task success.
    if not (
        verifier.get("runnable") is True
        and verifier.get("returncode") == 0
        and verifier.get("timed_out") is False
        and verifier.get("reward") == 0.0
        and recovery.get("teardown", {}).get("status") == "PASS"
    ):
        raise SystemExit("recovery does not satisfy pristine verifier recovery PASS gate")

    resolved = dict(raw)
    resolved["status"] = "RUNTIME_QUALIFIED"
    resolved["recovery_attempt"] = 1
    resolved["recovery_resolution"] = "EXTERNAL_VERIFIER_TIMEOUT_RECOVERED"
    resolved["recovery_evidence_path"] = str(args.recovery_output)
    resolved["raw_blocked_status"] = raw["status"]
    resolved["pristine_verifier"] = {
        "status": "PASS",
        "runnable": True,
        "reward": 0.0,
        "returncode": 0,
        "timed_out": False,
        "recovered_from_external_timeout": True,
    }
    resolved["recovery_teardown"] = recovery["teardown"]
    resolved["model_calls"] = 0
    resolved["target_model_reward_rollouts"] = 0
    resolved["optimizer_updates"] = 0
    resolved["critic_calls"] = 0
    resolved["teacher_forwards"] = 0
    resolved["formal_evaluation_trajectories"] = 0

    canonical = [row for row in raw_rows if int(row.get("ordered_index", -1)) != ordered_index]
    canonical.append(resolved)
    canonical.sort(key=lambda row: int(row["ordered_index"]))
    ids = [row["task_id"] for row in canonical]
    if len(ids) != len(set(ids)):
        raise SystemExit("canonical ledger contains duplicate task IDs")
    atomic_write(
        args.output_ledger,
        "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in canonical),
    )
    resolution = {
        "schema_version": "formal_v22_external_verifier_recovery_resolution_v1",
        "ordered_index": ordered_index,
        "task_id": task_id,
        "raw_runtime_ledger": str(args.raw_runtime_ledger),
        "recovery_evidence": str(args.recovery_output),
        "raw_status": raw["status"],
        "recovery_attempt": 1,
        "recovery_gate": "PASS",
        "resolution": "RUNTIME_QUALIFIED",
        "pristine_reward": 0.0,
        "pristine_verifier_ran_normally": True,
        "sif_sha256": recovery["sif"]["sha256"],
        "sif_bytes": recovery["sif"]["bytes"],
        "source_task_tree_sha256": target["task_tree_sha256"],
        "recovery_evidence_sha256": sha256(args.recovery_output),
        "canonical_ledger": str(args.output_ledger),
        "model_calls": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
        "note": "Pristine reward=0 is the expected untouched-task outcome; PASS means the verifier transport/contract recovered without timeout.",
    }
    atomic_write(args.resolution_output, json.dumps(resolution, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    print(json.dumps({"status": "PASS", "task_id": task_id, "canonical_rows": len(canonical)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
