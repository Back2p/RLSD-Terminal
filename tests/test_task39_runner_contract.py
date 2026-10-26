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


def test_gpu_snapshot_uses_nvidia_smi_supported_gpu_uuid_compute_field(monkeypatch):
    calls = []

    def fake_check_output(argv, *, text):
        calls.append(argv)
        if "--query-gpu=" in argv[1]:
            return "".join(
                f"{index}, {uuid}, 00000000:{index:02X}:00.0, 24576, 0, 0\n"
                for index, uuid in enumerate(runner.GPU_UUIDS)
            )
        return ""

    monkeypatch.setattr(runner.subprocess, "check_output", fake_check_output)
    snapshot = runner._read_gpu_snapshot()
    assert len(snapshot["devices"]) == 8
    assert calls[1][1] == "--query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory"


def test_gpu_snapshot_uses_nvidia_smi_supported_gpu_uuid_compute_field(monkeypatch):
    calls = []

    def fake_check_output(argv, *, text):
        calls.append(argv)
        if "--query-gpu=" in argv[1]:
            return "".join(
                f"{index}, {uuid}, 00000000:{index:02X}:00.0, 24576, 0, 0\n"
                for index, uuid in enumerate(runner.GPU_UUIDS)
            )
        return ""

    monkeypatch.setattr(runner.subprocess, "check_output", fake_check_output)
    snapshot = runner._read_gpu_snapshot()
    assert len(snapshot["devices"]) == 8
    assert calls[1][1] == "--query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory"
