#!/usr/bin/env python3
"""Protocol187 one-shot R3 SFT attempt05 and paired endpoint supervisor.

All model-free bindings and fresh resource audits precede the exclusive job
claim. The persisted job supervisor owns the actual child, logs, PID/PGID, boot
identity and exit status so an SSH disconnect can only be followed by status
polling, never a duplicate submission.
"""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from datetime import datetime, timezone
import gc
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
R3_ROOT = Path("/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002")
DATA_DIR = R3_ROOT / "data"
STATUS_DIR = R3_ROOT / "status_sft_attempt05_selective_logits_qualification02"
RUN_DIR = R3_ROOT / "runs/sft_attempt05_selective_logits_seed17_3epoch"
ENDPOINT_RUN = R3_ROOT / "runs/endpoint_sft_attempt05_u15_seed17_eval40"
TRAINING_MANIFEST = DATA_DIR / "training_manifest.json"
EXECUTION_MANIFEST = DATA_DIR / "execution_manifest_protocol187.json"
TRAINING_JSONL = DATA_DIR / "selected19_sft.jsonl"
ENDPOINT_MANIFEST = PROJECT_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/paired_n20_endpoint_manifest.json"
MODEL_INVENTORY = PROJECT_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/qwen3_8b_model_inventory.json"
BASE_COMMIT = "35cd6df836a0ded088a5f9dc01c8762868f8e60a"
EXPECTED_TRAINING_JSONL_SHA256 = "ad0f284b5ec5c6a72d49c492a589af3a594bc807701cee81e330f6cc6f707507"
EXPECTED_ORIGINAL_TRAINING_MANIFEST_SHA256 = "e3bd0a7db32c46d2454a76b2db9ac5c632efc18edaae4e63e03f52934d3b4336"
EXPECTED_ENDPOINT_MANIFEST_SHA256 = "4493012d807081dfb1bcce7d7a8a714634a22739487dcbf0cd37a45a630840d4"
EXPECTED_MODEL_INVENTORY_SHA256 = "3e1214d1d8bf3ca631dafe2b04462720e8003d463fff82fda0dccb110816ff4d"
EXPECTED_MODEL_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
EXPECTED_RMSNORM_SOURCE_SHA256 = "c65e07bf21e00faee9b53d8599b5bfd4608174597320f359e0aa714e80ff51ff"
EXPECTED_TRAINING_CONFIG_SHA256 = "45c04daf65af7ab236da9d183558f27835a5dc751b4582096f78d51b41fdbbf5"
EXPECTED_FROZEN_ENDPOINT_MANIFEST_SHA256 = EXPECTED_ENDPOINT_MANIFEST_SHA256
EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256 = {
    "summary": "e82c11cab3d32e950a4b6b04842764c0c221120c3b483b81dd5b5b865cddefb3",
    "seal": "28032839a7fa23d411fa4922cf6513248e0a0b4bdbb69c2efe2a4506a3042c1d",
    "trajectories": "e81bab8576f086e6e4923d3c86c70a7c2248e03beb621a0daa05fde30c7cb619",
    "assistant_outputs": "a86a6b996ff593ba99322cc671aa986fd1a6f4021c532793b0555c58bdaeb50c",
}
EXPECTED_ATTEMPT04_RUN_STARTED_SHA256 = "9236b6be4fa1e64ee186af4df284f2734e1d8fb6770bb13304a79faeecc83a30"
EXPECTED_ATTEMPT03_RUN_STARTED_SHA256 = "b0452434bd685c07e92c203d591e73e6f0dbf06be3bb4603aa01c03a1c6de0a7"
EXPECTED_ATTEMPT03_LAUNCHER_LOG_SHA256 = "7d5786e5ac0996b5941b8d6dc3ffddf1b560f02b74ac49ab38d5c92069f81941"
EXPECTED_ATTEMPT02_RUN_STARTED_SHA256 = "f915adb3062b87c7e0db58dae2a600f9d171fe403837ba754ebf75705f946eca"
EXPECTED_ATTEMPT03_RANK_SHAS = {
    "rank0.json": "7e50e0670651fc49cdb985cb5aa9546fca4f74ac706a6f8ce17ea076eeef9b26",
    "rank1.json": "c3dd4f73681af3c052c808218991edd601af164a1fac08f6caa7d4e899677812",
    "rank2.json": "29876aa471e8d091bcb1670f542ff2a56be7f0d04d37238f1abc2cf15bf4c1be",
    "rank3.json": "ea9e98ac013c51d213b5ad5b6f1a5d33b40c3a23f80ef82ac2ad81bfef9ced14",
}
RUNTIME_EXECUTABLE = "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
ALLOCATOR_ENV = "PYTORCH_CUDA_ALLOC_CONF"
ALLOCATOR_VALUE = "expandable_segments:True"
JOB_SUPERVISOR = PROJECT_ROOT / "scripts/r3_sft_job_supervisor.py"
ATTEMPT_ID = "r3_sft_attempt05_selective_logits_seed17"
APPROVED_RUNTIME_SOURCE_STATUS = {
    "scripts/r3_train_sft.py": " M",
    "scripts/r3_sft_selective_logits.py": "??",
    "scripts/r3_sft_attempt05_executor.py": "??",
    "scripts/r3_sft_job_supervisor.py": "??",
}
FROZEN_ENDPOINT_MANIFEST_RELATIVE_PATH = (
    "docs/evidence/r3_text_reconstructed_20261002/manifests/paired_n20_endpoint_manifest.json"
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    return sha256_bytes(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode())


def call_with_wrapped_static_method(
    owner: type,
    name: str,
    wrapper_factory: Any,
    callback: Any,
) -> Any:
    """Run a callback with a static wrapper around a captured class callable.

    Capture the original bound method before replacement. In particular, do
    not resolve it from ``owner.__dict__`` after installing the wrapper: that
    would call the wrapper again and recurse. Restore the exact original class
    descriptor even when the callback raises.
    """
    had_local = name in owner.__dict__
    local_descriptor = owner.__dict__.get(name)
    original_callable = getattr(owner, name)
    wrapper = wrapper_factory(original_callable)
    if not callable(wrapper):
        raise TypeError(f"wrapper factory for {owner.__name__}.{name} did not return a callable")
    setattr(owner, name, staticmethod(wrapper))
    try:
        return callback()
    finally:
        if had_local:
            setattr(owner, name, local_descriptor)
        else:
            delattr(owner, name)
        restored = getattr(owner, name)
        if (
            (name in owner.__dict__) != had_local
            or (had_local and owner.__dict__.get(name) is not local_descriptor)
            or getattr(restored, "__func__", restored)
            is not getattr(original_callable, "__func__", original_callable)
        ):
            raise RuntimeError(f"{owner.__name__}.{name} descriptor was not restored")


def write_new_json(path: Path, payload: dict[str, Any], *, mode: int = 0o644) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def read_json(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"required regular JSON evidence missing or unsafe: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RuntimeError(f"expected JSON object: {path}")
    return value


def absent(paths: list[Path], what: str) -> None:
    present = [str(path) for path in paths if path.exists() or path.is_symlink()]
    if present:
        raise FileExistsError(f"{what} must be absent; no overwrite/resume/retry: {present}")


def validate_endpoint_completion_artifacts(endpoint_run: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate the evaluator seal's complete file/hash/count chain before sealing it again."""
    seal_path = endpoint_run / "R3_ENDPOINT_SEAL.json"
    summary_path = endpoint_run / "summary.json"
    trajectories_path = endpoint_run / "trajectories.jsonl"
    assistant_outputs_path = endpoint_run / "assistant_outputs.jsonl"
    paths = (seal_path, summary_path, trajectories_path, assistant_outputs_path)
    if any(path.is_symlink() or not path.is_file() for path in paths):
        raise RuntimeError("attempt05 paired endpoint completion evidence is incomplete or unsafe")

    seal = read_json(seal_path)
    summary = read_json(summary_path)
    if (
        seal.get("summary_sha256") != sha256_file(summary_path)
        or seal.get("trajectories_sha256") != sha256_file(trajectories_path)
        or seal.get("assistant_outputs_sha256") != sha256_file(assistant_outputs_path)
    ):
        raise RuntimeError("attempt05 endpoint seal does not bind the exact summary/trajectory/output bytes")

    success_count = summary.get("success_count")
    model_calls = summary.get("model_calls")
    parser_failures = summary.get("parser_failure_count")
    runtime_failures = summary.get("runtime_failure_count")
    timeouts = summary.get("timeout_count")
    success_rate = summary.get("success_rate")
    mean_turns = summary.get("mean_turns")
    summary_checks = {
        "status": summary.get("status") == "R3_SFT_SEED17_FINAL_U15_EVAL_COMPLETE",
        "condition": summary.get("condition") == "R3_SFT_SEED17_FINAL_U15",
        "scope": summary.get("scope") == "R3_TEXT_RECONSTRUCTED_N20_IN_POOL_PAIRED_ENDPOINT",
        "manifest": summary.get("evaluation_manifest_sha256") == EXPECTED_ENDPOINT_MANIFEST_SHA256,
        "completed_trajectories": type(summary.get("completed_trajectories")) is int and summary.get("completed_trajectories") == 40,
        "target_trajectories": type(summary.get("target_trajectories")) is int and summary.get("target_trajectories") == 40,
        "success_count": type(success_count) is int and 0 <= success_count <= 40,
        "model_calls": type(model_calls) is int and 40 <= model_calls <= 40 * 8,
        "parser_failure_count": type(parser_failures) is int and parser_failures >= 0,
        "runtime_failure_count": type(runtime_failures) is int and runtime_failures == 0,
        "timeout_count": type(timeouts) is int and timeouts >= 0,
        "success_rate": (
            isinstance(success_rate, (int, float))
            and math.isfinite(success_rate)
            and type(success_count) is int
            and abs(float(success_rate) - success_count / 40) <= 1e-12
        ),
        "mean_turns": isinstance(mean_turns, (int, float)) and math.isfinite(mean_turns) and 0 <= float(mean_turns) <= 8,
        "optimizer_updates": summary.get("optimizer_updates") == 0,
        "critic_calls": summary.get("critic_calls") == 0,
        "teacher_forwards": summary.get("teacher_forwards") == 0,
        "blind_evaluation_trajectories": summary.get("blind_evaluation_trajectories") == 0,
        "formal_evaluation_trajectories": summary.get("formal_evaluation_trajectories") == 0,
        "terminal_bench_trajectories": summary.get("terminal_bench_trajectories") == 0,
    }
    failed_summary_checks = [name for name, passed in summary_checks.items() if not passed]
    if failed_summary_checks:
        raise RuntimeError(
            "attempt05 paired endpoint summary violates the frozen contract: "
            + ", ".join(failed_summary_checks)
        )

    expected_seal_values = {
        "status": "R3_PAIRED_ENDPOINT_40_OF_40_VALIDATED",
        "condition": "R3_SFT_SEED17_FINAL_U15",
        "paired_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST_SHA256,
        "success_count": success_count,
        "target_trajectories": 40,
        "model_calls": model_calls,
        "parser_failure_count": parser_failures,
        "runtime_failure_count": runtime_failures,
        "timeout_count": timeouts,
        "mean_turns": mean_turns,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
        "terminal_bench_trajectories": 0,
    }
    if any(seal.get(name) != expected for name, expected in expected_seal_values.items()):
        raise RuntimeError("attempt05 endpoint seal counts/identity do not agree with its validated summary")
    return seal, summary


def require_runtime_base() -> None:
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT, check=True,
        capture_output=True, text=True,
    ).stdout.strip()
    if head != BASE_COMMIT:
        raise RuntimeError(f"isolated Protocol187 source worktree must remain at frozen base {BASE_COMMIT}; got {head}")
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=PROJECT_ROOT, check=True, capture_output=True, text=True,
    ).stdout.splitlines()
    validate_runtime_worktree_status(PROJECT_ROOT, status)


def validate_runtime_worktree_status(project_root: Path, status_lines: list[str]) -> dict[str, Any]:
    """Permit only four executable overlays plus one hash-pinned frozen manifest materialization."""
    observed: dict[str, str] = {}
    for line in status_lines:
        if len(line) < 4:
            raise RuntimeError(f"unparseable source worktree status row: {line!r}")
        path = line[3:]
        if " -> " in path:
            raise RuntimeError(f"source worktree rename is not allowed: {line!r}")
        if path in observed:
            raise RuntimeError(f"duplicate source worktree status path: {path}")
        observed[path] = line[:2]
    expected = {
        **APPROVED_RUNTIME_SOURCE_STATUS,
        FROZEN_ENDPOINT_MANIFEST_RELATIVE_PATH: "??",
    }
    if observed != expected:
        raise RuntimeError(
            "source worktree status differs from the exact runtime/evidence allowlists: "
            f"unexpected={sorted(set(observed) - set(expected))}, "
            f"missing={sorted(set(expected) - set(observed))}, "
            f"status_mismatch={sorted(path for path in set(observed) & set(expected) if observed[path] != expected[path])}"
        )
    manifest_path = Path(project_root) / FROZEN_ENDPOINT_MANIFEST_RELATIVE_PATH
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise RuntimeError("frozen paired endpoint manifest materialization is missing or unsafe")
    observed_hash = sha256_file(manifest_path)
    if observed_hash != EXPECTED_FROZEN_ENDPOINT_MANIFEST_SHA256:
        raise RuntimeError("frozen paired endpoint manifest materialization SHA256 mismatch")
    return {
        "status": "R3_PROTOCOL187_RUNTIME_AND_FROZEN_EVIDENCE_ALLOWLIST_PASS",
        "runtime_source_overlay_paths": sorted(APPROVED_RUNTIME_SOURCE_STATUS),
        "frozen_evidence_materialization": FROZEN_ENDPOINT_MANIFEST_RELATIVE_PATH,
        "frozen_evidence_sha256": observed_hash,
    }


def load_modules() -> tuple[Any, Any]:
    for path in (str(PROJECT_ROOT / "src"), str(PROJECT_ROOT / "scripts")):
        if path not in sys.path:
            sys.path.insert(0, path)
    import r3_train_sft
    import r3_eval_endpoint

    return r3_train_sft, r3_eval_endpoint


def configure_modules(trainer: Any, evaluator: Any) -> None:
    trainer.RUN_DIR = RUN_DIR
    trainer.PREFLIGHT = STATUS_DIR / "training_preflight.json"
    trainer.MANIFEST = TRAINING_MANIFEST
    trainer.PROTOCOL187_EXECUTION_MANIFEST = EXECUTION_MANIFEST
    trainer.SFT_ENDPOINT_RUN = ENDPOINT_RUN
    evaluator.SFT_TRAIN_RUN = RUN_DIR
    evaluator.SFT_RUN = ENDPOINT_RUN
    evaluator.STATUS_DIR = STATUS_DIR


def verify_preserved_attempts() -> dict[str, Any]:
    attempt01 = R3_ROOT / "runs/sft_seed17_3epoch/RUN_STARTED.json"
    attempt02_root = R3_ROOT / "runs/sft_attempt02_seed17_3epoch"
    attempt03_root = R3_ROOT / "runs/sft_attempt03_flashattn_seed17_3epoch"
    attempt04_root = R3_ROOT / "runs/sft_attempt04_compiled_rmsnorm_seed17_3epoch"
    paths = [attempt01, attempt02_root / "RUN_STARTED.json", attempt03_root / "RUN_STARTED.json", attempt04_root / "RUN_STARTED.json"]
    if any(path.is_symlink() or not path.is_file() for path in paths):
        raise RuntimeError("one or more immutable R3 attempt RUN_STARTED markers are missing/unsafe")
    observed = {
        "attempt01_run_started_sha256": sha256_file(attempt01),
        "attempt02_run_started_sha256": sha256_file(paths[1]),
        "attempt03_run_started_sha256": sha256_file(paths[2]),
        "attempt04_run_started_sha256": sha256_file(paths[3]),
    }
    expected = {
        "attempt01_run_started_sha256": "4fff90de9c7bbbdf22bbfab1123fadfcea146fb4c84a8870106ea00c70b2f57a",
        "attempt02_run_started_sha256": EXPECTED_ATTEMPT02_RUN_STARTED_SHA256,
        "attempt03_run_started_sha256": EXPECTED_ATTEMPT03_RUN_STARTED_SHA256,
        "attempt04_run_started_sha256": EXPECTED_ATTEMPT04_RUN_STARTED_SHA256,
    }
    if observed != expected:
        raise RuntimeError(f"closed R3 attempt markers changed: {observed}")
    for label, root in (("attempt03", attempt03_root), ("attempt04", attempt04_root)):
        if root.is_symlink() or not root.is_dir():
            raise RuntimeError(f"immutable {label} run root is absent or unsafe")
        files = sorted(
            path.relative_to(root).as_posix()
            for path in root.rglob("*")
            if path.is_file() or path.is_symlink()
        )
        if files != ["RUN_STARTED.json"]:
            raise RuntimeError(f"immutable {label} run root changed: {files}")
    attempt03_status = R3_ROOT / "status_sft_attempt03_flashattn_recheck1"
    launcher_log = attempt03_status / "training_launcher_module.log"
    if launcher_log.is_symlink() or not launcher_log.is_file() or sha256_file(launcher_log) != EXPECTED_ATTEMPT03_LAUNCHER_LOG_SHA256:
        raise RuntimeError("immutable attempt03 launcher log changed or missing")
    ranks = {}
    for name, expected_sha in EXPECTED_ATTEMPT03_RANK_SHAS.items():
        path = attempt03_status / "model_load_attestations" / name
        if path.is_symlink() or not path.is_file() or sha256_file(path) != expected_sha:
            raise RuntimeError(f"immutable attempt03 model-load attestation changed: {name}")
        ranks[name] = expected_sha
    return {**observed, "attempt03_launcher_log_sha256": EXPECTED_ATTEMPT03_LAUNCHER_LOG_SHA256, "attempt03_rank_attestation_sha256": ranks}


def verify_frozen_inputs(trainer: Any) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    require_runtime_base()
    manifest, rows = trainer.load_data()
    binding = trainer.load_protocol187_execution_binding(manifest)
    base_endpoint_hashes = trainer.verify_base_endpoint_evidence()
    if binding.get("base_endpoint_evidence_sha256") != base_endpoint_hashes:
        raise RuntimeError("attempt05 BASE endpoint evidence differs from the frozen Protocol187 binding")
    if (
        sha256_file(TRAINING_MANIFEST) != EXPECTED_ORIGINAL_TRAINING_MANIFEST_SHA256
        or sha256_file(TRAINING_JSONL) != EXPECTED_TRAINING_JSONL_SHA256
        or sha256_file(ENDPOINT_MANIFEST) != EXPECTED_ENDPOINT_MANIFEST_SHA256
        or sha256_file(MODEL_INVENTORY) != EXPECTED_MODEL_INVENTORY_SHA256
        or manifest.get("r3_execution_commit") != BASE_COMMIT
        or len(rows) != 19
        or sum(int(row["action_token_count"]) for row in rows) != 16029
        or canonical_sha(trainer.TRAINING_CONFIG) != EXPECTED_TRAINING_CONFIG_SHA256
    ):
        raise RuntimeError("Protocol187 frozen R3 scientific inputs/config do not match their exact identities")
    if trainer.TRAINING_CONFIG != manifest.get("training_config"):
        raise RuntimeError("Protocol187 changed the frozen scientific training configuration")
    return manifest, rows, binding


def ensure_attempt05_roots_absent() -> None:
    absent([RUN_DIR, ENDPOINT_RUN], "attempt05 training/endpoint roots")


def training_preflight() -> dict[str, Any]:
    if "torch" in sys.modules:
        raise RuntimeError("model-free Protocol187 preflight already imported torch")
    ensure_attempt05_roots_absent()
    absent(
        [
            STATUS_DIR,
            RUN_DIR,
            ENDPOINT_RUN,
            STATUS_DIR / "dispatch_training.claim.json",
            STATUS_DIR / "dispatch_training.tmplog",
            STATUS_DIR / "dispatch_training.result.json",
        ],
        "attempt05 status/dispatch outputs",
    )
    prior = verify_preserved_attempts()
    trainer, evaluator = load_modules()
    configure_modules(trainer, evaluator)
    manifest, rows, execution_binding = verify_frozen_inputs(trainer)
    with redirect_stdout(io.StringIO()):
        trainer.preflight()
    preflight = read_json(trainer.PREFLIGHT)
    if (
        preflight.get("status") != "R3_SFT_MODEL_FREE_PRELAUNCH_PASS"
        or preflight.get("optimizer_updates") != 0
        or preflight.get("model_loads") != 0
        or preflight.get("model_forward_calls") != 0
        or preflight.get("generation_requests") != 0
        or preflight.get("training_config") != trainer.TRAINING_CONFIG
        or preflight.get("training_manifest_sha256") != EXPECTED_ORIGINAL_TRAINING_MANIFEST_SHA256
        or preflight.get("protocol187_execution_manifest_sha256") != sha256_file(EXECUTION_MANIFEST)
    ):
        raise RuntimeError("pinned trainer Protocol187 model-free preflight did not pass")
    if "torch" in sys.modules:
        raise RuntimeError("model-free Protocol187 preflight imported torch")
    binding_path = STATUS_DIR / "attempt_binding.json"
    payload = {
        "status": "R3_SFT_ATTEMPT05_PROTOCOL187_MODEL_FREE_PREFLIGHT_PASS",
        "attempt_id": ATTEMPT_ID,
        "created_utc": utc_now(),
        "host": socket.gethostname(),
        "base_commit": BASE_COMMIT,
        "executor_sha256": sha256_file(Path(__file__).resolve()),
        "job_supervisor_sha256": sha256_file(JOB_SUPERVISOR),
        "protocol187_execution_manifest_sha256": sha256_file(EXECUTION_MANIFEST),
        "protocol187_execution_manifest_canonical_sha256": canonical_sha(execution_binding),
        "original_training_manifest_sha256": sha256_file(TRAINING_MANIFEST),
        "training_jsonl_sha256": sha256_file(TRAINING_JSONL),
        "endpoint_manifest_sha256": sha256_file(ENDPOINT_MANIFEST),
        "base_endpoint_evidence_sha256": trainer.verify_base_endpoint_evidence(),
        "model_inventory_sha256": sha256_file(MODEL_INVENTORY),
        "execution_source_sha256": trainer.execution_source_hashes(),
        "training_config": trainer.TRAINING_CONFIG,
        "training_config_canonical_sha256": canonical_sha(trainer.TRAINING_CONFIG),
        "examples": len(rows),
        "action_label_tokens_per_epoch": sum(int(row["action_token_count"]) for row in rows),
        "optimizer_updates_target": 15,
        "epochs": 3,
        "preserved_attempts": prior,
        "training_preflight_sha256": sha256_file(trainer.PREFLIGHT),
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
    write_new_json(binding_path, payload)
    return payload


def verify_binding(
    trainer: Any,
    *,
    require_output_roots_absent: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    manifest, rows, execution_binding = verify_frozen_inputs(trainer)
    binding = read_json(STATUS_DIR / "attempt_binding.json")
    if (
        binding.get("status") != "R3_SFT_ATTEMPT05_PROTOCOL187_MODEL_FREE_PREFLIGHT_PASS"
        or binding.get("executor_sha256") != sha256_file(Path(__file__).resolve())
        or binding.get("job_supervisor_sha256") != sha256_file(JOB_SUPERVISOR)
        or binding.get("protocol187_execution_manifest_sha256") != sha256_file(EXECUTION_MANIFEST)
        or binding.get("protocol187_execution_manifest_canonical_sha256") != canonical_sha(execution_binding)
        or binding.get("original_training_manifest_sha256") != sha256_file(TRAINING_MANIFEST)
        or binding.get("training_jsonl_sha256") != sha256_file(TRAINING_JSONL)
        or binding.get("endpoint_manifest_sha256") != sha256_file(ENDPOINT_MANIFEST)
        or binding.get("base_endpoint_evidence_sha256") != EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256
        or binding.get("model_inventory_sha256") != sha256_file(MODEL_INVENTORY)
        or binding.get("execution_source_sha256") != trainer.execution_source_hashes()
        or binding.get("training_config") != trainer.TRAINING_CONFIG
        or binding.get("training_root_absent") is not True
        or binding.get("endpoint_root_absent") is not True
    ):
        raise RuntimeError("attempt05 preflight binding changed after qualification")
    if require_output_roots_absent:
        ensure_attempt05_roots_absent()
    return manifest, binding


def launch_audit() -> dict[str, Any]:
    trainer, evaluator = load_modules()
    configure_modules(trainer, evaluator)
    _, binding = verify_binding(trainer)
    with redirect_stdout(io.StringIO()) as captured:
        trainer.launch_audit_only()
    trainer_audit = json.loads(captured.getvalue())
    if (
        trainer_audit.get("status") != "R3_SFT_IMMEDIATE_PRELAUNCH_AUDIT_PASS"
        or trainer_audit.get("optimizer_updates") != 0
        or trainer_audit.get("model_loads") != 0
        or trainer_audit.get("generation_requests") != 0
    ):
        raise RuntimeError("trainer immediate launch audit failed")
    output = {
        "status": "R3_SFT_ATTEMPT05_PROTOCOL187_LAUNCH_AUDIT_PASS",
        "created_utc": utc_now(),
        "executor_sha256": sha256_file(Path(__file__).resolve()),
        "attempt_binding_sha256": sha256_file(STATUS_DIR / "attempt_binding.json"),
        "job_supervisor_sha256": sha256_file(JOB_SUPERVISOR),
        "protocol187_execution_manifest_sha256": sha256_file(EXECUTION_MANIFEST),
        "preserved_attempt_binding_sha256": binding.get("preserved_attempts"),
        "trainer_prelaunch_audit": trainer_audit,
        "trainer_prelaunch_audit_canonical_sha256": canonical_sha(trainer_audit),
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
    path = STATUS_DIR / "training_launch_audit.json"
    write_new_json(path, output)
    return output


def verify_train_run_before_dispatch(
    trainer: Any,
    *,
    require_output_roots_absent: bool = True,
) -> dict[str, Any]:
    _, binding = verify_binding(
        trainer,
        require_output_roots_absent=require_output_roots_absent,
    )
    audit = read_json(STATUS_DIR / "training_launch_audit.json")
    if (
        audit.get("status") != "R3_SFT_ATTEMPT05_PROTOCOL187_LAUNCH_AUDIT_PASS"
        or audit.get("executor_sha256") != sha256_file(Path(__file__).resolve())
        or audit.get("attempt_binding_sha256") != sha256_file(STATUS_DIR / "attempt_binding.json")
        or audit.get("job_supervisor_sha256") != sha256_file(JOB_SUPERVISOR)
    ):
        raise RuntimeError("attempt05 immediate launch audit missing or changed")
    return binding


def _model_load_with_runtime_patch(trainer: Any) -> None:
    import torch
    from transformers import AutoModelForCausalLM
    from transformers.models.qwen3.modeling_qwen3 import Qwen3RMSNorm

    norm_source = Path(__import__("inspect").getsourcefile(Qwen3RMSNorm) or "")
    if not norm_source.is_file() or sha256_file(norm_source) != EXPECTED_RMSNORM_SOURCE_SHA256:
        raise RuntimeError("pinned Qwen3 RMSNorm source hash mismatch")
    original_forward = Qwen3RMSNorm.forward
    compiled_forward = torch.compile(original_forward, fullgraph=True, dynamic=True)
    Qwen3RMSNorm.forward = compiled_forward
    rank_attestation_dir = STATUS_DIR / "model_load_attestations"
    try:
        def loader_wrapper_factory(original_loader: Any) -> Any:
            def checked_loader(*args: Any, **kwargs: Any) -> Any:
                if Qwen3RMSNorm.forward is not compiled_forward:
                    raise RuntimeError("compiled RMSNorm function not active at model load")
                rank = int(os.environ.get("RANK", "-1"))
                checked_kwargs = dict(kwargs)
                requested_backend = checked_kwargs.get("attn_implementation")
                if requested_backend not in (None, "flash_attention_2"):
                    raise RuntimeError(f"conflicting attention backend in pinned loader: {requested_backend}")
                checked_kwargs["attn_implementation"] = "flash_attention_2"
                model = original_loader(*args, **checked_kwargs)
                config = getattr(model, "config", None)
                layers = int(getattr(config, "num_hidden_layers", -1))
                norms = sum(1 for module in model.modules() if isinstance(module, Qwen3RMSNorm))
                if layers != 36 or norms != 73 or not 0 <= rank < 4:
                    raise RuntimeError(
                        f"Qwen3 layer/norm/rank contract mismatch: layers={layers}, norms={norms}, rank={rank}"
                    )
                marker = RUN_DIR / "RUN_STARTED.json"
                if marker.is_symlink() or not marker.is_file():
                    raise RuntimeError("attempt05 RUN_STARTED missing before model-load attestation")
                write_new_json(
                    rank_attestation_dir / f"rank{rank}.json",
                    {
                        "status": "R3_SFT_ATTEMPT05_MODEL_LOAD_PASS",
                        "attempt_id": ATTEMPT_ID,
                        "rank": rank,
                        "world_size": 4,
                        "model_type": getattr(config, "model_type", None),
                        "attention_backend": getattr(config, "_attn_implementation", None),
                        "qwen3_decoder_layers": layers,
                        "qwen3_rmsnorm_module_count": norms,
                        "compiled_rmsnorm": True,
                        "compiled_rmsnorm_source_sha256": sha256_file(norm_source),
                        "run_started_sha256": sha256_file(marker),
                        "model_config_sha256": sha256_file(trainer.MODEL_DIR / "config.json"),
                        "optimizer_updates": 0,
                        "forward_calls_at_model_load": 0,
                        "generation_requests": 0,
                    },
                )
                return model

            return checked_loader

        call_with_wrapped_static_method(
            AutoModelForCausalLM,
            "from_pretrained",
            loader_wrapper_factory,
            trainer.train,
        )
    finally:
        Qwen3RMSNorm.forward = original_forward


def training_child() -> None:
    trainer, evaluator = load_modules()
    configure_modules(trainer, evaluator)
    # Concurrent torchrun ranks may reach this pre-model gate after rank 0 has
    # claimed RUN_DIR. The parent already checked output-root absence before
    # the immutable dispatch claim; children revalidate bindings without
    # treating the newly-created run root as a collision.
    verify_train_run_before_dispatch(trainer, require_output_roots_absent=False)
    _model_load_with_runtime_patch(trainer)


def training_completion() -> dict[str, Any]:
    trainer, evaluator = load_modules()
    configure_modules(trainer, evaluator)
    manifest, rows, execution_binding = verify_frozen_inputs(trainer)
    marker_path = RUN_DIR / "RUN_COMPLETE.json"
    started_path = RUN_DIR / "RUN_STARTED.json"
    updates_path = RUN_DIR / "metrics/update_metrics.jsonl"
    export_path = RUN_DIR / "exports/final_export_manifest.json"
    if any(path.is_symlink() or not path.is_file() for path in (started_path, marker_path, updates_path, export_path)):
        raise RuntimeError("attempt05 training completion/export/update evidence is incomplete")
    started = read_json(started_path)
    marker = read_json(marker_path)
    export = read_json(export_path)
    attempt_binding = read_json(STATUS_DIR / "attempt_binding.json")
    preserved_attempts = verify_preserved_attempts()
    update_rows = [json.loads(line) for line in updates_path.read_text(encoding="utf-8").splitlines() if line]
    expected_complete = {**export, "status": "R3_SFT_15_UPDATES_COMPLETE"}
    if (
        marker != expected_complete
        or started.get("status") != "R3_SFT_RUN_STARTED"
        or started.get("base_commit") != manifest.get("base_commit")
        or started.get("r3_execution_commit") != BASE_COMMIT
        or started.get("runtime_identity") != trainer.runtime_identity()
        or started.get("training_manifest_sha256") != EXPECTED_ORIGINAL_TRAINING_MANIFEST_SHA256
        or started.get("protocol187_execution_manifest_sha256") != sha256_file(EXECUTION_MANIFEST)
        or started.get("protocol187_execution_manifest_canonical_sha256") != canonical_sha(execution_binding)
        or started.get("training_jsonl_sha256") != EXPECTED_TRAINING_JSONL_SHA256
        or started.get("model_config_sha256") != EXPECTED_MODEL_CONFIG_SHA256
        or started.get("model_inventory_sha256") != EXPECTED_MODEL_INVENTORY_SHA256
        or started.get("base_endpoint_evidence_sha256") != EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256
        or started.get("training_config") != trainer.TRAINING_CONFIG
        or marker.get("optimizer_updates") != 15
        or marker.get("training_config") != trainer.TRAINING_CONFIG
        or marker.get("training_manifest_sha256") != EXPECTED_ORIGINAL_TRAINING_MANIFEST_SHA256
        or marker.get("protocol187_execution_manifest_sha256") != sha256_file(EXECUTION_MANIFEST)
        or marker.get("training_jsonl_sha256") != EXPECTED_TRAINING_JSONL_SHA256
        or marker.get("base_model_inventory_sha256") != EXPECTED_MODEL_INVENTORY_SHA256
        or marker.get("base_model_config_sha256") != EXPECTED_MODEL_CONFIG_SHA256
        or marker.get("examples") != 19
        or marker.get("action_label_token_presentations") != 48087
        or started.get("seed") != 17
        or started.get("world_size") != 4
        or started.get("target_optimizer_updates") != 15
        or marker.get("model_calls") != 0
        or marker.get("generation_requests") != 0
        or marker.get("critic_calls") != 0
        or marker.get("teacher_forwards") != 0
        or attempt_binding.get("preserved_attempts") != preserved_attempts
        or len(update_rows) != 15
        or [row.get("update") for row in update_rows] != list(range(1, 16))
        or sum(int(row.get("active_action_tokens", -1)) for row in update_rows) != 48087
        or sum(int(row.get("real_examples", -1)) for row in update_rows) != 57
        or any(row.get("event") != "optimizer_update_complete" for row in update_rows)
        or any(row.get("optimizer_updates") != row.get("update") for row in update_rows)
        or any(not isinstance(row.get("mean_action_token_loss"), (int, float)) for row in update_rows)
    ):
        raise RuntimeError("attempt05 does not satisfy the exact 15-update/48,087-label seal")
    for row in update_rows:
        import math
        if not math.isfinite(float(row["mean_action_token_loss"])):
            raise RuntimeError("attempt05 update loss is non-finite")
    export_dir = RUN_DIR / "exports/final_sft"
    if export.get("export_path") != str(export_dir) or export_dir.is_symlink() or not export_dir.is_dir():
        raise RuntimeError("attempt05 final export root is unsafe or differs from the sealed path")
    export_items = export.get("export_files")
    if not isinstance(export_items, list) or not export_items:
        raise RuntimeError("attempt05 export manifest has no file inventory")
    listed_paths = [str(item.get("path", "")) for item in export_items]
    actual_paths: list[str] = []
    for path in export_dir.rglob("*"):
        if path.is_symlink():
            raise RuntimeError(f"attempt05 export contains a symlink: {path.relative_to(export_dir)}")
        if path.is_file():
            actual_paths.append(path.relative_to(export_dir).as_posix())
    if len(listed_paths) != len(set(listed_paths)) or set(listed_paths) != set(actual_paths):
        raise RuntimeError("attempt05 export file inventory differs from the actual export tree")
    for item in export_items:
        relative = Path(item["path"])
        path = export_dir / relative
        if relative.is_absolute() or ".." in relative.parts or path.is_symlink() or not path.is_file():
            raise RuntimeError(f"attempt05 export file unsafe/missing: {relative}")
        if path.stat().st_size != int(item["bytes"]) or sha256_file(path) != item["sha256"]:
            raise RuntimeError(f"attempt05 export file digest mismatch: {relative}")
    if not (export_dir / "model.safetensors.index.json").is_file():
        raise RuntimeError("attempt05 export lacks safetensors index")
    rank_shas: dict[str, str] = {}
    for rank in range(4):
        path = STATUS_DIR / "model_load_attestations" / f"rank{rank}.json"
        record = read_json(path)
        if (
            record.get("status") != "R3_SFT_ATTEMPT05_MODEL_LOAD_PASS"
            or record.get("rank") != rank
            or record.get("world_size") != 4
            or record.get("attention_backend") != "flash_attention_2"
            or record.get("compiled_rmsnorm_source_sha256") != EXPECTED_RMSNORM_SOURCE_SHA256
            or record.get("qwen3_decoder_layers") != 36
            or record.get("qwen3_rmsnorm_module_count") != 73
            or record.get("run_started_sha256") != sha256_file(started_path)
        ):
            raise RuntimeError(f"attempt05 rank {rank} model-load attestation failed")
        rank_shas[path.name] = sha256_file(path)
    return {
        "status": "R3_SFT_ATTEMPT05_TRAINING_SEALED",
        "attempt_id": ATTEMPT_ID,
        "created_utc": utc_now(),
        "run_started_sha256": sha256_file(started_path),
        "run_complete_sha256": sha256_file(marker_path),
        "update_metrics_sha256": sha256_file(updates_path),
        "final_export_manifest_sha256": sha256_file(export_path),
        "execution_manifest_sha256": sha256_file(EXECUTION_MANIFEST),
        "model_load_attestation_sha256": rank_shas,
        "examples": len(rows),
        "optimizer_updates": 15,
        "action_label_token_presentations": 48087,
        "training_config_canonical_sha256": canonical_sha(trainer.TRAINING_CONFIG),
        "model_calls": 0,
        "generation_requests": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }


def seal_training() -> dict[str, Any]:
    path = STATUS_DIR / "training_completion_seal.json"
    if path.exists() or path.is_symlink():
        raise FileExistsError("attempt05 training seal already exists")
    result = training_completion()
    write_new_json(path, result)
    return result


def verify_cpu_loadability() -> dict[str, Any]:
    seal_path = STATUS_DIR / "training_completion_seal.json"
    seal = read_json(seal_path)
    if seal.get("status") != "R3_SFT_ATTEMPT05_TRAINING_SEALED":
        raise RuntimeError("attempt05 training seal missing before export loadability validation")
    export_dir = RUN_DIR / "exports/final_sft"
    result_path = STATUS_DIR / "final_export_loadability.json"
    if result_path.exists() or result_path.is_symlink():
        raise FileExistsError("attempt05 final export loadability record already exists")
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(export_dir), local_files_only=True, trust_remote_code=False)
    model, loading_info = AutoModelForCausalLM.from_pretrained(
        str(export_dir),
        local_files_only=True,
        trust_remote_code=False,
        torch_dtype=torch.float32,
        low_cpu_mem_usage=True,
        use_safetensors=True,
        output_loading_info=True,
    )
    if any(loading_info.get(key) for key in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs")):
        raise RuntimeError(f"attempt05 export model load reported key errors: {loading_info}")
    config = model.config
    if (
        getattr(config, "model_type", None) != "qwen3"
        or int(getattr(config, "num_hidden_layers", -1)) != 36
        or int(getattr(config, "hidden_size", -1)) != 4096
        or any(parameter.dtype != torch.float32 for parameter in model.parameters())
    ):
        raise RuntimeError("attempt05 exported model config/parameter dtype failed CPU loadability")
    payload = {
        "status": "R3_SFT_ATTEMPT05_EXPORT_CPU_LOADABILITY_PASS",
        "created_utc": utc_now(),
        "training_seal_sha256": sha256_file(seal_path),
        "export_manifest_sha256": sha256_file(RUN_DIR / "exports/final_export_manifest.json"),
        "export_path": str(export_dir),
        "export_config_sha256": sha256_file(export_dir / "config.json"),
        "tokenizer_vocab_size": len(tokenizer),
        "model_type": config.model_type,
        "layers": int(config.num_hidden_layers),
        "hidden_size": int(config.hidden_size),
        "parameter_count": sum(parameter.numel() for parameter in model.parameters()),
        "parameters_fp32": True,
        "device": "cpu",
        "model_forwards": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "endpoint_trajectories": 0,
    }
    del model, tokenizer
    gc.collect()
    if torch.cuda.is_initialized():
        raise RuntimeError("CPU-only export loadability check unexpectedly initialized CUDA")
    write_new_json(result_path, payload)
    return payload


def endpoint_preflight() -> dict[str, Any]:
    training_seal_path = STATUS_DIR / "training_completion_seal.json"
    loadability_path = STATUS_DIR / "final_export_loadability.json"
    if training_seal_path.is_symlink() or not training_seal_path.is_file():
        raise RuntimeError("attempt05 endpoint cannot start before the final U15 training seal")
    if loadability_path.is_symlink() or not loadability_path.is_file():
        raise RuntimeError("attempt05 endpoint cannot start before CPU export loadability PASS")
    loadability = read_json(loadability_path)
    if (
        loadability.get("status") != "R3_SFT_ATTEMPT05_EXPORT_CPU_LOADABILITY_PASS"
        or loadability.get("training_seal_sha256") != sha256_file(training_seal_path)
        or loadability.get("model_forwards") != 0
        or loadability.get("generation_requests") != 0
        or loadability.get("optimizer_updates") != 0
        or loadability.get("endpoint_trajectories") != 0
    ):
        raise RuntimeError("attempt05 CPU export loadability attestation is missing or inconsistent")
    absent([ENDPOINT_RUN], "attempt05 paired endpoint root")
    trainer, evaluator = load_modules()
    configure_modules(trainer, evaluator)
    training_completion()
    core, manifest, entries, rows, report, preflight_path = evaluator.build_preflight(
        "SFT", perform_adapter_probe=False
    )
    if preflight_path.exists() or preflight_path.is_symlink():
        raise FileExistsError(f"attempt05 endpoint preflight path already exists: {preflight_path}")
    if (
        len(entries) != 40
        or len(rows) != 20
        or report.get("target_trajectories") != 40
        or report.get("paired_manifest_sha256") != EXPECTED_ENDPOINT_MANIFEST_SHA256
        or report.get("model_loads") != 0
        or report.get("generation_requests") != 0
    ):
        raise RuntimeError("attempt05 frozen 40-key endpoint model-free preflight failed")
    write_new_json(preflight_path, report)
    payload = {
        "status": "R3_SFT_ATTEMPT05_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS",
        "created_utc": utc_now(),
        "training_seal_sha256": sha256_file(STATUS_DIR / "training_completion_seal.json"),
        "loadability_sha256": sha256_file(loadability_path),
        "evaluator_preflight_sha256": sha256_file(preflight_path),
        "endpoint_manifest_sha256": EXPECTED_ENDPOINT_MANIFEST_SHA256,
        "task_count": len(rows),
        "trajectory_count": len(entries),
        "run_root_absent": True,
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(STATUS_DIR / "endpoint_preflight.json", payload)
    return payload


def safe_job_environment() -> dict[str, str]:
    allowed = (
        "HOME", "PATH", "LANG", "LC_ALL", "LD_LIBRARY_PATH", "CUDA_HOME",
        "CUDA_PATH", "NCCL_SOCKET_IFNAME", "NCCL_IB_DISABLE", "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
    )
    env = {key: os.environ[key] for key in allowed if key in os.environ}
    env["PATH"] = os.environ.get(
        "PATH", "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin:/usr/local/bin:/usr/bin:/bin"
    )
    env["HOME"] = os.environ.get("HOME", str(Path.home()))
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTORCH_CUDA_ALLOC_CONF"] = ALLOCATOR_VALUE
    env["PYTHONPATH"] = os.pathsep.join(
        [str(PROJECT_ROOT / "scripts"), "/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/source", str(PROJECT_ROOT / "src")]
    )
    if os.environ.get("PYTORCH_ALLOC_CONF"):
        raise RuntimeError("unexpected allocator environment conflicts with the frozen attempt05 profile")
    return env


def dispatch_job(stage: str) -> dict[str, Any]:
    if stage not in {"training", "endpoint"}:
        raise ValueError(f"unknown attempt05 job stage: {stage}")
    if stage == "training":
        trainer, evaluator = load_modules()
        configure_modules(trainer, evaluator)
        verify_train_run_before_dispatch(trainer)
        launch_audit_path = STATUS_DIR / "training_dispatch_audit.json"
        absent([launch_audit_path], "attempt05 training dispatch audit")
        with redirect_stdout(io.StringIO()) as captured:
            trainer.launch_audit_only()
        fresh = json.loads(captured.getvalue())
        if fresh.get("optimizer_updates") != 0 or fresh.get("model_loads") != 0:
            raise RuntimeError("fresh training dispatch resource audit was not model-free")
        write_new_json(
            launch_audit_path,
            {
                "status": "R3_SFT_ATTEMPT05_DISPATCH_AUDIT_PASS",
                "created_utc": utc_now(),
                "trainer_audit": fresh,
                "trainer_audit_canonical_sha256": canonical_sha(fresh),
                "model_loads": 0,
                "generation_requests": 0,
                "optimizer_updates": 0,
                "endpoint_trajectories": 0,
            },
        )
        job_id = "r3_sft_attempt05_training_seed17"
        session_name = "r3_sft_attempt05_training_seed17"
        argv = [
            RUNTIME_EXECUTABLE,
            "-m", "torch.distributed.run",
            "--standalone", "--nnodes=1", "--nproc_per_node=4", "--max_restarts=0",
            str(Path(__file__).resolve()), "train-run",
        ]
    else:
        trainer, evaluator = load_modules()
        configure_modules(trainer, evaluator)
        training_completion()
        absent([ENDPOINT_RUN], "attempt05 endpoint root")
        endpoint_gate = read_json(STATUS_DIR / "endpoint_preflight.json")
        loadability = read_json(STATUS_DIR / "final_export_loadability.json")
        if (
            endpoint_gate.get("status") != "R3_SFT_ATTEMPT05_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS"
            or endpoint_gate.get("loadability_sha256") != sha256_file(STATUS_DIR / "final_export_loadability.json")
            or loadability.get("status") != "R3_SFT_ATTEMPT05_EXPORT_CPU_LOADABILITY_PASS"
            or endpoint_gate.get("training_seal_sha256") != sha256_file(STATUS_DIR / "training_completion_seal.json")
        ):
            raise RuntimeError("attempt05 frozen endpoint preflight is missing")
        current_audit = evaluator.live_host_audit(ENDPOINT_RUN)
        if not current_audit.get("gpu_idle") or current_audit.get("disk_free_bytes", 0) < evaluator.DISK_GUARD_BYTES:
            raise RuntimeError("fresh endpoint dispatch GPU/disk audit failed")
        dispatch_audit = STATUS_DIR / "endpoint_dispatch_audit.json"
        write_new_json(
            dispatch_audit,
            {
                "status": "R3_SFT_ATTEMPT05_ENDPOINT_DISPATCH_AUDIT_PASS",
                "created_utc": utc_now(),
                "fresh_host_audit": current_audit,
                "model_loads": 0,
                "generation_requests": 0,
                "optimizer_updates": 0,
                "endpoint_trajectories": 0,
            },
        )
        job_id = "r3_sft_attempt05_endpoint_seed17"
        session_name = "r3_sft_attempt05_endpoint_seed17"
        argv = [RUNTIME_EXECUTABLE, str(Path(__file__).resolve()), "endpoint-run"]

    claim_path = STATUS_DIR / f"{job_id}.claim.json"
    result_path = STATUS_DIR / f"{job_id}.dispatch.json"
    log_path = STATUS_DIR / f"{job_id}.stdout_stderr.log"
    absent([claim_path, result_path, log_path, STATUS_DIR / f"{job_id}.tmux_submission_attempted.json"], f"{stage} one-shot dispatch files")
    env = safe_job_environment()
    claim = {
        "status": "R3_JOB_DISPATCH_CLAIMED",
        "job_id": job_id,
        "session_name": session_name,
        "stage": stage,
        "argv": argv,
        "cwd": str(PROJECT_ROOT),
        "environment": env,
        "environment_sha256": canonical_sha(env),
        "stdout_stderr_log": str(log_path),
        "supervisor_sha256": sha256_file(JOB_SUPERVISOR),
        "dispatch_result_path": str(result_path),
        "training_execution_manifest_sha256": sha256_file(EXECUTION_MANIFEST),
        "training_manifest_sha256": sha256_file(TRAINING_MANIFEST),
        "endpoint_manifest_sha256": sha256_file(ENDPOINT_MANIFEST),
        "created_utc": utc_now(),
        "retry_permitted": False,
        "resume_permitted": False,
    }
    write_new_json(claim_path, claim, mode=0o600)
    # A fresh supervisor import is model-free and its exact bytes are claim-bound.
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
    from r3_sft_job_supervisor import submit_tmux_supervisor
    record = submit_tmux_supervisor(claim_path, JOB_SUPERVISOR)
    return {"status": "R3_SFT_ATTEMPT05_JOB_SUBMITTED", "stage": stage, "claim_sha256": sha256_file(claim_path), "dispatch": record}


def endpoint_child() -> None:
    trainer, evaluator = load_modules()
    configure_modules(trainer, evaluator)
    training_completion()
    evaluator.run_condition("SFT")


def status(stage: str) -> dict[str, Any]:
    if stage == "training":
        job_id = "r3_sft_attempt05_training_seed17"
    elif stage == "endpoint":
        job_id = "r3_sft_attempt05_endpoint_seed17"
    else:
        raise ValueError(stage)
    claim_path = STATUS_DIR / f"{job_id}.claim.json"
    if not claim_path.exists() and not claim_path.is_symlink():
        return {"status": "NOT_DISPATCHED", "stage": stage, "model_activity": "none from this stage"}
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
    from r3_sft_job_supervisor import inspect_claim
    return {"stage": stage, "job": inspect_claim(claim_path)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode",
        choices=("preflight", "launch-audit", "train-run", "seal-training", "loadability", "endpoint-preflight", "dispatch-training", "endpoint-run", "dispatch-endpoint", "seal-endpoint", "status"),
    )
    parser.add_argument("--stage", choices=("training", "endpoint"))
    args = parser.parse_args()
    if args.mode == "preflight":
        result = training_preflight()
    elif args.mode == "launch-audit":
        result = launch_audit()
    elif args.mode == "train-run":
        training_child()
        return
    elif args.mode == "seal-training":
        result = seal_training()
    elif args.mode == "loadability":
        result = verify_cpu_loadability()
    elif args.mode == "endpoint-preflight":
        result = endpoint_preflight()
    elif args.mode == "dispatch-training":
        result = dispatch_job("training")
    elif args.mode == "endpoint-run":
        endpoint_child()
        return
    elif args.mode == "dispatch-endpoint":
        result = dispatch_job("endpoint")
    elif args.mode == "seal-endpoint":
        seal_path = ENDPOINT_RUN / "R3_ENDPOINT_SEAL.json"
        summary_path = ENDPOINT_RUN / "summary.json"
        seal, summary = validate_endpoint_completion_artifacts(ENDPOINT_RUN)
        payload = {
            "status": "R3_SFT_ATTEMPT05_PAIRED_ENDPOINT_SEALED",
            "created_utc": utc_now(),
            "training_seal_sha256": sha256_file(STATUS_DIR / "training_completion_seal.json"),
            "loadability_sha256": sha256_file(STATUS_DIR / "final_export_loadability.json"),
            "endpoint_seal_sha256": sha256_file(seal_path),
            "summary_sha256": sha256_file(summary_path),
            "trajectories_sha256": sha256_file(ENDPOINT_RUN / "trajectories.jsonl"),
            "assistant_outputs_sha256": sha256_file(ENDPOINT_RUN / "assistant_outputs.jsonl"),
            "success_count": summary["success_count"],
            "target_trajectories": 40,
            "completed_trajectories": 40,
            "model_calls": summary["model_calls"],
            "parser_failure_count": summary.get("parser_failure_count"),
            "runtime_failure_count": summary.get("runtime_failure_count"),
            "timeout_count": summary.get("timeout_count"),
            "endpoint_result_scope": "single_seed17_N20_in_pool_text_reconstructed_preliminary",
            "generalization_claim": False,
        }
        write_new_json(STATUS_DIR / "endpoint_completion_seal.json", payload)
        result = payload
    else:
        if args.stage is None:
            parser.error("status requires --stage training|endpoint")
        result = status(args.stage)
    print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
