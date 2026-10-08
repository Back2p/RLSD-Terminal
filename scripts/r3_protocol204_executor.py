#!/usr/bin/env python3
"""Protocol204 fail-closed source gates and one-shot R3 execution controller."""

from __future__ import annotations

import argparse
import importlib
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
import uuid
from typing import Any

from r3_protocol204_contract import (
    DISK_GUARD_BYTES,
    DISK_RESERVE_BYTES,
    ENDPOINT_JOB,
    ENDPOINT_ROOT,
    ENDPOINT_SESSION,
    EXPECTED_HOST,
    P204_SCOPE,
    REPO_ROOT,
    R3_ROOT,
    STATUS_ROOT,
    TRAIN_JOB,
    TRAIN_ROOT,
    TRAIN_SESSION,
    authorization_payload,
    build_claim,
    canonical_sha,
    read_json,
    sha_file,
    validate_authorization,
    validate_binding,
    validate_claim,
    write_new_json,
)
from r3_protocol204_environment import TORCHINDUCTOR_CACHE_DIR, validate_torchinductor_cache_path


PINNED_PYTHON = "/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python"
PROTOCOL = REPO_ROOT / "docs/204_R3_BOOTSTRAP_REVIEW_AND_CONDITIONAL_REPLACEMENT.md"
REVIEW_AUTH = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol204_20261008/REVIEW_AUTHORIZATION.json"
TRAIN_AUTH = STATUS_ROOT / "R3_PROTOCOL204_MODEL_CALL_AUTHORIZED.json"
EXECUTION_BINDING = STATUS_ROOT / "training_execution_binding.json"
AUTH_EVIDENCE_ROOT = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/status/protocol204_20261008"
AUTH_EVIDENCE = AUTH_EVIDENCE_ROOT / "R3_PROTOCOL204_MODEL_CALL_AUTHORIZED.json"
AUTH_BINDING_EVIDENCE = AUTH_EVIDENCE_ROOT / "training_execution_binding.json"
AUTH_SEAL_EVIDENCE = AUTH_EVIDENCE_ROOT / "machine_authorization_seal_attestation.json"
GATE_ROOT = AUTH_EVIDENCE_ROOT / "qualification"
QUALIFICATION_ITERATION_ROOT = GATE_ROOT / "iterations" / "gate_d_prepare_attestation_json_serialization_fix_20261008"
GATE_A = QUALIFICATION_ITERATION_ROOT / "gate_a_source_input_audit.json"
GATE_B = QUALIFICATION_ITERATION_ROOT / "gate_b_model_free_suite_attestation.json"
GATE_B_ATTEMPTS = QUALIFICATION_ITERATION_ROOT / "gate_b_attempts"
GATE_C = QUALIFICATION_ITERATION_ROOT / "gate_c_github_reverse_verification.json"
GATE_D = QUALIFICATION_ITERATION_ROOT / "gate_d_ready_to_train.json"
GATE_D_LOG = QUALIFICATION_ITERATION_ROOT / "gate_d_live_preflight_output.json"
TRAINING_CHILD_PROBE = REPO_ROOT / "tests/probes/r3_protocol204_training_child_probe.py"
SOURCE_REVERSE = QUALIFICATION_ITERATION_ROOT / "source_github_reverse_verification.json"
GATE_D_REVERSE = QUALIFICATION_ITERATION_ROOT / "gate_d_github_reverse_verification.json"
AUTH_REVERSE = QUALIFICATION_ITERATION_ROOT / "authorization_github_reverse_verification.json"
TRAIN_READY = STATUS_ROOT / "READY_TO_TRAIN.json"
ENDPOINT_READY = STATUS_ROOT / "READY_TO_ENDPOINT.json"
TRAIN_CLAIM = STATUS_ROOT / f"{TRAIN_JOB}.claim.json"
ENDPOINT_CLAIM = STATUS_ROOT / f"{ENDPOINT_JOB}.claim.json"
TRAIN_DISPATCH = STATUS_ROOT / f"{TRAIN_JOB}.dispatch.json"
ENDPOINT_DISPATCH = STATUS_ROOT / f"{ENDPOINT_JOB}.dispatch.json"
TRAIN_LOG = STATUS_ROOT / f"{TRAIN_JOB}.stdout_stderr.log"
ENDPOINT_LOG = STATUS_ROOT / f"{ENDPOINT_JOB}.stdout_stderr.log"
TRAIN_SUBMISSION = STATUS_ROOT / f"{TRAIN_JOB}.tmux_submission_attempted.json"
ENDPOINT_SUBMISSION = STATUS_ROOT / f"{ENDPOINT_JOB}.tmux_submission_attempted.json"
P197_SOURCE_PATHS = {
    "p197_executor": "scripts/r3_protocol197_executor.py",
    "p197_trainer": "scripts/r3_train_sft_protocol197.py",
    "p197_environment": "scripts/r3_protocol197_environment.py",
    "p198_binding": "scripts/r3_protocol198_binding.py",
    "p197_supervisor": "scripts/r3_sft_job_supervisor_protocol197.py",
    "p197_endpoint": "scripts/r3_eval_endpoint_protocol197.py",
    "p197_selective_logits": "scripts/r3_sft_selective_logits.py",
    "p197_structure_candidate": "scripts/r3_qwen3_structure_candidate.py",
    "p197_run_root": "scripts/r3_sft_run_root.py",
    "r3_sft_helpers": "src/terminal_rlsd/r3_sft.py",
    "r3_distributed_batch": "src/terminal_rlsd/r3_distributed_batch.py",
    "r3_model_loading": "src/terminal_rlsd/r3_model_loading.py",
}
P204_SOURCE_PATHS = {
    "protocol": str(PROTOCOL.relative_to(REPO_ROOT)),
    "current_task": "codex/CURRENT_TASK.md",
    "review_authorization": str(REVIEW_AUTH.relative_to(REPO_ROOT)),
    "p204_contract": "scripts/r3_protocol204_contract.py",
    "p204_environment": "scripts/r3_protocol204_environment.py",
    "p204_executor": "scripts/r3_protocol204_executor.py",
    "p204_training_adapter": "scripts/r3_train_sft_protocol204.py",
    "p204_contract_tests": "tests/test_r3_protocol204_contract.py",
    "p204_executor_tests": "tests/test_r3_protocol204_executor.py",
    "p204_training_child_probe": "tests/probes/r3_protocol204_training_child_probe.py",
}
SOURCE_PATHS = {**P197_SOURCE_PATHS, **P204_SOURCE_PATHS}
SOURCE_ROOT = REPO_ROOT / "scripts"
TRAIN_MANIFEST = R3_ROOT / "data/training_manifest.json"
TRAIN_JSONL = R3_ROOT / "data/selected19_sft.jsonl"
MODEL_INVENTORY = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/qwen3_8b_model_inventory.json"
ENDPOINT_MANIFEST = REPO_ROOT / "docs/evidence/r3_text_reconstructed_20261002/manifests/paired_n20_endpoint_manifest.json"
P204_ZERO = "0" * 64
P197_SOURCE_BASE_COMMIT = "e680ba41a4a7770f90c4cb39c63750786c2fbe14"
RELATED_PROCESS = re.compile(
    r"(?i)(r3_protocol204_executor\.py|r3_train_sft_protocol204\.py|"
    r"r3_train_sft_protocol197\.py\s+--run|r3_eval_endpoint_protocol197\.py\s+--run-eval|"
    r"r3_sft_job_supervisor_protocol197\.py\s+run-claimed-job|task03_grpo|task04_lr|task04_)"
)


def require_model_free_imports() -> None:
    forbidden = {"torch", "ray", "transformers", "vllm"}.intersection(sys.modules)
    if forbidden:
        raise RuntimeError(f"Protocol204 model-free path imported runtime modules: {sorted(forbidden)}")


def source_hashes() -> dict[str, str]:
    result = {}
    for role, relative in SOURCE_PATHS.items():
        path = REPO_ROOT / relative
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol204 source binding is missing/unsafe: {relative}")
        result[role] = sha_file(path)
    return result


def redacted_environment(environment: dict[str, str]) -> dict[str, str]:
    secret_name = re.compile(r"(?i)(token|password|passwd|secret|credential|authorization|api.?key|private.?key|cookie)")
    return {
        key: ("<redacted>" if secret_name.search(key) else value)
        for key, value in sorted(environment.items())
    }


def load_runtime_modules():
    require_model_free_imports()
    scripts = str(REPO_ROOT / "scripts")
    src = str(REPO_ROOT / "src")
    inserted = []
    for path in (scripts, src):
        if path not in sys.path:
            sys.path.insert(0, path)
            inserted.append(path)
    try:
        p197_executor = importlib.import_module("r3_protocol197_executor")
        trainer, endpoint, supervisor = p197_executor.import_runtime_modules()
        training204 = importlib.import_module("r3_train_sft_protocol204")
    finally:
        for path in inserted:
            sys.path.remove(path)
    for module in (p197_executor, trainer, endpoint, supervisor, training204):
        module_path = Path(module.__file__).resolve()
        if REPO_ROOT not in module_path.parents:
            raise RuntimeError(f"Protocol204 module import escaped exact checkout: {module_path}")
    trainer.RUN_DIR = TRAIN_ROOT
    trainer.PREFLIGHT = STATUS_ROOT / "training_preflight.json"
    trainer.SFT_ENDPOINT_RUN = ENDPOINT_ROOT
    endpoint.REPO_ROOT = REPO_ROOT
    endpoint.R3_ROOT = R3_ROOT
    endpoint.DATA_DIR = R3_ROOT / "data"
    endpoint.TRAIN_MANIFEST = TRAIN_MANIFEST
    endpoint.PAIRED_MANIFEST = ENDPOINT_MANIFEST
    endpoint.MODEL_INVENTORY = MODEL_INVENTORY
    endpoint.STATUS_DIR = STATUS_ROOT
    endpoint.SFT_TRAIN_RUN = TRAIN_ROOT
    endpoint.SFT_RUN = ENDPOINT_ROOT
    endpoint.TASK03_RUNTIME = REPO_ROOT / "docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/runtime"
    endpoint.TASK03_CORE = endpoint.TASK03_RUNTIME / "task03_eval.py"
    endpoint.FROZEN_ADAPTER_DIR = endpoint.TASK03_RUNTIME
    endpoint.FROZEN_OVERLAY = endpoint.TASK03_RUNTIME / "terminal_overlay"
    require_model_free_imports()
    return p197_executor, trainer, endpoint, supervisor, training204


def p198_binding(p197_executor: Any) -> dict[str, Any]:
    if subprocess.run(
        ["git", "branch", "--show-current"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout.strip() != "research/r3-protocol197-recovery":
        raise RuntimeError("Protocol204 must remain on the verified Protocol197 research branch")
    return p197_executor.protocol198_recovery_binding()


def load_frozen_p197_training_data(
    trainer: Any, p197_executor: Any
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """Validate and load frozen P197 inputs without confusing P204 output roots.

    The unchanged P197 loader verifies its historical run/status paths as part of
    the immutable execution binding.  Protocol204 must use separate output
    roots, so restore the pinned P197 path globals only for this validation and
    data read, then restore the P204 bindings even if loading fails.
    """
    p204_paths = {
        "RUN_DIR": TRAIN_ROOT,
        "PREFLIGHT": STATUS_ROOT / "training_preflight.json",
        "SFT_ENDPOINT_RUN": ENDPOINT_ROOT,
    }
    observed_p204_paths = {name: Path(getattr(trainer, name)) for name in p204_paths}
    if observed_p204_paths != p204_paths:
        raise RuntimeError("Protocol204 trainer output-path bindings changed before frozen-input validation")

    p197_paths = {
        "RUN_DIR": Path(p197_executor.RUN_ROOT),
        "PREFLIGHT": Path(p197_executor.STATUS_ROOT) / "training_preflight.json",
        "SFT_ENDPOINT_RUN": Path(p197_executor.ENDPOINT_ROOT),
    }
    previous_paths = {name: getattr(trainer, name) for name in p197_paths}
    try:
        for name, path in p197_paths.items():
            setattr(trainer, name, path)
        manifest, rows = trainer.load_data()
        # trainer.load_data() has already validated this object under the
        # immutable P197 path contract; return it so callers never revalidate
        # P197 after the globals have been restored to P204 output roots.
        binding = json.loads(
            trainer.PROTOCOL197_EXECUTION_MANIFEST.read_text(encoding="utf-8")
        )
        return manifest, rows, binding
    finally:
        for name, path in previous_paths.items():
            setattr(trainer, name, path)


def input_hashes(trainer: Any, p197_executor: Any) -> tuple[dict[str, str], dict[str, Any]]:
    manifest, rows, p197_binding = load_frozen_p197_training_data(trainer, p197_executor)
    endpoint_manifest = p197_executor.read_json(ENDPOINT_MANIFEST)
    if (
        endpoint_manifest.get("status") != "FROZEN_BEFORE_FIRST_R3_MODEL_CALL"
        or endpoint_manifest.get("evaluation", {}).get("scope")
        != "R3_TEXT_RECONSTRUCTED_N20_IN_POOL_PAIRED_ENDPOINT"
    ):
        raise RuntimeError("Protocol204 paired40 endpoint manifest is not the frozen N20 input")
    base_hashes = trainer.verify_base_endpoint_evidence()
    hashes = {
        "training_manifest": sha_file(trainer.MANIFEST),
        "training_jsonl": sha_file(trainer.JSONL),
        "legacy_protocol187_execution_manifest": sha_file(trainer.LEGACY_PROTOCOL187_EXECUTION_MANIFEST),
        "protocol197_execution_manifest": sha_file(trainer.PROTOCOL197_EXECUTION_MANIFEST),
        "protocol197_execution_binding_canonical": trainer.canonical_sha(p197_binding),
        "model_inventory": sha_file(trainer.MODEL_INVENTORY),
        "model_config": sha_file(trainer.MODEL_DIR / "config.json"),
        "paired_endpoint_manifest": sha_file(ENDPOINT_MANIFEST),
        "base_endpoint_summary": sha_file(trainer.BASE_ENDPOINT_SUMMARY),
        "base_endpoint_seal": sha_file(trainer.BASE_ENDPOINT_SEAL),
        "base_endpoint_trajectories": base_hashes["trajectories"],
        "base_endpoint_assistant_outputs": base_hashes["assistant_outputs"],
    }
    payload = {
        "training_examples": len(rows),
        "action_tokens_per_epoch": sum(int(row["action_token_count"]) for row in rows),
        "training_config": trainer.TRAINING_CONFIG,
        "model_path": str(trainer.MODEL_DIR),
        "model_inventory_sha256": hashes["model_inventory"],
        "model_config_sha256": hashes["model_config"],
        "endpoint_scope": endpoint_manifest["evaluation"]["scope"],
        "endpoint_entries": len(endpoint_manifest.get("entries", [])),
        "base_endpoint_evidence_sha256": base_hashes,
        "p198_recovery_binding": p198_binding(p197_executor),
    }
    if len(rows) != 19 or payload["action_tokens_per_epoch"] != 16029:
        raise RuntimeError("Protocol204 frozen selected19 input dimensions changed")
    if trainer.TRAINING_CONFIG != {
        "seed": 17,
        "epochs": 3,
        "global_batch_examples": 4,
        "gradient_accumulation_steps": 1,
        "optimizer": "AdamW",
        "learning_rate": 1e-6,
        "learning_rate_schedule": "constant",
        "betas": [0.9, 0.999],
        "epsilon": 1e-8,
        "weight_decay": 0.0,
        "max_grad_norm": 1.0,
        "parameter_and_optimizer_state_dtype": "float32",
        "forward_backward_compute_dtype": "bfloat16",
        "gradient_reduce_dtype": "bfloat16",
        "gradient_upcast_before_optimizer_step": True,
        "fsdp_sharding": "FULL_SHARD",
        "fsdp_cpu_offload": True,
        "gradient_checkpointing": True,
        "loss": "causal_next_token_action_only_cross_entropy_global_active_token_mean",
        "sequence_packing": False,
        "sequence_truncation": False,
        "intermediate_checkpoints": False,
        "final_checkpoint_update": 15,
    }:
        raise RuntimeError("Protocol204 training config differs from the frozen P197 scientific contract")
    return hashes, payload


def process_inventory(proc_root: Path = Path("/proc"), own_pid: int | None = None) -> list[dict[str, Any]]:
    own_pid = os.getpid() if own_pid is None else own_pid
    found = []
    for entry in proc_root.iterdir():
        if not entry.name.isdigit() or int(entry.name) == own_pid:
            continue
        try:
            command = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", errors="replace").strip()
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        if RELATED_PROCESS.search(command):
            found.append({"pid": int(entry.name), "command": command[:1200]})
    return found


def live_host_audit(stage: str) -> dict[str, Any]:
    host = socket.gethostname()
    if host != EXPECTED_HOST:
        raise RuntimeError(f"Protocol204 expected host {EXPECTED_HOST}, observed {host}")
    gpu_result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,name,memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, timeout=20, check=True,
    )
    gpus = []
    for line in gpu_result.stdout.splitlines():
        columns = [item.strip() for item in line.split(",")]
        if len(columns) != 4:
            raise RuntimeError(f"Protocol204 cannot parse GPU inventory row: {line!r}")
        gpus.append({"index": int(columns[0]), "name": columns[1], "memory_used_mib": int(columns[2]), "utilization_percent": int(columns[3])})
    if len(gpus) != 8 or [row["index"] for row in gpus] != list(range(8)):
        raise RuntimeError(f"Protocol204 requires exactly eight ordered GPUs: {gpus}")
    if any("4090" not in row["name"] or row["memory_used_mib"] != 0 or row["utilization_percent"] > 5 for row in gpus):
        raise RuntimeError(f"Protocol204 fresh GPU idle gate failed: {gpus}")
    processes = process_inventory()
    if processes:
        raise RuntimeError(f"Protocol204 relevant process gate failed: {processes}")
    disk = shutil.disk_usage("/mnt/data")
    projected = disk.free - DISK_RESERVE_BYTES
    if projected < DISK_GUARD_BYTES:
        raise RuntimeError(f"Protocol204 disk guard failed: free={disk.free}, projected={projected}")
    training_root_absent = not (TRAIN_ROOT.exists() or TRAIN_ROOT.is_symlink())
    endpoint_root_absent = not (ENDPOINT_ROOT.exists() or ENDPOINT_ROOT.is_symlink())
    if stage == "training":
        for root in (TRAIN_ROOT, ENDPOINT_ROOT):
            if root.exists() or root.is_symlink():
                raise FileExistsError(f"Protocol204 output root already exists: {root}")
    elif stage == "endpoint":
        if not TRAIN_ROOT.is_dir() or TRAIN_ROOT.is_symlink():
            raise RuntimeError("Protocol204 endpoint stage requires the completed training root")
        if ENDPOINT_ROOT.exists() or ENDPOINT_ROOT.is_symlink():
            raise FileExistsError(f"Protocol204 endpoint root already exists: {ENDPOINT_ROOT}")
    else:
        raise ValueError(stage)
    return {
        "host": host,
        "gpus": gpus,
        "related_processes": processes,
        "disk_free_bytes": disk.free,
        "disk_reserve_bytes": DISK_RESERVE_BYTES,
        "disk_projected_free_bytes": projected,
        "disk_guard_bytes": DISK_GUARD_BYTES,
        "training_root_absent": training_root_absent,
        "endpoint_root_absent": endpoint_root_absent,
    }


def safe_parent_environment(p197_executor: Any) -> dict[str, str]:
    environment = p197_executor.safe_job_environment()
    environment["TORCHINDUCTOR_CACHE_DIR"] = TORCHINDUCTOR_CACHE_DIR
    environment["R3_PROTOCOL204_STAGE"] = "training"
    return environment


def dispatch_spec(stage: str, authorization_sha256: str, binding_sha256: str, p197_executor: Any) -> dict[str, Any]:
    jobs = {
        "training": (TRAIN_JOB, TRAIN_SESSION, TRAIN_CLAIM, TRAIN_DISPATCH, TRAIN_LOG, TRAIN_SUBMISSION),
        "endpoint": (ENDPOINT_JOB, ENDPOINT_SESSION, ENDPOINT_CLAIM, ENDPOINT_DISPATCH, ENDPOINT_LOG, ENDPOINT_SUBMISSION),
    }
    if stage not in jobs:
        raise ValueError(stage)
    job_id, session, claim_path, dispatch_path, log_path, submission_path = jobs[stage]
    environment = safe_parent_environment(p197_executor)
    environment.update({
        "R3_PROTOCOL204_STAGE": stage,
        "R3_PROTOCOL204_JOB_ID": job_id,
        "R3_PROTOCOL204_CLAIM_PATH": str(claim_path),
        "R3_PROTOCOL204_AUTHORIZATION_SHA256": authorization_sha256,
        "R3_PROTOCOL204_EXECUTION_BINDING_SHA256": binding_sha256,
    })
    argv = (
        [PINNED_PYTHON, "-m", "torch.distributed.run", "--standalone", "--nnodes=1", "--nproc_per_node=8", "--max_restarts=0", str(Path(__file__).resolve()), "training-child"]
        if stage == "training"
        else [PINNED_PYTHON, str(Path(__file__).resolve()), "endpoint-child"]
    )
    return {
        "stage": stage,
        "job_id": job_id,
        "session_name": session,
        "argv": argv,
        "cwd": str(REPO_ROOT),
        "environment": environment,
        "claim_path": claim_path,
        "dispatch_path": dispatch_path,
        "log_path": log_path,
        "submission_path": submission_path,
        "supervisor_path": p197_executor.SUPERVISOR_PATH,
    }


def normalized_dispatch_template(spec: dict[str, Any]) -> dict[str, Any]:
    value = {key: spec[key] for key in ("stage", "job_id", "session_name", "argv", "cwd", "environment")}
    # Environment is nested and otherwise aliases the production dispatch spec.
    # Redacting the template must never mutate the exact environment sent to a child.
    value["environment"] = dict(spec["environment"])
    value["claim_path"] = str(spec["claim_path"])
    value["dispatch_path"] = str(spec["dispatch_path"])
    value["log_path"] = str(spec["log_path"])
    value["submission_path"] = str(spec["submission_path"])
    value["supervisor_path"] = str(spec["supervisor_path"])
    value["environment"]["R3_PROTOCOL204_AUTHORIZATION_SHA256"] = "<AUTHORIZATION_SHA256>"
    value["environment"]["R3_PROTOCOL204_EXECUTION_BINDING_SHA256"] = "<EXECUTION_BINDING_SHA256>"
    return value


def verify_github_record(path: Path, expected_status: str, expected_paths: set[str]) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"Protocol204 GitHub reverse-verification record missing/unsafe: {path}")
    record = read_json(path)
    branch = subprocess.run(
        ["git", "branch", "--show-current"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    verified = record.get("verified_commit")
    expected_list = sorted(expected_paths)
    if (
        record.get("status") != expected_status
        or record.get("repository") != "git@github.com:Back2p/RLSD-Terminal.git"
        or record.get("branch") != "research/r3-protocol197-recovery"
        or branch != "research/r3-protocol197-recovery"
        or record.get("file_paths") != expected_list
        or not isinstance(verified, str)
        or len(verified) != 40
        or not record.get("file_sha256")
        or set(record["file_sha256"]) != expected_paths
    ):
        raise RuntimeError(f"Protocol204 GitHub reverse-verification identity mismatch: {path}")
    if subprocess.run(["git", "merge-base", "--is-ancestor", verified, head], cwd=REPO_ROOT, check=False).returncode != 0:
        raise RuntimeError("Protocol204 reverse-verified commit is not an ancestor of current HEAD")
    observed = {}
    for relative in expected_list:
        local = REPO_ROOT / relative
        if local.is_symlink() or not local.is_file():
            raise RuntimeError(f"Protocol204 reverse-verified file is missing/unsafe: {relative}")
        raw = local.read_bytes()
        remote = subprocess.run(["git", "show", f"{verified}:{relative}"], cwd=REPO_ROOT, capture_output=True, check=False)
        head_blob = subprocess.run(["git", "show", f"HEAD:{relative}"], cwd=REPO_ROOT, capture_output=True, check=False)
        digest = __import__("hashlib").sha256(raw).hexdigest()
        if remote.returncode or head_blob.returncode or remote.stdout != raw or head_blob.stdout != raw or record["file_sha256"].get(relative) != digest:
            raise RuntimeError(f"Protocol204 GitHub reverse-verified bytes differ: {relative}")
        observed[relative] = digest
    record_path = path.relative_to(REPO_ROOT).as_posix()
    committed_record = subprocess.run(["git", "show", f"HEAD:{record_path}"], cwd=REPO_ROOT, capture_output=True, check=False)
    if committed_record.returncode or committed_record.stdout != path.read_bytes():
        raise RuntimeError("Protocol204 reverse-verification record itself is not committed")
    return {"verified_commit": verified, "file_sha256": observed}


def require_source_reverse_verification() -> dict[str, Any]:
    attempt_files = gate_b_attempt_file_paths()
    gate_b = read_json(GATE_B)
    successful_relative = gate_b.get("successful_attempt_output_relative")
    if not isinstance(successful_relative, str):
        raise RuntimeError("Protocol204 Gate B does not bind its successful attempt output")
    successful_output = REPO_ROOT / successful_relative
    if (
        GATE_B_ATTEMPTS not in successful_output.parents
        or successful_output.relative_to(REPO_ROOT).as_posix() not in attempt_files
        or successful_output.is_symlink()
        or not successful_output.is_file()
    ):
        raise RuntimeError("Protocol204 Gate B successful attempt output is outside its safe attempt tree")
    if sha_file(successful_output) != gate_b.get("successful_attempt_output_sha256"):
        raise RuntimeError("Protocol204 Gate B successful attempt output hash differs from its PASS record")
    successful_record = read_json(successful_output)
    successful_summary = successful_record.get("summary", {})
    if (
        successful_record.get("status") != "R3_PROTOCOL204_GATE_B_ATTEMPT_FINISHED"
        or successful_record.get("gate_result") != "PASS"
        or successful_record.get("sources_unchanged_during_attempt") is not True
        or successful_record.get("attempt_id") != gate_b.get("successful_attempt_id")
        or successful_record.get("source_bindings_after") != gate_b.get("source_bindings")
        or successful_record.get("attempt_binding", {}).get("source_bindings") != gate_b.get("source_bindings")
        or successful_record.get("returncode") != 0
        or not isinstance(successful_summary.get("passed"), int)
        or successful_summary.get("passed", 0) < 1
        or successful_summary.get("skipped") != 0
        or successful_summary.get("failed") != 0
        or successful_summary.get("errors") != 0
    ):
        raise RuntimeError("Protocol204 Gate B referenced pytest attempt is not a full zero-skip PASS")
    started_path = successful_output.parent / "attempt_started.json"
    if (
        started_path.relative_to(REPO_ROOT).as_posix() not in attempt_files
        or sha_file(started_path) != gate_b.get("successful_attempt_started_sha256")
        or successful_record.get("attempt_started_sha256") != gate_b.get("successful_attempt_started_sha256")
    ):
        raise RuntimeError("Protocol204 Gate B successful attempt start record is absent or hash-mismatched")
    started_record = read_json(started_path)
    if (
        started_record.get("status") != "R3_PROTOCOL204_GATE_B_ATTEMPT_STARTED"
        or started_record.get("attempt_id") != gate_b.get("successful_attempt_id")
        or started_record.get("attempt_binding_sha256") != canonical_sha(started_record.get("attempt_binding"))
        or successful_record.get("attempt_binding") != started_record.get("attempt_binding")
    ):
        raise RuntimeError("Protocol204 Gate B successful attempt start/output binding is inconsistent")
    expected = {
        *SOURCE_PATHS.values(),
        GATE_A.relative_to(REPO_ROOT).as_posix(),
        GATE_B.relative_to(REPO_ROOT).as_posix(),
        *attempt_files,
    }
    return verify_github_record(SOURCE_REVERSE, "R3_PROTOCOL204_SOURCE_GITHUB_REVERSE_VERIFIED", expected)


def gate_b_attempt_file_paths() -> set[str]:
    if GATE_B_ATTEMPTS.is_symlink() or not GATE_B_ATTEMPTS.is_dir():
        raise RuntimeError("Protocol204 Gate B attempt evidence tree is missing or unsafe")
    observed: set[str] = set()
    for path in GATE_B_ATTEMPTS.rglob("*"):
        if path.is_symlink():
            raise RuntimeError(f"Protocol204 Gate B attempt evidence contains a symlink: {path}")
        if path.is_file():
            observed.add(path.relative_to(REPO_ROOT).as_posix())
        elif not path.is_dir():
            raise RuntimeError(f"Protocol204 Gate B attempt evidence contains a non-regular entry: {path}")
    if not observed:
        raise RuntimeError("Protocol204 Gate B attempt evidence tree is empty")
    return observed


def gate_d_probe_relative_paths(probe_root: Path) -> set[str]:
    root_relative = probe_root.relative_to(REPO_ROOT).as_posix()
    expected = {
        f"{root_relative}/launcher_probe_process_log.json",
        f"{root_relative}/probe_summary.json",
    }
    for case in ("valid", "tampered_env"):
        case_root = f"{root_relative}/cases/{case}"
        expected.add(f"{case_root}/expected_child_environment.json")
        expected.add(f"{case_root}/torchrun.stdout_stderr.log.json")
        expected.add(f"{case_root}/model-placeholder/config.json")
        expected.add(f"{case_root}/training-placeholder/RUN_STARTED.json")
        expected.update(f"{case_root}/rank{rank}.probe.json" for rank in range(8))
        if case == "valid":
            expected.add(f"{case_root}/protocol197_execution_manifest.json")
            expected.update(f"{case_root}/loader_boundary_rank{rank}.json" for rank in range(8))
            expected.update(
                f"{case_root}/status-placeholder/model_load_attestations/rank{rank}.json"
                for rank in range(8)
            )
            expected.add(f"{case_root}/paired_manifest.json")
            expected.add(f"{case_root}/base_endpoint_summary.json")
            expected.add(f"{case_root}/base_endpoint_seal.json")
            expected.add(f"{case_root}/status-placeholder/training.claim.json")
            expected.add(f"{case_root}/status-placeholder/training.authorization.json")
            expected.add(f"{case_root}/status-placeholder/training.execution_binding.json")
    return expected


def verify_gate_d_probe_tree(probe_root: Path) -> set[str]:
    expected = gate_d_probe_relative_paths(probe_root)
    expected_local = {Path(path).relative_to(probe_root.relative_to(REPO_ROOT)).as_posix() for path in expected}
    observed: set[str] = set()
    for path in probe_root.rglob("*"):
        if path.is_symlink():
            raise RuntimeError(f"Protocol204 Gate D probe evidence contains a symlink: {path}")
        if path.is_file():
            observed.add(path.relative_to(probe_root).as_posix())
        elif not path.is_dir():
            raise RuntimeError(f"Protocol204 Gate D probe evidence contains a non-regular entry: {path}")
    if observed != expected_local:
        raise RuntimeError(
            f"Protocol204 Gate D probe evidence inventory mismatch: "
            f"missing={sorted(expected_local - observed)}, unexpected={sorted(observed - expected_local)}"
        )
    return expected


def require_gate_d_reverse_verification() -> dict[str, Any]:
    gate_d = read_json(GATE_D)
    relative_root = gate_d.get("probe_root_relative")
    if not isinstance(relative_root, str):
        raise RuntimeError("Protocol204 Gate D does not bind its retained training-child probe root")
    probe_root = REPO_ROOT / relative_root
    if GATE_ROOT not in probe_root.parents or probe_root.is_symlink():
        raise RuntimeError("Protocol204 Gate D probe root is outside its sealed qualification tree")
    if GATE_ROOT not in probe_root.parents:
        raise RuntimeError("Protocol204 Gate D probe evidence path is outside qualification root")
    expected = {
        GATE_A.relative_to(REPO_ROOT).as_posix(),
        GATE_B.relative_to(REPO_ROOT).as_posix(),
        GATE_C.relative_to(REPO_ROOT).as_posix(),
        SOURCE_REVERSE.relative_to(REPO_ROOT).as_posix(),
        *gate_b_attempt_file_paths(),
        GATE_D.relative_to(REPO_ROOT).as_posix(),
        GATE_D_LOG.relative_to(REPO_ROOT).as_posix(),
        *gate_d_probe_relative_paths(probe_root),
    }
    return verify_github_record(GATE_D_REVERSE, "R3_PROTOCOL204_GATE_D_GITHUB_REVERSE_VERIFIED", expected)


def _git_bytes(revision: str, relative_path: str) -> bytes:
    result = subprocess.run(
        ["git", "show", f"{revision}:{relative_path}"], cwd=REPO_ROOT,
        capture_output=True, check=False,
    )
    if result.returncode:
        raise RuntimeError(f"Protocol204 cannot read frozen Git blob {revision}:{relative_path}")
    return result.stdout


def source_delta_unexpected_paths(diff_rows: list[str]) -> list[str]:
    allowlisted_paths = set(SOURCE_PATHS.values()) | {"codex/CURRENT_TASK.md"}
    evidence_prefix = AUTH_EVIDENCE_ROOT.relative_to(REPO_ROOT).as_posix() + "/"
    unexpected = []
    for row in diff_rows:
        fields = row.split("\t")
        if len(fields) != 2:
            unexpected.append(row)
            continue
        relative_path = fields[1]
        if relative_path not in allowlisted_paths and not relative_path.startswith(evidence_prefix):
            unexpected.append(row)
    return unexpected


def write_gate_a() -> dict[str, Any]:
    if GATE_A.exists() or GATE_A.is_symlink():
        raise FileExistsError("Protocol204 Gate A evidence already exists; refusing overwrite")
    require_model_free_imports()
    p197_executor, trainer, _, _, _ = load_runtime_modules()
    history_binding = p198_binding(p197_executor)
    inputs, input_summary = input_hashes(trainer, p197_executor)
    p197_source_hashes = {}
    for role, relative in P197_SOURCE_PATHS.items():
        local = REPO_ROOT / relative
        if local.is_symlink() or not local.is_file() or local.read_bytes() != _git_bytes(P197_SOURCE_BASE_COMMIT, relative):
            raise RuntimeError(f"Protocol204 Gate A found a changed P197-pinned source: {relative}")
        p197_source_hashes[role] = sha_file(local)
    diff = subprocess.run(
        ["git", "diff", "--name-status", f"{P197_SOURCE_BASE_COMMIT}...HEAD"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    unexpected = source_delta_unexpected_paths(diff)
    if unexpected:
        raise RuntimeError(f"Protocol204 Gate A source delta has non-allowlisted paths: {unexpected}")
    if any(path.exists() or path.is_symlink() for path in (
        TRAIN_ROOT, ENDPOINT_ROOT, TRAIN_AUTH, EXECUTION_BINDING, TRAIN_CLAIM,
        ENDPOINT_CLAIM,
    )):
        raise RuntimeError("Protocol204 Gate A found a runtime authorization, claim, or run root")
    payload = {
        "status": "R3_PROTOCOL204_GATE_A_SOURCE_INPUT_PASS",
        "protocol": "Protocol204",
        "branch": "research/r3-protocol197-recovery",
        "head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.strip(),
        "p197_source_base_commit": P197_SOURCE_BASE_COMMIT,
        "p197_pinned_source_sha256": p197_source_hashes,
        "p204_source_sha256": source_hashes(),
        "frozen_input_sha256": inputs,
        "frozen_input_summary": input_summary,
        "protocol198_recovery_binding": history_binding,
        "training_config": trainer.TRAINING_CONFIG,
        "source_delta_name_status": diff,
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    GATE_A.parent.mkdir(parents=True, exist_ok=True)
    write_new_json(GATE_A, payload)
    return payload


def write_gate_b() -> dict[str, Any]:
    if GATE_B.exists() or GATE_B.is_symlink():
        raise FileExistsError("Protocol204 Gate B evidence already exists; refusing overwrite")
    require_model_free_imports()
    if source_hashes() != read_json(GATE_A).get("p204_source_sha256"):
        raise RuntimeError("Protocol204 Gate B source bytes differ from Gate A")
    test_paths = sorted(str(path.relative_to(REPO_ROOT)) for path in (REPO_ROOT / "tests").glob("test_r3_protocol*.py"))
    if not test_paths or not {"tests/test_r3_protocol204_contract.py", "tests/test_r3_protocol204_executor.py"}.issubset(test_paths):
        raise RuntimeError("Protocol204 full model-free protocol test discovery is incomplete")
    argv = [PINNED_PYTHON, "-m", "pytest", "-q", "--disable-warnings", "--maxfail=1", *test_paths]
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    if GATE_ROOT.is_symlink() or not GATE_ROOT.is_dir():
        raise RuntimeError("Protocol204 Gate B qualification root must already be a real directory")
    cursor = GATE_B_ATTEMPTS
    while cursor != cursor.parent:
        if cursor.is_symlink():
            raise RuntimeError(f"Protocol204 Gate B evidence path traverses a symlink: {cursor}")
        cursor = cursor.parent
    GATE_B_ATTEMPTS.mkdir(exist_ok=True)
    attempt_id = f"attempt_{time.time_ns()}_{uuid.uuid4().hex[:12]}"
    attempt_dir = GATE_B_ATTEMPTS / attempt_id
    attempt_dir.mkdir(exist_ok=False)
    attempt_output = attempt_dir / "pytest_output.json"
    attempt_started = attempt_dir / "attempt_started.json"
    attempt_binding = {
        "protocol": "Protocol204",
        "argv": argv,
        "cwd": str(REPO_ROOT),
        "environment_sha256": canonical_sha(environment),
        "environment_redacted": redacted_environment(environment),
        "test_paths": test_paths,
        "source_bindings": source_hashes(),
    }
    write_new_json(attempt_started, {
        "status": "R3_PROTOCOL204_GATE_B_ATTEMPT_STARTED",
        "attempt_id": attempt_id,
        "attempt_binding": attempt_binding,
        "attempt_binding_sha256": canonical_sha(attempt_binding),
        "started_unix_ns": time.time_ns(),
    })

    def output_text(value: Any) -> str:
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return "" if value is None else str(value)

    try:
        result = subprocess.run(
            argv, cwd=REPO_ROOT, env=environment, capture_output=True,
            text=True, timeout=1800, check=False,
        )
    except subprocess.TimeoutExpired as error:
        timeout_output = {
            "status": "R3_PROTOCOL204_GATE_B_ATTEMPT_TIMEOUT",
            "attempt_id": attempt_id,
            "attempt_started_sha256": sha_file(attempt_started),
            "attempt_binding": attempt_binding,
            "timeout_seconds": 1800,
            "stdout": output_text(error.stdout),
            "stderr": output_text(error.stderr),
        }
        write_new_json(attempt_output, timeout_output)
        raise RuntimeError(
            f"Protocol204 Gate B timed out; immutable attempt evidence retained at {attempt_output}"
        ) from error
    except Exception as error:
        failure_output = {
            "status": "R3_PROTOCOL204_GATE_B_ATTEMPT_LAUNCH_ERROR",
            "attempt_id": attempt_id,
            "attempt_started_sha256": sha_file(attempt_started),
            "attempt_binding": attempt_binding,
            "exception_type": type(error).__name__,
            "exception": str(error),
        }
        write_new_json(attempt_output, failure_output)
        raise RuntimeError(
            f"Protocol204 Gate B could not launch pytest; immutable attempt evidence retained at {attempt_output}"
        ) from error

    output = {
        "status": "R3_PROTOCOL204_GATE_B_ATTEMPT_FINISHED",
        "attempt_id": attempt_id,
        "attempt_started_sha256": sha_file(attempt_started),
        "attempt_binding": attempt_binding,
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }
    source_bindings_after = source_hashes()
    output["source_bindings_after"] = source_bindings_after
    sources_unchanged = source_bindings_after == attempt_binding["source_bindings"]
    output["sources_unchanged_during_attempt"] = sources_unchanged
    summaries = re.findall(r"(?m)^(\d+) passed(?:, (\d+) skipped)?(?:, (\d+) failed)?(?:, (\d+) error)?\b", result.stdout.strip())
    gate_pass = sources_unchanged and bool(summaries) and result.returncode == 0 and all(
        int(value or 0) == 0 for value in summaries[-1][1:]
    )
    output["gate_result"] = "PASS" if gate_pass else ("FAIL" if summaries else "UNPARSED")
    if summaries:
        output["summary"] = {
            "passed": int(summaries[-1][0]),
            "skipped": int(summaries[-1][1] or 0),
            "failed": int(summaries[-1][2] or 0),
            "errors": int(summaries[-1][3] or 0),
        }
    write_new_json(attempt_output, output)
    if not summaries:
        raise RuntimeError(f"Protocol204 Gate B could not parse the full pytest summary; attempt retained at {attempt_output}")
    if not sources_unchanged:
        raise RuntimeError(f"Protocol204 source files changed during Gate B; attempt retained at {attempt_output}")
    passed, skipped, failed, errors = (int(value or 0) for value in summaries[-1])
    if not gate_pass or skipped != 0 or failed != 0 or errors != 0:
        raise RuntimeError(
            f"Protocol204 Gate B did not pass with zero skips: passed={passed}, skipped={skipped}, "
            f"failed={failed}, errors={errors}; attempt retained at {attempt_output}"
        )
    payload = {
        "status": "R3_PROTOCOL204_GATE_B_MODEL_FREE_SUITE_PASS",
        "protocol": "Protocol204",
        "argv": argv,
        "python": PINNED_PYTHON,
        "test_paths": test_paths,
        "source_bindings": source_bindings_after,
        "successful_attempt_id": attempt_id,
        "successful_attempt_output_relative": str(attempt_output.relative_to(REPO_ROOT)),
        "successful_attempt_output_sha256": sha_file(attempt_output),
        "successful_attempt_started_sha256": sha_file(attempt_started),
        "returncode": result.returncode,
        "test_count_passed": passed,
        "skipped": skipped,
        "failed": failed,
        "errors": errors,
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(GATE_B, payload)
    return payload


def write_gate_c() -> dict[str, Any]:
    if GATE_C.exists() or GATE_C.is_symlink():
        raise FileExistsError("Protocol204 Gate C evidence already exists; refusing overwrite")
    verified = require_source_reverse_verification()
    payload = {
        "status": "R3_PROTOCOL204_GATE_C_GITHUB_REVERSE_VERIFIED",
        "protocol": "Protocol204",
        "source_reverse_verification_sha256": sha_file(SOURCE_REVERSE),
        "verified_commit": verified["verified_commit"],
        "source_file_sha256": verified["file_sha256"],
        "model_loads": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    GATE_C.parent.mkdir(parents=True, exist_ok=True)
    write_new_json(GATE_C, payload)
    return payload


def json_safe_audit_value(value: Any) -> Any:
    """Normalize Path values in diagnostic snapshots without lossy fallback."""
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise TypeError("Protocol204 audit dictionaries must have string keys")
        return {key: json_safe_audit_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe_audit_value(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"Protocol204 audit snapshot has unsupported value type: {type(value).__name__}")


def prepare(
    stage: str,
    *,
    authorization_sha256: str = P204_ZERO,
    binding_sha256: str = P204_ZERO,
    require_status_root_absent: bool = False,
) -> dict[str, Any]:
    """Shared Gate-D/live-dispatch model-free path; creates no run root or claim."""
    require_model_free_imports()
    p197_executor, trainer, endpoint, supervisor, _ = load_runtime_modules()
    history_binding = p198_binding(p197_executor)
    inputs, input_summary = input_hashes(trainer, p197_executor)
    sources = source_hashes()
    cache_audit = validate_torchinductor_cache_path(TORCHINDUCTOR_CACHE_DIR)
    spec = dispatch_spec(stage, authorization_sha256, binding_sha256, p197_executor)
    host = live_host_audit(stage)
    if STATUS_ROOT.exists() and STATUS_ROOT.is_symlink():
        raise RuntimeError("Protocol204 status root must not be a symlink")
    status_root_absent = not STATUS_ROOT.exists()
    if require_status_root_absent and not status_root_absent:
        raise FileExistsError("Protocol204 Gate D requires the runtime status root to remain absent")
    if not require_status_root_absent and not status_root_absent and not STATUS_ROOT.is_dir():
        raise RuntimeError("Protocol204 runtime status root exists but is not a directory")
    if stage == "training" and any(path.exists() or path.is_symlink() for path in (
        TRAIN_CLAIM, TRAIN_DISPATCH, TRAIN_LOG, TRAIN_SUBMISSION, TRAIN_ROOT,
        STATUS_ROOT / f"{TRAIN_JOB}.claim_attestation.json",
    )):
        raise FileExistsError("Protocol204 training one-shot/output path is already present")
    if stage == "endpoint" and any(path.exists() or path.is_symlink() for path in (
        ENDPOINT_CLAIM, ENDPOINT_DISPATCH, ENDPOINT_LOG, ENDPOINT_SUBMISSION, ENDPOINT_ROOT,
        STATUS_ROOT / f"{ENDPOINT_JOB}.claim_attestation.json",
    )):
        raise FileExistsError("Protocol204 endpoint one-shot/output path is already present")
    return {
        "protocol": "Protocol204",
        "stage": stage,
        "source_bindings": sources,
        "input_bindings": inputs,
        "input_summary": input_summary,
        "p198_recovery_binding": history_binding,
        "dispatch_template": normalized_dispatch_template(spec),
        "dispatch_spec": spec,
        "fresh_host_audit": host,
        "cache_path_audit": cache_audit,
        "runtime_status_root_absent": status_root_absent,
        "production_paths_absent": {
            "training_root": not (TRAIN_ROOT.exists() or TRAIN_ROOT.is_symlink()),
            "endpoint_root": not (ENDPOINT_ROOT.exists() or ENDPOINT_ROOT.is_symlink()),
            "training_claim": not (TRAIN_CLAIM.exists() or TRAIN_CLAIM.is_symlink()),
            "endpoint_claim": not (ENDPOINT_CLAIM.exists() or ENDPOINT_CLAIM.is_symlink()),
        },
        "model_calls": 0,
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }


def write_gate_d() -> dict[str, Any]:
    if GATE_D.exists() or GATE_D.is_symlink() or GATE_D_LOG.exists() or GATE_D_LOG.is_symlink():
        raise FileExistsError("Protocol204 Gate D evidence already exists; refusing overwrite")
    require_source_reverse_verification()
    prepared = prepare("training", require_status_root_absent=True)
    GATE_ROOT.mkdir(parents=True, exist_ok=True)
    GATE_D.parent.mkdir(parents=True, exist_ok=True)
    probe_root = GATE_D.parent / f"gate_d_training_child_probe_{time.time_ns()}"
    if probe_root.exists() or probe_root.is_symlink():
        raise FileExistsError(f"Protocol204 Gate D probe evidence collision: {probe_root}")
    probe_argv = [
        PINNED_PYTHON,
        str(TRAINING_CHILD_PROBE),
        "orchestrate",
        "--work-root",
        str(probe_root),
    ]
    probe_environment = dict(prepared["dispatch_spec"]["environment"])
    probe_log: dict[str, Any] = {
        "status": "R3_PROTOCOL204_GATE_D_TORCHRUN_PROBE_STARTED",
        "argv": probe_argv,
        "cwd": str(REPO_ROOT),
        "environment_sha256": __import__("hashlib").sha256(
            json.dumps(probe_environment, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest(),
        "source_bindings": prepared["source_bindings"],
        "input_bindings": prepared["input_bindings"],
        "model_activity": {
            "model_loads": 0,
            "model_forward_calls": 0,
            "generation_requests": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "endpoint_trajectories": 0,
        },
    }
    try:
        result = subprocess.run(
            probe_argv,
            cwd=REPO_ROOT,
            env=probe_environment,
            capture_output=True,
            text=True,
            timeout=900,
            check=False,
        )
        probe_log.update({
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        })
    except subprocess.TimeoutExpired as error:
        probe_log.update({
            "status": "R3_PROTOCOL204_GATE_D_TORCHRUN_PROBE_TIMEOUT",
            "stdout": error.stdout.decode(errors="replace") if isinstance(error.stdout, bytes) else error.stdout,
            "stderr": error.stderr.decode(errors="replace") if isinstance(error.stderr, bytes) else error.stderr,
        })
        if not probe_root.exists():
            probe_root.mkdir(mode=0o700, exist_ok=False)
        write_new_json(probe_root / "launcher_probe_process_log.json", probe_log)
        raise RuntimeError(f"Protocol204 Gate D torchrun probe timed out; evidence retained at {probe_root}") from error
    if not probe_root.exists():
        probe_root.mkdir(mode=0o700, exist_ok=False)
    write_new_json(probe_root / "launcher_probe_process_log.json", probe_log)
    summary_path = probe_root / "probe_summary.json"
    if result.returncode != 0 or summary_path.is_symlink() or not summary_path.is_file():
        raise RuntimeError(f"Protocol204 Gate D torchrun probe failed; evidence retained at {probe_root}")
    probe_summary = read_json(summary_path)
    valid_case = probe_summary.get("cases", {}).get("valid", {})
    negative_case = probe_summary.get("cases", {}).get("tampered_env", {})
    if (
        probe_summary.get("status") != "R3_PROTOCOL204_EIGHT_RANK_TRAINING_CHILD_PREFLIGHT_PASS"
        or probe_summary.get("world_size") != 8
        or probe_summary.get("source_bindings") != prepared["source_bindings"]
        or probe_summary.get("training_environment_sha256") != probe_log["environment_sha256"]
        or probe_summary.get("training_dispatch_template_sha256") != __import__("hashlib").sha256(
            json.dumps(prepared["dispatch_template"], sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest()
        or any(probe_summary.get("cases", {}).get(case, {}).get("child_environment_sha256") != probe_log["environment_sha256"]
               for case in ("valid", "tampered_env"))
        or valid_case.get("rank_count") != 8
        or valid_case.get("loader_invocations_total") != 8
        or valid_case.get("torch_imported_ranks") != 8
        or valid_case.get("transformers_imported_ranks") != 8
        or negative_case.get("rank_count") != 8
        or negative_case.get("loader_invocations_total") != 0
        or negative_case.get("torch_imported_ranks") != 0
        or negative_case.get("transformers_imported_ranks") != 0
        or valid_case.get("target_weights_loaded_total") != 0
        or valid_case.get("target_weight_file_reads_total") != 0
        or valid_case.get("production_model_load_attestations_total") != 8
        or valid_case.get("cuda_initialized_ranks") != 0
        or valid_case.get("forbidden_operation_invocations") != {
            "model_forward": 0,
            "generation": 0,
            "optimizer_construction": 0,
            "optimizer_step": 0,
            "backward": 0,
            "endpoint_evaluation": 0,
        }
        or probe_summary.get("model_calls") != 0
        or probe_summary.get("target_model_loads") != 0
        or probe_summary.get("target_weights_loaded") != 0
        or any(probe_summary.get(key) != 0 for key in (
            "model_forward_calls", "generation_requests", "optimizer_updates",
            "critic_calls", "teacher_forwards", "endpoint_trajectories",
        ))
    ):
        raise RuntimeError(f"Protocol204 Gate D torchrun probe evidence contract failed; evidence retained at {probe_root}")
    probe_paths = verify_gate_d_probe_tree(probe_root)
    probe_files_sha256 = {relative: sha_file(REPO_ROOT / relative) for relative in sorted(probe_paths)}
    prepared_after = prepare("training", require_status_root_absent=True)
    if (
        prepared_after["source_bindings"] != prepared["source_bindings"]
        or prepared_after["input_bindings"] != prepared["input_bindings"]
        or prepared_after["dispatch_template"] != prepared["dispatch_template"]
        or not prepared_after["runtime_status_root_absent"]
        or not all(prepared_after["production_paths_absent"].values())
    ):
        raise RuntimeError(f"Protocol204 Gate D post-probe production preflight changed; evidence retained at {probe_root}")
    payload = {
        "status": "R3_PROTOCOL204_GATE_D_LIVE_PREMODEL_PASS",
        "protocol": "Protocol204",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "probe_root_relative": probe_root.relative_to(REPO_ROOT).as_posix(),
        "probe_summary_sha256": sha_file(summary_path),
        "probe_process_log_sha256": sha_file(probe_root / "launcher_probe_process_log.json"),
        "probe_files_sha256": probe_files_sha256,
        "probe_summary": probe_summary,
        "source_bindings": prepared["source_bindings"],
        "input_bindings": prepared["input_bindings"],
        "dispatch_template": prepared["dispatch_template"],
        "fresh_host_audit": prepared["fresh_host_audit"],
        "fresh_host_audit_after_probe": prepared_after["fresh_host_audit"],
        "cache_path_audit": prepared["cache_path_audit"],
        "training_root_absent": prepared["production_paths_absent"]["training_root"],
        "endpoint_root_absent": prepared["production_paths_absent"]["endpoint_root"],
        "training_claim_absent": prepared["production_paths_absent"]["training_claim"],
        "endpoint_claim_absent": prepared["production_paths_absent"]["endpoint_claim"],
        "runtime_status_root_absent": prepared["runtime_status_root_absent"],
        "model_calls": 0,
        "model_loads": 0,
        "model_forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(GATE_D_LOG, {
        "status": "R3_PROTOCOL204_GATE_D_HELPER_AND_EIGHT_RANK_PROBE_EXECUTED",
        "prepared_before": json_safe_audit_value(prepared),
        "prepared_after": json_safe_audit_value(prepared_after),
        "probe_root_relative": probe_root.relative_to(REPO_ROOT).as_posix(),
        "probe_summary_sha256": sha_file(summary_path),
        "probe_process_log_sha256": sha_file(probe_root / "launcher_probe_process_log.json"),
        "probe_files_sha256": probe_files_sha256,
        "model_activity": probe_log["model_activity"],
    })
    # The PASS attestation is the commit marker and is created last.
    write_new_json(GATE_D, payload)
    return payload


def expected_authorization() -> tuple[dict[str, Any], dict[str, Any]]:
    require_source_reverse_verification()
    require_gate_d_reverse_verification()
    p197_executor, trainer, _, _, _ = load_runtime_modules()
    source_map = source_hashes()
    inputs, _ = input_hashes(trainer, p197_executor)
    gate_paths = {"gate_a": GATE_A, "gate_b": GATE_B, "gate_c": GATE_C, "gate_d": GATE_D}
    gates = {}
    for name, path in gate_paths.items():
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol204 {name} PASS record is missing/unsafe")
        record = read_json(path)
        if record.get("status") not in {
            "R3_PROTOCOL204_GATE_A_SOURCE_INPUT_PASS",
            "R3_PROTOCOL204_GATE_B_MODEL_FREE_SUITE_PASS",
            "R3_PROTOCOL204_GATE_C_GITHUB_REVERSE_VERIFIED",
            "R3_PROTOCOL204_GATE_D_LIVE_PREMODEL_PASS",
        }:
            raise RuntimeError(f"Protocol204 {name} is not a PASS")
        gates[name] = sha_file(path)
    if read_json(REVIEW_AUTH).get("protocol_sha256") != sha_file(PROTOCOL):
        raise RuntimeError("Protocol204 review authorization is not bound to current protocol bytes")
    binding = {
        "protocol": "Protocol204",
        "scope": P204_SCOPE,
        "source_bindings": source_map,
        "input_bindings": inputs,
        "gate_bindings": gates,
        "training_config": trainer.TRAINING_CONFIG,
        "training_root": str(TRAIN_ROOT),
        "endpoint_root": str(ENDPOINT_ROOT),
        "status_root": str(STATUS_ROOT),
        "training_job": TRAIN_JOB,
        "endpoint_job": ENDPOINT_JOB,
        "training_dispatch_template": normalized_dispatch_template(
            dispatch_spec("training", P204_ZERO, P204_ZERO, p197_executor)
        ),
        "endpoint_dispatch_template": normalized_dispatch_template(
            dispatch_spec("endpoint", P204_ZERO, P204_ZERO, p197_executor)
        ),
        "runtime_identity": trainer.runtime_identity(),
    }
    auth = authorization_payload(
        review_sha256=sha_file(REVIEW_AUTH),
        protocol_sha256=sha_file(PROTOCOL),
        execution_binding_sha256=canonical_sha(binding),
        source_bindings=source_map,
        input_bindings=inputs,
        gate_bindings=gates,
    )
    return binding, auth


def seal_authorization() -> dict[str, Any]:
    if any(path.exists() or path.is_symlink() for path in (
        AUTH_EVIDENCE, AUTH_BINDING_EVIDENCE, AUTH_SEAL_EVIDENCE,
        TRAIN_AUTH, EXECUTION_BINDING, TRAIN_ROOT, ENDPOINT_ROOT,
    )):
        raise FileExistsError("Protocol204 authorization or run output already exists; refusing replacement")
    binding, auth = expected_authorization()
    binding_sha = canonical_sha(binding)
    AUTH_EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)
    write_new_json(AUTH_BINDING_EVIDENCE, binding)
    write_new_json(AUTH_EVIDENCE, auth)
    attestation = {
        "status": "R3_PROTOCOL204_MACHINE_AUTH_SEALED",
        "protocol": "Protocol204",
        "execution_binding_sha256": binding_sha,
        "authorization_sha256": sha_file(AUTH_EVIDENCE),
        "training_budget": 1,
        "endpoint_budget": 1,
        "model_calls_before_dispatch": 0,
        "optimizer_updates_before_dispatch": 0,
        "resume_permitted": False,
        "retry_permitted": False,
    }
    write_new_json(AUTH_SEAL_EVIDENCE, attestation)
    return {**attestation, "authorization_path": str(AUTH_EVIDENCE), "binding_path": str(AUTH_BINDING_EVIDENCE)}


def install_authorization() -> dict[str, str]:
    expected_files = {
        AUTH_EVIDENCE.relative_to(REPO_ROOT).as_posix(),
        AUTH_BINDING_EVIDENCE.relative_to(REPO_ROOT).as_posix(),
        AUTH_SEAL_EVIDENCE.relative_to(REPO_ROOT).as_posix(),
    }
    verify_github_record(AUTH_REVERSE, "R3_PROTOCOL204_AUTHORIZATION_GITHUB_REVERSE_VERIFIED", expected_files)
    if R3_ROOT.is_symlink() or not R3_ROOT.is_dir():
        raise RuntimeError(f"Protocol204 R3 root must already be a real directory: {R3_ROOT}")
    if STATUS_ROOT.is_symlink():
        raise RuntimeError("Protocol204 status root must not be a symlink")
    if not STATUS_ROOT.exists():
        STATUS_ROOT.mkdir(mode=0o700)
        root_fd = os.open(R3_ROOT, os.O_RDONLY)
        try:
            os.fsync(root_fd)
        finally:
            os.close(root_fd)
    if not STATUS_ROOT.is_dir():
        raise RuntimeError("Protocol204 status root is not a directory")
    for source, target in ((AUTH_EVIDENCE, TRAIN_AUTH), (AUTH_BINDING_EVIDENCE, EXECUTION_BINDING)):
        if target.exists() or target.is_symlink():
            if target.is_symlink() or not target.is_file() or target.read_bytes() != source.read_bytes():
                raise FileExistsError(f"Protocol204 authorization install target is not byte-identical: {target}")
            continue
        raw = source.read_bytes()
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        directory_fd = os.open(target.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    if sha_file(TRAIN_AUTH) != sha_file(AUTH_EVIDENCE) or sha_file(EXECUTION_BINDING) != sha_file(AUTH_BINDING_EVIDENCE):
        raise RuntimeError("Protocol204 installed authority is not byte-identical to reverse-verified files")
    return {"authorization_sha256": sha_file(TRAIN_AUTH), "execution_binding_sha256": sha_file(EXECUTION_BINDING)}


def validate_machine_authorization() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    if any(path.is_symlink() or not path.is_file() for path in (TRAIN_AUTH, EXECUTION_BINDING)):
        raise RuntimeError("Protocol204 machine authorization/binding is missing or unsafe")
    binding, expected_auth = expected_authorization()
    observed_binding = read_json(EXECUTION_BINDING)
    validate_binding(observed_binding, expected=binding)
    observed_auth = read_json(TRAIN_AUTH)
    validate_authorization(observed_auth, expected=expected_auth)
    return observed_auth, observed_binding, binding


def ready_to_train() -> dict[str, Any]:
    auth, observed_binding, binding = validate_machine_authorization()
    prepared = prepare(
        "training",
        authorization_sha256=sha_file(TRAIN_AUTH),
        binding_sha256=sha_file(EXECUTION_BINDING),
    )
    template = normalized_dispatch_template(prepared["dispatch_spec"])
    if template != binding["training_dispatch_template"]:
        raise RuntimeError("Protocol204 live training argv/env differs from the authorized template")
    if prepared["source_bindings"] != auth["source_bindings"] or prepared["input_bindings"] != auth["input_bindings"]:
        raise RuntimeError("Protocol204 source/input changed after machine authorization")
    return {
        "status": "R3_PROTOCOL204_READY_TO_TRAIN",
        "protocol": "Protocol204",
        "authorization_sha256": sha_file(TRAIN_AUTH),
        "execution_binding_sha256": sha_file(EXECUTION_BINDING),
        "dispatch_template": template,
        "fresh_host_audit": prepared["fresh_host_audit"],
        "model_calls": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }


def dispatch(stage: str) -> dict[str, Any]:
    if stage not in {"training", "endpoint"}:
        raise ValueError(stage)
    auth, observed_binding, binding = validate_machine_authorization()
    if stage == "training":
        ready = read_json(TRAIN_READY)
        ready_audit = ready.get("fresh_host_audit", {})
        if (
            ready.get("status") != "R3_PROTOCOL204_READY_TO_TRAIN"
            or ready.get("protocol") != "Protocol204"
            or ready.get("authorization_sha256") != sha_file(TRAIN_AUTH)
            or ready.get("execution_binding_sha256") != sha_file(EXECUTION_BINDING)
            or ready.get("dispatch_template") != binding["training_dispatch_template"]
            or ready_audit.get("host") != EXPECTED_HOST
            or ready_audit.get("training_root_absent") is not True
            or ready_audit.get("endpoint_root_absent") is not True
            or ready_audit.get("disk_projected_free_bytes", -1) < DISK_GUARD_BYTES
            or ready_audit.get("disk_guard_bytes") != DISK_GUARD_BYTES
            or len(ready_audit.get("gpus", [])) != 8
            or any(gpu.get("memory_used_mib") != 0 or gpu.get("utilization_percent", 101) > 5 for gpu in ready_audit.get("gpus", []))
            or any(ready.get(key) != 0 for key in (
                "model_calls", "optimizer_updates", "critic_calls", "teacher_forwards", "endpoint_trajectories",
            ))
        ):
            raise RuntimeError("Protocol204 training READY is not PASS")
    else:
        verify_training_completion()
        ready = read_json(ENDPOINT_READY)
        endpoint_attestation_path = STATUS_ROOT / "protocol204_endpoint_preflight_attestation.json"
        endpoint_report_path = STATUS_ROOT / "sft_endpoint_preflight.json"
        if (
            ready.get("status") != "R3_PROTOCOL204_READY_TO_ENDPOINT"
            or ready.get("endpoint_root_absent") is not True
            or ready.get("optimizer_updates") != 0
            or ready.get("critic_calls") != 0
            or ready.get("teacher_forwards") != 0
            or endpoint_attestation_path.is_symlink()
            or not endpoint_attestation_path.is_file()
            or endpoint_report_path.is_symlink()
            or not endpoint_report_path.is_file()
            or ready.get("endpoint_preflight") != read_json(endpoint_attestation_path)
            or ready["endpoint_preflight"].get("endpoint_preflight_sha256") != sha_file(endpoint_report_path)
        ):
            raise RuntimeError("Protocol204 endpoint READY is absent or not PASS")
    prepared = prepare(
        stage,
        authorization_sha256=sha_file(TRAIN_AUTH),
        binding_sha256=sha_file(EXECUTION_BINDING),
    )
    if prepared["source_bindings"] != auth["source_bindings"] or prepared["input_bindings"] != auth["input_bindings"]:
        raise RuntimeError("Protocol204 fresh dispatch source/input check differs from machine authorization")
    if normalized_dispatch_template(prepared["dispatch_spec"]) != binding[f"{stage}_dispatch_template"]:
        raise RuntimeError(f"Protocol204 {stage} argv/env differs from machine authorization")
    spec = prepared["dispatch_spec"]
    claim_path = Path(spec["claim_path"])
    result_path = Path(spec["dispatch_path"])
    log_path = Path(spec["log_path"])
    submission_path = Path(spec["submission_path"])
    for path in (claim_path, result_path, log_path, submission_path):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Protocol204 one-shot path already exists: {path}")
    if spec["environment"]["R3_PROTOCOL204_AUTHORIZATION_SHA256"] != sha_file(TRAIN_AUTH):
        raise RuntimeError("Protocol204 final dispatch auth hash mismatch")
    p197_executor, _, _, supervisor, _ = load_runtime_modules()
    claim = build_claim(
        stage=stage,
        job_id=spec["job_id"],
        session_name=spec["session_name"],
        argv=spec["argv"],
        cwd=spec["cwd"],
        environment=spec["environment"],
        claim_path=claim_path,
        log_path=log_path,
        dispatch_path=result_path,
        authorization_sha256=sha_file(TRAIN_AUTH),
        execution_binding_sha256=sha_file(EXECUTION_BINDING),
        supervisor_sha256=sha_file(spec["supervisor_path"]),
        fresh_host_audit=prepared["fresh_host_audit"],
    )
    claim_sha = write_new_json(claim_path, claim, mode=0o600)
    write_new_json(
        STATUS_ROOT / f"{spec['job_id']}.claim_attestation.json",
        {
            "status": f"R3_PROTOCOL204_{stage.upper()}_DISPATCH_CLAIMED",
            "claim_sha256": claim_sha,
            "authorization_sha256": sha_file(TRAIN_AUTH),
            "fresh_host_audit": prepared["fresh_host_audit"],
            "retry_permitted": False,
            "resume_permitted": False,
        },
    )
    result = supervisor.submit_tmux_supervisor(claim_path, Path(spec["supervisor_path"]))
    if (
        result.get("status") != "R3_JOB_TMUX_SUBMITTED"
        or result.get("claim_sha256") != claim_sha
        or not result_path.is_file()
        or read_json(result_path) != result
    ):
        raise RuntimeError("Protocol204 pinned supervisor did not produce its exact canonical dispatch record")
    return {"status": "R3_JOB_TMUX_SUBMITTED", "stage": stage, "claim_sha256": claim_sha, "dispatch": result}


def require_claimed_child(stage: str) -> tuple[dict[str, Any], Any, Any, Any, Any, Any]:
    auth, observed_binding, binding = validate_machine_authorization()
    identities = {
        "training": (TRAIN_JOB, TRAIN_SESSION, TRAIN_CLAIM, TRAIN_DISPATCH, TRAIN_LOG, TRAIN_SUBMISSION),
        "endpoint": (ENDPOINT_JOB, ENDPOINT_SESSION, ENDPOINT_CLAIM, ENDPOINT_DISPATCH, ENDPOINT_LOG, ENDPOINT_SUBMISSION),
    }
    if stage not in identities:
        raise ValueError(stage)
    job_id, session, claim_path, dispatch_path, log_path, submission_path = identities[stage]
    for path in (claim_path, STATUS_ROOT / f"{job_id}.claim_attestation.json", submission_path, dispatch_path):
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol204 {stage} claim lifecycle evidence missing/unsafe: {path}")
    claim = read_json(claim_path)
    p197_executor, trainer, endpoint, supervisor, training204 = load_runtime_modules()
    spec = dispatch_spec(stage, sha_file(TRAIN_AUTH), sha_file(EXECUTION_BINDING), p197_executor)
    expected = build_claim(
        stage=stage,
        job_id=job_id,
        session_name=session,
        argv=spec["argv"],
        cwd=str(REPO_ROOT),
        environment=spec["environment"],
        claim_path=claim_path,
        log_path=log_path,
        dispatch_path=dispatch_path,
        authorization_sha256=sha_file(TRAIN_AUTH),
        execution_binding_sha256=sha_file(EXECUTION_BINDING),
        supervisor_sha256=sha_file(spec["supervisor_path"]),
        fresh_host_audit=claim.get("fresh_host_audit", {}),
    )
    validate_claim(claim, stage=stage, expected=expected)
    expected_env = claim["environment"]
    from r3_protocol197_environment import validate_torchrun_environment
    validate_torchrun_environment(expected_env, os.environ, world_size=8) if stage == "training" else None
    for key, value in expected_env.items():
        if os.environ.get(key) != value:
            raise RuntimeError(f"Protocol204 child environment mismatch: {key}")
    attestation = read_json(STATUS_ROOT / f"{job_id}.claim_attestation.json")
    submission = read_json(submission_path)
    dispatch_record = read_json(dispatch_path)
    if (
        attestation.get("status") != f"R3_PROTOCOL204_{stage.upper()}_DISPATCH_CLAIMED"
        or attestation.get("claim_sha256") != sha_file(claim_path)
        or attestation.get("authorization_sha256") != sha_file(TRAIN_AUTH)
        or attestation.get("fresh_host_audit") != claim.get("fresh_host_audit")
        or attestation.get("retry_permitted") is not False
        or attestation.get("resume_permitted") is not False
        or submission.get("status") != "R3_JOB_TMUX_SUBMISSION_ATTEMPTED"
        or submission.get("claim_sha256") != sha_file(claim_path)
        or submission.get("retry_permitted") is not False
        or dispatch_record.get("status") != "R3_JOB_TMUX_SUBMITTED"
        or dispatch_record.get("claim_sha256") != sha_file(claim_path)
    ):
        raise RuntimeError(f"Protocol204 {stage} durable one-shot claim records mismatch")
    p198_binding(p197_executor)
    # Return already verified handles. The child must not re-enter the
    # model-free loader after importing Torch/Transformers.
    return claim, p197_executor, trainer, endpoint, supervisor, training204


def training_child() -> None:
    claim, p197_executor, trainer, _, _, training204 = require_claimed_child("training")
    from r3_protocol197_environment import validate_torchrun_environment
    validate_torchrun_environment(claim["environment"], os.environ, world_size=8)
    import torch
    from transformers import AutoModelForCausalLM
    from terminal_rlsd.r3_model_loading import install_compiled_qwen3_rmsnorm

    compiled = install_compiled_qwen3_rmsnorm(torch)
    validate_torchrun_environment(claim["environment"], os.environ, world_size=8)
    if os.environ.get("TORCHINDUCTOR_CACHE_DIR") != TORCHINDUCTOR_CACHE_DIR:
        raise RuntimeError("Protocol204 RMSNorm bootstrap changed the bound Inductor cache path")
    rmsnorm_class, original_forward, compiled_forward, norm_source_sha256 = compiled
    status_rank = STATUS_ROOT / "model_load_attestations"
    status_rank.mkdir(parents=True, exist_ok=True)
    def checked_loader(*args: Any, **kwargs: Any):
        if rmsnorm_class.forward is not compiled_forward:
            raise RuntimeError("compiled RMSNorm must be active at Protocol204 model loading")
        checked = dict(kwargs)
        if checked.get("attn_implementation") not in (None, "flash_attention_2"):
            raise RuntimeError("Protocol204 attention implementation differs from frozen profile")
        checked["attn_implementation"] = "flash_attention_2"
        model = original_loader(*args, **checked)
        rank = int(os.environ.get("RANK", "-1"))
        structure = None
        failures = {}
        from r3_qwen3_structure_candidate import validate_structure
        try:
            structure = validate_structure(model, rmsnorm_class)
        except ValueError as error:
            failures["structure"] = json.loads(str(error))
        if not 0 <= rank < 8:
            failures["rank"] = rank
        if os.environ.get("WORLD_SIZE") != "8":
            failures["world_size"] = os.environ.get("WORLD_SIZE")
        marker = TRAIN_ROOT / "RUN_STARTED.json"
        if marker.is_symlink() or not marker.is_file():
            failures["run_marker"] = str(marker)
        if any(parameter.dtype != torch.float32 for parameter in model.parameters()):
            failures["parameter_dtype"] = sorted({str(parameter.dtype) for parameter in model.parameters()})
        if any(not parameter.requires_grad for parameter in model.parameters()):
            failures["frozen_parameter"] = True
        if failures:
            write_new_json(status_rank / f"rank{rank}.failure.json", {
                "status": "R3_PROTOCOL204_MODEL_LOAD_REJECTED", "rank": rank,
                "failures": failures, "optimizer_updates": 0, "generation_requests": 0,
            })
            raise RuntimeError(json.dumps(failures, sort_keys=True))
        write_new_json(status_rank / f"rank{rank}.json", {
            "status": "R3_PROTOCOL204_MODEL_LOAD_PASS", "rank": rank, "world_size": 8,
            "model_type": getattr(model.config, "model_type", None),
            "attention_backend": getattr(model.config, "_attn_implementation", None),
            "qwen3_decoder_layers": int(getattr(model.config, "num_hidden_layers", -1)),
            "structure": structure, "compiled_rmsnorm": True,
            "compiled_rmsnorm_source_sha256": norm_source_sha256,
            "run_started_sha256": sha_file(marker),
            "model_config_sha256": sha_file(trainer.MODEL_DIR / "config.json"),
            "optimizer_updates": 0, "generation_requests": 0,
        })
        return model

    try:
        with p197_executor.override_class_callable(
            AutoModelForCausalLM, "from_pretrained", checked_loader
        ) as original_loader:
            training204.train(
                trainer,
                load_frozen_data=lambda: load_frozen_p197_training_data(trainer, p197_executor),
                run_root=TRAIN_ROOT,
                endpoint_root=ENDPOINT_ROOT,
                status_root=STATUS_ROOT,
                dispatch_evidence={"claim_sha256": sha_file(TRAIN_CLAIM), "authorization_sha256": sha_file(TRAIN_AUTH)},
                execution_binding_sha256=sha_file(EXECUTION_BINDING),
            )
    finally:
        rmsnorm_class.forward = original_forward


def endpoint_child() -> None:
    claim, _, _, endpoint, _, _ = require_claimed_child("endpoint")
    if claim.get("environment", {}).get("R3_PROTOCOL204_STAGE") != "endpoint":
        raise RuntimeError("Protocol204 endpoint child environment stage mismatch")
    endpoint.run_condition("SFT")


def verify_training_completion() -> dict[str, Any]:
    if not TRAIN_ROOT.is_dir() or TRAIN_ROOT.is_symlink():
        raise RuntimeError("Protocol204 training output root missing/unsafe")
    started_path = TRAIN_ROOT / "RUN_STARTED.json"
    complete_path = TRAIN_ROOT / "RUN_COMPLETE.json"
    export_path = TRAIN_ROOT / "exports/final_export_manifest.json"
    metrics_path = TRAIN_ROOT / "metrics/update_metrics.jsonl"
    for path in (started_path, complete_path, export_path, metrics_path):
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol204 training evidence missing/unsafe: {path}")
    started, complete, export = read_json(started_path), read_json(complete_path), read_json(export_path)
    updates = [json.loads(line) for line in metrics_path.read_text(encoding="utf-8").splitlines() if line]
    rank_dir = STATUS_ROOT / "model_load_attestations"
    rank_files = [rank_dir / f"rank{rank}.json" for rank in range(8)]
    if rank_dir.is_symlink() or not rank_dir.is_dir() or any(path.is_symlink() or not path.is_file() for path in rank_files):
        raise RuntimeError("Protocol204 requires exactly eight successful model-load attestations")
    ranks = [read_json(path) for path in rank_files]
    if list(rank_dir.glob("rank*.failure.json")):
        raise RuntimeError("Protocol204 model-load rejection evidence exists")
    _, trainer, _, _, _ = load_runtime_modules()
    if (
        started.get("protocol") != "Protocol204"
        or started.get("seed") != 17
        or started.get("world_size") != 8
        or started.get("target_optimizer_updates") != 15
        or started.get("training_config") != trainer.TRAINING_CONFIG
        or complete.get("status") != "R3_SFT_15_UPDATES_COMPLETE"
        or export.get("protocol") != "Protocol204"
        or export.get("optimizer_updates") != 15
        or export.get("training_config") != trainer.TRAINING_CONFIG
        or export.get("examples") != 19
        or export.get("action_label_token_presentations") != 48087
        or len(updates) != 15
        or [row.get("update") for row in updates] != list(range(1, 16))
        or sum(int(row.get("active_action_tokens", -1)) for row in updates) != 48087
        or sum(int(row.get("real_examples", -1)) for row in updates) != 57
        or any(row.get("event") != "optimizer_update_complete" for row in updates)
        or any(row.get("optimizer_updates") != row.get("update") for row in updates)
        or any(not math.isfinite(float(row.get("mean_action_token_loss", float("nan")))) for row in updates)
        or any(row.get("status") != "R3_PROTOCOL204_MODEL_LOAD_PASS" or row.get("rank") != index for index, row in enumerate(ranks))
    ):
        raise RuntimeError("Protocol204 training completion contract failed")
    return {
        "status": "R3_PROTOCOL204_SFT_15_UPDATES_VALIDATED",
        "run_started_sha256": sha_file(started_path),
        "run_complete_sha256": sha_file(complete_path),
        "final_export_manifest_sha256": sha_file(export_path),
        "update_metrics_sha256": sha_file(metrics_path),
        "rank_attestation_sha256": {path.name: sha_file(path) for path in rank_files},
        "optimizer_updates": 15,
        "action_token_presentations": 48087,
        "generation_requests": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
    }


def endpoint_preflight() -> dict[str, Any]:
    verify_training_completion()
    _, _, endpoint, _, _ = load_runtime_modules()
    core, manifest, entries, rows, report, report_path = endpoint.build_preflight("SFT", perform_adapter_probe=False)
    if report_path.exists() or report_path.is_symlink():
        raise FileExistsError(f"Protocol204 endpoint preflight already exists: {report_path}")
    endpoint.write_new(report_path, report)
    record = {
        "status": "R3_PROTOCOL204_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS",
        "protocol": "Protocol204",
        "endpoint_preflight_sha256": sha_file(report_path),
        "paired_endpoint_manifest_sha256": sha_file(ENDPOINT_MANIFEST),
        "training_seal": verify_training_completion(),
        "task_count": report.get("task_count"),
        "target_trajectories": report.get("target_trajectories"),
        "model_loads": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
    }
    write_new_json(STATUS_ROOT / "protocol204_endpoint_preflight_attestation.json", record)
    return record


def ready_to_endpoint() -> dict[str, Any]:
    training = verify_training_completion()
    attestation_path = STATUS_ROOT / "protocol204_endpoint_preflight_attestation.json"
    report_path = STATUS_ROOT / "sft_endpoint_preflight.json"
    if any(path.is_symlink() or not path.is_file() for path in (attestation_path, report_path)):
        raise RuntimeError("Protocol204 endpoint preflight attestation/report is missing or unsafe")
    attestation = read_json(attestation_path)
    report = read_json(report_path)
    if (
        attestation.get("status") != "R3_PROTOCOL204_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS"
        or attestation.get("protocol") != "Protocol204"
        or attestation.get("endpoint_preflight_sha256") != sha_file(report_path)
        or attestation.get("paired_endpoint_manifest_sha256") != sha_file(ENDPOINT_MANIFEST)
        or attestation.get("training_seal") != training
        or attestation.get("task_count") != 20
        or attestation.get("target_trajectories") != 40
        or any(attestation.get(key) != 0 for key in (
            "model_loads", "generation_requests", "optimizer_updates",
            "critic_calls", "teacher_forwards", "endpoint_trajectories",
        ))
        or report.get("status") != "R3_PAIRED_ENDPOINT_MODEL_FREE_PREFLIGHT_PASS"
        or report.get("target_trajectories") != 40
        or report.get("task_count") != 20
        or report.get("teacher_guideline_passed_to_student") is not False
        or report.get("reward_spec_passed_to_student") is not False
        or any(report.get(key) != 0 for key in (
            "model_loads", "model_forward_calls", "generation_requests",
            "optimizer_updates", "critic_calls", "teacher_forwards", "endpoint_trajectories",
        ))
        or ENDPOINT_ROOT.exists()
        or ENDPOINT_ROOT.is_symlink()
    ):
        raise RuntimeError("Protocol204 endpoint preflight differs from the exact frozen paired40 contract")
    return {
        "status": "R3_PROTOCOL204_READY_TO_ENDPOINT",
        "protocol": "Protocol204",
        "training_seal": training,
        "endpoint_preflight": attestation,
        "endpoint_root_absent": True,
        "endpoint_trajectories": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
    }


def seal_endpoint_result() -> dict[str, Any]:
    _, trainer, endpoint, _, _ = load_runtime_modules()
    training = verify_training_completion()
    job_evidence = verify_successful_job("endpoint")
    endpoint_seal = endpoint.validate_completed_endpoint(
        "R3_SFT_SEED17_FINAL_U15",
        sha_file(ENDPOINT_MANIFEST),
        sha_file(trainer.MODEL_DIR / "config.json"),
        trainer.runtime_identity(),
        ENDPOINT_ROOT,
    )
    summary = read_json(ENDPOINT_ROOT / "summary.json")
    base_rows = [json.loads(line) for line in (trainer.BASE_ENDPOINT_TRAJECTORIES).read_text(encoding="utf-8").splitlines() if line and "task_id" in line]
    rows = [json.loads(line) for line in (ENDPOINT_ROOT / "trajectories.jsonl").read_text(encoding="utf-8").splitlines() if line and "task_id" in line]
    base_by_key = {(row["task_id"], row["eval_slot"], row["eval_seed"]): row for row in base_rows}
    row_keys = [(row.get("task_id"), row.get("eval_slot"), row.get("eval_seed")) for row in rows]
    if len(rows) != 40 or len(set(row_keys)) != 40 or len(base_by_key) != 40 or set(row_keys) != set(base_by_key):
        raise RuntimeError("Protocol204 paired endpoint requires exactly 40 unique rows per condition")
    paired = []
    for row in rows:
        key = (row["task_id"], row["eval_slot"], row["eval_seed"])
        if key not in base_by_key:
            raise RuntimeError(f"Protocol204 endpoint row lacks exact BASE pair: {key}")
        paired.append({"task_id": key[0], "eval_slot": key[1], "eval_seed": key[2], "base_success": base_by_key[key]["reward"], "sft_success": row["reward"]})
    result = {
        "status": "R3_PROTOCOL204_SELECTED19_SFT_ENDPOINT_COMPLETE",
        "protocol": "Protocol204",
        "scope": "single_seed17_n20_in_pool_preliminary_text_reconstructed_supervision_diagnostic",
        "training": training,
        "endpoint": endpoint_seal,
        "one_shot_job_evidence": job_evidence,
        "base_endpoint_summary_sha256": sha_file(trainer.BASE_ENDPOINT_SUMMARY),
        "base_success_count": read_json(trainer.BASE_ENDPOINT_SUMMARY).get("success_count"),
        "sft_success_count": summary.get("success_count"),
        "sft_success_rate": summary.get("success_rate"),
        "paired_rows": paired,
        "base_only_successes": sum(row["base_success"] == 1 and row["sft_success"] == 0 for row in paired),
        "sft_only_successes": sum(row["base_success"] == 0 and row["sft_success"] == 1 for row in paired),
        "ties": sum(row["base_success"] == row["sft_success"] for row in paired),
        "parser_failure_count": summary.get("parser_failure_count"),
        "runtime_failure_count": summary.get("runtime_failure_count"),
        "timeout_count": summary.get("timeout_count"),
        "generation_requests": summary.get("model_calls"),
        "optimizer_updates_during_evaluation": 0,
        "critic_calls_during_evaluation": 0,
        "teacher_forwards_during_evaluation": 0,
        "blind_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
        "terminal_bench_trajectories": 0,
    }
    write_new_json(STATUS_ROOT / "protocol204_result_pack.json", result)
    endpoint_seal_path = ENDPOINT_ROOT / "R3_ENDPOINT_SEAL.json"
    if endpoint_seal_path.is_symlink() or not endpoint_seal_path.is_file() or read_json(endpoint_seal_path) != endpoint_seal:
        raise RuntimeError("Protocol204 endpoint wrapper seal differs from validated completed endpoint")
    return result


def verify_successful_job(stage: str) -> dict[str, str]:
    jobs = {
        "training": (TRAIN_JOB, TRAIN_CLAIM, TRAIN_DISPATCH, TRAIN_SUBMISSION),
        "endpoint": (ENDPOINT_JOB, ENDPOINT_CLAIM, ENDPOINT_DISPATCH, ENDPOINT_SUBMISSION),
    }
    if stage not in jobs:
        raise ValueError(stage)
    job_id, claim_path, dispatch_path, submission_path = jobs[stage]
    exit_path = STATUS_ROOT / f"{job_id}.child_exit.json"
    for path in (claim_path, dispatch_path, submission_path, exit_path):
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Protocol204 {stage} one-shot lifecycle evidence missing/unsafe: {path}")
    claim = read_json(claim_path)
    dispatch_record = read_json(dispatch_path)
    submission = read_json(submission_path)
    exit_record = read_json(exit_path)
    if (
        claim.get("protocol") != "Protocol204"
        or claim.get("stage") != stage
        or claim.get("job_id") != job_id
        or claim.get("retry_permitted") is not False
        or claim.get("resume_permitted") is not False
        or dispatch_record.get("status") != "R3_JOB_TMUX_SUBMITTED"
        or dispatch_record.get("claim_sha256") != sha_file(claim_path)
        or submission.get("status") != "R3_JOB_TMUX_SUBMISSION_ATTEMPTED"
        or submission.get("claim_sha256") != sha_file(claim_path)
        or submission.get("retry_permitted") is not False
        or exit_record.get("status") != "R3_JOB_CHILD_EXITED"
        or exit_record.get("claim_sha256") != sha_file(claim_path)
        or exit_record.get("return_code") != 0
    ):
        raise RuntimeError(f"Protocol204 {stage} was not a successful exact one-shot job")
    _, _, _, supervisor, _ = load_runtime_modules()
    inspected = supervisor.inspect_claim(claim_path)
    if inspected.get("status") != "EXITED_OK":
        raise RuntimeError(f"Protocol204 {stage} supervisor state is not EXITED_OK")
    return {"claim_sha256": sha_file(claim_path), "dispatch_sha256": sha_file(dispatch_path), "submission_sha256": sha_file(submission_path), "child_exit_sha256": sha_file(exit_path)}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("gate-a", "gate-b", "gate-c", "gate-d", "seal-authorization", "install-authorization", "ready-training", "dispatch-training", "training-child", "training-status", "verify-training", "endpoint-preflight", "ready-endpoint", "dispatch-endpoint", "endpoint-child", "seal-result"))
    args = parser.parse_args(argv)
    if args.mode == "gate-a":
        result = write_gate_a()
    elif args.mode == "gate-b":
        result = write_gate_b()
    elif args.mode == "gate-c":
        result = write_gate_c()
    elif args.mode == "gate-d":
        result = write_gate_d()
    elif args.mode == "seal-authorization":
        result = seal_authorization()
    elif args.mode == "install-authorization":
        result = install_authorization()
    elif args.mode == "ready-training":
        result = ready_to_train()
        write_new_json(TRAIN_READY, result)
    elif args.mode == "dispatch-training":
        result = dispatch("training")
    elif args.mode == "training-child":
        training_child()
        return
    elif args.mode == "training-status":
        result = {"status": "NOT_DISPATCHED"} if not TRAIN_CLAIM.exists() else {"status": "CLAIMED", "claim_sha256": sha_file(TRAIN_CLAIM)}
    elif args.mode == "verify-training":
        result = verify_training_completion()
    elif args.mode == "endpoint-preflight":
        result = endpoint_preflight()
    elif args.mode == "ready-endpoint":
        if ENDPOINT_READY.exists() or ENDPOINT_READY.is_symlink():
            raise FileExistsError("Protocol204 endpoint READY already exists")
        result = ready_to_endpoint()
        write_new_json(ENDPOINT_READY, result)
    elif args.mode == "dispatch-endpoint":
        result = dispatch("endpoint")
    elif args.mode == "endpoint-child":
        endpoint_child()
        return
    elif args.mode == "seal-result":
        result = seal_endpoint_result()
    else:
        raise AssertionError(args.mode)
    print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
