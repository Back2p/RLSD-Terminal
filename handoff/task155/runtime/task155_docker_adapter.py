"""Task155-only ownership wrapper for the frozen Task132 Docker adapter."""
from __future__ import annotations

from typing import Any, Mapping

from handoff.task152.runtime.task152_docker_adapter import (
    TASK155_FIXED_ACTION,
    Task152DockerAdapter,
    Task152DockerError,
)


class Task155DockerAdapter(Task152DockerAdapter):
    """A single Task155-labelled container with the real pytest metadata probe."""

    def __init__(self, *, config: Mapping[str, Any], **kwargs: Any):
        value = dict(config)
        if "owner_namespace" in value and value["owner_namespace"] != "task155":
            raise Task152DockerError("Task155 adapter refuses a foreign ownership namespace")
        if ("require_pytest_environment" in value
                and value["require_pytest_environment"] is not True):
            raise Task152DockerError("Task155 requires the in-container pytest metadata probe")
        if ("fixed_action" in value
                and value["fixed_action"] != TASK155_FIXED_ACTION):
            raise Task152DockerError("Task155 fixed action differs from its harmless command")
        value["owner_namespace"] = "task155"
        value["require_pytest_environment"] = True
        value["fixed_action"] = TASK155_FIXED_ACTION
        super().__init__(config=value, **kwargs)


__all__ = ["TASK155_FIXED_ACTION", "Task155DockerAdapter"]
