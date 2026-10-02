#!/usr/bin/env python3
"""One isolated R3 SFT engineering-recovery attempt and its paired endpoint."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from typing import Any


PROJECT_ROOT = Path(
    "/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/source/repo"
)
R3_ROOT = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002")
ALLOCATOR_ENV = "PYTORCH_CUDA_ALLOC_CONF"
ALLOCATOR_VALUE = "expandable_segments:True"
OTHER_ALLOCATOR_ENV = "PYTORCH_ALLOC_CONF"
ATTEMPT_ID = "r3_sft_attempt02_allocator_recovery"
ATTEMPT01_RUN_STARTED_SHA256 = (
    "4fff90de9c7bbbdf22bbfab1123fadfcea146fb4c84a8870106ea00c70b2f57a"
)


@dataclass(frozen=True)
class AttemptPaths:
    train_run: Path
    train_preflight: Path
    train_binding: Path
    train_launch_audit: Path
    allocator_smoke: Path
    endpoint_run: Path
    status_dir: Path


def attempt_paths(root: Path = R3_ROOT) -> AttemptPaths:
    root = Path(root)
    status_dir = root / "status_sft_attempt02"
    return AttemptPaths(
        train_run=root / "runs/sft_attempt02_seed17_3epoch",
        train_preflight=status_dir / "training_preflight.json",
        train_binding=status_dir / "attempt_binding.json",
        train_launch_audit=status_dir / "training_launch_audit.json",
        allocator_smoke=status_dir / "allocator_smoke.json",
        endpoint_run=root / "runs/endpoint_sft_attempt02_u15_seed17_eval40",
        status_dir=status_dir,
    )


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def write_new_json(path: Path, payload: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def require_allocator_environment(environment: dict[str, str] | None = None) -> None:
    environment = os.environ if environment is None else environment
    if environment.get(ALLOCATOR_ENV) != ALLOCATOR_VALUE:
        raise RuntimeError(f"{ALLOCATOR_ENV} must equal the frozen attempt02 value")
    if environment.get(OTHER_ALLOCATOR_ENV):
        raise RuntimeError(f"{OTHER_ALLOCATOR_ENV} must be unset for the attempt02 runtime")


def require_default_allocator_environment(environment: dict[str, str] | None = None) -> None:
    environment = os.environ if environment is None else environment
    if environment.get(ALLOCATOR_ENV) or environment.get(OTHER_ALLOCATOR_ENV):
        raise RuntimeError("endpoint evaluation must use the unmodified BASE allocator environment")


def configure_training_paths(trainer: Any, paths: AttemptPaths) -> None:
    trainer.RUN_DIR = paths.train_run
    trainer.PREFLIGHT = paths.train_preflight
    trainer.SFT_ENDPOINT_RUN = paths.endpoint_run


def configure_endpoint_paths(evaluator: Any, paths: AttemptPaths) -> None:
    evaluator.SFT_TRAIN_RUN = paths.train_run
    evaluator.SFT_RUN = paths.endpoint_run
    evaluator.STATUS_DIR = paths.status_dir


def ensure_attempt01_preserved(root: Path = R3_ROOT) -> str:
    marker = Path(root) / "runs/sft_seed17_3epoch/RUN_STARTED.json"
    if marker.is_symlink() or not marker.is_file():
        raise RuntimeError("attempt01 RUN_STARTED evidence is missing or unsafe")
    observed = sha_file(marker)
    if observed != ATTEMPT01_RUN_STARTED_SHA256:
        raise RuntimeError("attempt01 RUN_STARTED evidence changed; refusing attempt02")
    return observed


def ensure_fresh_attempt_roots(paths: AttemptPaths, *, include_smoke: bool = False) -> None:
    for path in (paths.train_run, paths.endpoint_run):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"attempt02 output root must be absent: {path}")
    evidence_paths = [
        paths.train_preflight,
        paths.train_binding,
        paths.train_launch_audit,
    ]
    if include_smoke:
        evidence_paths.append(paths.allocator_smoke)
    for path in evidence_paths:
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"attempt02 evidence path must be absent: {path}")


def allocator_smoke(paths: AttemptPaths) -> dict[str, Any]:
    """Verify the pinned allocator setting with one byte and no model/runtime imports."""
    require_allocator_environment()
    ensure_fresh_attempt_roots(paths, include_smoke=True)
    if os.environ.get("CUDA_VISIBLE_DEVICES") != "0":
        raise RuntimeError("allocator smoke must be isolated to physical GPU 0")

    import torch

    tensor = torch.empty((1,), dtype=torch.uint8, device="cuda:0")
    torch.cuda.synchronize()
    snapshot = torch.cuda.memory._snapshot()
    segments = snapshot.get("segments", [])
    expandable_flags = [row.get("is_expandable") for row in segments]
    if not expandable_flags or not all(flag is True for flag in expandable_flags):
        raise RuntimeError(f"expandable allocator segment was not observed: {expandable_flags}")
    device_name = torch.cuda.get_device_name(0)
    del tensor
    torch.cuda.synchronize()
    payload = {
        "status": "R3_SFT_ATTEMPT02_ALLOCATOR_SMOKE_PASS",
        "attempt_id": ATTEMPT_ID,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "torch_version": torch.__version__,
        "allocator_environment": {ALLOCATOR_ENV: os.environ[ALLOCATOR_ENV]},
        "cuda_visible_devices": os.environ["CUDA_VISIBLE_DEVICES"],
        "device_name": device_name,
        "allocation_bytes": 1,
        "observed_expandable_segment_flags": expandable_flags,
        "cuda_memory_allocated_after_release": int(torch.cuda.memory_allocated(0)),
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(paths.allocator_smoke, payload)
    return payload


def _load_runtime_modules(project_root: Path = PROJECT_ROOT) -> tuple[Any, Any]:
    source = str(Path(project_root) / "src")
    scripts = str(Path(project_root) / "scripts")
    for entry in (source, scripts):
        if entry not in sys.path:
            sys.path.insert(0, entry)
    import r3_train_sft
    import r3_eval_endpoint

    return r3_train_sft, r3_eval_endpoint


def train_preflight(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
    require_allocator_environment()
    ensure_fresh_attempt_roots(paths)
    attempt01_sha = ensure_attempt01_preserved(paths.train_run.parents[1])
    if not paths.allocator_smoke.is_file() or paths.allocator_smoke.is_symlink():
        raise RuntimeError("model-free allocator smoke evidence is missing or unsafe")
    smoke = json.loads(paths.allocator_smoke.read_text(encoding="utf-8"))
    if smoke.get("status") != "R3_SFT_ATTEMPT02_ALLOCATOR_SMOKE_PASS":
        raise RuntimeError("attempt02 allocator smoke did not pass")

    trainer, _ = _load_runtime_modules(project_root)
    configure_training_paths(trainer, paths)
    if "torch" in sys.modules:
        raise RuntimeError("model-free attempt02 preflight imported torch")

    with redirect_stdout(io.StringIO()):
        trainer.preflight()
    with redirect_stdout(io.StringIO()) as captured:
        trainer.launch_audit_only()
    launch_audit = json.loads(captured.getvalue())
    preflight = json.loads(paths.train_preflight.read_text(encoding="utf-8"))
    if preflight.get("status") != "R3_SFT_MODEL_FREE_PRELAUNCH_PASS":
        raise RuntimeError("pinned trainer model-free preflight did not pass")
    if preflight.get("training_config") != trainer.TRAINING_CONFIG:
        raise RuntimeError("attempt02 changed a frozen scientific training field")
    if preflight.get("optimizer_updates") != 0 or preflight.get("model_loads") != 0:
        raise RuntimeError("attempt02 preflight recorded model/training activity")

    binding = {
        "status": "R3_SFT_ATTEMPT02_ENGINEERING_RECOVERY_READY",
        "attempt_id": ATTEMPT_ID,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "project_root": str(project_root),
        "execution_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=project_root, check=True,
            capture_output=True, text=True,
        ).stdout.strip(),
        "executor_sha256": sha_file(Path(__file__).resolve()),
        "attempt01_run_started_sha256": attempt01_sha,
        "training_manifest_sha256": sha_file(trainer.MANIFEST),
        "training_jsonl_sha256": sha_file(trainer.JSONL),
        "paired_endpoint_manifest_sha256": sha_file(trainer.ENDPOINT_MANIFEST),
        "model_inventory_sha256": sha_file(trainer.MODEL_INVENTORY),
        "model_config_sha256": sha_file(trainer.MODEL_DIR / "config.json"),
        "trainer_source_hashes": trainer.execution_source_hashes(),
        "training_config": trainer.TRAINING_CONFIG,
        "training_config_canonical_sha256": canonical_sha(trainer.TRAINING_CONFIG),
        "allocator_environment": {ALLOCATOR_ENV: os.environ[ALLOCATOR_ENV]},
        "allocator_smoke_sha256": sha_file(paths.allocator_smoke),
        "training_preflight_sha256": sha_file(paths.train_preflight),
        "training_launch_audit": launch_audit,
        "training_launch_audit_canonical_sha256": canonical_sha(launch_audit),
        "training_run_root": str(paths.train_run),
        "endpoint_run_root": str(paths.endpoint_run),
        "run_root_absent": not paths.train_run.exists(),
        "endpoint_root_absent": not paths.endpoint_run.exists(),
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(paths.train_binding, binding)
    if "torch" in sys.modules:
        raise RuntimeError("model-free attempt02 preflight imported torch")
    return binding


def training_launch_audit(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
    require_allocator_environment()
    trainer, _ = _load_runtime_modules(project_root)
    configure_training_paths(trainer, paths)
    binding = json.loads(paths.train_binding.read_text(encoding="utf-8"))
    if binding.get("status") != "R3_SFT_ATTEMPT02_ENGINEERING_RECOVERY_READY":
        raise RuntimeError("attempt02 binding is not PASS")
    if binding.get("executor_sha256") != sha_file(Path(__file__).resolve()):
        raise RuntimeError("attempt02 executor bytes changed after preflight")
    if binding.get("training_manifest_sha256") != sha_file(trainer.MANIFEST):
        raise RuntimeError("training manifest changed after attempt02 preflight")
    if binding.get("training_jsonl_sha256") != sha_file(trainer.JSONL):
        raise RuntimeError("training JSONL changed after attempt02 preflight")
    if binding.get("attempt01_run_started_sha256") != ensure_attempt01_preserved(paths.train_run.parents[1]):
        raise RuntimeError("attempt01 evidence changed after attempt02 preflight")
    if paths.train_run.exists() or paths.endpoint_run.exists():
        raise FileExistsError("attempt02 outputs appeared before the training launch audit")

    with redirect_stdout(io.StringIO()) as captured:
        trainer.launch_audit_only()
    observed = json.loads(captured.getvalue())
    payload = {
        "status": "R3_SFT_ATTEMPT02_TRAINING_LAUNCH_AUDIT_PASS",
        "attempt_id": ATTEMPT_ID,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "executor_sha256": sha_file(Path(__file__).resolve()),
        "attempt_binding_sha256": sha_file(paths.train_binding),
        "training_preflight_sha256": sha_file(paths.train_preflight),
        "allocator_environment": {ALLOCATOR_ENV: os.environ[ALLOCATOR_ENV]},
        "pinned_trainer_launch_audit": observed,
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(paths.train_launch_audit, payload)
    return payload


def verify_train_launch(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> Any:
    require_allocator_environment()
    trainer, _ = _load_runtime_modules(project_root)
    configure_training_paths(trainer, paths)
    binding = json.loads(paths.train_binding.read_text(encoding="utf-8"))
    audit = json.loads(paths.train_launch_audit.read_text(encoding="utf-8"))
    if binding.get("status") != "R3_SFT_ATTEMPT02_ENGINEERING_RECOVERY_READY":
        raise RuntimeError("attempt02 preflight binding missing")
    if audit.get("status") != "R3_SFT_ATTEMPT02_TRAINING_LAUNCH_AUDIT_PASS":
        raise RuntimeError("attempt02 immediate launch audit missing")
    if audit.get("executor_sha256") != sha_file(Path(__file__).resolve()):
        raise RuntimeError("attempt02 executor changed after launch audit")
    if audit.get("attempt_binding_sha256") != sha_file(paths.train_binding):
        raise RuntimeError("attempt02 binding changed after launch audit")
    if binding.get("training_manifest_sha256") != sha_file(trainer.MANIFEST):
        raise RuntimeError("training manifest changed after attempt02 qualification")
    if binding.get("training_jsonl_sha256") != sha_file(trainer.JSONL):
        raise RuntimeError("training JSONL changed after attempt02 qualification")
    if paths.train_run.exists() or paths.endpoint_run.exists():
        raise FileExistsError("attempt02 output roots must remain absent until trainer claims them")
    return trainer


def endpoint_preflight(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
    require_default_allocator_environment()
    trainer, evaluator = _load_runtime_modules(project_root)
    configure_training_paths(trainer, paths)
    configure_endpoint_paths(evaluator, paths)
    if not (paths.train_run / "RUN_COMPLETE.json").is_file():
        raise RuntimeError("attempt02 U15 training is not complete; refusing endpoint preflight")
    _, _, _, _, report, preflight_path = evaluator.build_preflight(
        "SFT", perform_adapter_probe=False
    )
    if preflight_path.exists() or preflight_path.is_symlink():
        raise FileExistsError(f"attempt02 endpoint preflight already exists: {preflight_path}")
    evaluator.write_new(preflight_path, report)
    return report


def run_endpoint(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> None:
    require_default_allocator_environment()
    trainer, evaluator = _load_runtime_modules(project_root)
    configure_training_paths(trainer, paths)
    configure_endpoint_paths(evaluator, paths)
    preflight_path = paths.status_dir / "sft_endpoint_preflight.json"
    if not preflight_path.is_file() or preflight_path.is_symlink():
        raise RuntimeError("attempt02 paired endpoint preflight is absent or unsafe")
    if not (paths.train_run / "RUN_COMPLETE.json").is_file():
        raise RuntimeError("attempt02 U15 training completion seal is missing")
    evaluator.run_condition("SFT")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode",
        choices=(
            "allocator-smoke",
            "train-preflight",
            "train-launch-audit",
            "train-run",
            "endpoint-preflight",
            "endpoint-run",
        ),
    )
    args = parser.parse_args()
    paths = attempt_paths()
    if args.mode == "allocator-smoke":
        payload = allocator_smoke(paths)
        print(json.dumps(payload, sort_keys=True), flush=True)
    elif args.mode == "train-preflight":
        payload = train_preflight(paths)
        print(json.dumps(payload, sort_keys=True), flush=True)
    elif args.mode == "train-launch-audit":
        payload = training_launch_audit(paths)
        print(json.dumps(payload, sort_keys=True), flush=True)
    elif args.mode == "train-run":
        trainer = verify_train_launch(paths)
        trainer.train()
    elif args.mode == "endpoint-preflight":
        payload = endpoint_preflight(paths)
        print(json.dumps(payload, sort_keys=True), flush=True)
    else:
        run_endpoint(paths)


if __name__ == "__main__":
    main()
