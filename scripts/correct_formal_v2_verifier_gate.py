#!/usr/bin/env python3
"""Re-evaluate the frozen Formal-v2 candidates under the corrected lifecycle.

This script is deliberately model-free.  It runs only the frozen initial and
final pytest files against fresh read-only SIF processes.  It never creates a
reference solution and never performs a rollout.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run_pytest(
    *,
    apptainer: str,
    sif: Path,
    venv_root: Path,
    python_root: Path,
    test_path: Path,
    timeout: float,
) -> dict[str, object]:
    command = [
        apptainer,
        "exec",
        "--containall",
        "--cleanenv",
        "--bind",
        f"{venv_root}:{venv_root}",
        "--bind",
        f"{python_root}:{python_root}",
        "--bind",
        f"{test_path}:/opt/formal_v2_test.py",
        str(sif),
        str(venv_root / "bin/python"),
        "-m",
        "pytest",
        "-q",
        "/opt/formal_v2_test.py",
    ]
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        return {
            "pass": proc.returncode == 0,
            "returncode": proc.returncode,
            "output_tail": (proc.stdout + proc.stderr)[-1200:],
        }
    except subprocess.TimeoutExpired as exc:
        return {"pass": False, "returncode": None, "timeout": True, "output_tail": str(exc)[-1200:]}


def build_failure_classification(build_log: Path) -> str:
    text = build_log.read_text(encoding="utf-8", errors="ignore") if build_log.is_file() else ""
    lower = text.lower()
    if "docker:" in lower or "failed to retrieve path" in lower:
        return "UNRESOLVED_EXTERNAL_DEPENDENCY"
    if "invalid section" in lower or "could not be split into section" in lower:
        return "CANDIDATE_DEFINITION_INVALID"
    return "TASK_SPECIFIC_RUNTIME_INCOMPATIBILITY"


def find_reference(root: Path) -> Path | None:
    candidates = []
    for path in sorted((root / "solutions").glob("**/*")):
        if not path.is_file() or path.name == "summary.json":
            continue
        if path.suffix in {".sh", ".bash", ".py"} or path.stat().st_mode & 0o111:
            candidates.append(path)
    return candidates[0] if len(candidates) == 1 else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--apptainer", required=True)
    parser.add_argument("--venv-root", type=Path, required=True)
    parser.add_argument("--python-root", type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=90.0)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    rows: list[dict[str, object]] = []
    identity_drift: list[str] = []
    for frozen in manifest["candidates"]:
        task_id = frozen["task_id"]
        root = Path(frozen["source_root"])
        stage = Path(frozen["structural_stage"])
        expected_files = frozen["artifact_hashes"]
        observed = {name: sha256(root / name) for name in expected_files}
        if observed != expected_files:
            identity_drift.append(task_id)

        sif = stage / "container.sif"
        build_pass = sif.is_file()
        row: dict[str, object] = {
            "task_id": task_id,
            "frozen_source_rank": frozen["source_rank"],
            "frozen_identity_hash": frozen["task_identity_sha256"],
            "prior_build_status": frozen["build_status"],
            "current_build_status": "BUILD_PASS" if build_pass else "BUILD_FAILED",
            "identity_hashes_unchanged": observed == expected_files,
            "initial_state_integrity_pass": False,
            "pristine_final_verifier_pass": False,
            "reference_solution_sha256": None,
            "reference_solution_present": False,
            "reference_execution_pass": False,
            "solved_final_verifier_pass": False,
            "sif_sha256": sha256(sif) if build_pass else None,
            "initial_verifier_sha256": expected_files["test_initial_state.py"],
            "final_verifier_sha256": expected_files["test_final_state.py"],
            "no_model_reward_used": True,
            "no_task_specific_repair": True,
        }
        if not row["identity_hashes_unchanged"]:
            row["classification"] = "BLOCKED_IDENTITY_DRIFT"
            rows.append(row)
            continue
        if not build_pass:
            row["classification"] = build_failure_classification(stage / "build.log")
            rows.append(row)
            continue

        initial = run_pytest(
            apptainer=args.apptainer,
            sif=sif,
            venv_root=args.venv_root,
            python_root=args.python_root,
            test_path=stage / "test_initial_state.py",
            timeout=args.timeout,
        )
        pristine_final = run_pytest(
            apptainer=args.apptainer,
            sif=sif,
            venv_root=args.venv_root,
            python_root=args.python_root,
            test_path=stage / "test_final_state.py",
            timeout=args.timeout,
        )
        row["initial_state_integrity_pass"] = bool(initial["pass"])
        row["pristine_final_verifier_pass"] = bool(pristine_final["pass"])
        row["initial_verifier_evidence"] = initial
        row["pristine_final_verifier_evidence"] = pristine_final

        if not initial["pass"]:
            row["classification"] = "INITIAL_STATE_INVALID"
        elif pristine_final["pass"]:
            row["classification"] = "FINAL_VERIFIER_LEAKAGE_OR_ALREADY_SOLVED"
        else:
            reference = find_reference(root)
            if reference is None:
                row["classification"] = "REFERENCE_EXECUTION_INVALID"
            else:
                row["reference_solution_present"] = True
                row["reference_solution_sha256"] = sha256(reference)
                row["classification"] = "REFERENCE_EXECUTION_INVALID"
                row["reference_path"] = str(reference)
        rows.append(row)

    counts: dict[str, int] = {}
    for row in rows:
        key = str(row["classification"])
        counts[key] = counts.get(key, 0) + 1
    output = {
        "schema_version": 2,
        "status": "CORRECTED_VERIFIER_GATE_COMPLETE",
        "frozen_candidate_count": len(rows),
        "identity_drift": identity_drift,
        "aggregate_counts": counts,
        "verifier_valid_count": counts.get("VERIFIER_VALID", 0),
        "model_reward_rollouts": 0,
        "blind_reward_inspected": False,
        "blind_guideline_created": False,
        "optimizer_updates": 0,
        "candidates": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"aggregate_counts": counts, "identity_drift": identity_drift, "output": str(args.output)}, sort_keys=True))


if __name__ == "__main__":
    main()
