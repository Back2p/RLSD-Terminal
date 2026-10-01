#!/usr/bin/env python3
"""Protocol178: offline adjudication of Git-tracked Protocol175 endpoint bytes."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any


SOURCE_COMMIT = "1b70f63df4b4023e146373f9494677371fcbe51c"
CONDITION = "TASK04_GRPO_LR_LOW_U10"
SUMMARY_STATUS = "TASK04_GRPO_LR_LOW_U10_EVAL_COMPLETE"
MANIFEST_SHA256 = "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864"
EVALUATOR_SHA256 = "f93b649863b0c9707d64cb61b7ddfdeade274ffd2c3ff5159d5dfb75d8db0476"
TRAINING_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
P175_AUDIT_SHA256 = "3bc9597ba7b5f2666334fc84f0c74b4ec4b8c653593c1a6955604bd12b93728c"
P175_RESULT_SHA256 = "719902439fd5644d01f990f02cec3e0bfe9e2d9a14de9acd1501f73ce6855cf4"
EVENTS_GIT_BLOB = "f1231528fbfbe72b292698e9de291d5736215581"

EV = Path("docs/evidence")
T4 = EV / "formal_v23_weekly_task04_grpo_lr_20260929_build01"
RUN = T4 / "runs/lr_low_recovery169_v5_endpoint"
P175 = T4 / "status/v5_endpoint_recovery_protocol175"
CLOSEOUT = P175 / "terminal_closeout_d117fdca487ed2e2"
T3 = EV / "formal_v23_weekly_task03_grpo_length_20260928_build04"
AUDIT_REL = CLOSEOUT / "POST_RUN_AUDIT_PROTOCOL175.json"
RESULT_REL = CLOSEOUT / "ENDPOINT_EVAL_RESULT_PROTOCOL175.json"
OUTPUT_REL = CLOSEOUT / "OFFLINE_ADJUDICATION_PROTOCOL178.json"

P175_ARTIFACTS = {
    "trajectories": RUN / "trajectories.jsonl",
    "summary": RUN / "summary.json",
    "events": RUN / "events.jsonl",
    "assistant_outputs": RUN / "assistant_outputs.jsonl",
    "dispatch_log": P175 / "logs/endpoint_eval_dispatch_protocol175_d117fdca487ed2e2.log",
    "claim": CLOSEOUT / "ENDPOINT_EVAL_CLAIM_PROTOCOL175.json",
    "ready_attestation": CLOSEOUT / "READY_TO_EVALUATE_PROTOCOL175_d117fdca487ed2e2.json",
    "endpoint_result": RESULT_REL,
}
P175_AUDIT_KEYS = {
    "trajectories": "trajectories",
    "summary": "summary",
    "events": "events",
    "assistant_outputs": "assistant_outputs",
    "dispatch_log": "dispatch_log",
    "claim": "claim",
    "ready_attestation": "ready_attestation",
    "endpoint_result": "endpoint_result",
}
OTHER_PINNED = {
    "frozen_manifest": (T3 / "manifests/task03_eval_manifest.json", MANIFEST_SHA256),
    "frozen_evaluator": (T3 / "runtime/task03_eval.py", EVALUATOR_SHA256),
}

IDENTITY_FIELDS = (
    "task_id", "eval_slot", "condition", "n20_task_order", "primary_family", "eval_seed",
    "source_tree_sha256", "sif_sha256", "student_prompt_sha256",
)
AGGREGATE_FIELDS = (
    "completed_trajectories", "target_trajectories", "success_count", "success_rate", "model_calls",
    "parser_failure_count", "timeout_count", "runtime_failure_count",
)


class AdjudicationError(ValueError):
    """Raised when an immutable Protocol175 input violates Protocol178."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AdjudicationError(message)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_jsonl(text: str, label: str) -> list[dict[str, Any]]:
    parsed = []
    for line_no, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise AdjudicationError(f"{label}: invalid JSON line {line_no}: {exc}") from exc
        require(isinstance(row, dict), f"{label}: line {line_no} is not an object")
        parsed.append(row)
    return parsed


def require_exact_marker(rows: list[dict[str, Any]], label: str) -> None:
    require(bool(rows), f"{label}: missing file_created marker")
    require(rows[0] == {"event": "file_created"}, f"{label}: first object is not the exact one-key marker")
    require(sum(row.get("event") == "file_created" for row in rows) == 1, f"{label}: marker count is not exactly one")


def identity_key(row: dict[str, Any]) -> tuple[Any, Any]:
    return (row.get("task_id"), row.get("eval_slot"))


def request_key(row: dict[str, Any]) -> tuple[Any, Any, Any]:
    return (row.get("task_id"), row.get("eval_slot"), row.get("turn_index"))


def _expected_manifest_rows(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    entries = manifest.get("entries")
    require(isinstance(entries, list) and len(entries) == 40, "frozen manifest must have exactly 40 entries")
    evaluation = manifest.get("evaluation")
    require(isinstance(evaluation, dict) and evaluation.get("trajectory_count") == 40, "manifest trajectory_count is not 40")
    require(evaluation.get("horizon_turns") == 8, "manifest H8 contract mismatch")
    required_entry_fields = set(IDENTITY_FIELDS) - {"condition"}
    expected = []
    for index, entry in enumerate(entries):
        require(isinstance(entry, dict) and required_entry_fields <= entry.keys(), f"manifest entry {index} lacks required identity fields")
        expected.append({field: CONDITION if field == "condition" else entry[field] for field in IDENTITY_FIELDS})
    keys = [identity_key(row) for row in expected]
    require(len(set(keys)) == 40, "frozen manifest identities are not unique")
    return expected


def _check_summary(summary: dict[str, Any], computed: dict[str, Any]) -> None:
    expected = {
        "status": SUMMARY_STATUS,
        "condition": CONDITION,
        "evaluation_manifest_sha256": MANIFEST_SHA256,
        "training_parquet_sha256": TRAINING_PARQUET_SHA256,
        "completed_trajectories": 40,
        "target_trajectories": 40,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
        "terminal_bench_trajectories": 0,
    }
    for key, value in expected.items():
        require(summary.get(key) == value, f"summary {key} differs from frozen contract")
    for key in ("success_count", "model_calls", "parser_failure_count", "timeout_count", "runtime_failure_count"):
        require(summary.get(key) == computed[key], f"summary {key} differs from independent recomputation")
    for key in ("success_rate", "mean_turns"):
        value = summary.get(key)
        require(type(value) in (int, float) and math.isclose(float(value), computed[key], rel_tol=0.0, abs_tol=1e-12), f"summary {key} differs from independent recomputation")


def adjudicate_payloads(manifest: dict[str, Any], trajectories_text: str, summary: dict[str, Any], events_text: str, outputs_text: str) -> dict[str, Any]:
    expected_rows = _expected_manifest_rows(manifest)
    raw_rows = parse_jsonl(trajectories_text, "trajectories.jsonl")
    require(len(raw_rows) == 41, f"trajectory nonempty JSON rows={len(raw_rows)}, expected 41")
    require_exact_marker(raw_rows, "trajectories.jsonl")
    rows = raw_rows[1:]
    require(len(rows) == 40, f"canonical rows={len(rows)}, expected 40")
    require(all("event" not in row for row in rows), "unexpected metadata/event row after the first marker")

    expected_keys = [identity_key(row) for row in expected_rows]
    observed_keys = [identity_key(row) for row in rows]
    duplicates = sorted({repr(key) for key in observed_keys if observed_keys.count(key) > 1})
    missing = sorted(repr(key) for key in set(expected_keys) - set(observed_keys))
    unexpected = sorted(repr(key) for key in set(observed_keys) - set(expected_keys))
    require(not duplicates and not missing and not unexpected, "canonical identity set has duplicates/missing/unexpected keys")
    require(observed_keys == expected_keys, "canonical trajectory order differs from manifest")

    rewards, turns, calls, parser_failures, timeouts, runtime_failures = [], [], [], [], [], []
    for i, (row, expected) in enumerate(zip(rows, expected_rows, strict=True)):
        for field in IDENTITY_FIELDS:
            require(row.get(field) == expected[field], f"trajectory {i} {field} differs from manifest")
        reward = row.get("reward")
        require(type(reward) is int and reward in (0, 1), f"trajectory {i} reward is not integer 0/1")
        turn_count = row.get("turn_count")
        request_count = row.get("target_model_generation_requests")
        require(type(turn_count) is int and 1 <= turn_count <= 8, f"trajectory {i} turn_count outside H8")
        require(type(request_count) is int and request_count == turn_count, f"trajectory {i} requests != turn_count")
        parser_count, timeout_count, runtime_count = row.get("parser_failure_count"), row.get("timeout_count"), row.get("runtime_failure_count")
        require(type(parser_count) is int and parser_count >= 0, f"trajectory {i} parser failure count invalid")
        require(type(timeout_count) is int and timeout_count >= 0, f"trajectory {i} timeout count invalid")
        require(type(runtime_count) is int and runtime_count == 0, f"trajectory {i} runtime failure is nonzero")
        rewards.append(reward)
        turns.append(turn_count)
        calls.append(request_count)
        parser_failures.append(parser_count)
        timeouts.append(timeout_count)
        runtime_failures.append(runtime_count)

    computed = {
        "success_count": sum(rewards),
        "success_rate": sum(rewards) / 40,
        "model_calls": sum(calls),
        "parser_failure_count": sum(parser_failures),
        "timeout_count": sum(timeouts),
        "runtime_failure_count": sum(runtime_failures),
        "mean_turns": sum(turns) / 40,
    }
    _check_summary(summary, computed)

    events = parse_jsonl(events_text, "events.jsonl")
    require_exact_marker(events, "events.jsonl")
    canonical_events = [row for row in events if row.get("event") == "trajectory_canonical_result"]
    require(len(canonical_events) == 40, "events ledger canonical-result count is not 40")
    for i, (event, row) in enumerate(zip(canonical_events, rows, strict=True)):
        require((event.get("task_id"), event.get("eval_slot"), event.get("reward")) == (row["task_id"], row["eval_slot"], row["reward"]), f"canonical event {i} differs from trajectory")
    run_complete_rows = [row for row in events if row.get("event") == "run_complete"]
    require(len(run_complete_rows) == 1 and events[-1].get("event") == "run_complete", "events ledger must end with exactly one run_complete")
    run_complete = run_complete_rows[0]
    for field in AGGREGATE_FIELDS:
        require(run_complete.get(field) == summary.get(field), f"run_complete {field} differs from summary")
    for field in ("mean_turns", "evaluation_manifest_sha256", "training_parquet_sha256", "optimizer_updates", "critic_calls", "teacher_forwards"):
        require(run_complete.get(field) == summary.get(field), f"run_complete {field} differs from summary")

    outputs = parse_jsonl(outputs_text, "assistant_outputs.jsonl")
    require(len(outputs) == 261, f"assistant_outputs nonempty rows={len(outputs)}, expected 261")
    require_exact_marker(outputs, "assistant_outputs.jsonl")
    responses = outputs[1:]
    require(len(responses) == summary.get("model_calls") == 260, "assistant response rows do not match model_calls=260")

    generation_events = [row for row in events if row.get("event") == "target_model_generation_request_attempt"]
    require(len(generation_events) == 260, "generation-request event count is not 260")
    expected_requests = []
    for row in rows:
        expected_requests.extend((row["task_id"], row["eval_slot"], turn) for turn in range(row["target_model_generation_requests"]))
    event_requests, output_requests = [], []
    for i, event in enumerate(generation_events, 1):
        require(event.get("condition") == CONDITION and event.get("model_calls") == i, f"generation event {i} order/condition mismatch")
        event_requests.append(request_key(event))
    finish_reasons: dict[str, int] = {}
    for i, response in enumerate(responses):
        text = response.get("raw_assistant_text")
        require(isinstance(text, str), f"assistant response {i} raw text missing")
        require(response.get("raw_assistant_sha256") == sha256_bytes(text.encode("utf-8")), f"assistant response {i} raw text digest mismatch")
        count, finish = response.get("generated_token_count"), response.get("finish_reason")
        require(type(count) is int and count >= 0, f"assistant response {i} token count invalid")
        require(isinstance(finish, str) and bool(finish), f"assistant response {i} finish_reason missing")
        finish_reasons[finish] = finish_reasons.get(finish, 0) + 1
        output_requests.append(request_key(response))
    require(event_requests == expected_requests, "events generation requests do not match trajectory order/turns")
    require(output_requests == expected_requests, "assistant outputs do not match generation request order/turns")

    return {
        "status": "TASK04_V5_LR_LOW_ENDPOINT_OFFLINE_ADJUDICATION_PROTOCOL178_PASS",
        "protocol": 178,
        "source_commit": SOURCE_COMMIT,
        "protocol175_historical_status": "TASK04_V5_U10_ENDPOINT_FAIL_CLOSED_PROTOCOL175",
        "protocol176_durable_adjudication_result": "none",
        "protocol175_interpretation": "evaluator execution completed; original online verifier failed on metadata row count",
        "raw_trajectory_rows": 41,
        "format_metadata_rows": 1,
        "canonical_trajectory_rows": 40,
        "metadata_marker_exact": True,
        "identities": "40/40",
        "unique_identity_count": len(set(observed_keys)),
        "duplicate": duplicates,
        "missing": missing,
        "unexpected": unexpected,
        "order_match": True,
        "recomputed": computed,
        "summary_consistency": "PASS",
        "events_consistency": "PASS",
        "assistant_outputs_completeness": "PASS",
        "assistant_output_nonempty_rows": len(outputs),
        "assistant_response_rows": len(responses),
        "assistant_finish_reason_counts": dict(sorted(finish_reasons.items())),
        "new_model_activity": {"model_calls": 0, "generation": 0, "endpoint_evaluation": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0},
        "accepted_endpoint": {"success_count": computed["success_count"], "total": 40, "success_rate": computed["success_rate"]},
        "scope": "single seed17; N20; in-pool preliminary; not held-out/generalization/significance",
    }


def audit_repository(repo_root: Path) -> dict[str, Any]:
    audit_path = repo_root / AUDIT_REL
    require(audit_path.is_file(), "Protocol175 audit missing")
    require(sha256_file(audit_path) == P175_AUDIT_SHA256, "Protocol175 committed audit bytes do not match sealed SHA256")
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    require(audit.get("status") == "TASK04_V5_U10_ENDPOINT_FAIL_CLOSED_PROTOCOL175", "Protocol175 historical status changed")
    require(audit.get("failure_classification") == "canonical-output contract violation; not a model-performance conclusion", "Protocol175 failure classification changed")
    expected_audit_hashes = audit.get("artifact_sha256")
    require(isinstance(expected_audit_hashes, dict), "Protocol175 artifact SHA map missing")

    actual_hashes: dict[str, str] = {}
    for name, relative in P175_ARTIFACTS.items():
        path = repo_root / relative
        require(path.is_file(), f"Protocol175 artifact missing: {relative.as_posix()}")
        actual_hash = sha256_file(path)
        audit_key = P175_AUDIT_KEYS[name]
        require(expected_audit_hashes.get(audit_key) == actual_hash, f"Git bytes hash != committed Protocol175 audit binding for {name}")
        if name == "endpoint_result":
            require(actual_hash == P175_RESULT_SHA256, "Protocol175 endpoint-result digest differs from its pinned digest")
        actual_hashes[name] = actual_hash

    frozen_hashes = {}
    for name, (relative, expected) in OTHER_PINNED.items():
        path = repo_root / relative
        require(path.is_file(), f"frozen input missing: {relative.as_posix()}")
        actual_hash = sha256_file(path)
        require(actual_hash == expected, f"frozen input SHA256 mismatch for {name}")
        frozen_hashes[name] = actual_hash

    # Only after all pinned byte checks do we parse endpoint payloads.
    result_path = repo_root / RESULT_REL
    p175_result = json.loads(result_path.read_text(encoding="utf-8"))
    canonical_error = "RuntimeError: endpoint canonical trajectory row count is 41, expected 40"
    require(p175_result.get("canonical_validation_error") == canonical_error, "Protocol175 original online-verifier error changed")
    require(p175_result.get("status") == "TASK04_V5_U10_ENDPOINT_FAIL_CLOSED_PROTOCOL175", "Protocol175 endpoint-result status changed")
    validation = audit.get("canonical_validation", {})
    require(validation.get("status") == "FAIL" and validation.get("error") == canonical_error, "Protocol175 audit canonical-failure observation changed")
    require(validation.get("trajectories_jsonl_nonempty_rows") == 41, "Protocol175 raw trajectory count does not record 41")
    require(validation.get("nontrajectory_event_marker_rows") == 1, "Protocol175 metadata marker observation differs")
    require(validation.get("canonical_identity_rows") == 40 and validation.get("frozen_manifest_rows") == 40, "Protocol175 canonical identity counts differ")
    require(validation.get("unique_identity_rows") == 40 and validation.get("duplicate_keys") == [] and validation.get("missing_keys") == [] and validation.get("unexpected_keys") == [], "Protocol175 identity-set audit differs")
    require(validation.get("canonical_identity_order_matches_manifest") is True, "Protocol175 identity-order audit differs")
    require(p175_result.get("evaluator_started") is True and p175_result.get("evaluator_exit_code") == 0, "Protocol175 evaluator execution status differs")

    summary = json.loads((repo_root / RUN / "summary.json").read_text(encoding="utf-8"))
    manifest = json.loads((repo_root / OTHER_PINNED["frozen_manifest"][0]).read_text(encoding="utf-8"))
    evaluator_text = (repo_root / OTHER_PINNED["frozen_evaluator"][0]).read_text(encoding="utf-8")
    require('_append_fsync(p, {"event": "file_created"}, create=True)' in evaluator_text, "frozen evaluator metadata-marker source contract not found")
    require("results_path = RUN_DIR / \"trajectories.jsonl\"" in evaluator_text, "frozen evaluator results_path binding not found")
    result = adjudicate_payloads(
        manifest,
        (repo_root / RUN / "trajectories.jsonl").read_text(encoding="utf-8"),
        summary,
        (repo_root / RUN / "events.jsonl").read_text(encoding="utf-8"),
        (repo_root / RUN / "assistant_outputs.jsonl").read_text(encoding="utf-8"),
    )
    require(p175_result.get("canonical_trajectory_rows_observed") == 41, "Protocol175 result raw row observation differs")
    require(p175_result.get("summary") == summary, "Protocol175 result embedded summary differs from immutable summary.json")
    old_eval = audit.get("evaluator", {})
    for key in ("completed_trajectories_reported", "expected_trajectories", "model_calls", "parser_failure_count", "runtime_failure_count", "timeout_count", "mean_turns", "raw_summary_success_count", "raw_summary_success_rate"):
        source_key = {
            "completed_trajectories_reported": "completed_trajectories",
            "expected_trajectories": "target_trajectories",
            "raw_summary_success_count": "success_count",
            "raw_summary_success_rate": "success_rate",
        }.get(key, key)
        require(old_eval.get(key) == summary.get(source_key), f"Protocol175 audit evaluator field {key} differs from summary")
    result["protocol175_artifact_sha256"] = actual_hashes
    result["frozen_evaluator_sha256"] = frozen_hashes["frozen_evaluator"]
    result["frozen_manifest_sha256"] = frozen_hashes["frozen_manifest"]
    result["frozen_evaluator_metadata_contract"] = "PASS"
    result["protocol175_audit_consistency"] = "PASS"
    result["protocol175_audit_sha256"] = P175_AUDIT_SHA256
    result["protocol175_result_sha256"] = P175_RESULT_SHA256
    result["protocol178_document_sha256"] = sha256_file(repo_root / "docs/178_TASK04_V5_LR_LOW_ENDPOINT_OFFLINE_ADJUDICATION.md")
    result["protocol178_adjudicator_sha256"] = sha256_file(Path(__file__).resolve())
    result["protocol178_tests_sha256"] = sha256_file(repo_root / "tests/test_task04_v5_endpoint_offline_adjudicator_protocol178.py")
    return result


def write_exclusive_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        dir_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args(argv)
    root = args.repo_root.resolve()
    result_path = root / OUTPUT_REL
    require(not result_path.exists(), "Protocol178 result already exists; refusing overwrite")
    result = audit_repository(root)
    write_exclusive_json(result_path, result)
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
