#!/usr/bin/env python3
"""Stage and build Task39's frozen primary SIFs without running task tests."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import time
from typing import Any


FILE_MAP = (
    ("environment/container.def", "container.def"),
    ("environment/task.json", "task.json"),
    ("environment/test_initial_state.py", "test_initial_state.py"),
    ("tests/test_final_state.py", "test_final_state.py"),
    ("tests/test_final_state.py", "tests/test_final_state.py"),
    ("instruction.md", "instruction.md"),
    ("task.toml", "task.toml"),
    ("solution/solve.sh", "solution/solve.sh"),
    ("tests/test.sh", "tests/test.sh"),
    ("environment/Dockerfile", "Dockerfile"),
)
PIP_LOCK_TASK_ID = "task_000000_8c253e57"
PIP_LOCK_LINE = "    export PIP_CONSTRAINT=/etc/task39/pip-constraints.txt\n"
BUILD_FLAGS = ("--ignore-subuid", "--fakeroot", "--disable-cache", "--notest")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_sha256(root: Path) -> str:
    """Match formal_v23_clean_pool_qualification.tree_sha256 exactly."""
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def append_jsonl(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def apply_pip_lock_overlay(task_id: str, source_def: str) -> tuple[str, str | None]:
    """Return a build-only definition; canonical source files are untouched."""
    if task_id != PIP_LOCK_TASK_ID:
        return source_def, None
    lines = source_def.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines) if line.strip() == "%post"]
    if len(matches) != 1:
        raise RuntimeError(f"expected one %post section for {task_id}, got {len(matches)}")
    index = matches[0] + 1
    if index < len(lines) and lines[index] == PIP_LOCK_LINE:
        raise RuntimeError("refusing to apply Task39 pip lock overlay twice")
    output = lines[:index] + [PIP_LOCK_LINE] + lines[index:]
    rendered = "".join(output)
    diff = "".join(
        difflib.unified_diff(
            source_def.splitlines(keepends=True),
            rendered.splitlines(keepends=True),
            fromfile="canonical/container.def",
            tofile="task39-build-only/container.def",
        )
    )
    return rendered, diff


def build_argv(apptainer: Path, output: Path, definition: str) -> list[str]:
    return [str(apptainer), "build", *BUILD_FLAGS, str(output), definition]


def load_contract(lock_path: Path, manifest_path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if sha256_file(manifest_path) != lock["source_dataset"]["primary_manifest_sha256"]:
        raise RuntimeError("primary source manifest hash differs from the pre-registration lock")
    if tuple(lock["build_toolchain"]["build_flags"]) != BUILD_FLAGS:
        raise RuntimeError("build flags differ from the pre-registration lock")
    locked = lock["source_dataset"]["primary_tasks"]
    records = manifest["records"]
    if len(locked) != 16 or len(records) != 16:
        raise RuntimeError("Task39 requires exactly 16 locked primary source trees")
    lock_by_id = {row["task_id"]: row for row in locked}
    manifest_by_id = {row["task_id"]: row for row in records}
    if len(lock_by_id) != 16 or len(manifest_by_id) != 16:
        raise RuntimeError("duplicate task IDs in primary lock or manifest")
    if set(lock_by_id) != set(manifest_by_id):
        raise RuntimeError("primary task IDs differ between lock and manifest")
    for task_id, row in lock_by_id.items():
        source_row = manifest_by_id[task_id]
        if row["source_tree_sha256"] != source_row["task_tree_sha256"]:
            raise RuntimeError(f"frozen source-tree hash differs for {task_id}")
    return lock, [manifest_by_id[row["task_id"]] for row in locked]


def stage_tasks(
    *, lock: dict[str, Any], records: list[dict[str, Any]], source_root: Path,
    base_sif: Path, root: Path,
) -> None:
    stage_root = root / "staged"
    stage_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    base_sha = sha256_file(base_sif)
    staged_rows: list[dict[str, Any]] = []
    expected_order = [row["task_id"] for row in lock["source_dataset"]["primary_tasks"]]
    if any((stage_root / task_id).exists() for task_id in expected_order):
        raise FileExistsError("Task39 staging directory already contains a primary task; refusing overwrite")

    for row in records:
        task_id = row["task_id"]
        source = source_root / task_id
        if not source.is_dir():
            raise FileNotFoundError(source)
        actual_tree_sha = tree_sha256(source)
        expected_tree_sha = row["task_tree_sha256"]
        if actual_tree_sha != expected_tree_sha:
            raise RuntimeError(f"source-tree hash mismatch for {task_id}: {actual_tree_sha} != {expected_tree_sha}")

        destination = stage_root / task_id
        destination.mkdir(mode=0o700)
        file_rows: dict[str, dict[str, Any]] = {}
        for source_relative, destination_relative in FILE_MAP:
            source_file = source / source_relative
            target_file = destination / destination_relative
            if not source_file.is_file():
                raise FileNotFoundError(f"required build input missing: {source_file}")
            target_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            source_sha = sha256_file(source_file)
            import shutil
            shutil.copy2(source_file, target_file)
            target_sha = sha256_file(target_file)
            if source_sha != target_sha:
                raise RuntimeError(f"staged file mismatch: {source_file}")
            file_rows[destination_relative] = {
                "source_relative_path": source_relative,
                "bytes": source_file.stat().st_size,
                "sha256": source_sha,
            }

        canonical_def = destination / "container.def"
        original_def_sha = sha256_file(canonical_def)
        build_def_name = "container.def"
        overlay_diff = None
        if task_id == PIP_LOCK_TASK_ID:
            build_def, overlay_diff = apply_pip_lock_overlay(task_id, canonical_def.read_text(encoding="utf-8"))
            task39_def = destination / "container.def.task39"
            task39_def.write_text(build_def, encoding="utf-8")
            os.chmod(task39_def, 0o600)
            overlay_path = root / "evidence" / f"{task_id}.container_def_overlay.patch"
            overlay_path.write_text(overlay_diff, encoding="utf-8")
            os.chmod(overlay_path, 0o600)
            build_def_name = task39_def.name

        base_link = destination / "ubuntu_22.04.sif"
        if base_link.exists() or base_link.is_symlink():
            raise FileExistsError(base_link)
        base_link.symlink_to(base_sif.resolve())
        staged_rows.append({
            "task_id": task_id,
            "ordered_index": int(row["ordered_index"]),
            "source_tree_sha256": actual_tree_sha,
            "canonical_container_def_sha256": original_def_sha,
            "build_definition": build_def_name,
            "build_definition_sha256": sha256_file(destination / build_def_name),
            "build_only_overlay_sha256": hashlib.sha256(overlay_diff.encode()).hexdigest() if overlay_diff else None,
            "base_sif_path": str(base_sif.resolve()),
            "base_sif_sha256": base_sha,
            "files": file_rows,
        })
        print(f"STAGED {task_id} source_tree={actual_tree_sha} build_def={build_def_name}", flush=True)

    atomic_json(root / "evidence" / "staging_manifest.json", {
        "schema": "task39_primary_stage_manifest_v1",
        "task_count": len(staged_rows),
        "source_root": str(source_root),
        "base_sif_path": str(base_sif.resolve()),
        "base_sif_sha256": base_sha,
        "records": staged_rows,
    })


def build_tasks(
    *, lock: dict[str, Any], root: Path, apptainer: Path, helper_root: Path,
    timeout_sec: int,
) -> None:
    stage_manifest_path = root / "evidence" / "staging_manifest.json"
    stage_manifest = json.loads(stage_manifest_path.read_text(encoding="utf-8"))
    if stage_manifest.get("task_count") != 16:
        raise RuntimeError("staging manifest must contain 16 primary tasks")
    sif_root = root / "primary_sif"
    sif_root.mkdir(mode=0o700, exist_ok=True)
    log_root = root / "logs"
    log_root.mkdir(mode=0o700, exist_ok=True)
    build_rows: list[dict[str, Any]] = []
    jsonl = root / "evidence" / "primary_sif_builds.jsonl"
    if jsonl.exists():
        raise FileExistsError("build evidence already exists; refusing a second full SIF build pass")

    for item in stage_manifest["records"]:
        task_id = item["task_id"]
        staged_task = root / "staged" / task_id
        output_sif = sif_root / f"{task_id}.sif"
        log_path = log_root / f"{task_id}.build.log"
        tmp_dir = root / "tmp" / task_id
        if output_sif.exists() or log_path.exists() or tmp_dir.exists():
            raise FileExistsError(f"existing Task39 build artifact for {task_id}; refusing overwrite")
        tmp_dir.mkdir(mode=0o700, parents=True)
        env = os.environ.copy()
        env["PATH"] = ":".join((str(helper_root / "bin"), str(helper_root / "x86_64/utils/bin"), str(helper_root / "x86_64/utils/sbin"), env.get("PATH", "")))
        env["LD_LIBRARY_PATH"] = ":".join(filter(None, (str(helper_root / "x86_64/utils/lib"), env.get("LD_LIBRARY_PATH", ""))))
        env.update({
            "APPTAINER_CACHEDIR": str(root / "cache"),
            "APPTAINER_TMPDIR": str(tmp_dir),
            "TMPDIR": str(tmp_dir),
            "APPTAINER_IGNORE_SUBUID": "1",
            "PYTHONUNBUFFERED": "1",
        })
        argv = build_argv(apptainer, output_sif, item["build_definition"])
        started = time.time()
        with log_path.open("w", encoding="utf-8") as log:
            log.write("$ " + " ".join(shlex.quote(part) for part in argv) + "\n")
            log.flush()
            try:
                proc = subprocess.run(
                    argv, cwd=staged_task, env=env, stdout=log,
                    stderr=subprocess.STDOUT, check=False, timeout=timeout_sec,
                )
                returncode: int | None = proc.returncode
            except subprocess.TimeoutExpired:
                returncode = None
            log.flush()
            os.fsync(log.fileno())
        row: dict[str, Any] = {
            "task_id": task_id,
            "ordered_index": item["ordered_index"],
            "source_tree_sha256": item["source_tree_sha256"],
            "canonical_container_def_sha256": item["canonical_container_def_sha256"],
            "build_definition_sha256": item["build_definition_sha256"],
            "build_only_overlay_sha256": item["build_only_overlay_sha256"],
            "base_sif_sha256": item["base_sif_sha256"],
            "argv": argv,
            "returncode": returncode,
            "log_path": str(log_path),
            "started_at_unix": started,
            "finished_at_unix": time.time(),
            "test_sections_executed": False,
            "model_calls": 0,
            "verifier_calls": 0,
            "rollouts": 0,
        }
        if returncode != 0 or not output_sif.is_file() or output_sif.stat().st_size == 0:
            row["status"] = "BUILD_FAILED"
            append_jsonl(jsonl, row)
            raise RuntimeError(f"SIF build failed for {task_id}; see {log_path}; rc={returncode}")
        row["status"] = "BUILD_PASS"
        row["sif_path"] = str(output_sif)
        row["sif_bytes"] = output_sif.stat().st_size
        row["sif_sha256"] = sha256_file(output_sif)
        build_rows.append(row)
        append_jsonl(jsonl, row)
        print(f"BUILD_PASS {task_id} bytes={row['sif_bytes']} sha256={row['sif_sha256']}", flush=True)

    payload = {
        "schema": "task39_new_primary_sif_manifest_v1",
        "comparison_label": lock["comparison_label"],
        "task_count": len(build_rows),
        "build_flags": list(BUILD_FLAGS),
        "test_sections_executed": False,
        "training_or_evaluation_calls": 0,
        "records": build_rows,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    payload["manifest_sha256"] = hashlib.sha256(canonical).hexdigest()
    atomic_json(root / "evidence" / "new_primary_sif_manifest.json", payload)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("stage", "build"), required=True)
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--primary-manifest", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--base-sif", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--helper-root", type=Path, required=True)
    parser.add_argument("--build-timeout-sec", type=int, default=1800)
    args = parser.parse_args()
    lock, records = load_contract(args.lock, args.primary_manifest)
    if args.source_root.resolve() != Path(lock["source_dataset"]["source_root"]).resolve():
        raise RuntimeError("source root differs from the pre-registration lock")
    toolchain = lock["build_toolchain"]
    if args.apptainer.resolve() != Path(toolchain["apptainer_path"]).resolve():
        raise RuntimeError("Apptainer path differs from the pre-registration lock")
    expected_helper = Path(toolchain["fakeroot_helper_path"]).resolve()
    actual_helper = (args.helper_root.resolve() / "x86_64/utils/bin/fakeroot-sysv").resolve()
    if actual_helper != expected_helper:
        raise RuntimeError("fakeroot helper path differs from the pre-registration lock")
    if sha256_file(args.apptainer.resolve()) != toolchain["apptainer_sha256"]:
        raise RuntimeError("Apptainer binary hash differs from the pre-registration lock")
    if sha256_file(actual_helper) != toolchain["fakeroot_helper_sha256"]:
        raise RuntimeError("fakeroot helper hash differs from the pre-registration lock")
    expected_base_output = args.root.resolve() / "base" / "ubuntu_22.04_task39_v2.sif"
    if args.base_sif.resolve() != expected_base_output:
        raise RuntimeError("Task39 base SIF output path differs from the locked execution plan")
    if args.mode == "stage":
        stage_tasks(
            lock=lock, records=records, source_root=args.source_root.resolve(),
            base_sif=args.base_sif.resolve(), root=args.root.resolve(),
        )
    else:
        build_tasks(
            lock=lock, root=args.root.resolve(), apptainer=args.apptainer.resolve(),
            helper_root=args.helper_root.resolve(), timeout_sec=args.build_timeout_sec,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
