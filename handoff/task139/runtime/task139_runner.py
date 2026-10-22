#!/usr/bin/env python3
"""Task139 engineering-only entrypoint; formal qualification is disabled."""

from __future__ import annotations

import os
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[3]
TASK137_RUNTIME = REPO_ROOT / "handoff/task137/runtime"
if str(TASK137_RUNTIME) not in sys.path:
    sys.path.insert(0, str(TASK137_RUNTIME))

if os.environ.get("RLSD_TASK_QUALIFICATION_NAMESPACE") not in (None, "TASK139"):
    raise SystemExit("Task139 entrypoint refuses a conflicting qualification namespace")
os.environ["RLSD_TASK_QUALIFICATION_NAMESPACE"] = "TASK139"

def main(argv: list[str] | None = None) -> int:
    """Expose only preflight and synthetic E2E; never expose formal launch."""
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Task139 engineering-only verifier replay gates")
    subparsers = parser.add_subparsers(dest="command", required=True)
    preflight = subparsers.add_parser("preflight")
    preflight.add_argument("--index", type=int, choices=[135], required=True)
    preflight.add_argument("--commit", required=True)
    e2e = subparsers.add_parser("e2e")
    e2e.add_argument("--preflight", type=Path, required=True)
    e2e.add_argument("--commit", required=True)
    replay = subparsers.add_parser("replay")
    replay.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.command == "preflight":
        from task137_runner import run_preflight
        try:
            record = run_preflight(args.index, args.commit)
            output = {
                "status": record["status"],
                "task_id": record["task_id"],
                "ordered_index": record["ordered_index"],
                "code_commit": record["code_commit"],
                "receipt_path": record["receipt_path"],
                "receipt_sha256": record["receipt_sha256"],
                "config_sha256": record["config_sha256"],
                "image_id": record["image"]["image_id"],
                "fixed_server_regressions": record["fixed_server_regressions"]["status"],
                "docker_assembly_probe": record["docker_assembly_probe"]["status"],
                "formal_claim_created": False,
            }
            print(json.dumps(output, ensure_ascii=False, sort_keys=True))
            return 0
        except BaseException as exc:
            print(json.dumps({
                "status": "ENGINEERING_GATE_BLOCKED",
                "error_type": type(exc).__name__,
                "formal_claim_created": False,
            }, ensure_ascii=False, sort_keys=True))
            return 1

    if args.command == "replay":
        from task139_readonly_replay import main as replay_main
        return replay_main(["--output", str(args.output)])

    from task137_runner import run_synthetic_e2e
    try:
        result = run_synthetic_e2e(args.preflight, args.commit)
        print(json.dumps({key: result[key] for key in (
            "status", "task_id", "ordered_index", "code_commit", "receipt_path",
            "receipt_sha256", "preflight_sha256", "formal_config_sha256", "image_id",
            "pipeline_status", "phase_sequence", "phase_validation_statuses",
            "event_count", "event_chain_sha256", "summary_sha256",
        )} | {"formal_claim_created": False}, ensure_ascii=False, sort_keys=True))
        return 0
    except BaseException as exc:
        print(json.dumps({
            "status": "ENGINEERING_E2E_BLOCKED",
            "error_type": type(exc).__name__,
            "formal_claim_created": False,
        }, ensure_ascii=False, sort_keys=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
