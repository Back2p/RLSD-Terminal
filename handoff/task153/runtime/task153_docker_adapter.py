"""Task153-owned wrapper around the frozen Task132 Docker execution path.

The shared implementation remains behavior-compatible with Task152 by default.
Task153 opts into a new ownership namespace and a required in-container pytest
metadata/import probe before any action or Verifier invocation.
"""
from __future__ import annotations

from typing import Any, Mapping

from handoff.task152.runtime.task152_docker_adapter import (
    TASK153_FIXED_ACTION,
    Task152DockerAdapter,
    Task152DockerError,
)


class Task153DockerAdapter(Task152DockerAdapter):
    """One Task153-only container; Task152 run limits and roots are untouched."""

    def __init__(self, *, config: Mapping[str, Any], **kwargs: Any):
        value = dict(config)
        if "owner_namespace" in value and value["owner_namespace"] != "task153":
            raise Task152DockerError("Task153 adapter refuses a foreign ownership namespace")
        if "require_pytest_environment" in value and value["require_pytest_environment"] is not True:
            raise Task152DockerError("Task153 adapter requires the runtime pytest metadata probe")
        value["owner_namespace"] = "task153"
        value["require_pytest_environment"] = True
        if "fixed_action" in value and value["fixed_action"] != TASK153_FIXED_ACTION:
            raise Task152DockerError("Task153 fixed action differs from its frozen harmless command")
        value["fixed_action"] = TASK153_FIXED_ACTION
        super().__init__(config=value, **kwargs)


__all__ = ["Task153DockerAdapter"]
