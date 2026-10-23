#!/usr/bin/env python3
"""Execute one isolated Task137 phase inside the qualified task image."""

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

from task137_contract import classify_initial_state, validate_config
from task137_policy import observe_pristine_path_state


NORMALIZATION = "Excludes mtimes, container ID/hostname, and other ephemeral metadata."


def capability_masks(expected_masks: dict[str, str]) -> dict[str, str]:
    values = {}
    for line in Path("/proc/self/status").read_text().splitlines():
        name, separator, value = line.partition(":")
        if separator and name in {"CapEff", "CapPrm", "CapInh", "CapBnd"}:
            values[name] = int(value.strip(), 16)
    expected = {name: int(value, 16) for name, value in expected_masks.items()}
    if values != expected:
        raise RuntimeError(f"container capability masks violate the frozen restricted contract: {values}")
    return {name: f"0x{value:x}" for name, value in values.items()}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_exclusive(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _command_version(argv: list[str], env: dict[str, str]) -> dict[str, object]:
    executable = shutil.which(argv[0], path=env.get("PATH"))
    if executable is None:
        return {"path": None, "version": None}
    try:
        result = subprocess.run(argv, check=False, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, timeout=5, env=env)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return {"path": executable, "version": None}
    first = result.stdout.splitlines()[0] if result.stdout.splitlines() else ""
    return {"path": executable, "version": first, "returncode": result.returncode}


def snapshot_home(env: dict[str, str], config: dict[str, object]) -> dict[str, object]:
    home = Path("/home/user")
    if not home.is_dir():
        raise RuntimeError("task home directory is missing")
    entries = []
    for path in sorted(home.rglob("*"), key=lambda item: item.relative_to(home).as_posix()):
        info = path.lstat()
        item: dict[str, object] = {
            "relative_path": path.relative_to(home).as_posix(),
            "mode_octal": format(stat.S_IMODE(info.st_mode), "04o"),
        }
        if stat.S_ISDIR(info.st_mode):
            item.update({"type": "directory", "size_bytes": 0})
        elif stat.S_ISREG(info.st_mode):
            item.update({"type": "file", "size_bytes": info.st_size, "sha256": sha256_file(path)})
        elif stat.S_ISLNK(info.st_mode):
            item.update({"type": "symlink", "target_sha256": hashlib.sha256(os.readlink(path).encode()).hexdigest()})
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
    release = {}
    for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            release[key] = value.strip('"')
    task_path_state = observe_pristine_path_state(config)
    if task_path_state.get("status") != "PASS":
        raise RuntimeError("Task137 clean task-output state violates the frozen path contract")
    return {
        "cwd": os.getcwd(), "uid": os.getuid(), "gid": os.getgid(),
        "home_env": os.environ.get("HOME"),
        "effective_capabilities": config["container_identity"]["capabilities"],
        "capability_masks": capability_masks(config["container_identity"]["capability_masks"]),
        "os_release": {key: release.get(key) for key in ("ID", "VERSION_ID")},
        "home_mode_octal": format(stat.S_IMODE(home.stat().st_mode), "04o"),
        "home_entries": entries,
        "tools": {key: _command_version(value, env) for key, value in commands.items()},
        "normalization": NORMALIZATION, "snapshot_schema": "TASK137_HOME_TREE_SNAPSHOT_V1",
        "task_path_state": task_path_state,
    }


def _run_initial_state(config: dict, evidence: Path, env: dict[str, str]) -> None:
    test_file = Path("/task137/test_initial_state.py")
    if sha256_file(test_file) != config["initial_state"]["sha256"]:
        raise RuntimeError("initial-state test SHA mismatch")
    junit, stdout, stderr = (evidence / name for name in (
        "initial_state.junit.xml", "initial_state.stdout.txt", "initial_state.stderr.txt"))
    rc_path = evidence / "initial_state.returncode.txt"
    result = subprocess.run(
        [sys.executable, "-S", "-m", "pytest", str(test_file), "-v", "-p", "no:cacheprovider",
         "--junitxml", str(junit), "--tb=short"], cwd="/home/user", env=env,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=300, check=False,
    )
    write_exclusive(stdout, result.stdout)
    write_exclusive(stderr, result.stderr)
    write_exclusive(rc_path, f"{result.returncode}\n".encode())
    validation = classify_initial_state(
        config=config, junit_xml=junit.read_text(encoding="utf-8") if junit.is_file() else None,
        returncode=result.returncode, stdout=result.stdout.decode("utf-8", errors="replace"),
    )
    write_exclusive(evidence / "initial_state.validation.json",
                    json.dumps(validation, sort_keys=True, separators=(",", ":")).encode() + b"\n")
    if validation.get("status") != "INITIAL_STATE_PASS":
        raise RuntimeError("frozen initial-state tests did not all pass")


def _run_verifier(phase: str, evidence: Path, logs: Path, env: dict[str, str]) -> int:
    config = json.loads(Path("/task137/task_config.json").read_text(encoding="utf-8"))
    adapter = ("task148_verifier_adapter.py"
               if config.get("schema") == "TASK148_TASK_ENV_CONFIG_V1"
               else "task137_verifier_adapter.py")
    result = subprocess.run(
        [sys.executable, "-S", f"/task137/{adapter}", "--phase", phase,
         "--test-file", "/tests/test_final_state.py", "--config", "/task137/task_config.json",
         "--evidence-dir", str(evidence), "--reward-file", str(logs / "verifier" / "reward.txt")],
        cwd="/home/user", env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=620, check=False,
    )
    write_exclusive(evidence / "verifier_adapter.stdout.txt", result.stdout)
    write_exclusive(evidence / "verifier_adapter.stderr.txt", result.stderr)
    write_exclusive(evidence / "verifier_script.returncode.txt", f"{result.returncode}\n".encode())
    return result.returncode


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("pristine", "reference", "reset-01", "reset-02"))
    args = parser.parse_args()
    config = json.loads(Path("/task137/task_config.json").read_text(encoding="utf-8"))
    validate_config(config)
    evidence, logs = Path("/evidence"), Path("/logs")
    evidence.mkdir(parents=True, exist_ok=True)
    (logs / "verifier").mkdir(parents=True, exist_ok=True)
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONPATH": "/task137-pytest-compat:/task137-deps:/task137",
        "PYTHONNOUSERSITE": "1", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1", "LANG": "C.UTF-8",
    }
    snapshot = snapshot_home(env, config)
    write_exclusive(evidence / "initial_snapshot.json",
                    json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode() + b"\n")
    if args.phase in {"pristine", "reference"}:
        _run_initial_state(config, evidence, env)
    if args.phase == "reference":
        solution = Path("/task137-reference/solve.sh")
        if sha256_file(solution) != config["reference"]["sha256"]:
            raise RuntimeError("frozen Reference SHA mismatch")
        mode = format(stat.S_IMODE(solution.stat().st_mode), "03o")
        if mode != config["reference"]["mode_octal"]:
            raise RuntimeError("frozen Reference mode mismatch")
        result = subprocess.run(["bash", str(solution)], cwd="/home/user", env=env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=300, check=False)
        write_exclusive(evidence / "action.returncode.txt", f"{result.returncode}\n".encode())
        write_exclusive(evidence / "action.sha256.txt", f"{config['reference']['sha256']}\n".encode())
        write_exclusive(evidence / "action.mode.txt", f"{mode}\n".encode())
        write_exclusive(evidence / "action.stdout.txt", result.stdout)
        write_exclusive(evidence / "action.stderr.txt", result.stderr)
        if result.returncode != 0:
            raise RuntimeError("frozen Reference returned nonzero")
    if args.phase in {"pristine", "reference"}:
        if _run_verifier(args.phase, evidence, logs, env) != 0:
            raise RuntimeError("Task137 Verifier adapter returned invalid status")
    print(json.dumps({"phase": args.phase, "status": "CONTAINER_PHASE_COMPLETE"}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
