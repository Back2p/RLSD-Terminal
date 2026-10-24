#!/usr/bin/env python3
"""Create isolated Task159-P2R A/B/C and C one-update smoke configs.

This is a CPU-only preclaim materializer. It never creates run/IPC roots,
claims, consumption markers, Ray sessions, checkpoints, or model processes.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any, Mapping


P1_CONFIGS = {
    "baseline": (
        "TASK159_BASELINE_SEED17_RESOLVED.json",
        "92da858875862313d87bac5b608848f65cb9a77863a5a872c735af365446a7a2",
    ),
    "hindsight": (
        "TASK159_HINDSIGHT_SEED17_RESOLVED.json",
        "1b52e873a4de04a18205618cb6b5d7ca4c9ea82281a0617b7a56c6c8fd5a57a0",
    ),
    "hierarchical": (
        "TASK159_HIERARCHICAL_SEED17_RESOLVED.json",
        "4e27ffc69f0751a9b8dbd7595b7b59ad6371ac42fdc94a950234eafcf0c7557a",
    ),
}
P1_EXECUTION_COMMIT = "af6e2bfc192d080672000fe1eccd9ab1790a0906"
P1_PROJECT_ROOT = "/mnt/data/ywj/task159_p1_seed17_20261024/project"
P1_RUN_ROOT = "/mnt/data/ywj/task159_p1_seed17_20261024/runs/seed17"
P2R_RUN_ROOT = "/mnt/data/ywj/task159_p2re1_seed17_20261024/runs/seed17"
SMOKE_RUN_ID = "task159-p2r-e1-c-smoke-seed17-update01"
SMOKE_RUN_ROOT = "/mnt/data/ywj/task159_p2re1_c_smoke_20261024/canary-001"
SMOKE_PARQUET = (
    "/mnt/data/ywj/task159_p2_c_smoke_20261024/preclaim-v5/"
    "task86_update1_four_train_rows.parquet"
)
SMOKE_PARQUET_SHA256 = "93c73d0c76ed3cd89ee352b8685a76fe8179f139beac6224c7a85bd9b1c11f64"
TASK86_PARQUET_SHA256 = "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c"
TASK86_SCHEDULE_SHA256 = "85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94"
TASK117_MODEL_SHA256 = "56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e"
FIRST_UPDATE_TASK_IDS = [
    "task_000000_86043975",
    "task_000000_1ae11682",
    "task_000000_7a8866ec",
    "task_000000_d4f2a584",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _clean_checkout(source_root: Path, execution_commit: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", execution_commit):
        raise ValueError("execution commit must be a full lowercase Git SHA")
    head = subprocess.check_output(
        ["git", "-C", str(source_root), "rev-parse", "HEAD"], text=True
    ).strip()
    dirty = subprocess.check_output(
        ["git", "-C", str(source_root), "status", "--porcelain"], text=True
    ).strip()
    if head != execution_commit or dirty:
        raise RuntimeError("config materialization requires the exact clean execution-code commit")


def _replace_prefix(value: Any, old_prefix: str, new_prefix: str) -> Any:
    if isinstance(value, dict):
        return {key: _replace_prefix(item, old_prefix, new_prefix) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace_prefix(item, old_prefix, new_prefix) for item in value]
    if isinstance(value, str) and (value == old_prefix or value.startswith(old_prefix + "/")):
        return new_prefix + value[len(old_prefix) :]
    return value


def _bind_source_files(config: dict[str, Any], *, source_root: Path, server_root: str) -> dict[str, str]:
    bindings = config["task86"]["source_file_sha256"]
    updated: dict[str, str] = {}
    for name, binding in list(bindings.items()):
        path = str(binding["path"])
        if path == P1_PROJECT_ROOT or path.startswith(P1_PROJECT_ROOT + "/"):
            relative = path[len(P1_PROJECT_ROOT) :].lstrip("/")
            local_path = source_root / relative
            if not local_path.is_file():
                raise FileNotFoundError(f"Task159-P2R source binding is missing from execution commit: {relative}")
            digest = sha256_file(local_path)
            bindings[name] = {"path": f"{server_root}/{relative}", "sha256": digest}
            updated[name] = digest

    for name, relative in (
        ("task159_runner", "scripts/turn_credit_pilot_train.py"),
        ("task159_wiring", "src/terminal_rlsd/task86_wiring.py"),
        ("task159_advantages", "src/terminal_rlsd/advantages.py"),
        ("task159_smoke", "src/terminal_rlsd/task159_smoke.py"),
        ("task159_vllm_capture", "src/terminal_rlsd/task159_vllm_capture.py"),
        ("task86_turnwise", "src/terminal_rlsd/task86_turnwise.py"),
    ):
        local_path = source_root / relative
        if not local_path.is_file():
            raise FileNotFoundError(f"required Task159-P2R runtime source is missing: {relative}")
        digest = sha256_file(local_path)
        bindings[name] = {"path": f"{server_root}/{relative}", "sha256": digest}
        updated[name] = digest
    return updated


def _write_exclusive(path: Path, payload: Mapping[str, Any]) -> str:
    content = (json.dumps(dict(payload), ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    with path.open("xb") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    return hashlib.sha256(content).hexdigest()


def _assert_shared_training_contract(configs: Mapping[str, Mapping[str, Any]]) -> None:
    baseline = configs["baseline"]
    for arm in ("hindsight", "hierarchical"):
        candidate = configs[arm]
        for key in ("data", "deepspeed_config", "environment", "generator"):
            if candidate[key] != baseline[key]:
                raise ValueError(f"A/B/C resolved configs differ outside method identity at {key}")
        for key in (
            "seed",
            "epochs",
            "train_batch_size",
            "update_epochs_per_batch",
            "policy_mini_batch_size",
            "micro_train_batch_size_per_gpu",
        ):
            if candidate["trainer"].get(key) != baseline["trainer"].get(key):
                raise ValueError(f"A/B/C trainer budget differs at trainer.{key}")
        for key in ("model_identity", "model_path", "training_parquet_sha256", "schedule_manifest_sha256", "ordered_task_ids_by_update"):
            if candidate["task86"].get(key) != baseline["task86"].get(key):
                raise ValueError(f"A/B/C frozen Task86 input identity differs at task86.{key}")


def materialize(
    *,
    source_root: Path,
    p1_config_dir: Path,
    output_dir: Path,
    server_project_root: str,
    execution_commit: str,
) -> dict[str, Any]:
    source_root = source_root.resolve(strict=True)
    p1_config_dir = p1_config_dir.resolve(strict=True)
    if not Path(server_project_root).is_absolute() or ".." in Path(server_project_root).parts:
        raise ValueError("server project root must be a clean absolute path")
    expected_server_root = f"/mnt/data/ywj/task159_p2re1_execution_{execution_commit}"
    if server_project_root != expected_server_root:
        raise ValueError("server project root must be uniquely bound to the execution commit")
    _clean_checkout(source_root, execution_commit)
    if output_dir.exists() or output_dir.is_symlink():
        raise FileExistsError(f"refusing to overwrite Task159-P2R-E1 config artifacts: {output_dir}")
    output_dir.mkdir(mode=0o700, parents=True)

    configs: dict[str, dict[str, Any]] = {}
    config_hashes: dict[str, str] = {}
    source_binding_hashes: dict[str, dict[str, str]] = {}
    for arm, (filename, expected_sha) in P1_CONFIGS.items():
        p1_path = p1_config_dir / filename
        if sha256_file(p1_path) != expected_sha:
            raise RuntimeError(f"frozen Task159-P1 {arm} resolved config SHA mismatch")
        config = json.loads(p1_path.read_text(encoding="utf-8"))
        if config["task86"].get("execution_commit") != P1_EXECUTION_COMMIT:
            raise RuntimeError(f"frozen Task159-P1 {arm} execution commit mismatch")
        config = _replace_prefix(config, P1_PROJECT_ROOT, server_project_root)
        old_arm_root = f"{P1_RUN_ROOT}/{arm}"
        arm_root = f"{P2R_RUN_ROOT}/{arm}"
        config = _replace_prefix(config, old_arm_root, arm_root)
        task86 = config["task86"]
        task86.update(
            {
                "execution_commit": execution_commit,
                "project_root": server_project_root,
                "schema": f"task159_p2r_seed17_{arm}_resolved_v1",
                "turn_representation_schema": "task86_sampled_turn_v1",
                "source_config_sha256": expected_sha,
                "runtime_root": f"{arm_root}/runtime",
            }
        )
        config["trainer"]["project_name"] = "task159_p2r_task86_seed17"
        config["trainer"]["run_name"] = f"task159_p2r_task86_{arm}_seed17"
        source_binding_hashes[arm] = _bind_source_files(
            config, source_root=source_root, server_root=server_project_root
        )
        configs[arm] = config
        filename_out = f"TASK159_P2R_{arm.upper()}_SEED17_RESOLVED.json"
        config_path = output_dir / filename_out
        config_hashes[arm] = _write_exclusive(config_path, config)

    _assert_shared_training_contract(configs)

    smoke = copy.deepcopy(configs["hierarchical"])
    c_full_root = f"{P2R_RUN_ROOT}/hierarchical"
    smoke = _replace_prefix(smoke, c_full_root, SMOKE_RUN_ROOT)
    smoke["data"]["train_data"] = [SMOKE_PARQUET]
    smoke["data"]["val_data"] = []
    trainer = smoke["trainer"]
    trainer.update(
        {
            "seed": 17,
            "epochs": 1,
            "train_batch_size": 4,
            "update_epochs_per_batch": 1,
            "policy_mini_batch_size": 4,
            "micro_train_batch_size_per_gpu": 1,
            "eval_before_train": False,
            "eval_interval": -1,
            "project_name": "task159_p2r_e1_c_smoke_seed17",
            "run_name": SMOKE_RUN_ID,
            "resume_mode": "none",
            "resume_path": None,
        }
    )
    trainer["turn_credit"].update(
        {
            "condition": "hierarchical",
            "critic_max_trajectory_requests": 16,
            "max_critic_invalid_ratio": 0.0,
            "provenance_path": f"{SMOKE_RUN_ROOT}/metrics/provenance.jsonl",
            "accounting_path": f"{SMOKE_RUN_ROOT}/metrics/accounting.jsonl",
        }
    )
    trainer["terminal_rlsd"].update(
        {
            "enabled": True,
            "oracle_required": True,
            "evidence_dir": f"{SMOKE_RUN_ROOT}/metrics/terminal_rlsd_evidence",
        }
    )
    smoke["turn_credit"].update(
        {
            "condition": "hierarchical",
            "seed": 17,
            "max_critic_invalid_ratio": 0.0,
            "critic_max_trajectory_requests": 16,
        }
    )
    smoke["task86"].update(
        {
            "schema": "task159_p2r_e1_c_smoke_resolved_v1",
            "training_parquet": SMOKE_PARQUET,
            "training_parquet_sha256": SMOKE_PARQUET_SHA256,
            "original_training_parquet_sha256": TASK86_PARQUET_SHA256,
            "ordered_task_ids_by_update": {"1": FIRST_UPDATE_TASK_IDS},
            "rollouts_per_prompt": 4,
            "expected_updates": 1,
            "expected_rollouts_per_arm": 16,
            "source_config_sha256": P1_CONFIGS["hierarchical"][1],
            "smoke_budget": {
                "schema": "task159_p2r_e1_c_hierarchical_update1_v1",
                "run_id": SMOKE_RUN_ID,
                "expected_updates": 1,
                "expected_rollouts_per_arm": 16,
                "rollouts_per_prompt": 4,
                "max_optimizer_steps_per_policy_rank": 1,
                "expected_gradient_accumulation_steps": 8,
                "policy_workers": 4,
                "sequence_parallel_size": 2,
                "critic_max_trajectory_requests": 16,
                "student_generation_request_upper_bound": 128,
            },
            "smoke_runtime": {
                "run_id": SMOKE_RUN_ID,
                "run_root": SMOKE_RUN_ROOT,
                "ipc_parent": "/tmp/t159e1c/i",
                "tmp_parent": "/tmp/t159e1c/m",
                "ray_temp_dir": "/tmp/t159e1c/i/ray",
                "apptainer_helper_root": "/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/x86_64",
                "gpu_ids": list(range(8)),
                "claim_path": f"{SMOKE_RUN_ROOT}/TASK159_P2R_E1_C_SMOKE_CLAIM.json",
                "consumption_marker": f"{SMOKE_RUN_ROOT}/TASK159_P2R_E1_ONE_SHOT_CONSUMED.json",
                "run_started_path": f"{SMOKE_RUN_ROOT}/RUN_STARTED.json",
                "result_path": f"{SMOKE_RUN_ROOT}/TASK159_P2R_E1_C_SMOKE_RESULT.json",
            },
        }
    )
    smoke["task86"]["runtime_root"] = f"{SMOKE_RUN_ROOT}/runtime"
    smoke["task86"]["oracle_guideline_source"]["row_matches"] = 8
    smoke["task86"]["oracle_guideline_source"]["unique_task_guideline_sha256"] = {
        task_id: digest
        for task_id, digest in smoke["task86"]["oracle_guideline_source"]["unique_task_guideline_sha256"].items()
        if task_id in FIRST_UPDATE_TASK_IDS
    }
    smoke["task86"]["oracle_guideline_source"]["subset_source_parquet_sha256"] = TASK86_PARQUET_SHA256
    smoke_config_path = output_dir / "TASK159_P2R_E1_C_SMOKE_SEED17_UPDATE01_RESOLVED.json"
    smoke_config_hash = _write_exclusive(smoke_config_path, smoke)

    manifest = {
        "schema": "TASK159_P2R_E1_RESOLVED_CONFIGS_V1",
        "status": "CONFIGS_MATERIALIZED_CPU_ONLY_NO_MODEL_LOAD_NO_RUN_ROOT",
        "execution_commit": execution_commit,
        "source_p1_execution_commit": P1_EXECUTION_COMMIT,
        "source_p1_config_sha256": {arm: value[1] for arm, value in P1_CONFIGS.items()},
        "resolved_config_sha256": config_hashes,
        "c_smoke_config_sha256": smoke_config_hash,
        "c_smoke_run_id": SMOKE_RUN_ID,
        "smoke_subset": {
            "path": SMOKE_PARQUET,
            "sha256": SMOKE_PARQUET_SHA256,
            "source_parquet_sha256": TASK86_PARQUET_SHA256,
            "ordered_task_ids": FIRST_UPDATE_TASK_IDS,
            "row_count": 4,
            "status": "reuses immutable Task159-P2 preclaim subset; no training or claim used it",
        },
        "model_identity": TASK117_MODEL_SHA256,
        "task86_schedule_sha256": TASK86_SCHEDULE_SHA256,
        "source_bindings_sha256": source_binding_hashes,
        "side_effect_boundary": {
            "run_root_created": False,
            "ipc_directories_created": False,
            "claim_created": False,
            "consumption_marker_created": False,
            "ray_started": False,
            "model_loaded": False,
            "gpu_used": False,
            "training_started": False,
        },
    }
    manifest_hash = _write_exclusive(output_dir / "TASK159_P2R_E1_CONFIG_MANIFEST.json", manifest)
    sums_path = output_dir / "SHA256SUMS.txt"
    with sums_path.open("x", encoding="utf-8") as handle:
        for path in sorted(output_dir.iterdir()):
            if path.is_file() and path != sums_path:
                handle.write(f"{sha256_file(path)}  {path.name}\n")
        handle.flush()
        os.fsync(handle.fileno())

    return {
        "status": "CONFIGS_MATERIALIZED_CPU_ONLY_NO_MODEL_LOAD_NO_RUN_ROOT",
        "execution_commit": execution_commit,
        "resolved_config_sha256": config_hashes,
        "c_smoke_config_sha256": smoke_config_hash,
        "manifest_sha256": manifest_hash,
        "output_dir": str(output_dir),
        "run_id": SMOKE_RUN_ID,
        "run_root_created": False,
        "claim_created": False,
        "training_started": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument(
        "--p1-config-dir",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "configs/task159_seed17",
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--server-project-root", required=True)
    parser.add_argument("--execution-commit", required=True)
    args = parser.parse_args()
    os.umask(0o077)
    print(
        json.dumps(
            materialize(
                source_root=args.source_root,
                p1_config_dir=args.p1_config_dir,
                output_dir=args.output_dir,
                server_project_root=args.server_project_root,
                execution_commit=args.execution_commit,
            ),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
