#!/usr/bin/env python3
"""Run one Task133 qualification phase inside its isolated Docker container."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from typing import Any

from task133_contract import classify_initial_state, validate_config


NORMALIZATION = (
    "Excludes mtimes, container ID/hostname, and other ephemeral metadata."
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_exclusive(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def command_version(argv: list[str], env: dict[str, str]) -> dict[str, Any]:
    executable = shutil.which(argv[0], path=env.get("PATH"))
    if executable is None:
        return {"path": None, "version": None}
    try:
        result = subprocess.run(
            argv, check=False, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, timeout=5, env=env,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return {"path": executable, "version": None}
    first = result.stdout.splitlines()[0] if result.stdout.splitlines() else ""
    return {"path": executable, "version": first, "returncode": result.returncode}


def snapshot_home(env: dict[str, str]) -> dict[str, Any]:
    home = Path("/home/user")
    if not home.is_dir():
        raise RuntimeError("task home directory is missing")
    entries: list[dict[str, Any]] = []
    for path in sorted(home.rglob("*"), key=lambda item: item.relative_to(home).as_posix()):
        relative = path.relative_to(home).as_posix()
        info = path.lstat()
        item: dict[str, Any] = {
            "relative_path": relative,
            "mode_octal": format(stat.S_IMODE(info.st_mode), "04o"),
        }
        if stat.S_ISDIR(info.st_mode):
            item["type"] = "directory"
            item["size_bytes"] = 0
        elif stat.S_ISREG(info.st_mode):
            item["type"] = "file"
            item["size_bytes"] = info.st_size
            item["sha256"] = sha256_file(path)
        elif stat.S_ISLNK(info.st_mode):
            item["type"] = "symlink"
            item["target_sha256"] = hashlib.sha256(os.readlink(path).encode()).hexdigest()
        else:
            raise RuntimeError("unsupported special file under task home")
        entries.append(item)
    commands = {
        "python3": ["python3", "--version"], "pip3": ["pip3", "--version"],
        "pytest": ["python3", "-S", "-m", "pytest", "--version"],
        "bash": ["bash", "--version"], "ps": ["ps", "--version"],
        "pgrep": ["pgrep", "--version"], "jq": ["jq", "--version"],
        "grep": ["grep", "--version"], "awk": ["awk", "--version"],
        "sed": ["sed", "--version"], "wc": ["wc", "--version"],
    }
    tools = {key: command_version(value, env) for key, value in commands.items()}
    release = {}
    for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            release[key] = value.strip('"')
    return {
        "cwd": os.getcwd(), "uid": os.getuid(), "gid": os.getgid(),
        "os_release": {key: release.get(key) for key in ("ID", "VERSION_ID")},
        "home_mode_octal": format(stat.S_IMODE(home.stat().st_mode), "04o"),
        "home_entries": entries, "tools": tools, "normalization": NORMALIZATION,
        "snapshot_schema": "TASK133_HOME_TREE_SNAPSHOT_V1",
        "scope": "recursive /home/user entries plus OS identity, uid/gid, cwd and fixed tool availability/version",
    }


def run_initial_state(config: dict[str, Any], evidence: Path, env: dict[str, str]) -> dict[str, Any]:
    test_file = Path("/task133/test_initial_state.py")
    if sha256_file(test_file) != config["initial_state"]["sha256"]:
        raise RuntimeError("initial-state test identity mismatch")
    junit = evidence / "initial_state.junit.xml"
    stdout = evidence / "initial_state.stdout.txt"
    stderr = evidence / "initial_state.stderr.txt"
    rc_path = evidence / "initial_state.returncode.txt"
    result = subprocess.run(
        [sys.executable, "-S", "-m", "pytest", str(test_file), "-v",
         "-p", "no:cacheprovider", "--junitxml", str(junit), "--tb=short"],
        cwd="/home/user", env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300, check=False,
    )
    write_exclusive(stdout, result.stdout)
    write_exclusive(stderr, result.stderr)
    write_exclusive(rc_path, f"{result.returncode}\n".encode("ascii"))
    xml_text = junit.read_text(encoding="utf-8") if junit.is_file() else None
    validation = classify_initial_state(
        config=config, junit_xml=xml_text, returncode=result.returncode,
        stdout=result.stdout.decode("utf-8", errors="replace"),
    )
    write_exclusive(evidence / "initial_state.validation.json", json.dumps(
        validation, sort_keys=True, separators=(",", ":")
    ).encode() + b"\n")
    if validation.get("status") != "INITIAL_STATE_PASS":
        raise RuntimeError("frozen initial-state tests did not all pass")
    return validation


def run_adapter(phase: str, evidence: Path, logs: Path, env: dict[str, str]) -> int:
    command = [
        sys.executable, "-S", "/task133/task133_verifier_adapter.py",
        "--phase", phase,
        "--test-file", "/tests/test_final_state.py",
        "--config", "/task133/task_config.json",
        "--evidence-dir", str(evidence),
        "--reward-file", str(logs / "verifier" / "reward.txt"),
    ]
    result = subprocess.run(
        command, cwd="/home/user", env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=620, check=False,
    )
    write_exclusive(evidence / "verifier_adapter.stdout.txt", result.stdout)
    write_exclusive(evidence / "verifier_adapter.stderr.txt", result.stderr)
    write_exclusive(evidence / "verifier_script.returncode.txt", f"{result.returncode}\n".encode("ascii"))
    return result.returncode


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("pristine", "reference", "reset-01", "reset-02"))
    args = parser.parse_args()
    phase = args.phase
    config_path = Path("/task133/task_config.json")
    config: dict[str, Any] = json.loads(config_path.read_text(encoding="utf-8"))
    validate_config(config)
    evidence, logs = Path("/evidence"), Path("/logs")
    evidence.mkdir(parents=True, exist_ok=True)
    (logs / "verifier").mkdir(parents=True, exist_ok=True)
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONPATH": "/task133-pytest-compat:/task133-deps:/task133",
        "PYTHONNOUSERSITE": "1", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1", "LANG": "C.UTF-8",
    }
    snapshot = snapshot_home(env)
    write_exclusive(evidence / "initial_snapshot.json", json.dumps(
        snapshot, sort_keys=True, separators=(",", ":")
    ).encode() + b"\n")
    if phase in {"pristine", "reference"}:
        run_initial_state(config, evidence, env)
    if phase == "reference":
        solution = Path("/task133-reference/solve.sh")
        observed_sha = sha256_file(solution)
        observed_mode = format(stat.S_IMODE(solution.stat().st_mode), "03o")
        if (observed_sha != config["reference"]["sha256"]
                or observed_mode != config["reference"]["mode_octal"]):
            raise RuntimeError("frozen Reference identity or protected mode mismatch")
        write_exclusive(evidence / "action.sha256.txt", f"{observed_sha}\n".encode("ascii"))
        write_exclusive(evidence / "action.mode.txt", f"{observed_mode}\n".encode("ascii"))
        action = subprocess.run(
            ["bash", str(solution)], cwd="/home/user", env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=300, check=False,
        )
        write_exclusive(evidence / "action.stdout.txt", action.stdout)
        write_exclusive(evidence / "action.stderr.txt", action.stderr)
        write_exclusive(evidence / "action.returncode.txt", f"{action.returncode}\n".encode("ascii"))
        if action.returncode != 0:
            raise RuntimeError("frozen Reference action returned nonzero")
    if phase in {"pristine", "reference"}:
        adapter_rc = run_adapter(phase, evidence, logs, env)
        if adapter_rc != 0:
            return adapter_rc
    print(json.dumps({"phase": phase, "task_id": config["task_id"], "status": "PHASE_EXECUTION_COMPLETE"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
