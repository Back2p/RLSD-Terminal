#!/usr/bin/env python3
"""Task98-PROD one-process SFT -> merge -> GRPO -> frozen DEV40 controller.

The controller is intentionally inert on import. ``preclaim`` is model-free;
``execute`` consumes one immutable chain claim and never retries a stage.
Large model artifacts stay on the server; only receipts and hashes are copied
to the GitHub handoff.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
import traceback
from typing import Any, Mapping

HERE = Path(__file__).resolve().parent
HANDOFF = HERE.parents[1]
REPO_ROOT = HERE.parents[2]
TASK98R_RUNTIME = HANDOFF / "task98r" / "runtime"
TASK98_BATCH_RUNTIME = HANDOFF / "task98" / "runtime"
for _entry in (str(HERE), str(TASK98R_RUNTIME), str(TASK98_BATCH_RUNTIME)):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

import task98_eval_executor as evaluator
import task98_grpo_config as grpo_config
import task98_grpo_preflight as pf
import task98_merge_executor as merger
import task98_prod_provenance as prod_provenance
import task98_provenance as provenance
import task98_sft_executor as sft

ROOT = Path("/mnt/data/ywj")
TASK_ROOT = pf.TASK98_ROOT
ATTEMPTS_ROOT = pf.ATTEMPTS_ROOT
STATUS_ROOT = TASK_ROOT / "status"
TRAIN_CLAIM_NAME = "TASK98_PROD_TRAIN_CLAIM.json"
AUTH_STATUS = "TASK98_PROD_TRAIN_CHAIN_CLAIM_CONSUMED_ISSUE_17"
MAX_TRAIN_CLAIMS = 3
MAX_EVAL_CLAIMS = 2
MAX_UPDATES = 5
MAX_ROLLOUTS = 80
MAX_TURNS = 8
SOURCE_FILES = (
    HERE / "task98_prod_runner.py",
    HERE / "task98_sft_executor.py",
    HERE / "task98_sft_runtime.py",
    HERE / "task98_grpo_preflight_base.py",
    HERE / "task98_merge_executor.py",
    HERE / "task98_grpo_config.py",
    HERE / "task98_grpo_preflight.py",
    HERE / "task98_grpo_runner.py",
    HERE / "task98_prod_provenance.py",
    HERE / "task98_eval_executor.py",
    HERE / "task98_m3_eval_reference.py",
    HERE / "task98_ray_child_template_hook.py",
    HERE / "task98_real_ray_child_probe.py",
    HERE / "task98_template_override.py",
    HERE.parent / "config/task98_prod_science.json",
    grpo_config.BASE_CONFIG,
    sft.TASK98_CONFIG,
    HANDOFF / "task98" / "runtime/task98_sft_batch.py",
    HANDOFF / "task98r" / "runtime/task98_identity.py",
    HANDOFF / "task98r" / "runtime/task98_provenance.py",
)


class Task98ProductionError(RuntimeError):
    pass


def _validate_production_gpu_visibility() -> dict[str, Any]:
    """Require the controller environment to expose the frozen eight GPUs.

    SFT sets this allowlist on its child process, while GRPO captures the
    controller environment later. Validate it before any preclaim work so an
    empty/missing/mismatched controller value cannot consume a full-chain
    claim and fail only after SFT and merge.
    """
    raw = os.environ.get("CUDA_VISIBLE_DEVICES")
    if raw is None or not raw.strip():
        raise Task98ProductionError(
            "preclaim requires CUDA_VISIBLE_DEVICES to explicitly list the frozen eight GPU UUIDs"
        )
    observed = tuple(item.strip() for item in raw.split(","))
    if any(not item for item in observed) or observed != tuple(pf.EXPECTED_GPU_UUIDS):
        raise Task98ProductionError(
            "preclaim CUDA_VISIBLE_DEVICES differs from the frozen ordered eight-GPU UUID set"
        )
    return {
        "environment_key": "CUDA_VISIBLE_DEVICES",
        "ordered_gpu_uuids": list(observed),
        "gpu_count": len(observed),
        "status": "PASS",
    }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def file_bytes(value: Mapping[str, Any]) -> bytes:
    return (json.dumps(dict(value), sort_keys=True, indent=2,
                       ensure_ascii=False) + "\n").encode("utf-8")


def fsync_dir(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def write_new_bytes(path: Path, raw: bytes, *, mode: int = 0o600) -> str:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        offset = 0
        while offset < len(raw):
            offset += os.write(descriptor, raw[offset:])
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    fsync_dir(path.parent)
    return hashlib.sha256(raw).hexdigest()


def write_new_json(path: Path, value: Mapping[str, Any]) -> str:
    return write_new_bytes(path, file_bytes(value))


def _read_json(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise Task98ProductionError(f"required evidence file is absent or indirect: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise Task98ProductionError(f"evidence JSON must be an object: {path}")
    return value


def _source_commit(expected: str) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{40}", expected):
        raise Task98ProductionError("source commit must be a full lowercase Git SHA")
    actual = subprocess.check_output(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], text=True,
        stderr=subprocess.STDOUT, timeout=15,
    ).strip()
    dirty = subprocess.check_output(
        ["git", "-C", str(REPO_ROOT), "status", "--porcelain", "--untracked-files=all"],
        text=True, stderr=subprocess.STDOUT, timeout=15,
    ).strip()
    if actual != expected or dirty:
        raise Task98ProductionError(
            f"source checkout is not the reverse-verified clean commit: expected={expected}, actual={actual}, dirty={bool(dirty)}"
        )
    return {"expected_commit": expected, "actual_commit": actual,
            "tracked_worktree_clean": not bool(dirty)}


def _attempt_path(attempt_id: str) -> Path:
    if attempt_id not in {f"attempt-{index:02d}" for index in range(1, MAX_TRAIN_CLAIMS + 1)}:
        raise Task98ProductionError("Task98 attempt id must be attempt-01..03")
    return ATTEMPTS_ROOT / attempt_id


def _claim_paths() -> list[Path]:
    if not ATTEMPTS_ROOT.exists():
        return []
    if ATTEMPTS_ROOT.is_symlink() or not ATTEMPTS_ROOT.is_dir():
        raise Task98ProductionError("Task98 attempts root is indirect or not a directory")
    return sorted(ATTEMPTS_ROOT.glob(f"attempt-*/{TRAIN_CLAIM_NAME}"))


def _assert_claim_budget(attempt_id: str, *, allow_existing_attempt: bool = False) -> None:
    claims = _claim_paths()
    if len(claims) >= MAX_TRAIN_CLAIMS:
        raise Task98ProductionError("Task98 three-claim training cap is exhausted")
    attempt = _attempt_path(attempt_id)
    if attempt.exists() or attempt.is_symlink():
        if not allow_existing_attempt or not (attempt / TRAIN_CLAIM_NAME).is_file():
            raise Task98ProductionError(f"Task98 attempt root already exists; no reuse: {attempt}")
    if any(path.parent.name == attempt_id for path in claims):
        raise Task98ProductionError(f"Task98 claim already exists for {attempt_id}; no retry/resume")
    if int(attempt_id[-2:]) != len(claims) + 1:
        raise Task98ProductionError(
            f"Task98 attempt sequence must be monotonic: claims={len(claims)}, requested={attempt_id}"
        )


def _binding_hashes(source_commit: str) -> dict[str, str]:
    from task98_identity import DATASET_SHA256, MANIFEST_SHA256, M0_TREE_SHA256

    expected = {
        "source_commit_sha": source_commit,
        "science_config_sha256": sha256_file(HERE.parent / "config/task98_prod_science.json"),
        "sft_config_sha256": sha256_file(sft.TASK98_CONFIG),
        "sft_dataset_sha256": DATASET_SHA256,
        "sft_data_manifest_sha256": MANIFEST_SHA256,
        "m0_tree_sha256": M0_TREE_SHA256,
        "grpo_base_config_sha256": grpo_config.BASE_CONFIG_SHA256,
        "grpo_schedule_sha256": pf.EXPECTED["schedule_file"],
        "grpo_parquet_sha256": pf.EXPECTED["train_parquet"],
        "dev40_manifest_sha256": pf.EXPECTED["dev40_manifest"],
        "evaluator_reference_sha256": evaluator.REFERENCE_SHA256,
    }
    return expected


def _validate_evaluator_split(split: Mapping[str, Any], rows: Mapping[str, Any],
                              entries: list[Mapping[str, Any]]) -> dict[str, Any]:
    train_ids = set(map(str, split["train_task_ids"]))
    heldout_ids = list(map(str, split["heldout_eval_task_ids"]))
    keys = [(str(row["task_id"]), int(row["eval_seed"]), int(row["eval_slot"])) for row in entries]
    heldout_set = set(heldout_ids)
    row_ids = set(map(str, rows))
    manifest_task_ids = {key[0] for key in keys}
    slots_per_task: dict[str, int] = {}
    for task_id, _seed, _slot in keys:
        slots_per_task[task_id] = slots_per_task.get(task_id, 0) + 1
    if (len(train_ids) != 10 or len(heldout_ids) != 10 or len(heldout_set) != 10
            or train_ids & heldout_set or row_ids != train_ids | heldout_set
            or len(entries) != 40 or len(set(keys)) != 40
            or manifest_task_ids != heldout_set
            or set(slots_per_task.values()) != {4}):
        raise Task98ProductionError(
            "Task86 evaluator data must contain exact TRAIN10+DEV10 rows and a disjoint DEV40 manifest"
        )
    return {"train_task_count": len(train_ids), "heldout_task_count": len(heldout_set),
            "loaded_task_row_count": len(row_ids), "canonical_slot_count": len(keys),
            "train_dev_disjoint": True}


def _verify_evaluator_data() -> dict[str, Any]:
    reference = evaluator._load_reference()
    harness = reference._load_harness()
    split, _old_eval, rows, _old_entries = harness._load_rows_and_manifests()
    manifest_path = Path(harness.TASK86_EVAL_MANIFEST_PATH)
    if sha256_file(manifest_path) != evaluator.DEV40_SHA256:
        raise Task98ProductionError("frozen DEV40 source manifest SHA mismatch")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    partition = _validate_evaluator_split(split, rows, manifest.get("entries", []))
    n20_core_sha256 = evaluator._verify_n20_core(harness)
    return {
        "status": "PASS",
        "dev40_manifest_sha256": sha256_file(manifest_path),
        "evaluator_reference_sha256": sha256_file(evaluator.REFERENCE_PATH),
        "n20_core_sha256": n20_core_sha256,
        # The Task98 adapter verifies the loaded Task86 harness bytes and owns
        # their frozen expected digest; the harness module itself does not
        # export a self-hash constant.
        "evaluation_harness_sha256": reference.EXPECTED_EVAL_HARNESS_SHA256,
        **partition,
        "model_calls": 0,
    }


def _preclaim_ray_probe(attempt_id: str) -> dict[str, Any]:
    """Run the real nested Task83 task through a local CPU-only Ray child.

    M2 does not exist before the training claim. The probe-only hook validates
    the exact serialization/import path and frozen source roots, not M2 bytes;
    the full M2/template check is repeated after merge and before GRPO dispatch.
    """
    import tempfile

    os.environ["TASK98_ATTEMPT_ID"] = attempt_id
    pf.configure_attempt_root(_attempt_path(attempt_id))
    # Set a valid placeholder identity so the probe proves code/module identity
    # without claiming that an M2-prime model already exists.
    pf.M2_TREE_SHA256 = "0" * 64
    pf.M2_CONFIG_SHA256 = task98_config_sha()
    pf.M2_TREE_BYTES = 0
    import task98_grpo_runner as grpo_runner
    grpo_runner.PRODUCTION_PACKAGE_ROOT = pf.BUNDLE_ROOT
    grpo_runner.PRODUCTION_OPERATION_ROOT = pf.PRODUCTION_OPERATION_ROOT
    from task98_real_ray_child_probe import run_probe

    with tempfile.TemporaryDirectory(prefix="t98ray-") as temporary:
        temp_root = Path(temporary)
        home_path = temp_root / "home"
        scratch_path = temp_root / "scratch"
        home_path.mkdir(mode=0o700)
        scratch_path.mkdir(mode=0o700)
        bundle = temp_root / "bundle"
        bundle.mkdir(mode=0o700)
        run_root = pf.RUN_ROOT
        source = pf.verify_sources()
        hook_path = grpo_runner.RAY_CHILD_TEMPLATE_HOOK_PATH.resolve(strict=True)
        override_path = grpo_runner.TEMPLATE_FIX_PATH.resolve(strict=True)
        trainer_path = pf.N20_TRAINER.resolve(strict=True)
        hook_sha, override_sha = sha256_file(hook_path), sha256_file(override_path)
        preflight_path = Path(pf.__file__).resolve(strict=True)
        source_bindings = {
            "task98_attempt_id": attempt_id,
            "n20_trainer_path": str(trainer_path),
            "n20_trainer_sha256": source["n20_trainer_sha256"],
            "m2prime_model_tree_sha256": "0" * 64,
            "m2_config_json_sha256": task98_config_sha(),
            "task98_ray_child_template_hook_sha256": hook_sha,
            "task98_template_fix_sha256": override_sha,
            "task98_preflight_helper_sha256": sha256_file(preflight_path),
        }
        plan: dict[str, Any] = {
            "schema": "task98-preclaim-ray-probe-v1",
            "run_root": str(run_root),
            "source_bindings": source_bindings,
            "parent_environment": {},
            "model_calls": 0, "generation_requests": 0,
            "optimizer_updates": 0,
        }
        plan_sha = hashlib.sha256(canonical_bytes(plan)).hexdigest()
        plan["plan_sha256"] = plan_sha
        plan_path = bundle / "execution_plan.json"
        plan_path.write_bytes(file_bytes(plan))
        fsync_dir(bundle)
        env = {
            "TASK98_ATTEMPT_ID": attempt_id,
            "PATH": grpo_runner.stable_host_path(os.environ.get("PATH")),
            "HOME": str(home_path),
            "PYTHONPATH": os.pathsep.join(str(path) for path in (
                HERE, *pf.PYTHONPATH_ENV_ROOTS)),
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_HUB_OFFLINE": "1",
            "TMPDIR": str(scratch_path),
            "TEMP": str(scratch_path),
            "TMP": str(scratch_path),
            "RAY_TMPDIR": str(temp_root),
            "VLLM_RPC_BASE_PATH": str(temp_root),
            "TASK98_RAY_CHILD_TEMPLATE_HOOK_PATH": str(hook_path),
            "TASK98_RAY_CHILD_TEMPLATE_HOOK_SHA256": hook_sha,
            "TASK98_RAY_CHILD_TEMPLATE_OVERRIDE_PATH": str(override_path),
            "TASK98_RAY_CHILD_TEMPLATE_OVERRIDE_SHA256": override_sha,
            "TASK98_RAY_CHILD_PREFLIGHT_PATH": str(preflight_path),
            "TASK98_RAY_CHILD_PREFLIGHT_SHA256": sha256_file(preflight_path),
            "TASK98_RAY_CHILD_PLAN_PATH": str(plan_path),
            "TASK98_RAY_CHILD_MODEL_ROOT": str(pf.MODEL_ROOT),
            "TASK98_RAY_CHILD_BASELINE_MODEL_ROOT": str(pf.M0_ROOT),
            "TASK98_RAY_CHILD_M2_TREE_SHA256": "0" * 64,
            "TASK98_RAY_CHILD_M2_CONFIG_SHA256": task98_config_sha(),
            "TASK98_RAY_CHILD_M2_TREE_BYTES": "0",
            "TASK98_RAY_CHILD_SKYRL_ROOT": str(pf.ROW_ALIGNMENT_SKYRL_ROOT),
            "TASK98_RAY_CHILD_UTILS_SHA256": pf.SKYRL_SELECTED_HASHES[
                "skyrl_train/generators/utils.py"],
            "TASK98_RAY_CHILD_GENERATOR_SHA256": pf.SKYRL_SELECTED_HASHES[
                "skyrl_train/generators/skyrl_gym_generator.py"],
            "TASK98_RAY_CHILD_TRAINER_PATH": str(trainer_path),
            "TASK98_RAY_CHILD_TRAINER_SHA256": source["n20_trainer_sha256"],
        }
        plan["parent_environment"] = env
        # parent_environment is part of the digest, so seal the exact plan only
        # after the environment is finalized.
        plan.pop("plan_sha256")
        plan_sha = hashlib.sha256(canonical_bytes(plan)).hexdigest()
        plan["plan_sha256"] = plan_sha
        plan_path.write_bytes(file_bytes(plan))
        fsync_dir(bundle)
        report = run_probe(bundle_root=bundle, plan=plan, runner=grpo_runner)
        if report.get("status") != "TASK98_REAL_CPU_RAY_CHILD_IMPORT_PASS":
            raise Task98ProductionError("actual CPU Ray child preclaim import probe did not pass")
        if any(report.get(key) not in (False, 0) for key in (
                "model_loads", "forward_calls", "generation_requests", "optimizer_updates")):
            raise Task98ProductionError("preclaim CPU Ray child probe reported forbidden model activity")
        return report


def task98_config_sha() -> str:
    from task98_identity import M0_CONFIG_SHA256
    return M0_CONFIG_SHA256


def _validate_sft_preclaim_inputs(*, claim_path: Path, adapter_root: Path,
                                  events_path: Path) -> dict[str, Any]:
    """Validate SFT inputs before authorization without leaving env residue.

    The shared production validator requires the frozen config digest in the
    environment. Before a claim, bind that variable from the already
    hash-pinned Task98 config for this call only; reject a caller-supplied
    conflicting value and restore the original environment afterwards.
    """
    expected = sha256_file(sft.TASK98_CONFIG)
    previous = os.environ.get("TASK98_SFT_CONFIG_SHA256")
    if previous is not None and previous != expected:
        raise Task98ProductionError(
            "preclaim found a conflicting TASK98_SFT_CONFIG_SHA256 environment binding"
        )
    os.environ["TASK98_SFT_CONFIG_SHA256"] = expected
    try:
        return sft.validate_worker_inputs(
            claim_path=claim_path, adapter_root=adapter_root,
            events_path=events_path, require_claim=False,
        )
    finally:
        if previous is None:
            os.environ.pop("TASK98_SFT_CONFIG_SHA256", None)
        else:
            os.environ["TASK98_SFT_CONFIG_SHA256"] = previous


def preclaim(*, attempt_id: str, source_commit: str,
             persist_report: bool = True) -> dict[str, Any]:
    # This must precede claim-budget checks, filesystem setup, and all other
    # gates: the GRPO launcher snapshots the controller environment after the
    # SFT child exits, so a CPU-only empty mask here would otherwise fail late.
    gpu_visibility = _validate_production_gpu_visibility()
    if sys.executable != str(pf.PINNED_PYTHON):
        raise Task98ProductionError(
            f"preclaim must run under pinned Python {pf.PINNED_PYTHON}; got {sys.executable}"
        )
    if socket.gethostname() != "lh4090-node031":
        raise Task98ProductionError("Task98 production preclaim ran on the wrong host")
    _assert_claim_budget(attempt_id)
    commit = _source_commit(source_commit)
    if os.environ.get("TASK98_SOURCE_COMMIT") != source_commit:
        raise Task98ProductionError("TASK98_SOURCE_COMMIT is not bound to the reverse-verified GitHub commit")
    pf.configure_attempt_root(_attempt_path(attempt_id))
    pf.validate_reserved_root_state()
    # Exercise the actual production SFT Dataset/collator contract without
    # model construction, CUDA, training or creating a run/output directory.
    sft_run = _attempt_path(attempt_id) / "sft"
    sft_inputs = _validate_sft_preclaim_inputs(
        claim_path=_attempt_path(attempt_id) / TRAIN_CLAIM_NAME,
        adapter_root=sft_run / "adapter", events_path=sft_run / "events.jsonl",
    )
    sft_inputs.pop("dataset_object", None)
    schedule = pf._verify_train_schedule()
    source_environment = pf.verify_sources()
    resolved_config, config_diff = grpo_config.resolve_config(
        model_root=_attempt_path(attempt_id) / "models/m2_prime",
        run_root=_attempt_path(attempt_id) / "grpo",
        export_root=_attempt_path(attempt_id) / "models/grpo_final",
        train_data=pf.TRAIN_PARQUET,
    )
    config_validation = grpo_config.validate_scientific_config(resolved_config)
    evaluator_data = _verify_evaluator_data()
    # The first live snapshot occurs after read-only evidence checks; the real
    # probe below has num_gpus=0 and restores the parent environment.
    resources = pf.resource_snapshot()
    ray_probe = _preclaim_ray_probe(attempt_id)
    # Refresh resources after Ray has shut down, immediately before GO.
    resources_after = pf.resource_snapshot()
    if resources_after["compute_processes"] or any(
            row["memory_used_mib"] for row in resources_after["gpus"]):
        raise Task98ProductionError("GPU resource state changed during preclaim; no claim")
    bindings = _binding_hashes(source_commit)
    observed_bindings = {
        "source_commit_sha": commit["actual_commit"],
        "science_config_sha256": sha256_file(HERE.parent / "config/task98_prod_science.json"),
        "sft_config_sha256": sha256_file(sft.TASK98_CONFIG),
        "sft_dataset_sha256": sft_inputs["dataset"]["dataset_sha256"],
        "sft_data_manifest_sha256": sft_inputs["dataset"]["manifest_sha256"],
        "m0_tree_sha256": sft_inputs["m0"]["model_tree_sha256"],
        "grpo_base_config_sha256": sha256_file(grpo_config.BASE_CONFIG),
        "grpo_schedule_sha256": pf.sha256_file(pf.SCHEDULE_MANIFEST),
        "grpo_parquet_sha256": pf.sha256_file(pf.TRAIN_PARQUET),
        "dev40_manifest_sha256": pf.sha256_file(pf.DEV40_MANIFEST),
        "evaluator_reference_sha256": evaluator.sha256_file(evaluator.REFERENCE_PATH),
    }
    if bindings != observed_bindings:
        raise Task98ProductionError("observed frozen input bindings differ from Task98 contract")
    source_hashes = {str(path.relative_to(REPO_ROOT)): sha256_file(path) for path in SOURCE_FILES}
    report = {
        "schema": "task98_prod_preclaim_gate_v1",
        "status": "READY_FOR_AUTHORIZATION",
        "attempt_id": attempt_id,
        "created_unix": time.time(),
        "source_commit": commit,
        "source_files_sha256": source_hashes,
        "binding_hashes": observed_bindings,
        "sft": {"status": "PASS", "frozen_inputs": sft_inputs["dataset"],
                "m0": sft_inputs["m0"], "resolved_loader": sft_inputs["loader"],
                "config_sha256": sft_inputs["config_sha256"],
                "expected_updates": 34, "claim_created": False},
        "grpo": {"status": "PASS", "schedule": schedule,
                 "controller_gpu_visibility": gpu_visibility,
                 "source_environment": source_environment,
                 "resolved_config": resolved_config,
                 "resolved_config_canonical_sha256": hashlib.sha256(canonical_bytes(resolved_config)).hexdigest(),
                 "allowed_operational_diff": config_diff,
                 "science_validation": config_validation,
                 "worker_method": "grpo / no critic / no teacher / no Hindsight / no RLSD",
                 "actual_m2_template_and_full_worker_spy": "deferred until after legitimate M2-prime merge and before GRPO stage claim"},
        "evaluator": evaluator_data,
        "resource_snapshot_before_probe": resources,
        "resource_snapshot_after_probe": resources_after,
        "real_cpu_ray_child_probe": ray_probe,
        "zero_activity": {"model_loads": 0, "forward_calls": 0,
                           "generation_requests": 0, "optimizer_updates": 0,
                           "merge_operations": 0, "endpoint_trajectories": 0},
        "claim_created": False,
        "run_roots_created": False,
        "all_gates": "PASS",
    }
    if persist_report:
        STATUS_ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
        report_path = STATUS_ROOT / f"TASK98_PROD_PRECLAIM_{attempt_id}_{time.time_ns()}.json"
        report["report_path"] = str(report_path)
        report_sha = write_new_json(report_path, report)
        report["report_file_sha256"] = report_sha
    return report


def build_authorization(*, attempt_id: str, source_commit: str,
                        report: Mapping[str, Any],
                        preclaim_report_sha256: str) -> dict[str, Any]:
    if report.get("status") != "READY_FOR_AUTHORIZATION" or report.get("claim_created") is not False:
        raise Task98ProductionError("authorization can only be built from a complete no-claim GO report")
    if (report.get("attempt_id") != attempt_id or report.get("all_gates") != "PASS"
            or report.get("run_roots_created") is not False
            or not re.fullmatch(r"[0-9a-f]{64}", preclaim_report_sha256)):
        raise Task98ProductionError("preclaim report identity/gates/hash are incomplete")
    attempt_root = _attempt_path(attempt_id)
    return {
        "schema": "TASK98_PROD_TRAIN_CHAIN_AUTHORIZATION_V1",
        "status": AUTH_STATUS,
        "attempt_id": attempt_id,
        "attempt_root": str(attempt_root),
        "binding_hashes": _binding_hashes(source_commit),
        "resume_mode": "none",
        "stage_launches_allowed": {"sft": 1, "merge": 1, "grpo": 1},
        "one_shot": {"no_retry_or_resume": True,
                     "stages": ["SFT", "M2_PRIME_MERGE", "GRPO"]},
        "authorization_source": "GitHub Issue #17 autonomous conditional authorization; all current preclaim gates PASS",
        "preclaim_report_sha256": preclaim_report_sha256,
    }


def _assert_preclaim_report_matches_fresh(stored: Mapping[str, Any],
                                          fresh: Mapping[str, Any], *,
                                          attempt_id: str,
                                          source_commit: str) -> None:
    """Bind authorization to a persisted report, then repeat all gates live."""
    if (stored.get("status") != "READY_FOR_AUTHORIZATION"
            or stored.get("all_gates") != "PASS"
            or stored.get("claim_created") is not False
            or stored.get("run_roots_created") is not False
            or stored.get("attempt_id") != attempt_id
            or stored.get("source_commit", {}).get("actual_commit") != source_commit):
        raise Task98ProductionError("persisted preclaim report is not a valid no-claim authorization basis")
    if (fresh.get("status") != "READY_FOR_AUTHORIZATION"
            or fresh.get("claim_created") is not False
            or fresh.get("run_roots_created") is not False
            or fresh.get("attempt_id") != attempt_id
            or fresh.get("source_commit", {}).get("actual_commit") != source_commit):
        raise Task98ProductionError("fresh preclaim did not reproduce all authorization gates")
    # These fields are identities/contracts, not volatile resource snapshots.
    # The fresh report separately contains new GPU/RAM/disk and Ray-child data.
    for key in ("source_files_sha256", "binding_hashes", "sft", "grpo", "evaluator"):
        if stored.get(key) != fresh.get(key):
            raise Task98ProductionError(f"persisted preclaim identity changed before claim: {key}")


def _validate_authorization_bytes(auth_raw: bytes, *, verified_sha256: str,
                                  attempt_id: str, source_commit: str,
                                  preclaim_report: Mapping[str, Any],
                                  preclaim_report_sha256: str) -> dict[str, Any]:
    observed = hashlib.sha256(auth_raw).hexdigest()
    if not verified_sha256 or observed != verified_sha256.lower():
        raise Task98ProductionError("authorization bytes do not match GitHub reverse-verified SHA256")
    auth = json.loads(auth_raw)
    expected = build_authorization(attempt_id=attempt_id, source_commit=source_commit,
                                   report=preclaim_report,
                                   preclaim_report_sha256=preclaim_report_sha256)
    if auth != expected:
        raise Task98ProductionError("authorization fields differ from the exact preclaim/source/input binding")
    return auth


def _record_stage(attempt_root: Path, stage: str, status: str,
                  details: Mapping[str, Any]) -> None:
    path = attempt_root / f"TASK98_STAGE_{stage}_{status}.json"
    write_new_json(path, {"stage": stage, "status": status,
                         "created_unix": time.time(), **dict(details)})


def _load_schedule_expectations() -> dict[int, list[str]]:
    _ = pf._verify_train_schedule()
    schedule = json.loads(pf.SCHEDULE_MANIFEST.read_text(encoding="utf-8"))
    parquet_rows = pf._read_train_rows()
    by_update: dict[int, list[str]] = {}
    for row in parquet_rows:
        extra = row.get("extra_info") or {}
        update = int(extra["schedule_update"])
        task_id = str(extra["task_id"])
        by_update.setdefault(update, []).append(task_id)
    expected: dict[int, list[str]] = {}
    for row in schedule["entries"]:
        update = int(row["update"])
        expected.setdefault(update, []).append(str(row["task_id"]))
    if set(by_update) != set(expected):
        raise Task98ProductionError("Task98 GRPO accounting schedule update IDs differ from frozen Parquet")
    for update in range(1, MAX_UPDATES + 1):
        if (by_update[update] != expected[update]
                or len(set(by_update[update])) != 4
                or len(expected[update]) != 4):
            raise Task98ProductionError(f"Task98 frozen TRAIN10 order mismatch at update {update}")
    return expected


def _validate_request_attempt_counters(batches: list[Mapping[str, Any]],
                                       requests: list[Mapping[str, Any]]) -> dict[int, int]:
    if len(batches) != MAX_UPDATES or not requests:
        raise Task98ProductionError("GRPO request counter evidence lacks five batches or any request attempts")
    by_update = {update: 0 for update in range(1, MAX_UPDATES + 1)}
    for row in requests:
        update = int(row.get("schedule_update", -1))
        if update not in by_update:
            raise Task98ProductionError("GRPO request attempt refers to a non-frozen update")
        by_update[update] += 1
    cumulative = 0
    for update, batch in enumerate(batches, start=1):
        cumulative += by_update[update]
        if (int(batch.get("target_model_call_attempts", -1)) != by_update[update]
                or int(batch.get("target_model_call_attempts_cumulative", -1)) != cumulative):
            raise Task98ProductionError(
                f"GRPO batch {update} request-attempt counters disagree with canonical request events"
            )
    return by_update


def validate_grpo_training_evidence(*, attempt_root: Path, claim_sha256: str,
                                   source_commit: str, m2prime_receipt: Mapping[str, Any],
                                   plan: Mapping[str, Any]) -> dict[str, Any]:
    run_root = attempt_root / "grpo"
    accounting_path = run_root / "metrics/accounting.jsonl"
    stderr_path = run_root / "logs/trainer.stderr.log"
    worker_exit_path = run_root / "WORKER_EXIT.json"
    terminal_path = run_root / "DISPATCH_TERMINAL.json"
    if not all(path.is_file() and not path.is_symlink() for path in
               (accounting_path, stderr_path, worker_exit_path, terminal_path)):
        raise Task98ProductionError("GRPO terminal evidence, accounting, or log is missing")
    worker_exit = _read_json(worker_exit_path)
    terminal = _read_json(terminal_path)
    stage_claim = _read_json(run_root / "TASK98_GRPO_STAGE_CLAIM.json")
    if worker_exit.get("status") != "TRAINER_MAIN_RETURNED" or worker_exit.get("terminal") is not True:
        raise Task98ProductionError("GRPO worker did not report terminal trainer return")
    if terminal.get("return_code") != 0 or terminal.get("claim_consumed") is not True:
        raise Task98ProductionError("GRPO dispatch did not end successfully with its one-shot claim consumed")
    if stage_claim.get("status") != "CLAIM_CONSUMED" or stage_claim.get("master_chain_claim_sha256") != claim_sha256:
        raise Task98ProductionError("GRPO stage claim is not bound to the Task98 master claim")
    if (stage_claim.get("execution_plan_sha256") != plan.get("plan_sha256")
            or plan.get("source_bindings", {}).get("task98_source_commit_sha") != source_commit):
        raise Task98ProductionError("GRPO stage claim/source commit differs from the sealed plan")
    try:
        initializer = provenance.validate_grpo_initializer(plan, m2prime_receipt)
    except Exception as exc:
        raise Task98ProductionError(f"GRPO initializer does not bind the newly merged M2-prime: {exc}") from exc
    if Path(str(initializer.get("model_root", ""))).resolve(strict=True) != (
            attempt_root / "models/m2_prime").resolve(strict=True):
        raise Task98ProductionError("GRPO initializer is not the current attempt's M2-prime output")

    config_path = Path(str(plan.get("resolved_config_path", "")))
    if config_path.is_symlink() or not config_path.is_file():
        raise Task98ProductionError("GRPO sealed resolved config is absent or indirect")
    config_bytes = config_path.read_bytes()
    config_sha = hashlib.sha256(config_bytes).hexdigest()
    if config_sha != plan.get("resolved_config_file_sha256"):
        raise Task98ProductionError("GRPO resolved config changed after its plan was sealed")
    try:
        config_validation = grpo_config.validate_scientific_config(json.loads(config_bytes))
    except Exception as exc:
        raise Task98ProductionError(f"GRPO resolved science config is invalid: {exc}") from exc

    records = [json.loads(line) for line in accounting_path.read_text(encoding="utf-8").splitlines()
               if line.strip()]
    batches = [row for row in records if row.get("event") == "rollout_batch_completed"]
    rollouts = [row for row in records if row.get("event") == "target_model_reward_rollout_completed"]
    requests = [row for row in records if row.get("event") == "target_model_generation_request_attempt"]
    if len(batches) != MAX_UPDATES or len(rollouts) != MAX_ROLLOUTS:
        raise Task98ProductionError(f"GRPO ledger count mismatch: batches={len(batches)}, rollouts={len(rollouts)}")
    expected_schedule = _load_schedule_expectations()
    if len({str(row.get("rollout_id", "")) for row in rollouts}) != MAX_ROLLOUTS or any(
            not row.get("rollout_id") for row in rollouts):
        raise Task98ProductionError("GRPO rollout IDs are missing or reused")
    seen: set[tuple[int, str, int]] = set()
    reward_sum = 0.0
    for row in rollouts:
        update, task, sample = int(row.get("schedule_update", -1)), str(row.get("task_id", "")), int(row.get("sample_index", -1))
        if update not in expected_schedule or task not in expected_schedule[update] or sample not in range(4):
            raise Task98ProductionError("GRPO rollout identity is outside the frozen update/task/sample schedule")
        key = (update, task, sample)
        if key in seen:
            raise Task98ProductionError(f"duplicate GRPO task×rollout slot: {key}")
        seen.add(key)
        reward = float(row.get("reward"))
        if not math.isfinite(reward):
            raise Task98ProductionError("GRPO reward ledger contains NaN/Inf")
        reward_sum += reward
        turns = int(row.get("turn_count", -1))
        if not 0 <= turns <= MAX_TURNS:
            raise Task98ProductionError("GRPO completed rollout turn count is outside frozen H8")
    expected_slots = {(update, task, sample) for update, tasks in expected_schedule.items()
                      for task in tasks for sample in range(4)}
    if seen != expected_slots:
        raise Task98ProductionError("GRPO task×rollout ledger does not cover exactly the 80 frozen slots")

    for index, row in enumerate(batches, start=1):
        if row.get("condition") != "grpo" or int(row.get("target_model_reward_rollouts", -1)) != 16:
            raise Task98ProductionError(f"GRPO batch {index} is not the frozen plain-GRPO 16-rollout batch")
        if int(row.get("critic_model_call_attempts", -1)) != 0 or int(row.get("critic_model_batch_attempts", -1)) != 0:
            raise Task98ProductionError(f"critic activity recorded in GRPO update {index}")
        if int(row.get("target_model_reward_rollouts_cumulative", -1)) != 16 * index:
            raise Task98ProductionError(f"GRPO cumulative rollout counter mismatch at batch {index}")
    if not requests:
        raise Task98ProductionError("GRPO ledger contains no actual generation request attempts")
    for row in requests:
        update, task, sample = int(row.get("schedule_update", -1)), str(row.get("task_id", "")), int(row.get("sample_index", -1))
        turn = int(row.get("turn_index", -1))
        if update not in expected_schedule or task not in expected_schedule[update] or sample not in range(4) or not 0 <= turn < MAX_TURNS:
            raise Task98ProductionError("GRPO request is outside the frozen rollout/task/turn identity")
        if type(row.get("request_seed")) is not int:
            raise Task98ProductionError("GRPO request lacks its actual integer request seed")
    requests_by_update = _validate_request_attempt_counters(batches, requests)

    text = stderr_path.read_text(encoding="utf-8", errors="replace")
    step_values = [int(value) for value in re.findall(r"['\"]trainer/global_step['\"]:\s*(\d+)", text)]
    update_values = [float(value) for value in re.findall(r"['\"]policy/policy_update_steps['\"]:\s*['\"]([0-9.]+)['\"]", text)]
    grad_values = [float(value) for value in re.findall(r"['\"]raw_grad_norm['\"]:\s*([0-9.eE+-]+)", text)]
    kl_values = [float(value) for value in re.findall(r"['\"]policy_kl['\"]:\s*([0-9.eE+-]+)", text)]
    if step_values != [1, 2, 3, 4, 5] or update_values != [1.0] * 5:
        raise Task98ProductionError(f"GRPO trainer log does not prove exactly 5 global updates: {step_values}/{update_values}")
    if len(grad_values) != 5 or len(kl_values) != 5 or not all(
            math.isfinite(value) for value in grad_values + kl_values):
        raise Task98ProductionError("GRPO trainer log lacks five finite gradient/KL metric rows")
    if "Training done!" not in text or "Successfully saved model weights." not in text:
        raise Task98ProductionError("GRPO completion/final export log markers are absent")
    checkpoints = run_root / "checkpoints"
    if checkpoints.exists() and any(path.is_file() for path in checkpoints.rglob("*")):
        raise Task98ProductionError("unexpected intermediate GRPO checkpoints exist under the frozen no-checkpoint contract")
    export_event = [row for row in records if row.get("event") == "final_semantic_export_written"]
    if len(export_event) != 1:
        raise Task98ProductionError("GRPO accounting must contain exactly one final semantic export event")
    expected_export_root = attempt_root / "models/grpo_final"
    if Path(str(export_event[0].get("export_path", ""))).resolve(strict=False) != expected_export_root.resolve(strict=False):
        raise Task98ProductionError("GRPO final export event points outside the unique Task98 export root")
    return {
        "status": "TASK98_GRPO_5_OF_5_UPDATES_80_OF_80_ROLLOUTS_VERIFIED",
        "accounting_sha256": sha256_file(accounting_path),
        "trainer_stderr_sha256": sha256_file(stderr_path),
        "worker_exit_sha256": sha256_file(worker_exit_path),
        "dispatch_terminal_sha256": sha256_file(terminal_path),
        "master_claim_sha256": claim_sha256,
        "stage_claim_sha256": sha256_file(run_root / "TASK98_GRPO_STAGE_CLAIM.json"),
        "global_update_steps": step_values,
        "trainer_policy_update_steps": update_values,
        "raw_grad_norm": grad_values,
        "policy_kl": kl_values,
        "rollout_batches": len(batches), "fresh_unique_rollouts": len(rollouts),
        "generation_request_attempts": len(requests),
        "generation_request_attempts_by_update": requests_by_update,
        "generation_attempt_limit": "not separately frozen for training; each request is bound to one of 80 slots and H8 turns",
        "critic_calls": 0, "teacher_forwards": 0,
        "initializer_binding": initializer,
        "resolved_config_file_sha256": config_sha,
        "resolved_science_validation": config_validation,
        "reward_sum": reward_sum, "mean_reward": reward_sum / MAX_ROLLOUTS,
        "reward_rollout_ids_unique": True,
        "task_rollout_slots_complete": True,
        "frozen_task_order_by_update": expected_schedule,
        "final_export_event": export_event[0],
        "physical_optimizer_step_posthook": "not instrumented in frozen GRPO worker; count is trainer global_step plus policy_update_steps",
    }


def _cpu_loadability(model_root: Path) -> dict[str, Any]:
    """Full CPU weight load without forward/generation or CUDA initialization."""
    import torch
    from transformers import AutoConfig, AutoModelForCausalLM

    if torch.cuda.is_initialized():
        raise Task98ProductionError("CUDA initialized before CPU-only GRPO export loadability preflight")
    config = AutoConfig.from_pretrained(str(model_root), local_files_only=True,
                                        trust_remote_code=False)
    if config.model_type != "qwen3":
        raise Task98ProductionError("Task98 exported config is not Qwen3")
    original_architectures = list(config.architectures or [])
    if original_architectures != ["FSDPQwen3ForCausalLM"]:
        raise Task98ProductionError("Task98 FSDP export architecture metadata is not the frozen value")
    # Match the already verified Task86 loading path in memory only; never edit
    # the immutable export config on disk.
    config.architectures = ["Qwen3ForCausalLM"]
    model = AutoModelForCausalLM.from_pretrained(
        str(model_root), config=config, local_files_only=True, trust_remote_code=False,
        torch_dtype=torch.float32, low_cpu_mem_usage=True, attn_implementation="eager",
    )
    parameter_count = sum(int(parameter.numel()) for parameter in model.parameters())
    del model
    import gc
    gc.collect()
    if torch.cuda.is_initialized():
        raise Task98ProductionError("CUDA initialized during CPU-only final export loadability check")
    return {"status": "PASS", "model_type": config.model_type,
            "on_disk_architectures": original_architectures,
            "in_memory_loader_override": ["Qwen3ForCausalLM"],
            "parameter_count": parameter_count,
            "cuda_initialized": False, "forward_calls": 0,
            "generation_requests": 0}


def _validate_and_write_grpo_receipts(*, attempt_root: Path, claim_sha256: str,
                                      source_commit: str, m2_receipt: Mapping[str, Any],
                                      plan: Mapping[str, Any]) -> dict[str, Any]:
    evidence = validate_grpo_training_evidence(
        attempt_root=attempt_root, claim_sha256=claim_sha256,
        source_commit=source_commit, m2prime_receipt=m2_receipt, plan=plan,
    )
    final_root = attempt_root / "models/grpo_final/global_step_6/policy"
    if final_root.is_symlink() or not final_root.is_dir():
        raise Task98ProductionError(f"Task98 expected final GRPO export missing: {final_root}")
    identity = provenance.artifact_tree_identity(final_root)
    config_path = final_root / "config.json"
    config_sha = sha256_file(config_path)
    if config_sha != prod_provenance.EXPECTED_FSDP_EXPORT_CONFIG_SHA256:
        raise Task98ProductionError("Task98 final GRPO export config does not match frozen FSDP metadata")
    shard_info = merger.verify_seven_shard_index(final_root)
    # Reuse the established Task86 BF16 comparison implementation, but bind
    # both arguments to the new Task98 M2' and current Task98 export.
    import task98_m3_eval_reference as reference
    delta = reference._bfloat16_parameter_delta(
        Path(str(m2_receipt["m2prime_model_root"])), final_root)
    if int(delta.get("changed_tensors", 0)) <= 0 or int(delta.get("changed_elements", 0)) <= 0:
        raise Task98ProductionError("Task98 final GRPO export has no nonzero BF16 parameter change vs M2'")
    loadability = _cpu_loadability(final_root)
    final_export_receipt = {
        "schema": "task98_final_export_receipt_v1",
        "status": "TASK98_FINAL_EXPORT_VALIDATED",
        "training_claim_sha256": claim_sha256,
        "source_commit_sha": source_commit,
        "model_root": str(final_root.resolve(strict=True)),
        "model_tree_hash_algorithm": identity["algorithm"],
        "model_tree_sha256": identity["tree_sha256"],
        "model_config_sha256": config_sha,
        "model_files": identity["files"], "model_bytes": identity["bytes"],
        "seven_shard_index": shard_info,
        "changed_tensor_count_vs_m2prime": int(delta["changed_tensors"]),
        "changed_elements_vs_m2prime": int(delta["changed_elements"]),
        "parameter_delta": delta,
        "cpu_model_loadability": loadability,
        "no_forward_or_generation_for_preflight": True,
        "final_semantic_export_event": evidence["final_export_event"],
        "created_unix": time.time(),
    }
    export_receipt_path = attempt_root / "TASK98_FINAL_EXPORT_RECEIPT.json"
    export_receipt_file_sha = write_new_json(export_receipt_path, final_export_receipt)
    final_identity = {
        "model_role": "TASK98_GRPO_FINAL",
        "model_root": str(final_root.resolve(strict=True)),
        "model_tree_sha256": identity["tree_sha256"],
        "model_config_sha256": config_sha,
        "model_receipt_path": str(export_receipt_path.resolve(strict=True)),
        "model_receipt_sha256": export_receipt_file_sha,
    }
    plan_for_initializer = {"initializer": plan["initializer"]}
    m2_sha = provenance.canonical_sha(dict(m2_receipt))
    grpo_receipt = {
        "schema": "task98_grpo_completion_receipt_v1",
        "status": "TASK98_GRPO_COMPLETE",
        "training_claim_sha256": claim_sha256,
        "source_commit_sha": source_commit,
        "applied_global_updates": MAX_UPDATES,
        "fresh_rollouts": MAX_ROLLOUTS,
        "train_dev_disjoint": True,
        "m2prime_receipt": dict(m2_receipt),
        "m2prime_receipt_sha256": m2_sha,
        "initializer_plan": plan_for_initializer,
        "final_model_identity": final_identity,
        "training_evidence": evidence,
        "final_export_receipt_sha256": export_receipt_file_sha,
        "created_unix": time.time(),
    }
    receipt_path = attempt_root / "TASK98_GRPO_COMPLETE_RECEIPT.json"
    receipt_file_sha = write_new_json(receipt_path, grpo_receipt)
    validated = prod_provenance.validate_grpo_completion_receipt(grpo_receipt)
    return {"receipt_path": str(receipt_path), "receipt_file_sha256": receipt_file_sha,
            "receipt": grpo_receipt, "validated_identity": validated,
            "export_receipt_path": str(export_receipt_path),
            "export_receipt_sha256": export_receipt_file_sha,
            "final_model_tree_sha256": identity["tree_sha256"],
            "parameter_delta": delta, "cpu_loadability": loadability,
            "training_evidence": evidence}


def _write_closeout(attempt_root: Path, *, train_claim_sha256: str,
                    grpo_receipt: Mapping[str, Any], eval_receipt: Mapping[str, Any]) -> Path:
    verified = eval_receipt["verified_results"]
    body = [
        "# Task98-PROD Closeout",
        "",
        "## Outcome",
        "",
        f"- Frozen DEV40: **{verified['success_count']}/40 ({verified['success_rate']:.1%})**.",
        f"- Task98 training claim SHA256: `{train_claim_sha256}`.",
        f"- GRPO completion receipt SHA256: `{sha256_file(attempt_root / 'TASK98_GRPO_COMPLETE_RECEIPT.json')}`.",
        f"- DEV40 receipt SHA256: `{sha256_file(Path(eval_receipt['receipt_path']))}`.",
        "- Evaluation is a repeatedly observed, in-pool exploratory result; not blind, not a significance claim, and not generalization evidence.",
        "",
        "## Frozen reference results",
        "",
        "| Model | DEV40 | Boundary |",
        "|---|---:|---|",
        "| M0 | 20/40 (50%) | historical frozen reference |",
        "| M2 | 9/40 (22.5%) | historical frozen reference |",
        "| M3 | 24/40 (60%) | current previous best |",
        "| Task96 Hindsight | 8/40 (20%) | historical method run |",
        f"| Task98 expanded SFT + GRPO | {verified['success_count']}/40 ({verified['success_rate']:.1%}) | one fixed DEV40 evaluation |",
        "",
        "## Evaluation diagnostics",
        "",
        f"- Parser failures: {verified['parser_failure_count']}",
        f"- Timeouts: {verified['timeout_count']}",
        f"- Generation request attempts: {verified['generation_requests']}",
        "- Evaluation optimizer updates / critic / teacher: 0 / 0 / 0.",
        "",
        "## Scientific boundary",
        "",
        "The Task98 route changes SFT data composition and adds the same frozen five-update GRPO recipe. It does not isolate the effect of SFT data volume alone. The fixed DEV40 has been repeatedly observed; no blind/generalization/significance claim is made.",
        "",
    ]
    path = attempt_root / "TASK98_PROD_CLOSEOUT.md"
    write_new_bytes(path, "\n".join(body).encode("utf-8"))
    return path


def _run_eval_once(*, eval_id: str, grpo_receipt_path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    preflight = evaluator.preflight(eval_id=eval_id, grpo_receipt_path=grpo_receipt_path)
    if preflight.get("status") != "TASK98_DEV40_PREFLIGHT_PASS" or preflight.get("claim_created") is not False:
        raise Task98ProductionError(f"frozen DEV40 preflight did not pass before claim: {preflight.get('status')}")
    result = evaluator.launch(eval_id=eval_id, grpo_receipt_path=grpo_receipt_path)
    if (result.get("status") != "TASK98_DEV40_EVAL_COMPLETE"
            or int(result.get("completed_trajectories", 0)) != 40):
        raise Task98ProductionError("Task98 evaluator did not complete the exact frozen 40-slot manifest")
    receipt_path = Path(str(result["receipt_path"]))
    receipt = _read_json(receipt_path)
    verified = receipt.get("verified_results", {})
    if (receipt.get("status") != "TASK98_DEV40_EVAL_COMPLETE"
            or int(verified.get("completed_trajectories", 0)) != 40
            or len(verified.get("slot_results", [])) != 40
            or int(receipt.get("optimizer_updates", -1)) != 0
            or int(receipt.get("critic_calls", -1)) != 0
            or int(receipt.get("teacher_forwards", -1)) != 0):
        raise Task98ProductionError("Task98 DEV40 receipt is incomplete or reports forbidden activity")
    return result, receipt


def _successful_full_eval_exists(eval_id: str) -> bool:
    paths = evaluator._attempt_paths(eval_id)
    if not paths["receipt"].is_file() or paths["receipt"].is_symlink():
        return False
    receipt = _read_json(paths["receipt"])
    results = receipt.get("verified_results", {})
    return (receipt.get("status") == "TASK98_DEV40_EVAL_COMPLETE"
            and int(results.get("completed_trajectories", 0)) == 40
            and len(results.get("slot_results", [])) == 40)


def evaluate_technical_replacement(*, attempt_id: str, eval_id: str) -> dict[str, Any]:
    """Run only an authorized full DEV40 technical replacement after eval-01 failure."""
    if eval_id not in {"eval-01", "eval-02"}:
        raise Task98ProductionError("Task98 allows only eval-01 and one technical replacement eval-02")
    attempt_root = _attempt_path(attempt_id)
    if attempt_root.is_symlink() or not attempt_root.is_dir():
        raise Task98ProductionError("Task98 training attempt root is absent or indirect")
    claim_path = attempt_root / TRAIN_CLAIM_NAME
    grpo_receipt_path = attempt_root / "TASK98_GRPO_COMPLETE_RECEIPT.json"
    if not claim_path.is_file() or not grpo_receipt_path.is_file():
        raise Task98ProductionError("DEV40 requires the already-consumed training claim and validated GRPO receipt")
    receipt = _read_json(grpo_receipt_path)
    prod_provenance.validate_grpo_completion_receipt(receipt)
    claims = [evaluator._attempt_paths(name)["claim"] for name in ("eval-01", "eval-02")]
    if sum(path.is_file() for path in claims) >= MAX_EVAL_CLAIMS:
        raise Task98ProductionError("Task98 two-evaluation-claim cap is exhausted")
    if eval_id == "eval-02":
        if _successful_full_eval_exists("eval-01") or _successful_full_eval_exists("eval-02"):
            raise Task98ProductionError("a valid complete 40-slot DEV40 already exists; no score-driven re-evaluation")
        failure_path = attempt_root / "TASK98_EVAL_FAILURE.json"
        if not failure_path.is_file() or failure_path.is_symlink():
            raise Task98ProductionError("eval-02 requires a sealed eval-01 technical failure record")
        failure = _read_json(failure_path)
        if failure.get("status") != "TASK98_EVAL_FAILED_TRAINING_COMPLETE":
            raise Task98ProductionError("eval-02 is allowed only after an evidenced technical eval-01 failure")
        eval01_claim = evaluator._attempt_paths("eval-01")["claim"]
        eval01_failure = evaluator._attempt_paths("eval-01")["root"] / "TASK98_DEV40_EVAL_FAILURE.json"
        if eval01_claim.exists() and not eval01_failure.is_file():
            raise Task98ProductionError("eval-01 claim exists without a terminal failure receipt; state is unknown")
    else:
        if any(path.exists() or path.is_symlink() for path in evaluator._attempt_paths("eval-01").values()):
            raise Task98ProductionError("eval-01 already has state; no retry or reuse")

    _record_stage(attempt_root, f"{eval_id.upper()}_PREFLIGHT", "STARTED", {
        "grpo_receipt_sha256": sha256_file(grpo_receipt_path),
    })
    try:
        preflight, _ = _run_eval_once(eval_id=eval_id, grpo_receipt_path=grpo_receipt_path)
        _record_stage(attempt_root, f"{eval_id.upper()}_PREFLIGHT", "COMPLETE", {"preflight": preflight})
        _record_stage(attempt_root, eval_id.upper(), "COMPLETE", {
            "receipt_path": str(evaluator._attempt_paths(eval_id)["receipt"]),
            "receipt_sha256": sha256_file(evaluator._attempt_paths(eval_id)["receipt"]),
        })
    except BaseException as exc:
        failure_path = attempt_root / "TASK98_EVAL_FAILURE.json"
        if not failure_path.exists():
            write_new_json(failure_path, {
                "status": "TASK98_EVAL_FAILED_TRAINING_COMPLETE",
                "attempt_id": attempt_id, "eval_id": eval_id,
                "exception_type": type(exc).__name__, "exception": str(exc),
                "traceback": traceback.format_exc()[-12000:],
                "eval_claim_exists": evaluator._attempt_paths(eval_id)["claim"].is_file(),
                "grpo_receipt_sha256": sha256_file(grpo_receipt_path),
                "retry_or_resume_allowed": False,
                "created_unix": time.time(),
            })
        raise

    eval_receipt_path = evaluator._attempt_paths(eval_id)["receipt"]
    eval_receipt = _read_json(eval_receipt_path)
    closeout = _write_closeout(attempt_root, train_claim_sha256=sha256_file(claim_path),
                               grpo_receipt=receipt, eval_receipt=eval_receipt)
    final = {
        "status": "TASK98_PROD_COMPLETE", "attempt_id": attempt_id,
        "training_claim_sha256": sha256_file(claim_path),
        "source_commit_sha": receipt.get("source_commit_sha"),
        "sft_optimizer_updates": int(_read_json(attempt_root / "sft/TASK98_SFT_RECEIPT.json").get("optimizer_updates", 0)),
        "grpo_updates": MAX_UPDATES, "grpo_rollouts": MAX_ROLLOUTS,
        "dev40_eval_id": eval_id, "dev40_completed": 40,
        "dev40_success_count": eval_receipt["verified_results"]["success_count"],
        "dev40_success_rate": eval_receipt["verified_results"]["success_rate"],
        "grpo_receipt_sha256": sha256_file(grpo_receipt_path),
        "eval_receipt_sha256": sha256_file(eval_receipt_path),
        "closeout_path": str(closeout), "created_unix": time.time(),
    }
    complete_path = attempt_root / "TASK98_PROD_COMPLETE.json"
    if complete_path.exists() or complete_path.is_symlink():
        raise Task98ProductionError("Task98 complete receipt already exists; refusing to overwrite")
    write_new_json(complete_path, final)
    return final


def finalize_existing_full_eval(*, attempt_id: str, eval_id: str) -> dict[str, Any]:
    """Write only the offline closeout after an already valid 40/40 receipt."""
    attempt_root = _attempt_path(attempt_id)
    if eval_id not in {"eval-01", "eval-02"}:
        raise Task98ProductionError("Task98 finalization requires a predeclared evaluation identity")
    complete_path = attempt_root / "TASK98_PROD_COMPLETE.json"
    if complete_path.exists() or complete_path.is_symlink():
        raise Task98ProductionError("Task98 closeout already exists; refusing to replace it")
    grpo_receipt_path = attempt_root / "TASK98_GRPO_COMPLETE_RECEIPT.json"
    eval_paths = evaluator._attempt_paths(eval_id)
    if not grpo_receipt_path.is_file() or not eval_paths["receipt"].is_file():
        raise Task98ProductionError("offline finalization requires existing GRPO and DEV40 receipts")
    grpo_receipt = _read_json(grpo_receipt_path)
    prod_provenance.validate_grpo_completion_receipt(grpo_receipt)
    eval_receipt = _read_json(eval_paths["receipt"])
    verified = eval_receipt.get("verified_results", {})
    if (eval_receipt.get("status") != "TASK98_DEV40_EVAL_COMPLETE"
            or int(verified.get("completed_trajectories", 0)) != 40
            or len(verified.get("slot_results", [])) != 40):
        raise Task98ProductionError("existing evaluation receipt is not a valid complete frozen DEV40")
    claim_path = attempt_root / TRAIN_CLAIM_NAME
    if not claim_path.is_file():
        raise Task98ProductionError("offline finalization lacks the consumed Task98 train claim")
    closeout = _write_closeout(attempt_root, train_claim_sha256=sha256_file(claim_path),
                               grpo_receipt=grpo_receipt, eval_receipt=eval_receipt)
    final = {
        "status": "TASK98_PROD_COMPLETE", "attempt_id": attempt_id,
        "training_claim_sha256": sha256_file(claim_path),
        "source_commit_sha": grpo_receipt.get("source_commit_sha"),
        "sft_optimizer_updates": int(_read_json(attempt_root / "sft/TASK98_SFT_RECEIPT.json").get("optimizer_updates", 0)),
        "grpo_updates": MAX_UPDATES, "grpo_rollouts": MAX_ROLLOUTS,
        "dev40_eval_id": eval_id, "dev40_completed": 40,
        "dev40_success_count": verified["success_count"],
        "dev40_success_rate": verified["success_rate"],
        "grpo_receipt_sha256": sha256_file(grpo_receipt_path),
        "eval_receipt_sha256": sha256_file(eval_paths["receipt"]),
        "closeout_path": str(closeout), "created_unix": time.time(),
        "finalization_mode": "offline receipt-only; no evaluation rerun",
    }
    write_new_json(complete_path, final)
    return final


def execute(*, attempt_id: str, source_commit: str, authorization_path: Path,
            verified_authorization_sha256: str,
            preclaim_report_path: Path) -> dict[str, Any]:
    """Consume one chain claim and run stages strictly once in this process."""
    if sys.executable != str(pf.PINNED_PYTHON) or socket.gethostname() != "lh4090-node031":
        raise Task98ProductionError("Task98 execution requires the pinned host/Python")
    _assert_claim_budget(attempt_id)
    report_path = Path(preclaim_report_path)
    if (report_path.is_symlink() or not report_path.is_file()
            or report_path.parent.resolve(strict=True) != STATUS_ROOT.resolve(strict=True)
            or not report_path.name.startswith(f"TASK98_PROD_PRECLAIM_{attempt_id}_")):
        raise Task98ProductionError("execute requires this attempt's persisted preclaim report under the frozen status root")
    stored_report = _read_json(report_path)
    stored_report_sha = sha256_file(report_path)
    fresh_report = preclaim(attempt_id=attempt_id, source_commit=source_commit,
                            persist_report=False)
    _assert_preclaim_report_matches_fresh(
        stored_report, fresh_report, attempt_id=attempt_id,
        source_commit=source_commit,
    )
    auth_raw = authorization_path.read_bytes()
    auth = _validate_authorization_bytes(
        auth_raw, verified_sha256=verified_authorization_sha256,
        attempt_id=attempt_id, source_commit=source_commit,
        preclaim_report=stored_report,
        preclaim_report_sha256=stored_report_sha,
    )
    attempt_root = _attempt_path(attempt_id)
    attempts_parent = ATTEMPTS_ROOT
    attempts_parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    attempt_root.mkdir(mode=0o700, parents=False, exist_ok=False)
    claim_path = attempt_root / TRAIN_CLAIM_NAME
    claim_sha = write_new_bytes(claim_path, auth_raw)
    if claim_sha != verified_authorization_sha256:
        raise Task98ProductionError("copied master claim bytes differ from GitHub-verified authorization")
    # From this point the master claim is consumed. Every exception is sealed;
    # this process never retries or resumes a stage.
    (attempt_root / "sft").mkdir(mode=0o700)
    write_new_json(attempt_root / "TASK98_TRAIN_CHAIN_STARTED.json", {
        "status": "TASK98_TRAIN_CHAIN_CLAIM_CONSUMED",
        "attempt_id": attempt_id, "claim_sha256": claim_sha,
        "source_commit_sha": source_commit, "created_unix": time.time(),
        "model_calls_before_claim": 0, "generation_requests_before_claim": 0,
        "optimizer_updates_before_claim": 0,
    })
    os.environ.update({
        "TASK98_PROD_TRAIN_CLAIM_SHA256": claim_sha,
        "TASK98_SFT_CONFIG_SHA256": sha256_file(sft.TASK98_CONFIG),
        "TASK98_SOURCE_COMMIT": source_commit,
        "TASK98_ATTEMPT_ID": attempt_id,
    })
    active_stage = "SFT"
    try:
        _record_stage(attempt_root, "SFT", "STARTED", {"claim_sha256": claim_sha})
        sft_result = sft.launch_sft_worker(
            claim_path=claim_path, run_root=attempt_root / "sft",
            claim_sha256=claim_sha, source_commit=source_commit,
        )
        sft_receipt_path = attempt_root / "sft/TASK98_SFT_RECEIPT.json"
        sft_receipt = _read_json(sft_receipt_path)
        sft_validation = provenance.validate_sft_receipt(
            sft_receipt, task98_sft_config_sha256=sha256_file(sft.TASK98_CONFIG))
        if int(sft_receipt.get("optimizer_updates", -1)) != 34:
            raise Task98ProductionError("SFT receipt did not prove its Trainer-resolved 34 updates")
        _record_stage(attempt_root, "SFT", "COMPLETE", {
            "receipt_path": str(sft_receipt_path),
            "receipt_sha256": sha256_file(sft_receipt_path),
            "launch_result": sft_result, "validation": sft_validation,
        })

        active_stage = "MERGE"
        _record_stage(attempt_root, "MERGE", "STARTED", {"sft_receipt_sha256": sha256_file(sft_receipt_path)})
        os.environ["TASK98_SFT_CONFIG_SHA256"] = sha256_file(sft.TASK98_CONFIG)
        merge_root = merger.expected_m2prime_root(attempt_root)
        merge_result = merger.execute_merge(
            sft_receipt_path=sft_receipt_path,
            m2prime_root=merge_root,
            run_root=attempt_root,
        )
        merge_receipt_path = attempt_root / "TASK98_M2_PRIME_MERGE_RECEIPT.json"
        merge_receipt = _read_json(merge_receipt_path)
        m2prime_receipt = provenance.build_m2prime_receipt(
            sft_receipt, merge_receipt,
            task98_sft_config_sha256=sha256_file(sft.TASK98_CONFIG),
        )
        m2prime_provenance_path = attempt_root / "TASK98_M2_PRIME_PROVENANCE_RECEIPT.json"
        write_new_json(m2prime_provenance_path, m2prime_receipt)
        _record_stage(attempt_root, "MERGE", "COMPLETE", {
            "merge_result": merge_result,
            "merge_receipt_sha256": sha256_file(merge_receipt_path),
            "m2prime_provenance_receipt_sha256": sha256_file(m2prime_provenance_path),
            "m2prime_tree_sha256": m2prime_receipt["m2prime_tree_sha256"],
        })

        # GRPO preflight and actual CPU Ray child/template checks occur before
        # the GRPO-stage claim. The master chain claim remains the sole train
        # claim; the inner claim is the worker's required one-shot boundary.
        pf.configure_attempt_root(attempt_root)
        import task98_grpo_runner as grpo_runner
        grpo_runner.PRODUCTION_PACKAGE_ROOT = pf.BUNDLE_ROOT
        grpo_runner.PRODUCTION_OPERATION_ROOT = pf.PRODUCTION_OPERATION_ROOT
        bundle_root = pf.BUNDLE_ROOT
        active_stage = "GRPO_PREFLIGHT"
        _record_stage(attempt_root, "GRPO_PREFLIGHT", "STARTED", {
            "m2prime_tree_sha256": m2prime_receipt["m2prime_tree_sha256"]})
        prepared = grpo_runner._write_prepared_bundle(bundle_root)
        preflight = grpo_runner._preflight_bundle(bundle_root)
        plan = grpo_runner.read_plan(bundle_root)
        if preflight.get("status") != "TASK98_GRPO_LAUNCHER_EQUIVALENT_PREFLIGHT_PASS_PENDING_TRAIN_CHAIN_CLAIM":
            raise Task98ProductionError("Task98 full post-merge GRPO preflight did not PASS")
        _record_stage(attempt_root, "GRPO_PREFLIGHT", "COMPLETE", {
            "prepare_attestation": prepared, "launch_preflight": preflight,
            "execution_plan_sha256": plan["plan_sha256"],
        })

        active_stage = "GRPO"
        _record_stage(attempt_root, "GRPO", "STARTED", {
            "master_claim_sha256": claim_sha,
            "execution_plan_sha256": plan["plan_sha256"],
        })
        pid = grpo_runner.dispatch_once(
            bundle_root=bundle_root,
            auth_path=claim_path,
            run_root=pf.RUN_ROOT,
            live_preflight=lambda _plan: grpo_runner._preflight_bundle(bundle_root),
            verified_authorization_sha256=claim_sha,
        )
        accounting = validate_grpo_training_evidence(
            attempt_root=attempt_root, claim_sha256=claim_sha,
            source_commit=source_commit, m2prime_receipt=m2prime_receipt,
            plan=plan,
        )
        grpo_completion = _validate_and_write_grpo_receipts(
            attempt_root=attempt_root, claim_sha256=claim_sha,
            source_commit=source_commit, m2_receipt=m2prime_receipt,
            plan=plan,
        )
        _record_stage(attempt_root, "GRPO", "COMPLETE", {
            "pid": pid, "accounting": accounting,
            "grpo_receipt_path": grpo_completion["receipt_path"],
            "grpo_receipt_sha256": grpo_completion["receipt_file_sha256"],
            "final_model_tree_sha256": grpo_completion["final_model_tree_sha256"],
        })

        grpo_receipt_path = Path(grpo_completion["receipt_path"])
        active_stage = "EVAL_PREFLIGHT"
        _record_stage(attempt_root, "EVAL_PREFLIGHT", "STARTED", {
            "grpo_receipt_sha256": sha256_file(grpo_receipt_path)})
        eval_preflight = evaluator.preflight(eval_id="eval-01", grpo_receipt_path=grpo_receipt_path)
        if (eval_preflight.get("status") != "TASK98_DEV40_PREFLIGHT_PASS"
                or eval_preflight.get("claim_created") is not False):
            raise Task98ProductionError(f"Task98 DEV40 preflight did not pass: {eval_preflight.get('status')}")
        _record_stage(attempt_root, "EVAL_PREFLIGHT", "COMPLETE", {"preflight": eval_preflight})

        active_stage = "EVAL"
        _record_stage(attempt_root, "EVAL", "STARTED", {
            "eval_id": "eval-01", "grpo_receipt_sha256": sha256_file(grpo_receipt_path)})
        eval_result = evaluator.launch(eval_id="eval-01", grpo_receipt_path=grpo_receipt_path)
        if (eval_result.get("status") != "TASK98_DEV40_EVAL_COMPLETE"
                or int(eval_result.get("completed_trajectories", 0)) != 40):
            raise Task98ProductionError("Task98 evaluator did not complete the exact frozen 40-slot manifest")
        eval_receipt_path = Path(str(eval_result["receipt_path"]))
        eval_receipt = _read_json(eval_receipt_path)
        if eval_receipt.get("verified_results", {}).get("completed_trajectories") != 40:
            raise Task98ProductionError("Task98 DEV40 receipt is not a full canonical 40/40 ledger")
        _record_stage(attempt_root, "EVAL", "COMPLETE", {
            "eval_result": eval_result,
            "eval_receipt_sha256": sha256_file(eval_receipt_path),
        })
        closeout = _write_closeout(attempt_root, train_claim_sha256=claim_sha,
                                   grpo_receipt=grpo_completion["receipt"],
                                   eval_receipt=eval_receipt)
        final = {
            "status": "TASK98_PROD_COMPLETE",
            "attempt_id": attempt_id,
            "training_claim_sha256": claim_sha,
            "source_commit_sha": source_commit,
            "sft_optimizer_updates": 34,
            "grpo_updates": MAX_UPDATES, "grpo_rollouts": MAX_ROLLOUTS,
            "dev40_completed": 40,
            "dev40_success_count": eval_result["success_count"],
            "dev40_success_rate": eval_result["success_rate"],
            "grpo_receipt_sha256": sha256_file(grpo_receipt_path),
            "eval_receipt_sha256": sha256_file(eval_receipt_path),
            "closeout_path": str(closeout),
            "created_unix": time.time(),
        }
        final_path = attempt_root / "TASK98_PROD_COMPLETE.json"
        write_new_json(final_path, final)
        return final
    except BaseException as exc:
        eval_phase = active_stage in {"EVAL_PREFLIGHT", "EVAL"}
        failure_path = attempt_root / (
            "TASK98_EVAL_FAILURE.json" if eval_phase else "TASK98_TRAIN_CHAIN_FAILURE.json"
        )
        if not failure_path.exists():
            try:
                write_new_json(failure_path, {
                    "status": ("TASK98_EVAL_FAILED_TRAINING_COMPLETE" if eval_phase
                               else "TASK98_TRAIN_CHAIN_FAILED_CLAIM_CONSUMED"),
                    "failed_stage": active_stage,
                    "attempt_id": attempt_id,
                    "training_claim_sha256": claim_sha,
                    "source_commit_sha": source_commit,
                    "exception_type": type(exc).__name__,
                    "exception": str(exc),
                    "traceback": traceback.format_exc()[-12000:],
                    "sft_receipt_exists": (attempt_root / "sft/TASK98_SFT_RECEIPT.json").is_file(),
                    "merge_receipt_exists": (attempt_root / "TASK98_M2_PRIME_MERGE_RECEIPT.json").is_file(),
                    "grpo_stage_claim_exists": (attempt_root / "grpo/TASK98_GRPO_STAGE_CLAIM.json").is_file(),
                    "eval01_claim_exists": (TASK_ROOT / "evaluations/eval-01/TASK98_DEV40_EVAL_CLAIM.json").is_file(),
                    "completed_grpo_receipt_exists": (attempt_root / "TASK98_GRPO_COMPLETE_RECEIPT.json").is_file(),
                    "retry_or_resume_allowed": False,
                    "created_unix": time.time(),
                })
            except Exception:
                pass
        raise


def status_snapshot(attempt_id: str) -> dict[str, Any]:
    attempt = _attempt_path(attempt_id)
    if not attempt.exists():
        return {"status": "NO_ATTEMPT_ROOT", "attempt_id": attempt_id,
                "claim_count": len(_claim_paths())}
    files = {}
    for name in (TRAIN_CLAIM_NAME, "TASK98_TRAIN_CHAIN_STARTED.json",
                 "TASK98_TRAIN_CHAIN_FAILURE.json", "TASK98_PROD_COMPLETE.json",
                 "TASK98_GRPO_COMPLETE_RECEIPT.json", "TASK98_EVAL_FAILURE.json"):
        path = attempt / name
        if path.is_file() and not path.is_symlink():
            files[name] = {"sha256": sha256_file(path), "record": _read_json(path)}
    return {"status": "ATTEMPT_PRESENT", "attempt_id": attempt_id,
            "claim_count": len(_claim_paths()), "files": files}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("preclaim", "make-authorization", "execute", "evaluate", "finalize", "status"), required=True)
    parser.add_argument("--attempt-id", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--authorization", type=Path)
    parser.add_argument("--verified-authorization-sha256")
    parser.add_argument("--preclaim-report", type=Path)
    parser.add_argument("--eval-id", choices=("eval-01", "eval-02"))
    args = parser.parse_args()
    if args.mode == "preclaim":
        result = preclaim(attempt_id=args.attempt_id, source_commit=args.source_commit)
    elif args.mode == "make-authorization":
        if args.preclaim_report is None:
            raise SystemExit("--preclaim-report required")
        result = build_authorization(
            attempt_id=args.attempt_id, source_commit=args.source_commit,
            report=_read_json(args.preclaim_report),
            preclaim_report_sha256=sha256_file(args.preclaim_report),
        )
    elif args.mode == "execute":
        if (args.authorization is None or not args.verified_authorization_sha256
                or args.preclaim_report is None):
            raise SystemExit("--authorization, --verified-authorization-sha256, and --preclaim-report are required")
        result = execute(
            attempt_id=args.attempt_id, source_commit=args.source_commit,
            authorization_path=args.authorization,
            verified_authorization_sha256=args.verified_authorization_sha256,
            preclaim_report_path=args.preclaim_report,
        )
    elif args.mode == "evaluate":
        if args.eval_id is None:
            raise SystemExit("--eval-id is required for evaluate mode")
        result = evaluate_technical_replacement(attempt_id=args.attempt_id,
                                                eval_id=args.eval_id)
    elif args.mode == "finalize":
        if args.eval_id is None:
            raise SystemExit("--eval-id is required for finalize mode")
        result = finalize_existing_full_eval(attempt_id=args.attempt_id,
                                             eval_id=args.eval_id)
    else:
        result = status_snapshot(args.attempt_id)
    print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
