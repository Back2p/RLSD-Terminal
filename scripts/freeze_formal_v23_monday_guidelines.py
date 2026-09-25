#!/usr/bin/env python3
"""Freeze Protocol-134 teacher guidelines for the Monday N=36 pilot.

This utility is deliberately model-free. It derives each guideline only from
the exact frozen ``solution/solve.sh`` bytes, binds the row to successful
reference-solution/verifier evidence for the same source identity, and writes
an immutable, canonically hashed manifest.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
from typing import Any


SCHEMA = "formal_v23_monday_teacher_guideline_manifest_v1"
STATUS = "MONDAY_TEACHER_GUIDELINES_40_OF_40_FROZEN_BEFORE_MODEL_CALL"
EXPECTED_POLICY_COMMIT = "66ac5151ebbc183f0b085c394eee4a146410f169"
EXPECTED_TRAIN_COUNT = 36
EXPECTED_DEV4_COUNT = 4
COUNTER_FIELDS = (
    "model_calls",
    "target_model_reward_rollouts",
    "optimizer_updates",
    "critic_calls",
    "teacher_forwards",
    "formal_evaluation_trajectories",
)


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return sha256_bytes(encoded)


def clean_tree_sha256(root: Path) -> str:
    """Match formal_v23_clean_pool_qualification.tree_sha256."""
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        size = path.stat().st_size
        digest.update(size.to_bytes(8, "big"))
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def dev_tree_sha256(root: Path) -> str:
    """Match Phase-A tree_summary used to freeze exposed DEV tasks."""
    entries: list[tuple[str, int, str, str]] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            raw = os.readlink(path).encode("utf-8")
            entries.append((relative, len(raw), sha256_bytes(raw), "symlink"))
        elif path.is_file():
            entries.append(
                (relative, path.stat().st_size, sha256_file(path), "file")
            )
    digest = hashlib.sha256()
    for relative, size, file_hash, kind in entries:
        encoded = relative.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
        digest.update(size.to_bytes(8, "big"))
        digest.update(kind.encode("ascii"))
        digest.update(bytes.fromhex(file_hash))
    return digest.hexdigest()


def oracle_prefix_from_alignment(path: Path) -> str:
    module = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    matches: list[str] = []
    for node in ast.walk(module):
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name)
            and target.id == "ORACLE_GUIDELINE_PREFIX"
            for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            if isinstance(value, str):
                matches.append(value)
    if len(matches) != 1:
        raise ValueError("alignment.py must define exactly one literal ORACLE_GUIDELINE_PREFIX")
    return matches[0]


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def load_evidence(paths: list[Path]) -> tuple[dict[str, list[dict[str, Any]]], dict[str, str]]:
    by_task: dict[str, list[dict[str, Any]]] = {}
    file_hashes: dict[str, str] = {}
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(f"validation evidence file missing: {path}")
        file_hashes[str(path)] = sha256_file(path)
        with path.open("rb") as handle:
            for line_number, raw_line in enumerate(handle, start=1):
                stripped = raw_line.rstrip(b"\r\n")
                if not stripped:
                    continue
                row = json.loads(stripped.decode("utf-8", errors="strict"))
                task_id = row.get("task_id")
                if isinstance(task_id, str) and task_id:
                    by_task.setdefault(task_id, []).append(
                    {
                        "path": path,
                        "line_number": line_number,
                        "raw_line_sha256": sha256_bytes(stripped),
                        "file_sha256": file_hashes[str(path)],
                        "row": row,
                    }
                    )
    return by_task, file_hashes


def evidence_tree_identity(row: dict[str, Any]) -> tuple[str | None, str | None]:
    for key in ("source_task_tree_sha256", "source_tree_sha256", "task_tree_sha256"):
        value = row.get(key)
        if isinstance(value, str) and value:
            return key, value
    return None, None


def evidence_sif_sha256(row: dict[str, Any]) -> str | None:
    for key in ("sif", "expected_sif"):
        value = row.get(key)
        if isinstance(value, dict) and isinstance(value.get("sha256"), str):
            return value["sha256"]
    return None


def validate_staged_evidence_copy(
    *, task_id: str, frozen_source: Path, evidence_source: Path, expected_sif_sha256: str
) -> dict[str, Any]:
    """Bind a historical staged positive-control path back to frozen bytes."""
    provenance_path = evidence_source / "staging_provenance.json"
    provenance = load_json(provenance_path)
    if provenance.get("task_id") != task_id:
        raise ValueError(f"staging provenance task mismatch for {task_id}")
    if Path(str(provenance.get("source_task", ""))).resolve(strict=True) != frozen_source:
        raise ValueError(f"staging provenance source path mismatch for {task_id}")
    if Path(str(provenance.get("output_task", ""))).resolve(strict=True) != evidence_source:
        raise ValueError(f"staging provenance output path mismatch for {task_id}")
    if not isinstance(provenance.get("base_sif_sha256"), str):
        raise ValueError(f"staging provenance lacks its container base-SIF identity for {task_id}")
    files = provenance.get("files")
    if not isinstance(files, dict) or not files:
        raise ValueError(f"staging provenance has no file map for {task_id}")
    required_destinations = {"solution/solve.sh", "instruction.md", "tests/test_final_state.py"}
    if not required_destinations.issubset(files):
        raise ValueError(f"staging provenance omits required task files for {task_id}")
    verified_files = 0
    for relative, entry in files.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("source"), str):
            raise ValueError(f"invalid staging provenance file entry for {task_id}: {relative}")
        source = Path(entry["source"]).resolve(strict=True)
        destination = (evidence_source / relative).resolve(strict=True)
        source.relative_to(frozen_source)
        destination.relative_to(evidence_source)
        expected_hash = entry.get("sha256")
        if not isinstance(expected_hash, str) or sha256_file(source) != expected_hash:
            raise ValueError(f"staging source file hash mismatch for {task_id}: {relative}")
        if sha256_file(destination) != expected_hash:
            raise ValueError(f"staged destination file hash mismatch for {task_id}: {relative}")
        verified_files += 1
    return {
        "identity_mode": "STAGING_PROVENANCE_FILE_LEVEL_SOURCE_CROSSWALK",
        "staging_provenance_path": str(provenance_path),
        "staging_provenance_sha256": sha256_file(provenance_path),
        "staging_provenance_file_count": verified_files,
        "staging_provenance_source_path": str(frozen_source),
        "staging_provenance_output_path": str(evidence_source),
        "staging_provenance_base_sif_sha256": provenance["base_sif_sha256"],
        "reference_evidence_sif_sha256": expected_sif_sha256,
        "file_level_crosswalk_verified": True,
    }


def assert_zero_counters(row: dict[str, Any], context: str) -> None:
    for field in COUNTER_FIELDS:
        value = row.get(field)
        if value not in (None, 0, False):
            raise ValueError(f"nonzero {field} in pre-model validation evidence {context}: {value}")


def metadata_path(source_path: Path, name: str) -> Path:
    candidates = {
        "instruction.md": (source_path / "instruction.md",),
        "task.json": (source_path / "task.json", source_path / "environment" / "task.json"),
        "task.toml": (source_path / "task.toml",),
    }.get(name, (source_path / name,))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"frozen metadata file missing: {source_path}/{name}")


def choose_validation_evidence(
    *,
    task_id: str,
    solution_raw_sha256: str,
    sif_sha256: str,
    frozen_source_path: Path,
    acceptable_tree_hashes: dict[str, str],
    evidence_rows: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    valid: list[dict[str, Any]] = []
    for candidate in evidence_rows.get(task_id, []):
        row = candidate["row"]
        if row.get("status") != "RUNTIME_QUALIFIED":
            continue
        if row.get("reference_solution", {}).get("status") != "PASS":
            continue
        if row.get("final_verifier", {}).get("status") != "PASS":
            continue
        assert_zero_counters(row, f"{candidate['path']}:{candidate['line_number']}")
        evidence_source = row.get("canonical_source_path") or row.get("source_path")
        try:
            evidence_source_path = Path(str(evidence_source)).resolve(strict=True)
        except (OSError, TypeError):
            continue
        if not evidence_source_path.is_dir():
            continue
        evidence_sif = evidence_sif_sha256(row)
        if evidence_sif != sif_sha256:
            continue
        tree_field, evidence_tree = evidence_tree_identity(row)
        matching_algorithms = [
            algorithm
            for algorithm, actual_hash in acceptable_tree_hashes.items()
            if actual_hash == evidence_tree
        ]
        if not matching_algorithms:
            continue
        try:
            evidence_solution = (evidence_source_path / "solution" / "solve.sh").resolve(strict=True)
            evidence_solution.relative_to(evidence_source_path)
        except (OSError, ValueError):
            continue
        if not evidence_solution.is_file() or sha256_file(evidence_solution) != solution_raw_sha256:
            continue
        evidence_source_actual_hashes = {
            "formal_v23_clean_pool_qualification.tree_sha256": clean_tree_sha256(evidence_source_path),
            "formal_v23_r2_forward_only_phase_a.tree_summary.sha256": dev_tree_sha256(evidence_source_path),
        }
        if evidence_tree in evidence_source_actual_hashes.values():
            evidence_identity = {
                "identity_mode": "DIRECT_EVIDENCE_SOURCE_TREE_MATCH",
                "file_level_crosswalk_verified": True,
            }
        else:
            try:
                evidence_identity = validate_staged_evidence_copy(
                    task_id=task_id,
                    frozen_source=frozen_source_path,
                    evidence_source=evidence_source_path,
                    expected_sif_sha256=sif_sha256,
                )
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
                continue
        valid.append(
            {
                **candidate,
                "tree_field": tree_field,
                "tree_hash": evidence_tree,
                "tree_algorithms": sorted(matching_algorithms),
                "source_path": str(evidence_source_path),
                "solution_sha256": sha256_file(evidence_solution),
                "sif_sha256": evidence_sif,
                "evidence_source_identity": evidence_identity,
            }
        )
    if not valid:
        observed = [
            {
                "status": item["row"].get("status"),
                "source": item["row"].get("canonical_source_path")
                or item["row"].get("source_path"),
                "tree": evidence_tree_identity(item["row"]),
                "sif": evidence_sif_sha256(item["row"]),
                "line": item["line_number"],
                "file": str(item["path"]),
            }
            for item in evidence_rows.get(task_id, [])
        ]
        raise ValueError(
            f"no exact successful reference-solution/verifier evidence for {task_id}; "
            f"candidates={json.dumps(observed, ensure_ascii=False, sort_keys=True)}"
        )
    valid.sort(key=lambda item: (str(item["path"]), item["line_number"]))
    selected = valid[0]
    row = selected["row"]
    return {
        "status": "RUNTIME_QUALIFIED_REFERENCE_SOLUTION_AND_VERIFIER_PASS",
        "evidence_file": str(selected["path"]),
        "evidence_file_sha256": selected["file_sha256"],
        "evidence_line_number": selected["line_number"],
        "evidence_row_sha256": selected["raw_line_sha256"],
        "evidence_row_status": row["status"],
        "reference_solution_episode_id": row["reference_solution"].get("episode_id"),
        "reference_solution_status": row["reference_solution"]["status"],
        "final_verifier_status": row["final_verifier"]["status"],
        "reference_evidence_source_path": selected["source_path"],
        "reference_evidence_tree_field": selected["tree_field"],
        "reference_evidence_tree_sha256": selected["tree_hash"],
        "reference_evidence_tree_hash_algorithms": selected["tree_algorithms"],
        "reference_evidence_sif_sha256": selected["sif_sha256"],
        "reference_evidence_solution_sha256": selected["solution_sha256"],
        "reference_evidence_source_identity": selected["evidence_source_identity"],
        "zero_model_and_training_counters": True,
    }


def build_record(
    *,
    task: dict[str, Any],
    role: str,
    frozen_tree_sha: str,
    frozen_tree_algorithm: str,
    sif_sha256: str,
    evidence_rows: dict[str, list[dict[str, Any]]],
    evidence_file_hashes: dict[str, str],
    prefix: str,
) -> dict[str, Any]:
    task_id = str(task["task_id"])
    source_path = Path(str(task["source_path"])).resolve(strict=True)
    solution_path = (source_path / "solution" / "solve.sh").resolve(strict=True)
    try:
        solution_path.relative_to(source_path)
    except ValueError as exc:
        raise ValueError(f"solution path escapes frozen source tree for {task_id}") from exc
    if not solution_path.is_file():
        raise ValueError(f"frozen solution is not a regular file for {task_id}")

    actual_hashes = {
        "formal_v23_clean_pool_qualification.tree_sha256": clean_tree_sha256(source_path),
        "formal_v23_r2_forward_only_phase_a.tree_summary.sha256": dev_tree_sha256(source_path),
    }
    if actual_hashes.get(frozen_tree_algorithm) != frozen_tree_sha:
        raise ValueError(
            f"frozen source-tree mismatch for {task_id}: "
            f"{actual_hashes.get(frozen_tree_algorithm)} != {frozen_tree_sha}"
        )
    expected_metadata = task.get("metadata_file_sha256", {})
    for name, expected in expected_metadata.items():
        path = metadata_path(source_path, name)
        if not path.is_file() or sha256_file(path) != expected:
            raise ValueError(f"frozen metadata identity mismatch for {task_id}: {name}")

    raw = solution_path.read_bytes()
    text = raw.decode("utf-8", errors="strict")
    guideline = text.strip()
    if not guideline:
        raise ValueError(f"frozen solution is empty after strict UTF-8 decode and strip: {task_id}")
    solution_raw_sha = sha256_bytes(raw)
    guideline_sha = sha256_bytes(guideline.encode("utf-8"))
    teacher_message_sha = sha256_bytes((prefix + guideline).encode("utf-8"))

    sif_path = task.get("sif_path") or (task.get("sif") or {}).get("path")
    if sif_path:
        resolved_sif = Path(str(sif_path)).resolve(strict=True)
        actual_sif = sha256_file(resolved_sif)
        if actual_sif != sif_sha256:
            raise ValueError(f"frozen SIF mismatch for {task_id}: {actual_sif} != {sif_sha256}")

    validation = choose_validation_evidence(
        task_id=task_id,
        solution_raw_sha256=solution_raw_sha,
        sif_sha256=sif_sha256,
        frozen_source_path=source_path,
        acceptable_tree_hashes=actual_hashes,
        evidence_rows=evidence_rows,
    )
    validation["evidence_file_sha256"] = evidence_file_hashes[validation["evidence_file"]]
    validation["frozen_source_path"] = str(source_path)
    return {
        "task_id": task_id,
        "role": role,
        "ordered_index": task.get("ordered_index"),
        "screen_rank": task.get("screen_rank"),
        "primary_family": task.get("primary_family"),
        "source_path": str(source_path),
        "source_relative_identity": f"{source_path.name}/solution/solve.sh",
        "frozen_source_tree_sha256": frozen_tree_sha,
        "frozen_source_tree_hash_algorithm": frozen_tree_algorithm,
        "recomputed_source_tree_sha256_by_algorithm": actual_hashes,
        "solution_relative_path": "solution/solve.sh",
        "solution_byte_count": len(raw),
        "solution_raw_sha256": solution_raw_sha,
        "derivation_policy": "docs/134_FROZEN_TEACHER_GUIDELINE_DERIVATION_POLICY.md",
        "oracle_guideline": guideline,
        "oracle_guideline_utf8_byte_count": len(guideline.encode("utf-8")),
        "oracle_guideline_sha256": guideline_sha,
        "teacher_message_sha256": teacher_message_sha,
        "teacher_only": True,
        "student_prompt_inclusion": False,
        "no_student_rollout_used": True,
        "no_reward_used": True,
        "reference_solution_validation": validation,
    }


def write_atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train-manifest", type=Path, required=True)
    parser.add_argument("--dev-split", type=Path, required=True)
    parser.add_argument("--evidence-file", type=Path, action="append", required=True)
    parser.add_argument("--alignment-file", type=Path, required=True)
    parser.add_argument("--policy-file", type=Path, required=True)
    parser.add_argument("--policy-commit", required=True)
    parser.add_argument("--repository-commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if args.policy_commit != EXPECTED_POLICY_COMMIT:
        raise ValueError(f"unexpected frozen policy commit: {args.policy_commit}")
    train = load_json(args.train_manifest)
    split = load_json(args.dev_split)
    if train.get("status") != "MONDAY_N36_PILOT_TRAIN_FREEZE_SOURCE_PREFLIGHT_PASS":
        raise ValueError("train manifest is not in the required frozen/preflight-pass state")
    if len(train.get("tasks", [])) != EXPECTED_TRAIN_COUNT:
        raise ValueError("expected exactly 36 frozen TRAIN36 tasks")
    if split.get("status") != "MONDAY_DEV4_DEV6_SPLIT_FROZEN_SOURCE_PREFLIGHT_PASS":
        raise ValueError("DEV4/DEV6 split is not in the required frozen/preflight-pass state")
    if len(split.get("dev4", [])) != EXPECTED_DEV4_COUNT:
        raise ValueError("expected exactly four frozen DEV4 method-gate tasks")
    overlap = split.get("split_overlap")
    if not isinstance(overlap, dict) or any(int(value) != 0 for value in overlap.values()):
        raise ValueError("DEV split reports missing or nonzero overlap counts")

    prefix = oracle_prefix_from_alignment(args.alignment_file)
    expected_prefix = "Privileged terminal solution guideline:\n"
    if prefix != expected_prefix:
        raise ValueError(f"unexpected frozen teacher prefix: {prefix!r}")
    evidence_rows, evidence_file_hashes = load_evidence(args.evidence_file)

    records: list[dict[str, Any]] = []
    for task in train["tasks"]:
        tree_hash = str(task["task_tree_sha256"])
        records.append(
            build_record(
                task=task,
                role="TRAIN36",
                frozen_tree_sha=tree_hash,
                frozen_tree_algorithm="formal_v23_clean_pool_qualification.tree_sha256",
                sif_sha256=str(task["sif_sha256"]),
                evidence_rows=evidence_rows,
                evidence_file_hashes=evidence_file_hashes,
                prefix=prefix,
            )
        )
    for task in split["dev4"]:
        tree_hash = str(task["recomputed_source_tree_sha256"])
        records.append(
            build_record(
                task=task,
                role="DEV4_METHOD_GATE",
                frozen_tree_sha=tree_hash,
                frozen_tree_algorithm="formal_v23_r2_forward_only_phase_a.tree_summary.sha256",
                sif_sha256=str(task["recomputed_sif_sha256"]),
                evidence_rows=evidence_rows,
                evidence_file_hashes=evidence_file_hashes,
                prefix=prefix,
            )
        )

    task_ids = [record["task_id"] for record in records]
    if len(task_ids) != 40 or len(set(task_ids)) != 40:
        raise ValueError("guideline records must contain exactly 40 unique task IDs")
    for field in COUNTER_FIELDS:
        if train.get(field, 0) != 0:
            raise ValueError(f"train manifest counter is nonzero before guideline freeze: {field}")
        if split.get("counters", {}).get(field, 0) != 0:
            raise ValueError(f"DEV split counter is nonzero before guideline freeze: {field}")
    if train.get("teacher_forwards", 0) != 0:
        raise ValueError("teacher forwards must remain zero before guideline freeze")

    body: dict[str, Any] = {
        "schema_version": SCHEMA,
        "status": STATUS,
        "repository_commit": args.repository_commit,
        "derivation_policy": {
            "path": "docs/134_FROZEN_TEACHER_GUIDELINE_DERIVATION_POLICY.md",
            "commit": args.policy_commit,
            "sha256": sha256_file(args.policy_file),
        },
        "input_manifests": {
            "train_manifest_path": str(args.train_manifest),
            "train_manifest_file_sha256": sha256_file(args.train_manifest),
            "train_manifest_canonical_sha256": train.get("canonical_manifest_sha256"),
            "dev_split_path": str(args.dev_split),
            "dev_split_file_sha256": sha256_file(args.dev_split),
            "dev_split_canonical_sha256": split.get("canonical_split_sha256"),
        },
        "alignment": {
            "path": "src/terminal_rlsd/alignment.py",
            "repository_commit": args.repository_commit,
            "sha256": sha256_file(args.alignment_file),
            "oracle_guideline_prefix": prefix,
            "oracle_guideline_prefix_sha256": sha256_bytes(prefix.encode("utf-8")),
        },
        "reference_evidence_files": {
            path: digest for path, digest in sorted(evidence_file_hashes.items())
        },
        "coverage": {"train36": 36, "DEV4": 4, "total": 40},
        "duplicate_task_count": 0,
        "records": records,
        "counters_before_freeze": {
            "model_calls": 0,
            "target_model_reward_rollouts": 0,
            "teacher_forwards": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "DEV_evaluation_trajectories": 0,
        },
    }
    body["canonical_manifest_sha256"] = canonical_sha(body)
    write_atomic_json(args.output, body)
    print(
        json.dumps(
            {
                "status": STATUS,
                "train36": 36,
                "DEV4": 4,
                "unique": len(set(task_ids)),
                "canonical_manifest_sha256": body["canonical_manifest_sha256"],
                "output": str(args.output),
                "counters_before_freeze": body["counters_before_freeze"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
