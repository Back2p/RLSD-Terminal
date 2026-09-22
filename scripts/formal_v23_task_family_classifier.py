#!/usr/bin/env python3
"""Deterministic, model-free family labels for Formal v2.3 screening.

The classifier reads only frozen task metadata/instructions and emits the
features that triggered the first matching rule.  It never reads rollout,
reward, or model-output files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
from typing import Any


RULE_VERSION = "formal_v23_primary_family_rules_v2_instruction_only"
FAMILY_ORDER = [
    "FILE_OPERATIONS",
    "LOG_MANAGEMENT",
    "DATA_PROCESSING",
    "TEXT_PROCESSING",
    "SCRIPTING_AUTOMATION",
    "ARCHIVE_COMPRESSION",
    "DATABASE_OPERATIONS",
    "SYSTEM_TOOLING_OTHER",
]

# Precedence is part of the frozen protocol.  More specific families precede
# the broad scripting/system fallback; matching is deterministic substring
# matching over normalized metadata text.
# Generic words such as ``log`` and ``file`` occur in almost every terminal
# task.  The rules therefore use intent-level anchors and deliberately put
# broad fallbacks last.  Matching remains deterministic and outcome-blind.
RULES: list[tuple[str, tuple[str, ...]]] = [
    ("ARCHIVE_COMPRESSION", ("archive", "compress", "compression", "tar", "gzip", "zip", "unzip", "7z", "backup")),
    ("DATABASE_OPERATIONS", ("database", "sqlite", "postgres", "postgresql", "mysql", "sql query", "sql", "table")),
    ("DATA_PROCESSING", ("csv", "json", "xml", "yaml", "yml", "parquet", "dataset", "dataframe", "data set", "records", "frequency", "aggregate", "transform")),
    ("SYSTEM_TOOLING_OTHER", ("kubernetes", "linux", "network", "http", "api", "firewall", "ssh", "kernel", "connectivity", "reachability", "service", "monitoring", "dashboard", "machine health", "system load")),
    ("SCRIPTING_AUTOMATION", ("script", "python environment", "micro-benchmark", "benchmark", "pipeline", "cron", "automate", "automation", "deployment", "ci/cd", "shell")),
    ("TEXT_PROCESSING", ("regex", "regular expression", "grep", "sed", "awk", "encoding", "markdown", "documentation", "text", "lines", "words", "replace", "extract text")),
    ("FILE_OPERATIONS", ("configuration file", "config file", "file tree", "directory tree", "symlink", "permission", "chmod", "chown", "mkdir", "touch", "move", "rename", "copy")),
    ("LOG_MANAGEMENT", ("log", "logging", "journalctl", "syslog", "logrotate", "metrics", "observability", "trace")),
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_text(task_dir: Path) -> tuple[str, dict[str, str]]:
    # Classification uses the canonical human-facing instruction only.  The
    # JSON truth block often repeats generic words such as "archive" or "log"
    # and would create a metadata-leak-like taxonomy distortion.  We still
    # hash all identity files for provenance.
    instruction_text = ""
    hashes: dict[str, str] = {}
    for name in ("instruction.md", "task.json", "task.toml"):
        path = task_dir / name
        if path.is_file():
            raw = path.read_bytes()
            hashes[name] = sha256_bytes(raw)
            if name == "instruction.md":
                instruction_text = raw.decode("utf-8", errors="replace")
    if not instruction_text:
        raise RuntimeError(f"no task metadata found: {task_dir}")
    return instruction_text, hashes


def classify(text: str) -> tuple[str, list[str]]:
    normalized = " ".join(text.lower().split())
    for family, keywords in RULES:
        matched = [
            keyword
            for keyword in keywords
            if re.search(r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])", normalized)
        ]
        if matched:
            return family, matched
    return "SYSTEM_TOOLING_OTHER", []


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--training-manifest", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    manifest = json.loads(args.training_manifest.read_text(encoding="utf-8"))
    records = manifest.get("records")
    if not isinstance(records, list) or len(records) != 96:
        raise RuntimeError("expected exactly 96 frozen training-screen records")

    rows: list[dict[str, Any]] = []
    for rank, record in enumerate(records, start=1):
        task_id = str(record["task_id"])
        task_dir = args.source_root / str(record.get("source_relative_path", task_id))
        text, metadata_hashes = load_text(task_dir)
        family, matched = classify(text)
        rows.append(
            {
                "screen_rank": rank,
                "ordered_index": int(record["ordered_index"]),
                "task_id": task_id,
                "source_relative_path": str(record.get("source_relative_path", task_id)),
                "task_tree_sha256": record["task_tree_sha256"],
                "primary_family": family,
                "matched_features": matched,
                "metadata_sha256": sha256_bytes(text.encode("utf-8")),
                "metadata_file_sha256": metadata_hashes,
                "outcome_independent": True,
            }
        )

    payload = {
        "schema_version": "formal_v23_h8_candidate_type_manifest_v1",
        "classifier_version": RULE_VERSION,
        "family_order": FAMILY_ORDER,
        "rule_precedence": [family for family, _ in RULES],
        "source_manifest_sha256": sha256_bytes(args.training_manifest.read_bytes()),
        "source_root": str(args.source_root),
        "model_calls_before_freeze": 0,
        "reward_observations_before_freeze": 0,
        "records": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"records": len(rows), "output": str(args.output), "families": {f: sum(r["primary_family"] == f for r in rows) for f in FAMILY_ORDER}}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
