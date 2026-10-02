#!/usr/bin/env python3
"""Single isolated R3 recovery using compiled Qwen3 RMSNorm and frozen inputs."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import inspect
import io
import json
import math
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
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
import r3_sft_attempt02_executor as common  # noqa: E402


ATTEMPT_ID = "r3_sft_attempt04_compiled_rmsnorm_seed17"
ATTEMPT03_RUN_STARTED_SHA256 = (
    "b0452434bd685c07e92c203d591e73e6f0dbf06be3bb4603aa01c03a1c6de0a7"
)
ATTEMPT03_LAUNCHER_LOG_SHA256 = (
    "7d5786e5ac0996b5941b8d6dc3ffddf1b560f02b74ac49ab38d5c92069f81941"
)
ATTEMPT03_MODEL_LOAD_SHAS = {
    "rank0.json": "7e50e0670651fc49cdb985cb5aa9546fca4f74ac706a6f8ce17ea076eeef9b26",
    "rank1.json": "c3dd4f73681af3c052c808218991edd601af164a1fac08f6caa7d4e899677812",
    "rank2.json": "29876aa471e8d091bcb1670f542ff2a56be7f0d04d37238f1abc2cf15bf4c1be",
    "rank3.json": "ea9e98ac013c51d213b5ad5b6f1a5d33b40c3a23f80ef82ac2ad81bfef9ced14",
}
EXPECTED_QWEN3_MODELING_SHA256 = (
    "c65e07bf21e00faee9b53d8599b5bfd4608174597320f359e0aa714e80ff51ff"
)
EXPECTED_COMPILED_RMSNORM_PREFLIGHT_SHA256 = (
    "bcc93b98263320ecf13a74f3d0cd2945b3ae13d1dff5338ae356b3488d2abb8d"
)
EXPECTED_R3_EXECUTION_COMMIT = "35cd6df836a0ded088a5f9dc01c8762868f8e60a"
EXPECTED_TRAINING_CONFIG_CANONICAL_SHA256 = (
    "45c04daf65af7ab236da9d183558f27835a5dc751b4582096f78d51b41fdbbf5"
)
EXPECTED_TRAINING_JSONL_SHA256 = (
    "ad0f284b5ec5c6a72d49c492a589af3a594bc807701cee81e330f6cc6f707507"
)
EXPECTED_TRAINING_MANIFEST_SHA256 = (
    "e3bd0a7db32c46d2454a76b2db9ac5c632efc18edaae4e63e03f52934d3b4336"
)
EXPECTED_ENDPOINT_MANIFEST_SHA256 = (
    "4493012d807081dfb1bcce7d7a8a714634a22739487dcbf0cd37a45a630840d4"
)
EXPECTED_MODEL_INVENTORY_SHA256 = (
    "3e1214d1d8bf3ca631dafe2b04462720e8003d463fff82fda0dccb110816ff4d"
)
EXPECTED_MODEL_CONFIG_SHA256 = (
    "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
)
EXPECTED_TRAINER_SOURCE_HASHES = {
    "materializer": "2c9a969c01c5cbf739b8a6ebc5f4a5778aaf97c34b6b0fae439fe5c0648cebda",
    "provenance_validator": "a32178d60bf3584aa37370b9548102fba68b2268cba04e45d1e14a6c53017f9b",
    "serializer": "b3132966306b7c40df8b04bb6c0c9460e08931e0e6011c223090f75be49bd329",
    "trainer": "3c7fcbd343c9d0f47eb624009e2e0d93c4e3bc3205dae334053336bf24cc765f",
}
ATTEMPT03_STATUS_DIR = R3_ROOT / "status_sft_attempt03_flashattn_recheck1"
ATTEMPT03_RUN_DIR = R3_ROOT / "runs/sft_attempt03_flashattn_seed17_3epoch"
ATTEMPT03_MODEL_LOAD_DIR = ATTEMPT03_STATUS_DIR / "model_load_attestations"
RMSNORM_PREFLIGHT_PATH = Path(
    "/tmp/r3_compiled_rmsnorm_fsdp_preflight.py"
)
ALLOCATOR_ENV = common.ALLOCATOR_ENV
ALLOCATOR_VALUE = common.ALLOCATOR_VALUE
OTHER_ALLOCATOR_ENV = common.OTHER_ALLOCATOR_ENV
_INSTALLED_FORWARD: Any | None = None
_INSTALLED_CLASS: Any | None = None


@dataclass(frozen=True)
class AttemptPaths:
    train_run: Path
    train_preflight: Path
    train_binding: Path
    train_launch_audit: Path
    model_load_dir: Path
    training_seal: Path
    endpoint_run: Path
    endpoint_preflight: Path
    endpoint_seal: Path
    status_dir: Path


def attempt_paths(root: Path = R3_ROOT) -> AttemptPaths:
    root = Path(root)
    status_dir = root / "status_sft_attempt04_compiled_rmsnorm"
    train_run = root / "runs/sft_attempt04_compiled_rmsnorm_seed17_3epoch"
    endpoint_run = root / "runs/endpoint_sft_attempt04_compiled_rmsnorm_u15_seed17_eval40"
    return AttemptPaths(
        train_run=train_run,
        train_preflight=status_dir / "training_preflight.json",
        train_binding=status_dir / "attempt_binding.json",
        train_launch_audit=status_dir / "training_launch_audit.json",
        model_load_dir=status_dir / "model_load_attestations",
        training_seal=status_dir / "training_completion_seal.json",
        endpoint_run=endpoint_run,
        endpoint_preflight=status_dir / "sft_endpoint_preflight.json",
        endpoint_seal=status_dir / "endpoint_completion_seal.json",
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
        raise RuntimeError(f"{ALLOCATOR_ENV} must equal the frozen R3 training value")
    if environment.get(OTHER_ALLOCATOR_ENV):
        raise RuntimeError(f"{OTHER_ALLOCATOR_ENV} must be unset")


def require_default_allocator_environment(environment: dict[str, str] | None = None) -> None:
    environment = os.environ if environment is None else environment
    if environment.get(ALLOCATOR_ENV) or environment.get(OTHER_ALLOCATOR_ENV):
        raise RuntimeError("paired endpoint must use the unchanged BASE allocator profile")


def ensure_fresh_attempt(paths: AttemptPaths, *, include_status: bool = False) -> None:
    for path in (paths.train_run, paths.endpoint_run):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"attempt04 root must be absent; no resume/retry: {path}")
    if include_status:
        for path in (
            paths.train_preflight, paths.train_binding, paths.train_launch_audit,
            paths.model_load_dir, paths.training_seal, paths.endpoint_preflight,
            paths.endpoint_seal,
        ):
            if path.exists() or path.is_symlink():
                raise FileExistsError(f"attempt04 evidence path must be absent: {path}")


def verify_closed_attempts(root: Path = R3_ROOT) -> dict[str, Any]:
    attempt01_sha = common.ensure_attempt01_preserved(root)
    attempt02_marker = root / "runs/sft_attempt02_seed17_3epoch/RUN_STARTED.json"
    if attempt02_marker.is_symlink() or not attempt02_marker.is_file():
        raise RuntimeError("immutable attempt02 marker missing or unsafe")
    attempt02_sha = sha_file(attempt02_marker)
    if attempt02_sha != "f915adb3062b87c7e0db58dae2a600f9d171fe403837ba754ebf75705f946eca":
        raise RuntimeError("immutable attempt02 marker changed")
    marker = ATTEMPT03_RUN_DIR / "RUN_STARTED.json"
    if marker.is_symlink() or not marker.is_file():
        raise RuntimeError("immutable attempt03 RUN_STARTED missing or unsafe")
    attempt03_sha = sha_file(marker)
    if attempt03_sha != ATTEMPT03_RUN_STARTED_SHA256:
        raise RuntimeError("immutable attempt03 RUN_STARTED changed")
    launcher_log = ATTEMPT03_STATUS_DIR / "training_launcher_module.log"
    if launcher_log.is_symlink() or not launcher_log.is_file():
        raise RuntimeError("immutable attempt03 launcher log missing or unsafe")
    launcher_log_sha = sha_file(launcher_log)
    if launcher_log_sha != ATTEMPT03_LAUNCHER_LOG_SHA256:
        raise RuntimeError("immutable attempt03 launcher log changed")
    attempt03_files = sorted(
        path.relative_to(ATTEMPT03_RUN_DIR).as_posix()
        for path in ATTEMPT03_RUN_DIR.rglob("*")
        if path.is_file() or path.is_symlink()
    )
    if attempt03_files != ["RUN_STARTED.json"]:
        raise RuntimeError(f"attempt03 run root changed or contains new outputs: {attempt03_files}")
    model_load_shas = {}
    for name, expected in ATTEMPT03_MODEL_LOAD_SHAS.items():
        path = ATTEMPT03_MODEL_LOAD_DIR / name
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"immutable attempt03 model-load attestation missing: {name}")
        observed = sha_file(path)
        if observed != expected:
            raise RuntimeError(f"immutable attempt03 model-load attestation changed: {name}")
        model_load_shas[name] = observed
    return {
        "attempt01_run_started_sha256": attempt01_sha,
        "attempt02_run_started_sha256": attempt02_sha,
        "attempt03_run_started_sha256": attempt03_sha,
        "attempt03_launcher_log_sha256": launcher_log_sha,
        "attempt03_model_load_attestation_sha256": model_load_shas,
    }


def configure_training_paths(trainer: Any, paths: AttemptPaths) -> None:
    trainer.RUN_DIR = paths.train_run
    trainer.PREFLIGHT = paths.train_preflight
    trainer.SFT_ENDPOINT_RUN = paths.endpoint_run


def configure_endpoint_paths(evaluator: Any, paths: AttemptPaths) -> None:
    evaluator.SFT_TRAIN_RUN = paths.train_run
    evaluator.SFT_RUN = paths.endpoint_run
    evaluator.STATUS_DIR = paths.status_dir


def load_runtime_modules(project_root: Path = PROJECT_ROOT) -> tuple[Any, Any]:
    source = str(Path(project_root) / "src")
    scripts = str(Path(project_root) / "scripts")
    for entry in (source, scripts):
        if entry not in sys.path:
            sys.path.insert(0, entry)
    import r3_train_sft
    import r3_eval_endpoint

    return r3_train_sft, r3_eval_endpoint


def validate_frozen_inputs(trainer: Any) -> dict[str, str]:
    observed = {
        "training_jsonl_sha256": sha_file(trainer.JSONL),
        "training_manifest_sha256": sha_file(trainer.MANIFEST),
        "endpoint_manifest_sha256": sha_file(trainer.ENDPOINT_MANIFEST),
        "model_inventory_sha256": sha_file(trainer.MODEL_INVENTORY),
        "model_config_sha256": sha_file(trainer.MODEL_DIR / "config.json"),
        "trainer_source_hashes": trainer.execution_source_hashes(),
    }
    expected = {
        "training_jsonl_sha256": EXPECTED_TRAINING_JSONL_SHA256,
        "training_manifest_sha256": EXPECTED_TRAINING_MANIFEST_SHA256,
        "endpoint_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST_SHA256,
        "model_inventory_sha256": EXPECTED_MODEL_INVENTORY_SHA256,
        "model_config_sha256": EXPECTED_MODEL_CONFIG_SHA256,
        "trainer_source_hashes": EXPECTED_TRAINER_SOURCE_HASHES,
    }
    if observed != expected:
        raise RuntimeError(f"frozen scientific input/source hash mismatch: {observed}")
    manifest = json.loads(trainer.MANIFEST.read_text(encoding="utf-8"))
    if manifest.get("r3_execution_commit") != EXPECTED_R3_EXECUTION_COMMIT:
        raise RuntimeError("R3 data manifest code-commit binding changed")
    if manifest.get("training_config") != trainer.TRAINING_CONFIG:
        raise RuntimeError("frozen scientific training config differs from trainer")
    if trainer.TRAINING_CONFIG.get("seed") != 17 or trainer.TRAINING_CONFIG.get("learning_rate") != 1e-6:
        raise RuntimeError("R3 frozen seed or learning rate changed")
    if trainer.TRAINING_CONFIG.get("final_checkpoint_update") != 15:
        raise RuntimeError("R3 frozen update budget changed")
    return observed


def train_preflight(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
    require_allocator_environment()
    ensure_fresh_attempt(paths, include_status=True)
    prior = verify_closed_attempts(paths.train_run.parents[1])
    trainer, _ = load_runtime_modules(project_root)
    configure_training_paths(trainer, paths)
    frozen = validate_frozen_inputs(trainer)
    if subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=project_root,
        check=True, capture_output=True, text=True,
    ).stdout.strip() != EXPECTED_R3_EXECUTION_COMMIT:
        raise RuntimeError("pinned trainer source checkout is not the frozen R3 commit")
    if "torch" in sys.modules:
        raise RuntimeError("model-free attempt04 preflight imported torch")
    with redirect_stdout(io.StringIO()):
        trainer.preflight()
    with redirect_stdout(io.StringIO()) as captured:
        trainer.launch_audit_only()
    launch_audit = json.loads(captured.getvalue())
    preflight = json.loads(paths.train_preflight.read_text(encoding="utf-8"))
    if (
        preflight.get("status") != "R3_SFT_MODEL_FREE_PRELAUNCH_PASS"
        or preflight.get("optimizer_updates") != 0
        or preflight.get("model_loads") != 0
        or preflight.get("training_config") != trainer.TRAINING_CONFIG
    ):
        raise RuntimeError("pinned R3 trainer model-free preflight did not pass")
    if paths.train_run.exists() or paths.endpoint_run.exists():
        raise FileExistsError("attempt04 roots appeared during model-free preflight")
    probe_bytes = RMSNORM_PREFLIGHT_PATH.read_bytes()
    probe_sha = hashlib.sha256(probe_bytes).hexdigest()
    if probe_sha != EXPECTED_COMPILED_RMSNORM_PREFLIGHT_SHA256:
        raise RuntimeError("compiled RMSNorm model-free preflight source is missing or changed")
    payload = {
        "status": "R3_SFT_ATTEMPT04_COMPILED_RMSNORM_MODEL_FREE_PREFLIGHT_PASS",
        "attempt_id": ATTEMPT_ID,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "project_root": str(project_root),
        "execution_commit": EXPECTED_R3_EXECUTION_COMMIT,
        "executor_sha256": sha_file(Path(__file__).resolve()),
        "compiled_rmsnorm_preflight_sha256": probe_sha,
        "frozen_inputs": frozen,
        "preserved_attempts": prior,
        "training_config": trainer.TRAINING_CONFIG,
        "training_config_canonical_sha256": common.canonical_sha(trainer.TRAINING_CONFIG),
        "runtime_change": {
            "only_change": "compile unchanged Qwen3RMSNorm.forward",
            "fullgraph": True,
            "dynamic": True,
            "flash_attention_backend": "flash_attention_2 (unchanged from attempt03)",
            "allocator_environment": {ALLOCATOR_ENV: ALLOCATOR_VALUE},
        },
        "pinned_trainer_preflight_sha256": sha_file(paths.train_preflight),
        "pinned_trainer_launch_audit": launch_audit,
        "pinned_trainer_launch_audit_canonical_sha256": common.canonical_sha(launch_audit),
        "training_run_root": str(paths.train_run),
        "endpoint_run_root": str(paths.endpoint_run),
        "training_root_absent": True,
        "endpoint_root_absent": True,
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(paths.train_binding, payload)
    return payload


def training_launch_audit(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
    require_allocator_environment()
    trainer, _ = load_runtime_modules(project_root)
    configure_training_paths(trainer, paths)
    frozen = validate_frozen_inputs(trainer)
    binding = json.loads(paths.train_binding.read_text(encoding="utf-8"))
    if binding.get("status") != "R3_SFT_ATTEMPT04_COMPILED_RMSNORM_MODEL_FREE_PREFLIGHT_PASS":
        raise RuntimeError("attempt04 model-free binding missing")
    if binding.get("executor_sha256") != sha_file(Path(__file__).resolve()):
        raise RuntimeError("attempt04 executor changed after preflight")
    if binding.get("compiled_rmsnorm_preflight_sha256") != EXPECTED_COMPILED_RMSNORM_PREFLIGHT_SHA256:
        raise RuntimeError("compiled RMSNorm preflight source changed after qualification")
    if binding.get("frozen_inputs") != frozen:
        raise RuntimeError("frozen scientific inputs changed after preflight")
    prior = verify_closed_attempts(paths.train_run.parents[1])
    if binding.get("preserved_attempts") != prior:
        raise RuntimeError("attempt01-03 evidence changed after attempt04 preflight")
    ensure_fresh_attempt(paths)
    with redirect_stdout(io.StringIO()) as captured:
        trainer.launch_audit_only()
    observed = json.loads(captured.getvalue())
    payload = {
        "status": "R3_SFT_ATTEMPT04_IMMEDIATE_LAUNCH_AUDIT_PASS",
        "attempt_id": ATTEMPT_ID,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "executor_sha256": sha_file(Path(__file__).resolve()),
        "attempt_binding_sha256": sha_file(paths.train_binding),
        "frozen_inputs": frozen,
        "preserved_attempts": prior,
        "pinned_trainer_launch_audit": observed,
        "pinned_trainer_launch_audit_canonical_sha256": common.canonical_sha(observed),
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
    trainer, _ = load_runtime_modules(project_root)
    configure_training_paths(trainer, paths)
    binding = json.loads(paths.train_binding.read_text(encoding="utf-8"))
    audit = json.loads(paths.train_launch_audit.read_text(encoding="utf-8"))
    if binding.get("status") != "R3_SFT_ATTEMPT04_COMPILED_RMSNORM_MODEL_FREE_PREFLIGHT_PASS":
        raise RuntimeError("attempt04 preflight binding is missing")
    if audit.get("status") != "R3_SFT_ATTEMPT04_IMMEDIATE_LAUNCH_AUDIT_PASS":
        raise RuntimeError("attempt04 immediate launch audit is missing")
    if binding.get("executor_sha256") != sha_file(Path(__file__).resolve()):
        raise RuntimeError("attempt04 executor changed after launch audit")
    if audit.get("attempt_binding_sha256") != sha_file(paths.train_binding):
        raise RuntimeError("attempt04 binding changed after launch audit")
    validate_frozen_inputs(trainer)
    verify_closed_attempts(paths.train_run.parents[1])
    if paths.train_run.exists() or paths.endpoint_run.exists():
        raise FileExistsError("attempt04 output roots must be absent before first dispatch")
    return trainer


def override_from_pretrained(model_class: Any, loader: Any):
    """Temporarily override the shared Transformers loader, restoring it exactly."""
    from contextlib import contextmanager

    @contextmanager
    def override():
        had_local_descriptor = "from_pretrained" in model_class.__dict__
        local_descriptor = model_class.__dict__.get("from_pretrained")
        setattr(model_class, "from_pretrained", staticmethod(loader))
        try:
            yield
        finally:
            if had_local_descriptor:
                setattr(model_class, "from_pretrained", local_descriptor)
            else:
                delattr(model_class, "from_pretrained")

    return override()


def load_model_with_flash_attention2(
    original_from_pretrained: Any, *args: Any, **kwargs: Any
) -> Any:
    kwargs = dict(kwargs)
    existing = kwargs.get("attn_implementation")
    if existing not in (None, "flash_attention_2"):
        raise RuntimeError(f"refusing conflicting attention backend: {existing}")
    kwargs["attn_implementation"] = "flash_attention_2"
    model = original_from_pretrained(*args, **kwargs)
    observed = getattr(getattr(model, "config", None), "_attn_implementation", None)
    if observed != "flash_attention_2":
        raise RuntimeError(f"loaded model attention backend mismatch: {observed}")
    return model


def install_compiled_rmsnorm_forward(torch: Any, norm_class: Any) -> dict[str, Any]:
    global _INSTALLED_CLASS, _INSTALLED_FORWARD
    source_path = Path(inspect.getsourcefile(norm_class) or "")
    if not source_path.is_file() or sha_file(source_path) != EXPECTED_QWEN3_MODELING_SHA256:
        raise RuntimeError("pinned Qwen3 RMSNorm source file hash mismatch")
    if _INSTALLED_CLASS is norm_class and norm_class.forward is _INSTALLED_FORWARD:
        raise RuntimeError("compiled RMSNorm patch installation must occur once per worker")
    original_forward = norm_class.forward
    compiled_forward = torch.compile(original_forward, fullgraph=True, dynamic=True)
    norm_class.forward = compiled_forward
    _INSTALLED_CLASS = norm_class
    _INSTALLED_FORWARD = compiled_forward
    if norm_class.forward is not compiled_forward:
        raise RuntimeError("compiled RMSNorm patch did not remain installed")
    return {
        "source_path": str(source_path),
        "source_sha256": sha_file(source_path),
        "compile_fullgraph": True,
        "compile_dynamic": True,
        "compiled_forward_installed": True,
    }


def train_with_compiled_rmsnorm(trainer: Any, paths: AttemptPaths) -> None:
    import torch
    from transformers import AutoModelForCausalLM
    from transformers.models.qwen3.modeling_qwen3 import Qwen3RMSNorm

    patch_record = install_compiled_rmsnorm_forward(torch, Qwen3RMSNorm)
    original_loader = AutoModelForCausalLM.from_pretrained

    def checked_loader(*args: Any, **kwargs: Any) -> Any:
        if Qwen3RMSNorm.forward is not _INSTALLED_FORWARD:
            raise RuntimeError("compiled Qwen3 RMSNorm patch is not active at model load")
        model = common.load_model_with_flash_attention2(original_loader, *args, **kwargs)
        rank = int(os.environ.get("RANK", "-1"))
        config = getattr(model, "config", None)
        layer_count = int(getattr(config, "num_hidden_layers", -1))
        norm_count = sum(1 for module in model.modules() if isinstance(module, Qwen3RMSNorm))
        expected_norms = 2 * layer_count + 1
        if layer_count != 36 or norm_count != expected_norms:
            raise RuntimeError(
                f"loaded Qwen3 RMSNorm topology mismatch: layers={layer_count}, norms={norm_count}"
            )
        if not 0 <= rank < 4:
            raise RuntimeError(f"unexpected distributed rank for attempt04: {rank}")
        run_marker = paths.train_run / "RUN_STARTED.json"
        if run_marker.is_symlink() or not run_marker.is_file():
            raise RuntimeError("attempt04 RUN_STARTED must exist before model-load attestation")
        payload = {
            "status": "R3_SFT_ATTEMPT04_COMPILED_RMSNORM_MODEL_LOAD_PASS",
            "attempt_id": ATTEMPT_ID,
            "rank": rank,
            "world_size": 4,
            "model_type": getattr(config, "model_type", None),
            "attention_backend": getattr(config, "_attn_implementation", None),
            "qwen3_decoder_layers": layer_count,
            "qwen3_rmsnorm_module_count": norm_count,
            "compiled_rmsnorm_patch": patch_record,
            "run_started_sha256": sha_file(run_marker),
            "model_config_sha256": sha_file(trainer.MODEL_DIR / "config.json"),
            "optimizer_updates": 0,
            "generation_requests": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
        }
        write_new_json(paths.model_load_dir / f"rank{rank}.json", payload)
        return model

    with override_from_pretrained(AutoModelForCausalLM, checked_loader):
        trainer.train()


def train_run(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> None:
    trainer = verify_train_launch(paths, project_root)
    train_with_compiled_rmsnorm(trainer, paths)


def verify_training_completion(paths: AttemptPaths) -> dict[str, Any]:
    marker = paths.train_run / "RUN_COMPLETE.json"
    updates = paths.train_run / "metrics/update_metrics.jsonl"
    export = paths.train_run / "exports/final_export_manifest.json"
    if any(not path.is_file() or path.is_symlink() for path in (marker, updates, export)):
        raise RuntimeError("attempt04 U15 completion, updates, or export manifest missing")
    marker_obj = json.loads(marker.read_text(encoding="utf-8"))
    export_obj = json.loads(export.read_text(encoding="utf-8"))
    preflight_obj = json.loads(paths.train_preflight.read_text(encoding="utf-8"))
    update_rows = [json.loads(line) for line in updates.read_text(encoding="utf-8").splitlines() if line]
    if (
        marker_obj != {**export_obj, "status": "R3_SFT_15_UPDATES_COMPLETE"}
        or marker_obj.get("status") != "R3_SFT_15_UPDATES_COMPLETE"
        or export_obj.get("optimizer_updates") != 15
        or export_obj.get("training_config") is None
        or canonical_sha(export_obj.get("training_config")) != EXPECTED_TRAINING_CONFIG_CANONICAL_SHA256
        or export_obj.get("training_manifest_sha256") != EXPECTED_TRAINING_MANIFEST_SHA256
        or export_obj.get("training_jsonl_sha256") != EXPECTED_TRAINING_JSONL_SHA256
        or export_obj.get("base_model_inventory_sha256") != EXPECTED_MODEL_INVENTORY_SHA256
        or export_obj.get("base_model_config_sha256") != EXPECTED_MODEL_CONFIG_SHA256
        or export_obj.get("runtime_identity") != preflight_obj.get("runtime_identity")
        or export_obj.get("examples") != 19
        or export_obj.get("action_label_token_presentations") != 48087
        or marker_obj.get("model_calls") != 0
        or marker_obj.get("generation_requests") != 0
        or marker_obj.get("critic_calls") != 0
        or marker_obj.get("teacher_forwards") != 0
        or len(update_rows) != 15
        or [row.get("update") for row in update_rows] != list(range(1, 16))
        or sum(int(row.get("active_action_tokens", -1)) for row in update_rows) != 48087
        or any(
            not isinstance(row.get("mean_action_token_loss"), (int, float))
            or not math.isfinite(float(row["mean_action_token_loss"]))
            for row in update_rows
        )
    ):
        raise RuntimeError("attempt04 does not satisfy the exact 15-update training contract")
    rank_shas = {}
    for rank in range(4):
        path = paths.model_load_dir / f"rank{rank}.json"
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"attempt04 rank {rank} compiled-load attestation missing")
        row = json.loads(path.read_text(encoding="utf-8"))
        if (
            row.get("status") != "R3_SFT_ATTEMPT04_COMPILED_RMSNORM_MODEL_LOAD_PASS"
            or row.get("compiled_rmsnorm_patch", {}).get("compiled_forward_installed") is not True
            or row.get("compiled_rmsnorm_patch", {}).get("source_sha256") != EXPECTED_QWEN3_MODELING_SHA256
            or row.get("qwen3_decoder_layers") != 36
            or row.get("qwen3_rmsnorm_module_count") != 73
            or row.get("attention_backend") != "flash_attention_2"
            or row.get("model_config_sha256") != EXPECTED_MODEL_CONFIG_SHA256
            or row.get("optimizer_updates") != 0
            or row.get("run_started_sha256") != sha_file(paths.train_run / "RUN_STARTED.json")
        ):
            raise RuntimeError(f"attempt04 rank {rank} attestation contract failed")
        rank_shas[f"rank{rank}.json"] = sha_file(path)
    return {
        "status": "R3_SFT_ATTEMPT04_TRAINING_SEALED",
        "attempt_id": ATTEMPT_ID,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "run_started_sha256": sha_file(paths.train_run / "RUN_STARTED.json"),
        "run_complete_sha256": sha_file(marker),
        "update_metrics_sha256": sha_file(updates),
        "final_export_manifest_sha256": sha_file(export),
        "model_load_attestation_sha256": rank_shas,
        "optimizer_updates": 15,
        "generation_requests": int(marker_obj.get("generation_requests", 0)),
        "critic_calls": int(marker_obj.get("critic_calls", 0)),
        "teacher_forwards": int(marker_obj.get("teacher_forwards", 0)),
        "endpoint_trajectories": 0,
    }


def training_seal(paths: AttemptPaths) -> dict[str, Any]:
    if paths.training_seal.exists() or paths.training_seal.is_symlink():
        raise FileExistsError("attempt04 training seal already exists")
    result = verify_training_completion(paths)
    write_new_json(paths.training_seal, result)
    return result


def endpoint_preflight(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
    require_default_allocator_environment()
    verify_training_completion(paths)
    if not paths.training_seal.is_file() or paths.training_seal.is_symlink():
        raise RuntimeError("attempt04 immutable training completion seal is missing")
    trainer, evaluator = load_runtime_modules(project_root)
    configure_training_paths(trainer, paths)
    configure_endpoint_paths(evaluator, paths)
    if not (paths.train_run / "RUN_COMPLETE.json").is_file():
        raise RuntimeError("attempt04 U15 completion seal is missing")
    _, _, _, _, report, preflight_path = evaluator.build_preflight(
        "SFT", perform_adapter_probe=False
    )
    if preflight_path != paths.endpoint_preflight:
        raise RuntimeError("attempt04 endpoint preflight path differs from frozen path")
    if preflight_path.exists() or preflight_path.is_symlink():
        raise FileExistsError("attempt04 endpoint preflight already exists")
    evaluator.write_new(preflight_path, report)
    return report


def endpoint_run(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
    require_default_allocator_environment()
    if not paths.endpoint_preflight.is_file() or paths.endpoint_preflight.is_symlink():
        raise RuntimeError("attempt04 paired endpoint preflight is absent or unsafe")
    trainer, evaluator = load_runtime_modules(project_root)
    configure_training_paths(trainer, paths)
    configure_endpoint_paths(evaluator, paths)
    evaluator.run_condition("SFT")
    summary_path = paths.endpoint_run / "summary.json"
    seal_path = paths.endpoint_run / "R3_ENDPOINT_SEAL.json"
    for path in (summary_path, seal_path):
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"attempt04 endpoint result missing or unsafe: {path.name}")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    seal = json.loads(seal_path.read_text(encoding="utf-8"))
    if (
        summary.get("status") != "R3_SFT_SEED17_FINAL_U15_EVAL_COMPLETE"
        or summary.get("condition") != "R3_SFT_SEED17_FINAL_U15"
        or summary.get("completed_trajectories") != 40
        or summary.get("target_trajectories") != 40
        or summary.get("evaluation_manifest_sha256") != EXPECTED_ENDPOINT_MANIFEST_SHA256
        or summary.get("scope") != "R3_TEXT_RECONSTRUCTED_N20_IN_POOL_PAIRED_ENDPOINT"
        or not isinstance(summary.get("success_count"), int)
        or not 0 <= summary.get("success_count", -1) <= 40
        or summary.get("optimizer_updates") != 0
        or summary.get("critic_calls") != 0
        or summary.get("teacher_forwards") != 0
        or seal.get("status") != "R3_PAIRED_ENDPOINT_40_OF_40_VALIDATED"
        or seal.get("condition") != "R3_SFT_SEED17_FINAL_U15"
        or seal.get("paired_manifest_sha256") != EXPECTED_ENDPOINT_MANIFEST_SHA256
        or seal.get("success_count") != summary.get("success_count")
    ):
        raise RuntimeError("attempt04 paired endpoint did not seal exact 40/40")
    result = {
        "status": "R3_SFT_ATTEMPT04_PAIRED_ENDPOINT_SEALED",
        "attempt_id": ATTEMPT_ID,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "summary_sha256": sha_file(summary_path),
        "endpoint_seal_sha256": sha_file(seal_path),
        "trajectories_sha256": sha_file(paths.endpoint_run / "trajectories.jsonl"),
        "assistant_outputs_sha256": sha_file(paths.endpoint_run / "assistant_outputs.jsonl"),
        "paired_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST_SHA256,
        "success_count": summary.get("success_count"),
        "completed_trajectories": summary.get("completed_trajectories"),
        "target_trajectories": summary.get("target_trajectories"),
        "model_calls": summary.get("model_calls"),
        "parser_failure_count": summary.get("parser_failure_count"),
        "runtime_failure_count": summary.get("runtime_failure_count"),
        "timeout_count": summary.get("timeout_count"),
        "optimizer_updates": summary.get("optimizer_updates"),
        "critic_calls": summary.get("critic_calls"),
        "teacher_forwards": summary.get("teacher_forwards"),
        "endpoint_trajectories": 40,
    }
    write_new_json(paths.endpoint_seal, result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode",
        choices=(
            "train-preflight", "train-launch-audit", "train-run",
            "training-seal", "endpoint-preflight", "endpoint-run",
        ),
    )
    args = parser.parse_args()
    paths = attempt_paths()
    if args.mode == "train-preflight":
        payload = train_preflight(paths)
    elif args.mode == "train-launch-audit":
        payload = training_launch_audit(paths)
    elif args.mode == "train-run":
        train_run(paths)
        return
    elif args.mode == "training-seal":
        payload = training_seal(paths)
    elif args.mode == "endpoint-preflight":
        payload = endpoint_preflight(paths)
    else:
        payload = endpoint_run(paths)
    print(json.dumps(payload, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
