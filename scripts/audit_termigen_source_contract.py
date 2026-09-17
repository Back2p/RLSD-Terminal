#!/usr/bin/env python3
"""Read-only contract inventory for the pinned relayed TermiGen source."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from zipfile import ZipFile


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix().encode()
        digest.update(len(rel).to_bytes(8, "big"))
        digest.update(rel)
        digest.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def optional_sha(path: Path) -> str | None:
    return sha256(path) if path.is_file() else None


def witness_files(task: Path) -> list[str]:
    candidates = [
        "solution/solve.sh",
        "solution.sh",
        "reference_solution.sh",
        "reference/solve.sh",
        "oracle/solve.sh",
        "gold/solve.sh",
        "success_trajectory.jsonl",
        "trajectory.jsonl",
    ]
    return [name for name in candidates if (task / name).is_file()]


def zip_contract(zip_path: Path) -> dict[str, object]:
    with ZipFile(zip_path) as archive:
        names = archive.namelist()
    top = {name.split("/", 1)[0] for name in names if name}
    task_yaml = sum(name.endswith("/task.yaml") for name in names)
    run_tests = sum(name.endswith("/run-tests.sh") for name in names)
    solution_like = [
        name for name in names
        if any(token in name.lower() for token in ("/solution/", "/solutions/", "solve.sh", "trajectory", "/oracle/"))
    ]
    return {
        "entry_count": len(names),
        "top_level_directory_count": len(top),
        "task_yaml_count": task_yaml,
        "run_tests_count": run_tests,
        "solution_or_oracle_like_entries": solution_like[:200],
        "solution_or_oracle_like_entry_count": len(solution_like),
        "listing_sha256": hashlib.sha256("\n".join(names).encode()).hexdigest(),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    harbor = args.repo_root / "environments_harbor"
    records: list[dict[str, object]] = []
    top_level_dirs = sorted(p for p in harbor.iterdir() if p.is_dir())
    non_task_top_level_dirs = [
        p.name for p in top_level_dirs
        if p.name == "data" and not (p / "task.toml").exists() and not (p / "instruction.md").exists()
    ]
    counts = {
        "missing_instruction": 0,
        "missing_task_toml": 0,
        "missing_build_recipe": 0,
        "missing_verifier": 0,
        "metadata_complete": 0,
        "shipped_executable_witness": 0,
        "shipped_successful_trajectory": 0,
        "no_witness": 0,
    }
    for task in sorted(p for p in top_level_dirs if p.name not in non_task_top_level_dirs):
        instruction = task / "instruction.md"
        task_toml = task / "task.toml"
        dockerfile = task / "environment" / "Dockerfile"
        root_dockerfile = task / "Dockerfile"
        test_sh = task / "tests" / "test.sh"
        verifier_files = sorted(
            p.relative_to(task).as_posix()
            for p in (task / "tests").rglob("*")
            if p.is_file()
        ) if (task / "tests").is_dir() else []
        env_files = sorted(
            p.relative_to(task).as_posix()
            for p in (task / "environment").rglob("*")
            if p.is_file()
        ) if (task / "environment").is_dir() else []
        witness = witness_files(task)
        has_build = dockerfile.is_file() or root_dockerfile.is_file()
        has_verifier = test_sh.is_file() or bool(verifier_files)
        errors = []
        if not instruction.is_file():
            counts["missing_instruction"] += 1
            errors.append("MISSING_INSTRUCTION")
        if not task_toml.is_file():
            counts["missing_task_toml"] += 1
            errors.append("MISSING_TASK_METADATA")
        if not has_build:
            counts["missing_build_recipe"] += 1
            errors.append("MISSING_BUILD_RECIPE")
        if not has_verifier:
            counts["missing_verifier"] += 1
            errors.append("MISSING_VERIFIER")
        complete = not errors
        if complete:
            counts["metadata_complete"] += 1
        if witness:
            counts["shipped_executable_witness"] += 1
        else:
            counts["no_witness"] += 1
        trajectory = [name for name in witness if "trajectory" in name]
        if trajectory:
            counts["shipped_successful_trajectory"] += 1
        records.append({
            "task_id": task.name,
            "tree_sha256": tree_sha256(task),
            "instruction_sha256": optional_sha(instruction),
            "task_toml_sha256": optional_sha(task_toml),
            "dockerfile_sha256": optional_sha(dockerfile if dockerfile.is_file() else root_dockerfile),
            "test_sh_sha256": optional_sha(test_sh),
            "instruction_exists": instruction.is_file(),
            "task_toml_exists": task_toml.is_file(),
            "build_recipe_exists": has_build,
            "verifier_entrypoint_exists": has_verifier,
            "verifier_files": verifier_files,
            "environment_files": env_files,
            "witness_files": witness,
            "metadata_class": "METADATA_COMPLETE" if complete else errors[0],
            "metadata_complete": complete,
            "witness_available": bool(witness),
        })
    zip_path = args.repo_root / "termigen_env.zip"
    output = {
        "schema_version": 2,
        "status": "TERMIGEN_SOURCE_CONTRACT_AUDIT_NO_TARGET_MODEL",
        "repo_root": str(args.repo_root.resolve()),
        "pinned_commit_observed": os.popen(f"git -C {args.repo_root} rev-parse HEAD").read().strip(),
        "harbor_task_count": len(records),
        "harbor_top_level_directory_count": len(top_level_dirs),
        "non_task_top_level_dirs": non_task_top_level_dirs,
        "counts": counts,
        "zip": {
            "path": str(zip_path),
            "bytes": zip_path.stat().st_size,
            "sha256": sha256(zip_path),
            "contract": zip_contract(zip_path),
        },
        "contract_definitions": {
            "metadata_complete": "instruction.md + task.toml + environment/Dockerfile (or root Dockerfile) + tests/test.sh or a tests implementation file",
            "shipped_executable_witness": "explicit solve/reference/oracle/trajectory artifact at task-level conventional paths; data files named reference/oracle are not counted",
            "upstream_verified_claim": "README/paper claims are recorded as provenance only and are not treated as shipped witness",
            "target_model_reward_rollouts": 0,
            "optimizer_updates": 0,
            "blind_evaluation_trajectories": 0,
        },
        "records": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"harbor_task_count": len(records), **counts}, sort_keys=True))


if __name__ == "__main__":
    main()
