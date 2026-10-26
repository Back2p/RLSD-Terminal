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


def _idle_gpu_snapshot(*, used_memory=0, utilization=0, compute_apps=None):
    return {
        "devices": [
            {"memory_used_mib": used_memory, "utilization_percent": utilization}
            for _ in range(8)
        ],
        "compute_apps": compute_apps or [],
    }


def test_user_authorized_passive_listener_is_accepted_only_with_idle_gpus():
    allowlist = [{"id": "c1635be4f670", "name": "verl", "reason": "user-confirmed passive listener"}]
    containers = [{"id": "c1635be4f670", "name": "verl", "status": "running", "gpu_device_requests": [{"Count": -1}]}]

    accepted = runner._assert_gpu_allocation_safe(
        _idle_gpu_snapshot(utilization=2), containers, allowlist
    )

    assert accepted[0]["id"] == "c1635be4f670"
    assert accepted[0]["authorization_reason"] == "user-confirmed passive listener"


def test_unlisted_or_mismatched_gpu_container_still_blocks():
    allowlist = [{"id": "c1635be4f670", "name": "verl", "reason": "user-confirmed passive listener"}]
    container = {"id": "0123456789ab", "name": "other", "status": "running"}

    with pytest.raises(RuntimeError, match="conflicting_gpu_containers"):
        runner._assert_gpu_allocation_safe(_idle_gpu_snapshot(), [container], allowlist)


@pytest.mark.parametrize(
    "snapshot",
    [
        _idle_gpu_snapshot(used_memory=1),
        _idle_gpu_snapshot(compute_apps=[{"pid": "42"}]),
        _idle_gpu_snapshot(utilization=11),
    ],
)
def test_passive_listener_exception_never_ignores_live_gpu_activity(snapshot):
    allowlist = [{"id": "c1635be4f670", "name": "verl", "reason": "user-confirmed passive listener"}]
    container = {"id": "c1635be4f670", "name": "verl", "status": "running"}

    with pytest.raises(RuntimeError, match="unoccupied exclusive"):
        runner._assert_gpu_allocation_safe(snapshot, [container], allowlist)


def test_passive_gpu_container_allowlist_rejects_malformed_entries():
    with pytest.raises(ValueError, match="malformed or duplicated"):
        runner._validate_passive_gpu_container_allowlist(
            [{"id": "not-a-container-id", "name": "verl", "reason": "listener"}]
        )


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
