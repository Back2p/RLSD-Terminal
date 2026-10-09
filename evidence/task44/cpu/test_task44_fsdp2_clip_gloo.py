#!/usr/bin/env python3
"""CPU/Gloo contract test for the exact Task36 FSDP2 clipping helper.

This test loads only the pinned helper source; it never loads a model or CUDA
context.  Expected statistics are computed from an independent canonical
tensor, not from the helper under test.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import math
import os
import socket
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

import torch
import torch.distributed as dist
import torch.multiprocessing as mp
from torch.distributed.device_mesh import DeviceMesh
from torch.distributed.tensor import DTensor, Partial, Replicate, Shard, distribute_tensor


EXPECTED_HELPER_SHA256 = "407d13b497c8efcb257d87489136dba085a9a9fb4585f8e377a452a3b5ede288"
RTOL = 1e-8
ATOL = 1e-10


def load_exact_helper(path: Path):
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != EXPECTED_HELPER_SHA256:
        raise AssertionError(f"pinned fsdp_utils.py SHA mismatch: {actual}")
    spec = importlib.util.spec_from_file_location("task44_pinned_fsdp_utils", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load pinned fsdp_utils.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def canonical_stats(tensors: list[DTensor]) -> tuple[float, float, float]:
    """Compute one copy of each canonical global tensor on rank zero."""
    rank = dist.get_rank()
    for tensor in tensors:
        if any(isinstance(place, Partial) for place in tensor.placements):
            raise RuntimeError(f"Partial placement is not certified: {tensor.placements}")
    canonical = [tensor.full_tensor().to(torch.float64) for tensor in tensors]
    result = torch.zeros(3, dtype=torch.float64)
    if rank == 0:
        a, b = canonical
        result[0] = torch.sum(a * a)
        result[1] = torch.sum(b * b)
        result[2] = torch.sum(a * b)
    dist.broadcast(result, src=0)
    return tuple(float(x) for x in result.tolist())


def expected_from_python(a_values: list[float], b_values: list[float]):
    a2 = sum(x * x for x in a_values)
    b2 = sum(x * x for x in b_values)
    dot = sum(x * y for x, y in zip(a_values, b_values, strict=True))
    return a2, b2, dot


def assert_close(actual: float, expected: float, label: str, rtol=RTOL, atol=ATOL):
    if not math.isclose(actual, expected, rel_tol=rtol, abs_tol=atol):
        raise AssertionError(f"{label}: actual={actual:.17g}, expected={expected:.17g}")


def scalar_value(norm):
    if isinstance(norm, DTensor):
        full = norm.full_tensor()
        return float(full.item())
    return float(norm.item())


def run_case(rank: int, mesh, placements, values_a, values_b, label, clip):
    helper = _HELPER
    a_global = torch.tensor(values_a, dtype=torch.float64)
    b_global = torch.tensor(values_b, dtype=torch.float64)
    a = distribute_tensor(a_global, mesh, placements)
    b = distribute_tensor(b_global, mesh, placements)

    # This path intentionally invokes the production helper on the exact
    # distributed gradient objects.  The helper's device transfer is patched
    # only from CUDA-current-device to the CPU already used by this Gloo test.
    import unittest.mock

    preclip = a + b
    oracle_norm = math.sqrt(sum((x + y) ** 2 for x, y in zip(values_a, values_b, strict=True)))
    with unittest.mock.patch.object(torch.cuda, "current_device", return_value=torch.device("cpu")):
        returned = helper.fsdp2_clip_grad_norm_(
            [SimpleNamespace(grad=preclip), SimpleNamespace(grad=None)], clip
        )
    returned_value = scalar_value(returned)
    assert_close(returned_value, oracle_norm, f"{label}: production clip norm")

    post = preclip.full_tensor().to(torch.float64)
    post_norm = float(torch.linalg.vector_norm(post).item())
    expected_post = oracle_norm * min(1.0, clip / (oracle_norm + 1e-6))
    # The pinned helper's clip coefficient is formed in the gradient dtype;
    # Task44 pre-freezes its production-FP32 comparison tolerance here.
    assert_close(post_norm, expected_post, f"{label}: postclip canonical norm", rtol=1e-5, atol=1e-7)

    sums = canonical_stats([a, b])
    expected = expected_from_python(values_a, values_b)
    for name, got, want in zip(("a2", "b2", "dot"), sums, expected, strict=True):
        assert_close(got, want, f"{label}: canonical {name}")
    if rank == 0:
        print(f"PASS {label} placements={placements} preclip={returned_value:.12g} postclip={post_norm:.12g}", flush=True)


def worker(rank: int, world_size: int, port: int, helper_path: str):
    global _HELPER
    os.environ["MASTER_ADDR"] = "127.0.0.1"
    os.environ["MASTER_PORT"] = str(port)
    dist.init_process_group("gloo", rank=rank, world_size=world_size)
    try:
        _HELPER = load_exact_helper(Path(helper_path))
        mesh1 = DeviceMesh("cpu", torch.arange(4))
        mesh2 = DeviceMesh("cpu", torch.arange(4).reshape(2, 2))
        cases = [
            (mesh1, [Shard(0)], [float(i - 3) for i in range(8)], [0.25 * (i + 1) for i in range(8)], "pure_shard"),
            (mesh1, [Replicate()], [float(i - 3) for i in range(8)], [0.25 * (i + 1) for i in range(8)], "pure_replicate"),
            (mesh2, [Shard(0), Replicate()], [float(i - 3) for i in range(8)], [0.25 * (i + 1) for i in range(8)], "mixed_shard_replicate"),
            (mesh2, [Replicate(), Shard(0)], [float(i - 3) for i in range(8)], [0.25 * (i + 1) for i in range(8)], "mixed_replicate_shard"),
            (mesh2, [Shard(0), Shard(0)], [float(i - 3) for i in range(8)], [0.25 * (i + 1) for i in range(8)], "multidim_shard"),
            (mesh1, [Shard(0)], [float(i - 4) for i in range(10)], [0.125 * (i + 1) for i in range(10)], "uneven_shard"),
        ]
        for mesh, placements, a_values, b_values, label in cases:
            run_case(rank, mesh, placements, a_values, b_values, label, clip=1.0)

        partial = DTensor.from_local(
            torch.tensor([float(rank + 1)], dtype=torch.float64),
            device_mesh=mesh1,
            placements=[Partial()],
            run_check=False,
        )
        try:
            canonical_stats([partial, partial])
        except RuntimeError as exc:
            if "Partial placement is not certified" not in str(exc):
                raise
            if rank == 0:
                print("PASS partial_placement_explicitly_refused", flush=True)
        else:
            raise AssertionError("Partial placement must be reduced or explicitly refused")
        if torch.cuda.is_initialized():
            raise AssertionError("CUDA initialized during CPU/Gloo test")
    finally:
        dist.destroy_process_group()


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--helper", required=True)
    args = parser.parse_args()
    if torch.cuda.is_initialized():
        raise SystemExit("CUDA was already initialized before test")
    mp.spawn(worker, args=(4, free_port(), args.helper), nprocs=4, join=True)
    if torch.cuda.is_initialized():
        raise SystemExit("CUDA initialized by test")
    print("TASK44_A1_GLOO_PRODUCTION_CLIP_PASS cases=6 partial=explicit-refusal cuda_initialized=false", flush=True)


if __name__ == "__main__":
    _HELPER = None
    main()
