from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time

import torch
import torch.distributed as dist

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from r3_sft_run_root import claim_shared_run_root  # noqa: E402


def write_exclusive(path: Path, value: dict[str, object]) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(value, handle, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=("success", "preexisting", "initializer_error"), required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    args = parser.parse_args()

    dist.init_process_group(backend="gloo")
    rank = dist.get_rank()
    assert dist.get_world_size() == 4
    assert not torch.cuda.is_initialized()
    assert "transformers" not in sys.modules

    if rank != 0 and args.scenario == "success":
        # Reproduce the old timing condition: rank zero arrives first and
        # creates the common directory while nonzero ranks arrive later.
        time.sleep(0.2)

    def initialize(run_root: Path) -> None:
        (run_root / "metrics").mkdir()
        (run_root / "exports").mkdir()
        if args.scenario == "initializer_error":
            raise OSError("synthetic rank-zero initialization failure")
        write_exclusive(run_root / "RUN_STARTED.json", {"creator_rank": rank})

    record: dict[str, object]
    try:
        record = claim_shared_run_root(
            args.root,
            rank=rank,
            distributed=dist,
            initialize_root=initialize,
        )
        status = "PASS"
        error = None
    except RuntimeError as exc:
        status = "FAIL_CLOSED"
        error = str(exc)
        record = {}

    write_exclusive(
        args.results / f"rank{rank}.json",
        {"rank": rank, "status": status, "error": error, "record": record},
    )
    dist.destroy_process_group()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
