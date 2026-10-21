"""Test-only torchrun probe for Task111's real worker initialization path.

This probe uses synthetic run-start/input/claim validators and a model-loader
tripwire. It never loads a model or creates a production claim.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch


def _load_runtime(repo_root: Path):
    for relative in ("handoff/task98/runtime", "handoff/task98r/runtime"):
        path = str(repo_root / relative)
        if path not in sys.path:
            sys.path.insert(0, path)
    import task98_sft_executor as executor
    from task98_sft_executor import SFTPaths
    from task98_executor_common import sha256_file, write_json_exclusive
    return executor, SFTPaths, sha256_file, write_json_exclusive


def _wait_for_file(path: Path, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.is_file():
            return
        time.sleep(0.05)
    raise TimeoutError(f"probe setup did not publish {path.name}")


def _lifecycle_case(repo_root: Path, output_root: Path) -> None:
    import torch
    import torch.distributed as dist

    executor, _, _, _ = _load_runtime(repo_root)
    rank = int(os.environ["RANK"])
    local_rank = int(os.environ["LOCAL_RANK"])
    world = int(os.environ["WORLD_SIZE"])
    owns = False
    result: dict[str, object] = {"case": "lifecycle", "rank": rank, "world_size": world}
    try:
        backend = executor._initialize_task98_process_group(
            torch, dist, rank=rank, local_rank=local_rank, world=world,
            expected_world_size=2,
        )
        owns = True
        if backend != "gloo" or not dist.is_initialized():
            raise AssertionError(f"CPU torchrun did not initialize Gloo: {backend}")
        if dist.get_rank() != rank or dist.get_world_size() != world:
            raise AssertionError("initialized rank/world identity does not match torchrun")
        value = torch.tensor([rank + 1], dtype=torch.int64)
        dist.all_reduce(value)
        if int(value.item()) != 3:
            raise AssertionError(f"Gloo collective returned {value.item()}, expected 3")
        result.update({"backend": backend, "collective_sum": int(value.item()),
                       "init_gate_passed": True})
    finally:
        executor._destroy_task98_process_group(dist, owns=owns)
    if dist.is_initialized():
        raise AssertionError("process group remained initialized after normal worker exit")
    result["destroyed_on_exit"] = True
    output_root.mkdir(parents=True, exist_ok=True)
    (output_root / f"lifecycle_rank{rank}.json").write_text(
        json.dumps(result, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True), flush=True)


def _worker_case(repo_root: Path, output_root: Path, expected_error: str) -> None:
    import torch.distributed as dist

    executor, SFTPaths, sha256_file, write_json_exclusive = _load_runtime(repo_root)
    rank = int(os.environ["RANK"])
    local_rank = int(os.environ["LOCAL_RANK"])
    world = int(os.environ["WORLD_SIZE"])
    run_root = output_root / "synthetic_run_root"
    ready = output_root / "synthetic_run_root_ready"
    if rank == 0:
        run_root.mkdir(mode=0o700, parents=True, exist_ok=False)
        binding = {"source_commit_sha": "b" * 40,
                   "task98_run_root": str(run_root.resolve())}
        consumed_marker = output_root / "synthetic-consumed-marker.json"
        write_json_exclusive(consumed_marker, {
            "status": "SFT_ONLY_CLAIM_CONSUMED", "claim_id": "synthetic-only",
            "claim_sha256": "a" * 64, "source_commit_sha": "b" * 40,
            "run_root": str(run_root.resolve()), "retry": False, "resume": False,
        })
        write_json_exclusive(run_root / executor.SFT_ONLY_RUN_STARTED_NAME, {
            "status": "SFT_ONLY_ATTEMPT_STARTED", "claim_id": "synthetic-only",
            "claim_sha256": "a" * 64,
            "consumed_marker_sha256": sha256_file(consumed_marker),
            "binding": binding, "source_commit_sha": "b" * 40,
        })
        ready.write_text("ready\n", encoding="ascii")
    _wait_for_file(ready)
    paths = SFTPaths(
        dataset=output_root / "synthetic-dataset.jsonl",
        manifest=output_root / "synthetic-manifest.json",
        m0_root=output_root / "synthetic-m0",
        m0_receipt=output_root / "synthetic-m0-receipt.json",
        m0_config=output_root / "synthetic-m0-config.json",
        task86_parent_config=output_root / "synthetic-parent-config.json",
        task98_sft_config=output_root / "synthetic-science-config.json",
        claim_path=output_root / "synthetic-claim.json", run_root=run_root,
    )
    fake_record = {"bindings": {}, "paths": {"m0_root": str(paths.m0_root)},
                   "_dataset_object": object()}
    fake_claim = {"claim_sha256": "a" * 64, "claim_id": "synthetic-only",
                  "source_commit_sha": "b" * 40,
                  "consumed_marker_path": str(output_root / "synthetic-consumed-marker.json")}
    observed: dict[str, object] = {}
    binding = {"source_commit_sha": "b" * 40,
               "task98_run_root": str(run_root.resolve())}
    import task98_sft_only_claim

    def fake_binding(**_kwargs):
        observed["binding_built"] = True
        return binding

    def fake_claim_validation(*_args, **_kwargs):
        observed["claim_validated_before_init"] = True
        return fake_claim

    original_init = getattr(executor, "_initialize_task98_process_group", None)

    def traced_init(*args, **kwargs):
        backend = original_init(*args, **kwargs)
        if not observed.get("claim_validated_before_init"):
            raise AssertionError("process group initialized before the SFT-only claim boundary")
        import torch
        observed.update({"backend": backend, "rank": dist.get_rank(),
                         "world_size": dist.get_world_size(),
                         "is_initialized": dist.is_initialized()})
        value = torch.tensor([rank + 1], dtype=torch.int64)
        dist.all_reduce(value)
        observed["collective_sum"] = int(value.item())
        return backend

    model_loader_patch = patch.object(executor, "load_frozen_m0_with_lora")
    patches = [
        patch.object(executor, "EXPECTED_WORLD_SIZE", 2),
        patch.object(executor, "validate_sft_inputs", return_value=fake_record),
        patch.object(task98_sft_only_claim, "build_sft_only_binding", side_effect=fake_binding),
        patch.object(task98_sft_only_claim, "validate_sft_only_claim", side_effect=fake_claim_validation),
        model_loader_patch,
    ]
    if original_init is not None:
        patches.append(patch.object(executor, "_initialize_task98_process_group",
                                    side_effect=traced_init))
    entered = []
    entered_values = []
    try:
        for item in patches:
            entered.append(item)
            entered_values.append(item.__enter__())
        model_loader = entered_values[4]
        error = ""
        try:
            executor.execute_sft_only_worker(
                paths, repo_root=repo_root.resolve(),
                dependency_manifest=repo_root / "handoff/task110/config/task98_sft_only_dependencies.json",
            )
        except RuntimeError as exc:
            error = str(exc)
        if expected_error not in error:
            raise AssertionError(f"worker error mismatch: {error!r}; expected {expected_error!r}")
        if model_loader.called:
            raise AssertionError("worker crossed the init guard and loaded a model in CPU probe")
        if original_init is not None:
            if observed.get("is_initialized") is not True or observed.get("rank") != rank or observed.get("world_size") != world:
                raise AssertionError(f"worker did not cross the initialized process-group gate: {observed}")
            if observed.get("collective_sum") != 3:
                raise AssertionError(f"worker Gloo collective mismatch: {observed}")
            if observed.get("claim_validated_before_init") is not True:
                raise AssertionError("worker init gate preceded claim validation")
        if dist.is_initialized():
            raise AssertionError("worker exception leaked the default process group")
    finally:
        for item in reversed(entered):
            item.__exit__(None, None, None)
    output_root.mkdir(parents=True, exist_ok=True)
    result = {"case": "actual_execute_sft_worker", "rank": rank,
              "local_rank": local_rank, "torchrun_world_size": world,
              "expected_error_observed": error,
              "worker_process_group_initialized": observed.get("is_initialized") is True,
              "worker_process_group_destroyed_after_error": not dist.is_initialized(),
              "model_loader_called": False,
              "claim_validated_before_init": bool(observed.get("claim_validated_before_init")),
              **observed}
    (output_root / f"worker_rank{rank}.json").write_text(
        json.dumps(result, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True), flush=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--case", choices=("lifecycle", "worker"), required=True)
    parser.add_argument("--expected-error", default="")
    args = parser.parse_args()
    if args.case == "lifecycle":
        _lifecycle_case(args.repo_root.resolve(), args.output_root.resolve())
    else:
        _worker_case(args.repo_root.resolve(), args.output_root.resolve(), args.expected_error)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
