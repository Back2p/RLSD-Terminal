#!/usr/bin/env python3
"""Seal the model-free Formal v2.1 structural ledger and blind manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


SOURCE_COMMIT = "03bddac74ada2fa344df0e93b4a3ace2034294d1"
ORDERED_UNIVERSE_COMMIT = "133c927fd0005a2266b73fd9e5e883ad5f0844ae"
TOOLING_COMMIT = "1c075f95e04d36884ff59a77eb19a404a3094459"
SALT = "formal-v21-termigen-confirmatory-v1"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return sha256_bytes(payload)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--ordered-universe", type=Path, required=True)
    parser.add_argument("--results-dir", type=Path, required=True)
    parser.add_argument("--failure-ledger", type=Path, required=True)
    parser.add_argument("--qualification-logs-dir", type=Path, required=True)
    parser.add_argument("--materialization-start-utc", required=True)
    parser.add_argument("--server-free-before-bytes", type=int, required=True)
    parser.add_argument("--server-free-after-bytes", type=int, required=True)
    args = parser.parse_args()

    universe = json.loads(args.ordered_universe.read_text())
    candidates = {item["ordered_index"]: item for item in universe["ordered_candidates"]}

    results = {}
    for path in args.results_dir.glob("*.json"):
        record = json.loads(path.read_text())
        results[record["ordered_index"]] = record

    failures = {}
    if args.failure_ledger.exists():
        for line in args.failure_ledger.read_text().splitlines():
            if line.strip():
                record = json.loads(line)
                failures[record["ordered_index"]] = record

    attempted_indices = sorted(set(results) | set(failures))
    if attempted_indices != list(range(15)):
        raise SystemExit(f"expected attempted indices 0..14, got {attempted_indices}")

    ledger_records = []
    qualified = []
    for index in attempted_indices:
        candidate = candidates[index]
        if index in results:
            record = dict(results[index])
            if record["task_id"] != candidate["task_id"]:
                raise SystemExit(f"task identity mismatch at index {index}")
            qualification_log = args.qualification_logs_dir / Path(record["qualification_log"]).name
            record["order_key"] = candidate["order_key"]
            record["qualification_log_sha256"] = sha256_file(qualification_log) if qualification_log.exists() else None
            record["qualification_evidence_sha256"] = canonical_sha256(
                {"status": record["status"], "checks": record.get("checks"), "teardown": record.get("teardown")}
            )
            record["ledger_entry_kind"] = "server_structural_qualification"
            qualified.append(record)
        else:
            record = dict(failures[index])
            if record["task_id"] != candidate["task_id"]:
                raise SystemExit(f"failure identity mismatch at index {index}")
            record.update(
                {
                    "order_key": candidate["order_key"],
                    "task_tree_sha256": candidate["task_tree_sha256"],
                    "instruction_sha256": candidate["instruction_sha256"],
                    "task_toml_sha256": candidate["task_toml_sha256"],
                    "dockerfile_sha256": candidate["dockerfile_sha256"],
                    "tests_tree_sha256": candidate["tests_tree_sha256"],
                    "test_sh_sha256": candidate["test_sh_sha256"],
                    "ledger_entry_kind": "local_structural_failure",
                }
            )
        ledger_records.append(record)

    qualified.sort(key=lambda item: item["ordered_index"])
    if len(qualified) != 14:
        raise SystemExit(f"expected 14 qualified candidates, got {len(qualified)}")

    def blind_entry(record: dict, role: str, reservation_rank: int) -> dict:
        checks = record["checks"]
        candidate = candidates[record["ordered_index"]]
        return {
            "role": role,
            "reservation_rank": reservation_rank,
            "ordered_index": record["ordered_index"],
            "task_id": record["task_id"],
            "source_relative_task_path": candidate["source_relative_task_path"],
            "order_key": candidate["order_key"],
            "source_commit": record["source_commit"],
            "task_tree_sha256": record["task_tree_sha256"],
            "instruction_sha256": record["instruction_sha256"],
            "task_toml_sha256": record["task_toml_sha256"],
            "dockerfile_sha256": record["dockerfile_sha256"],
            "tests_tree_sha256": record["tests_tree_sha256"],
            "test_sh_sha256": record["test_sh_sha256"],
            "archive": record["archive"],
            "sif": record["sif"],
            "pristine_verifier": checks["pristine_verifier"],
            "student_phase_isolation": checks["student_phase_isolation"],
            "persistent_episode": checks["persistent_episode"],
            "fresh_reset": checks["fresh_reset"],
            "teardown": record["teardown"],
            "post_verify_step_blocked": checks["persistent_episode"]["post_verify_step_blocked"],
            "qualification_log": {
                "path": record["qualification_log"],
                "sha256": record["qualification_log_sha256"],
            },
            "import_log": {
                "path": record["import"]["log_path"],
                "sha256": record["import"]["log_sha256"],
            },
            "qualification_evidence_sha256": record["qualification_evidence_sha256"],
            "model_calls": record["model_calls"],
            "target_model_reward_rollouts": record["target_model_reward_rollouts"],
            "optimizer_updates": record["optimizer_updates"],
            "formal_evaluation_trajectories": record["formal_evaluation_trajectories"],
        }

    primary = [blind_entry(record, "BLIND_PRIMARY", rank) for rank, record in enumerate(qualified[:12], 1)]
    alternates = [blind_entry(record, "BLIND_ALTERNATE", rank) for rank, record in enumerate(qualified[12:14], 1)]

    ledger_path = args.repo_root / "docs/evidence/formal_v21/formal_v21_structural_qualification_ledger.jsonl"
    ledger_path.write_text("\n".join(json.dumps(item, sort_keys=True, ensure_ascii=False) for item in ledger_records) + "\n")

    result0 = results[0]
    result14 = results[14]
    failure_classes = {}
    for failure in failures.values():
        failure_classes[failure["failure_class"]] = failure_classes.get(failure["failure_class"], 0) + 1

    tool_hashes = {}
    for name in (
        "scripts/formal_v21_freeze_ordered_universe.py",
        "scripts/formal_v21_build_candidate.py",
        "scripts/formal_v21_import_and_qualify.py",
        "scripts/formal_v21_finalize_blind_manifest.py",
    ):
        tool_hashes[name] = sha256_file(args.repo_root / name)

    manifest = {
        "schema_version": "formal_v21_blind_frozen_manifest_v1",
        "status": "BLIND_SET_FROZEN",
        "source": {
            "repository": "ucsb-mlsec/terminal-bench-env",
            "commit": SOURCE_COMMIT,
            "raw_metadata_complete_pool": 3566,
            "dev_excluded": 12,
            "ordered_universe_candidates": 3554,
        },
        "ordered_universe": {
            "commit": ORDERED_UNIVERSE_COMMIT,
            "json_sha256": sha256_file(args.ordered_universe),
            "duplicate_full_tree_groups": universe["ordering"]["duplicate_full_task_tree_group_count"],
            "ordering_salt": SALT,
            "order_key_formula": universe["ordering"]["order_key_formula"],
        },
        "tooling": {
            "repository_checkout_commit": TOOLING_COMMIT,
            "tool_sha256": tool_hashes,
            "apptainer_invocation": "--ignore-subuid --fakeroot",
            "qualification_schema": "formal_v21_structural_qualification_v1",
        },
        "materialization": {
            "started_at_utc": args.materialization_start_utc,
            "ended_at_utc": utc_now(),
            "attempted_candidate_count": len(attempted_indices),
            "local_linux_amd64_builds_pass": len(results),
            "offline_sif_imports_pass": len(results),
            "pristine_reward_zero_pass": sum(1 for record in results.values() if record["checks"]["pristine_verifier"]["reward"] == 0.0),
            "fully_structurally_qualified": len(qualified),
            "structural_failure_count": len(failures),
            "failure_breakdown": failure_classes,
            "failed_ordered_indices": sorted(failures),
            "server_free_before_bytes": args.server_free_before_bytes,
            "server_free_after_bytes": args.server_free_after_bytes,
            "server_free_floor_bytes": 60000000000,
        },
        "assertions": {
            "target_model_rollouts_before_blind_freeze": 0,
            "blind_model_screening": 0,
            "blind_guidelines_generated": 0,
            "hindsight_critic_runs": 0,
            "privileged_teacher_runs": 0,
            "optimizer_updates": 0,
            "formal_evaluation_trajectories": 0,
            "training_screen_window_selected": False,
        },
        "blind_primary": primary,
        "blind_alternates": alternates,
        "ledger": {
            "path": "docs/evidence/formal_v21/formal_v21_structural_qualification_ledger.jsonl",
            "sha256": sha256_file(ledger_path),
        },
    }
    manifest_path = args.repo_root / "docs/evidence/formal_v21/formal_v21_blind_frozen_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n")

    print(json.dumps({
        "status": manifest["status"],
        "attempted": len(attempted_indices),
        "qualified": len(qualified),
        "failure_breakdown": failure_classes,
        "primary": [item["task_id"] for item in primary],
        "alternates": [item["task_id"] for item in alternates],
        "server_free_after_bytes": args.server_free_after_bytes,
        "ledger_sha256": sha256_file(ledger_path),
        "manifest_sha256": sha256_file(manifest_path),
    }, indent=2))


if __name__ == "__main__":
    main()
