#!/usr/bin/env python3
"""Freeze one new paired R3 BASE/SFT N20 endpoint grid before model calls."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OLD_MANIFEST = ROOT / "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/manifests/task03_eval_manifest.json"
TRAIN_MANIFEST = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/data/training_manifest.json")
OUTPUT = ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/paired_n20_endpoint_manifest.json"
RUNTIME_ROOT = ROOT / "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/runtime"
EXPECTED_OLD_MANIFEST_SHA256 = "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864"
EXPECTED_MAIN = "ff0b7d9c29677f00e2ee6d634c2b17c5460ed285"
KNOWN_NON_JSON_EVIDENCE = {
    "formal_v23_weekly_task03_grpo_length_20260928_build02/manifests/task03_rollout_seed_map.json": {
        "bytes": 160113,
        "sha256": "e412c82470439e2bb94ee05aad67d121d6a4d3629913fffa4576ffe8ad13dbe7",
    }
}


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect_eval_seeds(value, target: set[int]) -> None:
    if isinstance(value, dict):
        if "eval_seed" in value:
            try:
                target.add(int(value["eval_seed"]))
            except (TypeError, ValueError):
                raise RuntimeError("prior endpoint manifest contains a non-integer eval_seed")
        for child in value.values():
            collect_eval_seeds(child, target)
    elif isinstance(value, list):
        for child in value:
            collect_eval_seeds(child, target)


def scan_prior_eval_seeds(evidence_root: Path, *, known_non_json: dict[str, dict]) -> dict:
    """Scan nested JSON and JSONL evaluation records; pin any known damaged copy."""
    seeds: set[int] = set()
    invalid_json = []
    json_files = sorted(evidence_root.rglob("*.json"))
    jsonl_files = sorted(evidence_root.rglob("*.jsonl"))
    for path in json_files:
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"unsafe prior JSON evidence path: {path}")
        try:
            collect_eval_seeds(json.loads(path.read_text(encoding="utf-8")), seeds)
        except (UnicodeDecodeError, json.JSONDecodeError):
            relative = path.relative_to(evidence_root).as_posix()
            invalid_json.append(
                {
                    "path": relative,
                    "bytes": path.stat().st_size,
                    "sha256": sha_file(path),
                }
            )
    if invalid_json != [
        {"path": path, **known_non_json[path]} for path in sorted(known_non_json)
    ]:
        raise RuntimeError(f"unexpected unreadable prior JSON evidence: {invalid_json}")
    for path in jsonl_files:
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"unsafe prior JSONL evidence path: {path}")
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line:
                continue
            try:
                collect_eval_seeds(json.loads(line), seeds)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise RuntimeError(f"invalid prior JSONL evidence at {path}:{line_number}") from exc
    return {
        "json_files_scanned": len(json_files),
        "jsonl_files_scanned": len(jsonl_files),
        "prior_unique_eval_seeds": len(seeds),
        "unparseable_json_files": invalid_json,
        "known_non_json_allowlist_sha256": hashlib.sha256(
            json.dumps(known_non_json, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest(),
        "seeds": seeds,
    }


def main() -> None:
    if OUTPUT.exists() or OUTPUT.is_symlink():
        raise FileExistsError(f"paired R3 endpoint manifest already exists: {OUTPUT}")
    if sha_file(OLD_MANIFEST) != EXPECTED_OLD_MANIFEST_SHA256:
        raise RuntimeError("frozen N20 endpoint template manifest SHA256 mismatch")
    source = json.loads(OLD_MANIFEST.read_text(encoding="utf-8"))
    training_manifest = json.loads(TRAIN_MANIFEST.read_text(encoding="utf-8"))
    if training_manifest.get("status") != "R3_SELECTED19_TRAINING_DATA_FROZEN":
        raise RuntimeError("R3 selected-19 training manifest is not frozen")
    main_commit = subprocess.run(
        ["git", "rev-parse", "origin/main"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    execution_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    if main_commit != EXPECTED_MAIN:
        raise RuntimeError(f"R3 GitHub main base changed: expected {EXPECTED_MAIN}, got {main_commit}")

    prior_scan = scan_prior_eval_seeds(
        ROOT / "docs/evidence",
        known_non_json=KNOWN_NON_JSON_EVIDENCE,
    )
    prior_seeds = prior_scan.pop("seeds")
    entries = source.get("entries")
    if not isinstance(entries, list) or len(entries) != 40:
        raise RuntimeError("frozen N20 endpoint source must contain exactly 40 keys")
    seen_pairs = set()
    task_by_order = {}
    slots_by_order = {}
    new_entries = []
    new_seeds = set()
    for old in entries:
        item = dict(old)
        order = int(item["n20_task_order"])
        slot = int(item["eval_slot"])
        if not 1 <= order <= 20 or slot not in (0, 1):
            raise RuntimeError("frozen N20 task/slot identity is outside the 20x2 grid")
        pair = (order, slot, item["task_id"])
        if pair in seen_pairs:
            raise RuntimeError("duplicate task/slot key in source evaluation manifest")
        seen_pairs.add(pair)
        if order in task_by_order and task_by_order[order] != item["task_id"]:
            raise RuntimeError("N20 task order maps to multiple task IDs")
        task_by_order[order] = item["task_id"]
        slots_by_order.setdefault(order, set()).add(slot)
        seed = 830000 + order * 10 + slot
        item["eval_seed"] = seed
        new_seeds.add(seed)
        new_entries.append(item)
    if len(seen_pairs) != 40 or set(slots_by_order) != set(range(1, 21)) or any(
        slots != {0, 1} for slots in slots_by_order.values()
    ):
        raise RuntimeError("new R3 endpoint grid is not exactly 20 tasks x two slots")
    if new_seeds & prior_seeds:
        raise RuntimeError(f"R3 endpoint seed mapping overlaps prior evaluation seeds: {sorted(new_seeds & prior_seeds)}")

    manifest = dict(source)
    manifest["schema_version"] = "r3_text_reconstructed_n20_paired_endpoint_v1"
    manifest["status"] = "FROZEN_BEFORE_FIRST_R3_MODEL_CALL"
    manifest["label"] = "R3_TEXT_RECONSTRUCTED_N20_IN_POOL_PAIRED_ENDPOINT"
    manifest["authoritative_main_commit"] = EXPECTED_MAIN
    manifest["r3_execution_commit"] = execution_commit
    manifest["source_task03_eval_manifest_sha256"] = EXPECTED_OLD_MANIFEST_SHA256
    manifest["r3_training_manifest_sha256"] = sha_file(TRAIN_MANIFEST)
    manifest["evaluation"] = dict(source["evaluation"])
    manifest["evaluation"]["scope"] = "R3_TEXT_RECONSTRUCTED_N20_IN_POOL_PAIRED_ENDPOINT"
    manifest["evaluation"]["seed_formula"] = "830000 + n20_task_order * 10 + eval_slot; n20_task_order is 1..20"
    manifest["evaluation"]["conditions_in_priority_order"] = [
        "R3_BASE_QWEN3_8B_ZERO_UPDATE",
        "R3_SFT_SEED17_FINAL_U15",
    ]
    manifest["evaluation"]["baseline_must_precede_any_training"] = True
    manifest["evaluation"]["seed17_train_order"] = ["R3_BASE", "R3_SFT"]
    manifest["evaluation"]["no_optimizer"] = True
    manifest["evaluation"]["no_critic"] = True
    manifest["evaluation"]["no_teacher"] = True
    manifest["entries"] = new_entries
    manifest["r3_source_bindings"] = {
        "training_manifest_sha256": sha_file(TRAIN_MANIFEST),
        "training_jsonl_sha256": training_manifest["training_jsonl_sha256"],
        "selected19_manifest_sha256": training_manifest["selected19_manifest_sha256"],
        "model_inventory_sha256": training_manifest["model_inventory_sha256"],
        "evaluator_wrapper_sha256": sha_file(ROOT / "scripts/r3_eval_endpoint.py"),
        "endpoint_manifest_builder_sha256": sha_file(Path(__file__).resolve()),
        "task03_core_evaluator_sha256": sha_file(RUNTIME_ROOT / "task03_eval.py"),
        "task03_n20_adapter_sha256": sha_file(RUNTIME_ROOT / "n20_termigen_adapter.py"),
        "task03_termigen_env_sha256": sha_file(RUNTIME_ROOT / "terminal_overlay/terminal_rlsd/termigen_env.py"),
        "task03_termigen_skyrl_env_sha256": sha_file(RUNTIME_ROOT / "terminal_overlay/terminal_rlsd/termigen_skyrl_env.py"),
        "generation_mode": training_manifest["generation_mode"],
    }
    manifest["prior_seed_scan"] = {
        **prior_scan,
        "new_seed_count": len(new_seeds),
        "overlap_count": 0,
    }
    manifest["r3_notes"] = [
        "Text-reconstructed input diagnostic; historical full prompt-token parity is not claimed.",
        "In-pool paired task identities; not a held-out generalization result.",
        "BASE is evaluated before SFT training on this new seed mapping; historical BASE results are not the causal paired control.",
        "No blind, Terminal-Bench, Batch3, or extra seed evaluation is included.",
    ]
    encoded = (json.dumps(manifest, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(OUTPUT, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    parent_fd = os.open(OUTPUT.parent, os.O_RDONLY)
    try:
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)
    print(json.dumps({"status": manifest["status"], "sha256": sha_file(OUTPUT), "new_seeds": sorted(new_seeds), "keys": len(new_entries), "prior_unique_eval_seeds": len(prior_seeds), "seed_overlap": 0}, sort_keys=True))


if __name__ == "__main__":
    main()
