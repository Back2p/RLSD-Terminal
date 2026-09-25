#!/usr/bin/env python3
"""Remote source preflight and immutable input freeze for the N=36 pilot.

This script is model-free. It verifies the already-frozen B0/B1/B2 task and
DEV assets on the training host, applies the frozen instruction-only family
classifier to exposed DEV tasks, and writes the pilot train/DEV split manifests.
It never reads screening rewards for DEV selection and never starts a model.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import itertools
import json
from collections import Counter
from pathlib import Path
from typing import Any


FAMILIES = [
    "FILE_OPERATIONS",
    "LOG_MANAGEMENT",
    "DATA_PROCESSING",
    "TEXT_PROCESSING",
    "SCRIPTING_AUTOMATION",
    "ARCHIVE_COMPRESSION",
    "DATABASE_OPERATIONS",
    "SYSTEM_TOOLING_OTHER",
]
METHODS = ["GRPO", "PURE_RLSD", "HINDSIGHT", "HINDSIGHT_RLSD"]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_sha256(root: Path) -> str:
    """Match the H8/clean-pool task-tree SHA256 for training tasks."""
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def dev_tree_sha256(root: Path) -> str:
    """Match Phase-A tree_summary used when the exposed DEV10 was frozen."""
    entries: list[tuple[str, int, str, str]] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            raw = __import__("os").readlink(path).encode("utf-8")
            entries.append((relative, len(raw), hashlib.sha256(raw).hexdigest(), "symlink"))
        elif path.is_file():
            entries.append((relative, path.stat().st_size, sha256_file(path), "file"))
    digest = hashlib.sha256()
    for relative, size, file_hash, kind in entries:
        encoded = relative.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
        digest.update(size.to_bytes(8, "big"))
        digest.update(kind.encode("ascii"))
        digest.update(bytes.fromhex(file_hash))
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def metadata_expectations(source_record: dict[str, Any]) -> dict[str, str]:
    if isinstance(source_record.get("metadata_file_sha256"), dict):
        return {str(name): str(value) for name, value in source_record["metadata_file_sha256"].items()}
    names = {
        "instruction.md": source_record.get("instruction_sha256"),
        "task.json": source_record.get("task_json_sha256"),
        "task.toml": source_record.get("task_toml_sha256"),
    }
    return {name: str(value) for name, value in names.items() if value}


def metadata_path(root: Path, name: str) -> Path:
    candidates = {
        "instruction.md": [root / "instruction.md"],
        "task.json": [root / "task.json", root / "environment" / "task.json"],
        "task.toml": [root / "task.toml"],
    }.get(name, [root / name])
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"required frozen metadata missing: {root}/{name}")


def load_maps(paths: list[Path], label: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for path in paths:
        payload = read_json(path)
        rows = payload.get("records")
        if not isinstance(rows, list):
            raise ValueError(f"{label} manifest has no records list: {path}")
        for row in rows:
            task_id = str(row.get("task_id", ""))
            if not task_id or task_id in result:
                raise ValueError(f"empty or duplicate {label} task_id: {task_id!r}")
            result[task_id] = row
    return result


def expected_source_path(row: dict[str, Any]) -> str:
    value = row.get("resolved_canonical_source_path") or row.get("canonical_source_path")
    if not value:
        raise ValueError(f"source manifest lacks canonical path for {row.get('task_id')}")
    return str(value)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train-draft", type=Path, required=True)
    parser.add_argument("--dev-input", type=Path, required=True)
    parser.add_argument("--source-manifest", type=Path, action="append", required=True)
    parser.add_argument("--type-manifest", type=Path, action="append", required=True)
    parser.add_argument("--model-identity", type=Path, required=True)
    parser.add_argument("--classifier", type=Path, required=True)
    parser.add_argument("--blind-manifest", type=Path, action="append", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    draft = read_json(args.train_draft)
    dev_input = read_json(args.dev_input)
    model_identity = read_json(args.model_identity)
    if draft.get("status") != "DRAFT_PENDING_REMOTE_SOURCE_PREFLIGHT" or len(draft.get("tasks", [])) != 36:
        raise ValueError("pilot train draft must be the untouched 36-task pending-preflight draft")
    if dev_input.get("pilot_train_manifest_sha256") != draft.get("canonical_manifest_sha256"):
        raise ValueError("DEV preflight input is not bound to this exact train draft")
    if len(dev_input.get("tasks", [])) != 10:
        raise ValueError("expected the frozen exposed DEV10 manifest")

    source_by_id = load_maps(args.source_manifest, "source-resolution")
    type_by_id = load_maps(args.type_manifest, "family")
    train_ids = [str(row["task_id"]) for row in draft["tasks"]]
    if len(set(train_ids)) != 36:
        raise ValueError("pilot training task IDs are not unique")

    train_records: list[dict[str, Any]] = []
    for row in draft["tasks"]:
        task_id = str(row["task_id"])
        source = source_by_id.get(task_id)
        typed = type_by_id.get(task_id)
        if source is None or typed is None:
            raise ValueError(f"missing frozen source/type record for {task_id}")
        source_path = expected_source_path(source)
        if source_path != str(row["source_path"]):
            raise ValueError(f"canonical source path mismatch for {task_id}")
        if str(typed.get("primary_family")) != str(row["primary_family"]):
            raise ValueError(f"frozen family mismatch for {task_id}")
        if source.get("task_tree_sha256") != row.get("task_tree_sha256"):
            raise ValueError(f"frozen tree hash mismatch in provenance for {task_id}")
        source_root = Path(source_path)
        if not source_root.is_dir():
            raise FileNotFoundError(f"canonical task source unavailable: {source_root}")
        actual_tree = tree_sha256(source_root)
        if actual_tree != row["task_tree_sha256"]:
            raise ValueError(f"canonical task tree SHA256 mismatch for {task_id}")

        expected_metadata = metadata_expectations(source)
        actual_metadata: dict[str, str] = {}
        for name, expected in expected_metadata.items():
            actual = sha256_file(metadata_path(source_root, name))
            if actual != expected:
                raise ValueError(f"frozen {name} SHA256 mismatch for {task_id}")
            actual_metadata[name] = actual
        for required_name in ("instruction.md", "task.json", "task.toml"):
            metadata_path(source_root, required_name)

        sif_path = Path(str(row["sif_path"]))
        if not sif_path.is_file():
            raise FileNotFoundError(f"frozen SIF unavailable for {task_id}: {sif_path}")
        sif_bytes = sif_path.stat().st_size
        sif_sha = sha256_file(sif_path)
        if sif_bytes != int(row["sif_bytes"]) or sif_sha != row["sif_sha256"]:
            raise ValueError(f"frozen SIF identity mismatch for {task_id}")

        train_records.append(
            {
                **row,
                "source_path": source_path,
                "instruction_sha256": actual_metadata.get("instruction.md") or sha256_file(metadata_path(source_root, "instruction.md")),
                "task_json_sha256": actual_metadata.get("task.json") or sha256_file(metadata_path(source_root, "task.json")),
                "task_toml_sha256": actual_metadata.get("task.toml") or sha256_file(metadata_path(source_root, "task.toml")),
                "metadata_file_sha256": actual_metadata,
                "recomputed_task_tree_sha256": actual_tree,
                "task_tree_sha256_match": True,
                "recomputed_sif_sha256": sif_sha,
                "sif_sha256_match": True,
            }
        )

    family_counter = Counter(str(row["primary_family"]) for row in train_records)
    counts = {family: int(family_counter.get(family, 0)) for family in FAMILIES}
    if sum(counts.values()) != 36 or counts != draft.get("family_counts"):
        raise ValueError(f"pilot frozen family counts disagree: {counts}")
    if any(row["successes"] not in range(2, 7) for row in train_records):
        raise ValueError("pilot pool contains a task outside CORE_MIXED 2..6/8")

    dev_payload = read_json(args.dev_input)
    spec = importlib.util.spec_from_file_location("formal_v23_task_family_classifier", args.classifier)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load frozen instruction-only family classifier")
    classifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(classifier)
    if classifier.RULE_VERSION != "formal_v23_primary_family_rules_v2_instruction_only":
        raise ValueError("unexpected task-family classifier version")

    dev_records: list[dict[str, Any]] = []
    dev_ids: list[str] = []
    for row in dev_payload["tasks"]:
        task_id = str(row["task_id"])
        if task_id in dev_ids:
            raise ValueError(f"duplicate DEV task {task_id}")
        dev_ids.append(task_id)
        source_root = Path(str(row["source_path"]))
        if not source_root.is_dir():
            raise FileNotFoundError(f"exposed DEV source unavailable: {source_root}")
        actual_tree = dev_tree_sha256(source_root)
        if actual_tree != row["source_tree_sha256"]:
            raise ValueError(f"exposed DEV tree SHA256 mismatch for {task_id}")
        instruction_path = metadata_path(source_root, "instruction.md")
        instruction_bytes = instruction_path.read_bytes()
        instruction = instruction_bytes.decode("utf-8", errors="strict")
        family, features = classifier.classify(instruction)
        sif = row["sif"]
        sif_path = Path(str(sif["path"]))
        if not sif_path.is_file():
            raise FileNotFoundError(f"exposed DEV SIF unavailable for {task_id}")
        actual_sif_sha = sha256_file(sif_path)
        if actual_sif_sha != sif["sha256"] or sif_path.stat().st_size != int(sif["bytes"]):
            raise ValueError(f"exposed DEV SIF identity mismatch for {task_id}")
        dev_records.append(
            {
                **row,
                "primary_family": family,
                "matched_features": features,
                "instruction_sha256": hashlib.sha256(instruction_bytes).hexdigest(),
                "recomputed_source_tree_sha256": actual_tree,
                "source_tree_sha256_match": True,
                "recomputed_sif_sha256": actual_sif_sha,
                "sif_sha256_match": True,
            }
        )

    if len(dev_records) != 10:
        raise ValueError("DEV candidate set must contain exactly ten tasks")
    choices = []
    for combo in itertools.combinations(dev_records, 4):
        unique_families = len({str(row["primary_family"]) for row in combo})
        indices = tuple(int(row["task_index"]) for row in combo)
        choices.append((-unique_families, indices, combo))
    _, _, selected = min(choices, key=lambda item: (item[0], item[1]))
    selected_ids = {str(row["task_id"]) for row in selected}
    dev4 = sorted(selected, key=lambda row: int(row["task_index"]))
    dev6 = sorted(
        [row for row in dev_records if str(row["task_id"]) not in selected_ids],
        key=lambda row: int(row["task_index"]),
    )

    blind_ids: set[str] = set()
    for path in args.blind_manifest:
        payload = read_json(path)
        for row in payload.get("records", []):
            blind_ids.add(str(row["task_id"]))
    if set(train_ids) & set(dev_ids) or set(train_ids) & blind_ids or set(dev_ids) & blind_ids:
        raise ValueError("pilot train/DEV/blind task sets overlap")

    identity_path = str(model_identity["path"])
    model_root = Path(identity_path)
    if not model_root.is_dir():
        raise FileNotFoundError(f"frozen Qwen3-8B model path unavailable: {model_root}")
    model_checks: dict[str, dict[str, Any]] = {}
    simple_files = {
        "config.json": model_identity["config_sha256"],
        "generation_config.json": model_identity["generation_config_sha256"],
        "tokenizer_config.json": model_identity["tokenizer_config_sha256"],
        "tokenizer.json": model_identity["tokenizer_json_sha256"],
        "model.safetensors.index.json": model_identity["safetensors_index_sha256"],
    }
    simple_files.update({name: item["sha256"] for name, item in model_identity["weight_shards"].items()})
    for name, expected in simple_files.items():
        path = model_root / name
        if not path.is_file():
            raise FileNotFoundError(f"frozen model file unavailable: {path}")
        actual = sha256_file(path)
        size = path.stat().st_size
        expected_size = model_identity.get("weight_shards", {}).get(name, {}).get("bytes")
        if actual != expected or (expected_size is not None and size != int(expected_size)):
            raise ValueError(f"frozen Qwen3-8B file identity mismatch: {name}")
        model_checks[name] = {"bytes": size, "sha256": actual, "match": True}

    source_provenance = {
        "train_draft_sha256": sha256_file(args.train_draft),
        "dev10_input_sha256": sha256_file(args.dev_input),
        "classifier_sha256": sha256_file(args.classifier),
        "model_identity_sha256": sha256_file(args.model_identity),
        "source_manifest_sha256s": {str(path.name): sha256_file(path) for path in args.source_manifest},
        "type_manifest_sha256s": {str(path.name): sha256_file(path) for path in args.type_manifest},
        "blind_manifest_sha256s": {str(path.name): sha256_file(path) for path in args.blind_manifest},
    }
    train_manifest = {
        **draft,
        "schema_version": "formal_v23_monday_n36_pilot_train_manifest_v1",
        "status": "MONDAY_N36_PILOT_TRAIN_FREEZE_SOURCE_PREFLIGHT_PASS",
        "preflight": {
            "sif_hashes_verified": True,
            "source_tree_hashes_verified": True,
            "metadata_hashes_verified": True,
            "qwen3_8b_identity_verified": True,
            "blind_dev_disjoint_verified": True,
            "all_counters_zero": True,
            "model_calls": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "blind_evaluation_trajectories": 0,
            "formal_evaluation_trajectories": 0,
        },
        "source_provenance": source_provenance,
        "tasks": train_records,
        "family_counts": counts,
    }
    train_manifest["canonical_manifest_sha256"] = canonical_sha(train_manifest)

    dev4_manifest = {
        "schema_version": "formal_v23_monday_dev4_method_gate_manifest_v1",
        "status": "MONDAY_DEV4_DEV6_SPLIT_FROZEN_SOURCE_PREFLIGHT_PASS",
        "selection_rule": "choose 4 of exposed DEV10 maximizing unique instruction-only primary families; tie-break lexicographically by ascending task_index; freeze other 6 as Monday pilot evaluation",
        "classifier_version": classifier.RULE_VERSION,
        "classifier_sha256": sha256_file(args.classifier),
        "source_dev10_sha256": dev_input.get("source_dev_manifest_sha256"),
        "pilot_train_manifest_sha256": train_manifest["canonical_manifest_sha256"],
        "method_gate": {
            "tasks": 4,
            "rollouts_per_task": 4,
            "optimizer_updates_per_trainable_method": 1,
            "horizon": 8,
        },
        "evaluation": {"task_count": 6, "seeds": [311, 313], "trajectories_per_checkpoint": 12, "total_trajectories": 60},
        "dev4": dev4,
        "dev6_eval": dev6,
        "family_counts_dev10": dict(sorted(Counter(row["primary_family"] for row in dev_records).items())),
        "family_counts_dev4": dict(sorted(Counter(row["primary_family"] for row in dev4).items())),
        "family_counts_dev6": dict(sorted(Counter(row["primary_family"] for row in dev6).items())),
        "split_overlap": {
            "train_dev4": 0,
            "train_dev6": 0,
            "dev4_dev6": 0,
            "blind_train": 0,
            "blind_dev10": 0,
        },
        "counters": {
            "model_calls": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "blind_evaluation_trajectories": 0,
            "formal_evaluation_trajectories": 0,
        },
    }
    dev4_manifest["canonical_split_sha256"] = canonical_sha(dev4_manifest)

    method_manifest = {
        "schema_version": "formal_v23_monday_n36_method_specs_v1",
        "status": "SPEC_FROZEN_IMPLEMENTATION_GATE_PENDING",
        "pilot_label": "PRELIMINARY SINGLE-SEED DEADLINE PILOT",
        "conditions": {
            "GRPO": {"hindsight_critic": False, "rlsd_teacher": False, "credit_level": "trajectory"},
            "PURE_RLSD": {"hindsight_critic": False, "rlsd_teacher": True, "turn_redistribution": False, "teacher_target": "exact sampled response token IDs", "lambda": 0.5, "token_clip": 0.2},
            "HINDSIGHT": {"hindsight_critic": True, "rlsd_teacher": False, "beta": 0.5, "turn_clip": 1.0, "eps": 1e-6},
            "HINDSIGHT_RLSD": {"hindsight_critic": True, "rlsd_teacher": True, "sign_source": "A_turn", "beta": 0.5, "turn_clip": 1.0, "lambda": 0.5, "token_clip": 0.2, "eps": 1e-6},
        },
        "run_order": METHODS,
        "seed": 17,
        "status_gate": "Do not start pilot optimizer update #1 unless each one-update DEV arm records the required independent diagnostics.",
        "counters": {"optimizer_updates": 0, "model_calls": 0, "critic_calls": 0, "teacher_forwards": 0},
    }
    method_manifest["canonical_method_spec_sha256"] = canonical_sha(method_manifest)

    report = {
        "schema_version": "formal_v23_monday_n36_remote_preflight_report_v1",
        "status": "MONDAY_N36_REMOTE_ASSET_PREFLIGHT_PASS",
        "host": __import__("socket").gethostname(),
        "train_tasks_verified": len(train_records),
        "dev10_tasks_verified": len(dev_records),
        "dev4_task_ids": [row["task_id"] for row in dev4],
        "dev6_task_ids": [row["task_id"] for row in dev6],
        "train_family_counts": counts,
        "dev10_family_counts": dev4_manifest["family_counts_dev10"],
        "dev4_family_counts": dev4_manifest["family_counts_dev4"],
        "dev6_family_counts": dev4_manifest["family_counts_dev6"],
        "qwen_files_verified": model_checks,
        "qwen3_8b_bytes_verified": sum(item["bytes"] for item in model_checks.values()),
        "source_provenance": source_provenance,
        "counters": {
            "model_calls": 0,
            "target_model_reward_rollouts": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "blind_evaluation_trajectories": 0,
            "formal_evaluation_trajectories": 0,
        },
    }
    write_json(args.output_dir / "monday_n36_pilot_train_manifest.json", train_manifest)
    write_json(args.output_dir / "monday_dev4_dev6_split.json", dev4_manifest)
    write_json(args.output_dir / "monday_method_spec_manifest.json", method_manifest)
    write_json(args.output_dir / "remote_source_preflight_report.json", report)
    print(json.dumps({"status": report["status"], "train": len(train_records), "dev10": len(dev_records), "dev4": report["dev4_task_ids"], "dev6": report["dev6_task_ids"], "qwen_files": len(model_checks), "bytes": report["qwen3_8b_bytes_verified"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
