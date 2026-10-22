#!/usr/bin/env python3
"""Read-only replay of the sealed Task130 Pristine artifacts through production validation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "handoff/task130/runtime"))
from task130_runner import GateError, load_contract, sha256_file, validate_stage, write_exclusive_json


def replay(run_root: Path, expected_file: Path, output_path: Path, runtime_dir: Path) -> dict[str, object]:
    expected = json.loads(expected_file.read_text(encoding="utf-8"))
    if expected.get("schema") != "TASK131_TASK130_REPLAY_INPUTS_V1":
        raise GateError("Task131 replay input manifest schema mismatch")
    if str(run_root) != expected.get("task130_run_root"):
        raise GateError("Task130 replay path differs from the frozen input manifest")
    files = expected.get("immutable_files")
    if not isinstance(files, dict) or not files:
        raise GateError("Task130 replay manifest has no immutable input list")

    def verify_inputs() -> dict[str, str]:
        observed: dict[str, str] = {}
        for relative, digest in files.items():
            path = run_root / relative
            if not path.is_file():
                raise GateError(f"sealed Task130 replay input is missing: {relative}")
            observed[relative] = sha256_file(path)
            if observed[relative] != digest:
                raise GateError(f"sealed Task130 replay input SHA256 mismatch: {relative}")
        return observed

    before = verify_inputs()
    if (run_root / "summary.json").exists():
        raise GateError("Task130 unexpectedly has a summary; replay assumptions differ")
    claim = json.loads((run_root / "TASK130_QUALIFICATION_CLAIM.json").read_text(encoding="utf-8"))
    started = json.loads((run_root / "RUN_STARTED.json").read_text(encoding="utf-8"))
    failure = json.loads((run_root / "FAILURE.json").read_text(encoding="utf-8"))
    events = [json.loads(line) for line in (run_root / "events.jsonl").read_text(encoding="utf-8").splitlines() if line]
    if (claim.get("schema") != "TASK130_ENV_QUALIFICATION_CLAIM_V1"
            or claim.get("one_shot") is not True or claim.get("retry") is not False
            or started.get("schema") != "TASK130_RUN_STARTED_V1"
            or failure.get("schema") != "TASK130_FAILURE_V1"
            or failure.get("stage") != "pristine"
            or failure.get("exception_type") != "AttributeError"):
        raise GateError("Task130 immutable terminal status differs from the replay manifest")
    if sum(event.get("event") == "phase_validated" for event in events) != 0:
        raise GateError("Task130 historical events unexpectedly contain a validated phase")
    if [event.get("phase") for event in events if event.get("event") == "phase_started"] != ["pristine"]:
        raise GateError("Task130 historical stage sequence differs from the frozen failure")

    contract = load_contract(runtime_dir)
    validation = validate_stage("pristine", {
        "phase": "pristine",
        "returncode": 0,
        "stop_reason": None,
        "evidence_dir": str(run_root / "runs/pristine/evidence"),
        "logs_dir": str(run_root / "runs/pristine/logs"),
    }, contract)
    if validation.get("status") != "PRISTINE_EXPECTED_NEGATIVE_PASS":
        raise GateError("Task130 read-only evidence replay did not validate the Pristine result")
    if validation.get("verifier", {}).get("reward") != "0":
        raise GateError("Task130 replay reward differs from the sealed Pristine adapter result")
    after = verify_inputs()
    if before != after or (run_root / "summary.json").exists():
        raise GateError("Task130 historical evidence changed during read-only replay")

    return {
        "schema": "TASK131_TASK130_EVIDENCE_REPLAY_V1",
        "status": "PRISTINE_EXPECTED_NEGATIVE_PASS",
        "task130_runner_status": "FAILED / ONE_SHOT_CONSUMED",
        "task130_summary_created": False,
        "task130_phase_validated_event_created": False,
        "formal_claim_created": False,
        "frozen_reference_solution_executed": False,
        "frozen_verifier_reexecuted": False,
        "production_validate_stage_called": True,
        "initial_state_test_counts": {
            "passed": validation["initial_state_tests"]["passed"],
            "failed": validation["initial_state_tests"]["failed"],
            "errors": validation["initial_state_tests"]["errors"],
        },
        "verifier": validation["verifier"],
        "immutable_input_sha256": after,
        "inputs_unchanged": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--runtime-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = replay(args.run_root, args.manifest, args.output, args.runtime_dir)
        args.output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        write_exclusive_json(args.output, result)
        print(json.dumps(result, sort_keys=True, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({
            "schema": "TASK131_TASK130_EVIDENCE_REPLAY_V1",
            "status": "ENGINEERING_GATE_BLOCKED",
            "error_type": type(exc).__name__,
            "reason": str(exc)[:400],
            "formal_claim_created": False,
        }, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
