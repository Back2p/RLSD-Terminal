#!/usr/bin/env python3
"""Materialize the independent v10 run config from the sealed v9 config."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Any


RUN_ID = "task117-rebuild-c-v10-seed17-five-updates"
DEFAULT_BASE = Path(
    "/mnt/data/ywj/task117-rebuild-c-v9-seed17-five-updates/artifacts/"
    "TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V9_00d5234.json"
)
TASK_ROOT = Path("/mnt/data/ywj/task117-rebuild-c-v10-seed17-five-updates")
DEFAULT_OUTPUT = TASK_ROOT / "artifacts" / "TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V10.json"
IPC_PARENT = Path("/mnt/data/ywj/t117rcv10")
TMP_PARENT = Path("/mnt/data/ywj/t117rtv10")
CRITIC_OUTPUT_TOKENS = 1024
TEACHER_MICROBATCH_SIZE = 1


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
        raise RuntimeError("v10 config must be materialized from a clean, committed checkout")
    return commit


def materialize(base_path: Path, output_path: Path, project_root: Path) -> tuple[dict[str, Any], str]:
    project_root = project_root.resolve(strict=True)
    commit = _git_identity(project_root)
    task_root = output_path.parent.parent.resolve(strict=False)
    expected_project = task_root / f"code_{commit[:7]}"
    if project_root != expected_project:
        raise ValueError(f"expected v10 checkout at {expected_project}; got {project_root}")

    base_path = base_path.resolve(strict=True)
    base = json.loads(base_path.read_text(encoding="utf-8"))
    base_task86 = base.get("task86")
    if not isinstance(base_task86, dict) or base_task86.get("training_budget", {}).get("run_id") != (
        "task117-rebuild-c-v9-seed17-five-updates"
    ):
        raise ValueError("base config is not the sealed Task117-Rebuild-C v9 configuration")
    credit = base.get("turn_credit", {})
    if (
        credit.get("critic_max_output_tokens") != CRITIC_OUTPUT_TOKENS
        or credit.get("critic", {}).get("max_tokens_per_trajectory") != CRITIC_OUTPUT_TOKENS
        or credit.get("max_critic_invalid_ratio") != 0.05
    ):
        raise ValueError("v10 must preserve the v9 Critic output budget and fallback threshold")

    old_task_root = str(base_path.parent.parent.resolve(strict=True))
    old_project = str(base_task86["project_root"])
    config = _rewrite(
        base,
        (
            (old_project, str(project_root)),
            (old_task_root, str(task_root)),
            ("/mnt/data/ywj/t117rcv9", str(IPC_PARENT)),
            ("/mnt/data/ywj/t117rtv9", str(TMP_PARENT)),
            ("task117-rebuild-c-v9-seed17-five-updates", RUN_ID),
        ),
    )
    task86 = config["task86"]
    runtime = task86["training_runtime"]
    budget = task86["training_budget"]
    task86["execution_commit"] = commit
    task86["project_root"] = str(project_root)
    task86["pythonpath_roots"][0] = str(project_root / "src")
    task86["runtime_root"] = str(TASK_ROOT / "run" / "runtime")
    runtime.update(
        {
            "run_id": RUN_ID,
            "run_root": str(TASK_ROOT / "run" / "runtime"),
            "ipc_parent": str(IPC_PARENT),
            "tmp_parent": str(TMP_PARENT),
            "ray_temp_dir": str(IPC_PARENT / "ray"),
        }
    )
    budget["run_id"] = RUN_ID
    config["trainer"]["project_name"] = "task117_rebuild_c_v10_task86_seed17"
    config["trainer"]["run_name"] = "task117_rebuild_c_v10_hindsight_rlsd_seed17"
    config["trainer"]["terminal_rlsd"]["teacher_forward_microbatch_size"] = TEACHER_MICROBATCH_SIZE

    bindings = task86.get("source_file_sha256")
    if not isinstance(bindings, dict):
        raise ValueError("v9 config has no source file identity map")
    for old_key, filename in (
        ("task117_v9_launcher", "task117_rebuild_c_v9_launch.py"),
        ("task117_v9_prepare", "task117_rebuild_c_v9_prepare.py"),
    ):
        bindings.pop(old_key, None)
    for key, filename in (
        ("task117_v10_launcher", "task117_rebuild_c_v10_launch.py"),
        ("task117_v10_prepare", "task117_rebuild_c_v10_prepare.py"),
    ):
        path = project_root / "scripts" / filename
        if not path.is_file():
            raise FileNotFoundError(f"v10 source binding is missing: {path}")
        bindings[key] = {"path": str(path), "sha256": _sha256(path)}

    old_project_path = Path(old_project)
    for name, binding in bindings.items():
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
            raise FileNotFoundError(f"bound source file is missing in v10 checkout: {new_path}")
        binding["path"] = str(new_path)
        binding["sha256"] = _sha256(new_path)

    if budget.get("expected_updates") != 5 or budget.get("expected_rollouts") != 80:
        raise ValueError("v10 changed the frozen 5-update / 80-rollout budget")
    if task86.get("model_path") != "/dev/shm/rlsd_task117_rebuild":
        raise ValueError("v10 changed the reconstructed Task117 initialization model")
    if runtime.get("gpu_ids") != list(range(8)):
        raise ValueError("v10 changed the frozen eight-GPU allocation")
    if config["generator"]["sampling_params"]["max_generate_length"] != 4096:
        raise ValueError("v10 changed the frozen Student generation budget")
    if config["generator"].get("gpu_memory_utilization") != 0.4:
        raise ValueError("v10 changed the frozen Student GPU memory budget")
    if config["turn_credit"].get("condition") != "hierarchical" or config["turn_credit"].get("seed") != 17:
        raise ValueError("v10 changed the frozen method or seed")
    if config["turn_credit"].get("critic", {}).get("gpu_memory_utilization") != 0.5:
        raise ValueError("v10 changed the frozen Critic GPU memory budget")
    if config["trainer"]["terminal_rlsd"].get("enabled") is not True:
        raise ValueError("v10 must keep RLSD enabled")
    if config["trainer"]["terminal_rlsd"].get("teacher_forward_microbatch_size") != TEACHER_MICROBATCH_SIZE:
        raise ValueError("v10 Teacher microbatch size must remain one TurnRecord")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite a v10 config: {output_path}")

    output_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    previous_umask = os.umask(0o077)
    try:
        with output_path.open("x", encoding="utf-8") as handle:
            json.dump(config, handle, sort_keys=True, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
    finally:
        os.umask(previous_umask)
    os.chmod(output_path, 0o600)
    return config, _sha256(output_path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-config", type=Path, default=DEFAULT_BASE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    config, digest = materialize(args.base_config, args.output, args.project_root)
    print(
        json.dumps(
            {
                "status": "V10_CONFIG_READY",
                "path": str(args.output),
                "sha256": digest,
                "execution_commit": config["task86"]["execution_commit"],
                "run_id": RUN_ID,
                "teacher_forward_microbatch_size": TEACHER_MICROBATCH_SIZE,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
