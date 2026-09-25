#!/usr/bin/env python3
"""Attach verified oracle text to Endless parquet metadata, never to prompts."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping


MONDAY_GUIDELINE_SCHEMA = "formal_v23_monday_teacher_guideline_manifest_v1"
MONDAY_GUIDELINE_STATUS = "MONDAY_TEACHER_GUIDELINES_40_OF_40_FROZEN_BEFORE_MODEL_CALL"


def _canonical_sha256(value: Any) -> str:
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _load_monday_manifest(payload: Mapping[str, Any], path: Path) -> Dict[str, str]:
    if payload.get("schema_version") != MONDAY_GUIDELINE_SCHEMA:
        raise ValueError(f"unexpected guideline manifest schema in {path}")
    if payload.get("status") != MONDAY_GUIDELINE_STATUS:
        raise ValueError(f"Monday guideline manifest is not frozen in {path}")
    expected_hash = payload.get("canonical_manifest_sha256")
    unhashed = dict(payload)
    unhashed.pop("canonical_manifest_sha256", None)
    if not isinstance(expected_hash, str) or _canonical_sha256(unhashed) != expected_hash:
        raise ValueError(f"Monday guideline manifest canonical SHA256 mismatch: {path}")

    records = payload.get("records")
    if not isinstance(records, list) or len(records) != 40:
        raise ValueError(f"Monday guideline manifest must contain exactly 40 records: {path}")
    guidelines: Dict[str, str] = {}
    role_counts = {"TRAIN36": 0, "DEV4_METHOD_GATE": 0}
    for index, record in enumerate(records, 1):
        if not isinstance(record, Mapping):
            raise ValueError(f"invalid Monday guideline record {index}: {path}")
        task_id = record.get("task_id")
        guideline = record.get("oracle_guideline")
        role = record.get("role")
        if not isinstance(task_id, str) or not task_id:
            raise ValueError(f"invalid task_id in Monday guideline record {index}: {path}")
        if task_id in guidelines:
            raise ValueError(f"duplicate oracle task: {task_id}")
        if role not in role_counts:
            raise ValueError(f"invalid Monday guideline role for {task_id}: {role!r}")
        if not isinstance(guideline, str) or not guideline.strip():
            raise ValueError(f"invalid oracle guideline for {task_id}")
        if record.get("teacher_only") is not True or record.get("student_prompt_inclusion") is not False:
            raise ValueError(f"teacher/student isolation flags invalid for {task_id}")
        role_counts[role] += 1
        guidelines[task_id] = guideline
    if role_counts != {"TRAIN36": 36, "DEV4_METHOD_GATE": 4}:
        raise ValueError(f"Monday guideline role coverage mismatch: {role_counts}")
    if payload.get("coverage") != {"train36": 36, "DEV4": 4, "total": 40}:
        raise ValueError("Monday guideline manifest coverage mismatch")
    if payload.get("duplicate_task_count") != 0:
        raise ValueError("Monday guideline manifest reports duplicate tasks")
    return guidelines


def load_guidelines(path: Path) -> Dict[str, str]:
    text = path.read_text(encoding="utf-8")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        payload = None
    if isinstance(payload, dict) and "records" in payload:
        return _load_monday_manifest(payload, path)

    guidelines: Dict[str, str] = {}
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        record = json.loads(line)
        key = record.get("task_id") or record.get("task_dir")
        guideline = record.get("oracle_guideline")
        if not isinstance(key, str) or not isinstance(guideline, str) or not guideline.strip():
            raise ValueError(f"invalid oracle record at {path}:{line_number}")
        if key in guidelines:
            raise ValueError(f"duplicate oracle key: {key}")
        guidelines[key] = guideline.strip()
    return guidelines


def _candidate_keys(row: Mapping[str, Any]) -> Iterable[str]:
    extra_info = row.get("extra_info") or {}
    for value in (
        row.get("task_id"),
        row.get("task_dir"),
        extra_info.get("task_id") if isinstance(extra_info, Mapping) else None,
        extra_info.get("task_dir") if isinstance(extra_info, Mapping) else None,
    ):
        if isinstance(value, str) and value:
            yield value
            yield Path(value).name


def attach_guideline(row: Mapping[str, Any], guidelines: Mapping[str, str]) -> Dict[str, Any]:
    result = dict(row)
    matched = next((guidelines[key] for key in _candidate_keys(row) if key in guidelines), None)
    if matched is None:
        return result
    extra_info = dict(result.get("extra_info") or {})
    extra_info["oracle_guideline"] = matched
    result["extra_info"] = extra_info
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True, help="Endless train/validation parquet")
    parser.add_argument("--oracle", type=Path, required=True, help="verified oracle JSONL sidecar")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--allow-missing", action="store_true")
    args = parser.parse_args()

    import datasets

    guidelines = load_guidelines(args.oracle)
    dataset = datasets.load_dataset("parquet", data_files=str(args.input), split="train")
    rows = [attach_guideline(row, guidelines) for row in dataset]
    missing = sum(
        1
        for row in rows
        if not (isinstance(row.get("extra_info"), dict) and row["extra_info"].get("oracle_guideline"))
    )
    if missing and not args.allow_missing:
        raise SystemExit(f"{missing} rows have no oracle_guideline; use --allow-missing only for an explicit partial run")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    datasets.Dataset.from_list(rows).to_parquet(str(args.output))
    print(json.dumps({"rows": len(rows), "missing_oracle": missing, "output": str(args.output)}))


if __name__ == "__main__":
    main()
