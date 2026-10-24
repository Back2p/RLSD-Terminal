#!/usr/bin/env python3
"""Read-only fixed-server validation for the Task159-P2R-E1 configs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
from typing import Any


EXPECTED_PYTHON = "3.12.14"
EXPECTED_HOST = "lh4090-node031"
SMOKE_RUN_ID = "task159-p2r-e1-c-smoke-seed17-update01"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_config_bindings(config: dict[str, Any]) -> dict[str, str]:
    task86 = config["task86"]
    project_root = Path(task86["project_root"]).resolve(strict=True)
    head = __import__("subprocess").check_output(
        ["git", "-C", str(project_root), "rev-parse", "HEAD"], text=True
    ).strip()
    dirty = __import__("subprocess").check_output(
        ["git", "-C", str(project_root), "status", "--porcelain"], text=True
    ).strip()
    if head != task86["execution_commit"] or dirty:
        raise RuntimeError("resolved config is not bound to the clean frozen execution checkout")
    observed = {}
    for name, binding in task86["source_file_sha256"].items():
        path = Path(binding["path"]).resolve(strict=True)
        digest = sha256_file(path)
        if digest != binding["sha256"]:
            raise RuntimeError(f"resolved config source binding mismatch: {name}")
        observed[name] = digest
    return observed


def validate(config_dir: Path, manifest_path: Path) -> dict[str, Any]:
    if platform.node().split(".")[0] != EXPECTED_HOST:
        raise RuntimeError(f"config validation must run on {EXPECTED_HOST}")
    if sys.version.split()[0] != EXPECTED_PYTHON:
        raise RuntimeError(f"fixed server Python must be {EXPECTED_PYTHON}")
    expected_python = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python").resolve(strict=True)
    if Path(sys.executable).resolve(strict=True) != expected_python:
        raise RuntimeError("config validation must use the frozen rlsd_terminal_runtime08 Python")
    os.environ["CUDA_VISIBLE_DEVICES"] = ""

    manifest_path = manifest_path.resolve(strict=True)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("status") != "CONFIGS_MATERIALIZED_CPU_ONLY_NO_MODEL_LOAD_NO_RUN_ROOT":
        raise RuntimeError("Task159-P2R-E1 config manifest has an unexpected status")
    config_dir = config_dir.resolve(strict=True)
    names = {
        "baseline": "TASK159_P2R_BASELINE_SEED17_RESOLVED.json",
        "hindsight": "TASK159_P2R_HINDSIGHT_SEED17_RESOLVED.json",
        "hierarchical": "TASK159_P2R_HIERARCHICAL_SEED17_RESOLVED.json",
        "c_smoke": "TASK159_P2R_E1_C_SMOKE_SEED17_UPDATE01_RESOLVED.json",
    }
    configs = {}
    source_hashes = {}
    for arm, filename in names.items():
        path = config_dir / filename
        config = json.loads(path.read_text(encoding="utf-8"))
        digest = sha256_file(path)
        expected = (
            manifest["c_smoke_config_sha256"]
            if arm == "c_smoke"
            else manifest["resolved_config_sha256"][arm]
        )
        if digest != expected:
            raise RuntimeError(f"Task159-P2R-E1 {arm} config SHA differs from its manifest")
        source_hashes[arm] = _verify_config_bindings(config)
        configs[arm] = config

        task86 = config["task86"]
        if task86.get("turn_representation_schema") != "task86_sampled_turn_v1":
            raise RuntimeError(f"Task159-P2R-E1 {arm} config is missing the P2R sampled-turn schema")
        if task86.get("model_identity", {}).get("tree_sha256") != manifest["model_identity"]:
            raise RuntimeError(f"Task159-P2R-E1 {arm} model tree identity differs from the manifest")

    conditions = {
        "baseline": ("baseline", False),
        "hindsight": ("hindsight", False),
        "hierarchical": ("hierarchical", True),
    }
    for arm, (condition, rlsd_enabled) in conditions.items():
        config = configs[arm]
        if config["turn_credit"]["condition"] != condition:
            raise RuntimeError(f"Task159-P2R-E1 {arm} top-level method condition mismatch")
        if config["trainer"]["turn_credit"]["condition"] != condition:
            raise RuntimeError(f"Task159-P2R-E1 {arm} Trainer method condition mismatch")
        if bool(config["trainer"]["terminal_rlsd"]["enabled"]) is not rlsd_enabled:
            raise RuntimeError(f"Task159-P2R-E1 {arm} RLSD activation mismatch")

    smoke = configs["c_smoke"]
    task86 = smoke["task86"]
    runtime = task86["smoke_runtime"]
    budget = task86["smoke_budget"]
    if runtime.get("run_id") != SMOKE_RUN_ID or budget.get("run_id") != SMOKE_RUN_ID:
        raise RuntimeError("Task159-P2R-E1 smoke config is not bound to its independent run ID")
    if Path(runtime["run_root"]).exists() or Path(runtime["run_root"]).is_symlink():
        raise RuntimeError("Task159-P2R-E1 run root already exists; no claim may be created")
    for key in ("consumption_marker", "claim_path", "run_started_path"):
        path = Path(runtime[key])
        if path.exists() or path.is_symlink():
            raise RuntimeError(f"Task159-P2R-E1 {key} already exists")

    roots = [Path(value).resolve(strict=True) for value in task86["pythonpath_roots"]]
    project_root = Path(task86["project_root"]).resolve(strict=True)
    if not roots or roots[0] != (project_root / "src").resolve(strict=True):
        raise RuntimeError("Task159-P2R-E1 frozen project src must remain the first worker import root")
    sys.path[:0] = [str(root) for root in roots]
    from omegaconf import OmegaConf
    from skyrl_train.utils import validate_cfg

    validate_results = {}
    for arm, config in configs.items():
        validate_cfg(OmegaConf.create(config))
        validate_results[arm] = "PASS"

    import pyarrow.parquet as pq

    subset_path = Path(task86["training_parquet"]).resolve(strict=True)
    if sha256_file(subset_path) != task86["training_parquet_sha256"]:
        raise RuntimeError("Task159-P2R-E1 update-one subset Parquet SHA mismatch")
    rows = pq.read_table(subset_path).to_pylist()
    from terminal_rlsd.task159_smoke import P2R_E1_SMOKE_RUN_ID, validate_single_update_budget

    budget_result = validate_single_update_budget(
        smoke,
        rows,
        expected_run_id=P2R_E1_SMOKE_RUN_ID,
    )
    try:
        import torch

        if torch.cuda.is_initialized():
            raise RuntimeError("CPU-only config validation unexpectedly initialized CUDA")
        cuda_initialized = torch.cuda.is_initialized()
    except ImportError:
        cuda_initialized = False

    return {
        "schema": "TASK159_P2R_E1_SERVER_CONFIG_VALIDATION_V1",
        "status": "SERVER_SKYRL_VALIDATE_CFG_PASS",
        "host": platform.node(),
        "python": sys.version.split()[0],
        "execution_commit": manifest["execution_commit"],
        "config_sha256": {
            **manifest["resolved_config_sha256"],
            "c_smoke": manifest["c_smoke_config_sha256"],
        },
        "source_bindings_sha256": source_hashes,
        "skyrl_validate_cfg": validate_results,
        "single_update_budget": budget_result,
        "smoke_subset_sha256": sha256_file(subset_path),
        "cuda_initialized": cuda_initialized,
        "ray_initialized": False,
        "model_loaded": False,
        "run_root_created": False,
        "claim_created": False,
        "consumption_marker_created": False,
        "training_started": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config-dir", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(validate(args.config_dir, args.manifest), ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
