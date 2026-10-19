#!/usr/bin/env python3
"""Task98 M2-prime GRPO production stage copied from the proven Task86 path.

The normal ``prepare`` and ``preflight`` modes are model-free. ``execute`` is
fail-closed and requires an externally issued, plan-bound authorization before
it creates a claim or calls Popen. No authorization is included in this
package. Do not use execute until the Supervisor has reviewed this candidate,
the server-side worker/Ray import contract, and separately issued authority.

The worker mode is the only mode that imports Ray and the frozen trainer. It
passes the exact same allowlisted PATH/PYTHONPATH/runtime variables from the
immutable plan to the driver and Ray workers, and wraps ray.init to bind those
values plus the verified short IPC path. It never invokes a shell.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import os
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Mapping

import task98_grpo_preflight as pf

if os.environ.get("TASK98_ATTEMPT_ID"):
    pf.configure_attempt_root(pf.ATTEMPTS_ROOT / os.environ["TASK98_ATTEMPT_ID"])


SCHEMA = "task98-expanded-sft-m2prime-grpo-raychildfix-execution-plan-v1"
AUTH_STATUS = "TASK98_PROD_TRAIN_CHAIN_CLAIM_CONSUMED_ISSUE_17"
TERMIGEN_CLASS = "n20_termigen_adapter:N20TermiGenSkyRLEnv"
TERMIGEN_ENV_ID = "termigen_formal_v23_h8_screen"
PRODUCTION_PACKAGE_ROOT = pf.BUNDLE_ROOT
PRODUCTION_OPERATION_ROOT = pf.PRODUCTION_OPERATION_ROOT
CLAIM_NAME = "TASK98_GRPO_STAGE_CLAIM.json"
TEMPLATE_FIX_PATH = Path(__file__).resolve().with_name("task98_template_override.py")
RAY_CHILD_TEMPLATE_HOOK_PATH = Path(__file__).resolve().with_name("task98_ray_child_template_hook.py")
CONTROLLED_ENV_KEYS = (
    "TASK98_ATTEMPT_ID",
    "PATH",
    "HOME",
    "PYTHONPATH",
    "PYTHONUNBUFFERED",
    "PYTHONNOUSERSITE",
    "PYTHONDONTWRITEBYTECODE",
    "PYTORCH_CUDA_ALLOC_CONF",
    "TRANSFORMERS_OFFLINE",
    "HF_HUB_OFFLINE",
    "TMPDIR",
    "TEMP",
    "TMP",
    "XDG_CACHE_HOME",
    "HF_HOME",
    "HF_HUB_CACHE",
    "TRANSFORMERS_CACHE",
    "CUDA_CACHE_PATH",
    "TORCH_EXTENSIONS_DIR",
    "TRITON_CACHE_DIR",
    "VLLM_CACHE_ROOT",
    "VLLM_USE_V1",
    "VLLM_ENABLE_V1_MULTIPROCESSING",
    "VLLM_ALLOW_INSECURE_SERIALIZATION",
    "VLLM_USE_RAY_SPMD_WORKER",
    "VLLM_USE_RAY_COMPILED_DAG",
    "VLLM_RAY_PER_WORKER_GPUS",
    "RAY_TMPDIR",
    "VLLM_RPC_BASE_PATH",
    "TASK83_PLAN_SHA256",
    "TASK83_TRAINER_SHA256",
    "TASK83_TERMIGEN_ENV_CLASS",
    "TASK83_SKYRL_SOURCE_ROOT",
    "TASK83_SKYRL_WORKER_SHA256",
    "TASK83_SKYRL_PPO_UTILS_SHA256",
    "TASK83_SOURCE_ATTESTATION_DIR",
    "TASK98_RAY_CHILD_TEMPLATE_HOOK_PATH",
    "TASK98_RAY_CHILD_TEMPLATE_HOOK_SHA256",
    "TASK98_RAY_CHILD_TEMPLATE_OVERRIDE_PATH",
    "TASK98_RAY_CHILD_TEMPLATE_OVERRIDE_SHA256",
    "TASK98_RAY_CHILD_PLAN_PATH",
    "TASK98_RAY_CHILD_PLAN_SHA256",
    "TASK98_RAY_CHILD_PREFLIGHT_PATH",
    "TASK98_RAY_CHILD_PREFLIGHT_SHA256",
    "TASK98_RAY_CHILD_MODEL_ROOT",
    "TASK98_RAY_CHILD_BASELINE_MODEL_ROOT",
    "TASK98_RAY_CHILD_M2_TREE_SHA256",
    "TASK98_RAY_CHILD_M2_CONFIG_SHA256",
    "TASK98_RAY_CHILD_M2_TREE_BYTES",
    "TASK98_RAY_CHILD_SKYRL_ROOT",
    "TASK98_RAY_CHILD_UTILS_SHA256",
    "TASK98_RAY_CHILD_GENERATOR_SHA256",
    "TASK98_RAY_CHILD_TRAINER_PATH",
    "TASK98_RAY_CHILD_TRAINER_SHA256",
)
HOST_OPTIONAL_ENV_KEYS = (
    "CUDA_VISIBLE_DEVICES",
    "LD_LIBRARY_PATH",
    "SKYRL_LD_LIBRARY_PATH_EXPORT",
    "APPTAINER_BIND",
    "APPTAINER_BINDPATH",
    "APPTAINER_HOME",
    "APPTAINER_WORKDIR",
    "APPTAINER_CONFIGDIR",
    "APPTAINER_CACHEDIR",
    "APPTAINER_TMPDIR",
    "APPTAINER_LIBRARY_PATH",
)
STALE_RAY_ENV_KEYS = ("RAY_ADDRESS", "RAY_REDIS_ADDRESS", "RAY_JOB_ID")
VLLM_RUNTIME_DEFAULTS = {
    "VLLM_USE_V1": "1",
    "VLLM_ENABLE_V1_MULTIPROCESSING": "0",
    "VLLM_ALLOW_INSECURE_SERIALIZATION": "1",
    "VLLM_USE_RAY_SPMD_WORKER": "1",
    "VLLM_USE_RAY_COMPILED_DAG": "0",
    "VLLM_RAY_PER_WORKER_GPUS": "1",
}


class RunnerError(RuntimeError):
    pass


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def stable_host_path(original: str | None) -> str:
    """Keep the audited host PATH but always resolve system tools first."""
    items: list[str] = []
    for entry in ("/usr/bin", "/bin", *(original or "").split(os.pathsep)):
        if entry and entry not in items:
            items.append(entry)
    return os.pathsep.join(items)


def validate_private_directory(path: Path, *, expected_parent: Path | None = None) -> dict[str, Any]:
    if path.is_symlink() or not path.is_absolute() or not path.is_dir():
        raise RunnerError(f"expected an absolute, real directory: {path}")
    resolved = path.resolve(strict=True)
    st = path.stat(follow_symlinks=False)
    mode = stat.S_IMODE(st.st_mode)
    if st.st_uid != os.getuid() or mode != 0o700:
        raise RunnerError(f"directory must be owned by current uid and mode 0700: {path} uid={st.st_uid} mode={mode:04o}")
    if expected_parent is not None and resolved.parent != expected_parent.resolve(strict=True):
        raise RunnerError(f"directory must be a direct child of {expected_parent}: {path}")
    return {"path": str(resolved), "uid": st.st_uid, "mode": f"{mode:04o}"}


def validate_short_ipc_parent(parent: Path) -> dict[str, Any]:
    audit = validate_private_directory(parent)
    max_session = "session_9999-12-31_23-59-59_999999_9999999999"
    max_uuid = "f" * 36
    ray_socket = parent / "ray" / max_session / "sockets" / "plasma_store"
    vllm_ipc = f"ipc://{parent}/{max_uuid}"
    ray_bytes = len(os.fsencode(str(ray_socket)))
    vllm_bytes = len(os.fsencode(vllm_ipc))
    if max(ray_bytes, vllm_bytes) > 100:
        raise RunnerError(f"Ray/vLLM IPC path exceeds 100-byte budget: ray={ray_bytes} vllm={vllm_bytes}")
    return {
        **audit,
        "ray_temp_dir": str(parent / "ray"),
        "ray_socket_worst_case": str(ray_socket),
        "ray_socket_worst_case_bytes": ray_bytes,
        "vllm_ipc_worst_case": vllm_ipc,
        "vllm_ipc_worst_case_bytes": vllm_bytes,
        "max_socket_path_bytes": 100,
    }


def create_short_ipc_parent(base: Path) -> Path:
    """Create a unique owned 0700 IPC parent; caller must budget this before use."""
    if base.is_symlink() or not base.is_dir():
        raise RunnerError(f"IPC base must be an existing real directory: {base}")
    st = base.stat(follow_symlinks=False)
    if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) & 0o022:
        raise RunnerError(f"IPC base has unsafe owner/mode: {base}")
    # Validate the maximum name before creating anything.
    projected = base.resolve(strict=True) / ("t80_" + "x" * 8)
    if len(os.fsencode(str(projected / "ray" / "session_9999-12-31_23-59-59_999999_9999999999" / "sockets" / "plasma_store"))) > 100:
        raise RunnerError("short IPC parent cannot satisfy pinned socket path budget")
    raw = Path(tempfile.mkdtemp(prefix="t80_", dir=str(base)))
    os.chmod(raw, 0o700)
    validate_short_ipc_parent(raw)
    return raw


def validate_short_multiprocessing_parent(parent: Path) -> dict[str, Any]:
    audit = validate_private_directory(parent)
    # Conservative representative AF_UNIX path used by Python's multiprocessing
    # temp/socket helpers. Keep this separate from the Ray/vLLM IPC parent.
    worst_case_socket = parent / "pymp-0123456789abcdef" / "listener-0123456789abcdef0123456789abcdef"
    path_bytes = len(os.fsencode(str(worst_case_socket)))
    if path_bytes > 100:
        raise RunnerError(f"multiprocessing socket path exceeds the 100-byte budget: {path_bytes}")
    return {
        **audit,
        "tmpdir": str(parent),
        "representative_socket_path": str(worst_case_socket),
        "representative_socket_path_bytes": path_bytes,
        "max_socket_path_bytes": 100,
    }


def create_short_multiprocessing_parent(base: Path) -> Path:
    """Create an isolated short TMPDIR before the training interpreter starts."""
    if base.is_symlink() or not base.is_dir():
        raise RunnerError(f"multiprocessing temp base must be an existing real directory: {base}")
    st = base.stat(follow_symlinks=False)
    if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) & 0o022:
        raise RunnerError(f"multiprocessing temp base has unsafe owner/mode: {base}")
    projected = base.resolve(strict=True) / ("mp83_" + "x" * 8)
    validate_short_multiprocessing_parent_after_creation(projected)
    raw = Path(tempfile.mkdtemp(prefix="mp83_", dir=str(base)))
    os.chmod(raw, 0o700)
    validate_short_multiprocessing_parent(raw)
    return raw


def create_operation_root(base: Path, name: str) -> Path:
    """Create fresh private host HOME/cache storage, separate from training outputs."""
    if base.is_symlink() or not base.is_dir():
        raise RunnerError(f"operation base must be an existing real directory: {base}")
    base = base.resolve(strict=True)
    base_stat = base.stat(follow_symlinks=False)
    if base_stat.st_uid != os.getuid() or stat.S_IMODE(base_stat.st_mode) & 0o022:
        raise RunnerError(f"operation base has unsafe owner/mode: {base}")
    if Path(name).name != name or not name:
        raise RunnerError("operation-root name must be a single path component")
    root = base / name
    if root.exists() or root.is_symlink():
        raise RunnerError(f"refusing to reuse operation root: {root}")
    root.mkdir(mode=0o700, parents=False, exist_ok=False)
    os.chmod(root, 0o700)
    for relative in (
        "home",
        "cache",
        "cache/cuda",
        "cache/huggingface",
        "cache/huggingface/hub",
        "cache/huggingface/transformers",
        "cache/torch_extensions",
        "cache/triton",
        "cache/vllm",
    ):
        path = root / relative
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(path, 0o700)
    _fsync_dir(root)
    validate_operation_root(root, expected_parent=base)
    return root


def validate_operation_root(root: Path, *, expected_parent: Path) -> dict[str, Any]:
    audit = validate_private_directory(root, expected_parent=expected_parent)
    required = (
        "home",
        "cache",
        "cache/cuda",
        "cache/huggingface",
        "cache/huggingface/hub",
        "cache/huggingface/transformers",
        "cache/torch_extensions",
        "cache/triton",
        "cache/vllm",
    )
    children = {}
    for relative in required:
        child = root / relative
        children[relative] = validate_private_directory(child)["mode"]
    return {**audit, "required_directories": children}


def validate_short_multiprocessing_parent_after_creation(parent: Path) -> dict[str, Any]:
    """Validate a prospective name without requiring that it exists yet."""
    worst_case_socket = parent / "pymp-0123456789abcdef" / "listener-0123456789abcdef0123456789abcdef"
    path_bytes = len(os.fsencode(str(worst_case_socket)))
    if path_bytes > 100:
        raise RunnerError(f"prospective multiprocessing socket path exceeds 100 bytes: {path_bytes}")
    return {"path": str(parent), "representative_socket_path_bytes": path_bytes, "max_socket_path_bytes": 100}


def snapshot_host_environment(host_environment: Mapping[str, str]) -> dict[str, Any]:
    """Capture only explicit host/runtime bindings; never copy the whole env."""
    observed_apptainer = sorted(
        key for key in host_environment
        if key.startswith("APPTAINER_") and not key.startswith("APPTAINERENV_")
    )
    allowed_apptainer = {key for key in HOST_OPTIONAL_ENV_KEYS if key.startswith("APPTAINER_")}
    unknown_apptainer = sorted(set(observed_apptainer) - allowed_apptainer)
    if unknown_apptainer:
        raise RunnerError(f"unreviewed host Apptainer environment keys: {unknown_apptainer}")
    captured = {
        key: str(host_environment[key])
        for key in HOST_OPTIONAL_ENV_KEYS
        if key in host_environment
    }
    if "CUDA_VISIBLE_DEVICES" in captured and not captured["CUDA_VISIBLE_DEVICES"].strip():
        raise RunnerError("empty CUDA_VISIBLE_DEVICES would hide all GPUs in a production worker")
    return {
        "host_path": str(host_environment.get("PATH", "")),
        "captured_values": captured,
        "observed_apptainer_host_keys": observed_apptainer,
        "excluded_apptainerenv_names": sorted(key for key in host_environment if key.startswith("APPTAINERENV_")),
        "excluded_stale_ray_names": sorted(key for key in STALE_RAY_ENV_KEYS if key in host_environment),
    }


def build_controlled_environment(
    *,
    operation_root: Path,
    run_root: Path,
    ipc_parent: Path,
    mp_parent: Path,
    source_bindings: Mapping[str, Any],
    host_snapshot: Mapping[str, Any],
    host_path: str | None,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Rebuild Task80-style runtime env from a narrow, hash-bound allowlist."""
    ipc_audit = validate_short_ipc_parent(ipc_parent)
    mp_audit = validate_short_multiprocessing_parent(mp_parent)
    operation_audit = validate_operation_root(operation_root, expected_parent=operation_root.parent)
    captured = dict(host_snapshot.get("captured_values", {}))
    if str(host_path or "") != str(host_snapshot.get("host_path", "")):
        raise RunnerError("host PATH argument differs from the sealed host environment snapshot")
    if set(captured) - set(HOST_OPTIONAL_ENV_KEYS):
        raise RunnerError("host environment snapshot contains a key outside the explicit allowlist")
    if any(key.startswith("APPTAINERENV_") for key in captured):
        raise RunnerError("APPTAINERENV_* must never enter the worker environment")

    # Append this Task98-only helper root; preserve the frozen Task83 import
    # precedence while making the child wrapper/helper importable to Ray.
    py_roots = [*(str(path) for path in pf.PYTHONPATH_ENV_ROOTS), str(Path(__file__).resolve().parent)]
    py_path = os.pathsep.join(dict.fromkeys(py_roots))
    selected_hashes = source_bindings["skyrl_import_selected_file_hashes"]
    env = {
        "TASK98_ATTEMPT_ID": str(pf.ATTEMPT_ROOT.name),
        "PATH": stable_host_path(host_path),
        "HOME": str(operation_root / "home"),
        "PYTHONPATH": py_path,
        "PYTHONUNBUFFERED": "1",
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_HUB_OFFLINE": "1",
        # Python multiprocessing gets its own short root before the child
        # interpreter starts. Ray/vLLM keep their separate short IPC root.
        "TMPDIR": str(mp_parent),
        "TEMP": str(mp_parent),
        "TMP": str(mp_parent),
        "XDG_CACHE_HOME": str(operation_root / "cache"),
        "HF_HOME": str(operation_root / "cache" / "huggingface"),
        "HF_HUB_CACHE": str(operation_root / "cache" / "huggingface" / "hub"),
        "TRANSFORMERS_CACHE": str(operation_root / "cache" / "huggingface" / "transformers"),
        "CUDA_CACHE_PATH": str(operation_root / "cache" / "cuda"),
        "TORCH_EXTENSIONS_DIR": str(operation_root / "cache" / "torch_extensions"),
        "TRITON_CACHE_DIR": str(operation_root / "cache" / "triton"),
        "VLLM_CACHE_ROOT": str(operation_root / "cache" / "vllm"),
        **VLLM_RUNTIME_DEFAULTS,
        "RAY_TMPDIR": str(ipc_parent),
        "VLLM_RPC_BASE_PATH": str(ipc_parent),
        "TASK83_PLAN_SHA256": "<derived-from-sealed-plan>",
        "TASK83_TRAINER_SHA256": str(source_bindings["n20_trainer_sha256"]),
        "TASK83_TERMIGEN_ENV_CLASS": TERMIGEN_CLASS,
        "TASK83_SKYRL_SOURCE_ROOT": str(pf.ROW_ALIGNMENT_SKYRL_ROOT.resolve(strict=True)),
        "TASK83_SKYRL_WORKER_SHA256": str(selected_hashes["skyrl_train/workers/worker.py"]),
        "TASK83_SKYRL_PPO_UTILS_SHA256": str(selected_hashes["skyrl_train/utils/ppo_utils.py"]),
        "TASK83_SOURCE_ATTESTATION_DIR": str(run_root / "metrics" / "source_imports"),
        "TASK98_RAY_CHILD_TEMPLATE_HOOK_PATH": str(RAY_CHILD_TEMPLATE_HOOK_PATH.resolve(strict=True)),
        "TASK98_RAY_CHILD_TEMPLATE_HOOK_SHA256": sha256_file(RAY_CHILD_TEMPLATE_HOOK_PATH),
        "TASK98_RAY_CHILD_TEMPLATE_OVERRIDE_PATH": str(TEMPLATE_FIX_PATH.resolve(strict=True)),
        "TASK98_RAY_CHILD_TEMPLATE_OVERRIDE_SHA256": sha256_file(TEMPLATE_FIX_PATH),
        "TASK98_RAY_CHILD_PREFLIGHT_PATH": str(Path(pf.__file__).resolve(strict=True)),
        "TASK98_RAY_CHILD_PREFLIGHT_SHA256": sha256_file(Path(pf.__file__).resolve(strict=True)),
        "TASK98_RAY_CHILD_PLAN_PATH": str((pf.BUNDLE_ROOT / "execution_plan.json").resolve(strict=False)),
        "TASK98_RAY_CHILD_PLAN_SHA256": "<derived-from-sealed-plan>",
        "TASK98_RAY_CHILD_MODEL_ROOT": str(pf.MODEL_ROOT.resolve(strict=True)),
        "TASK98_RAY_CHILD_BASELINE_MODEL_ROOT": str(pf.M0_ROOT.resolve(strict=True)),
        "TASK98_RAY_CHILD_M2_TREE_SHA256": str(pf.M2_TREE_SHA256),
        "TASK98_RAY_CHILD_M2_CONFIG_SHA256": str(pf.M2_CONFIG_SHA256),
        "TASK98_RAY_CHILD_M2_TREE_BYTES": str(pf.M2_TREE_BYTES),
        "TASK98_RAY_CHILD_SKYRL_ROOT": str(pf.ROW_ALIGNMENT_SKYRL_ROOT.resolve(strict=True)),
        "TASK98_RAY_CHILD_UTILS_SHA256": str(
            selected_hashes["skyrl_train/generators/utils.py"]
        ),
        "TASK98_RAY_CHILD_GENERATOR_SHA256": str(
            selected_hashes["skyrl_train/generators/skyrl_gym_generator.py"]
        ),
        "TASK98_RAY_CHILD_TRAINER_PATH": str(pf.N20_TRAINER.resolve(strict=True)),
        "TASK98_RAY_CHILD_TRAINER_SHA256": str(source_bindings["n20_trainer_sha256"]),
    }
    # Preserve only explicitly reviewed host loader/GPU/Apptainer operation
    # bindings. Apptainer container HOME/workdir/binds remain governed by the
    # frozen `--cleanenv --containall` launch and explicit bind list.
    for key, value in captured.items():
        env[key] = value
    if any(key.startswith("APPTAINERENV_") for key in env):
        raise RunnerError("APPTAINERENV_* leakage detected in controlled environment")
    if set(CONTROLLED_ENV_KEYS) - set(env):
        raise RunnerError("a required controlled runtime environment field is missing")
    audit = {
        "operation_root": operation_audit,
        "mp_parent": mp_audit,
        "ray_vllm_parent": ipc_audit,
        "host_environment_snapshot_sha256": sha256_bytes(canonical_json_bytes(dict(host_snapshot))),
        "host_optional_keys_present": sorted(captured),
        "container_environment_policy": {
            "apptainer_cleanenv_containall_unchanged": True,
            "explicit_container_home_workdir_binds_changed": False,
            "apptainerenv_forwarding": "forbidden",
        },
        "environment_key_names": sorted(env),
        "environment_key_count": len(env),
    }
    return env, audit


def _source_bindings(preflight: Mapping[str, Any]) -> dict[str, Any]:
    src = preflight["source_environment"]
    m2 = preflight["m2prime_initialization"]
    receipt = m2["receipt"]
    attempt_root = Path(pf.ATTEMPT_ROOT)
    sft_receipt_path = attempt_root / "sft/TASK98_SFT_RECEIPT.json"
    sft_log_path = attempt_root / "sft/logs/sft_torchrun.log"
    claim_path = attempt_root / "TASK98_PROD_TRAIN_CLAIM.json"
    merge_receipt_path = attempt_root / "TASK98_M2_PRIME_MERGE_RECEIPT.json"
    m2_provenance_path = attempt_root / "TASK98_M2_PRIME_PROVENANCE_RECEIPT.json"
    evaluator_reference = Path(__file__).resolve().with_name("task98_m3_eval_reference.py")
    evaluator_reference_sha = sha256_file(evaluator_reference)
    if evaluator_reference_sha != "3bf806123707dfa024b0fca030186ddcec835bf5b1d0f0437ee0ebeb2048125a":
        raise RunnerError("frozen successful Task86 M3 evaluator reference bytes changed")
    if m2_provenance_path.is_symlink() or not m2_provenance_path.is_file():
        raise RunnerError("Task98 M2-prime provenance receipt is absent or indirect")
    m2_provenance = json.loads(m2_provenance_path.read_text(encoding="utf-8"))
    if (m2_provenance.get("status") != "TASK98_M2_PRIME_PROVENANCE_VERIFIED"
            or m2_provenance.get("m2prime_model_root") != str(pf.MODEL_ROOT.resolve(strict=True))
            or m2_provenance.get("m2prime_tree_sha256") != m2["model_tree_sha256"]
            or m2_provenance.get("m2prime_config_sha256") != sha256_file(pf.MODEL_ROOT / "config.json")):
        raise RunnerError("Task98 M2-prime provenance does not bind the live merged model")
    frozen_hashes = dict(preflight["frozen_inputs"]["hashes"])
    return {
        "task98_source_commit_sha": preflight["task98_source_commit_sha"],
        "task98_attempt_id": pf.ATTEMPT_ROOT.name,
        "task98_science_config_sha256": frozen_hashes["task98_science_config"],
        "task98_grpo_base_config_sha256": frozen_hashes["task98_grpo_base_config"],
        "task86_evaluator_reference_sha256": evaluator_reference_sha,
        "n20_trainer_sha256": src["n20_trainer_sha256"],
        "n20_trainer_path": str(pf.N20_TRAINER.resolve(strict=True)),
        "n20_termigen_adapter_sha256": src["n20_adapter_sha256"],
        "skyrl_commit": src["skyrl_commit"],
        "skyrl_overlay_patch_sha256": src["skyrl_overlay_patch_sha256"],
        "skyrl_runtime_overlay_file_hashes": src["skyrl_runtime_overlay_file_hashes"],
        "skyrl_import_selected_file_hashes": src["skyrl_import_selected_file_hashes"],
        "source_tree_sha256": src["source_tree_sha256"],
        "python_executable_sha256": src["python_environment"]["executable_sha256"],
        "python_distribution_fingerprint_sha256": src["python_environment"]["distribution_fingerprint_sha256"],
        "task98_preflight_helper_sha256": sha256_file(Path(pf.__file__).resolve()),
        "task98_sft_executor_sha256": sha256_file(Path(__file__).resolve().with_name("task98_sft_executor.py")),
        "task98_merge_executor_sha256": sha256_file(Path(__file__).resolve().with_name("task98_merge_executor.py")),
        "sft_model_tree_sha256": m2["model_tree_sha256"],
        "m2prime_model_tree_sha256": m2["model_tree_sha256"],
        "m2prime_tree_bytes": m2["model_tree_bytes"],
        "m2_config_json_sha256": sha256_file(pf.MODEL_ROOT / "config.json"),
        "task98_template_fix_path": str(TEMPLATE_FIX_PATH.resolve(strict=True)),
        "task98_template_fix_sha256": sha256_file(TEMPLATE_FIX_PATH),
        "task98_ray_child_template_hook_path": str(RAY_CHILD_TEMPLATE_HOOK_PATH.resolve(strict=True)),
        "task98_ray_child_template_hook_sha256": sha256_file(RAY_CHILD_TEMPLATE_HOOK_PATH),
        "task98_real_ray_child_probe_sha256": sha256_file(Path(__file__).resolve().with_name("task98_real_ray_child_probe.py")),
        "sft_adapter_inventory_sha256": receipt["adapter_tree_sha256"],
        "sft_manifest_sha256": preflight["frozen_inputs"]["hashes"]["task97_manifest"],
        "sft_training_claim_sha256": sha256_file(claim_path),
        "sft_receipt_sha256": sha256_file(sft_receipt_path),
        "sft_training_log_sha256": sha256_file(sft_log_path),
        "sft_merge_receipt_sha256": sha256_file(merge_receipt_path),
        "task98_attempt_id": pf.ATTEMPT_ROOT.name,
        "task98_master_claim_path": str(claim_path.resolve(strict=True)),
        "task98_master_claim_sha256": sha256_file(claim_path),
        "frozen_input_hashes": frozen_hashes,
        "task98_schedule_canonical_sha256": preflight["frozen_inputs"]["canonical_sha256"],
        "task98_m2prime_merge_receipt_sha256": sha256_file(merge_receipt_path),
        "task98_m2prime_provenance_receipt_path": str(m2_provenance_path.resolve(strict=True)),
        "task98_m2prime_provenance_receipt_file_sha256": sha256_file(m2_provenance_path),
        "task98_m2prime_provenance_receipt_canonical_sha256": sha256_bytes(
            canonical_json_bytes(m2_provenance)),
        "task98_sft_config_sha256": m2_provenance["task98_sft_config_sha256"],
        "m2prime_model_root": m2_provenance["m2prime_model_root"],
        "m2prime_model_tree_sha256": m2_provenance["m2prime_tree_sha256"],
        "m2prime_model_config_sha256": m2_provenance["m2prime_config_sha256"],
    }


def build_grpo_initializer_binding(source_bindings: Mapping[str, Any]) -> dict[str, Any]:
    """Bind the GRPO plan to the verified M2-prime provenance receipt."""
    required = (
        "task98_m2prime_provenance_receipt_canonical_sha256",
        "task98_sft_config_sha256", "m2prime_model_root",
        "m2prime_model_tree_sha256", "m2prime_model_config_sha256",
    )
    missing = [key for key in required if not source_bindings.get(key)]
    if missing:
        raise RunnerError(f"Task98 GRPO initializer provenance is incomplete: {missing}")
    return {
        "model_role": "TASK98_M2_PRIME",
        "model_root": source_bindings["m2prime_model_root"],
        "model_tree_sha256": source_bindings["m2prime_model_tree_sha256"],
        "model_config_sha256": source_bindings["m2prime_model_config_sha256"],
        "m2prime_receipt_sha256": source_bindings[
            "task98_m2prime_provenance_receipt_canonical_sha256"],
        "task98_sft_config_sha256": source_bindings["task98_sft_config_sha256"],
    }


def _load_template_fix_module():
    if not TEMPLATE_FIX_PATH.is_file() or TEMPLATE_FIX_PATH.is_symlink():
        raise RunnerError(f"Task98 template fix must be a regular file: {TEMPLATE_FIX_PATH}")
    spec = importlib.util.spec_from_file_location("task98_m2prime_qwen3_template_override", TEMPLATE_FIX_PATH)
    if spec is None or spec.loader is None:
        raise RunnerError("cannot load Task98 Qwen3 template override helper")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _first_module_match(module_file: str, import_roots: list[Path]) -> Path | None:
    return next((root / module_file for root in import_roots if (root / module_file).is_file()), None)


def _read_frozen_train_rows(dataset_path: Path) -> tuple[list[dict[str, Any]], str]:
    dataset_path = dataset_path.resolve(strict=True)
    digest = sha256_file(dataset_path)
    schedule_manifest = json.loads(pf.SCHEDULE_MANIFEST.read_text(encoding="utf-8"))
    expected_digest = schedule_manifest.get("derived_parquet_sha256")
    if digest != expected_digest:
        raise RunnerError(f"frozen N20 training parquet SHA mismatch: {digest}")
    try:
        import pyarrow.parquet as pq
    except Exception as exc:
        raise RunnerError(f"pinned Python cannot read frozen training parquet: {type(exc).__name__}: {exc}") from exc
    try:
        rows = pq.read_table(dataset_path, columns=["prompt", "env_class", "reward_spec", "extra_info"]).to_pylist()
    except Exception as exc:
        raise RunnerError(f"cannot read frozen N20 env/task fields: {type(exc).__name__}: {exc}") from exc
    return rows, digest


def _validate_frozen_train_rows(
    rows: list[dict[str, Any]], expected_task_ids: list[str]
) -> dict[str, Any]:
    schedule_manifest = json.loads(pf.SCHEDULE_MANIFEST.read_text(encoding="utf-8"))
    entries = schedule_manifest.get("entries")
    if not isinstance(entries, list) or len(entries) != 20:
        raise RunnerError("Task86 schedule manifest must contain exactly 20 entries")
    claimed_schedule_sha = schedule_manifest.get("canonical_sha256")
    schedule_body = {key: value for key, value in schedule_manifest.items() if key != "canonical_sha256"}
    observed_schedule_sha = sha256_bytes(canonical_json_bytes(schedule_body))
    if claimed_schedule_sha != observed_schedule_sha:
        raise RunnerError("Task86 schedule manifest canonical SHA mismatch")
    if len(rows) != 20:
        raise RunnerError(f"Task86 scheduled parquet must contain exactly 20 prompt rows; observed {len(rows)}")
    if len(expected_task_ids) != 20 or len(set(expected_task_ids)) != 10:
        raise RunnerError("Task86 execution binding must contain the frozen 20-row schedule over 10 unique IDs")
    env_ids = [row.get("env_class") for row in rows]
    if any(env_id != TERMIGEN_ENV_ID for env_id in env_ids):
        raise RunnerError(f"frozen parquet env_class values differ from {TERMIGEN_ENV_ID}: {env_ids}")
    task_ids: list[str] = []
    for row in rows:
        extra_info = row.get("extra_info")
        task_id = extra_info.get("task_id") if isinstance(extra_info, Mapping) else None
        if not isinstance(task_id, str) or not task_id:
            raise RunnerError("frozen parquet extra_info.task_id is missing or invalid")
        task_ids.append(task_id)
    if task_ids != expected_task_ids:
        raise RunnerError("Task86 parquet task IDs/order differ from the frozen schedule")
    if task_ids != [row["task_id"] for row in entries]:
        raise RunnerError("Task86 parquet does not match the sealed schedule manifest entries")
    for update in range(1, 6):
        group = [task_ids[index] for index in range((update - 1) * 4, update * 4)]
        if len(set(group)) != 4:
            raise RunnerError(f"Task86 update {update} does not contain four distinct tasks")
        expected_group = [
            schedule_manifest["task86_train_task_ids_in_frozen_order"][(2 * (update - 1) + j) % 10]
            for j in range(4)
        ]
        if group != expected_group:
            raise RunnerError(f"Task86 update {update} differs from frozen reward-independent task order")
    counts = {task_id: task_ids.count(task_id) for task_id in schedule_manifest["task86_train_task_ids_in_frozen_order"]}
    if len(counts) != 10 or any(count != 2 for count in counts.values()):
        raise RunnerError("Task86 schedule does not use each of ten train tasks exactly twice")
    for index, (row, entry) in enumerate(zip(rows, entries)):
        extra = row.get("extra_info") or {}
        if (
            extra.get("schedule_update") != entry.get("update")
            or extra.get("pilot_schedule_row") != index
            or row.get("env_class") != TERMIGEN_ENV_ID
        ):
            raise RunnerError(f"Task86 parquet row metadata differs from the schedule manifest at row {index}")
        if pf._task98_input_sha256(row) != entry.get("task_input_sha256"):
            raise RunnerError(f"Task86 prompt/environment input hash differs at row {index}")
        if str(extra.get("sif_path", "")) != entry.get("sif_path") or str(extra.get("sif_sha256", "")) != entry.get("sif_sha256"):
            raise RunnerError(f"Task86 SIF binding differs from the schedule manifest at row {index}")
    return {
        "row_count": len(rows),
        "task_id_count": len(set(task_ids)),
        "ordered_task_ids_sha256": sha256_bytes(canonical_json_bytes(task_ids)),
        "env_class_field_path": "parquet.env_class",
        "task_id_field_path": "parquet.extra_info.task_id",
        "env_class_values": sorted(set(env_ids)),
        "schedule_manifest_canonical_sha256": claimed_schedule_sha,
        "schedule_task_counts": counts,
    }


def _assigned_string(tree: Any, name: str) -> str:
    import ast

    values: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            if any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
                values.append(node.value.value)
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == name
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            values.append(node.value.value)
    if len(values) != 1:
        raise RunnerError(f"frozen trainer must assign one literal string to {name}; observed {values}")
    return values[0]


def _validate_trainer_registration(trainer_path: Path) -> dict[str, str]:
    import ast

    trainer_path = trainer_path.resolve(strict=True)
    source = trainer_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(trainer_path))
    env_id = _assigned_string(tree, "env_id")
    entry_point = _assigned_string(tree, "env_entry")
    register_calls = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id != "register":
            continue
        keywords = {item.arg: item.value for item in node.keywords if item.arg is not None}
        if (
            isinstance(keywords.get("id"), ast.Name)
            and keywords["id"].id == "env_id"
            and isinstance(keywords.get("entry_point"), ast.Name)
            and keywords["entry_point"].id == "env_entry"
        ):
            register_calls.append(node)
    if env_id != TERMIGEN_ENV_ID or entry_point != TERMIGEN_CLASS or len(register_calls) != 1:
        raise RunnerError(
            "frozen trainer TermiGen registration differs from the expected literal env_id/entry_point contract"
        )
    return {
        "trainer_path": str(trainer_path),
        "trainer_sha256": sha256_file(trainer_path),
        "registered_env_id": env_id,
        "registered_entry_point": entry_point,
        "register_call_count": str(len(register_calls)),
    }


def _assert_termigen_binding(
    config: dict[str, Any],
    adapter_path: Path,
    parent_import_roots: list[Path],
    worker_import_roots: list[Path],
    *,
    frozen_task_ids: list[str],
    dataset_path: Path | None = None,
    trainer_path: Path | None = None,
) -> dict[str, Any]:
    import ast

    dataset_path = dataset_path or pf.TRAIN_PARQUET
    trainer_path = trainer_path or pf.N20_TRAINER
    rows, dataset_sha256 = _read_frozen_train_rows(dataset_path)
    dataset_binding = _validate_frozen_train_rows(rows, frozen_task_ids)
    dataset_source = pf.ROW_ALIGNMENT_SKYRL_ROOT / "skyrl_train/dataset/dataset.py"
    if not dataset_source.is_file():
        raise RunnerError(f"pinned PromptDataset source is missing: {dataset_source}")
    trainer_binding = _validate_trainer_registration(trainer_path)
    # Do not import/execute the adapter; AST validates the named class without model/runtime imports.
    tree = ast.parse(adapter_path.read_text(encoding="utf-8"))
    classes = [node.name for node in tree.body if isinstance(node, ast.ClassDef)]
    if "N20TermiGenSkyRLEnv" not in classes:
        raise RunnerError("frozen Task83 TermiGen adapter class is missing at module scope")
    module_name = TERMIGEN_CLASS.split(":", 1)[0]
    module_file = module_name.rsplit(".", 1)[-1] + ".py"
    expected_adapter = adapter_path.resolve(strict=True)
    parent_match = _first_module_match(module_file, parent_import_roots)
    worker_match = _first_module_match(module_file, worker_import_roots)
    if parent_match is None or parent_match.resolve(strict=True) != expected_adapter:
        raise RunnerError(
            f"parent TermiGen import would resolve to {parent_match}, expected {expected_adapter}"
        )
    if worker_match is None or worker_match.resolve(strict=True) != expected_adapter:
        raise RunnerError(
            f"Ray worker TermiGen import would resolve to {worker_match}, expected {expected_adapter}"
        )
    return {
        "dataset_env_id": TERMIGEN_ENV_ID,
        "trainer_registered_env_id": trainer_binding["registered_env_id"],
        "trainer_registered_entry_point": trainer_binding["registered_entry_point"],
        "trainer_sha256": trainer_binding["trainer_sha256"],
        "training_data_path": str(dataset_path.resolve(strict=True)),
        "training_data_sha256": dataset_sha256,
        "training_data_contract": dataset_binding,
        "prompt_dataset_source_path": str(dataset_source.resolve(strict=True)),
        "prompt_dataset_source_sha256": sha256_file(dataset_source),
        "config_environment_default": config.get("environment", {}).get("env_class"),
        "parent_module_first_match": str(parent_match.resolve(strict=True)),
        "worker_module_first_match": str(worker_match.resolve(strict=True)),
        "adapter_sha256": sha256_file(adapter_path),
    }


def build_execution_plan(
    *,
    resolved_config: dict[str, Any],
    config_path: Path,
    bundle_root: Path,
    operation_root: Path,
    ipc_parent: Path,
    mp_parent: Path,
    source_bindings: dict[str, Any],
    host_path: str,
    host_environment_snapshot: dict[str, Any],
    runner_path: Path,
    frozen_task_ids: list[str],
    adapter_path: Path | None = None,
    dataset_path: Path | None = None,
    trainer_path: Path | None = None,
    parent_import_roots: list[Path] | None = None,
    worker_import_roots: list[Path] | None = None,
) -> dict[str, Any]:
    """One immutable source/config/argv/env plan shared by prepare, gate and execute."""
    adapter_path = adapter_path or pf.N20_TERMIGEN_ADAPTER
    worker_import_roots = worker_import_roots or [Path(item) for item in pf.PYTHONPATH_ENV_ROOTS]
    parent_import_roots = parent_import_roots or [Path(__file__).resolve().parent, pf.N20_EXEC_ROOT, *worker_import_roots]
    termigen = _assert_termigen_binding(
        resolved_config,
        adapter_path,
        parent_import_roots,
        worker_import_roots,
        frozen_task_ids=frozen_task_ids,
        dataset_path=dataset_path,
        trainer_path=trainer_path,
    )
    if termigen["trainer_sha256"] != source_bindings["n20_trainer_sha256"]:
        raise RunnerError("trainer TermiGen registration bytes differ from the verified source binding")
    if termigen["adapter_sha256"] != source_bindings["n20_termigen_adapter_sha256"]:
        raise RunnerError("TermiGen adapter bytes differ from the verified source binding")
    env, env_audit = build_controlled_environment(
        operation_root=operation_root,
        run_root=pf.RUN_ROOT,
        ipc_parent=ipc_parent,
        mp_parent=mp_parent,
        source_bindings=source_bindings,
        host_snapshot=host_environment_snapshot,
        host_path=host_path,
    )
    worker_env = dict(env)
    # The plan itself is hashed below; workers receive the resulting digest after sealing.
    trainer_argv = [str(pf.PINNED_PYTHON), str(pf.N20_TRAINER), "--resolved-config", str(config_path)]
    worker_argv = [
        str(pf.PINNED_PYTHON), str(runner_path), "--mode", "worker", "--bundle-root", str(bundle_root)
    ]
    return {
        "schema": SCHEMA,
        "scope": "Task98 M0->Expanded-SFT->M2-prime initialized GRPO; frozen Task86 TRAIN10 scheduled as 20 prompt rows; seed17; H8; five updates; 80 fresh rollouts; no endpoint in this runner",
        "bundle_root": str(bundle_root),
        "operation_root": str(operation_root.resolve(strict=True)),
        "run_root": str(pf.RUN_ROOT),
        "working_directory": str(pf.N20_EXEC_ROOT),
        "resolved_config_path": str(config_path),
        "resolved_config_file_sha256": sha256_bytes((json.dumps(resolved_config, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()),
        "resolved_config_canonical_sha256": sha256_bytes(canonical_json_bytes(resolved_config)),
        "trainer_argv": trainer_argv,
        "worker_argv": worker_argv,
        "parent_environment": env,
        "ray_worker_environment": worker_env,
        "controlled_environment_keys": sorted(env),
        "host_environment_snapshot": host_environment_snapshot,
        "environment_audit": env_audit,
        "termigen_binding": termigen,
        "ipc_path_audit": env_audit["ray_vllm_parent"],
        "multiprocessing_path_audit": env_audit["mp_parent"],
        "container_environment_policy": env_audit["container_environment_policy"],
        "source_bindings": source_bindings,
        "initializer": build_grpo_initializer_binding(source_bindings),
        "runner_path": str(runner_path.resolve()),
        "runner_sha256": sha256_file(runner_path),
        "resume_mode": "none",
        "claim_policy": "one-shot; O_EXCL+fsync; no retry or resume",
        "model_authorization_status": "NOT_PRESENT",
        "model_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }


def plan_digest(plan: Mapping[str, Any]) -> str:
    return sha256_bytes(canonical_json_bytes(dict(plan)))


def seal_plan_file(bundle_root: Path, plan: dict[str, Any], config: dict[str, Any]) -> Path:
    """Create only a private, fresh package directory. Never touch RUN_ROOT or a claim."""
    allowed_parent = Path("/mnt/data/ywj")
    return _seal_plan_file(bundle_root, plan, config, allowed_parent=allowed_parent)


def _seal_plan_file(
    bundle_root: Path, plan: dict[str, Any], config: dict[str, Any], *, allowed_parent: Path
) -> Path:
    if bundle_root.exists() or bundle_root.is_symlink():
        raise RunnerError(f"refusing to reuse package root: {bundle_root}")
    if bundle_root.parent.resolve(strict=True) != allowed_parent.resolve(strict=True):
        raise RunnerError(f"package must be a direct child of {allowed_parent}")
    bundle_root.mkdir(mode=0o700, parents=False, exist_ok=False)
    os.chmod(bundle_root, 0o700)
    validate_private_directory(bundle_root, expected_parent=bundle_root.parent)
    config_path = bundle_root / "resolved_grpo.json"
    config_raw = (json.dumps(config, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    plan["resolved_config_path"] = str(config_path)
    plan["resolved_config_file_sha256"] = sha256_bytes(config_raw)
    plan["resolved_config_canonical_sha256"] = sha256_bytes(canonical_json_bytes(config))
    plan_raw = canonical_json_bytes(plan)
    plan["plan_sha256"] = sha256_bytes(plan_raw)
    _write_new_fsynced(config_path, config_raw)
    _write_new_fsynced(bundle_root / "execution_plan.json", (json.dumps(plan, sort_keys=True, indent=2) + "\n").encode())
    _fsync_dir(bundle_root)
    return bundle_root / "execution_plan.json"


def _write_new_fsynced(path: Path, raw: bytes, mode: int = 0o600) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
    finally:
        os.close(fd)


def _fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def read_plan(bundle_root: Path) -> dict[str, Any]:
    validate_private_directory(bundle_root)
    path = bundle_root / "execution_plan.json"
    plan = json.loads(path.read_text(encoding="utf-8"))
    claimed = plan.pop("plan_sha256", None)
    actual = plan_digest(plan)
    plan["plan_sha256"] = claimed
    if claimed != actual:
        raise RunnerError(f"execution plan SHA mismatch: {claimed} != {actual}")
    if plan.get("schema") != SCHEMA:
        raise RunnerError("unknown execution plan schema")
    if sha256_file(Path(plan["runner_path"])) != plan["runner_sha256"]:
        raise RunnerError("runner source SHA mismatch")
    helper_path = Path(plan["source_bindings"].get("task98_template_fix_path", ""))
    if (
        helper_path.resolve(strict=True) != TEMPLATE_FIX_PATH.resolve(strict=True)
        or sha256_file(TEMPLATE_FIX_PATH) != plan["source_bindings"].get("task98_template_fix_sha256")
    ):
        raise RunnerError("Task98 Qwen3 template override helper path/SHA mismatch")
    child_hook_path = Path(plan["source_bindings"].get("task98_ray_child_template_hook_path", ""))
    if (
        child_hook_path.resolve(strict=True) != RAY_CHILD_TEMPLATE_HOOK_PATH.resolve(strict=True)
        or sha256_file(RAY_CHILD_TEMPLATE_HOOK_PATH)
        != plan["source_bindings"].get("task98_ray_child_template_hook_sha256")
    ):
        raise RunnerError("Task98 Ray-child template hook path/SHA mismatch")
    real_ray_probe = Path(__file__).resolve().with_name("task98_real_ray_child_probe.py")
    if sha256_file(real_ray_probe) != plan["source_bindings"].get("task98_real_ray_child_probe_sha256"):
        raise RunnerError("Task98 real Ray-child probe source SHA mismatch")
    if (
        plan["source_bindings"].get("m2prime_model_tree_sha256") != pf.M2_TREE_SHA256
        or plan["source_bindings"].get("m2_config_json_sha256") != pf.M2_CONFIG_SHA256
    ):
        raise RunnerError("execution plan is not bound to the verified Task98 M2-prime Qwen3 model")
    if sha256_file(Path(pf.__file__).resolve()) != plan["source_bindings"]["task98_preflight_helper_sha256"]:
        raise RunnerError("preflight helper source SHA mismatch")
    if plan.get("parent_environment") != plan.get("ray_worker_environment"):
        raise RunnerError("parent and Ray worker environment plans diverge")
    if plan.get("controlled_environment_keys") != sorted(plan.get("parent_environment", {})):
        raise RunnerError("controlled environment key inventory does not match the sealed env")
    if set(CONTROLLED_ENV_KEYS) - set(plan.get("parent_environment", {})):
        raise RunnerError("sealed environment is missing a required Task80-derived runtime variable")
    source_hashes = plan["source_bindings"]["skyrl_import_selected_file_hashes"]
    expected_source_env = {
        "TASK83_SKYRL_SOURCE_ROOT": str(pf.ROW_ALIGNMENT_SKYRL_ROOT.resolve(strict=True)),
        "TASK83_SKYRL_WORKER_SHA256": source_hashes["skyrl_train/workers/worker.py"],
        "TASK83_SKYRL_PPO_UTILS_SHA256": source_hashes["skyrl_train/utils/ppo_utils.py"],
        "TASK83_SOURCE_ATTESTATION_DIR": str(Path(plan["run_root"]) / "metrics" / "source_imports"),
    }
    if any(plan["parent_environment"].get(key) != value for key, value in expected_source_env.items()):
        raise RunnerError("sealed source-import environment is not bound to the selected SkyRL bytes")
    if any(key.startswith("APPTAINERENV_") for key in plan.get("parent_environment", {})):
        raise RunnerError("APPTAINERENV_* was sealed into the worker environment")
    if plan.get("parent_environment", {}).get("TASK83_PLAN_SHA256") != "<derived-from-sealed-plan>":
        raise RunnerError("plan digest placeholder was modified")
    if plan.get("parent_environment", {}).get("TASK98_RAY_CHILD_PLAN_SHA256") != "<derived-from-sealed-plan>":
        raise RunnerError("Task98 Ray-child plan digest placeholder was modified")
    if plan.get("parent_environment", {}).get("TASK98_RAY_CHILD_PLAN_PATH") != str(
        (bundle_root / "execution_plan.json").resolve(strict=False)
    ):
        raise RunnerError("Task98 Ray-child plan path differs from the sealed bundle")
    operation_root = Path(plan.get("operation_root", ""))
    validate_operation_root(operation_root, expected_parent=operation_root.parent)
    expected_operation_env = {
        "HOME": str(operation_root / "home"),
        "XDG_CACHE_HOME": str(operation_root / "cache"),
        "HF_HOME": str(operation_root / "cache" / "huggingface"),
        "HF_HUB_CACHE": str(operation_root / "cache" / "huggingface" / "hub"),
        "TRANSFORMERS_CACHE": str(operation_root / "cache" / "huggingface" / "transformers"),
        "CUDA_CACHE_PATH": str(operation_root / "cache" / "cuda"),
        "TORCH_EXTENSIONS_DIR": str(operation_root / "cache" / "torch_extensions"),
        "TRITON_CACHE_DIR": str(operation_root / "cache" / "triton"),
        "VLLM_CACHE_ROOT": str(operation_root / "cache" / "vllm"),
    }
    if any(plan["parent_environment"].get(key) != value for key, value in expected_operation_env.items()):
        raise RunnerError("host HOME/cache paths are not bound to the separate operation root")
    if str(plan.get("run_root")) == str(operation_root):
        raise RunnerError("training output root must be separate from host operation/cache root")
    config_path = Path(plan["resolved_config_path"])
    if sha256_file(config_path) != plan["resolved_config_file_sha256"]:
        raise RunnerError("resolved config file SHA mismatch")
    if sha256_bytes(canonical_json_bytes(json.loads(config_path.read_text()))) != plan["resolved_config_canonical_sha256"]:
        raise RunnerError("resolved config canonical SHA mismatch")
    return plan


def bind_ray_init_kwargs(
    args: tuple[Any, ...], kwargs: Mapping[str, Any], env: Mapping[str, str]
) -> tuple[tuple[Any, ...], dict[str, Any]]:
    """Bind the exact plan env to Ray workers without mutating SkyRL kwargs."""
    required = (
        "RAY_TMPDIR", "VLLM_RPC_BASE_PATH", "PYTHONPATH", "PATH", "TMPDIR", "TEMP", "TMP",
        "HOME", "TRANSFORMERS_OFFLINE", "HF_HUB_OFFLINE",
    )
    missing = [key for key in required if not env.get(key)]
    if missing:
        raise RunnerError(f"missing exact worker environment values: {missing}")
    if env["RAY_TMPDIR"] != env["VLLM_RPC_BASE_PATH"]:
        raise RunnerError("Ray and vLLM must use the same short owned root")
    parent = Path(env["RAY_TMPDIR"])
    audit = validate_short_ipc_parent(parent)
    bound = dict(kwargs)
    existing_temp = bound.get("_temp_dir")
    desired_temp = str(parent / "ray")
    if existing_temp is not None and os.fspath(existing_temp) != desired_temp:
        raise RunnerError("existing Ray _temp_dir conflicts with the bound short path")
    bound["_temp_dir"] = desired_temp
    runtime_value = bound.get("runtime_env") or {}
    if not isinstance(runtime_value, Mapping):
        raise RunnerError("Ray runtime_env must be a mapping")
    runtime_env = copy.deepcopy(dict(runtime_value))
    if runtime_env.get("working_dir") is not None:
        raise RunnerError("Ray working_dir upload is forbidden; source roots are hash-bound")
    env_value = runtime_env.get("env_vars") or {}
    if not isinstance(env_value, Mapping):
        raise RunnerError("Ray runtime_env.env_vars must be a mapping")
    worker_vars = copy.deepcopy(dict(env_value))
    if any(str(key).startswith("APPTAINERENV_") for key in worker_vars):
        raise RunnerError("SkyRL Ray runtime env contains forbidden APPTAINERENV_* forwarding")
    for key, value in env.items():
        # Exact plan wins over SkyRL defaults/ambient values. This is the same
        # bounded allowlist for the driver and every Ray worker.
        worker_vars[key] = value
    runtime_env["env_vars"] = worker_vars
    bound["runtime_env"] = runtime_env
    bound["_task83_path_audit"] = audit
    return args, bound


def _source_import_record(
    *, module_name: str, module_file: str, expected_path: Path, expected_sha256: str
) -> dict[str, str]:
    actual_path = Path(module_file).resolve(strict=True)
    resolved_expected_path = expected_path.resolve(strict=True)
    if actual_path != resolved_expected_path:
        raise RunnerError(
            f"SkyRL import path mismatch for {module_name}: {actual_path} != {resolved_expected_path}"
        )
    observed_sha256 = sha256_file(actual_path)
    if observed_sha256 != expected_sha256:
        raise RunnerError(
            f"SkyRL imported source SHA mismatch for {module_name}: {observed_sha256} != {expected_sha256}"
        )
    return {
        "status": "PASS",
        "module": module_name,
        "actual_imported_file_path": str(actual_path),
        "expected_imported_file_path": str(resolved_expected_path),
        "actual_file_sha256": observed_sha256,
        "expected_file_sha256": expected_sha256,
    }


def _verify_imported_skyrl_sources(plan: Mapping[str, Any]) -> list[dict[str, str]]:
    """Resolve and hash the actual selected modules before trainer/model startup."""
    env = plan["parent_environment"]
    source_root = Path(env["TASK83_SKYRL_SOURCE_ROOT"]).resolve(strict=True)
    if source_root != pf.ROW_ALIGNMENT_SKYRL_ROOT.resolve(strict=True):
        raise RunnerError("SkyRL source-import root differs from the qualified candidate root")
    selected = plan["source_bindings"]["skyrl_import_selected_file_hashes"]
    specs = (
        ("skyrl_train.workers.worker", "skyrl_train/workers/worker.py", "TASK83_SKYRL_WORKER_SHA256"),
        ("skyrl_train.utils.ppo_utils", "skyrl_train/utils/ppo_utils.py", "TASK83_SKYRL_PPO_UTILS_SHA256"),
    )
    records: list[dict[str, str]] = []
    for module_name, relative_path, env_key in specs:
        expected_sha256 = selected[relative_path]
        if env.get(env_key) != expected_sha256:
            raise RunnerError(f"sealed runtime expected SHA differs for imported {module_name}")
        module = importlib.import_module(module_name)
        module_file = getattr(module, "__file__", None)
        if not module_file:
            raise RunnerError(f"imported SkyRL module has no __file__: {module_name}")
        spec_origin = getattr(getattr(module, "__spec__", None), "origin", None)
        if spec_origin and Path(spec_origin).resolve(strict=True) != Path(module_file).resolve(strict=True):
            raise RunnerError(f"module __file__ and import spec origin differ: {module_name}")
        records.append(
            _source_import_record(
                module_name=module_name,
                module_file=str(module_file),
                expected_path=source_root / relative_path,
                expected_sha256=expected_sha256,
            )
        )
    return records


def install_ray_init_wrapper(ray_module: Any, env: Mapping[str, str]) -> None:
    if getattr(ray_module.init, "__task98_bound__", False):
        raise RunnerError("Task98 Ray wrapper already installed")
    original = ray_module.init

    def checked_init(*args: Any, **kwargs: Any) -> Any:
        call_args, call_kwargs = bind_ray_init_kwargs(args, kwargs, env)
        call_kwargs.pop("_task83_path_audit", None)
        return original(*call_args, **call_kwargs)

    checked_init.__task98_bound__ = True
    checked_init.__task98_original__ = original
    ray_module.init = checked_init


class _RayTaskProxy:
    """Preserve the `.remote()` call surface while adding a child-only wrapper."""

    def __init__(self, remote_function: Any, target_function: Any) -> None:
        self._remote_function = remote_function
        self._target_function = target_function

    def remote(self, *args: Any, **kwargs: Any) -> Any:
        return self._remote_function.remote(self._target_function, *args, **kwargs)

    def options(self, *args: Any, **kwargs: Any) -> "_RayTaskProxy":
        return _RayTaskProxy(self._remote_function.options(*args, **kwargs), self._target_function)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._remote_function, name)


def install_ray_remote_task_wrapper(ray_module: Any, env: Mapping[str, str]) -> None:
    """Wrap only the frozen nested `run(cfg)` Ray task, not vLLM/policy actors."""
    if getattr(ray_module.remote, "__task98_ray_childfix_bound__", False):
        raise RunnerError("Task98 Ray child wrapper already installed")
    original_remote = ray_module.remote
    hook_module = "task98_ray_child_template_hook"

    def is_target(function: Any) -> bool:
        code = getattr(function, "__code__", None)
        return bool(
            getattr(function, "__name__", None) == "run"
            and getattr(function, "__module__", None) == "task83_frozen_n20_grpo_entrypoint"
            and code is not None
            and Path(code.co_filename).resolve(strict=True)
            == Path(env["TASK98_RAY_CHILD_TRAINER_PATH"]).resolve(strict=True)
            and sha256_file(Path(env["TASK98_RAY_CHILD_TRAINER_PATH"]))
            == env["TASK98_RAY_CHILD_TRAINER_SHA256"]
        )

    def bind_target(function: Any, options: Mapping[str, Any]) -> Any:
        if not is_target(function):
            return None
        if sha256_file(RAY_CHILD_TEMPLATE_HOOK_PATH) != env["TASK98_RAY_CHILD_TEMPLATE_HOOK_SHA256"]:
            raise RunnerError("Ray child template hook changed before task decoration")
        child_options = copy.deepcopy(dict(options))
        runtime_value = child_options.get("runtime_env") or {}
        if not isinstance(runtime_value, Mapping):
            raise RunnerError("Task98 Ray child runtime_env must be a mapping")
        runtime_env = copy.deepcopy(dict(runtime_value))
        if runtime_env.get("working_dir") is not None:
            raise RunnerError("Task98 Ray child working_dir upload is forbidden")
        env_vars = runtime_env.get("env_vars") or {}
        if not isinstance(env_vars, Mapping):
            raise RunnerError("Task98 Ray child env_vars must be a mapping")
        merged_env = copy.deepcopy(dict(env_vars))
        for key, value in env.items():
            if key in merged_env and merged_env[key] != value:
                raise RunnerError(f"Task98 Ray child env conflicts with sealed runtime at {key}")
            merged_env[key] = value
        runtime_env["env_vars"] = merged_env
        child_options["runtime_env"] = runtime_env
        hook = importlib.import_module(hook_module)
        remote_factory = original_remote(**child_options)
        remote_function = remote_factory(hook.invoke_task_with_template)
        return _RayTaskProxy(remote_function, function)

    def patched_remote(*args: Any, **kwargs: Any) -> Any:
        if len(args) == 1 and callable(args[0]) and not kwargs:
            target = args[0]
            proxy = bind_target(target, {})
            return proxy if proxy is not None else original_remote(*args, **kwargs)
        factory = original_remote(*args, **kwargs)
        if not callable(factory):
            return factory

        def decorate(target: Any) -> Any:
            proxy = bind_target(target, kwargs)
            return proxy if proxy is not None else factory(target)

        return decorate

    patched_remote.__task98_ray_childfix_bound__ = True
    patched_remote.__task98_ray_childfix_original__ = original_remote
    ray_module.remote = patched_remote


class _RayInitSpyReached(Exception):
    pass


def _worker_bootstrap(plan: Mapping[str, Any], bundle_root: Path, *, ray_init_spy: bool = False) -> dict[str, Any] | None:
    """Shared worker entrypoint setup used by production and the CPU-only spy."""
    if ray_init_spy and (Path(plan["run_root"]).exists() or (Path(plan["run_root"]) / CLAIM_NAME).exists()):
        raise RunnerError("CPU worker spy requires absent production run root and claim")
    env = dict(plan["parent_environment"])
    if env.get("TASK98_ATTEMPT_ID") != pf.ATTEMPT_ROOT.name:
        raise RunnerError("worker attempt ID differs from the selected Task98 attempt root")
    stage_claim = Path(plan["run_root"]) / CLAIM_NAME
    stage_claim_sha = sha256_file(stage_claim) if stage_claim.is_file() else ""
    if not ray_init_spy:
        if not stage_claim_sha or os.environ.get("TASK98_GRPO_STAGE_CLAIM_SHA256") != stage_claim_sha:
            raise RunnerError("GRPO worker is not bound to the consumed stage claim")
        env["TASK98_GRPO_STAGE_CLAIM_SHA256"] = stage_claim_sha
    env["TASK83_PLAN_SHA256"] = str(plan["plan_sha256"])
    env["TASK98_RAY_CHILD_PLAN_SHA256"] = str(plan["plan_sha256"])
    controlled_keys = list(plan["controlled_environment_keys"])
    for key in controlled_keys:
        expected = plan["plan_sha256"] if key == "TASK83_PLAN_SHA256" else env.get(key)
        if expected is None or os.environ.get(key) != expected:
            raise RunnerError(f"worker process environment differs from sealed plan at {key}")
    if any(key.startswith("APPTAINERENV_") for key in os.environ):
        raise RunnerError("worker process inherited forbidden APPTAINERENV_*")
    if socket.gethostname() != "lh4090-node031":
        raise RunnerError(f"wrong training host: {socket.gethostname()}")
    # Popen supplies this before Python starts. os.environ.update is retained
    # only to make the in-process path explicit and auditable.
    os.environ.update(env)
    sys.path[:] = [str(pf.N20_EXEC_ROOT), *env["PYTHONPATH"].split(os.pathsep), *[
        p for p in sys.path if p not in {"", str(Path(__file__).resolve().parent)}
    ]]
    imported_source_attestations = _verify_imported_skyrl_sources(plan)
    if sha256_file(pf.N20_TRAINER) != plan["source_bindings"]["n20_trainer_sha256"]:
        raise RunnerError("trainer bytes changed after authorization")
    if sha256_file(pf.N20_TERMIGEN_ADAPTER) != plan["source_bindings"]["n20_termigen_adapter_sha256"]:
        raise RunnerError("TermiGen adapter bytes changed after authorization")
    termigen_binding = plan.get("termigen_binding", {})
    if (
        termigen_binding.get("dataset_env_id") != TERMIGEN_ENV_ID
        or termigen_binding.get("trainer_registered_env_id") != TERMIGEN_ENV_ID
        or termigen_binding.get("trainer_registered_entry_point") != TERMIGEN_CLASS
    ):
        raise RunnerError("frozen parquet-to-trainer TermiGen binding changed")
    if sha256_file(Path(plan["runner_path"])) != plan["runner_sha256"]:
        raise RunnerError("runner bytes changed after authorization")
    if sha256_file(Path(pf.__file__).resolve()) != plan["source_bindings"]["task98_preflight_helper_sha256"]:
        raise RunnerError("preflight helper bytes changed after authorization")

    # Re-hash the frozen M2 before any Ray/vLLM/model initialization. The
    # override is confined to this Task98 driver process and exact M2′ model root.
    m2_rows, m2_bytes, m2_tree = pf.task98_merged_tree_inventory(pf.MODEL_ROOT)
    if (m2_tree, len(m2_rows), m2_bytes) != (pf.M2_TREE_SHA256, 14, pf.M2_TREE_BYTES):
        raise RunnerError("Task98 M2′ model tree changed before template selection")
    if sha256_file(pf.MODEL_ROOT / "config.json") != pf.M2_CONFIG_SHA256:
        raise RunnerError("Task98 M2′ config.json changed before template selection")
    template_fix_attestation = _load_template_fix_module().install_m2_qwen3_template_override(
        model_root=pf.MODEL_ROOT,
        baseline_model_root=pf.M0_ROOT,
        expected_model_tree_sha256=pf.M2_TREE_SHA256,
        observed_model_tree_sha256=m2_tree,
        expected_config_sha256=pf.M2_CONFIG_SHA256,
        expected_utils_sha256="5cdaf8709dc8216f8803dfa580b7d393cd64475a957dd5e06737b79819c46bc3",
        expected_generator_sha256="1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b",
        expected_utils_path=pf.ROW_ALIGNMENT_SKYRL_ROOT / "skyrl_train/generators/utils.py",
        expected_generator_path=pf.ROW_ALIGNMENT_SKYRL_ROOT / "skyrl_train/generators/skyrl_gym_generator.py",
    )

    if not ray_init_spy:
        source_attestation_dir = Path(env["TASK83_SOURCE_ATTESTATION_DIR"])
        if not source_attestation_dir.is_dir():
            raise RunnerError("production source-import attestation directory is absent")
        driver_attestation = {
            "status": "TASK83_DRIVER_SKYRL_SOURCE_IMPORTS_VERIFIED_PRE_TRAINER",
            "pid": os.getpid(),
            "plan_sha256": plan["plan_sha256"],
            "imports": imported_source_attestations,
            "task98_qwen3_template_override": template_fix_attestation,
            "model_calls": 0,
            "generation_requests": 0,
            "optimizer_updates": 0,
        }
        _write_new_fsynced(
            source_attestation_dir / f"driver.{os.getpid()}.json",
            (json.dumps(driver_attestation, indent=2, sort_keys=True) + "\n").encode(),
        )
        _fsync_dir(source_attestation_dir)

    import ray
    init_capture: dict[str, Any] = {"calls": 0}
    if ray_init_spy:
        original_init = ray.init

        def fake_init(*args: Any, **kwargs: Any) -> Any:
            init_capture["calls"] += 1
            init_capture["args"] = list(args)
            init_capture["kwargs"] = copy.deepcopy(kwargs)
            init_capture["original_ray_init_sha256"] = sha256_bytes(
                (getattr(original_init, "__module__", "") + ":" + getattr(original_init, "__qualname__", repr(original_init))).encode()
            )
            raise _RayInitSpyReached("intercepted at actual SkyRL initialize_ray -> ray.init boundary")

        ray.init = fake_init
    install_ray_init_wrapper(ray, os.environ)
    install_ray_remote_task_wrapper(ray, os.environ)
    spec = importlib.util.spec_from_file_location("task83_frozen_n20_grpo_entrypoint", pf.N20_TRAINER)
    if spec is None or spec.loader is None:
        raise RunnerError("cannot load frozen N20 trainer")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.argv = list(plan["trainer_argv"][1:])
    if not ray_init_spy:
        module.main()
        return None
    try:
        module.main()
    except _RayInitSpyReached:
        pass
    else:
        raise RunnerError("actual N20 trainer did not reach the intercepted initialize_ray -> ray.init boundary")
    if init_capture.get("calls") != 1:
        raise RunnerError(f"expected one real initialize_ray -> ray.init interception, observed {init_capture.get('calls')}")
    if ray.is_initialized():
        raise RunnerError("Ray unexpectedly initialized during CPU-only worker spy")
    torch = sys.modules.get("torch")
    cuda_initialized = bool(torch.cuda.is_initialized()) if torch is not None else False
    if cuda_initialized:
        raise RunnerError("CUDA unexpectedly initialized during CPU-only worker spy")
    if any(name == "vllm" or name.startswith("vllm.") for name in sys.modules):
        raise RunnerError("vLLM was imported during CPU-only worker spy")
    import skyrl_train.utils as skyrl_utils
    captured = init_capture.get("kwargs", {})
    worker_env = captured.get("runtime_env", {}).get("env_vars", {})
    if not isinstance(worker_env, Mapping):
        raise RunnerError("intercepted ray.init omitted runtime_env.env_vars")
    if any(key.startswith("APPTAINERENV_") for key in worker_env):
        raise RunnerError("APPTAINERENV_* leaked into intercepted Ray worker env")
    for key, value in env.items():
        if worker_env.get(key) != value:
            raise RunnerError(f"intercepted Ray worker env differs from sealed plan at {key}")
    if captured.get("_temp_dir") != str(Path(env["RAY_TMPDIR"]) / "ray"):
        raise RunnerError("intercepted Ray temp dir differs from the short owned path")
    return {
        "status": "TASK98_ACTUAL_TASK83_INITIALIZE_RAY_CPU_SPY_PASS",
        "actual_initializer": "pinned skyrl_train.utils.initialize_ray",
        "actual_skyrl_utils_path": str(Path(skyrl_utils.__file__).resolve()),
        "actual_trainer_path": str(Path(module.__file__).resolve()),
        "actual_trainer_sha256": sha256_file(pf.N20_TRAINER),
        "imported_skyrl_sources": imported_source_attestations,
        "task98_qwen3_template_override": template_fix_attestation,
        "ray_init_interceptions": init_capture["calls"],
        "ray_init_args": init_capture.get("args"),
        "ray_init_kwargs": captured,
        "effective_parent_env_sha256": sha256_bytes(canonical_json_bytes(env)),
        "effective_ray_worker_env_sha256": sha256_bytes(canonical_json_bytes(dict(worker_env))),
        "effective_sys_path_prefix": sys.path[: len([str(pf.N20_EXEC_ROOT), *env["PYTHONPATH"].split(os.pathsep)])],
        "ray_initialized": False,
        "cuda_initialized": False,
        "vllm_imported": False,
        "apprun_container_home_workdir_binds_changed": False,
        "apptainerenv_forwarding": "none",
        "run_root_created": Path(plan["run_root"]).exists(),
        "claim_created": (Path(plan["run_root"]) / CLAIM_NAME).exists(),
        "model_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }


def _run_actual_worker_startup_spy(bundle_root: Path, plan: Mapping[str, Any], *, timeout_s: int = 300) -> dict[str, Any]:
    """Use the production worker entrypoint/env in a child, intercepting ray.init."""
    run_root = Path(plan["run_root"])
    if run_root.exists() or run_root.is_symlink():
        raise RunnerError("CPU worker spy requires the production run root to remain absent")
    if (run_root / CLAIM_NAME).exists():
        raise RunnerError("CPU worker spy found a production claim")
    env = dict(plan["parent_environment"])
    env["TASK83_PLAN_SHA256"] = str(plan["plan_sha256"])
    env["TASK98_RAY_CHILD_PLAN_SHA256"] = str(plan["plan_sha256"])
    argv = [
        str(pf.PINNED_PYTHON), str(Path(plan["runner_path"])),
        "--mode", "worker-spy", "--bundle-root", str(bundle_root),
    ]
    try:
        completed = subprocess.run(
            argv,
            cwd=plan["working_directory"],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        if completed.returncode != 0:
            raise RunnerError(f"worker startup spy exited {completed.returncode}: {completed.stderr[-2000:]}")
        worker_report = json.loads(completed.stdout)
        if worker_report.get("status") != "TASK98_ACTUAL_TASK83_INITIALIZE_RAY_CPU_SPY_PASS":
            raise RunnerError("worker spy did not attest actual N20 initialize_ray -> ray.init interception")
        source_records = worker_report.get("imported_skyrl_sources")
        expected_sources = plan["source_bindings"]["skyrl_import_selected_file_hashes"]
        expected_source_specs = {
            "skyrl_train.workers.worker": "skyrl_train/workers/worker.py",
            "skyrl_train.utils.ppo_utils": "skyrl_train/utils/ppo_utils.py",
        }
        if not isinstance(source_records, list) or len(source_records) != len(expected_source_specs):
            raise RunnerError("worker startup spy omitted actual imported SkyRL worker/PPO source attestations")
        by_module = {item.get("module"): item for item in source_records if isinstance(item, dict)}
        if set(by_module) != set(expected_source_specs):
            raise RunnerError("worker startup spy imported-source module set differs from the exact contract")
        for module_name, relative in expected_source_specs.items():
            record = by_module[module_name]
            expected_path = (pf.ROW_ALIGNMENT_SKYRL_ROOT / relative).resolve(strict=True)
            expected_sha = expected_sources[relative]
            if (
                record.get("status") != "PASS"
                or record.get("actual_imported_file_path") != str(expected_path)
                or record.get("expected_imported_file_path") != str(expected_path)
                or record.get("actual_file_sha256") != expected_sha
                or record.get("expected_file_sha256") != expected_sha
            ):
                raise RunnerError(f"worker startup spy source attestation mismatch for {module_name}")
        for key in ("model_calls", "generation_requests", "optimizer_updates", "critic_calls", "teacher_forwards", "endpoint_trajectories"):
            if worker_report.get(key) != 0:
                raise RunnerError(f"worker spy reports nonzero activity: {key}={worker_report.get(key)}")
        if worker_report.get("run_root_created") is not False or worker_report.get("claim_created") is not False:
            raise RunnerError("worker spy created a production run root or claim")
        record: dict[str, Any] = {
            "status": "PASS",
            "argv": argv,
            "cwd": plan["working_directory"],
            "returncode": completed.returncode,
            "environment_sha256": sha256_bytes(canonical_json_bytes(env)),
            "stdout_sha256": sha256_bytes(completed.stdout.encode()),
            "stderr_sha256": sha256_bytes(completed.stderr.encode()),
            "worker_report": worker_report,
            "model_calls": 0,
            "generation_requests": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
            "run_root_created": False,
            "claim_created": False,
        }
    except Exception as exc:
        record = {
            "status": "FAIL",
            "argv": argv,
            "cwd": plan["working_directory"],
            "error_type": type(exc).__name__,
            "error": str(exc),
            "model_calls": 0,
            "generation_requests": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
            "run_root_created": run_root.exists(),
            "claim_created": (run_root / CLAIM_NAME).exists(),
        }
        path = bundle_root / f"worker_startup_spy_{time.time_ns()}.json"
        _write_new_fsynced(path, (json.dumps(record, indent=2, sort_keys=True) + "\n").encode())
        _fsync_dir(bundle_root)
        raise
    path = bundle_root / f"worker_startup_spy_{time.time_ns()}.json"
    record["attestation_path"] = str(path)
    record["attestation_sha256"] = sha256_bytes(canonical_json_bytes(record))
    _write_new_fsynced(path, (json.dumps(record, indent=2, sort_keys=True) + "\n").encode())
    _fsync_dir(bundle_root)
    return record


def _validate_authorization(auth: Mapping[str, Any], plan: Mapping[str, Any]) -> None:
    if auth.get("status") != AUTH_STATUS:
        raise RunnerError("missing or wrong Task98 production-chain claim status")
    one_shot = auth.get("one_shot")
    if not isinstance(one_shot, dict) or one_shot.get("no_retry_or_resume") is not True:
        raise RunnerError("Task98 master claim must explicitly disable retry/resume")
    bindings = auth.get("binding_hashes")
    if not isinstance(bindings, dict):
        raise RunnerError("Task98 master claim binding_hashes missing")
    expected = {
        "source_commit_sha": plan["source_bindings"]["task98_source_commit_sha"],
        "science_config_sha256": plan["source_bindings"]["task98_science_config_sha256"],
        "sft_dataset_sha256": plan["source_bindings"]["frozen_input_hashes"]["task97_dataset"],
        "sft_data_manifest_sha256": plan["source_bindings"]["frozen_input_hashes"]["task97_manifest"],
        # The chain authorization binds the exact Task98 SFT recipe as well as
        # its data. Keep the GRPO-stage validator aligned with that binding so
        # the SFT config cannot be omitted or silently substituted.
        "sft_config_sha256": plan["source_bindings"]["task98_sft_config_sha256"],
        "m0_tree_sha256": "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db",
        "grpo_base_config_sha256": plan["source_bindings"]["task98_grpo_base_config_sha256"],
        "grpo_schedule_sha256": plan["source_bindings"]["frozen_input_hashes"]["task98_grpo_schedule"],
        "grpo_parquet_sha256": plan["source_bindings"]["frozen_input_hashes"]["task98_grpo_parquet"],
        "dev40_manifest_sha256": plan["source_bindings"]["frozen_input_hashes"]["dev40_manifest"],
        "evaluator_reference_sha256": plan["source_bindings"]["task86_evaluator_reference_sha256"],
    }
    if bindings != expected:
        raise RunnerError("Task98 master claim does not match the immutable preclaim science/source bindings")
    if auth.get("attempt_id") != plan["source_bindings"].get("task98_attempt_id"):
        raise RunnerError("Task98 master claim attempt identity differs from the GRPO plan")
    if auth.get("attempt_root") != str(Path(plan["run_root"]).parent.resolve(strict=True)):
        raise RunnerError("Task98 master claim is not in the parent of this GRPO run root")
    if auth.get("resume_mode") != "none" or auth.get("stage_launches_allowed") != {"sft": 1, "merge": 1, "grpo": 1}:
        raise RunnerError("Task98 master claim is not fresh-only with one launch per stage")


def read_linux_process_identity(pid: int) -> dict[str, Any]:
    """Best-effort durable identity tuple; PID absence is not proof of no launch."""
    proc = Path("/proc") / str(int(pid))
    try:
        raw_stat = (proc / "stat").read_text(encoding="utf-8")
        close = raw_stat.rfind(")")
        if close < 0:
            raise ValueError("malformed /proc stat comm field")
        fields = raw_stat[close + 1 :].strip().split()
        # `fields[0]` is original field 3 (state); starttime is original field 22.
        state = fields[0]
        ppid, pgid, sid = int(fields[1]), int(fields[2]), int(fields[3])
        starttime_ticks = int(fields[19])
        status_lines = (proc / "status").read_text(encoding="utf-8").splitlines()
        uid_line = next(line for line in status_lines if line.startswith("Uid:"))
        uid = int(uid_line.split()[1])
        argv_raw = (proc / "cmdline").read_bytes()
        argv = [part.decode("utf-8", errors="replace") for part in argv_raw.split(b"\0") if part]
        return {
            "status": "PRESENT",
            "pid": int(pid),
            "starttime_ticks": starttime_ticks,
            "uid": uid,
            "ppid": ppid,
            "pgid": pgid,
            "sid": sid,
            "state": state,
            "argv": argv,
            "captured_unix": time.time(),
        }
    except FileNotFoundError:
        return {"status": "NOT_VISIBLE_AT_CAPTURE", "pid": int(pid), "captured_unix": time.time()}
    except Exception as exc:
        return {
            "status": "CAPTURE_ERROR",
            "pid": int(pid),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "captured_unix": time.time(),
        }


def dispatch_once(
    *,
    bundle_root: Path,
    auth_path: Path,
    run_root: Path,
    live_preflight: Any,
    verified_authorization_sha256: str | None,
    popen: Any = subprocess.Popen,
    wait_timeout_seconds: int = 12 * 60 * 60,
) -> int:
    """Auth first, fresh gates second, claim immediately before one Popen."""
    # Critical regression invariant: absent auth is rejected before live probes,
    # root creation, claim creation, log creation, or process spawn.
    if not auth_path.is_file():
        raise RunnerError("authorization file absent; refusing before claim/Popen")
    if not verified_authorization_sha256 or len(verified_authorization_sha256) != 64:
        raise RunnerError("independently reverse-verified authorization SHA256 is required")
    observed_auth_sha = sha256_file(auth_path)
    if observed_auth_sha != verified_authorization_sha256.lower():
        raise RunnerError("authorization bytes do not match the independently reverse-verified SHA256")
    plan = read_plan(bundle_root)
    auth = json.loads(auth_path.read_text(encoding="utf-8"))
    _validate_authorization(auth, plan)
    if run_root.exists() or run_root.is_symlink():
        raise RunnerError(f"run root already exists; no resume/reuse: {run_root}")
    live_preflight(plan)
    run_root.mkdir(mode=0o700, parents=False, exist_ok=False)
    os.chmod(run_root, 0o700)
    for name in ("logs", "metrics", "checkpoints", "exports", "home", "tmp", "cache", "runtime"):
        (run_root / name).mkdir(mode=0o700)
    (run_root / "metrics" / "source_imports").mkdir(mode=0o700)
    stdout_path = run_root / "logs" / "trainer.stdout.log"
    stderr_path = run_root / "logs" / "trainer.stderr.log"
    claim_path = run_root / CLAIM_NAME
    claim = {
        "status": "CLAIM_CONSUMED",
        "authorization_sha256": sha256_file(auth_path),
        "master_chain_claim_sha256": sha256_file(auth_path),
        "execution_plan_sha256": plan["plan_sha256"],
        "created_unix": time.time(),
        "model_calls_before_dispatch": 0,
        "optimizer_updates_before_dispatch": 0,
    }
    claim_raw = (json.dumps(claim, sort_keys=True) + "\n").encode()
    stage_claim_sha256 = sha256_bytes(claim_raw)
    env = dict(plan["parent_environment"])
    env["TASK83_PLAN_SHA256"] = plan["plan_sha256"]
    # The exact claim bytes are deterministic before the O_EXCL write, so the
    # child environment can be fully sealed in DISPATCH_INTENT. After fsyncing
    # the claim, the next stateful operation remains Popen.
    env["TASK98_GRPO_STAGE_CLAIM_SHA256"] = stage_claim_sha256
    worker_argv = list(plan["worker_argv"])
    with stdout_path.open("xb", buffering=0) as stdout, stderr_path.open("xb", buffering=0) as stderr:
        intent = {
            "status": "ONE_SHOT_DISPATCH_INTENT; next stateful operation is claim then Popen",
            "execution_plan_sha256": plan["plan_sha256"],
            "authorization_sha256": observed_auth_sha,
            "worker_argv": worker_argv,
            "working_directory": plan["working_directory"],
            "environment_sha256": sha256_bytes(canonical_json_bytes(env)),
            "stage_claim_sha256": stage_claim_sha256,
            "created_unix": time.time(),
            "model_calls_before_dispatch": 0,
            "optimizer_updates_before_dispatch": 0,
            "terminal": False,
        }
        _write_new_fsynced(run_root / "DISPATCH_INTENT.json", (json.dumps(intent, sort_keys=True, indent=2) + "\n").encode())
        _fsync_dir(run_root)
        _write_new_fsynced(claim_path, claim_raw)
        _fsync_dir(run_root)
        if sha256_file(claim_path) != stage_claim_sha256:
            raise RunnerError("written GRPO stage claim differs from the presealed child environment")
        # Keep this as the immediate next stateful operation after claim.
        child = popen(
            worker_argv,
            cwd=plan["working_directory"],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=stderr,
            shell=False,
            close_fds=True,
            start_new_session=True,
        )
    pid = int(child.pid)
    identity = read_linux_process_identity(pid)
    receipt = {
        "status": "Popen_RETURNED_PID_DURABLE",
        "pid": pid,
        "process_identity": identity,
        "execution_plan_sha256": plan["plan_sha256"],
        "authorization_sha256": observed_auth_sha,
        "claim_path": str(claim_path),
        "stdout_path": str(stdout_path),
        "stderr_path": str(stderr_path),
        "created_unix": time.time(),
        "model_calls": 0,
        "optimizer_updates": 0,
        "counter_semantics": "initial dispatch snapshot only; not terminal and not a claim that the worker used zero calls",
        "terminal": False,
    }
    monitor_plan = {
        "status": "READ_ONLY_PID_AND_LEDGER_MONITOR_REQUIRED",
        "pid": pid,
        "starttime_ticks": identity.get("starttime_ticks"),
        "uid": identity.get("uid"),
        "pgid": identity.get("pgid"),
        "sid": identity.get("sid"),
        "poll_paths": [
            str(run_root / "DISPATCH_RETURNED.json"),
            str(run_root / "WORKER_BOOT.json"),
            str(run_root / "WORKER_EXIT.json"),
            str(stdout_path),
            str(stderr_path),
            str(run_root / "metrics"),
        ],
        "rules": [
            "Match PID and starttime_ticks before attributing a live /proc process; PID reuse is not identity.",
            "A missing SSH response or model_calls=0 in this dispatch receipt is not evidence that launch failed or completed.",
            "Never retry/resume after TASK98_GRPO_STAGE_CLAIM.json exists.",
            "If PID is absent without WORKER_EXIT.json or canonical terminal trainer evidence, classify exit state UNKNOWN and stop; do not redispatch.",
        ],
        "created_unix": time.time(),
    }
    try:
        _write_new_fsynced(run_root / "DISPATCH_RETURNED.json", (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode())
        _write_new_fsynced(run_root / "MONITOR_PLAN.json", (json.dumps(monitor_plan, sort_keys=True, indent=2) + "\n").encode())
        _fsync_dir(run_root)
    except Exception as exc:
        raise RunnerError(
            f"one-shot claim is consumed and Popen returned pid={pid}; durable receipt write failed ({type(exc).__name__}: {exc}); inspect claim/logs/processes, NEVER retry"
        ) from exc
    started = time.monotonic()
    timed_out = False
    try:
        return_code = child.wait(timeout=wait_timeout_seconds)
    except subprocess.TimeoutExpired:
        # This is the process group created by this exact Popen(start_new_session=True).
        # Do not use global pkill/ray-stop commands; terminate only the owned group.
        import signal

        timed_out = True
        try:
            os.killpg(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            return_code = child.wait(timeout=60)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            return_code = child.wait()
    terminal = {
        "status": "WORKER_TIMEOUT_TERMINATED" if timed_out else "WORKER_PROCESS_EXITED",
        "pid": pid,
        "starttime_ticks": identity.get("starttime_ticks"),
        "process_identity": identity,
        "execution_plan_sha256": plan["plan_sha256"],
        "authorization_sha256": observed_auth_sha,
        "return_code": int(return_code),
        "wait_timeout_seconds": int(wait_timeout_seconds),
        "elapsed_seconds": time.monotonic() - started,
        "terminal": True,
        "claim_consumed": True,
        "retry_or_resume_allowed": False,
        "worker_exit_exists": (run_root / "WORKER_EXIT.json").is_file(),
        "created_unix": time.time(),
    }
    _write_new_fsynced(run_root / "DISPATCH_TERMINAL.json", (json.dumps(terminal, sort_keys=True, indent=2) + "\n").encode())
    _fsync_dir(run_root)
    if timed_out:
        raise RunnerError("Task98 GRPO stage exceeded its fixed process wait limit; owned process group terminated, claim consumed")
    if return_code != 0:
        raise RunnerError(f"Task98 GRPO worker exited {return_code}; claim consumed, no retry/resume")
    worker_exit_path = run_root / "WORKER_EXIT.json"
    if not worker_exit_path.is_file():
        raise RunnerError("Task98 worker exited zero without a durable WORKER_EXIT receipt; claim consumed")
    worker_exit = json.loads(worker_exit_path.read_text(encoding="utf-8"))
    if worker_exit.get("status") != "TRAINER_MAIN_RETURNED" or worker_exit.get("terminal") is not True:
        raise RunnerError("Task98 worker exit receipt is not a successful terminal trainer return; claim consumed")
    return pid


def _write_prepared_bundle(bundle_root: Path) -> dict[str, Any]:
    if bundle_root.exists() or bundle_root.is_symlink():
        raise RunnerError(f"refusing to reuse package root: {bundle_root}")
    if bundle_root.parent.resolve(strict=True) != Path("/mnt/data/ywj").resolve(strict=True):
        raise RunnerError("production package must be a direct child of /mnt/data/ywj")
    # Snapshot before run_remote_preflight deliberately masks CUDA for its
    # model-free entrypoint validation. Never seal that temporary mask.
    host_snapshot = snapshot_host_environment(dict(os.environ))
    preflight = pf.run_remote_preflight()
    _frozen, execution, base = pf.verify_frozen_inputs()
    config, _changes = pf.operational_overlay(base)
    pf.validate_scientific_fields(config, execution)
    ipc_parent = create_short_ipc_parent(Path("/mnt/data/ywj"))
    mp_parent = create_short_multiprocessing_parent(Path("/mnt/data/ywj"))
    operation_root = create_operation_root(Path("/mnt/data/ywj"), PRODUCTION_OPERATION_ROOT.name)
    config_path = bundle_root / "resolved_grpo.json"
    sources = _source_bindings(preflight)
    plan = build_execution_plan(
        resolved_config=config,
        config_path=config_path,
        bundle_root=bundle_root,
        operation_root=operation_root,
        ipc_parent=ipc_parent,
        mp_parent=mp_parent,
        source_bindings=sources,
        host_path=host_snapshot["host_path"],
        host_environment_snapshot=host_snapshot,
        runner_path=Path(__file__).resolve(),
        frozen_task_ids=list(execution["n20_task_ids"]),
    )
    plan_path = seal_plan_file(bundle_root, plan, config)
    attestation = {
        "status": "TASK98_PREPARED_MODEL_FREE_NO_AUTHORIZATION",
        "created_unix": time.time(),
        "execution_plan_sha256": read_plan(bundle_root)["plan_sha256"],
        "preflight_status": preflight["status"],
        "model_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
        "claim_created": False,
        "run_root_created": False,
        "operation_root": str(operation_root),
        "plan_path": str(plan_path),
        "ipc_parent": str(ipc_parent),
        "multiprocessing_tmp_parent": str(mp_parent),
        "host_environment_snapshot_sha256": read_plan(bundle_root)["environment_audit"]["host_environment_snapshot_sha256"],
    }
    _write_new_fsynced(bundle_root / "prepare_attestation.json", (json.dumps(attestation, indent=2, sort_keys=True) + "\n").encode())
    _fsync_dir(bundle_root)
    return attestation


def _preflight_bundle(bundle_root: Path) -> dict[str, Any]:
    plan = read_plan(bundle_root)
    # Capture before the CPU-only preflight overwrites CUDA_VISIBLE_DEVICES.
    host_snapshot = snapshot_host_environment(dict(os.environ))
    if host_snapshot != plan.get("host_environment_snapshot"):
        raise RunnerError("fresh host runtime/Apptainer environment differs from the sealed allowlisted snapshot")
    fresh = pf.run_remote_preflight(prepared_bundle_root=bundle_root)
    if fresh["status"] != "TASK98_GRPO_PREFLIGHT_PASS_PENDING_TRAIN_CHAIN_CLAIM":
        raise RunnerError("fresh Task98 GRPO preflight did not PASS")
    if fresh["resolved_config_canonical_sha256"] != plan["resolved_config_canonical_sha256"]:
        raise RunnerError("fresh config differs from sealed execution plan")
    if _source_bindings(fresh) != plan["source_bindings"]:
        raise RunnerError("fresh source closure differs from sealed execution plan")
    for key in ("model_calls", "generation_requests", "optimizer_updates", "critic_calls", "teacher_forwards", "endpoint_trajectories"):
        if fresh.get(key) != 0:
            raise RunnerError(f"model-related counter is nonzero: {key}={fresh.get(key)}")
    worker_spy = _run_actual_worker_startup_spy(bundle_root, plan)
    from task98_real_ray_child_probe import run_probe as run_real_ray_child_probe
    ray_child_probe = run_real_ray_child_probe(bundle_root=bundle_root, plan=plan, runner=sys.modules[__name__])
    ray_probe_path = bundle_root / f"real_ray_child_probe_{time.time_ns()}.json"
    _write_new_fsynced(ray_probe_path, (json.dumps(ray_child_probe, indent=2, sort_keys=True) + "\n").encode())
    _fsync_dir(bundle_root)
    return {
        "status": "TASK98_GRPO_LAUNCHER_EQUIVALENT_PREFLIGHT_PASS_PENDING_TRAIN_CHAIN_CLAIM",
        "execution_plan_sha256": plan["plan_sha256"],
        "fresh_preflight_status": fresh["status"],
        "source_bindings_match": True,
        "config_hash_match": True,
        "host_environment_snapshot_sha256": plan["environment_audit"]["host_environment_snapshot_sha256"],
        "worker_startup_spy": worker_spy,
        "real_ray_child_probe": ray_child_probe,
        "real_ray_child_probe_evidence_path": str(ray_probe_path),
        "model_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
        "claim_created": False,
        "run_root_created": False,
    }


def _worker_main(bundle_root: Path, *, ray_init_spy: bool = False) -> dict[str, Any] | None:
    plan = read_plan(bundle_root)
    if ray_init_spy:
        return _worker_bootstrap(plan, bundle_root, ray_init_spy=True)
    run_root = Path(plan["run_root"])
    if not run_root.is_dir():
        raise RunnerError("production worker requires a run root created after authorized claim")
    boot = {
        "status": "WORKER_BOOTED_NONTERMINAL",
        "pid": os.getpid(),
        "process_identity": read_linux_process_identity(os.getpid()),
        "execution_plan_sha256": plan["plan_sha256"],
        "created_unix": time.time(),
        "model_calls": 0,
        "optimizer_updates": 0,
        "counter_semantics": "worker-entry snapshot only; not terminal",
        "terminal": False,
    }
    _write_new_fsynced(run_root / "WORKER_BOOT.json", (json.dumps(boot, sort_keys=True, indent=2) + "\n").encode())
    _fsync_dir(run_root)
    try:
        _worker_bootstrap(plan, bundle_root)
    except BaseException as exc:
        receipt = {
            "status": "WORKER_EXITED_WITH_EXCEPTION",
            "pid": os.getpid(),
            "execution_plan_sha256": plan["plan_sha256"],
            "created_unix": time.time(),
            "exception_type": type(exc).__name__,
            "exception": str(exc),
            "traceback_tail": __import__("traceback").format_exc()[-8000:],
            "terminal": True,
            "canonical_training_counters": "must be read from trainer ledgers; not inferred here",
        }
        _write_new_fsynced(run_root / "WORKER_EXIT.json", (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode())
        _fsync_dir(run_root)
        raise
    receipt = {
        "status": "TRAINER_MAIN_RETURNED",
        "pid": os.getpid(),
        "execution_plan_sha256": plan["plan_sha256"],
        "created_unix": time.time(),
        "terminal": True,
        "canonical_training_counters": "must be read from trainer ledgers; not inferred here",
    }
    _write_new_fsynced(run_root / "WORKER_EXIT.json", (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode())
    _fsync_dir(run_root)
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("prepare", "preflight", "execute", "worker", "worker-spy"), required=True)
    parser.add_argument("--bundle-root", type=Path, default=PRODUCTION_PACKAGE_ROOT)
    parser.add_argument("--authorization", type=Path)
    parser.add_argument("--verified-authorization-sha256")
    args = parser.parse_args()
    # All Task98 GRPO modes run only after the SFT->merge stages have produced
    # M2′. Bind its live tree/config identity before reading any sealed plan.
    if args.mode in {"prepare", "preflight", "execute", "worker", "worker-spy"}:
        pf.verify_frozen_inputs()
    if args.mode == "prepare":
        result = _write_prepared_bundle(args.bundle_root)
    elif args.mode == "preflight":
        result = _preflight_bundle(args.bundle_root)
    elif args.mode == "execute":
        if args.authorization is None:
            raise RunnerError("--authorization is required; no model-call authority is included")
        pid = dispatch_once(
            bundle_root=args.bundle_root,
            auth_path=args.authorization,
            run_root=pf.RUN_ROOT,
            live_preflight=lambda _plan: _preflight_bundle(args.bundle_root),
            verified_authorization_sha256=args.verified_authorization_sha256,
        )
        receipt = json.loads((pf.RUN_ROOT / "DISPATCH_RETURNED.json").read_text(encoding="utf-8"))
        result = {
            "status": "GRPO_PROCESS_COMPLETE_ONCE",
            "pid": pid,
            "dispatch_receipt": str(pf.RUN_ROOT / "DISPATCH_RETURNED.json"),
            "monitor_plan": str(pf.RUN_ROOT / "MONITOR_PLAN.json"),
            "process_identity_status": receipt["process_identity"]["status"],
            "model_calls": 0,
            "optimizer_updates": 0,
            "counter_semantics": "process exit is terminal; update/rollout counts are independently validated from trainer ledgers by Task98 GRPO receipt logic",
            "return_code": json.loads((pf.RUN_ROOT / "DISPATCH_TERMINAL.json").read_text(encoding="utf-8"))["return_code"],
            "terminal": True,
            "ssh_output_failure_is_not_nonlaunch": True,
        }
    elif args.mode == "worker":
        _worker_main(args.bundle_root)
        return
    elif args.mode == "worker-spy":
        result = _worker_main(args.bundle_root, ray_init_spy=True)
    else:
        raise RunnerError("unsupported mode")
    print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
