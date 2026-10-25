#!/usr/bin/env python3
"""Bind a fresh v11 gate-fix config to the updated execution checkout."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Any


RUN_ID = "task117-rebuild-c-v11-seed17-five-updates"
DEFAULT_BASE = Path(
    "/mnt/data/ywj/task117-rebuild-c-v11-seed17-five-updates/artifacts/"
    "TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V11.json"
)
TASK_ROOT = Path("/mnt/data/ywj/task117-rebuild-c-v11-seed17-five-updates")
ARTIFACT_ROOT = TASK_ROOT / "artifacts_gatefix"
DEFAULT_OUTPUT = ARTIFACT_ROOT / "TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V11_GATE_FIX.json"
DEFAULT_MANIFEST = ARTIFACT_ROOT / "TASK117_REBUILD_C_V11_GATE_FIX_CONFIG_MANIFEST.json"
RUN_ROOT = TASK_ROOT / "run" / "gatefix" / "runtime"
IPC_PARENT = Path("/mnt/data/ywj/t117rcv11g")
TMP_PARENT = Path("/mnt/data/ywj/t117rtv11g")
CRITIC_OUTPUT_TOKENS = 1024
TEACHER_MICROBATCH_SIZE = 1
STUDENT_BACKWARD_MICROBATCH_SIZE = 1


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


def _git_identity(project_root: Path) -> str:
    commit = subprocess.check_output(
        ["git", "-C", str(project_root), "rev-parse", "HEAD"], text=True
    ).strip()
    if len(commit) != 40 or any(char not in "0123456789abcdef" for char in commit):
        raise ValueError("current checkout does not have a full lowercase Git commit")
    if subprocess.check_output(
        ["git", "-C", str(project_root), "status", "--porcelain"], text=True
    ).strip():
        raise RuntimeError("v11 config must be materialized from a clean, committed checkout")
    return commit


def _write_exclusive_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    old_umask = os.umask(0o077)
    try:
        with path.open("x", encoding="utf-8") as handle:
            json.dump(value, handle, sort_keys=True, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
    finally:
        os.umask(old_umask)
    os.chmod(path, 0o600)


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
    task_root = output_path.parent.parent.resolve(strict=False)
    if task_root != TASK_ROOT.resolve(strict=False) or manifest_path.parent != output_path.parent:
        raise ValueError("v11 config and manifest must stay in the dedicated Task117 v11 artifact root")
    expected_project = task_root / f"code_{commit[:7]}"
    if project_root != expected_project:
        raise ValueError(f"expected v11 checkout at {expected_project}; got {project_root}")
    if output_path.exists() or manifest_path.exists():
        raise FileExistsError("refusing to overwrite a v11 resolved config or manifest")
    for path in (RUN_ROOT, IPC_PARENT, TMP_PARENT):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"refusing to reuse an existing v11 runtime path: {path}")

    base_path = base_path.resolve(strict=True)
    base = json.loads(base_path.read_text(encoding="utf-8"))
    task86 = base.get("task86")
    if not isinstance(task86, dict) or task86.get("training_budget", {}).get("run_id") != RUN_ID:
        raise ValueError("base config is not the existing, unconsumed Task117 v11 configuration")
    base_runtime = task86.get("training_runtime")
    if not isinstance(base_runtime, dict):
        raise ValueError("base v11 config has no frozen Task86 runtime mapping")
    credit = base.get("turn_credit", {})
    if (
        credit.get("critic_max_output_tokens") != CRITIC_OUTPUT_TOKENS
        or credit.get("critic", {}).get("max_tokens_per_trajectory") != CRITIC_OUTPUT_TOKENS
        or credit.get("max_critic_invalid_ratio") != 0.05
    ):
        raise ValueError("v11 must preserve the v9 Critic output budget and fallback threshold")

    old_project = str(task86["project_root"])
    old_task_root = str(base_path.parent.parent.resolve(strict=True))
    old_ipc_parent = str(base_runtime["ipc_parent"])
    old_tmp_parent = str(base_runtime["tmp_parent"])
    config = _rewrite(
        base,
        (
            (old_project, str(project_root)),
            (old_task_root, str(task_root)),
            (old_ipc_parent, str(IPC_PARENT)),
            (old_tmp_parent, str(TMP_PARENT)),
        ),
    )
    task86 = config["task86"]
    runtime = task86["training_runtime"]
    budget = task86["training_budget"]
    task86["execution_commit"] = commit
    task86["project_root"] = str(project_root)
    task86["pythonpath_roots"][0] = str(project_root / "src")
    task86["runtime_root"] = str(RUN_ROOT)
    runtime.update(
        {
            "run_id": RUN_ID,
            "run_root": str(RUN_ROOT),
            "ipc_parent": str(IPC_PARENT),
            "tmp_parent": str(TMP_PARENT),
            "ray_temp_dir": str(IPC_PARENT / "ray"),
        }
    )
    budget["run_id"] = RUN_ID
    config["trainer"]["project_name"] = "task117_rebuild_c_v11_task86_seed17"
    config["trainer"]["run_name"] = "task117_rebuild_c_v11_hindsight_rlsd_seed17"
    config["trainer"]["terminal_rlsd"].update(
        {
            "teacher_forward_microbatch_size": TEACHER_MICROBATCH_SIZE,
            "student_backward_microbatch_size": STUDENT_BACKWARD_MICROBATCH_SIZE,
        }
    )

    bindings = task86.get("source_file_sha256")
    if not isinstance(bindings, dict):
        raise ValueError("v9 config has no source file identity map")
    bindings.pop("task117_v9_launcher", None)
    bindings.pop("task117_v9_prepare", None)
    for key, filename in (
        ("task117_v11_launcher", "task117_rebuild_c_v11_launch.py"),
        ("task117_v11_prepare", "task117_rebuild_c_v11_prepare.py"),
    ):
        path = project_root / "scripts" / filename
        if not path.is_file():
            raise FileNotFoundError(f"v11 source binding is missing: {path}")
        bindings[key] = {"path": str(path), "sha256": _sha256(path)}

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
            raise FileNotFoundError(f"bound source file is missing in v11 checkout: {new_path}")
        binding["path"] = str(new_path)
        binding["sha256"] = _sha256(new_path)

    if budget.get("expected_updates") != 5 or budget.get("expected_rollouts") != 80:
        raise ValueError("v11 changed the frozen 5-update / 80-rollout budget")
    if task86.get("model_path") != "/dev/shm/rlsd_task117_rebuild":
        raise ValueError("v11 changed the reconstructed Task117 initialization model")
    if runtime.get("gpu_ids") != list(range(8)):
        raise ValueError("v11 changed the frozen eight-GPU allocation")
    if config["generator"]["sampling_params"]["max_generate_length"] != 4096:
        raise ValueError("v11 changed the frozen Student generation budget")
    if config["generator"].get("gpu_memory_utilization") != 0.4:
        raise ValueError("v11 changed the frozen Student GPU memory budget")
    if config["turn_credit"].get("condition") != "hierarchical" or config["turn_credit"].get("seed") != 17:
        raise ValueError("v11 changed the frozen method or seed")
    if config["turn_credit"].get("critic", {}).get("gpu_memory_utilization") != 0.5:
        raise ValueError("v11 changed the frozen Critic GPU memory budget")
    if config["trainer"]["terminal_rlsd"].get("enabled") is not True:
        raise ValueError("v11 must keep RLSD enabled")
    if config["trainer"]["terminal_rlsd"].get(
        "student_backward_microbatch_size"
    ) != STUDENT_BACKWARD_MICROBATCH_SIZE:
        raise ValueError("v11 Student backward microbatch size must be one TurnRecord")

    _write_exclusive_json(output_path, config)
    config_sha = _sha256(output_path)
    manifest = {
        "schema": "task117_rebuild_c_v11_gatefix_config_manifest_v1",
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
        "student_backward_microbatch_size": STUDENT_BACKWARD_MICROBATCH_SIZE,
        "teacher_progress_contract": "teacher_scored_microbatch_plus_real_dummy_forward_counts_v1",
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
                "status": "V11_CONFIG_READY",
                "path": str(args.output),
                "sha256": config_sha,
                "manifest": str(args.manifest),
                "manifest_sha256": manifest_sha,
                "execution_commit": config["task86"]["execution_commit"],
                "run_id": RUN_ID,
                "student_backward_microbatch_size": STUDENT_BACKWARD_MICROBATCH_SIZE,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
