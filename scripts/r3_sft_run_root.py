"""Fail-closed, rank-zero ownership for one shared distributed run root.

This module intentionally has no Torch dependency. The caller supplies the
already-initialized distributed collective so the same function can be tested
with CPU/Gloo and used by the pinned CUDA/NCCL training path.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Protocol


class ObjectCollective(Protocol):
    def broadcast_object_list(self, object_list: list[object], *, src: int) -> None: ...

    def barrier(self) -> None: ...


class RunRootClaimError(RuntimeError):
    """The rank-zero output-root claim failed and was broadcast to every rank."""


def claim_shared_run_root(
    run_dir: Path,
    *,
    rank: int,
    distributed: ObjectCollective,
    initialize_root: Callable[[Path], None],
) -> dict[str, object]:
    """Let rank zero exclusively create/initialize a root, then broadcast status.

    All ranks must call this after joining the same process group. A failed
    initializer leaves its partial root in place for forensic inspection; this
    function never removes files or treats an existing root as resumable.
    """
    run_dir = Path(run_dir)
    claim: list[object] = [None]
    if rank == 0:
        try:
            if run_dir.is_symlink() or run_dir.exists():
                raise FileExistsError(f"R3 SFT output already exists; refusing resume/overwrite: {run_dir}")
            run_dir.mkdir(parents=True, exist_ok=False)
            initialize_root(run_dir)
            claim[0] = {"ok": True}
        except Exception as exc:
            claim[0] = {
                "ok": False,
                "error_type": type(exc).__name__,
                "error": str(exc),
            }

    distributed.broadcast_object_list(claim, src=0)
    result = claim[0]
    if not isinstance(result, dict) or result.get("ok") is not True:
        if not isinstance(result, dict):
            raise RunRootClaimError("R3 run-root claim broadcast returned an invalid record")
        raise RunRootClaimError(
            "R3 run-root claim failed on rank 0: "
            f"{result.get('error_type', 'UnknownError')}: {result.get('error', '')}"
        )

    distributed.barrier()
    return result
