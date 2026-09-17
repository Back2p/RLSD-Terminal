#!/usr/bin/env python3
"""Materialize small, pre-runtime TermiGen audit/freeze artifacts.

The source inventory is generated from the pinned, relayed source tree.  This
script deliberately emits only compact provenance and the first DEV freeze;
it never copies task payloads or model artifacts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


COMMIT = "03bddac74ada2fa344df0e93b4a3ace2034294d1"
SOURCE = "/mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local"
ZIP_SHA256 = "1d6cfab428b496d489922426f9800fca502200a04a0deff351b4b1e786e185b8"
ZIP_BYTES = 33748855
FSCK_PASS = True


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def dump(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", type=Path, required=True)
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--free-before", type=int, required=True)
    args = ap.parse_args()

    inventory = json.loads(args.inventory.read_text())
    records = inventory["records"]
    counts = inventory["counts"]
    zip_contract = inventory["zip"]["contract"]
    inventory_hash = sha256_file(args.inventory)
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    stage = {
        "schema_version": "termigen_source_stage_manifest_v2",
        "status": "PASS_PRE_RUNTIME",
        "source": {
            "kind": "local_relay_of_pinned_git_source",
            "path": SOURCE,
            "commit": COMMIT,
            "network_access_used_on_server": False,
            "git_fsck_pass": FSCK_PASS,
            "inventory_path_server": "/mnt/data/ywj/formal_v21_source/termigen_contract_inventory_v2.json",
            "inventory_sha256": inventory_hash,
        },
        "observed_source": {
            "harbor_top_level_directories": inventory["harbor_top_level_directory_count"],
            "harbor_task_directories": inventory["harbor_task_count"],
            "non_task_top_level_directories": inventory["non_task_top_level_dirs"],
            "regular_file_count": 31213,
            "total_bytes": 909695584,
            "termigen_env_zip_bytes": ZIP_BYTES,
            "termigen_env_zip_sha256": ZIP_SHA256,
            "termigen_env_zip_entry_count": zip_contract["entry_count"],
            "termigen_env_zip_listing_sha256": zip_contract["listing_sha256"],
        },
        "safety": {
            "server_free_bytes_before_audit": args.free_before,
            "writes_under_ywj_only": True,
            "training_started": False,
            "evaluation_started": False,
            "target_reward_or_model_inference_started": False,
            "source_payload_committed": False,
        },
        "generated_at_utc": now,
    }

    compact = {
        "schema_version": "termigen_source_contract_audit_v2",
        "status": "PASS_METADATA_AUDIT_NO_WITNESS",
        "source_commit": COMMIT,
        "source_path": SOURCE,
        "inventory_sha256": inventory_hash,
        "task_contract": {
            "harbor_task_count": inventory["harbor_task_count"],
            "harbor_top_level_directory_count": inventory["harbor_top_level_directory_count"],
            "non_task_top_level_dirs": inventory["non_task_top_level_dirs"],
            "counts": counts,
            "zip_contract": {
                "bytes": inventory["zip"]["bytes"],
                "sha256": inventory["zip"]["sha256"],
                **zip_contract,
            },
        },
        "witness_interpretation": {
            "shipped_executable_witness_count": counts["shipped_executable_witness"],
            "shipped_successful_trajectory_count": counts["shipped_successful_trajectory"],
            "no_witness_task_count": counts["no_witness"],
            "note": "The 44 zip entries matching trajectory/reference/oracle-like names are task data or test assets, not executable official solution witnesses. No task has solution/solve.sh or equivalent shipped witness in the audited Harbor tree.",
            "readme_verified_claim_is_not_treated_as_per_task_witness": True,
        },
        "runtime_scope": {
            "dev_tasks_to_be_frozen_before_build": 12,
            "runtime_outcome_policy": "build/start/verifier smoke only; no Qwen reward, training, blind selection, or optimization",
        },
        "generated_at_utc": now,
    }

    dev_records = []
    for index, record in enumerate(records[:12]):
        dev_records.append(
            {
                "freeze_index": index,
                "task_id": record["task_id"],
                "metadata_class": record["metadata_class"],
                "tree_sha256": record["tree_sha256"],
                "task_toml_sha256": record["task_toml_sha256"],
                "instruction_sha256": record["instruction_sha256"],
                "dockerfile_sha256": record["dockerfile_sha256"],
                "test_sh_sha256": record["test_sh_sha256"],
                "verifier_files": record["verifier_files"],
                "witness_available_at_freeze": record["witness_available"],
                "role": "DEV_ONLY_PERMANENT_EXCLUSION",
            }
        )
    freeze = {
        "schema_version": "termigen_dev_freeze_v2",
        "status": "FROZEN_PRE_RUNTIME",
        "source_commit": COMMIT,
        "source_path": SOURCE,
        "inventory_sha256": inventory_hash,
        "selection_rule": "first 12 metadata-complete task records in deterministic inventory order; no reward screening",
        "permanent_exclusion": "Every listed task is DEV-only and excluded from all future Formal v2.1 training and primary evaluation pools.",
        "task_count": len(dev_records),
        "tasks": dev_records,
        "outcomes": {
            "builds_started": False,
            "verifier_runs_started": False,
            "reward_screening_started": False,
            "training_started": False,
            "evaluation_started": False,
        },
        "frozen_at_utc": now,
    }

    dump(args.output_dir / "termigen_source_stage_manifest_v2.json", stage)
    dump(args.output_dir / "termigen_source_contract_audit_v2.json", compact)
    dump(args.output_dir / "termigen_dev_freeze.json", freeze)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
