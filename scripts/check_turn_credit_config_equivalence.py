#!/usr/bin/env python3
"""Check that Task-14 arms share one resolved training configuration."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def normalized(payload: dict[str, Any]) -> dict[str, Any]:
    value = json.loads(json.dumps(payload))
    value.get("turn_credit", {}).pop("condition", None)
    trainer = value.get("trainer", {})
    trainer.pop("run_name", None)
    trainer.pop("ckpt_path", None)
    trainer.pop("export_path", None)
    trainer.get("turn_credit", {}).pop("provenance_path", None)
    return value


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if len(args.config) != 3:
        raise ValueError("Task-14 config gate requires baseline, nll_turn, and hindsight")
    payloads = [(Path(path), json.loads(Path(path).read_text(encoding="utf-8"))) for path in args.config]
    baseline = normalized(payloads[0][1])
    mismatches = []
    for path, payload in payloads[1:]:
        if normalized(payload) != baseline:
            mismatches.append(str(path))
    result = {
        "status": "PASS" if not mismatches else "FAIL",
        "configs": [str(path) for path, _ in payloads],
        "mismatches": mismatches,
        "allowed_differences": [
            "turn_credit.condition",
            "trainer.run_name",
            "trainer.ckpt_path",
            "trainer.export_path",
            "trainer.turn_credit.provenance_path",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
