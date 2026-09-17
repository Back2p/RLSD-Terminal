#!/usr/bin/env python3
"""Append one machine-readable Task-16 engineering recovery event."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--event", required=True)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--detail", required=True)
    parser.add_argument("--optimizer-updates", type=int, required=True)
    args = parser.parse_args()
    args.ledger.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "event": args.event,
        "scope": args.scope,
        "detail": args.detail,
        "optimizer_updates": args.optimizer_updates,
        "scientific_protocol_changed": False,
    }
    with args.ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")
    print(json.dumps(record, sort_keys=True))


if __name__ == "__main__":
    main()
