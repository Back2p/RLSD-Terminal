#!/usr/bin/env python3
"""Materialize, preflight, and run the single Task160 C-group training identity."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import pwd
import shutil
import signal
import socket
import subprocess
import sys
import time
from typing import Any, Mapping
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from terminal_rlsd.task160_training import (  # noqa: E402
    TASK117_MODEL_CONFIG_SHA256,
    TASK117_MODEL_PATH,
    TASK117_MODEL_TREE_SHA256,
    TASK160_BUDGET_SCHEMA,
    TASK160_RUN_ID,
    TASK86_SCHEDULE_SHA256,
    TASK86_TRAIN_PARQUET_SHA256,
    validate_task160_c_training_contract,
)


EXPECTED_HOST = "lh4090-node031"
EXPECTED_PYTHON = "3.12.14"
EXPECTED_BASE_CONFIG_SHA256 = "cff0a7237f76d16ae8f7e81ec1f3a790fd31bf22cdc939c905b355e469aabf9c"
EXPECTED_TASK86_ENV = "termigen_formal_v23_h8_screen"
EXPECTED_TASK86_ENTRY = "n20_termigen_adapter:N20TermiGenSkyRLEnv"
EXPECTED_HELPER_ROOT = Path("/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/apptainer-1.5.3/x86_64")
TASK160_ROOT = Path("/mnt/data/ywj/task160_c_hindsight_rlsd_seed17_20261024")
RUN_ROOT = TASK160_ROOT / "run"
ARTIFACT_ROOT = TASK160_ROOT / "artifacts"
AUTH_PATH = RUN_ROOT / "TASK160_GPU_AUTHORIZATION.json"
CLAIM_PATH = RUN_ROOT / "TASK160_C_CLAIM.json"
STARTED_PATH = RUN_ROOT / "RUN_STARTED.json"
CONSUMED_PATH = RUN_ROOT / "TASK160_C_ONE_SHOT_CONSUMED.json"
TRAINING_DEADLINE_UNIX = int(
    datetime(2026, 10, 25, 23, 59, 59, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()
)
MIN_ROOT_WARNING_BYTES = 44 * 1024**3
MIN_ROOT_HARD_BYTES = 40 * 1024**3
MIN_DATA_FREE_BYTES = int(110.5 * 1024**3)
MIN_RAM_AVAILABLE_BYTES = 64 * 1024**3
MIN_SHM_FREE_BYTES = 32 * 1024**3
MIN_GPU_FREE_MIB = 20_000
MAX_RUNTIME_SECONDS = 8 * 60 * 60


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_json_exclusive(path: Path, payload: Mapping[str, Any], *, mode: int = 0o600) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(dict(payload), handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    directory_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


def _run(argv: list[str], *, cwd: Path | None = None, env: Mapping[str, str] | None = None, timeout: int = 120) -> str:
    result = subprocess.run(
        argv, cwd=cwd, env=None if env is None else dict(env), text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"command failed ({result.returncode}): {argv[0]}\n{result.stdout[-6000:]}")
    return result.stdout


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def _flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, Mapping):
        flattened: dict[str, Any] = {}
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            flattened.update(_flatten(child, path))
        return flattened
    if isinstance(value, list):
        flattened = {}
        for index, child in enumerate(value):
            flattened.update(_flatten(child, f"{prefix}[{index}]"))
        return flattened
    return {prefix: value}


def _config_diff(before: Mapping[str, Any], after: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    old, new = _flatten(before), _flatten(after)
    return {
        key: {"before": old.get(key), "after": new.get(key)}
        for key in sorted(set(old) | set(new))
        if old.get(key) != new.get(key)
    }


def _git_identity(project_root: Path, expected_commit: str) -> dict[str, Any]:
    head = _run(["git", "-C", str(project_root), "rev-parse", "HEAD"]).strip()
    dirty = _run(["git", "-C", str(project_root), "status", "--porcelain"]).strip()
    _require(head == expected_commit, f"execution checkout mismatch: {head} != {expected_commit}")
    _require(not dirty, "Task160 execution checkout must be clean and frozen")
    return {"execution_commit": head, "worktree_clean": True}


def materialize(*, base_config_path: Path, expected_commit: str) -> dict[str, Any]:
    project_root = PROJECT_ROOT.resolve(strict=True)
    git_identity = _git_identity(project_root, expected_commit)
    base_raw = base_config_path.read_bytes()
    base_sha = hashlib.sha256(base_raw).hexdigest()
    _require(base_sha == EXPECTED_BASE_CONFIG_SHA256, "frozen Task159-P2R five-update C config SHA mismatch")
    base = json.loads(base_raw)
    task86 = base.get("task86")
    _require(isinstance(task86, dict), "base P2R config has no Task86 identity")
    old_project_root = Path(task86["project_root"]).resolve(strict=False)
    config = json.loads(base_raw)
    task86 = config["task86"]

    task86["schema"] = "task160_task86_train10_resolved_config_v1"
    task86["execution_commit"] = expected_commit
    task86["project_root"] = str(project_root)
    task86["pythonpath_roots"][0] = str(project_root / "src")
    task86["runtime_root"] = str(RUN_ROOT / "runtime")
    task86["training_budget"] = {
        "schema": TASK160_BUDGET_SCHEMA,
        "run_id": TASK160_RUN_ID,
        "expected_updates": 5,
        "max_optimizer_steps_per_policy_rank": 5,
        "expected_rollouts": 80,
        "expected_rollouts_per_update": 16,
        "expected_tasks_per_update": 4,
        "rollouts_per_prompt": 4,
        "expected_gradient_accumulation_steps_per_update": 8,
        "max_critic_trajectory_requests": 80,
        "max_student_generation_requests": 640,
    }
    task86["training_runtime"] = {
        "schema": "task160_c_training_runtime_v1",
        "run_id": TASK160_RUN_ID,
        "run_root": str(RUN_ROOT / "runtime"),
        "ipc_parent": "/mnt/data/ywj/t160ci",
        "tmp_parent": "/mnt/data/ywj/t160tm",
        "ray_temp_dir": "/mnt/data/ywj/t160ci/ray",
        "apptainer_helper_root": str(EXPECTED_HELPER_ROOT),
        "gpu_ids": list(range(8)),
        "max_optimizer_updates": 5,
        "max_rollouts": 80,
        "max_runtime_seconds": MAX_RUNTIME_SECONDS,
    }

    for name, binding in list(task86["source_file_sha256"].items()):
        old_path = Path(binding["path"])
        try:
            relative = old_path.relative_to(old_project_root)
        except ValueError:
            continue
        new_path = project_root / relative
        _require(new_path.is_file() and not new_path.is_symlink(), f"Task160 source file missing: {new_path}")
        binding["path"] = str(new_path)
        binding["sha256"] = sha256_file(new_path)

    for name, path in {
        "task160_contract": project_root / "src/terminal_rlsd/task160_training.py",
        "task160_runner": project_root / "scripts/task160_c_train_runner.py",
        "task160_trainer_entry": project_root / "scripts/turn_credit_pilot_train.py",
    }.items():
        _require(path.is_file() and not path.is_symlink(), f"Task160 source binding target missing: {path}")
        task86["source_file_sha256"][name] = {"path": str(path), "sha256": sha256_file(path)}

    trainer = config["trainer"]
    trainer["project_name"] = "task160_task86_seed17"
    trainer["run_name"] = "task160_c_hindsight_rlsd_seed17"
    trainer["ckpt_path"] = str(RUN_ROOT / "checkpoints")
    trainer["export_path"] = str(RUN_ROOT / "exports")
    trainer["hf_save_interval"] = 5
    trainer["turn_credit"]["accounting_path"] = str(RUN_ROOT / "metrics/accounting.jsonl")
    trainer["turn_credit"]["provenance_path"] = str(RUN_ROOT / "metrics/provenance.jsonl")
    trainer["terminal_rlsd"]["evidence_dir"] = str(RUN_ROOT / "metrics/terminal_rlsd_evidence")

    config["turn_credit"]["condition"] = "hierarchical"
    config["turn_credit"]["critic_max_trajectory_requests"] = 80
    _require(config["data"].get("train_data") == [task86["training_parquet"]], "frozen Task86 train parquet differs")
    _require(config["data"].get("val_data") == [], "Task160 must not use validation data during training")

    differences = _config_diff(base, config)
    allowed_exact = {
        "task86.execution_commit", "task86.project_root", "task86.pythonpath_roots[0]",
        "task86.schema", "task86.runtime_root", "task86.training_budget", "task86.training_runtime",
        "trainer.project_name", "trainer.run_name", "trainer.ckpt_path", "trainer.export_path",
        "trainer.hf_save_interval", "trainer.turn_credit.accounting_path", "trainer.turn_credit.provenance_path",
        "trainer.terminal_rlsd.evidence_dir", "turn_credit.critic_max_trajectory_requests",
    }
    _require(
        all(
            key in allowed_exact
            or key.startswith("task86.source_file_sha256.")
            or key.startswith("task86.training_budget.")
            or key.startswith("task86.training_runtime.")
            for key in differences
        ),
        "Task160 materializer changed a non-operational or scientific config field: "
        + ", ".join(key for key in differences if key not in allowed_exact and not key.startswith("task86.source_file_sha256.")),
    )

    config_path = ARTIFACT_ROOT / f"TASK160_C_HIERARCHICAL_SEED17_RESOLVED_{expected_commit[:8]}.json"
    manifest_path = ARTIFACT_ROOT / f"TASK160_C_CONFIG_MANIFEST_{expected_commit[:8]}.json"
    _assert_no_consumed_state()
    _require(not config_path.exists() and not config_path.is_symlink(), "refusing to overwrite Task160 config")
    config_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    config_raw = (json.dumps(config, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    descriptor = os.open(config_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(config_raw)
        handle.flush()
        os.fsync(handle.fileno())

    manifest = {
        "schema": "TASK160_C_CONFIG_MANIFEST_V1",
        "status": "MATERIALIZED_NO_CLAIM_NO_MODEL_LOAD",
        "run_id": TASK160_RUN_ID,
        **git_identity,
        "base_resolved_config_path": str(base_config_path.resolve()),
        "base_resolved_config_sha256": base_sha,
        "resolved_config_path": str(config_path),
        "resolved_config_sha256": hashlib.sha256(config_raw).hexdigest(),
        "changed_fields": differences,
        "model_tree_sha256": TASK117_MODEL_TREE_SHA256,
        "training_parquet_sha256": TASK86_TRAIN_PARQUET_SHA256,
        "schedule_manifest_sha256": TASK86_SCHEDULE_SHA256,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    _write_json_exclusive(manifest_path, manifest)
    return manifest


def _load_config(config_path: Path) -> dict[str, Any]:
    return json.loads(config_path.read_text(encoding="utf-8"))


def _resource_snapshot(*, require_warning_line: bool = True) -> dict[str, Any]:
    if socket.gethostname() != EXPECTED_HOST:
        raise RuntimeError(f"wrong training host: {socket.gethostname()}")
    if sys.version.split()[0] != EXPECTED_PYTHON:
        raise RuntimeError(f"Task160 requires Python {EXPECTED_PYTHON}, got {sys.version.split()[0]}")
    gpu_text = _run(
        ["nvidia-smi", "--query-gpu=index,name,memory.used,memory.total,utilization.gpu", "--format=csv,noheader"]
    )
    gpu_rows = [line.strip() for line in gpu_text.splitlines() if line.strip()]
    if len(gpu_rows) != 8:
        raise RuntimeError(f"expected eight GPU rows, observed {len(gpu_rows)}")
    parsed_gpus = []
    for expected_index, line in enumerate(gpu_rows):
        fields = [field.strip() for field in line.split(",")]
        if len(fields) != 5 or int(fields[0]) != expected_index or "RTX 4090" not in fields[1]:
            raise RuntimeError(f"GPU inventory differs from the authorized eight RTX 4090 devices: {line}")
        used_mib = int(fields[2].split()[0])
        total_mib = int(fields[3].split()[0])
        utilization = int(fields[4].split()[0])
        if used_mib > total_mib - MIN_GPU_FREE_MIB or used_mib > 256:
            raise RuntimeError(f"GPU {expected_index} is not idle enough for exclusive use: {line}")
        parsed_gpus.append(
            {"index": expected_index, "name": fields[1], "memory_used_mib": used_mib,
             "memory_total_mib": total_mib, "utilization_percent": utilization}
        )
    compute_apps = _run(
        ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"]
    ).strip()
    if compute_apps:
        raise RuntimeError(f"GPU compute process is active; do not disturb it: {compute_apps}")

    root = shutil.disk_usage("/")
    data = shutil.disk_usage("/mnt/data")
    shm = shutil.disk_usage("/dev/shm")
    mem = {}
    with Path("/proc/meminfo").open(encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(("MemAvailable:", "MemTotal:")):
                key, value, _unit = line.split()
                mem[key.rstrip(":")] = int(value) * 1024
    root_floor = MIN_ROOT_WARNING_BYTES if require_warning_line else MIN_ROOT_HARD_BYTES
    if root.free < root_floor:
        label = "44 GiB pre-run warning boundary" if require_warning_line else "40 GiB hard floor"
        raise RuntimeError(f"root disk is below the {label}: {root.free}")
    if data.free < MIN_DATA_FREE_BYTES:
        raise RuntimeError(f"/mnt/data free space is below the frozen runtime/export reservation: {data.free}")
    if mem.get("MemAvailable", 0) < MIN_RAM_AVAILABLE_BYTES:
        raise RuntimeError(f"available system RAM is below 64 GiB: {mem.get('MemAvailable')}")
    if shm.free < MIN_SHM_FREE_BYTES:
        raise RuntimeError(f"/dev/shm is below the 32 GiB runtime floor: {shm.free}")

    process_text = _run(["ps", "-u", pwd.getpwuid(os.getuid()).pw_name, "-o", "pid=,args="])
    conflicts = _find_conflicting_training_processes(
        process_text,
        current_pid=os.getpid(),
        ignored_pids=_current_process_ancestor_pids(os.getpid()),
    )
    if conflicts:
        raise RuntimeError(f"a possibly conflicting training process exists; preserve it: {conflicts}")

    return {
        "host": socket.gethostname(),
        "python": sys.version.split()[0],
        "gpu_inventory": parsed_gpus,
        "gpu_compute_processes": [],
        "available_ram_bytes": mem["MemAvailable"],
        "root_free_bytes": root.free,
        "mnt_data_free_bytes": data.free,
        "shm_free_bytes": shm.free,
    }


def _current_process_ancestor_pids(process_id: int) -> set[int]:
    """Return this runner's /proc ancestry so SSH/shell wrappers are not conflicts."""
    ancestors = {process_id}
    cursor = process_id
    for _ in range(64):
        stat_path = Path(f"/proc/{cursor}/stat")
        if not stat_path.is_file():
            break
        stat_text = stat_path.read_text(encoding="utf-8")
        if ")" not in stat_text:
            break
        fields = stat_text.rsplit(")", 1)[1].split()
        if len(fields) < 2:
            break
        try:
            parent = int(fields[1])
        except ValueError:
            break
        if parent <= 1 or parent in ancestors:
            break
        ancestors.add(parent)
        cursor = parent
    return ancestors


def _find_conflicting_training_processes(
    process_listing: str, *, current_pid: int, ignored_pids: set[int] | None = None
) -> list[str]:
    ignored = set(ignored_pids or ())
    ignored.add(current_pid)
    conflicts = []
    for line in process_listing.splitlines():
        fields = line.strip().split(maxsplit=1)
        if len(fields) != 2:
            continue
        try:
            process_pid = int(fields[0])
        except ValueError:
            continue
        command_line = fields[1]
        if process_pid in ignored:
            continue
        if any(
            token in command_line
            for token in (
                "turn_credit_pilot_train.py",
                "task86_grpo_runner.py",
                "task160_c_train_runner.py --run-once",
                "task161_c_train_runner.py --run-once",
            )
        ):
            conflicts.append(command_line)
    return conflicts


def _check_task86_inputs(
    config: Mapping[str, Any], *, expected_run_id: str = TASK160_RUN_ID
) -> dict[str, Any]:
    import pyarrow.parquet as pq

    task86 = config["task86"]
    parquet_path = Path(task86["training_parquet"]).resolve(strict=True)
    schedule_path = Path(task86["schedule_manifest"]).resolve(strict=True)
    if sha256_file(parquet_path) != TASK86_TRAIN_PARQUET_SHA256:
        raise RuntimeError("Task86 TRAIN10 parquet SHA mismatch")
    if sha256_file(schedule_path) != TASK86_SCHEDULE_SHA256:
        raise RuntimeError("Task86 frozen schedule manifest SHA mismatch")
    rows = pq.read_table(parquet_path, columns=["extra_info"]).to_pylist()
    contract = validate_task160_c_training_contract(
        config, rows, expected_run_id=expected_run_id
    )

    def tree_digest(root: Path) -> str:
        digest = hashlib.sha256()
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            relative = path.relative_to(root).as_posix().encode("utf-8")
            digest.update(len(relative).to_bytes(8, "big"))
            digest.update(relative)
            digest.update(path.stat().st_size.to_bytes(8, "big"))
            with path.open("rb") as handle:
                for block in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(block)
        return digest.hexdigest()

    task_bindings: dict[str, tuple[str, str]] = {}
    for row in rows:
        info = row["extra_info"]
        task_id = str(info["task_id"])
        source_root = Path(str(info["source_path"])).resolve(strict=True)
        tests_root = Path(str(info["tests_path"])).resolve(strict=True)
        sif_path = Path(str(info["sif_path"])).resolve(strict=True)
        if not source_root.is_dir() or not tests_root.is_dir() or not sif_path.is_file():
            raise RuntimeError(f"Task86 frozen source/tests/SIF is missing for scheduled task {task_id}")
        source_sha = tree_digest(source_root)
        if source_sha != str(info["task_tree_sha256"]):
            raise RuntimeError(f"Task86 frozen task source tree SHA mismatch for scheduled task {task_id}")
        sif_sha = sha256_file(sif_path)
        if sif_sha != str(info["sif_sha256"]):
            raise RuntimeError(f"Task86 frozen SIF SHA mismatch for scheduled task {task_id}")
        prior = task_bindings.setdefault(task_id, (source_sha, sif_sha))
        if prior != (source_sha, sif_sha):
            raise RuntimeError(f"Task86 repeated schedule row changes source or SIF identity for {task_id}")
    if len(task_bindings) != 10:
        raise RuntimeError(f"Task160 must bind exactly ten distinct TRAIN tasks, found {len(task_bindings)}")
    return {
        "contract": contract,
        "parquet_sha256": sha256_file(parquet_path),
        "schedule_manifest_sha256": sha256_file(schedule_path),
        "train_rows": len(rows),
        "distinct_train_tasks": len(task_bindings),
        "task_source_and_sif_bindings_verified": len(task_bindings),
    }


def _prepare_private_runtime_dirs(task86: Mapping[str, Any]) -> list[str]:
    runtime = task86["training_runtime"]
    paths = [
        RUN_ROOT,
        Path(runtime["run_root"]),
        Path(runtime["ipc_parent"]),
        Path(runtime["tmp_parent"]),
    ]
    for path in paths:
        if path.exists() and (path.is_symlink() or not path.is_dir()):
            raise RuntimeError(f"Task160 runtime path is not a real directory: {path}")
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(path, 0o700)
        stat_result = path.stat(follow_symlinks=False)
        if stat_result.st_uid != os.getuid() or stat_result.st_mode & 0o777 != 0o700:
            raise RuntimeError(f"Task160 runtime directory is not privately owned: {path}")
    env_root = Path(runtime["run_root"])
    for relative in (
        "home", "tmp", "cache", "cache/huggingface", "cache/huggingface/hub",
        "cache/huggingface/transformers", "cache/torch", "cache/cuda", "cache/torch_extensions",
        "cache/triton", "cache/vllm", "cache/apptainer", "cache/apptainer_tmp",
    ):
        target = env_root / relative
        target.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(target, 0o700)
    return [str(path) for path in paths]


def _validate_source_bindings(config: Mapping[str, Any], expected_commit: str) -> dict[str, str]:
    task86 = config["task86"]
    project_root = Path(task86["project_root"]).resolve(strict=True)
    git = _git_identity(project_root, expected_commit)
    if task86.get("execution_commit") != expected_commit:
        raise RuntimeError("resolved config and actual execution commit differ")
    verified = {}
    for name, binding in task86["source_file_sha256"].items():
        source = Path(binding["path"]).resolve(strict=True)
        observed = sha256_file(source)
        if observed != binding["sha256"]:
            raise RuntimeError(f"frozen code source hash mismatch: {name}")
        verified[name] = observed
    if str(project_root / "src") != str(Path(task86["pythonpath_roots"][0]).resolve(strict=True)):
        raise RuntimeError("Task160 src root is not the first frozen PYTHONPATH entry")
    if len(set(task86["pythonpath_roots"])) != len(task86["pythonpath_roots"]):
        raise RuntimeError("Task160 PYTHONPATH roots contain duplicates")
    for root in task86["pythonpath_roots"]:
        if not Path(root).is_dir():
            raise RuntimeError(f"Task160 frozen PYTHONPATH root is missing: {root}")
    if git["worktree_clean"] is not True:
        raise RuntimeError("Task160 checkout is not clean")
    return verified


def _validate_task117(config: Mapping[str, Any]) -> dict[str, Any]:
    from terminal_rlsd.task86_wiring import task117_model_tree_identity

    task86 = config["task86"]
    root = Path(TASK117_MODEL_PATH).resolve(strict=True)
    if root.is_symlink() or not root.is_dir():
        raise RuntimeError("Task117 frozen model root is not a real directory")
    count, total_bytes, tree_sha = task117_model_tree_identity(root)
    identity = task86["model_identity"]
    if (
        tree_sha != TASK117_MODEL_TREE_SHA256
        or tree_sha != identity.get("tree_sha256")
        or count != identity.get("file_count")
        or total_bytes != identity.get("bytes")
        or sha256_file(root / "config.json") != TASK117_MODEL_CONFIG_SHA256
    ):
        raise RuntimeError("Task117 model tree identity differs from the frozen common initialization")
    return {"file_count": count, "bytes": total_bytes, "tree_sha256": tree_sha,
            "config_sha256": TASK117_MODEL_CONFIG_SHA256,
            "provenance": "M2_POSTHOC_CANDIDATE; not a standard completed SFT run"}


def _run_trainer_startup_check(config_path: Path, config: Mapping[str, Any]) -> dict[str, Any]:
    from terminal_rlsd.task159_smoke import build_task86_smoke_worker_env, validate_short_ipc_plan

    task86 = config["task86"]
    runtime = task86["training_runtime"]
    roots = [str(Path(value).resolve(strict=True)) for value in task86["pythonpath_roots"]]
    ipc_audit = validate_short_ipc_plan(runtime["ipc_parent"])
    if ipc_audit["ray_temp_dir"] != runtime["ray_temp_dir"]:
        raise RuntimeError("Task160 Ray/vLLM short IPC root differs from resolved config")
    helper = Path(runtime["apptainer_helper_root"]).resolve(strict=True)
    for relative in ("bin/apptainer", "utils/bin", "utils/lib"):
        component = helper / relative
        if not component.exists() or component.is_symlink():
            raise RuntimeError(f"Task160 Apptainer helper component missing: {component}")
    runtime_env = build_task86_smoke_worker_env(
        base_env=os.environ,
        pythonpath_roots=roots,
        helper_root=helper,
        ipc_parent=runtime["ipc_parent"],
        tmp_parent=runtime["tmp_parent"],
        run_root=runtime["run_root"],
        gpu_ids=runtime["gpu_ids"],
    )
    runtime_env["CUDA_VISIBLE_DEVICES"] = ",".join(str(value) for value in runtime["gpu_ids"])
    runtime_env["PYTHONPATH"] = os.pathsep.join(roots)
    helper_output = _run(
        [str(helper / "bin/apptainer"), "--version"], env=runtime_env
    ).strip()
    if "apptainer version 1.5.3" not in helper_output.lower():
        raise RuntimeError(f"Task160 helper version differs from the frozen runtime: {helper_output}")
    cwd = Path(roots[2]).resolve(strict=True)
    trainer = PROJECT_ROOT / "scripts/turn_credit_pilot_train.py"
    result = subprocess.run(
        [sys.executable, str(trainer), "--resolved-config", str(config_path.resolve(strict=True)), "--startup-check"],
        cwd=cwd, env=runtime_env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        timeout=300, check=False,
    )
    if result.returncode != 0 or "\"status\": \"PASS\"" not in result.stdout:
        raise RuntimeError(f"Task160 real Trainer startup-check failed:\n{result.stdout[-8000:]}")
    if "\"ray_initialized\": false" not in result.stdout or "\"cuda_initialized\": false" not in result.stdout:
        raise RuntimeError("Task160 startup-check unexpectedly initialized Ray or CUDA")
    return {
        "status": "PASS",
        "python_executable": sys.executable,
        "cwd": str(cwd),
        "pythonpath": roots,
        "helper_version": helper_output,
        "short_ipc": ipc_audit,
        "ray_initialized": False,
        "cuda_initialized": False,
        "model_loaded": False,
        "trainer_stdout_tail": result.stdout[-2500:],
    }


def _assert_no_consumed_state() -> None:
    for path in (AUTH_PATH, CLAIM_PATH, STARTED_PATH, CONSUMED_PATH):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Task160 one-shot identity already exists; refusing reuse: {path.name}")
    if RUN_ROOT.exists() and (RUN_ROOT.is_symlink() or not RUN_ROOT.is_dir()):
        raise RuntimeError("Task160 run root is not a real directory")


def preflight(*, config_path: Path, manifest_path: Path, expected_commit: str, persist: bool) -> dict[str, Any]:
    if socket.gethostname() != EXPECTED_HOST or sys.version.split()[0] != EXPECTED_PYTHON:
        raise RuntimeError("Task160 must execute on the authorized server with Python 3.12.14")
    config_raw = config_path.read_bytes()
    config_sha = hashlib.sha256(config_raw).hexdigest()
    config = json.loads(config_raw)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("resolved_config_sha256") != config_sha:
        raise RuntimeError("Task160 config manifest SHA mismatch")
    if manifest.get("execution_commit") != expected_commit:
        raise RuntimeError("Task160 manifest execution commit mismatch")
    if config["task86"].get("execution_commit") != expected_commit:
        raise RuntimeError("Task160 config execution commit mismatch")
    if config["task86"].get("training_budget", {}).get("run_id") != TASK160_RUN_ID:
        raise RuntimeError("Task160 config run ID mismatch")
    source_files = _validate_source_bindings(config, expected_commit)
    input_identity = _check_task86_inputs(config)
    model_identity = _validate_task117(config)
    if Path(config["task86"]["model_path"]).resolve(strict=True) != Path(TASK117_MODEL_PATH):
        raise RuntimeError("Task160 model path differs from the approved Task117 root")
    config_contract = validate_task160_c_training_contract(
        config,
        __import__("pyarrow.parquet", fromlist=["read_table"]).read_table(
            config["task86"]["training_parquet"], columns=["extra_info"]
        ).to_pylist(),
    )
    _assert_no_consumed_state()
    runtime_dirs = _prepare_private_runtime_dirs(config["task86"])
    resource = _resource_snapshot()
    startup = _run_trainer_startup_check(config_path, config)

    now = int(time.time())
    if now >= TRAINING_DEADLINE_UNIX:
        raise RuntimeError("the user's current weekly exclusive GPU authorization has expired")
    result = {
        "schema": "TASK160_C_PRECLAIM_RESULT_V1",
        "status": "PRECLAIM_PASS",
        "run_id": TASK160_RUN_ID,
        "execution_commit": expected_commit,
        "resolved_config_sha256": config_sha,
        "model_identity": model_identity,
        "input_identity": input_identity,
        "task160_contract": config_contract,
        "source_file_sha256_verified": source_files,
        "runtime_private_directories": runtime_dirs,
        "trainer_startup_check": startup,
        "resource_snapshot": resource,
        "authorization_expires_at_unix": TRAINING_DEADLINE_UNIX,
        "claim_created": False,
        "run_started": False,
        "one_shot_consumed": False,
        "ray_initialized": False,
        "cuda_initialized": False,
        "model_loaded": False,
    }
    if persist:
        target = ARTIFACT_ROOT / f"TASK160_PRECLAIM_{int(time.time())}.json"
        _write_json_exclusive(target, result)
        result["preclaim_record_path"] = str(target)
    return result


def _authorization_record(config_sha: str, expected_commit: str) -> dict[str, Any]:
    approved_at = int(time.time())
    if approved_at >= TRAINING_DEADLINE_UNIX:
        raise RuntimeError("the user's weekly exclusive 8x4090 authorization has expired")
    return {
        "schema": "TASK160_C_GPU_AUTHORIZATION_V1",
        "status": "APPROVED_FOR_ONE_FIVE_UPDATE_C_RUN",
        "authorization_id": f"task160-user-approval-{approved_at}-{os.getpid()}",
        "run_id": TASK160_RUN_ID,
        "authorized_by": "yaowenjia",
        "authorization_source": "direct user instruction in this conversation",
        "resource_basis": "user states the lab supervisor granted exclusive 8x RTX 4090 use for this week; user personally approves this Task160-C run",
        "approved_at_unix": approved_at,
        "expires_at_unix": TRAINING_DEADLINE_UNIX,
        "execution_commit": expected_commit,
        "resolved_config_sha256": config_sha,
        "model_tree_sha256": TASK117_MODEL_TREE_SHA256,
        "task86_schedule_sha256": TASK86_SCHEDULE_SHA256,
        "gpu_indices": list(range(8)),
        "full_machine_exclusive_8x4090": True,
        "max_optimizer_updates": 5,
        "max_rollouts": 80,
        "scope": "one Task160 C-group Hindsight+RLSD five-update training run only; no A/B training",
        "execution_os_user": pwd.getpwuid(os.getuid()).pw_name,
        "execution_uid": os.getuid(),
        "signature": "not_applicable; authorization recorded from the direct user instruction, not a third-party signature",
    }


def _monitor_child(proc: subprocess.Popen, log_path: Path, *, timeout_seconds: int) -> tuple[int, bool, dict[str, Any]]:
    started = time.monotonic()
    timed_out = False
    while proc.poll() is None:
        time.sleep(30)
        root_free = shutil.disk_usage("/").free
        if root_free < MIN_ROOT_HARD_BYTES:
            timed_out = True
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
            break
        if time.monotonic() - started > timeout_seconds:
            timed_out = True
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
            break
    returncode = proc.wait()
    return returncode, timed_out, {"root_free_bytes_at_close": shutil.disk_usage("/").free, "log_path": str(log_path)}


def _audit_outputs(
    config: Mapping[str, Any],
    *,
    expected_commit: str,
    returncode: int,
    timed_out: bool,
    run_id: str = TASK160_RUN_ID,
    result_schema: str = "TASK160_C_TRAINING_RESULT_V1",
    hash_export_content: bool = True,
) -> dict[str, Any]:
    run_budget = config["task86"]["training_budget"]
    evidence_root = Path(config["trainer"]["terminal_rlsd"]["evidence_dir"])
    step_root = evidence_root / "optimizer_step_events"
    gates = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(step_root.glob("rank_*_update_*_gate.json"))] if step_root.is_dir() else []
    summaries = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(step_root.glob("rank_*_summary.json"))] if step_root.is_dir() else []
    events = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(step_root.glob("rank_*_attempt_*.json"))] if step_root.is_dir() else []
    gate_index = {(item.get("rank"), item.get("global_step")): item for item in gates}
    gate_complete = len(gates) == 20 and len(gate_index) == 20
    if gate_complete:
        gate_complete = all(
            item.get("run_id") == run_id
            and item.get("execution_commit") == expected_commit
            and item.get("status") == "UPDATE_SIGNAL_PASS"
            and item.get("durable_before_next_update") is True
            and item.get("progress", {}).get("completed_optimizer_steps") == item.get("global_step")
            for item in gates
        )
    rank_summary_pass = len(summaries) == 4 and sorted(item.get("rank") for item in summaries) == list(range(4))
    if rank_summary_pass:
        rank_summary_pass = all(
            item.get("run_id") == run_id
            and item.get("execution_commit") == expected_commit
            and item.get("expected_updates") == 5
            and item.get("attempts") == item.get("completed") == 5
            and item.get("training_microbatches") == 40
            and item.get("teacher_forward_calls") == 40
            and item.get("all_update_gate_receipts") == 5
            for item in summaries
        )
    optimizer_event_pass = len(events) == 40
    if optimizer_event_pass:
        event_keys = {(item.get("rank"), item.get("attempt"), item.get("status")) for item in events}
        optimizer_event_pass = all(
            (rank, update, status) in event_keys
            for rank in range(4)
            for update in range(1, 6)
            for status in ("STARTED", "COMPLETED")
        ) and all(
            item.get("run_id") == run_id and item.get("execution_commit") == expected_commit
            for item in events
        )

    provenance_path = Path(config["trainer"]["turn_credit"]["provenance_path"])
    provenance_rows = []
    if provenance_path.is_file():
        provenance_rows = [
            json.loads(line) for line in provenance_path.read_text(encoding="utf-8").splitlines() if line.strip()
        ]
    provenance_schema_pass = (
        len(provenance_rows) == 5
        and [row.get("global_step") for row in provenance_rows] == [1, 2, 3, 4, 5]
        and all(row.get("schema") == "task86_turnwise_credit_provenance_v1" for row in provenance_rows)
        and all(len(row.get("episodes", [])) == 16 for row in provenance_rows)
    )
    episode_rows = [episode for row in provenance_rows for episode in row.get("episodes", [])]
    reward_values = [float(episode["terminal_reward"]) for episode in episode_rows if "terminal_reward" in episode]
    reward_summary = {
        "episode_count": len(reward_values),
        "reward_zero_count": sum(value == 0.0 for value in reward_values),
        "reward_one_count": sum(value == 1.0 for value in reward_values),
        "other_reward_count": sum(value not in (0.0, 1.0) for value in reward_values),
        "reward_sum": sum(reward_values),
    }
    hindsight_steps = [
        {"global_step": row.get("global_step"), **row.get("diagnostics", {})}
        for row in provenance_rows
    ]
    hindsight_signal_pass = provenance_schema_pass and all(
        row.get("diagnostics", {}).get("all_advantages_zero") is False
        and float(row.get("diagnostics", {}).get("changed_action_token_fraction", 0.0)) > 0.0
        and int(row.get("diagnostics", {}).get("critic_fallback_count", -1)) == 0
        and int(row.get("diagnostics", {}).get("critic_invalid_count", -1)) == 0
        for row in provenance_rows
    )
    turn_count = sum(len(episode.get("turns", [])) for episode in episode_rows)
    turn_identity_pass = provenance_schema_pass and all(
        turn.get("sampling_prompt_token_ids_sha256")
        and turn.get("sampled_action_token_ids_sha256")
        and turn.get("sampled_token_source") == "VLLM_RAW_OUTPUT_TOKEN_IDS"
        and int(turn.get("action_mask_token_count", 0)) > 0
        for episode in episode_rows
        for turn in episode.get("turns", [])
    )

    critic_path = provenance_path.parent / "critic_events.jsonl"
    critic_events = [json.loads(line) for line in critic_path.read_text(encoding="utf-8").splitlines() if line.strip()] if critic_path.is_file() else []
    critic_requested = sum(
        int(item.get("requested_trajectory_count", 0))
        for item in critic_events
        if item.get("status") == "STARTED"
    )
    critic_returned = sum(
        int(item.get("returned_trajectory_count", 0))
        for item in critic_events
        if item.get("status") == "COMPLETED"
    )
    critic_failures = sum(item.get("status") == "FAILED" for item in critic_events)
    critic_pass = critic_requested == critic_returned == 80 and critic_failures == 0

    position_root = evidence_root / "actor_turn_positions"
    position_files = sorted(position_root.glob("rank_*_global_*_local_*.json")) if position_root.is_dir() else []
    position_receipts = [json.loads(path.read_text(encoding="utf-8")) for path in position_files]
    actor_position_pass = len(position_receipts) == 160 and all(
        item.get("schema") == "task86_actor_turn_position_receipt_v1"
        and item.get("non_action_target_token_count") == 0
        and item.get("action_loss_token_count", 0) > 0
        for item in position_receipts
    )

    export_root = Path(config["trainer"]["export_path"])
    final_export = export_root / "global_step_5" / "policy"
    export_files = [path for path in final_export.rglob("*") if path.is_file()] if final_export.is_dir() else []
    export_pass = (
        (final_export / "config.json").is_file()
        and bool(list(final_export.glob("*.safetensors")))
        and any("tokenizer" in path.name.lower() or "vocab" in path.name.lower() for path in export_files)
    )
    export_identity = None
    if export_pass:
        total_bytes = 0
        export_files_metadata = []
        digest = hashlib.sha256() if hash_export_content else None
        for path in sorted(export_files):
            if path.is_symlink():
                raise RuntimeError("Task160 final HF export contains a symlink")
            relative = path.relative_to(final_export).as_posix()
            size = path.stat().st_size
            total_bytes += size
            export_files_metadata.append({"path": relative, "bytes": size})
            if digest is not None:
                digest.update(relative.encode("utf-8") + b"\0")
                digest.update(str(size).encode("ascii") + b"\0")
                digest.update(sha256_file(path).encode("ascii") + b"\n")
        export_identity = {
            "file_count": len(export_files),
            "bytes": total_bytes,
            "files": export_files_metadata,
            "content_sha256_recomputed": hash_export_content,
        }
        if digest is not None:
            export_identity["tree_sha256"] = digest.hexdigest()

    checks = {
        "trainer_exit_zero": returncode == 0 and not timed_out,
        "all_four_policy_ranks_five_update_gates": gate_complete,
        "all_four_rank_summaries_complete": rank_summary_pass,
        "exactly_five_optimizer_steps_per_rank": optimizer_event_pass,
        "five_turnwise_provenance_batches_of_16": provenance_schema_pass,
        "exactly_80_terminal_episode_rewards": len(reward_values) == 80,
        "hindsight_nontrivial_every_update": hindsight_signal_pass,
        "raw_sampled_action_token_provenance": turn_identity_pass,
        "critic_80_requested_80_returned": critic_pass,
        "actor_turn_position_receipts_complete": actor_position_pass,
        "fifth_update_hf_export_complete": export_pass,
    }
    return {
        "schema": result_schema,
        "status": "SUCCESS" if all(checks.values()) else "FAILED",
        "run_id": run_id,
        "execution_commit": expected_commit,
        "returncode": returncode,
        "timed_out": timed_out,
        "rollout_count": len(reward_values),
        "reward_summary": reward_summary,
        "turn_count": turn_count,
        "critic_requested": critic_requested,
        "critic_returned": critic_returned,
        "critic_failures": critic_failures,
        "hindsight_per_update": hindsight_steps,
        "rlsd_per_rank_update": [
            {"rank": item.get("rank"), "global_step": item.get("global_step"), **item.get("rlsd_activation_metrics", {})}
            for item in gates
        ],
        "optimizer_event_count": len(events),
        "optimizer_rank_summaries": summaries,
        "actor_turn_position_receipt_count": len(position_receipts),
        "final_hf_export": str(final_export) if export_pass else None,
        "final_hf_export_identity": export_identity,
        "checks": checks,
        "checkpoint_root": config["trainer"]["ckpt_path"],
        "export_root": str(export_root),
        "model_provenance": "M2_POSTHOC_CANDIDATE; Task115/117 post-hoc artifact, not a standard completed SFT run",
        "dev40": "NOT_RUN_BY_TRAINER_RUNNER",
    }


def run_once(*, config_path: Path, manifest_path: Path, expected_commit: str) -> dict[str, Any]:
    preflight_result = preflight(
        config_path=config_path, manifest_path=manifest_path,
        expected_commit=expected_commit, persist=True,
    )
    if preflight_result.get("status") != "PRECLAIM_PASS":
        raise RuntimeError("Task160 preclaim did not pass")
    config = _load_config(config_path)
    config_sha = sha256_file(config_path)
    _assert_no_consumed_state()
    authorization = _authorization_record(config_sha, expected_commit)
    _write_json_exclusive(AUTH_PATH, authorization)
    consumed_at = int(time.time())
    consumption = {
        "schema": "TASK160_C_ONE_SHOT_CONSUMED_V1",
        "status": "CONSUMED",
        "run_id": TASK160_RUN_ID,
        "consumed_at_unix": consumed_at,
        "execution_commit": expected_commit,
        "resolved_config_sha256": config_sha,
        "reason": "full five-update C-group training execution has begun",
        "retry": False,
        "resume": False,
    }
    _write_json_exclusive(CONSUMED_PATH, consumption)
    _write_json_exclusive(
        CLAIM_PATH,
        {
            "schema": "TASK160_C_TRAINING_CLAIM_V1",
            "status": "CLAIM_CONSUMED",
            "run_id": TASK160_RUN_ID,
            "created_at_unix": consumed_at,
            "execution_commit": expected_commit,
            "resolved_config_sha256": config_sha,
            "retry": False,
            "resume": False,
        },
    )
    _write_json_exclusive(
        STARTED_PATH,
        {
            "schema": "TASK160_C_RUN_STARTED_V1",
            "status": "RUN_STARTED",
            "run_id": TASK160_RUN_ID,
            "started_at_unix": consumed_at,
            "execution_commit": expected_commit,
            "resolved_config_sha256": config_sha,
            "authorization_sha256": sha256_file(AUTH_PATH),
            "resource_snapshot": preflight_result["resource_snapshot"],
            "one_shot_consumed": True,
        },
    )
    runtime = config["task86"]["training_runtime"]
    roots = [str(Path(value).resolve(strict=True)) for value in config["task86"]["pythonpath_roots"]]
    from terminal_rlsd.task159_smoke import build_task86_smoke_worker_env

    env = build_task86_smoke_worker_env(
        base_env=os.environ,
        pythonpath_roots=roots,
        helper_root=runtime["apptainer_helper_root"],
        ipc_parent=runtime["ipc_parent"],
        tmp_parent=runtime["tmp_parent"],
        run_root=runtime["run_root"],
        gpu_ids=runtime["gpu_ids"],
    )
    env["CUDA_VISIBLE_DEVICES"] = ",".join(str(value) for value in runtime["gpu_ids"])
    env["PYTHONPATH"] = os.pathsep.join(roots)
    cwd = Path(roots[2]).resolve(strict=True)
    trainer = PROJECT_ROOT / "scripts/turn_credit_pilot_train.py"
    log_path = RUN_ROOT / "trainer.log"
    with log_path.open("x", encoding="utf-8") as log:
        proc = subprocess.Popen(
            [sys.executable, str(trainer), "--resolved-config", str(config_path.resolve(strict=True))],
            cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True, text=True,
        )
        remaining = min(
            int(runtime["max_runtime_seconds"]),
            max(1, int(authorization["expires_at_unix"]) - int(time.time())),
        )
        returncode, timed_out, close_resource = _monitor_child(proc, log_path, timeout_seconds=remaining)
        log.flush()
        os.fsync(log.fileno())
    try:
        result = _audit_outputs(config, expected_commit=expected_commit, returncode=returncode, timed_out=timed_out)
    except Exception as exc:
        result = {
            "schema": "TASK160_C_TRAINING_RESULT_V1",
            "status": "FAILED",
            "run_id": TASK160_RUN_ID,
            "execution_commit": expected_commit,
            "returncode": returncode,
            "timed_out": timed_out,
            "audit_error": f"{type(exc).__name__}: {exc}",
            "dev40": "NOT_RUN_AFTER_TRAINING_OR_AUDIT_FAILURE",
        }
    result["resource_close"] = close_resource
    result["preclaim_record_path"] = preflight_result.get("preclaim_record_path")
    result["one_shot_consumed"] = True
    result["run_started"] = True
    try:
        result["gpu_after_run"] = _resource_snapshot(require_warning_line=False)
        result["post_run_resource_gate"] = "PASS"
    except Exception as exc:
        result["gpu_after_run"] = None
        result["post_run_resource_gate"] = "FAIL"
        result["post_run_resource_error"] = f"{type(exc).__name__}: {exc}"
        result["status"] = "FAILED"
    result_path = RUN_ROOT / "TASK160_C_TRAINING_RESULT.json"
    _write_json_exclusive(result_path, result)
    result["result_path"] = str(result_path)
    if result["status"] != "SUCCESS":
        raise RuntimeError(f"Task160 training ended without satisfying the full contract; see {result_path}")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--materialize", action="store_true")
    group.add_argument("--preflight-only", action="store_true")
    group.add_argument("--run-once", action="store_true")
    parser.add_argument("--base-config", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--expected-commit", required=True)
    args = parser.parse_args()
    if args.materialize:
        if args.base_config is None:
            parser.error("--materialize requires --base-config")
        result = materialize(base_config_path=args.base_config, expected_commit=args.expected_commit)
    else:
        if args.config is None or args.manifest is None:
            parser.error("--preflight-only/--run-once require --config and --manifest")
        if args.preflight_only:
            result = preflight(
                config_path=args.config, manifest_path=args.manifest,
                expected_commit=args.expected_commit, persist=True,
            )
        else:
            result = run_once(
                config_path=args.config, manifest_path=args.manifest,
                expected_commit=args.expected_commit,
            )
    print(json.dumps(result, sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    main()
