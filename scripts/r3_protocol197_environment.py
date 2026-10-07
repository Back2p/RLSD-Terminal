"""Strict validation for the environment sealed by the Protocol197 parent."""

from __future__ import annotations

from collections.abc import Mapping


_TORCHRUN_FIXED_KEYS = frozenset(
    {
        "LOCAL_RANK",
        "RANK",
        "WORLD_SIZE",
        "LOCAL_WORLD_SIZE",
        "GROUP_RANK",
        "GROUP_WORLD_SIZE",
        "ROLE_RANK",
        "ROLE_WORLD_SIZE",
        "ROLE_NAME",
        "MASTER_ADDR",
        "MASTER_PORT",
    }
)


def validate_torchrun_environment(
    expected: Mapping[str, str] | None,
    actual: Mapping[str, str],
    *,
    world_size: int,
) -> dict[str, int]:
    """Require every sealed value to survive torchrun and validate its additions.

    torchrun's elastic rank metadata is the only permitted set of additions.
    Values such as OMP_NUM_THREADS, PYTHONPATH, CUDA visibility, and allocator
    configuration are compared to the actual child environment.
    """

    if not isinstance(expected, Mapping) or not expected:
        raise RuntimeError("Protocol197 child claim has no bound environment")
    if any(not isinstance(key, str) or not isinstance(value, str) for key, value in expected.items()):
        raise RuntimeError("Protocol197 child claim environment is not a string mapping")
    for key, value in expected.items():
        if actual.get(key) != value:
            raise RuntimeError(f"Protocol197 child environment mismatch: {key}")

    unexpected = set(actual) - set(expected) - _TORCHRUN_FIXED_KEYS
    unexpected = {key for key in unexpected if not key.startswith("TORCHELASTIC_")}
    # Darwin adds this locale marker when starting Python children; the pinned
    # production host is Linux, and the marker has no trainer/runtime effect.
    unexpected.discard("__CF_USER_TEXT_ENCODING")
    if unexpected:
        raise RuntimeError(
            "Protocol197 child environment has unbound variables: "
            + ",".join(sorted(unexpected))
        )

    try:
        rank = int(actual["RANK"])
        local_rank = int(actual["LOCAL_RANK"])
        observed_world_size = int(actual["WORLD_SIZE"])
        local_world_size = int(actual["LOCAL_WORLD_SIZE"])
        group_rank = int(actual["GROUP_RANK"])
        group_world_size = int(actual["GROUP_WORLD_SIZE"])
        role_rank = int(actual["ROLE_RANK"])
        role_world_size = int(actual["ROLE_WORLD_SIZE"])
        master_port = int(actual["MASTER_PORT"])
    except (KeyError, TypeError, ValueError) as exc:
        raise RuntimeError("Protocol197 torchrun rank environment is incomplete") from exc
    if (
        actual.get("TORCHELASTIC_RESTART_COUNT") != "0"
        or actual.get("TORCHELASTIC_MAX_RESTARTS") != "0"
    ):
        raise RuntimeError("Protocol197 torchrun restart environment is not one-shot")
    if (
        observed_world_size != world_size
        or local_world_size != world_size
        or group_world_size != 1  # one elastic agent group: this is a single-node job
        or role_world_size != world_size
        or not 0 <= rank < world_size
        or local_rank != rank
        or group_rank != 0
        or role_rank != rank
        or actual.get("ROLE_NAME") != "default"
        or not actual.get("MASTER_ADDR")
        or not 1 <= master_port <= 65535
    ):
        raise RuntimeError("Protocol197 torchrun rank/world environment is invalid")
    return {"rank": rank, "local_rank": local_rank, "world_size": observed_world_size}
