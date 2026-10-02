#!/usr/bin/env python3
"""One isolated R3 SFT recovery using Qwen3's supported FlashAttention-2 path."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from dataclasses import dataclass
from datetime import datetime, timezone
import importlib.metadata
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from contextlib import contextmanager
from typing import Any, Callable

import r3_sft_attempt02_executor as common


PROJECT_ROOT = common.PROJECT_ROOT
R3_ROOT = common.R3_ROOT
ATTEMPT_ID = "r3_sft_attempt03_flash_attention2"
ATTENTION_BACKEND = "flash_attention_2"
ALLOCATOR_ENV = common.ALLOCATOR_ENV
ALLOCATOR_VALUE = common.ALLOCATOR_VALUE
OTHER_ALLOCATOR_ENV = common.OTHER_ALLOCATOR_ENV
ATTEMPT01_RUN_STARTED_SHA256 = common.ATTEMPT01_RUN_STARTED_SHA256
ATTEMPT02_RUN_STARTED_SHA256 = (
    "f915adb3062b87c7e0db58dae2a600f9d171fe403837ba754ebf75705f946eca"
)
ATTEMPT02_ALLOCATOR_SMOKE_SHA256 = (
    "62caca7732391c300344b06f947df13c5589281b8e5e5e35f6b9458631e83cb9"
)
INITIAL_PREFLIGHT_DIR = R3_ROOT / "status_sft_attempt03_flashattn"
INITIAL_PREFLIGHT_SHAS = {
    "training_preflight.json": "a01fe8fc4c436d10fc5dcda680da4b2cc80543b29fcca378006d7917db571ad9",
    "attempt_binding.json": "2cb170005101be528bb8554b77e43606c0709163335c1bd96524aae497d2f049",
    "training_launch_audit.json": "085cc404b95daa13f3b8aef808a66dac8f5a4804592922f668a840974a7ce962",
}


@dataclass(frozen=True)
class AttemptPaths:
    train_run: Path
    train_preflight: Path
    train_binding: Path
    train_launch_audit: Path
    allocator_smoke: Path
    flash_attention_smoke: Path
    model_load_dir: Path
    endpoint_run: Path
    status_dir: Path


def attempt_paths(root: Path = R3_ROOT) -> AttemptPaths:
    root = Path(root)
    status_dir = root / "status_sft_attempt03_flashattn_recheck1"
    return AttemptPaths(
        train_run=root / "runs/sft_attempt03_flashattn_seed17_3epoch",
        train_preflight=status_dir / "training_preflight.json",
        train_binding=status_dir / "attempt_binding.json",
        train_launch_audit=status_dir / "training_launch_audit.json",
        allocator_smoke=(
            root / "status_sft_attempt02/allocator_smoke.json"
        ),
        flash_attention_smoke=(
            root / "status_sft_attempt03_flashattn/flash_attention_smoke.json"
        ),
        model_load_dir=status_dir / "model_load_attestations",
        endpoint_run=root / "runs/endpoint_sft_attempt03_flashattn_u15_seed17_eval40",
        status_dir=status_dir,
    )


def require_allocator_environment(environment: dict[str, str] | None = None) -> None:
    environment = os.environ if environment is None else environment
    if environment.get(ALLOCATOR_ENV) != ALLOCATOR_VALUE:
        raise RuntimeError(f"{ALLOCATOR_ENV} must equal the attempt03 runtime value")
    if environment.get(OTHER_ALLOCATOR_ENV):
        raise RuntimeError(f"{OTHER_ALLOCATOR_ENV} must be unset")


def ensure_fresh_attempt(paths: AttemptPaths, *, allow_smokes: bool = False) -> None:
    for path in (paths.train_run, paths.endpoint_run):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"attempt03 output root must be absent: {path}")
    evidence_paths = (paths.train_preflight, paths.train_binding, paths.train_launch_audit)
    for path in evidence_paths:
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"attempt03 evidence path must be absent: {path}")
    if paths.model_load_dir.exists() or paths.model_load_dir.is_symlink():
        raise FileExistsError(f"attempt03 model-load attestation root must be absent: {paths.model_load_dir}")
    if not allow_smokes and (paths.flash_attention_smoke.exists() or paths.flash_attention_smoke.is_symlink()):
        raise FileExistsError("attempt03 FlashAttention smoke already exists")


def attempt02_marker_sha(root: Path = R3_ROOT) -> str:
    marker = Path(root) / "runs/sft_attempt02_seed17_3epoch/RUN_STARTED.json"
    if marker.is_symlink() or not marker.is_file():
        raise RuntimeError("attempt02 RUN_STARTED evidence is missing or unsafe")
    observed = common.sha_file(marker)
    if observed != ATTEMPT02_RUN_STARTED_SHA256:
        raise RuntimeError("attempt02 evidence changed; refusing attempt03")
    return observed


def ensure_prior_attempts_preserved(root: Path = R3_ROOT) -> tuple[str, str]:
    first = common.ensure_attempt01_preserved(root)
    second = attempt02_marker_sha(root)
    return first, second


def verify_initial_preflight_preserved(root: Path = R3_ROOT) -> dict[str, str]:
    observed: dict[str, str] = {}
    for name, expected in INITIAL_PREFLIGHT_SHAS.items():
        path = Path(root) / "status_sft_attempt03_flashattn" / name
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"initial attempt03 gate evidence is missing or unsafe: {name}")
        observed[name] = common.sha_file(path)
        if observed[name] != expected:
            raise RuntimeError(f"initial attempt03 gate evidence changed: {name}")
    return observed


def flash_attention_smoke(paths: AttemptPaths) -> dict[str, Any]:
    """Exercise the installed Qwen3 GQA FlashAttention kernel on synthetic tensors."""
    require_allocator_environment()
    ensure_fresh_attempt(paths)
    ensure_prior_attempts_preserved(paths.train_run.parents[1])
    if os.environ.get("CUDA_VISIBLE_DEVICES") != "0":
        raise RuntimeError("FlashAttention smoke must be isolated to physical GPU 0")

    import torch
    from flash_attn import flash_attn_func
    from transformers import AutoConfig
    from transformers.modeling_utils import ALL_ATTENTION_FUNCTIONS
    from transformers.models.qwen3.modeling_qwen3 import Qwen3ForCausalLM

    trainer, _ = common._load_runtime_modules(PROJECT_ROOT)
    # The smoke is sized to the longest frozen example, without instantiating Qwen weights.
    rows = [json.loads(line) for line in trainer.JSONL.read_text(encoding="utf-8").splitlines() if line]
    sequence_length = max(len(row["input_ids"]) for row in rows)
    config = AutoConfig.from_pretrained(str(trainer.MODEL_DIR), local_files_only=True)
    if config.model_type != "qwen3" or not Qwen3ForCausalLM._supports_flash_attn_2:
        raise RuntimeError("pinned Qwen3 model class does not declare FlashAttention-2 support")
    if ATTENTION_BACKEND not in ALL_ATTENTION_FUNCTIONS:
        raise RuntimeError("pinned Transformers runtime has no registered FlashAttention-2 backend")
    if config.use_sliding_window:
        raise RuntimeError("unexpected sliding-window mode requires a separately sized smoke")
    heads = int(config.num_attention_heads)
    kv_heads = int(config.num_key_value_heads)
    head_dim = int(config.hidden_size) // heads
    if heads != 32 or kv_heads != 8 or head_dim != 128:
        raise RuntimeError("Qwen3-8B GQA dimensions differ from the frozen smoke contract")

    torch.manual_seed(183)
    query = torch.randn((1, sequence_length, heads, head_dim), device="cuda:0", dtype=torch.bfloat16)
    key = torch.randn((1, sequence_length, kv_heads, head_dim), device="cuda:0", dtype=torch.bfloat16)
    value = torch.randn_like(key)
    output = flash_attn_func(query, key, value, dropout_p=0.0, causal=True)
    torch.cuda.synchronize()
    if list(output.shape) != [1, sequence_length, heads, head_dim]:
        raise RuntimeError(f"unexpected FlashAttention output shape: {list(output.shape)}")
    if not bool(torch.isfinite(output).all().item()):
        raise RuntimeError("synthetic FlashAttention output contains non-finite values")
    peak_allocated_mib = round(torch.cuda.max_memory_allocated(0) / 1024**2, 2)
    device_name = torch.cuda.get_device_name(0)
    del output, query, key, value
    torch.cuda.synchronize()
    torch.cuda.empty_cache()
    after_release = int(torch.cuda.memory_allocated(0))
    if after_release != 0:
        raise RuntimeError(f"synthetic smoke leaked allocated CUDA memory: {after_release}")

    payload = {
        "status": "R3_SFT_ATTEMPT03_FLASH_ATTENTION2_SYNTHETIC_SMOKE_PASS",
        "attempt_id": ATTEMPT_ID,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "torch_version": torch.__version__,
        "flash_attn_version": importlib.metadata.version("flash-attn"),
        "transformers_version": importlib.metadata.version("transformers"),
        "attention_backend": ATTENTION_BACKEND,
        "attention_backend_registered": True,
        "qwen3_class_supports_flash_attn_2": True,
        "qwen3_config": {
            "model_type": config.model_type,
            "hidden_size": int(config.hidden_size),
            "num_attention_heads": heads,
            "num_key_value_heads": kv_heads,
            "head_dim": head_dim,
            "max_position_embeddings": int(config.max_position_embeddings),
            "use_sliding_window": bool(config.use_sliding_window),
        },
        "frozen_training_jsonl_sha256": common.sha_file(trainer.JSONL),
        "frozen_max_sequence_length": sequence_length,
        "synthetic_q_shape": [1, sequence_length, heads, head_dim],
        "synthetic_kv_shape": [1, sequence_length, kv_heads, head_dim],
        "dtype": "torch.bfloat16",
        "causal": True,
        "dropout_p": 0.0,
        "device_name": device_name,
        "peak_allocated_mib": peak_allocated_mib,
        "allocated_after_release_bytes": after_release,
        "allocator_environment": {ALLOCATOR_ENV: os.environ[ALLOCATOR_ENV]},
        "model_weights_loaded": False,
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    common.write_new_json(paths.flash_attention_smoke, payload)
    return payload


def configure_training_paths(trainer: Any, paths: AttemptPaths) -> None:
    common.configure_training_paths(trainer, paths)


def configure_endpoint_paths(evaluator: Any, paths: AttemptPaths) -> None:
    common.configure_endpoint_paths(evaluator, paths)


def train_preflight(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
    require_allocator_environment()
    ensure_fresh_attempt(paths, allow_smokes=True)
    attempt01_sha, attempt02_sha = ensure_prior_attempts_preserved(paths.train_run.parents[1])
    initial_preflight_shas = verify_initial_preflight_preserved(paths.train_run.parents[1])
    if not paths.allocator_smoke.is_file() or common.sha_file(paths.allocator_smoke) != ATTEMPT02_ALLOCATOR_SMOKE_SHA256:
        raise RuntimeError("immutable attempt02 allocator smoke evidence is absent or changed")
    if not paths.flash_attention_smoke.is_file() or paths.flash_attention_smoke.is_symlink():
        raise RuntimeError("attempt03 synthetic FlashAttention smoke is missing or unsafe")
    smoke = json.loads(paths.flash_attention_smoke.read_text(encoding="utf-8"))
    if smoke.get("status") != "R3_SFT_ATTEMPT03_FLASH_ATTENTION2_SYNTHETIC_SMOKE_PASS":
        raise RuntimeError("attempt03 FlashAttention smoke did not pass")
    if smoke.get("frozen_training_jsonl_sha256") is None:
        raise RuntimeError("FlashAttention smoke is not bound to frozen training data")
    if smoke.get("model_weights_loaded") is not False or any(
        smoke.get(key) != 0
        for key in (
            "model_loads", "model_forward_calls", "generation_requests",
            "optimizer_updates", "critic_calls", "teacher_forwards",
            "endpoint_trajectories",
        )
    ):
        raise RuntimeError("synthetic FlashAttention smoke performed model activity")

    trainer, _ = common._load_runtime_modules(project_root)
    configure_training_paths(trainer, paths)
    if smoke.get("frozen_training_jsonl_sha256") != common.sha_file(trainer.JSONL):
        raise RuntimeError("FlashAttention smoke is bound to a different frozen training JSONL")
    frozen_rows = [
        json.loads(line)
        for line in trainer.JSONL.read_text(encoding="utf-8").splitlines()
        if line
    ]
    if smoke.get("frozen_max_sequence_length") != max(
        len(row["input_ids"]) for row in frozen_rows
    ):
        raise RuntimeError("FlashAttention smoke length differs from frozen training data")
    if "torch" in sys.modules:
        raise RuntimeError("model-free attempt03 preflight imported torch")
    with redirect_stdout(io.StringIO()):
        trainer.preflight()
    with redirect_stdout(io.StringIO()) as captured:
        trainer.launch_audit_only()
    launch_audit = json.loads(captured.getvalue())
    preflight = json.loads(paths.train_preflight.read_text(encoding="utf-8"))
    if preflight.get("status") != "R3_SFT_MODEL_FREE_PRELAUNCH_PASS":
        raise RuntimeError("pinned trainer model-free preflight did not pass")
    if preflight.get("training_config") != trainer.TRAINING_CONFIG:
        raise RuntimeError("attempt03 changed a frozen scientific training field")
    if preflight.get("optimizer_updates") != 0 or preflight.get("model_loads") != 0:
        raise RuntimeError("attempt03 preflight recorded model/training activity")

    binding = {
        "status": "R3_SFT_ATTEMPT03_FLASH_ATTENTION2_RECOVERY_READY",
        "attempt_id": ATTEMPT_ID,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "host": socket.gethostname(),
        "project_root": str(project_root),
        "execution_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=project_root, check=True,
            capture_output=True, text=True,
        ).stdout.strip(),
        "executor_sha256": common.sha_file(Path(__file__).resolve()),
        "attempt01_run_started_sha256": attempt01_sha,
        "attempt02_run_started_sha256": attempt02_sha,
        "initial_preflight_evidence_sha256": initial_preflight_shas,
        "training_manifest_sha256": common.sha_file(trainer.MANIFEST),
        "training_jsonl_sha256": common.sha_file(trainer.JSONL),
        "paired_endpoint_manifest_sha256": common.sha_file(trainer.ENDPOINT_MANIFEST),
        "model_inventory_sha256": common.sha_file(trainer.MODEL_INVENTORY),
        "model_config_sha256": common.sha_file(trainer.MODEL_DIR / "config.json"),
        "trainer_source_hashes": trainer.execution_source_hashes(),
        "training_config": trainer.TRAINING_CONFIG,
        "training_config_canonical_sha256": common.canonical_sha(trainer.TRAINING_CONFIG),
        "runtime_profile": {
            "transformers_attention_backend": ATTENTION_BACKEND,
            "allocator_environment": {ALLOCATOR_ENV: os.environ[ALLOCATOR_ENV]},
            "flash_attention_smoke_sha256": common.sha_file(paths.flash_attention_smoke),
            "attempt02_allocator_smoke_sha256": common.sha_file(paths.allocator_smoke),
            "attention_backend_injected_only_at_from_pretrained": True,
        },
        "training_preflight_sha256": common.sha_file(paths.train_preflight),
        "training_launch_audit": launch_audit,
        "training_launch_audit_canonical_sha256": common.canonical_sha(launch_audit),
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
    common.write_new_json(paths.train_binding, binding)
    if "torch" in sys.modules:
        raise RuntimeError("model-free attempt03 preflight imported torch")
    return binding


def training_launch_audit(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
    require_allocator_environment()
    trainer, _ = common._load_runtime_modules(project_root)
    configure_training_paths(trainer, paths)
    binding = json.loads(paths.train_binding.read_text(encoding="utf-8"))
    if binding.get("status") != "R3_SFT_ATTEMPT03_FLASH_ATTENTION2_RECOVERY_READY":
        raise RuntimeError("attempt03 binding is not PASS")
    if binding.get("executor_sha256") != common.sha_file(Path(__file__).resolve()):
        raise RuntimeError("attempt03 executor changed after model-free preflight")
    if binding.get("attempt01_run_started_sha256") != common.ensure_attempt01_preserved(paths.train_run.parents[1]):
        raise RuntimeError("attempt01 marker changed after attempt03 preflight")
    if binding.get("attempt02_run_started_sha256") != attempt02_marker_sha(paths.train_run.parents[1]):
        raise RuntimeError("attempt02 marker changed after attempt03 preflight")
    if binding.get("initial_preflight_evidence_sha256") != verify_initial_preflight_preserved(paths.train_run.parents[1]):
        raise RuntimeError("initial preflight evidence changed after attempt03 requalification")
    runtime_profile = binding.get("runtime_profile", {})
    if runtime_profile.get("flash_attention_smoke_sha256") != common.sha_file(paths.flash_attention_smoke):
        raise RuntimeError("attempt03 FlashAttention smoke changed after preflight")
    if runtime_profile.get("attempt02_allocator_smoke_sha256") != common.sha_file(paths.allocator_smoke):
        raise RuntimeError("attempt02 allocator smoke changed after attempt03 preflight")
    if paths.train_run.exists() or paths.endpoint_run.exists():
        raise FileExistsError("attempt03 output roots appeared before launch audit")
    with redirect_stdout(io.StringIO()) as captured:
        trainer.launch_audit_only()
    observed = json.loads(captured.getvalue())
    payload = {
        "status": "R3_SFT_ATTEMPT03_TRAINING_LAUNCH_AUDIT_PASS",
        "attempt_id": ATTEMPT_ID,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "executor_sha256": common.sha_file(Path(__file__).resolve()),
        "attempt_binding_sha256": common.sha_file(paths.train_binding),
        "training_preflight_sha256": common.sha_file(paths.train_preflight),
        "flash_attention_smoke_sha256": common.sha_file(paths.flash_attention_smoke),
        "runtime_profile": binding["runtime_profile"],
        "pinned_trainer_launch_audit": observed,
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    common.write_new_json(paths.train_launch_audit, payload)
    return payload


def verify_train_launch(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> Any:
    require_allocator_environment()
    trainer, _ = common._load_runtime_modules(project_root)
    configure_training_paths(trainer, paths)
    binding = json.loads(paths.train_binding.read_text(encoding="utf-8"))
    audit = json.loads(paths.train_launch_audit.read_text(encoding="utf-8"))
    if binding.get("status") != "R3_SFT_ATTEMPT03_FLASH_ATTENTION2_RECOVERY_READY":
        raise RuntimeError("attempt03 preflight binding is missing")
    if audit.get("status") != "R3_SFT_ATTEMPT03_TRAINING_LAUNCH_AUDIT_PASS":
        raise RuntimeError("attempt03 immediate launch audit is missing")
    if audit.get("executor_sha256") != common.sha_file(Path(__file__).resolve()):
        raise RuntimeError("attempt03 executor changed after launch audit")
    if audit.get("attempt_binding_sha256") != common.sha_file(paths.train_binding):
        raise RuntimeError("attempt03 binding changed after launch audit")
    if binding.get("training_manifest_sha256") != common.sha_file(trainer.MANIFEST):
        raise RuntimeError("frozen training manifest changed after attempt03 preflight")
    if binding.get("training_jsonl_sha256") != common.sha_file(trainer.JSONL):
        raise RuntimeError("frozen training JSONL changed after attempt03 preflight")
    prior_attempt_shas = ensure_prior_attempts_preserved(paths.train_run.parents[1])
    if binding.get("attempt01_run_started_sha256") != prior_attempt_shas[0]:
        raise RuntimeError("attempt01 marker changed after attempt03 preflight")
    if binding.get("attempt02_run_started_sha256") != prior_attempt_shas[1]:
        raise RuntimeError("attempt02 marker changed after attempt03 preflight")
    if binding.get("initial_preflight_evidence_sha256") != verify_initial_preflight_preserved(paths.train_run.parents[1]):
        raise RuntimeError("initial preflight evidence changed after attempt03 requalification")
    runtime_profile = binding.get("runtime_profile", {})
    if runtime_profile.get("transformers_attention_backend") != ATTENTION_BACKEND:
        raise RuntimeError("attempt03 attention backend binding is not FlashAttention-2")
    if runtime_profile.get("flash_attention_smoke_sha256") != common.sha_file(paths.flash_attention_smoke):
        raise RuntimeError("attempt03 synthetic FlashAttention smoke changed after preflight")
    if paths.train_run.exists() or paths.endpoint_run.exists():
        raise FileExistsError("attempt03 roots must remain absent until trainer claims them")
    return trainer


def load_model_with_flash_attention2(
    original_from_pretrained: Callable[..., Any], *args: Any, **kwargs: Any
) -> Any:
    """Inject only the registered attention backend and verify the loaded config."""
    kwargs = dict(kwargs)
    existing = kwargs.get("attn_implementation")
    if existing not in (None, ATTENTION_BACKEND):
        raise RuntimeError(f"refusing conflicting attention backend: {existing}")
    kwargs["attn_implementation"] = ATTENTION_BACKEND
    model = original_from_pretrained(*args, **kwargs)
    observed = getattr(getattr(model, "config", None), "_attn_implementation", None)
    if observed != ATTENTION_BACKEND:
        raise RuntimeError(f"loaded model attention backend mismatch: {observed}")
    return model


@contextmanager
def override_from_pretrained(model_class: Any, loader: Callable[..., Any]):
    """Install a temporary static loader and restore the original descriptor exactly."""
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


def train_run(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> None:
    trainer = verify_train_launch(paths, project_root)
    train_with_flash_attention2(trainer, paths)


def train_with_flash_attention2(trainer: Any, paths: AttemptPaths) -> None:
    """Run the pinned trainer while injecting only the frozen FA2 backend."""
    # r3_train_sft imports AutoModelForCausalLM locally inside train(), so patch
    # the shared Transformers class before that function executes its import.
    from transformers import AutoModelForCausalLM

    model_class = AutoModelForCausalLM
    original_from_pretrained = model_class.from_pretrained

    def checked_loader(*args: Any, **kwargs: Any) -> Any:
        model = load_model_with_flash_attention2(original_from_pretrained, *args, **kwargs)
        rank = int(os.environ.get("RANK", "0"))
        if not 0 <= rank < 4:
            raise RuntimeError(f"unexpected distributed rank for attempt03: {rank}")
        payload = {
            "status": "R3_SFT_ATTEMPT03_FLASH_ATTENTION2_MODEL_LOAD_PASS",
            "attempt_id": ATTEMPT_ID,
            "rank": rank,
            "world_size": 4,
            "attention_backend": getattr(model.config, "_attn_implementation", None),
            "model_type": getattr(model.config, "model_type", None),
            "model_config_sha256": common.sha_file(trainer.MODEL_DIR / "config.json"),
            "optimizer_updates": 0,
            "generation_requests": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
        }
        common.write_new_json(paths.model_load_dir / f"rank{rank}.json", payload)
        return model

    with override_from_pretrained(model_class, checked_loader):
        trainer.train()


def endpoint_preflight(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
    if os.environ.get(ALLOCATOR_ENV) or os.environ.get(OTHER_ALLOCATOR_ENV):
        raise RuntimeError("endpoint must use the same default allocator profile as BASE")
    ensure_prior_attempts_preserved(paths.train_run.parents[1])
    trainer, evaluator = common._load_runtime_modules(project_root)
    configure_training_paths(trainer, paths)
    configure_endpoint_paths(evaluator, paths)
    if not (paths.train_run / "RUN_COMPLETE.json").is_file():
        raise RuntimeError("attempt03 U15 training completion seal is missing")
    return common.endpoint_preflight(paths, project_root)


def endpoint_run(paths: AttemptPaths, project_root: Path = PROJECT_ROOT) -> None:
    if os.environ.get(ALLOCATOR_ENV) or os.environ.get(OTHER_ALLOCATOR_ENV):
        raise RuntimeError("endpoint must use the same default allocator profile as BASE")
    ensure_prior_attempts_preserved(paths.train_run.parents[1])
    common.run_endpoint(paths, project_root)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode",
        choices=("flash-attention-smoke", "train-preflight", "train-launch-audit", "train-run", "endpoint-preflight", "endpoint-run"),
    )
    args = parser.parse_args()
    paths = attempt_paths()
    if args.mode == "flash-attention-smoke":
        payload = flash_attention_smoke(paths)
    elif args.mode == "train-preflight":
        payload = train_preflight(paths)
    elif args.mode == "train-launch-audit":
        payload = training_launch_audit(paths)
    elif args.mode == "train-run":
        train_run(paths)
        return
    elif args.mode == "endpoint-preflight":
        payload = endpoint_preflight(paths)
    else:
        endpoint_run(paths)
        return
    print(json.dumps(payload, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
