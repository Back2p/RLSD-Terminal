#!/usr/bin/env python3
"""Task98 SFT-only launcher.

``preflight`` is model-free and read-only. ``dispatch`` is the future,
claim-gated one-shot production entrypoint. This file is not invoked by
Task110 against production inputs with dispatch mode.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Any, Mapping

HERE = Path(__file__).resolve().parent
HANDOFF = HERE.parents[1]
REPO_ROOT = HERE.parents[2]
TASK98_RUNTIME = HANDOFF / "task98" / "runtime"
TASK98R_RUNTIME = HANDOFF / "task98r" / "runtime"
TASK110_CONFIG = HANDOFF / "task110" / "config"
for _path in (str(TASK98_RUNTIME), str(TASK98R_RUNTIME)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from task98_executor_common import (  # noqa: E402
    append_jsonl_fsync, read_json, reject_symlink_components, sha256_file,
    write_json_exclusive,
)
from task98_sft_executor import (  # noqa: E402
    ADAPTER_DIRNAME, EXPECTED_UPDATES, SFT_ONLY_EVENTS_NAME,
    SFT_ONLY_RECEIPT_NAME, SFT_ONLY_RUN_STARTED_NAME, SFT_ONLY_STATUS,
    SFTPaths, execute_sft_only_worker,
    validate_sft_inputs,
)
from task98_sft_only_claim import (  # noqa: E402
    SFT_ONLY_AUTHORIZED_STAGES, SFT_ONLY_CLAIM_CONSUMED_SCHEMA,
    SFT_ONLY_CLAIM_SCHEMA, SFT_ONLY_CLAIM_SHA_ENV,
    SFT_ONLY_COMPLETE, validate_sft_only_claim,
    consumed_marker_path, validate_sft_only_completion_receipt,
)

DEPENDENCY_LOCK = TASK110_CONFIG / "task98_sft_only_dependencies.json"
RESOURCE_BUDGET = TASK110_CONFIG / "task98_sft_only_resource_budget.json"
FAILURE_RECEIPT_NAME = "TASK98_SFT_ONLY_FAILURE.json"
TRAIN_LOG_NAME = "torchrun.stdout_stderr.log"


def make_paths(*, dataset: Path, manifest: Path, m0: Path, m0_receipt: Path,
               m0_config: Path, task86_parent_config: Path,
               task98_sft_config: Path, sft_stage_config: Path,
               claim_path: Path, run_root: Path) -> SFTPaths:
    """Build the existing SFT path object without a Merge-stage dependency."""
    return SFTPaths(
        dataset=dataset, manifest=manifest, m0_root=m0,
        m0_receipt=m0_receipt, m0_config=m0_config,
        task86_parent_config=task86_parent_config,
        task98_sft_config=task98_sft_config, claim_path=claim_path,
        run_root=run_root, sft_stage_config=sft_stage_config,
    )


def resolve_actual_trainer_plan_cpu(dataset: Any, *, seed: int = 17) -> dict[str, Any]:
    """Resolve HF Trainer's update count over the actual 8-rank Accelerate shard.

    Uses the real frozen Dataset and installed Transformers/Accelerate code,
    but a tiny CPU-only model and an explicitly constructed rank-0 shard.
    This validates update geometry, not FSDP execution or Qwen training.
    """
    import torch
    from accelerate.data_loader import BatchSamplerShard
    from torch.utils.data import BatchSampler, DataLoader, RandomSampler
    from transformers import Trainer, TrainingArguments
    from task98_sft_runtime import (
        Task98ActionCollator, make_resolved_training_plan, make_task98_trainer,
    )

    if torch.cuda.is_initialized():
        raise RuntimeError("Task110 CPU preflight unexpectedly initialized CUDA")
    with tempfile.TemporaryDirectory(prefix="task110-trainer-plan-cpu-") as output:
        model = torch.nn.Linear(1, 1)
        args = TrainingArguments(
            output_dir=output, use_cpu=True, per_device_train_batch_size=1,
            gradient_accumulation_steps=1, num_train_epochs=1, max_steps=-1,
            remove_unused_columns=False, dataloader_num_workers=0,
            report_to=[], seed=seed, data_seed=seed,
        )
        trainer_cls = make_task98_trainer(Trainer)
        trainer = trainer_cls(
            model=model, args=args, train_dataset=dataset,
            data_collator=Task98ActionCollator(pad_token_id=0),
        )
        sampler = RandomSampler(range(len(dataset)), generator=torch.Generator().manual_seed(seed))
        shard = BatchSamplerShard(
            BatchSampler(sampler, batch_size=1, drop_last=False),
            num_processes=8, process_index=0, split_batches=False, even_batches=True,
        )
        rank_loader = DataLoader(
            dataset, batch_sampler=shard,
            collate_fn=Task98ActionCollator(pad_token_id=0),
        )
        plan = make_resolved_training_plan(trainer, rank_loader)
        if (plan["train_dataloader_steps"], plan["optimizer_updates_per_epoch"],
                plan["gradient_accumulation_steps"], plan["max_steps"]) != (34, 34, 1, 34):
            raise RuntimeError(f"Installed Trainer did not resolve the frozen 34-update plan: {plan}")
        if torch.cuda.is_initialized():
            raise RuntimeError("Task110 CPU preflight initialized CUDA during Trainer planning")
        return {**plan, "rank": 0, "world_size": 8,
                "shard_source": "Accelerate BatchSamplerShard over frozen 272-row Dataset",
                "tiny_cpu_model_only": True, "forward_calls": 0,
                "model_loads": 0, "cuda_initialized": False}


def validate_sft_only_preflight(paths: SFTPaths, *, repo_root: Path = REPO_ROOT,
                                dependency_manifest: Path = DEPENDENCY_LOCK,
                                require_claim_absent: bool = True,
                                require_run_root_absent: bool = True) -> dict[str, Any]:
    """Validate real frozen inputs and exact SFT-only runtime, without writes."""
    from task98_sft_only_claim import (
        build_sft_only_binding, dependency_identity, runtime_file_identity,
        resolve_clean_source_commit,
    )

    input_record = validate_sft_inputs(
        paths,
        require_claim_absent=require_claim_absent,
        require_run_root_absent=require_run_root_absent,
        require_merge_stage_config=False,
    )
    dependencies = dependency_identity(repo_root, dependency_manifest)
    runtime = runtime_file_identity(repo_root)
    binding = build_sft_only_binding(
        repo_root=repo_root, input_bindings=input_record["bindings"],
        dependency_manifest=dependency_manifest, run_root=paths.run_root,
    )
    plan = resolve_actual_trainer_plan_cpu(input_record["_dataset_object"], seed=17)
    source_commit = resolve_clean_source_commit(repo_root)
    if source_commit != binding["source_commit_sha"]:
        raise RuntimeError("Task110 source commit changed during preflight")
    return {
        "schema": "TASK98_SFT_ONLY_PREFLIGHT_V1",
        "status": "SFT_ONLY_INPUT_PREFLIGHT_PASS",
        "claim_schema": SFT_ONLY_CLAIM_SCHEMA,
        "authorized_stages": list(SFT_ONLY_AUTHORIZED_STAGES),
        "source_commit_sha": source_commit,
        "runtime_identity": runtime,
        "dependency_identity": dependencies,
        "frozen_input_identity": {
            "data": input_record["data_identity"],
            "m0": input_record["m0_identity"],
            "science_config_sha256": input_record["task98_sft_config_sha256"],
            "sft_stage_config_sha256": input_record["stage_config_sha256"]["sft"],
        },
        "candidate_optimizer_updates": plan["max_steps"],
        "trainer_plan": plan,
        "binding": binding,
        "paths": input_record["paths"],
        "model_loads": 0,
        "training_forwards": 0,
        "optimizer_updates": 0,
        "merge": 0,
        "grpo": 0,
        "evaluation": 0,
        "claim_created": False,
        "run_root_created": False,
        "dispatch_called": False,
        "live_gpu_resource_check_performed": False,
    }


def _available_ram_bytes() -> int:
    meminfo = Path("/proc/meminfo")
    if not meminfo.is_file():
        raise RuntimeError("Task110 launch gate requires Linux /proc/meminfo")
    for line in meminfo.read_text(encoding="ascii").splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    raise RuntimeError("Task110 could not read MemAvailable from /proc/meminfo")


def _existing_filesystem_path(path: Path) -> Path:
    target = Path(path)
    while not target.exists():
        parent = target.parent
        if parent == target:
            raise FileNotFoundError("Task110 could not resolve the output filesystem")
        target = parent
    if target.is_symlink():
        raise ValueError("Task110 output filesystem path cannot traverse a symlink")
    return target.resolve(strict=True)


def check_live_resources(run_root: Path, resource_authorization: Mapping[str, Any], *,
                         budget_path: Path = RESOURCE_BUDGET) -> dict[str, Any]:
    """Read-only exclusive GPU, RAM and target-filesystem gates for dispatch."""
    reject_symlink_components(Path(run_root), "Task110 output run root", allow_missing=True)
    budget = read_json(budget_path, "Task110 resource budget")
    gpu_cfg = budget["gpu"]
    host_cfg = budget["host"]
    fs_cfg = budget["output_filesystem"]
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        raise RuntimeError("Task110 launch blocked: nvidia-smi is unavailable")
    gpu_query = subprocess.run(
        [nvidia_smi, "--query-gpu=name,uuid,memory.total,memory.free",
         "--format=csv,noheader,nounits"],
        check=True, capture_output=True, text=True,
    )
    gpu_rows = []
    for line in gpu_query.stdout.splitlines():
        fields = [field.strip() for field in line.split(",")]
        if len(fields) != 4:
            raise RuntimeError("Task110 could not parse nvidia-smi GPU inventory")
        gpu_rows.append({"name": fields[0], "uuid": fields[1],
                         "total_mib": int(fields[2]), "free_mib": int(fields[3])})
    if len(gpu_rows) != int(gpu_cfg["count"]):
        raise RuntimeError("Task110 requires exactly eight visible GPUs")
    expected_uuids = resource_authorization.get("gpu_uuids")
    if not isinstance(expected_uuids, list) or set(expected_uuids) != {r["uuid"] for r in gpu_rows}:
        raise PermissionError("Task110 live GPU UUID set differs from the exclusive claim grant")
    total_floor = int(float(gpu_cfg["minimum_total_vram_gib_per_gpu"]) * (1024 ** 3))
    free_floor = int(float(gpu_cfg["minimum_free_vram_gib_per_gpu_before_start"]) * (1024 ** 3))
    for row in gpu_rows:
        if row["name"] != gpu_cfg["model"]:
            raise RuntimeError(f"Task110 GPU model mismatch for {row['uuid']}: {row['name']}")
        if row["total_mib"] * 1024 * 1024 < total_floor:
            raise RuntimeError(f"Task110 GPU total VRAM below frozen gate: {row['uuid']}")
        if row["free_mib"] * 1024 * 1024 < free_floor:
            raise RuntimeError(f"Task110 GPU free VRAM below frozen gate: {row['uuid']}")
    apps = subprocess.run(
        [nvidia_smi, "--query-compute-apps=gpu_uuid,pid,used_memory",
         "--format=csv,noheader,nounits"],
        check=True, capture_output=True, text=True,
    )
    compute_rows = [line.strip() for line in apps.stdout.splitlines() if line.strip()]
    if compute_rows:
        raise RuntimeError("Task110 requires exclusive GPUs with no pre-existing compute processes")
    available_ram = _available_ram_bytes()
    ram_floor = int(float(host_cfg["minimum_available_ram_gib"]) * (1024 ** 3))
    if available_ram < ram_floor:
        raise RuntimeError("Task110 host available RAM is below the frozen 256-GiB gate")
    fs_path = _existing_filesystem_path(Path(run_root).parent)
    stat = os.statvfs(fs_path)
    free_bytes = stat.f_bavail * stat.f_frsize
    if free_bytes < int(fs_cfg["minimum_free_bytes"]):
        raise RuntimeError("Task110 target output filesystem is below the frozen 32-GiB reserve")
    visible = os.environ.get("CUDA_VISIBLE_DEVICES")
    if visible is not None:
        selected = [item.strip() for item in visible.split(",") if item.strip()]
        if len(selected) != 8 or len(selected) != len(set(selected)):
            raise RuntimeError("Task110 CUDA_VISIBLE_DEVICES must expose eight distinct GPUs")
        if all(item.isdigit() for item in selected):
            if set(selected) != {str(index) for index in range(8)}:
                raise RuntimeError("Task110 numeric CUDA_VISIBLE_DEVICES must select all eight GPUs")
        elif set(selected) != {row["uuid"] for row in gpu_rows}:
            raise RuntimeError("Task110 CUDA_VISIBLE_DEVICES UUIDs differ from the authorized GPU set")
    return {
        "status": "TASK110_LIVE_RESOURCES_PASS",
        "gpu_count": len(gpu_rows), "gpu_rows": gpu_rows,
        "preexisting_compute_processes": 0,
        "available_ram_bytes": available_ram,
        "available_ram_floor_bytes": ram_floor,
        "output_filesystem_path": str(fs_path),
        "output_filesystem_device": os.stat(fs_path).st_dev,
        "output_filesystem_free_bytes": free_bytes,
        "output_filesystem_floor_bytes": int(fs_cfg["minimum_free_bytes"]),
        "resource_budget_sha256": sha256_file(budget_path),
    }


def initialize_sft_only_attempt_once(*, claim_path: Path, paths: SFTPaths,
                                     expected_binding: Mapping[str, Any],
                                     resource_authorization: Mapping[str, Any],
                                     resource_snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """Atomically consume the one attempt by creating a unique run root once."""
    claim_info = validate_sft_only_claim(
        claim_path, run_root=paths.run_root, expected_binding=expected_binding)
    root = Path(paths.run_root)
    reject_symlink_components(root, "Task110 run root", allow_missing=True)
    if root.exists() or root.is_symlink():
        raise FileExistsError("Task110 SFT-only run root exists; attempt is consumed, no retry/resume")
    marker_path = consumed_marker_path(claim_path)
    consumed_marker = {
        "schema": SFT_ONLY_CLAIM_CONSUMED_SCHEMA,
        "status": "SFT_ONLY_CLAIM_CONSUMED",
        "claim_id": claim_info["claim_id"],
        "claim_sha256": claim_info["claim_sha256"],
        "source_commit_sha": claim_info["source_commit_sha"],
        "run_root": str(root.resolve(strict=False)),
        "retry": False,
        "resume": False,
    }
    # Persist the one-shot state outside the run root so deleting a failed run
    # directory cannot make an already-used claim reusable.
    write_json_exclusive(marker_path, consumed_marker)
    try:
        root.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        reject_symlink_components(root.parent, "Task110 run-root parent")
        root.mkdir(mode=0o700, exist_ok=False)
        started = {
            "schema": "TASK98_SFT_ONLY_RUN_STARTED_V1",
            "status": "SFT_ONLY_ATTEMPT_STARTED",
            "claim_id": claim_info["claim_id"],
            "claim_schema": SFT_ONLY_CLAIM_SCHEMA,
            "claim_sha256": claim_info["claim_sha256"],
            "consumed_marker_sha256": sha256_file(marker_path),
            "source_commit_sha": claim_info["source_commit_sha"],
            "authorized_stages": ["SFT"],
            "binding": dict(expected_binding),
            "resource_authorization": dict(resource_authorization),
            "resource_snapshot": dict(resource_snapshot),
            "initial_counters": {"model_loads": 0, "training_forwards": 0,
                                  "optimizer_updates": 0, "merge": 0,
                                  "grpo": 0, "evaluation": 0},
            "retry": False,
            "resume": False,
        }
        digest = write_json_exclusive(root / SFT_ONLY_RUN_STARTED_NAME, started)
    except BaseException as exc:
        failure_path = Path(f"{marker_path}.failure.json")
        try:
            write_json_exclusive(failure_path, {
                "schema": "TASK98_SFT_ONLY_CLAIM_CONSUMPTION_FAILURE_V1",
                "status": "SFT_ONLY_FAILED_BEFORE_TORCHRUN",
                "claim_id": claim_info["claim_id"],
                "claim_sha256": claim_info["claim_sha256"],
                "run_root": str(root.resolve(strict=False)),
                "error_type": type(exc).__name__,
                "retry": False,
                "resume": False,
            })
        except FileExistsError:
            pass
        raise
    return {"status": started["status"], "run_started_sha256": digest,
            "claim_id": claim_info["claim_id"], "claim_sha256": claim_info["claim_sha256"],
            "run_root": str(root.resolve(strict=True))}


def build_torchrun_command(paths: SFTPaths, *, repo_root: Path = REPO_ROOT) -> list[str]:
    """Return the fixed 8-rank no-restart command; does not execute it."""
    return [
        sys.executable, "-m", "torch.distributed.run",
        "--standalone", "--nnodes=1", "--nproc-per-node=8", "--max-restarts=0",
        "--tee=3", "--log-dir", str(Path(paths.run_root) / "torchrun_logs"),
        str(Path(repo_root) / "handoff/task98r/runtime/task98_sft_only_launcher.py"),
        "--mode", "worker",
        "--dataset", str(paths.dataset), "--manifest", str(paths.manifest),
        "--m0", str(paths.m0_root), "--m0-receipt", str(paths.m0_receipt),
        "--m0-config", str(paths.m0_config),
        "--task86-parent-config", str(paths.task86_parent_config),
        "--task98-sft-config", str(paths.task98_sft_config),
        "--sft-stage-config", str(paths.sft_stage_config),
        "--dependency-manifest", str(DEPENDENCY_LOCK),
        "--claim-path", str(paths.claim_path), "--run-root", str(paths.run_root),
        "--repo-root", str(repo_root),
    ]


def _group_exists(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def terminate_owned_process_group(process: subprocess.Popen[Any], *,
                                  grace_seconds: float = 30.0) -> None:
    """Stop only the new session/process group created for this torchrun."""
    # start_new_session=True makes the leader PID the unique PGID. If the
    # torchrun leader exited but left a rank child behind, the group may still
    # exist; clean only that recorded group rather than returning early.
    pgid = process.pid
    if process.poll() is None and os.getpgid(process.pid) != pgid:
        raise RuntimeError("Refusing to signal a process outside the owned torchrun session")
    if not _group_exists(pgid):
        return
    os.killpg(pgid, signal.SIGTERM)
    deadline = time.monotonic() + grace_seconds
    while time.monotonic() < deadline and _group_exists(pgid):
        time.sleep(0.1)
    if _group_exists(pgid):
        # This PID/PGID was created with start_new_session=True by this launcher.
        os.killpg(pgid, signal.SIGKILL)
    if process.poll() is None:
        try:
            process.wait(timeout=max(1.0, grace_seconds))
        except subprocess.TimeoutExpired:
            raise RuntimeError("Owned torchrun process group did not exit after SIGKILL")


def _write_failed_receipt(root: Path, *, claim_info: Mapping[str, Any],
                          run_started_sha256: str, returncode: int | None,
                          error_type: str) -> None:
    failure_path = root / FAILURE_RECEIPT_NAME
    if failure_path.exists() or failure_path.is_symlink():
        raise FileExistsError("Task110 failure receipt exists; preserving original terminal evidence")
    write_json_exclusive(failure_path, {
        "schema": "TASK98_SFT_ONLY_FAILURE_V1",
        "status": "SFT_ONLY_FAILED",
        "claim_id": claim_info["claim_id"],
        "claim_sha256": claim_info["claim_sha256"],
        "source_commit_sha": claim_info["source_commit_sha"],
        "authorized_stages": ["SFT"],
        "run_started_sha256": run_started_sha256,
        "torchrun_returncode": returncode,
        "error_type": error_type,
        "retry": False,
        "resume": False,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    })
    append_jsonl_fsync(root / SFT_ONLY_EVENTS_NAME, {
        "event": "sft_only_failed", "torchrun_returncode": returncode,
        "error_type": error_type,
    })


def _run_owned_torchrun(command: list[str], *, root: Path,
                        env: Mapping[str, str]) -> int:
    log_path = root / TRAIN_LOG_NAME
    if log_path.exists() or log_path.is_symlink():
        raise FileExistsError("Task110 torchrun log path exists; refusing overwrite")
    fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    process: subprocess.Popen[Any] | None = None
    try:
        with os.fdopen(fd, "w", encoding="utf-8", buffering=1) as log:
            process = subprocess.Popen(
                command, cwd=str(REPO_ROOT), env=dict(env), stdout=log,
                stderr=subprocess.STDOUT, text=True, start_new_session=True,
            )
            try:
                return process.wait()
            except BaseException:
                terminate_owned_process_group(process)
                raise
    finally:
        if process is not None and process.poll() is None:
            terminate_owned_process_group(process)
        if log_path.exists():
            with log_path.open("rb") as stream:
                os.fsync(stream.fileno())


def dispatch_sft_only_once(paths: SFTPaths, *, repo_root: Path = REPO_ROOT,
                           dependency_manifest: Path = DEPENDENCY_LOCK) -> dict[str, Any]:
    """Future live path: validate everything, atomically start, torchrun once."""
    # The Task114 wrapper is mandatory for production dispatch. It binds the
    # exact isolated Trainer overlay before any one-shot claim can be consumed.
    from task114_fsdp_v1 import verify_active_runtime
    verify_active_runtime()
    from task98_sft_only_claim import build_sft_only_binding

    preflight = validate_sft_only_preflight(
        paths, repo_root=repo_root, dependency_manifest=dependency_manifest,
        require_claim_absent=False, require_run_root_absent=True,
    )
    claim_info = validate_sft_only_claim(
        paths.claim_path, run_root=paths.run_root,
        expected_binding=preflight["binding"],
    )
    resource_snapshot = check_live_resources(
        paths.run_root, claim_info["resource_authorization"],
    )
    command = build_torchrun_command(paths, repo_root=repo_root)
    if not shutil.which(command[0]) and not Path(command[0]).is_file():
        raise RuntimeError("Task110 pinned Python executable is unavailable")
    # Prove the claim digest is inherited unchanged by every torchrun rank.
    env = dict(os.environ)
    supplied = env.get(SFT_ONLY_CLAIM_SHA_ENV, "")
    if supplied != claim_info["claim_sha256"]:
        raise PermissionError("Task110 dispatch requires the exact exported SFT-only claim SHA256")
    start = initialize_sft_only_attempt_once(
        claim_path=paths.claim_path, paths=paths,
        expected_binding=preflight["binding"],
        resource_authorization=claim_info["resource_authorization"],
        resource_snapshot=resource_snapshot,
    )
    root = Path(paths.run_root)
    try:
        returncode = _run_owned_torchrun(command, root=root, env=env)
        if returncode != 0:
            _write_failed_receipt(
                root, claim_info=claim_info,
                run_started_sha256=start["run_started_sha256"],
                returncode=returncode, error_type="TorchrunNonZeroExit",
            )
            raise subprocess.CalledProcessError(returncode, command)
        receipt_path = root / SFT_ONLY_RECEIPT_NAME
        receipt = read_json(receipt_path, "Task110 SFT-only completion receipt")
        checked = validate_sft_only_completion_receipt(
            receipt, expected_binding=preflight["binding"],
            claim_sha256=claim_info["claim_sha256"],
            run_started_sha256=start["run_started_sha256"],
            receipt_path=receipt_path,
        )
        return {"status": SFT_ONLY_COMPLETE, "completion": checked,
                "receipt_path": str(receipt_path), "run_root": str(root.resolve())}
    except BaseException as exc:
        if not (root / FAILURE_RECEIPT_NAME).exists():
            _write_failed_receipt(
                root, claim_info=claim_info,
                run_started_sha256=start["run_started_sha256"],
                returncode=(returncode if "returncode" in locals() else None),
                error_type=type(exc).__name__,
            )
        raise


def _parse_paths(args: argparse.Namespace) -> SFTPaths:
    return make_paths(
        dataset=args.dataset, manifest=args.manifest, m0=args.m0,
        m0_receipt=args.m0_receipt, m0_config=args.m0_config,
        task86_parent_config=args.task86_parent_config,
        task98_sft_config=args.task98_sft_config,
        sft_stage_config=args.sft_stage_config,
        claim_path=args.claim_path, run_root=args.run_root,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("preflight", "dispatch", "worker"), required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--m0", type=Path, required=True)
    parser.add_argument("--m0-receipt", type=Path, required=True)
    parser.add_argument("--m0-config", type=Path, required=True)
    parser.add_argument("--task86-parent-config", type=Path, required=True)
    parser.add_argument("--task98-sft-config", type=Path, required=True)
    parser.add_argument("--sft-stage-config", type=Path, required=True)
    parser.add_argument("--dependency-manifest", type=Path, default=DEPENDENCY_LOCK)
    parser.add_argument("--claim-path", type=Path, required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    paths = _parse_paths(args)
    if args.mode == "preflight":
        record = validate_sft_only_preflight(
            paths, repo_root=args.repo_root,
            dependency_manifest=args.dependency_manifest,
        )
        print(json.dumps(record, sort_keys=True, indent=2), flush=True)
        return 0
    if args.mode == "dispatch":
        result = dispatch_sft_only_once(
            paths, repo_root=args.repo_root,
            dependency_manifest=args.dependency_manifest,
        )
        print(json.dumps(result, sort_keys=True, indent=2), flush=True)
        return 0
    if args.mode == "worker":
        result = execute_sft_only_worker(
            paths, repo_root=args.repo_root,
            dependency_manifest=args.dependency_manifest,
        )
        print(json.dumps(result, sort_keys=True, indent=2), flush=True)
        return 0
    raise AssertionError("unreachable launcher mode")


if __name__ == "__main__":
    raise SystemExit(main())
