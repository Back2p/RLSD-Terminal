#!/usr/bin/env python3
"""CPU-only real Ray/SkyRL-Gym registry and constructor preflight.

This deliberately calls ``skyrl_gym.make`` inside a real local Ray worker, but
never calls the environment's ``init``, ``reset``, ``step``, or ``finalize``.
The TermiGen adapter is therefore constructed as configuration only; no SIF,
Verifier, model, tokenizer, or GPU is started.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any


def _load_config(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict) or not isinstance(value.get("task86"), dict):
        raise ValueError("resolved config must contain the Task86 identity block")
    return value


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--resolved-config", type=Path, required=True)
    args = parser.parse_args()

    # Hide all accelerators before importing Ray, torch, or SkyRL. This probe
    # is a CPU registry/constructor check, not a resource or model smoke test.
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    for key in ("RAY_ADDRESS", "RAY_REDIS_ADDRESS", "RAY_JOB_ID"):
        if os.environ.get(key):
            raise RuntimeError(f"refusing to attach to an existing Ray job: {key}")

    config_path = args.resolved_config.resolve(strict=True)
    config = _load_config(config_path)
    task86 = config["task86"]
    project_root = Path(task86["project_root"]).resolve(strict=True)
    if Path.cwd().resolve(strict=True) != project_root:
        raise RuntimeError("preflight must run from the exact frozen Task159 checkout")

    sys.path.insert(0, str(project_root))
    sys.path.insert(0, str(project_root / "src"))
    from terminal_rlsd.task86_wiring import TASK86_ENV_ENTRY_POINT, TASK86_ENV_ID
    if task86.get("environment_id") != TASK86_ENV_ID:
        raise RuntimeError("resolved config has an unexpected Task86 environment identity")
    if task86.get("environment_entry_point") != TASK86_ENV_ENTRY_POINT:
        raise RuntimeError("resolved config has an unexpected Task86 adapter entry point")

    # The repo's production setup binds this same allowlist to Ray workers.
    from scripts.turn_credit_pilot_train import (
        _bind_ray_init_to_task86,
        _configure_task86_process,
    )

    worker_env = _configure_task86_process(task86)
    # The driver has CUDA_VISIBLE_DEVICES empty.  Ray's explicit worker
    # environment uses the equivalent non-empty sentinel so it satisfies the
    # production allowlist merger while keeping accelerators hidden.
    worker_env["CUDA_VISIBLE_DEVICES"] = "-1"
    import ray

    _bind_ray_init_to_task86(ray, worker_env)

    import pyarrow.parquet as pq

    parquet_path = Path(task86["training_parquet"]).resolve(strict=True)
    parquet_sha256 = _sha256_file(parquet_path)
    if parquet_sha256 != task86["training_parquet_sha256"]:
        raise RuntimeError("frozen Task86 parquet SHA differs from the resolved config")
    table = pq.read_table(parquet_path, columns=["env_class", "extra_info"]).slice(0, 1)
    rows = table.to_pylist()
    if len(rows) != 1 or rows[0].get("env_class") != TASK86_ENV_ID:
        raise RuntimeError("frozen Task86 parquet does not expose the expected first environment row")
    source_info = rows[0].get("extra_info")
    if not isinstance(source_info, dict):
        raise RuntimeError("frozen Task86 parquet row is missing extra_info")
    if "oracle_guideline" not in source_info or not source_info["oracle_guideline"]:
        raise RuntimeError("the teacher-only guideline is absent from the frozen source row")

    info = dict(source_info)
    info.pop("oracle_guideline", None)
    info["runtime_root"] = f"/tmp/task159-registry-probe-{os.getpid()}"
    info["journal_path"] = f"{info['runtime_root']}/probe.jsonl"
    extras = {"extra_info": info, "max_turns": 8}
    env_config = config.get("environment", {}).get("skyrl_gym", {}).get(TASK86_ENV_ID, {})

    @ray.remote(num_cpus=1)
    def construct_actual_registered_environment(
        expected_entry_point: str,
        env_id: str,
        env_config: dict[str, Any],
        extras: dict[str, Any],
    ) -> dict[str, Any]:
        from skyrl_gym.envs import register
        from skyrl_gym.envs.registration import registry
        import skyrl_gym
        import n20_termigen_adapter

        from terminal_rlsd.task86_wiring import register_task86_environment

        entry_point = register_task86_environment(registry=registry, register=register)
        if entry_point != expected_entry_point:
            raise RuntimeError("registered Task86 entry point differs from the frozen identity")
        env = skyrl_gym.make(env_id, env_config=env_config, extras=extras)
        try:
            observed = {
                "registry_entry_point": registry[env_id].entry_point,
                "resolved_class_module": type(env).__module__,
                "resolved_class_name": type(env).__name__,
                "adapter_module": n20_termigen_adapter.__name__,
                "task_identity_matches": env.task_id == extras["extra_info"]["task_id"],
                "horizon": env.max_turns,
                "adapter_not_started": env.adapter is None,
                "guideline_absent_from_adapter_args": "oracle_guideline" not in env._adapter_kwargs,
                "runtime_root_is_probe_path": env._adapter_kwargs["runtime_root"] == extras["extra_info"]["runtime_root"],
                "called_environment_init": False,
                "called_reset_or_step": False,
                "called_verifier": False,
            }
            expected = {
                "registry_entry_point": expected_entry_point,
                "resolved_class_module": "n20_termigen_adapter",
                "resolved_class_name": "N20TermiGenSkyRLEnv",
                "adapter_module": "n20_termigen_adapter",
                "task_identity_matches": True,
                "horizon": 8,
                "adapter_not_started": True,
                "guideline_absent_from_adapter_args": True,
                "runtime_root_is_probe_path": True,
                "called_environment_init": False,
                "called_reset_or_step": False,
                "called_verifier": False,
            }
            if observed != expected:
                raise RuntimeError(f"actual skyrl_gym.make contract mismatch: {observed}")
            return observed
        finally:
            # close() is safe before init: the frozen wrapper only closes an
            # adapter if one has already been started (it has not).
            env.close()

    with tempfile.TemporaryDirectory(prefix="task159-ray-cpu-probe-") as ray_tmp:
        ray.init(
            address="local",
            num_cpus=1,
            num_gpus=0,
            include_dashboard=False,
            _temp_dir=ray_tmp,
            runtime_env={"env_vars": {}},
        )
        try:
            result = ray.get(
                construct_actual_registered_environment.remote(
                    TASK86_ENV_ENTRY_POINT,
                    TASK86_ENV_ID,
                    env_config,
                    extras,
                )
            )
        finally:
            ray.shutdown()

    print(json.dumps({
        "status": "TASK86_REAL_SKYRL_GYM_MAKE_CPU_PREFLIGHT_PASS",
        "execution_commit": task86["execution_commit"],
        "environment_id": TASK86_ENV_ID,
        "environment_entry_point": TASK86_ENV_ENTRY_POINT,
        "probe": result,
        "frozen_parquet_sha256": task86["training_parquet_sha256"],
        "resolved_config_sha256": _sha256_file(config_path),
        "oracle_guideline_content_emitted": False,
        "environment_started": False,
        "verifier_executed": False,
        "model_loaded": False,
        "gpu_used": False,
        "claim_created": False,
        "run_directory_created": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
