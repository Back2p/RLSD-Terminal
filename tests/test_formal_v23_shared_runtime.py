from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from formal_v22_endless_fresh_runtime_qualify import load_timeout_contract


ROOT = Path(__file__).resolve().parents[1]
APT_RELAY = ROOT / "tools/endless/formal_v23_apt_get_relay.sh"
CURL_RELAY = ROOT / "tools/endless/formal_v22_uv_relay_curl.sh"
EXPECTED_CURL_SHA256 = hashlib.sha256(CURL_RELAY.read_bytes()).hexdigest()


def _run_apt(relay_bin: Path, *argv: str, path: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "FORMAL_V23_RELAY_BIN": str(relay_bin),
        "FORMAL_V23_CURL_SHA256": EXPECTED_CURL_SHA256,
        "PATH": path,
    }
    return subprocess.run(
        [str(relay_bin / "apt-get"), *argv],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_apt_relay_accepts_only_declared_offline_contract(tmp_path: Path) -> None:
    relay_bin = tmp_path / "relay-bin"
    system_bin = tmp_path / "system-bin"
    relay_bin.mkdir()
    system_bin.mkdir()
    shutil.copy2(APT_RELAY, relay_bin / "apt-get")
    shutil.copy2(CURL_RELAY, relay_bin / "curl")
    (relay_bin / "apt-get").chmod(0o755)
    (relay_bin / "curl").chmod(0o755)
    marker = tmp_path / "system-apt-called"
    fake_system_apt = system_bin / "apt-get"
    fake_system_apt.write_text(f"#!/bin/sh\nprintf called > {marker}\nexit 99\n", encoding="utf-8")
    fake_system_apt.chmod(0o755)
    # macOS does not ship the Linux coreutils ``sha256sum`` name; the actual
    # Apptainer image does.  Keep this unit test focused on the relay contract
    # by supplying a local diagnostic equivalent, not by changing the shim.
    fake_sha256sum = system_bin / "sha256sum"
    fake_sha256sum.write_text("#!/bin/sh\n/usr/bin/shasum -a 256 \"$1\"\n", encoding="utf-8")
    fake_sha256sum.chmod(0o755)
    path = f"{relay_bin}:{system_bin}:/usr/bin:/bin"

    assert _run_apt(relay_bin, "update", path=path).returncode == 0
    assert _run_apt(relay_bin, "install", "-y", "curl", path=path).returncode == 0
    assert _run_apt(relay_bin, "install", "curl", path=path).returncode != 0
    assert _run_apt(relay_bin, "update", "--extra", path=path).returncode != 0
    assert not marker.exists(), "relay must never fall through to a system apt-get"


def test_apt_relay_fails_closed_on_tampered_curl(tmp_path: Path) -> None:
    relay_bin = tmp_path / "relay-bin"
    relay_bin.mkdir()
    shutil.copy2(APT_RELAY, relay_bin / "apt-get")
    shutil.copy2(CURL_RELAY, relay_bin / "curl")
    (relay_bin / "apt-get").chmod(0o755)
    (relay_bin / "curl").chmod(0o755)
    (relay_bin / "curl").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    (relay_bin / "curl").chmod(0o755)
    result = _run_apt(relay_bin, "install", "-y", "curl", path=f"{relay_bin}:/usr/bin:/bin")
    assert result.returncode != 0


def test_timeout_contract_uses_task_declaration(tmp_path: Path) -> None:
    task = tmp_path / "task"
    task.mkdir()
    (task / "task.toml").write_text("[verifier]\ntimeout_sec = 300\n", encoding="utf-8")
    contract = load_timeout_contract(task, None)
    assert contract["declared_verifier_timeout_sec"] == 300.0
    assert contract["effective_verifier_timeout_sec"] == 300.0
    assert contract["timeout_source"] == "task.toml:[verifier].timeout_sec"


def test_timeout_contract_requires_explicit_fallback_when_omitted(tmp_path: Path) -> None:
    task = tmp_path / "task"
    task.mkdir()
    (task / "task.toml").write_text("[verifier]\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="no declared verifier.timeout_sec"):
        load_timeout_contract(task, None)
    contract = load_timeout_contract(task, 240.0)
    assert contract["effective_verifier_timeout_sec"] == 240.0
    assert contract["timeout_source"] == "explicit_cli_fallback"
