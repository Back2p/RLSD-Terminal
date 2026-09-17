#!/usr/bin/env python3
"""Create a Task-16 runtime config without changing frozen scientific fields."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--frozen", type=Path, required=True)
    parser.add_argument("--condition", choices=("baseline", "hindsight", "hierarchical"), required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    cfg = copy.deepcopy(json.loads(args.frozen.read_text(encoding="utf-8")))
    run_dir = args.run_dir.resolve()
    cfg["data"]["train_data"] = [str(args.data.resolve())]
    cfg["trainer"]["ckpt_path"] = str(run_dir / "checkpoints")
    cfg["trainer"]["export_path"] = str(run_dir / "exports")
    # Pinned SkyRL rejects zero even when ckpt_interval=0 disables optimizer
    # checkpoint writes.  Keep the runtime overlay legal; the frozen config
    # and semantic HF export policy remain unchanged.
    cfg["trainer"]["max_ckpts_to_keep"] = 1
    cfg["trainer"]["turn_credit"]["provenance_path"] = str(run_dir / "metrics" / "provenance.jsonl")
    if args.condition == "hierarchical":
        cfg["trainer"].setdefault("terminal_rlsd", {})["evidence_dir"] = str(
            run_dir / "metrics" / "terminal_rlsd_evidence"
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "output": str(args.output.resolve()), "condition": args.condition}))


if __name__ == "__main__":
    main()
