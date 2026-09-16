#!/usr/bin/env python3
"""Attach independently produced loadability evidence to a semantic export.

The export helper intentionally creates metadata with ``NOT_RUN``.  This
second, separate step may mark it PASS only after the actual evaluation loader
has loaded the exact final directory and completed its synthetic smoke.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--expected-updates", type=int, required=True)
    args = parser.parse_args()

    export = args.export.resolve()
    evidence_path = args.evidence.resolve()
    metadata_path = export / "update_final_metadata.json"
    if not metadata_path.is_file():
        raise FileNotFoundError(metadata_path)
    if not evidence_path.is_file():
        raise FileNotFoundError(evidence_path)

    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    expected_name = f"update_{args.expected_updates}_final"
    if export.name != expected_name:
        raise ValueError(f"semantic export name must be {expected_name}, got {export.name}")
    if metadata.get("completed_optimizer_updates") != args.expected_updates:
        raise ValueError("completed optimizer update count does not match expected count")
    if metadata.get("policy_update_steps") != args.expected_updates:
        raise ValueError("policy update step count does not match expected count")
    if metadata.get("loadability_smoke_status") != "NOT_RUN":
        raise ValueError("refusing to overwrite an existing loadability status")

    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    rows = evidence if isinstance(evidence, list) else [evidence]
    matching = [row for row in rows if Path(str(row.get("path", ""))).resolve() == export]
    if not matching or any(row.get("status") != "PASS" for row in matching):
        raise ValueError("independent evidence does not PASS for the exact final export")

    metadata["loadability_smoke_status"] = "PASS"
    metadata["loadability_evidence_path"] = str(evidence_path)
    metadata["loadability_evidence_sha256"] = sha256_file(evidence_path)
    metadata["loadability_verified_at"] = datetime.now(timezone.utc).isoformat()
    metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "export": str(export), "evidence_sha256": metadata["loadability_evidence_sha256"]}, sort_keys=True))


if __name__ == "__main__":
    main()
