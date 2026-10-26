from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import task39_ac_train_runner as runner


def test_gpu_container_inspection_fails_closed_when_docker_is_unavailable(monkeypatch):
    monkeypatch.setattr(runner.shutil, "which", lambda _: None)
    with pytest.raises(RuntimeError, match="Docker CLI is unavailable"):
        runner._gpu_containers()


def test_gpu_container_inspection_fails_closed_when_docker_ps_is_denied(monkeypatch):
    class Failed:
        returncode = 1
        stdout = ""
        stderr = "permission denied"

    monkeypatch.setattr(runner.shutil, "which", lambda _: "/usr/bin/docker")
    monkeypatch.setattr(runner.subprocess, "run", lambda *args, **kwargs: Failed())
    with pytest.raises(RuntimeError, match="docker ps failed.*permission denied"):
        runner._gpu_containers()
