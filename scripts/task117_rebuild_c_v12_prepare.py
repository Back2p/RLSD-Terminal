#!/usr/bin/env python3
"""Materialize an independent, model-free v12 config from the frozen v11 config."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Any


RUN_ID = "task117-rebuild-c-v12-seed17-five-updates"
TASK_ROOT = Path("/mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates")
ARTIFACT_ROOT = TASK_ROOT / "artifacts"
DEFAULT_BASE = Path(
    "/mnt/data/ywj/task117-rebuild-c-v11-seed17-five-updates/artifacts_gatefix/"
    "TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V11_GATE_FIX.json"
)
DEFAULT_OUTPUT = ARTIFACT_ROOT / "TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V12.json"
DEFAULT_MANIFEST = ARTIFACT_ROOT / "TASK117_REBUILD_C_V12_CONFIG_MANIFEST.json"
RUN_ROOT = TASK_ROOT / "run" / "runtime"
IPC_PARENT = Path("/mnt/data/ywj/t117rcv12")
TMP_PARENT = Path("/mnt/data/ywj/t117rtv12")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _rewrite(value: Any, replacements: tuple[tuple[str, str], ...]) -> Any:
    if isinstance(value, dict):
        return {key: _rewrite(item, replacements) for key, item in value.items()}
    if isinstance(value, list):
        return [_rewrite(item, replacements) for item in value]
    if isinstance(value, str):
        for old, new in replacements:
            value = value.replace(old, new)
    return value


def _write_exclusive_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    previous_umask = os.umask(0o077)
    try:
        with path.open("x", encoding="utf-8") as handle:
            json.dump(value, handle, sort_keys=True, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
    finally:
        os.umask(previous_umask)
    os.chmod(path, 0o600)


def _git_identity(project_root: Path) -> str:
    commit = subprocess.check_output(
        ["git", "-C", str(project_root), "rev-parse", "HEAD"], text=True
    ).strip()
    if len(commit) != 40 or any(char not in "0123456789abcdef" for char in commit):
        raise ValueError("v12 execution checkout must have a full lowercase Git commit")
    if subprocess.check_output(
        ["git", "-C", str(project_root), "status", "--porcelain"], text=True
    ).strip():
        raise RuntimeError("v12 config must be materialized from a clean committed checkout")
    return commit


def materialize(
    base_path: Path,
    output_path: Path,
    manifest_path: Path,
    project_root: Path,
) -> tuple[dict[str, Any], str, str]:
    project_root = project_root.resolve(strict=True)
    output_path = output_path.resolve(strict=False)
    manifest_path = manifest_path.resolve(strict=False)
    commit = _git_identity(project_root)
    if project_root != (TASK_ROOT / f"code_{commit[:7]}").resolve(strict=False):
        raise ValueError("v12 execution checkout must use this run's independent code_<commit> path")
    if output_path.parent != ARTIFACT_ROOT or manifest_path.parent != ARTIFACT_ROOT:
        raise ValueError("v12 config and manifest must stay in the independent artifacts directory")
    if output_path.exists() or manifest_path.exists():
        raise FileExistsError("refusing to overwrite any v12 config or manifest")
    for path in (RUN_ROOT, IPC_PARENT, TMP_PARENT):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"refusing to reuse an existing v12 runtime path: {path}")

    base_path = base_path.resolve(strict=True)
    base = json.loads(base_path.read_text(encoding="utf-8"))
    task86 = base.get("task86")
    if not isinstance(task86, dict) or task86.get("training_budget", {}).get("run_id") != (
        "task117-rebuild-c-v11-seed17-five-updates"
    ):
        raise ValueError("base config is not the frozen v11 gate-fix config")
    runtime = task86.get("training_runtime")
    if not isinstance(runtime, dict):
        raise ValueError("frozen v11 config has no training_runtime mapping")
    base_manifest_path = base_path.parent / "TASK117_REBUILD_C_V11_GATE_FIX_CONFIG_MANIFEST.json"
    base_manifest = json.loads(base_manifest_path.read_text(encoding="utf-8"))
    if base_manifest.get("schema") != "task117_rebuild_c_v11_gatefix_config_manifest_v1":
        raise ValueError("base config manifest is not the accepted v11 gate-fix contract")

    old_project = str(task86["project_root"])
    old_task_root = str(base_path.parent.parent.resolve(strict=True))
    old_ipc = str(runtime["ipc_parent"])
    old_tmp = str(runtime["tmp_parent"])
    config = _rewrite(
        base,
        (
            (old_project, str(project_root)),
            (old_task_root, str(TASK_ROOT)),
            (old_ipc, str(IPC_PARENT)),
            (old_tmp, str(TMP_PARENT)),
        ),
    )
    task86 = config["task86"]
    runtime = task86["training_runtime"]
    budget = task86["training_budget"]
    task86.update(
        {
            "execution_commit": commit,
            "project_root": str(project_root),
            "runtime_root": str(RUN_ROOT),
        }
    )
    task86["pythonpath_roots"][0] = str(project_root / "src")
    budget["run_id"] = RUN_ID
    runtime.update(
        {
            "run_id": RUN_ID,
            "run_root": str(RUN_ROOT),
            "ipc_parent": str(IPC_PARENT),
            "tmp_parent": str(TMP_PARENT),
            "ray_temp_dir": str(IPC_PARENT / "ray"),
        }
    )
    config["trainer"]["project_name"] = "task117_rebuild_c_v12_task86_seed17"
    config["trainer"]["run_name"] = "task117_rebuild_c_v12_hindsight_rlsd_seed17"

    bindings = task86.get("source_file_sha256")
    if not isinstance(bindings, dict):
        raise ValueError("frozen config has no source file identity map")
    for key in list(bindings):
        if key.startswith("task117_v11_"):
            bindings.pop(key)
    old_project_path = Path(old_project)
    for binding in bindings.values():
        old_path = Path(binding["path"])
        try:
            relative = old_path.relative_to(project_root)
        except ValueError:
            try:
                relative = old_path.relative_to(old_project_path)
            except ValueError:
                continue
        new_path = project_root / relative
        if not new_path.is_file():
            raise FileNotFoundError(f"v12 bound source file is missing: {new_path}")
        binding["path"] = str(new_path)
        binding["sha256"] = _sha256(new_path)

    for key, filename in (
        ("task117_v12_launcher", "task117_rebuild_c_v12_launch.py"),
        ("task117_v12_prepare", "task117_rebuild_c_v12_prepare.py"),
    ):
        path = project_root / "scripts" / filename
        if not path.is_file():
            raise FileNotFoundError(f"v12 source binding is missing: {path}")
        bindings[key] = {"path": str(path), "sha256": _sha256(path)}

    if budget.get("expected_updates") != 5 or budget.get("expected_rollouts") != 80:
        raise ValueError("v12 changed the frozen 5-update / 80-rollout protocol")
    if task86.get("model_path") != "/dev/shm/rlsd_task117_rebuild":
        raise ValueError("v12 changed the reconstructed SFT initialization path")
    if runtime.get("gpu_ids") != list(range(8)):
        raise ValueError("v12 changed the frozen 8-GPU allocation")

    _write_exclusive_json(output_path, config)
    config_sha = _sha256(output_path)
    manifest = {
        "schema": "task117_rebuild_c_v12_config_manifest_v1",
        "run_id": RUN_ID,
        "execution_commit": commit,
        "resolved_config_path": str(output_path),
        "resolved_config_sha256": config_sha,
        "source_file_sha256": {
            name: binding["sha256"] for name, binding in sorted(bindings.items())
        },
        "model_path": task86["model_path"],
        "training_parquet_sha256": task86["training_parquet_sha256"],
        "schedule_manifest_sha256": task86["schedule_manifest_sha256"],
        "expected_updates": budget["expected_updates"],
        "expected_rollouts": budget["expected_rollouts"],
        "entropy_metric_contract": "sequence_parallel_full_sequence_entropy_diagnostic_v1",
        "claim_created": False,
        "gpu_used": False,
        "model_loaded": False,
    }
    _write_exclusive_json(manifest_path, manifest)
    return config, config_sha, _sha256(manifest_path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-config", type=Path, default=DEFAULT_BASE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    config, config_sha, manifest_sha = materialize(
        args.base_config, args.output, args.manifest, args.project_root
    )
    print(
        json.dumps(
            {
                "status": "V12_CONFIG_READY_CPU_ONLY",
                "resolved_config": str(args.output),
                "resolved_config_sha256": config_sha,
                "manifest": str(args.manifest),
                "manifest_sha256": manifest_sha,
                "execution_commit": config["task86"]["execution_commit"],
                "run_id": RUN_ID,
                "claim_created": False,
                "gpu_used": False,
                "model_loaded": False,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
