#!/usr/bin/env python3
"""Materialize an independent v8 config with a non-per-turn Critic budget."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Any


RUN_ID = "task117-rebuild-c-v8-seed17-five-updates"
DEFAULT_BASE = Path(
    "/mnt/data/ywj/task117-rebuild-c-v7-seed17-five-updates/artifacts/"
    "TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V7.json"
)
DEFAULT_OUTPUT = Path(
    "/mnt/data/ywj/task117-rebuild-c-v8-seed17-five-updates/artifacts/"
    "TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V8.json"
)
OLD_IPC = "/mnt/data/ywj/t117rcv7"
NEW_IPC = "/mnt/data/ywj/t117rcv8"
OLD_TMP = "/mnt/data/ywj/t117rtv7"
NEW_TMP = "/mnt/data/ywj/t117rtv8"
CRITIC_OUTPUT_TOKENS = 1024


def _git_identity(project_root: Path) -> str:
    commit = subprocess.check_output(
        ["git", "-C", str(project_root), "rev-parse", "HEAD"], text=True
    ).strip()
    if len(commit) != 40 or any(char not in "0123456789abcdef" for char in commit):
        raise ValueError("current checkout does not have a full lowercase Git commit")
    dirty = subprocess.check_output(
        ["git", "-C", str(project_root), "status", "--porcelain"], text=True
    ).strip()
    if dirty:
        raise RuntimeError("v8 config must be materialized from a clean, committed checkout")
    return commit


def _rewrite(value: Any, replacements: tuple[tuple[str, str], ...]) -> Any:
    if isinstance(value, dict):
        return {key: _rewrite(item, replacements) for key, item in value.items()}
    if isinstance(value, list):
        return [_rewrite(item, replacements) for item in value]
    if isinstance(value, str):
        for old, new in replacements:
            value = value.replace(old, new)
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def materialize(
    base_path: Path, output_path: Path, project_root: Path
) -> tuple[dict[str, Any], str]:
    project_root = project_root.resolve(strict=True)
    commit = _git_identity(project_root)
    task_root = output_path.parent.parent.resolve(strict=False)
    expected_project = task_root / f"code_{commit[:7]}"
    if project_root != expected_project:
        raise ValueError(
            "run this materializer from the v8 checkout located at "
            f"{expected_project}; got {project_root}"
        )

    base = json.loads(base_path.read_text(encoding="utf-8"))
    task86 = base.get("task86")
    if not isinstance(task86, dict) or task86.get("training_budget", {}).get("run_id") != (
        "task117-rebuild-c-v7-seed17-five-updates"
    ):
        raise ValueError("base config is not the sealed Task117-Rebuild-C v7 configuration")
    if base.get("turn_credit", {}).get("max_critic_invalid_ratio") != 0.05:
        raise ValueError("v8 must preserve the frozen 0.05 Critic-invalid threshold")
    if base.get("turn_credit", {}).get("critic_max_output_tokens") != 256:
        raise ValueError("base config does not have the expected v7 Critic output ceiling")

    old_task_root = str(base_path.resolve(strict=True).parent.parent)
    old_project = str(task86["project_root"])
    new_task_root = str(task_root)
    replacements = (
        (old_project, str(project_root)),
        (old_task_root, new_task_root),
        (OLD_IPC, NEW_IPC),
        (OLD_TMP, NEW_TMP),
        ("task117-rebuild-c-v7-seed17-five-updates", RUN_ID),
    )
    config = _rewrite(base, replacements)
    task86 = config["task86"]
    runtime = task86["training_runtime"]
    budget = task86["training_budget"]
    task86["execution_commit"] = commit
    task86["project_root"] = str(project_root)
    task86["pythonpath_roots"][0] = str(project_root / "src")
    task86["runtime_root"] = str(task_root / "run" / "runtime")
    runtime.update(
        {
            "run_id": RUN_ID,
            "run_root": str(task_root / "run" / "runtime"),
            "ipc_parent": NEW_IPC,
            "tmp_parent": NEW_TMP,
            "ray_temp_dir": f"{NEW_IPC}/ray",
        }
    )
    budget["run_id"] = RUN_ID
    config["trainer"]["project_name"] = "task117_rebuild_c_v8_task86_seed17"
    config["trainer"]["run_name"] = "task117_rebuild_c_v8_hindsight_rlsd_seed17"
    config["turn_credit"]["critic_max_output_tokens"] = CRITIC_OUTPUT_TOKENS
    config["turn_credit"]["critic"]["max_tokens_per_trajectory"] = CRITIC_OUTPUT_TOKENS

    bindings = task86.get("source_file_sha256")
    if not isinstance(bindings, dict):
        raise ValueError("base config has no source file identity map")
    if "task117_v7_launcher" not in bindings:
        raise ValueError("base config does not bind its Task117 v7 launcher")
    launcher_binding = bindings.pop("task117_v7_launcher")
    bindings["task117_v8_launcher"] = launcher_binding
    for name, binding in bindings.items():
        old_path = Path(binding["path"])
        try:
            relative = old_path.relative_to(project_root)
        except ValueError:
            continue
        if name == "task117_v8_launcher":
            relative = Path("scripts/task117_rebuild_c_v8_launch.py")
        new_path = project_root / relative
        if not new_path.is_file():
            raise FileNotFoundError(f"v8 source binding is missing: {new_path}")
        binding["path"] = str(new_path)
        binding["sha256"] = _sha256(new_path)

    prepare_path = project_root / "scripts/task117_rebuild_c_v8_prepare.py"
    if not prepare_path.is_file():
        raise FileNotFoundError(f"v8 config materializer is missing: {prepare_path}")
    bindings["task117_v8_prepare"] = {
        "path": str(prepare_path),
        "sha256": _sha256(prepare_path),
    }

    if budget.get("expected_updates") != 5 or budget.get("expected_rollouts") != 80:
        raise ValueError("v8 changed the frozen 5-update / 80-rollout budget")
    if task86.get("model_path") != "/dev/shm/rlsd_task117_rebuild":
        raise ValueError("v8 changed the rebuilt Task117 model path")
    if runtime.get("gpu_ids") != list(range(8)):
        raise ValueError("v8 changed the frozen eight-GPU allocation")
    if config["generator"]["sampling_params"]["max_generate_length"] != 4096:
        raise ValueError("v8 changed the Student per-turn generation budget")
    if config["generator"].get("gpu_memory_utilization") != 0.4:
        raise ValueError("v8 changed the frozen Student GPU memory budget")
    if config["turn_credit"].get("condition") != "hierarchical":
        raise ValueError("v8 changed the frozen Hindsight + RLSD condition")
    if config["turn_credit"].get("seed") != 17:
        raise ValueError("v8 changed the frozen training seed")
    if config["turn_credit"].get("critic", {}).get("gpu_memory_utilization") != 0.5:
        raise ValueError("v8 changed the frozen Critic GPU memory budget")
    if config["turn_credit"].get("max_critic_invalid_ratio") != 0.05:
        raise ValueError("v8 changed the frozen Critic quality gate")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite an existing v8 config: {output_path}")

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
                "status": "V8_CONFIG_READY",
                "path": str(args.output),
                "sha256": digest,
                "execution_commit": config["task86"]["execution_commit"],
                "run_id": RUN_ID,
                "critic_max_output_tokens": CRITIC_OUTPUT_TOKENS,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
