#!/usr/bin/env python3
"""Seal the final, append-only classification for Formal v2.3 r1 triage."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any


FAILURE_IDS = (
    "task_000000_17347837",
    "task_000000_8ee6f46a",
    "task_000000_da7d6415",
)
BLOCKER_IDS = (
    "task_000000_bd9b4fcf",
    "task_000000_ae44ef80",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_hash(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def excerpt(value: Any, limit: int = 4000) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text if len(text) <= limit else text[:limit] + "\n...[truncated]"


def main() -> int:
    os.umask(0o022)
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--replay-root", type=Path, required=True)
    parser.add_argument("--old-root", type=Path, required=True)
    args = parser.parse_args()

    root = args.root.resolve()
    replay_root = args.replay_root.resolve()
    old_root = args.old_root.resolve()
    evidence = root / "evidence"
    ledger_candidates = (
        replay_root / "evidence" / "replay86_rows.jsonl",
        replay_root / "replay86" / "evidence" / "replay86_rows.jsonl",
    )
    ledger = next((candidate for candidate in ledger_candidates if candidate.is_file()), None)
    if ledger is None:
        raise FileNotFoundError(f"replay86 ledger not found in {ledger_candidates}")
    replay_rows = {row["task_id"]: row for row in read_jsonl(ledger)}
    old_rows = {row["task_id"]: row for row in read_jsonl(old_root / "evidence" / "raw_qualification.jsonl")}
    diagnostics_path = evidence / "failure_diagnostics.json"
    diagnostics = {item["task_id"]: item for item in json.loads(diagnostics_path.read_text(encoding="utf-8"))["tasks"]}
    reprobe_summary_path = evidence / "blocker_reprobe_summary.json"
    reprobe_summary = json.loads(reprobe_summary_path.read_text(encoding="utf-8"))

    failure_explanations = {
        "task_000000_17347837": {
            "classification": "STABLE_TASK_SPECIFIC_FAILURE",
            "basis": "pre-repair and r1 both fail the qualification reference-solution contract with returncode 127; the diagnostic captures the task solution's missing `file` command, while the final verifier still reaches reward 1.0.",
            "failure_layer": "reference_solution_contract",
            "diagnostic_markers": ["bash: line 6: file: command not found", "reference_solution_returncode=127", "final_reward=1.0"],
        },
        "task_000000_8ee6f46a": {
            "classification": "STABLE_TASK_SPECIFIC_FAILURE",
            "basis": "pre-repair and r1 both reach a runnable final verifier with reward 0.0; the targeted r1 episode shows both extracted files at mode 0664, and the verifier fails only its task-specific safe-permission assertions.",
            "failure_layer": "reference_solution_verifier_contract",
            "diagnostic_markers": ["timezone mode 0o664", "locale mode 0o664", "permission assertions failed", "archive and validation-log checks passed"],
        },
        "task_000000_da7d6415": {
            "classification": "STABLE_TASK_SPECIFIC_FAILURE",
            "basis": "pre-repair and r1 both reach a runnable final verifier with reward 0.0; the targeted r1 episode shows the reference solution uses `/usr/local/bin/pip` (Python 3.10, pytest 9.1.1) while the verifier compares against its uvx Python 3.12 environment (pytest 8.4.1), producing a deterministic task-local content mismatch.",
            "failure_layer": "reference_solution_verifier_contract",
            "diagnostic_markers": ["/usr/local/bin/pip", "python 3.10", "pytest==9.1.1 in saved file", "pytest==8.4.1 in verifier reference", "final_reward=0.0"],
        },
    }

    failures: list[dict[str, Any]] = []
    for task_id in FAILURE_IDS:
        old = old_rows[task_id]
        r1 = replay_rows[task_id]
        diag = diagnostics[task_id]
        episode = diag["episodes"][0]
        solution_step = episode["reference_solution_step"]
        final = episode["final_verifier"]
        failures.append(
            {
                "task_id": task_id,
                "ordered_index": int(r1["ordered_index"]),
                "classification": failure_explanations[task_id]["classification"],
                "failure_layer": failure_explanations[task_id]["failure_layer"],
                "basis": failure_explanations[task_id]["basis"],
                "diagnostic_markers": failure_explanations[task_id]["diagnostic_markers"],
                "pre_repair": {
                    "status": old.get("status"),
                    "reference_solution_returncode": (old.get("reference_solution") or {}).get("returncode"),
                    "reference_solution_status": (old.get("reference_solution") or {}).get("status"),
                    "final_reward": (old.get("final_verifier") or {}).get("reward"),
                    "row_sha256": canonical_hash(old),
                },
                "r1_replay": {
                    "status": r1.get("status"),
                    "reference_solution_returncode": (r1.get("reference_solution") or {}).get("returncode"),
                    "reference_solution_status": (r1.get("reference_solution") or {}).get("status"),
                    "final_reward": (r1.get("final_verifier") or {}).get("reward"),
                    "row_sha256": canonical_hash(r1),
                },
                "targeted_r1_diagnostic": {
                    "source_file": str(diagnostics_path),
                    "source_sha256": sha256_file(diagnostics_path),
                    "reference_solution_returncode": solution_step.get("returncode"),
                    "reference_solution_stdout": excerpt(solution_step.get("stdout")),
                    "reference_solution_stderr": excerpt(solution_step.get("stderr")),
                    "post_solution_inspection": excerpt(episode.get("post_solution_inspection", {}).get("stdout")),
                    "final_verifier_returncode": final.get("returncode"),
                    "final_verifier_reward": final.get("reward"),
                    "final_verifier_stdout": excerpt(final.get("stdout")),
                    "final_verifier_stderr": excerpt(final.get("stderr")),
                },
            }
        )

    blocker_classifications = []
    for task_id in BLOCKER_IDS:
        pattern = reprobe_summary["patterns"][task_id]
        blocker_classifications.append(
            {
                "task_id": task_id,
                "original_replay_status": replay_rows[task_id].get("status"),
                "reprobe_statuses": pattern["statuses"],
                "classification": pattern["classification"],
                "interpretation": "All three fixed r1 repetitions qualified, so the original replay blocker was not reproduced; r1 determinism is not established and Phase A must not freeze.",
            }
        )

    classification_payload = {
        "schema_version": "formal_v23_r1_failure_classification_v1",
        "source_replay_rows": str(ledger),
        "source_replay_rows_sha256": sha256_file(ledger),
        "source_reprobe_summary": str(reprobe_summary_path),
        "source_reprobe_summary_sha256": sha256_file(reprobe_summary_path),
        "source_failure_diagnostics": str(diagnostics_path),
        "source_failure_diagnostics_sha256": sha256_file(diagnostics_path),
        "failure_rows": failures,
        "blocker_rows": blocker_classifications,
        "counters": {
            "model_calls": 0,
            "target_model_reward_rollouts": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "formal_evaluation_trajectories": 0,
        },
        "ordered_index_219_plus_started": False,
    }
    atomic_json(evidence / "failure_classification.json", classification_payload)

    replay_summary = json.loads((replay_root / "evidence" / "replay86_summary.json").read_text(encoding="utf-8"))
    reference_row = replay_rows[FAILURE_IDS[0]]
    aggregate = {
        "schema_version": "formal_v23_r1_anomaly_aggregate_final_v1",
        "aggregate_status": "R1_RUNTIME_NONDETERMINISTIC_REPAIR_REQUIRED",
        "decision": "STOP_PHASE_A_NO_219_PLUS",
        "reason": "Both original external-verifier blockers qualified in all three fixed r1 repetitions; the stopped replay anomalies were not reproduced, so r1 determinism is not established even though the three non-blocker failures are stable task-specific exclusions.",
        "replay_status": replay_summary.get("status"),
        "replay_rows": replay_summary.get("rows"),
        "replay_status_counts": replay_summary.get("status_counts"),
        "blocker_classifications": blocker_classifications,
        "failure_classifications": [
            {
                "task_id": item["task_id"],
                "ordered_index": item["ordered_index"],
                "classification": item["classification"],
            }
            for item in failures
        ],
        "runtime_version": reference_row.get("runtime_version"),
        "runtime_manifest_sha256": reference_row.get("runtime_manifest_sha256"),
        "relay_version": reference_row.get("relay_version"),
        "relay_manifest_sha256": reference_row.get("relay_manifest_sha256"),
        "counters": classification_payload["counters"],
        "ordered_index_219_plus_started": False,
        "evidence": {
            "stopped_replay_snapshot": str(evidence / "stopped_replay_snapshot.json"),
            "blocker_reprobes": str(evidence / "blocker_reprobes.jsonl"),
            "blocker_diagnostics": str(evidence / "blocker_diagnostics.json"),
            "failure_diagnostics": str(diagnostics_path),
            "failure_classification": str(evidence / "failure_classification.json"),
        },
    }
    atomic_json(evidence / "aggregate_triage_final.json", aggregate)
    print(json.dumps({"event": "triage_finalized", "aggregate_status": aggregate["aggregate_status"]}, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
