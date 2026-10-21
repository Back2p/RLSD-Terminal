from __future__ import annotations

import json
import os
from pathlib import Path
import torch
import torch.distributed as dist
import transformers.trainer as trainer_module

from task114_fsdp_v1 import PATCHED_SHA, sha256_file, verify_active_runtime

identity = verify_active_runtime()
dist.init_process_group(backend="gloo")
try:
    rank = dist.get_rank()
    world = dist.get_world_size()
    value = torch.tensor(rank + 1, dtype=torch.int64)
    dist.all_reduce(value, op=dist.ReduceOp.SUM)
    row = {
        "rank": rank,
        "world_size": world,
        "collective_sum": int(value.item()),
        "trainer_path": str(Path(trainer_module.__file__).resolve()),
        "trainer_sha256": sha256_file(Path(trainer_module.__file__)),
        "fsdp_version": int(os.environ["FSDP_VERSION"]),
        "cuda_initialized": torch.cuda.is_initialized(),
    }
    assert row["trainer_sha256"] == PATCHED_SHA
    assert row["fsdp_version"] == 1
    print("TASK114_RANK_RESULT " + json.dumps(row, sort_keys=True), flush=True)
finally:
    dist.destroy_process_group()
