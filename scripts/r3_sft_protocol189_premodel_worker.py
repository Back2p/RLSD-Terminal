#!/usr/bin/env python3
"""Exercise the frozen SFT train path up to, but not into, model loading.

This worker is only launched by the Protocol189 model-free coordinator. It
uses the real trainer source and real frozen-input checks, with CPU/Gloo in
place of CUDA/NCCL and an isolated scratch run root. A trace raises immediately
before the trainer's first ``AutoTokenizer.from_pretrained`` call.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import inspect
import json
import os
from pathlib import Path
import sys
import textwrap
from typing import Any


class PremodelBoundaryReached(Exception):
    """Expected sentinel raised before the first frozen-model loader call."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_new_json(path: Path, payload: dict[str, Any]) -> None:
    path = Path(path)
    raw = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def first_model_loader_line(train_function: Any) -> tuple[int, str]:
    source_lines, first_line = inspect.getsourcelines(train_function)
    tree = ast.parse(textwrap.dedent("".join(source_lines)))
    candidates: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        owner = node.func.value
        if not isinstance(owner, ast.Name) or node.func.attr != "from_pretrained":
            continue
        if owner.id in {"AutoTokenizer", "AutoModelForCausalLM"}:
            candidates.append((first_line + node.lineno - 1, owner.id))
    if not candidates:
        raise RuntimeError("trainer source has no explicit frozen model-loader boundary")
    candidates.sort()
    if [name for _, name in candidates[:2]] != ["AutoTokenizer", "AutoModelForCausalLM"]:
        raise RuntimeError(f"unexpected model-loader order: {candidates[:2]}")
    return candidates[0]


def rank_record_path(status_root: Path, rank: int) -> Path:
    return status_root / f"rank{rank}.json"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--status-root", type=Path, required=True)
    parser.add_argument("--scratch-run-root", type=Path, required=True)
    parser.add_argument("--intended-run-root", type=Path, required=True)
    parser.add_argument("--intended-endpoint-root", type=Path, required=True)
    args = parser.parse_args()

    status_root = args.status_root
    scratch_run_root = args.scratch_run_root
    if status_root.is_symlink() or not status_root.is_dir():
        raise RuntimeError("Protocol189 status root must be a regular directory")
    if scratch_run_root.is_symlink() or scratch_run_root.exists():
        raise FileExistsError("Protocol189 dry-run scratch root must be absent")
    if args.intended_run_root.exists() or args.intended_run_root.is_symlink():
        raise FileExistsError("Protocol189 intended training root must be absent")
    if args.intended_endpoint_root.exists() or args.intended_endpoint_root.is_symlink():
        raise FileExistsError("Protocol189 intended endpoint root must be absent")
    if "transformers" in sys.modules:
        raise RuntimeError("Transformers was imported before the dry-run worker guard")

    import torch
    import torch.distributed as dist

    if not dist.is_available() or not dist.is_gloo_available():
        raise RuntimeError("the pinned interpreter lacks CPU/Gloo distributed support")
    if torch.cuda.is_initialized():
        raise RuntimeError("CUDA was initialized before the model-free dry run")

    trainer_path = Path(__file__).resolve().parents[1] / "scripts/r3_train_sft.py"
    sys.path.insert(0, str(trainer_path.parent))
    import r3_train_sft as trainer
    from r3_sft_protocol189_premodel import attach_protocol189_binding

    protocol189_binding = attach_protocol189_binding(trainer)
    trainer.RUN_DIR = scratch_run_root
    trainer.SFT_ENDPOINT_RUN = args.intended_endpoint_root

    backend_calls: list[dict[str, str]] = []
    original_init_process_group = dist.init_process_group

    def init_gloo_in_place_of_nccl(*positional: Any, **kwargs: Any) -> Any:
        requested = kwargs.get("backend")
        if requested != "nccl":
            raise RuntimeError(f"trainer requested unexpected backend: {requested!r}")
        backend_calls.append({"requested": str(requested), "used": "gloo"})
        kwargs["backend"] = "gloo"
        return original_init_process_group(*positional, **kwargs)

    dist.init_process_group = init_gloo_in_place_of_nccl

    cuda_set_device_calls: list[int] = []
    original_cuda_set_device = torch.cuda.set_device

    def block_cuda_device_initialization(device: Any) -> None:
        cuda_set_device_calls.append(int(device))
        if torch.cuda.is_initialized():
            raise RuntimeError("CUDA initialized before the model-load boundary")

    torch.cuda.set_device = block_cuda_device_initialization

    # The real trainer imports the actual pinned Transformers package. These
    # guards make any loader invocation fail before it can touch model files.
    import transformers

    loader_calls = {"tokenizer": 0, "model": 0}
    original_tokenizer_loader = transformers.AutoTokenizer.from_pretrained
    original_model_loader = transformers.AutoModelForCausalLM.from_pretrained

    def forbid_tokenizer_load(*_args: Any, **_kwargs: Any) -> Any:
        loader_calls["tokenizer"] += 1
        raise RuntimeError("tokenizer loader was invoked before the pre-model stop")

    def forbid_model_load(*_args: Any, **_kwargs: Any) -> Any:
        loader_calls["model"] += 1
        raise RuntimeError("Qwen model loader was invoked during the model-free dry run")

    transformers.AutoTokenizer.from_pretrained = forbid_tokenizer_load
    transformers.AutoModelForCausalLM.from_pretrained = forbid_model_load

    original_write_new_json = trainer.write_new_json
    root_claim_paths: list[str] = []

    def redirect_synthetic_run_marker(path: Path, payload: dict[str, Any]) -> None:
        path = Path(path)
        if path != scratch_run_root / "RUN_STARTED.json":
            raise RuntimeError(f"unexpected write on pre-model path: {path}")
        marker = {
            **payload,
            "status": "R3_SFT_PROTOCOL189_PREMODEL_DRYRUN_ROOT_CLAIMED",
            "real_training_run_started": False,
            "model_loads": 0,
            "generation_requests": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
        }
        target = scratch_run_root / "PREMODEL_DRYRUN_ROOT_CLAIMED.json"
        original_write_new_json(target, marker)
        root_claim_paths.append(str(target))

    trainer.write_new_json = redirect_synthetic_run_marker
    boundary_line, boundary_owner = first_model_loader_line(trainer.train)
    train_code = trainer.train.__code__
    boundary_seen = False

    def stop_at_first_loader(frame: Any, event: str, _arg: Any) -> Any:
        nonlocal boundary_seen
        if frame.f_code is train_code and event == "line" and frame.f_lineno == boundary_line:
            boundary_seen = True
            raise PremodelBoundaryReached
        return stop_at_first_loader if frame.f_code is train_code else None

    rank = int(os.environ["RANK"])
    local_rank = int(os.environ["LOCAL_RANK"])
    world_size = int(os.environ["WORLD_SIZE"])
    result: dict[str, Any]
    try:
        if world_size != trainer.GLOBAL_BATCH:
            raise RuntimeError(f"expected {trainer.GLOBAL_BATCH} ranks, got {world_size}")
        sys.settrace(stop_at_first_loader)
        try:
            trainer.train()
        except PremodelBoundaryReached:
            result = {
                "status": "R3_SFT_PROTOCOL189_PREMODEL_BOUNDARY_REACHED",
                "rank": rank,
                "local_rank": local_rank,
                "world_size": world_size,
                "trainer_sha256": trainer.sha_file(trainer_path),
                "protocol189_binding_sha256": sha256_file(
                    Path(trainer.PROTOCOL187_EXECUTION_MANIFEST)
                ),
                "protocol189_binding_status": protocol189_binding.get("status"),
                "first_loader_line": boundary_line,
                "first_loader_owner": boundary_owner,
                "source_boundary_reached": True,
                "run_root_claim_broadcast_passed": True,
                "requested_backend": backend_calls[0]["requested"] if backend_calls else None,
                "actual_backend": backend_calls[0]["used"] if backend_calls else None,
                "cuda_set_device_intercepted": cuda_set_device_calls == [local_rank],
                "cuda_initialized": torch.cuda.is_initialized(),
                "tokenizer_from_pretrained_calls": loader_calls["tokenizer"],
                "qwen_from_pretrained_calls": loader_calls["model"],
                "real_run_started_marker": (scratch_run_root / "RUN_STARTED.json").exists(),
                "synthetic_root_claim_marker": (scratch_run_root / "PREMODEL_DRYRUN_ROOT_CLAIMED.json").is_file(),
                "model_loads": 0,
                "model_forwards": 0,
                "generation_requests": 0,
                "optimizer_updates": 0,
                "critic_calls": 0,
                "teacher_forwards": 0,
                "endpoint_trajectories": 0,
            }
        else:
            raise RuntimeError("trainer returned without reaching the intercepted pre-model boundary")
    except Exception as exc:
        result = {
            "status": "R3_SFT_PROTOCOL189_PREMODEL_WORKER_FAILED",
            "rank": rank,
            "local_rank": local_rank,
            "world_size": world_size,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "first_loader_line": boundary_line,
            "model_loads": 0,
            "model_forwards": 0,
            "generation_requests": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
        }
    finally:
        sys.settrace(None)
        if dist.is_initialized():
            dist.destroy_process_group()
        torch.cuda.set_device = original_cuda_set_device
        dist.init_process_group = original_init_process_group
        trainer.write_new_json = original_write_new_json
        transformers.AutoTokenizer.from_pretrained = original_tokenizer_loader
        transformers.AutoModelForCausalLM.from_pretrained = original_model_loader

    write_new_json(rank_record_path(status_root, rank), result)
    if result["status"] != "R3_SFT_PROTOCOL189_PREMODEL_BOUNDARY_REACHED":
        raise RuntimeError(f"pre-model worker failed: {result}")


if __name__ == "__main__":
    main()
