#!/usr/bin/env python3
"""Attach verified oracle text to Endless parquet metadata, never to prompts."""

import argparse
import json
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping


def load_guidelines(path: Path) -> Dict[str, str]:
    guidelines: Dict[str, str] = {}
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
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
