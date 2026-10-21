#!/usr/bin/env python3
"""Task114 wrapper: prepare and verify the isolated Transformers overlay.

This wrapper delegates the original Task98 SFT-only CLI unchanged. It never
creates a claim itself; dispatch remains subject to the existing one-shot
claim contract and live resource checks.
"""
from __future__ import annotations

import argparse
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK114_ROOT = HERE.parent
HANDOFF = TASK114_ROOT.parent
REPO_ROOT = HANDOFF.parent
BASE_LAUNCHER = HANDOFF / "task98r" / "runtime" / "task98_sft_only_launcher.py"

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from task114_fsdp_v1 import prepare_parent_runtime


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    args, _ = parser.parse_known_args(sys.argv[1:])
    repo_root = args.repo_root.resolve(strict=True)
    prepare_parent_runtime(run_root=args.run_root, repo_root=repo_root)
    if not BASE_LAUNCHER.is_file() or BASE_LAUNCHER.is_symlink():
        raise FileNotFoundError("Task114 could not identify the frozen Task98 SFT-only launcher")
    sys.argv[0] = str(BASE_LAUNCHER)
    runpy.run_path(str(BASE_LAUNCHER), run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
