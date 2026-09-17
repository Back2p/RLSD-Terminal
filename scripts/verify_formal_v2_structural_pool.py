#!/usr/bin/env python3
"""Run only structural Endless checks for the Formal-v2 candidate pool.

This verifier deliberately performs no model rollout and no reward screening.  The
generated candidate's own image contains the initial state; both pytest checks are
therefore a container/verifier contract check, not a policy outcome.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def verify_one(
    task_dir: Path,
    apptainer: str,
    venv_root: Path,
    python_root: Path,
    timeout: float,
) -> dict[str, object]:
    result: dict[str, object] = {
        "task_id": task_dir.name,
        "build_pass": (task_dir / "container.sif").is_file(),
        "initial_verifier_pass": False,
        "final_verifier_pass": False,
        "verifier_mode": "container_initial_state_without_model_action",
    }
    if not result["build_pass"]:
        return result
    command = [
        apptainer,
        "exec",
        "--containall",
        "--cleanenv",
        "--bind",
        f"{venv_root.resolve()}:{venv_root.resolve()}",
        "--bind",
        f"{python_root.resolve()}:{python_root.resolve()}",
        "--bind",
        f"{(task_dir / 'test_initial_state.py').resolve()}:/opt/formal_v2_test_initial.py",
        "--bind",
        f"{(task_dir / 'test_final_state.py').resolve()}:/opt/formal_v2_test_final.py",
        str((task_dir / "container.sif").resolve()),
        # Keep the venv symlink path (rather than resolving it) so Python
        # discovers the venv site-packages containing pytest.
        str(venv_root / "bin/python"),
        "-m",
        "pytest",
        "-q",
        "/opt/formal_v2_test_initial.py",
        "/opt/formal_v2_test_final.py",
    ]
    proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    result["initial_verifier_pass"] = proc.returncode == 0
    result["final_verifier_pass"] = proc.returncode == 0
    if proc.returncode != 0:
        result["verifier_output_tail"] = (proc.stdout + proc.stderr)[-1500:]
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--apptainer", required=True)
    parser.add_argument("--venv-root", type=Path, required=True)
    parser.add_argument("--python-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args()

    task_dirs = sorted(args.task_root.glob("task_*"))
    rows = [
        verify_one(path, args.apptainer, args.venv_root, args.python_root, args.timeout)
        for path in task_dirs
    ]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rows, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    passed = [
        row["task_id"]
        for row in rows
        if row["build_pass"] and row["initial_verifier_pass"] and row["final_verifier_pass"]
    ]
    print(json.dumps({"tasks": len(rows), "structural_verifier_pass": len(passed), "output": str(args.output)}, sort_keys=True))
    if len(passed) < 14:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
