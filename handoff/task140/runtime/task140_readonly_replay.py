#!/usr/bin/env python3
"""Task140-scoped, read-only replay of immutable Task138 Pristine evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
current_namespace = os.environ.get("RLSD_TASK_QUALIFICATION_NAMESPACE")
if current_namespace not in (None, "TASK140"):
    raise SystemExit("Task140 replay refuses a conflicting qualification namespace")
os.environ["RLSD_TASK_QUALIFICATION_NAMESPACE"] = "TASK140"
TASK139_RUNTIME = REPO_ROOT / "handoff/task139/runtime"
if str(TASK139_RUNTIME) not in sys.path:
    sys.path.insert(0, str(TASK139_RUNTIME))

import task139_readonly_replay as task139_replay

TASK140_STATE_ROOT = Path("/mnt/data/ywj/task140_overnight_20261023")


class ReplayBlocked(RuntimeError):
    pass


def _write_task140_only(path: Path, data: bytes) -> None:
    root = TASK140_STATE_ROOT.resolve()
    resolved = path.resolve()
    if not resolved.is_relative_to(root) or resolved == root:
        raise ReplayBlocked("Task140 replay output must stay below the independent Task140 root")
    if not path.parent.is_dir():
        raise ReplayBlocked("Task140 replay parent must already exist")
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def replay_task138() -> dict[str, Any]:
    """Call the Task139 production replay logic; never write to Task138."""
    result = task139_replay.replay(
        task139_replay.TASK138_ROOT,
        task139_replay.TASK138_PREFLIGHT_ROOT,
    )
    if (result.get("status") != "TASK139_HISTORICAL_PRISTINE_REPLAY_PASS"
            or result.get("task138_modified") is not False
            or result.get("task138_reward_written") is not False
            or result.get("task138_summary_present") is not False
            or result.get("task138_original_status") != "FAILED / ONE_SHOT_CONSUMED"):
        raise ReplayBlocked("Task138 read-only replay did not satisfy the sealed invariants")
    result = dict(result)
    result["schema"] = "TASK140_TASK138_READONLY_REPLAY_V1"
    result["status"] = "TASK140_HISTORICAL_PRISTINE_REPLAY_PASS"
    result["replay_scope"] = (
        "Task140 pre-Claim engineering replay; Task138 remains FAILED / ONE_SHOT_CONSUMED"
    )
    result["task140_formal_claim_created"] = False
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Task140 immutable Task138 evidence replay")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args(argv)
    try:
        import task137_runner as shared_runner
        shared_runner.core.verify_git_identity(shared_runner.REPO_ROOT, args.commit)
        result = replay_task138()
        identity = shared_runner.runtime_identity()
        result["code_commit"] = args.commit
        result["runtime_identity_sha256"] = identity["identity_sha256"]
    except Exception as exc:
        result = {
            "schema": "TASK140_TASK138_READONLY_REPLAY_V1",
            "status": "REPLAY_BLOCKED",
            "reason_type": type(exc).__name__,
            "formal_claim_created": False,
            "task138_modified": False,
        }
        status = 1
    else:
        status = 0
    encoded = (json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    _write_task140_only(args.output, encoded)
    print(json.dumps({
        "status": result["status"],
        "output_sha256": hashlib.sha256(encoded).hexdigest(),
        "formal_claim_created": False,
        "task138_modified": False,
    }, sort_keys=True))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
