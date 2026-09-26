#!/usr/bin/env python3
"""Aggregate durable Protocol 147 critic evidence for one Hindsight gate/run."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any


def write_exclusive_fsynced(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    try:
        offset = 0
        while offset < len(payload):
            offset += os.write(fd, payload[offset:])
        os.fsync(fd)
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def expected_schema_sha256(turn_count: int) -> str:
    count = int(turn_count)
    schema = {
        "type": "array",
        "minItems": count,
        "maxItems": count,
        "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["turn_index", "credit_score", "uncertainty"],
            "properties": {
                "turn_index": {"type": "integer", "minimum": 0, "maximum": count - 1},
                "credit_score": {"type": "number", "minimum": -1.0, "maximum": 1.0},
                "uncertainty": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            },
        },
    }
    canonical = json.dumps(schema, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def aggregate(path: Path, expected_rollouts: int) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid accounting JSON at line {line_no}: {exc}") from exc
            if isinstance(event, dict):
                events.append(event)

    generated_requests = [
        event for event in events if event.get("event") == "hindsight_critic_generation_request_attempt"
    ]
    outputs = [
        event for event in events if event.get("event") == "hindsight_critic_output_before_parse"
    ]
    parses = [
        event for event in events if event.get("event") == "hindsight_critic_parse_completed"
    ]
    output_by_id: dict[str, dict[str, Any]] = {}
    parse_by_id: dict[str, dict[str, Any]] = {}
    issues: list[str] = []
    for event in outputs:
        rollout_id = str(event.get("rollout_id", ""))
        if not rollout_id or rollout_id in output_by_id:
            issues.append(f"missing or duplicate output rollout_id: {rollout_id!r}")
            continue
        raw_bytes = str(event.get("raw_critic_response", "")).encode("utf-8")
        if event.get("raw_response_sha256") != hashlib.sha256(raw_bytes).hexdigest():
            issues.append(f"raw response hash mismatch: {rollout_id}")
        if event.get("raw_response_byte_length") != len(raw_bytes):
            issues.append(f"raw response byte length mismatch: {rollout_id}")
        if event.get("request_max_tokens") != 1024:
            issues.append(f"request max_tokens is not 1024: {rollout_id}")
        if not event.get("generation_metadata_complete"):
            issues.append(f"engine generation metadata incomplete: {rollout_id}")
        if event.get("generated_token_count") is None or event.get("finish_reason") is None:
            issues.append(f"missing generated count/finish reason: {rollout_id}")
        elif not 0 <= int(event["generated_token_count"]) <= 1024:
            issues.append(f"generated token count outside 0..1024: {rollout_id}")
        turn_count = int(event.get("turn_count", 0))
        if not 1 <= turn_count <= 8:
            issues.append(f"turn_count outside H8 range: {rollout_id}")
        elif event.get("guided_decoding_schema_sha256") != expected_schema_sha256(turn_count):
            issues.append(f"guided-decoding schema hash mismatch: {rollout_id}")
        output_by_id[rollout_id] = event
    for event in parses:
        rollout_id = str(event.get("rollout_id", ""))
        if not rollout_id or rollout_id in parse_by_id:
            issues.append(f"missing or duplicate parse rollout_id: {rollout_id!r}")
            continue
        parse_by_id[rollout_id] = event
    for rollout_id in output_by_id:
        if rollout_id not in parse_by_id:
            issues.append(f"missing post-parse evidence: {rollout_id}")
        elif (
            parse_by_id[rollout_id].get("raw_response_sha256")
            != output_by_id[rollout_id].get("raw_response_sha256")
        ):
            issues.append(f"pre/post parse response hash mismatch: {rollout_id}")
        else:
            output_event = output_by_id[rollout_id]
            parse_event = parse_by_id[rollout_id]
            if int(parse_event.get("expected_record_count", -1)) != int(output_event.get("turn_count", -2)):
                issues.append(f"parse expected count differs from turn_count: {rollout_id}")
            if parse_event.get("parse_valid") and int(
                parse_event.get("actual_record_count", -1)
            ) != int(output_event.get("turn_count", -2)):
                issues.append(f"valid parse record count differs from turn_count: {rollout_id}")
    for rollout_id in parse_by_id:
        if rollout_id not in output_by_id:
            issues.append(f"parse event has no pre-parse output: {rollout_id}")

    attempted_count = sum(int(event.get("prompt_count", 0)) for event in generated_requests)
    valid_count = sum(bool(event.get("parse_valid")) for event in parse_by_id.values())
    fallback_count = sum(not bool(event.get("parse_valid")) for event in parse_by_id.values())
    finish_reasons = Counter(str(event.get("finish_reason")) for event in outputs)
    token_counts = [
        int(event["generated_token_count"])
        for event in outputs
        if event.get("generated_token_count") is not None
    ]
    by_turn: dict[str, Any] = {}
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for rollout_id, event in output_by_id.items():
        grouped[int(event.get("turn_count", 0))].append(event)
    for turn_count, rows in sorted(grouped.items()):
        valid_for_turn_count = sum(
            bool(parse_by_id.get(str(row.get("rollout_id", "")), {}).get("parse_valid"))
            for row in rows
        )
        counts = [
            int(row["generated_token_count"])
            for row in rows
            if row.get("generated_token_count") is not None
        ]
        by_turn[str(turn_count)] = {
            "attempted": len(rows),
            "valid": valid_for_turn_count,
            "fallback": len(rows) - valid_for_turn_count,
            "generated_token_count_min": min(counts) if counts else None,
            "generated_token_count_mean": mean(counts) if counts else None,
            "generated_token_count_max": max(counts) if counts else None,
            "finish_reason_counts": dict(Counter(str(row.get("finish_reason")) for row in rows)),
        }

    completeness = (
        attempted_count == expected_rollouts
        and len(output_by_id) == expected_rollouts
        and len(parse_by_id) == expected_rollouts
        and not issues
    )
    gate_validity = valid_count == expected_rollouts and fallback_count == 0
    return {
        "schema_version": "formal_v23_monday_hindsight_critic_evidence_summary_v1",
        "observed_utc": datetime.now(timezone.utc).isoformat(),
        "accounting_path": str(path),
        "expected_rollouts": expected_rollouts,
        "critic_attempted_trajectories": attempted_count,
        "critic_output_records": len(output_by_id),
        "critic_parse_records": len(parse_by_id),
        "critic_valid_trajectories": valid_count,
        "critic_fallback_trajectories": fallback_count,
        "critic_valid_ratio": valid_count / max(1, len(parse_by_id)),
        "finish_reason_counts": dict(finish_reasons),
        "generated_token_count_min": min(token_counts) if token_counts else None,
        "generated_token_count_mean": mean(token_counts) if token_counts else None,
        "generated_token_count_max": max(token_counts) if token_counts else None,
        "validity_by_turn_count": by_turn,
        "evidence_complete": completeness,
        "gate_critic_validity_pass": gate_validity and completeness,
        "evidence_issues": issues,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--accounting", type=Path, required=True)
    parser.add_argument("--expected-rollouts", type=int, default=16)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    summary = aggregate(args.accounting, args.expected_rollouts)
    payload = (json.dumps(summary, sort_keys=True, indent=2) + "\n").encode("utf-8")
    write_exclusive_fsynced(args.output, payload)
    print(
        json.dumps(
            {
                "status": "PASS" if summary["gate_critic_validity_pass"] else "FAIL",
                "output": str(args.output),
                "valid": summary["critic_valid_trajectories"],
                "attempted": summary["critic_attempted_trajectories"],
                "issues": summary["evidence_issues"],
            },
            sort_keys=True,
        )
    )
    if not summary["evidence_complete"] or summary["critic_attempted_trajectories"] != args.expected_rollouts:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
