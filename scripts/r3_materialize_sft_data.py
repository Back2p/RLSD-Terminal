#!/usr/bin/env python3
"""Materialize the frozen R3 selected-19 SFT pack from allowlisted source fields."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from terminal_rlsd.provenance import TrajectoryProvenance  # noqa: E402
from terminal_rlsd.r3_sft import (  # noqa: E402
    CandidateIdentity,
    GENERATION_MODE,
    build_projected_sft_examples,
    canonical_sha,
)
import r3_train_sft  # noqa: E402


N20_ROOT = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/"
    "training/seed17_n20_controlled_20260927"
)
PARQUET = N20_ROOT / "data/train20_seed17.parquet"
N20_MANIFEST = N20_ROOT / "manifests/n20_execution_manifest.json"
DATA_DIR = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/data")
SELECTED_MANIFEST = PROJECT_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/selected19.json"
MODEL_INVENTORY = r3_train_sft.MODEL_INVENTORY
SOURCE_LEDGER = PROJECT_ROOT / (
    "docs/evidence/r3_text_reconstructed_20261002/source/"
    "02_R3_SFT_候选选择账本与上下文预检_20261002.md"
)
MODEL_ROOT = r3_train_sft.MODEL_DIR
EXPECTED_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
EXPECTED_N20_MANIFEST_SHA256 = "c5d9770377fd320c9771a415905ae19ed49820a8f8b6d3f07c1c1d37df5bf3c4"
EXPECTED_N20_SOURCE_MANIFEST_SHA256 = "6ee7adfd02f1a1342d1ce14cab406a3dae7491e2ac861c5123b5df1addf19fea"
EXPECTED_N20_CANONICAL_SHA256 = "0124b2a6b58fd874c5e053bd7f45daee86ce999145f4e2ce51904a2c1ae9e53f"
EXPECTED_CANDIDATE_LEDGER_SHA256 = "246d218ace0ffe7703dd3c3576e70a00d12d9b10ffe3ebd395fd71b258fc5d10"
PROVENANCE = {
    "GRPO": {
        "path": N20_ROOT / "runs/seed17/grpo_n20_report_first_attempt02_20260927/metrics/provenance.jsonl",
        "sha256": "34bc8364b904854090cc8e18e6679cb30ec88eb79d92d67a686ac2f71466c1f6",
    },
    "HINDSIGHT": {
        "path": N20_ROOT / "runs/seed17/hindsight/metrics/provenance.jsonl",
        "sha256": "1264aa6c781da229dd71ded3a1f9689e17666cdc76ec089eeb0371ea3c42da1f",
    },
    "PURE_RLSD": {
        "path": N20_ROOT / "runs/seed17/pure_rlsd/metrics/provenance.jsonl",
        "sha256": "717bf337ae20127362dcabec9e8be9b03392009402208807fe11146578954a10",
    },
    "HINDSIGHT_RLSD": {
        "path": N20_ROOT / "runs/seed17/hindsight_rlsd_n20_report_first_attempt05_20260928/metrics/provenance.jsonl",
        "sha256": "4f20c34e3429b516e9b7ad6f35ab97e86243dea0e2b35782e470e79fe3145f36",
    },
}
PROVENANCE_CONDITION_BY_ARM = {
    "GRPO": "grpo",
    "HINDSIGHT": "hindsight",
    "PURE_RLSD": "pure_rlsd",
    "HINDSIGHT_RLSD": "hierarchical",
}


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_frozen_n20_manifest_identity(n20_manifest: dict) -> None:
    """Validate the nested source-manifest hashes bound by the execution manifest."""

    if n20_manifest.get("frozen_n20_manifest_sha256") != EXPECTED_N20_SOURCE_MANIFEST_SHA256:
        raise RuntimeError("frozen N20 source-manifest file SHA256 mismatch")
    if n20_manifest.get("frozen_n20_manifest_canonical_sha256") != EXPECTED_N20_CANONICAL_SHA256:
        raise RuntimeError("frozen N20 source-manifest canonical SHA256 mismatch")


def iter_trajectory_records(source_record: dict):
    """Yield full trajectory provenance from a frozen JSONL source row.

    N20 provenance files contain task-level sidecars and per-update records
    whose full rollout provenance is nested under ``trajectories``.  A row
    with only task identity is not itself a rollout; silently indexing it as
    ``('', '')`` would both lose the nested records and create false
    duplicates.  Flat trajectory rows remain supported for compatibility.
    """

    if not isinstance(source_record, dict):
        raise TypeError("provenance source row must be a JSON object")
    nested = source_record.get("trajectories")
    has_flat_identity = bool(source_record.get("task_id") and source_record.get("rollout_id"))
    if nested is not None:
        if has_flat_identity:
            raise RuntimeError("provenance row ambiguously contains both flat and nested trajectories")
        if not isinstance(nested, list):
            raise TypeError("nested provenance trajectories must be a list")
        for trajectory in nested:
            if not isinstance(trajectory, dict):
                raise TypeError("nested trajectory provenance must be a JSON object")
            if not trajectory.get("task_id") or not trajectory.get("rollout_id"):
                raise RuntimeError("nested trajectory provenance is missing task_id or rollout_id")
            yield trajectory
        return
    if has_flat_identity:
        yield source_record


def write_new(path: Path, content: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())


def sync_dir(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def main() -> None:
    runtime = r3_train_sft.runtime_identity()
    if DATA_DIR.exists() or DATA_DIR.is_symlink():
        raise FileExistsError(f"R3 data output already exists; refusing overwrite: {DATA_DIR}")
    if sha_file(PARQUET) != EXPECTED_PARQUET_SHA256:
        raise RuntimeError("frozen N20 train Parquet SHA256 mismatch")
    if sha_file(N20_MANIFEST) != EXPECTED_N20_MANIFEST_SHA256:
        raise RuntimeError("frozen N20 execution manifest file SHA256 mismatch")
    n20_manifest = json.loads(N20_MANIFEST.read_text(encoding="utf-8"))
    validate_frozen_n20_manifest_identity(n20_manifest)
    selected = json.loads(SELECTED_MANIFEST.read_text(encoding="utf-8"))
    if selected.get("status") != "FROZEN_SELECTED19_BEFORE_R3_MATERIALIZATION":
        raise RuntimeError("selected-19 identity manifest is not frozen")
    if sha_file(SOURCE_LEDGER) != EXPECTED_CANDIDATE_LEDGER_SHA256:
        raise RuntimeError("byte-identical candidate source ledger copy has changed")
    if selected.get("candidate_source_ledger_sha256") != EXPECTED_CANDIDATE_LEDGER_SHA256:
        raise RuntimeError("selected-19 manifest does not bind the candidate source ledger")
    if sha_file(MODEL_INVENTORY) != selected.get("model_inventory_sha256"):
        raise RuntimeError("frozen Qwen3-8B model inventory SHA256 mismatch")

    provenance_by_identity: dict[tuple[str, str], tuple[str, dict]] = {}
    observed_provenance_hashes = {}
    for arm, item in PROVENANCE.items():
        path = item["path"]
        observed = sha_file(path)
        if observed != item["sha256"]:
            raise RuntimeError(f"frozen {arm} provenance SHA256 mismatch")
        observed_provenance_hashes[arm] = observed
        source_trajectory_count = 0
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line:
                continue
            record = json.loads(line)
            for trajectory in iter_trajectory_records(record):
                key = (str(trajectory["task_id"]), str(trajectory["rollout_id"]))
                if key in provenance_by_identity:
                    raise RuntimeError(f"duplicate provenance identity across source arms: {key}")
                provenance_by_identity[key] = (arm, trajectory)
                source_trajectory_count += 1
        if source_trajectory_count != 80:
            raise RuntimeError(
                f"frozen {arm} source must contain 80 full trajectory records; "
                f"observed {source_trajectory_count}"
            )

    chosen = selected.get("entries")
    if not isinstance(chosen, list) or len(chosen) != 19:
        raise RuntimeError("selected-19 manifest must contain exactly 19 ordered candidates")
    identities = []
    candidates = []
    for item in chosen:
        identity = CandidateIdentity(
            task_id=item["task_id"],
            rollout_id=item["rollout_id"],
            schedule_update=item["update"],
            sample_index=item["sample_index"],
        )
        identities.append(identity)
        matched = provenance_by_identity.get((identity.task_id, identity.rollout_id))
        if matched is None:
            raise RuntimeError("selected rollout missing from the four frozen provenance sources")
        observed_arm, record = matched
        if observed_arm != item["source_arm"]:
            raise RuntimeError("selected candidate source arm differs from provenance file")
        provenance = TrajectoryProvenance.from_dict(record)
        if provenance.condition != PROVENANCE_CONDITION_BY_ARM[observed_arm]:
            raise RuntimeError("selected candidate source arm differs from provenance condition")
        if provenance.metadata.get("schedule_update") != identity.schedule_update:
            raise RuntimeError("selected schedule_update differs from frozen provenance")
        if provenance.metadata.get("sample_index") != identity.sample_index:
            raise RuntimeError("selected sample_index differs from frozen provenance")
        candidates.append(
            {
                "task_id": identity.task_id,
                "rollout_id": identity.rollout_id,
                "schedule_update": identity.schedule_update,
                "sample_index": identity.sample_index,
                "task_instruction": "",
                "prompt": [],
                "provenance": record,
            }
        )

    if len(set(identity.task_id for identity in identities)) != 19:
        raise RuntimeError("frozen selected-19 set contains duplicate task identities")
    expected_mix: dict[str, int] = {}
    for item in chosen:
        expected_mix[item["source_arm"]] = expected_mix.get(item["source_arm"], 0) + 1
    if expected_mix != selected.get("source_mix"):
        raise RuntimeError("selected source-arm mix differs from the frozen manifest")

    import pyarrow.parquet as pq

    table = pq.read_table(PARQUET, columns=["prompt", "extra_info.task_id", "extra_info.task_instruction"])
    task_rows = {}
    for row in table.to_pylist():
        task_id = str(row.get("task_id", row.get("extra_info.task_id", "")))
        instruction = row.get("task_instruction", row.get("extra_info.task_instruction"))
        if not task_id or task_id in task_rows:
            raise RuntimeError("projected N20 Parquet task identity missing or duplicated")
        task_rows[task_id] = {"task_id": task_id, "task_instruction": instruction, "prompt": row["prompt"]}
    if len(task_rows) != 20:
        raise RuntimeError("projected N20 Parquet must contain exactly 20 task rows")
    n20_order = {task_id: index for index, task_id in enumerate(n20_manifest["n20_task_ids"], start=1)}
    if set(n20_order) != set(task_rows):
        raise RuntimeError("N20 execution manifest task order differs from projected Parquet identities")
    for manifest_item, identity, candidate in zip(chosen, identities, candidates):
        if n20_order.get(identity.task_id) != manifest_item["n20_order"]:
            raise RuntimeError("selected candidate N20 task order differs from frozen execution manifest")
        task = task_rows.get(identity.task_id)
        if task is None:
            raise RuntimeError("selected task missing from projected N20 Parquet")
        candidate["task_instruction"] = task["task_instruction"]
        candidate["prompt"] = task["prompt"]

    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(
        str(MODEL_ROOT), local_files_only=True, trust_remote_code=False, use_fast=True
    )
    examples = build_projected_sft_examples(
        tokenizer,
        candidates,
        identities,
        max_context_tokens=36608,
    )
    training_rows = []
    for identity, example in zip(identities, examples):
        training_rows.append(
            {
                "identity": {
                    "task_id": identity.task_id,
                    "rollout_id": identity.rollout_id,
                    "schedule_update": identity.schedule_update,
                    "sample_index": identity.sample_index,
                },
                "input_ids": example["input_ids"],
                "attention_mask": example["attention_mask"],
                "labels": example["labels"],
                "action_token_count": example["action_token_count"],
            }
        )
    action_count = sum(row["action_token_count"] for row in training_rows)
    if action_count != 16029:
        raise RuntimeError(f"selected-19 action-label token count changed: {action_count}")
    presentation_count = action_count * int(r3_train_sft.TRAINING_CONFIG["epochs"])
    if presentation_count != 48087:
        raise RuntimeError("frozen R3 training exposure does not equal 48,087 action labels")

    output_rows = b"".join(
        (json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")
        for row in training_rows
    )
    config = dict(r3_train_sft.TRAINING_CONFIG)
    execution_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    manifest = {
        "schema_version": 1,
        "status": "R3_SELECTED19_TRAINING_DATA_FROZEN",
        "repository": "Back2p/RLSD-Terminal",
        "base_commit": "ff0b7d9c29677f00e2ee6d634c2b17c5460ed285",
        "r3_execution_commit": execution_commit,
        "scope": "R3_TEXT_RECONSTRUCTED_N20_IN_POOL_SUPERVISION_DIAGNOSTIC",
        "input_semantics": "current frozen text prompt + original response token IDs; historical full prompt-token parity not proven",
        "generation_mode": GENERATION_MODE,
        "training_config": config,
        "storage_estimate": r3_train_sft.storage_estimate(json.loads(MODEL_INVENTORY.read_text(encoding="utf-8"))),
        "runtime_identity": runtime,
        "selected19_manifest_sha256": sha_file(SELECTED_MANIFEST),
        "candidate_source_ledger_sha256": EXPECTED_CANDIDATE_LEDGER_SHA256,
        "training_parquet_sha256": EXPECTED_PARQUET_SHA256,
        "n20_execution_manifest_sha256": EXPECTED_N20_MANIFEST_SHA256,
        "n20_execution_manifest_canonical_sha256": EXPECTED_N20_CANONICAL_SHA256,
        "model_inventory_sha256": sha_file(MODEL_INVENTORY),
        "execution_source_sha256": {
            "materializer": sha_file(Path(__file__).resolve()),
            "trainer": sha_file(PROJECT_ROOT / "scripts/r3_train_sft.py"),
            "serializer": sha_file(PROJECT_ROOT / "src/terminal_rlsd/r3_sft.py"),
            "provenance_validator": sha_file(PROJECT_ROOT / "src/terminal_rlsd/provenance.py"),
        },
        "model_config_sha256": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
        "tokenizer_files_sha256": {
            "tokenizer.json": "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4",
            "tokenizer_config.json": "d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101",
        },
        "provenance_source_sha256": observed_provenance_hashes,
        "source_mix": expected_mix,
        "task_count": 19,
        "selected_candidates": [
            {
                "n20_order": item["n20_order"],
                "task_id": item["task_id"],
                "source_arm": item["source_arm"],
                "update": item["update"],
                "sample_index": item["sample_index"],
                "rollout_id": item["rollout_id"],
                "turns": item["turns"],
            }
            for item in chosen
        ],
        "ordered_identity_canonical_sha256": canonical_sha([row["identity"] for row in training_rows]),
        "training_jsonl_sha256": hashlib.sha256(output_rows).hexdigest(),
        "action_label_tokens_per_epoch": action_count,
        "action_label_token_presentations": presentation_count,
        "no_packing": True,
        "no_truncation": True,
        "no_duplicate_padding_examples": True,
        "per_epoch_batch_count": 5,
        "updates_per_epoch": 5,
        "target_optimizer_updates": 15,
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    manifest_bytes = (json.dumps(manifest, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

    DATA_DIR.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".r3_data_staging_", dir=DATA_DIR.parent))
    try:
        write_new(staging / "selected19_sft.jsonl", output_rows)
        write_new(staging / "training_manifest.json", manifest_bytes)
        sync_dir(staging)
        os.rename(staging, DATA_DIR)
        sync_dir(DATA_DIR.parent)
    except BaseException:
        # Preserve any staging evidence on errors; never delete user data.
        raise
    print(
        json.dumps(
            {
                "status": "R3_SELECTED19_SFT_DATA_MATERIALIZED",
                "training_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                "training_jsonl_sha256": hashlib.sha256(output_rows).hexdigest(),
                "examples": 19,
                "action_label_tokens_per_epoch": action_count,
                "action_label_token_presentations": presentation_count,
                "model_loads": 0,
                "model_forward_calls": 0,
                "generation_requests": 0,
                "optimizer_updates": 0,
                "critic_calls": 0,
                "teacher_forwards": 0,
                "endpoint_trajectories": 0,
                "data_directory": str(DATA_DIR),
            },
            sort_keys=True,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
