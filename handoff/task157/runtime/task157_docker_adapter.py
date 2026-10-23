"""Task157-only ownership wrapper for the frozen Task132 Docker adapter."""
from __future__ import annotations

from typing import Any, Mapping

from handoff.task152.runtime.task152_docker_adapter import (
    TASK157_FIXED_ACTION,
    Task152DockerAdapter,
    Task152DockerError,
)


class Task157DockerAdapter(Task152DockerAdapter):
    """Prepare a Task157-owned container configuration without starting Docker."""

    def __init__(self, *, config: Mapping[str, Any], **kwargs: Any):
        value = dict(config)
        if "owner_namespace" in value and value["owner_namespace"] != "task157":
            raise Task152DockerError("Task157 adapter refuses a foreign ownership namespace")
        if ("require_pytest_environment" in value
                and value["require_pytest_environment"] is not True):
            raise Task152DockerError("Task157 requires the frozen pytest environment contract")
        if ("fixed_action" in value
                and value["fixed_action"] != TASK157_FIXED_ACTION):
            raise Task152DockerError("Task157 fixed action differs from its harmless command")
        value["owner_namespace"] = "task157"
        value["require_pytest_environment"] = True
        value["fixed_action"] = TASK157_FIXED_ACTION
        super().__init__(config=value, **kwargs)


__all__ = ["TASK157_FIXED_ACTION", "Task157DockerAdapter"]
